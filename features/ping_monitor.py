#!/usr/bin/env python3
"""Active Ping Monitor (ICMP Latency/Jitter/Loss + TCP Port + HTTP/HTTPS & SSL Expiry)."""
import concurrent.futures
from datetime import datetime, timezone
import re, shutil, socket, ssl, subprocess, time, urllib.error, urllib.request
from urllib.parse import urlparse
from db import (
    DB_LOCK, METRICS_DB_LOCK, PING_POLL_LOCK, PING_STATE,
    cache_invalidate, get_conn, get_metrics_conn, get_settings, now_str,
)
from snmp_core import validate_host_or_ip

_LAST_CHECKED_MONO = {}


def _validate_target_host(probe_type, host):
    s = (host or "").strip()
    if not s or len(s) > 220:
        raise ValueError("Host / URL không hợp lệ.")
    if probe_type == "http":
        if not s.startswith(("http://", "https://")):
            s = "https://" + s
        p = urlparse(s)
        if p.scheme not in ("http", "https") or not p.hostname:
            raise ValueError("URL phải bắt đầu bằng http:// hoặc https://")
        validate_host_or_ip(p.hostname)
        return s
    return validate_host_or_ip(s)


def _check_ssl_days(hostname, port=443, timeout=4):
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((hostname, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                cert = ssock.getpeercert()
                not_after = cert.get("notAfter")
                if not not_after:
                    return -1
                dt = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
                return int((dt - datetime.now(timezone.utc)).total_seconds() // 86400)
    except Exception:
        return -1


def probe_icmp(host, count=4, timeout=2):
    if not shutil.which("ping"):
        return {"ok": False, "rtt_ms": None, "rtt_min": None, "rtt_max": None, "jitter_ms": None, "loss_pct": 100.0, "status_code": 0, "ssl_days": -1, "detail": "Chưa có lệnh ping trên server"}
    c = max(1, min(10, int(count)))
    cmd = ["ping", "-n", "-c", str(c), "-W", str(max(1, int(timeout))), "-i", "0.2", host]
    try:
        res = subprocess.run(cmd, shell=False, capture_output=True, text=True, timeout=c * timeout + 6, errors="replace")
        out = res.stdout or ""
    except subprocess.TimeoutExpired:
        return {"ok": False, "rtt_ms": None, "rtt_min": None, "rtt_max": None, "jitter_ms": None, "loss_pct": 100.0, "status_code": 0, "ssl_days": -1, "detail": "Ping timeout"}

    m_loss = re.search(r"(\d+(?:\.\d+)?)%\s*packet loss", out, re.I)
    loss = float(m_loss.group(1)) if m_loss else (0.0 if res.returncode == 0 else 100.0)
    m_rtt = re.search(r"=\s*([\d.]+)/([\d.]+)/([\d.]+)(?:/([\d.]+))?\s*ms", out)
    if m_rtt:
        rmin, ravg, rmax = round(float(m_rtt.group(1)), 2), round(float(m_rtt.group(2)), 2), round(float(m_rtt.group(3)), 2)
        jit = round(float(m_rtt.group(4)), 2) if m_rtt.group(4) else round(max(0.0, rmax - rmin) / 2.0, 2)
        ok = loss < 100.0
        detail = f"RTT {ravg}ms (min {rmin} / max {rmax}) · Jitter {jit}ms · Loss {loss:.0f}%"
        return {"ok": ok, "rtt_ms": ravg, "rtt_min": rmin, "rtt_max": rmax, "jitter_ms": jit, "loss_pct": loss, "status_code": 0, "ssl_days": -1, "detail": detail}
    return {"ok": False, "rtt_ms": None, "rtt_min": None, "rtt_max": None, "jitter_ms": None, "loss_pct": 100.0, "status_code": 0, "ssl_days": -1, "detail": "100% packet loss (không phản hồi ICMP)"}


def probe_tcp(host, port, timeout=3):
    p = max(1, min(65535, int(port or 80)))
    t0 = time.monotonic()
    try:
        with socket.create_connection((host, p), timeout=timeout):
            ms = round((time.monotonic() - t0) * 1000.0, 2)
            ssl_d = _check_ssl_days(host, p, timeout=3) if p in (443, 8443, 636, 993, 995) else -1
            det = f"TCP:{p} mở ({ms}ms)" + (f" · SSL còn {ssl_d}d" if ssl_d >= 0 else "")
            return {"ok": True, "rtt_ms": ms, "rtt_min": ms, "rtt_max": ms, "jitter_ms": 0.0, "loss_pct": 0.0, "status_code": p, "ssl_days": ssl_d, "detail": det}
    except Exception as e:
        return {"ok": False, "rtt_ms": None, "rtt_min": None, "rtt_max": None, "jitter_ms": None, "loss_pct": 100.0, "status_code": 0, "ssl_days": -1, "detail": f"TCP:{p} lỗi ({str(e)[:90]})"}


def probe_http(url, timeout=5):
    u = url if url.startswith(("http://", "https://")) else "https://" + url
    parsed = urlparse(u)
    t0 = time.monotonic()
    ssl_days = -1
    if parsed.scheme == "https" and parsed.hostname:
        ssl_days = _check_ssl_days(parsed.hostname, parsed.port or 443, timeout=3)
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(u, headers={"User-Agent": "NetworkManager-Ping/3.2"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            code = int(resp.status)
            resp.read(256)
            ms = round((time.monotonic() - t0) * 1000.0, 2)
            ok = 200 <= code < 400
            det = f"HTTP {code} ({ms}ms)" + (f" · SSL còn {ssl_days}d" if ssl_days >= 0 else "")
            return {"ok": ok, "rtt_ms": ms, "rtt_min": ms, "rtt_max": ms, "jitter_ms": 0.0, "loss_pct": 0.0 if ok else 100.0, "status_code": code, "ssl_days": ssl_days, "detail": det}
    except urllib.error.HTTPError as e:
        ms = round((time.monotonic() - t0) * 1000.0, 2)
        det = f"HTTP {e.code} ({ms}ms)" + (f" · SSL còn {ssl_days}d" if ssl_days >= 0 else "")
        return {"ok": False, "rtt_ms": ms, "rtt_min": ms, "rtt_max": ms, "jitter_ms": 0.0, "loss_pct": 100.0, "status_code": int(e.code), "ssl_days": ssl_days, "detail": det}
    except Exception as e:
        return {"ok": False, "rtt_ms": None, "rtt_min": None, "rtt_max": None, "jitter_ms": None, "loss_pct": 100.0, "status_code": 0, "ssl_days": ssl_days, "detail": f"HTTP lỗi: {str(e)[:100]}"}


def probe_target(t):
    pt = (t.get("probe_type") or "icmp").lower()
    if pt == "tcp":
        res = probe_tcp(t["host"], t.get("port") or 443)
    elif pt == "http":
        res = probe_http(t["host"])
    else:
        res = probe_icmp(t["host"], count=4, timeout=2)

    warn_ms = float(t.get("warn_ms") or 80.0)
    crit_ms = float(t.get("crit_ms") or 200.0)
    warn_loss = float(t.get("warn_loss_pct") or 20.0)

    if not res["ok"]:
        status = "down"
    elif (res["loss_pct"] is not None and res["loss_pct"] >= warn_loss) or (res["rtt_ms"] is not None and res["rtt_ms"] >= crit_ms):
        status = "warn"
    elif res["rtt_ms"] is not None and res["rtt_ms"] >= warn_ms:
        status = "warn"
    else:
        status = "ok"
    res["status"] = status
    return res


def run_ping_cycle(force_all=False, target_id=None):
    if not PING_POLL_LOCK.acquire(blocking=False):
        return False, "Đang có lượt Ping Monitor chạy."
    t0 = time.monotonic()
    PING_STATE["running"] = True
    try:
        conn = get_conn()
        try:
            st = get_settings(conn)
            ret_days = max(1, min(365, int(st.get("ping_retention_days") or 30)))
            if target_id is not None:
                rows = [dict(r) for r in conn.execute("SELECT * FROM ping_targets WHERE id=?", (int(target_id),)).fetchall()]
            else:
                rows = [dict(r) for r in conn.execute("SELECT * FROM ping_targets WHERE enabled=1 ORDER BY group_name, id").fetchall()]
        finally:
            conn.close()

        now_m = time.monotonic()
        due = []
        for r in rows:
            iv = max(15, min(3600, int(r.get("interval_sec") or 60)))
            if force_all or target_id is not None or (now_m - _LAST_CHECKED_MONO.get(r["id"], 0.0)) >= iv:
                due.append(r)

        if not due:
            return True, "Chưa tới chu kỳ."

        ts_i, ts_str = int(time.time()), now_str()
        results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(12, len(due))) as ex:
            fmap = {ex.submit(probe_target, t): t for t in due}
            for fut in concurrent.futures.as_completed(fmap):
                t = fmap[fut]
                _LAST_CHECKED_MONO[t["id"]] = time.monotonic()
                try:
                    results.append((t, fut.result()))
                except Exception as e:
                    results.append((t, {"ok": False, "status": "down", "rtt_ms": None, "rtt_min": None, "rtt_max": None, "jitter_ms": None, "loss_pct": 100.0, "status_code": 0, "ssl_days": -1, "detail": str(e)[:120]}))

        ok_c = warn_c = down_c = 0
        sample_batch = []
        with DB_LOCK:
            conn = get_conn()
            try:
                for t, res in results:
                    if res["status"] == "ok": ok_c += 1
                    elif res["status"] == "warn": warn_c += 1
                    else: down_c += 1
                    conn.execute(
                        """UPDATE ping_targets SET last_status=?, last_rtt_ms=?, last_rtt_min=?, last_rtt_max=?,
                           last_jitter_ms=?, last_loss_pct=?, last_status_code=?, ssl_days_left=?, last_detail=?, last_checked_at=?
                           WHERE id=?""",
                        (res["status"], res["rtt_ms"], res["rtt_min"], res["rtt_max"],
                         res["jitter_ms"], res["loss_pct"], res["status_code"], res["ssl_days"],
                         res["detail"], ts_str, t["id"]),
                    )
                    sample_batch.append((t["id"], ts_i, 1 if res["ok"] else 0, res["rtt_ms"], res["rtt_min"], res["rtt_max"], res["jitter_ms"], res["loss_pct"], res["status_code"]))
                conn.commit()
            finally:
                conn.close()

        if sample_batch:
            with METRICS_DB_LOCK:
                mc = get_metrics_conn()
                try:
                    mc.executemany(
                        "INSERT OR REPLACE INTO ping_samples (target_id, ts, ok, rtt_ms, rtt_min, rtt_max, jitter_ms, loss_pct, status_code) VALUES (?,?,?,?,?,?,?,?,?)",
                        sample_batch,
                    )
                    cut_ts = ts_i - ret_days * 86400
                    mc.execute("DELETE FROM ping_samples WHERE ts < ?", (cut_ts,))
                    mc.commit()
                finally:
                    mc.close()

        dur = int((time.monotonic() - t0) * 1000)
        summary = f"OK {ok_c} · Cảnh báo {warn_c} · Down {down_c} ({dur}ms)"
        PING_STATE.update({"last_run_at": ts_str, "last_duration_ms": dur, "ok_count": ok_c, "warn_count": warn_c, "down_count": down_c, "last_summary": summary})
        cache_invalidate(("ping:",))
        try:
            from features.alerts import evaluate_alerts
            evaluate_alerts(scope="ping")
        except Exception as _ae:
            print(f"[PING-ALERT] {_ae}", flush=True)
        return True, summary
    finally:
        PING_STATE["running"] = False
        PING_POLL_LOCK.release()


def ping_scheduler_loop():
    time.sleep(8)
    while True:
        try:
            st = get_settings()
            if str(st.get("ping_enabled", "1")).strip() not in ("0", "false", "False"):
                run_ping_cycle(force_all=False)
        except Exception as _e:
            print(f"[PING-SCHEDULER] {_e}", flush=True)
        time.sleep(10)


def query_ping_overview():
    conn = get_conn()
    try:
        targets = [dict(r) for r in conn.execute("SELECT * FROM ping_targets ORDER BY group_name, name, id").fetchall()]
        mon_devs = [dict(r) for r in conn.execute("SELECT id, hostname, ip, role, location FROM devices WHERE enabled=1 ORDER BY role, hostname").fetchall()]
    finally:
        conn.close()

    now_ts = int(time.time())
    since_24h = now_ts - 86400
    since_7d = now_ts - 7 * 86400
    hb_map, up24_map, up7d_map = {}, {}, {}

    mc = get_metrics_conn()
    try:
        for r in mc.execute(
            "SELECT target_id, COUNT(*) AS tot, SUM(ok) AS oks, AVG(rtt_ms) AS avg_rtt, AVG(loss_pct) AS avg_loss "
            "FROM ping_samples WHERE ts >= ? GROUP BY target_id", (since_24h,)
        ).fetchall():
            tot = int(r["tot"] or 0)
            up24_map[r["target_id"]] = {
                "uptime_24h": round((int(r["oks"] or 0) * 100.0) / tot, 2) if tot else None,
                "avg_rtt_24h": round(float(r["avg_rtt"]), 1) if r["avg_rtt"] is not None else None,
                "avg_loss_24h": round(float(r["avg_loss"]), 1) if r["avg_loss"] is not None else None,
            }
        for r in mc.execute(
            "SELECT target_id, COUNT(*) AS tot, SUM(ok) AS oks FROM ping_samples WHERE ts >= ? GROUP BY target_id", (since_7d,)
        ).fetchall():
            tot = int(r["tot"] or 0)
            up7d_map[r["target_id"]] = round((int(r["oks"] or 0) * 100.0) / tot, 2) if tot else None
        for t in targets:
            tid = t["id"]
            hrows = mc.execute(
                "SELECT ts, ok, rtt_ms, jitter_ms, loss_pct FROM ping_samples WHERE target_id=? ORDER BY ts DESC LIMIT 36", (tid,)
            ).fetchall()
            hb_map[tid] = [
                {"ts": hr["ts"], "ok": hr["ok"], "rtt": hr["rtt_ms"], "jit": hr["jitter_ms"], "loss": hr["loss_pct"]}
                for hr in reversed(hrows)
            ]
    finally:
        mc.close()

    rtts_ok = []
    ok_c = warn_c = down_c = 0
    for t in targets:
        tid = t["id"]
        u24 = up24_map.get(tid) or {}
        t["uptime_24h"] = u24.get("uptime_24h")
        t["avg_rtt_24h"] = u24.get("avg_rtt_24h")
        t["avg_loss_24h"] = u24.get("avg_loss_24h")
        t["uptime_7d"] = up7d_map.get(tid)
        t["heartbeats"] = hb_map.get(tid) or []
        if t["enabled"]:
            if t["last_status"] == "ok": ok_c += 1
            elif t["last_status"] == "warn": warn_c += 1
            elif t["last_status"] == "down": down_c += 1
            if t.get("last_rtt_ms") is not None:
                rtts_ok.append(float(t["last_rtt_ms"]))

    return {
        "targets": targets,
        "summary": {
            "total": len(targets), "enabled": sum(1 for t in targets if t["enabled"]),
            "ok": ok_c, "warn": warn_c, "down": down_c,
            "avg_rtt_ms": round(sum(rtts_ok) / len(rtts_ok), 1) if rtts_ok else None,
        },
        "groups": sorted({t.get("group_name") or "Khác" for t in targets}),
        "monitored_devices": mon_devs,
        "ping_state": PING_STATE,
        "updated_at": now_str(),
    }


def query_ping_series(target_id, from_ts, to_ts, rng_label="24h"):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM ping_targets WHERE id=?", (int(target_id),)).fetchone()
    finally:
        conn.close()
    if not row:
        raise ValueError("Không tìm thấy đích Ping Monitor.")
    t = dict(row)
    dur = max(60, to_ts - from_ts)
    mc = get_metrics_conn()
    try:
        if dur <= 2 * 86400:
            rows = mc.execute(
                "SELECT ts, ok, rtt_ms, rtt_min, rtt_max, jitter_ms, loss_pct FROM ping_samples WHERE target_id=? AND ts >= ? AND ts <= ? ORDER BY ts",
                (int(target_id), from_ts, to_ts),
            ).fetchall()
            points = [
                {
                    "ts": r["ts"], "rtt_avg": r["rtt_ms"], "rtt_min": r["rtt_min"], "rtt_max": r["rtt_max"],
                    "jitter": r["jitter_ms"], "loss": r["loss_pct"], "oper": 1 if r["ok"] else 2,
                } for r in rows
            ]
            src = "raw"
        else:
            bsec = 300 if dur <= 8 * 86400 else 3600
            rows = mc.execute(
                "SELECT (ts / ?) * ? AS bts, AVG(rtt_ms) AS ra, MIN(rtt_min) AS rmn, MAX(rtt_max) AS rmx, "
                "AVG(jitter_ms) AS jt, AVG(loss_pct) AS ls, COUNT(*) AS cnt, SUM(ok) AS oks "
                "FROM ping_samples WHERE target_id=? AND ts >= ? AND ts <= ? GROUP BY bts ORDER BY bts",
                (bsec, bsec, int(target_id), from_ts, to_ts),
            ).fetchall()
            points = [
                {
                    "ts": r["bts"],
                    "rtt_avg": round(r["ra"], 2) if r["ra"] is not None else None,
                    "rtt_min": round(r["rmn"], 2) if r["rmn"] is not None else None,
                    "rtt_max": round(r["rmx"], 2) if r["rmx"] is not None else None,
                    "jitter": round(r["jt"], 2) if r["jt"] is not None else None,
                    "loss": round(r["ls"], 1) if r["ls"] is not None else None,
                    "oper": 1 if (r["oks"] or 0) > 0 else 2,
                    "up_ratio": round((r["oks"] or 0) / max(1, r["cnt"] or 1), 2),
                } for r in rows
            ]
            src = f"agg-{bsec}s"
    finally:
        mc.close()

    rtts = [p["rtt_avg"] for p in points if p["rtt_avg"] is not None]
    jits = [p["jitter"] for p in points if p["jitter"] is not None]
    losses = [p["loss"] for p in points if p["loss"] is not None]
    up_cnt = sum(1 for p in points if p["oper"] == 1)
    return {
        "target": t, "range": rng_label, "source": src, "from_ts": from_ts, "to_ts": to_ts, "points": points,
        "summary": {
            "samples": len(points),
            "uptime_pct": round(up_cnt * 100.0 / len(points), 2) if points else 0.0,
            "rtt_avg": round(sum(rtts) / len(rtts), 2) if rtts else None,
            "rtt_min": round(min(rtts), 2) if rtts else None,
            "rtt_max": round(max(rtts), 2) if rtts else None,
            "jitter_avg": round(sum(jits) / len(jits), 2) if jits else None,
            "loss_avg": round(sum(losses) / len(losses), 2) if losses else 0.0,
        },
    }


def upsert_ping_target(body, target_id=None):
    pt = str(body.get("probe_type") or "icmp").strip().lower()
    if pt not in ("icmp", "tcp", "http"):
        raise ValueError("Loại probe phải là icmp, tcp hoặc http.")
    host = _validate_target_host(pt, body.get("host"))
    name = str(body.get("name") or "").strip()[:80] or host
    port = max(0, min(65535, int(body.get("port") or (443 if pt == "tcp" else 0))))
    grp = str(body.get("group_name") or "Internet / DNS").strip()[:50] or "Internet / DNS"
    iv = max(15, min(3600, int(body.get("interval_sec") or 60)))
    w_ms = max(1.0, min(10000.0, float(body.get("warn_ms") or 80.0)))
    c_ms = max(w_ms, min(20000.0, float(body.get("crit_ms") or 200.0)))
    w_loss = max(1.0, min(100.0, float(body.get("warn_loss_pct") or 20.0)))
    en = 1 if body.get("enabled", True) else 0
    with DB_LOCK:
        conn = get_conn()
        try:
            if target_id:
                conn.execute(
                    """UPDATE ping_targets SET name=?, host=?, probe_type=?, port=?, group_name=?, interval_sec=?,
                       warn_ms=?, crit_ms=?, warn_loss_pct=?, enabled=? WHERE id=?""",
                    (name, host, pt, port, grp, iv, w_ms, c_ms, w_loss, en, int(target_id)),
                )
                saved_id = int(target_id)
            else:
                cur = conn.execute(
                    """INSERT INTO ping_targets (name, host, probe_type, port, group_name, interval_sec,
                       warn_ms, crit_ms, warn_loss_pct, enabled, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (name, host, pt, port, grp, iv, w_ms, c_ms, w_loss, en, now_str()),
                )
                saved_id = cur.lastrowid
            conn.commit()
        finally:
            conn.close()
    _LAST_CHECKED_MONO.pop(saved_id, None)
    return {"ok": True, "id": saved_id, "message": f"Đã lưu đích theo dõi: {name}"}


def delete_ping_target(target_id):
    tid = int(target_id)
    with DB_LOCK:
        conn = get_conn()
        try:
            conn.execute("DELETE FROM ping_targets WHERE id=?", (tid,))
            conn.execute("DELETE FROM alert_states WHERE target_id=?", (tid,))
            conn.commit()
        finally:
            conn.close()
    with METRICS_DB_LOCK:
        mc = get_metrics_conn()
        try:
            mc.execute("DELETE FROM ping_samples WHERE target_id=?", (tid,))
            mc.commit()
        finally:
            mc.close()
    _LAST_CHECKED_MONO.pop(tid, None)
    return {"ok": True, "message": "Đã xóa đích Ping Monitor."}


def import_devices_to_ping(device_ids):
    ids = [int(x) for x in (device_ids or []) if str(x).isdigit()]
    if not ids:
        raise ValueError("Chưa chọn thiết bị nào để thêm.")
    added = 0
    with DB_LOCK:
        conn = get_conn()
        try:
            existing = {(r["host"], r["probe_type"]) for r in conn.execute("SELECT host, probe_type FROM ping_targets").fetchall()}
            ph = ",".join("?" for _ in ids)
            devs = conn.execute(f"SELECT hostname, ip, role, location FROM devices WHERE id IN ({ph})", ids).fetchall()
            ts = now_str()
            for d in devs:
                if (d["ip"], "icmp") in existing:
                    continue
                grp = {"gateway": "Gateway / Firewall", "switch": "Switch mạng", "ap": "Wi-Fi AP", "nas": "NAS / Server"}.get(d["role"], "Thiết bị mạng")
                conn.execute(
                    "INSERT INTO ping_targets (name, host, probe_type, port, group_name, interval_sec, warn_ms, crit_ms, warn_loss_pct, enabled, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (d["hostname"], d["ip"], "icmp", 0, grp, 60, 50.0, 150.0, 15.0, 1, ts),
                )
                existing.add((d["ip"], "icmp"))
                added += 1
            conn.commit()
        finally:
            conn.close()
    return {"ok": True, "added": added, "message": f"Đã nhập {added} thiết bị vào Ping Monitor."}
