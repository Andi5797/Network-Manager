#!/usr/bin/env python3
"""Time-series metrics engine (metrics.db): Fast Poller 60s, multi-tier rollup, indexed Top/WAN/Sparklines."""
import concurrent.futures
from datetime import datetime
import math, os, shutil, time
from db import (
    FAST_COUNTERS, FAST_COUNTERS_LOCK, FAST_HEALTH_MODE, FAST_POLL_LOCK,
    FAST_STATE, METRICS_DB_LOCK, METRICS_DB_PATH,
    cache_get, cache_invalidate, cache_set,
    get_conn, get_metrics_conn, get_metrics_settings, get_settings, now_str,
)
from snmp_core import *
from pollers.common import collect_ap_health, collect_switch_health, valid_pct

def _local_utc_offset_sec():
    try:
        off = datetime.now().astimezone().utcoffset()
        return int(round(off.total_seconds())) if off is not None else 0
    except Exception:
        return 0



def _collect_fast_health(device, timeout=2):
    """Đọc nhanh CPU/RAM/Nhiệt độ/Sessions bằng profile OID đã cache theo device_id."""
    did = device["id"]
    role = device.get("role") or "switch"
    snmp_type = device.get("snmp_type") or "qbridge"
    prof = FAST_HEALTH_MODE.get(did)
    cpu, mem, temp, sess = None, None, None, None

    if role == "ap":
        ah = collect_ap_health(device, timeout, 0)
        v_st = bulk_walk_by_suffix(device, OID_UNIFI_VAP_NUM_STATIONS, timeout=timeout, retries=0)
        if v_st and not all(_is_int_snmp(t, v) for t, v in v_st.values()):
            v_st = bulk_walk_by_suffix(device, OID_UNIFI_VAP_NUM_STATIONS_ALT, timeout=timeout, retries=0)
        cl = sum(max(0, parse_int(v[1], 0)) for v in v_st.values()) if v_st else None
        return (ah["cpu_pct"] if ah["cpu_pct"] >= 0 else None,
                ah["mem_pct"] if ah["mem_pct"] >= 0 else None,
                ah["temp_c"] if ah["temp_c"] >= 0 else None, cl)

    if role == "nas":
        nh = collect_ap_health(device, timeout, 0)
        tr = snmp_get(device, [OID_SYNO_SYS_TEMP], timeout=timeout, retries=0, raise_on_error=False)
        t_v = parse_int(tr[0][2], -1) if tr else -1
        temp_n = float(t_v) if 0 < t_v < 130 else (nh["temp_c"] if nh["temp_c"] >= 0 else None)
        return (nh["cpu_pct"] if nh["cpu_pct"] >= 0 else None,
                nh["mem_pct"] if nh["mem_pct"] >= 0 else None,
                temp_n, None)

    if role == "gateway":
        rows = {o: v for o, _, v in snmp_get(device, [OID_FGT_CPU, OID_FGT_MEM_PCT, OID_FGT_SESSIONS], timeout=timeout, retries=0, raise_on_error=False)}
        if rows:
            cv = valid_pct(rows.get(OID_FGT_CPU))
            if cv >= 0: cpu = cv
            mv = valid_pct(rows.get(OID_FGT_MEM_PCT))
            if mv >= 0: mem = float(mv)
            sv = parse_int(rows.get(OID_FGT_SESSIONS), -1)
            if sv >= 0: sess = sv
            return cpu, mem, temp, sess
        fb = collect_switch_health(device, "qbridge", timeout, 0)
        return (fb["cpu_pct"] if fb["cpu_pct"] >= 0 else None,
                fb["mem_pct"] if fb["mem_pct"] >= 0 else None,
                fb["temp_c"] if fb["temp_c"] >= 0 else None, None)

    if prof is None:
        fb = collect_switch_health(device, snmp_type, timeout, 0)
        mode = {"cpu": "none", "mem": "none", "temp": "none"}
        if snmp_type == "cisco_ios":
            if walk_by_suffix(device, OID_CISCO_CPU_1M_REV, timeout=timeout, retries=0): mode["cpu"] = "ios_rev"
            elif walk_by_suffix(device, OID_CISCO_CPU_1M_OLD, timeout=timeout, retries=0): mode["cpu"] = "ios_old"
        if mode["cpu"] == "none":
            sb = snmp_get(device, [OID_CISCOSB_CPU_1M], timeout=timeout, retries=0, raise_on_error=False)
            if sb and valid_pct(sb[0][2]) >= 0: mode["cpu"] = "ciscosb"
            elif walk_by_suffix(device, OID_HR_PROC_LOAD, timeout=timeout, retries=0): mode["cpu"] = "hr"
        mn = walk_by_suffix(device, OID_CISCO_MEM_NAME, timeout=timeout, retries=0)
        if mn:
            pk = next((k for k, (_, v) in mn.items() if clean_str_val(v).lower() == "processor"), sorted(mn.keys(), key=lambda x: int(x) if x.isdigit() else 999)[0])
            mode["mem"] = f"cisco:{pk}"
        else:
            pm = walk_by_suffix(device, OID_CISCO_PROC_MEM_USED, timeout=timeout, retries=0)
            if pm: mode["mem"] = f"ios_proc:{sorted(pm.keys())[0]}"
            else:
                ram_idxs = [k for k, (_, v) in walk_by_suffix(device, OID_HR_STOR_TYPE, timeout=timeout, retries=0).items() if v.strip().lstrip(".") == OID_HR_STOR_RAM_TYPE.lstrip(".")]
                if ram_idxs:
                    hd = walk_by_suffix(device, OID_HR_STOR_DESCR, timeout=timeout, retries=0)
                    ram_idxs.sort(key=lambda k: 0 if any(w in clean_str_val(hd.get(k, ("", ""))[1]).lower() for w in ("physical", "ram", "system")) else 1)
                    mode["mem"] = f"hr:{ram_idxs[0]}"
        if walk_by_suffix(device, OID_CISCO_TEMP_VAL, timeout=timeout, retries=0): mode["temp"] = "cisco"
        elif any(parse_int(v, 0) == 8 for _, v in walk_by_suffix(device, OID_ENT_SENS_TYPE, timeout=timeout, retries=0).values()): mode["temp"] = "entsens"
        FAST_HEALTH_MODE[did] = mode
        return (fb["cpu_pct"] if fb["cpu_pct"] >= 0 else None,
                fb["mem_pct"] if fb["mem_pct"] >= 0 else None,
                fb["temp_c"] if fb["temp_c"] >= 0 else None, None)

    cm = prof.get("cpu", "none")
    if cm == "ios_rev":
        vals = [valid_pct(v[1]) for v in bulk_walk_by_suffix(device, OID_CISCO_CPU_1M_REV, timeout=timeout, retries=0).values() if valid_pct(v[1]) >= 0]
        if vals: cpu = max(vals)
    elif cm == "ios_old":
        vals = [valid_pct(v[1]) for v in bulk_walk_by_suffix(device, OID_CISCO_CPU_1M_OLD, timeout=timeout, retries=0).values() if valid_pct(v[1]) >= 0]
        if vals: cpu = max(vals)
    elif cm == "ciscosb":
        sb = snmp_get(device, [OID_CISCOSB_CPU_1M], timeout=timeout, retries=0, raise_on_error=False)
        if sb:
            cv = valid_pct(sb[0][2])
            if cv >= 0: cpu = cv
    elif cm == "hr":
        vals = [valid_pct(v[1]) for v in bulk_walk_by_suffix(device, OID_HR_PROC_LOAD, timeout=timeout, retries=0).values() if valid_pct(v[1]) >= 0]
        if vals: cpu = int(round(sum(vals) / len(vals)))

    mm = prof.get("mem", "none")
    if mm.startswith("cisco:"):
        pk = mm.split(":", 1)[1]
        mr = {o: v for o, _, v in snmp_get(device, [f"{OID_CISCO_MEM_USED}.{pk}", f"{OID_CISCO_MEM_FREE}.{pk}"], timeout=timeout, retries=0, raise_on_error=False)}
        u, fr = max(0, parse_int(mr.get(f"{OID_CISCO_MEM_USED}.{pk}"), 0)), max(0, parse_int(mr.get(f"{OID_CISCO_MEM_FREE}.{pk}"), 0))
        if u + fr > 0: mem = round((u / (u + fr)) * 100.0, 1)
    elif mm.startswith("ios_proc:"):
        pk = mm.split(":", 1)[1]
        mr = {o: v for o, _, v in snmp_get(device, [f"{OID_CISCO_PROC_MEM_USED}.{pk}", f"{OID_CISCO_PROC_MEM_FREE}.{pk}"], timeout=timeout, retries=0, raise_on_error=False)}
        u, fr = max(0, parse_int(mr.get(f"{OID_CISCO_PROC_MEM_USED}.{pk}"), 0)), max(0, parse_int(mr.get(f"{OID_CISCO_PROC_MEM_FREE}.{pk}"), 0))
        if u + fr > 0: mem = round((u / (u + fr)) * 100.0, 1)
    elif mm.startswith("hr:"):
        rk = mm.split(":", 1)[1]
        mr = {o: v for o, _, v in snmp_get(device, [f"{OID_HR_STOR_SIZE}.{rk}", f"{OID_HR_STOR_USED}.{rk}"], timeout=timeout, retries=0, raise_on_error=False)}
        sz, us = max(0, parse_int(mr.get(f"{OID_HR_STOR_SIZE}.{rk}"), 0)), max(0, parse_int(mr.get(f"{OID_HR_STOR_USED}.{rk}"), 0))
        if sz > 0: mem = round((us / sz) * 100.0, 1)

    tm = prof.get("temp", "none")
    if tm == "cisco":
        vt = [parse_int(v[1], -1) for v in bulk_walk_by_suffix(device, OID_CISCO_TEMP_VAL, timeout=timeout, retries=0).values() if 0 < parse_int(v[1], -1) < 130]
        if vt: temp = float(max(vt))
    elif tm == "entsens":
        c_keys = [k for k, (_, v) in bulk_walk_by_suffix(device, OID_ENT_SENS_TYPE, timeout=timeout, retries=0).items() if parse_int(v, 0) == 8]
        if c_keys:
            sc = bulk_walk_by_suffix(device, OID_ENT_SENS_SCALE, timeout=timeout, retries=0)
            pr = bulk_walk_by_suffix(device, OID_ENT_SENS_PREC, timeout=timeout, retries=0)
            va = bulk_walk_by_suffix(device, OID_ENT_SENS_VAL, timeout=timeout, retries=0)
            op = bulk_walk_by_suffix(device, OID_ENT_SENS_OPER, timeout=timeout, retries=0)
            temps = []
            for k in c_keys:
                if parse_int(op.get(k, ("", "1"))[1], 1) != 1: continue
                rv, pv, sv = parse_int(va.get(k, ("", "0"))[1], 0), max(0, min(6, parse_int(pr.get(k, ("", "0"))[1], 0))), parse_int(sc.get(k, ("", "9"))[1], 9)
                cv = (rv / (10 ** pv)) * (10 ** (sv - 9)) if 6 <= sv <= 12 else rv / (10 ** pv)
                if 0 < cv < 130: temps.append(cv)
            if temps: temp = round(max(temps), 1)
    return cpu, mem, temp, sess


def fast_poll_device(device, known_ports, timeout=2):
    """Thu thập nhanh counter 64-bit & trạng thái của TẤT CẢ cổng đã biết + CPU/RAM/Temp/Sessions."""
    did = device["id"]
    now_f = time.time(); ts = int(now_f)
    if_oper = bulk_walk_by_suffix(device, OID_IF_OPER, timeout=timeout, retries=0)
    if_hc_in = bulk_walk_by_suffix(device, OID_IF_HC_IN_OCTETS, timeout=timeout, retries=0)
    if_hc_out = bulk_walk_by_suffix(device, OID_IF_HC_OUT_OCTETS, timeout=timeout, retries=0)
    if (device.get("role") == "ap") and not if_hc_in:
        if_hc_in = bulk_walk_by_suffix(device, OID_IF_IN_OCTETS_32, timeout=timeout, retries=0)
        if_hc_out = bulk_walk_by_suffix(device, OID_IF_OUT_OCTETS_32, timeout=timeout, retries=0)
    cpu, mem, temp, sess = _collect_fast_health(device, timeout=timeout)

    poll_ok = 1 if (if_oper or if_hc_in or if_hc_out or cpu is not None or mem is not None or sess is not None) else 0
    if not poll_ok:
        return (did, ts, None, None, None, None, None, 0), []

    ports_up, port_rows = 0, []
    if known_ports and if_oper:
        for ifx, (k_spd, k_phys) in known_ports.items():
            sk = str(ifx)
            op = parse_int(if_oper[sk][1], 2) if sk in if_oper else None
            if op is None: continue
            if op == 1 and k_phys: ports_up += 1
            in_oct = parse_int(if_hc_in[sk][1], -1) if sk in if_hc_in else -1
            out_oct = parse_int(if_hc_out[sk][1], -1) if sk in if_hc_out else -1
            spd = int(k_spd or 0)
            in_bps = out_bps = dt_sec = None

            with FAST_COUNTERS_LOCK:
                prev = FAST_COUNTERS.get((did, ifx))
                if in_oct >= 0 and out_oct >= 0:
                    FAST_COUNTERS[(did, ifx)] = (in_oct, out_oct, now_f, op)

            if op == 1:
                if prev is not None and prev[3] == 1 and in_oct >= 0 and out_oct >= 0:
                    dt = now_f - prev[2]
                    if 5.0 <= dt <= 3600.0:
                        dt_sec = int(round(dt))
                        max_bps = (spd if spd > 0 else 100000) * 1_200_000
                        if in_oct >= prev[0]:
                            rin = int(((in_oct - prev[0]) * 8) / dt)
                            if 0 <= rin <= max_bps: in_bps = rin
                        if out_oct >= prev[1]:
                            rout = int(((out_oct - prev[1]) * 8) / dt)
                            if 0 <= rout <= max_bps: out_bps = rout
            else:
                in_bps, out_bps = 0, 0
                dt_sec = int(round(now_f - prev[2])) if (prev and 5.0 <= now_f - prev[2] <= 3600.0) else None

            port_rows.append((did, ifx, ts, in_bps, out_bps, op, spd if op == 1 else 0, dt_sec))

    return (did, ts, cpu, mem, temp, sess, ports_up if known_ports else None, 1), port_rows


def fast_poll_cycle():
    if not FAST_POLL_LOCK.acquire(blocking=False):
        return False, "Đang có phiên fast-poll khác chạy."
    t0 = time.time(); FAST_STATE["running"] = True
    try:
        conn = get_conn()
        try:
            timeout = max(2, min(4, int(get_settings(conn).get("snmp_timeout") or 3)))
            devs = [dict(r) for r in conn.execute("SELECT * FROM devices WHERE enabled=1 ORDER BY sort_order, id").fetchall()]
            ports_by_dev = {}
            for pr in conn.execute("SELECT device_id, if_index, speed_mbps, is_physical FROM ports").fetchall():
                ports_by_dev.setdefault(pr["device_id"], {})[pr["if_index"]] = (int(pr["speed_mbps"] or 0), int(pr["is_physical"] or 0))
        finally:
            conn.close()

        targets = [d for d in devs if has_credentials(d)]
        if not targets:
            FAST_STATE.update({"last_run_at": now_str(), "last_duration_ms": 0, "last_summary": "Chưa có thiết bị nào có SNMP."})
            return False, "Chưa có thiết bị nào có SNMP."

        dev_batch, port_batch, ok_cnt, err_cnt = [], [], 0, 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(targets))) as ex:
            fmap = {ex.submit(fast_poll_device, d, ports_by_dev.get(d["id"], {}), timeout): d for d in targets}
            for fut in concurrent.futures.as_completed(fmap):
                d = fmap[fut]
                try:
                    drow, prows = fut.result()
                    dev_batch.append(drow)
                    if prows: port_batch.extend(prows)
                    if drow[7] == 1: ok_cnt += 1
                    else: err_cnt += 1
                except Exception as e:
                    err_cnt += 1
                    dev_batch.append((d["id"], int(time.time()), None, None, None, None, None, 0))
                    print(f"[FAST-POLL] {d['hostname']}: {e}", flush=True)

        if dev_batch or port_batch:
            with METRICS_DB_LOCK:
                mc = get_metrics_conn()
                try:
                    if dev_batch:
                        mc.executemany("INSERT OR REPLACE INTO device_metrics (device_id, ts, cpu_pct, mem_pct, temp_c, session_count, ports_up, poll_ok) VALUES (?,?,?,?,?,?,?,?)", dev_batch)
                    if port_batch:
                        mc.executemany("INSERT OR REPLACE INTO port_metrics (device_id, if_index, ts, in_bps, out_bps, oper_status, speed_mbps, dt_sec) VALUES (?,?,?,?,?,?,?,?)", port_batch)
                    mc.commit()
                finally:
                    mc.close()

        dur = int((time.time() - t0) * 1000)
        summary = f"OK {ok_cnt}/{len(targets)} · {len(port_batch)} cổng · {dur}ms" + (f" · Lỗi {err_cnt}" if err_cnt else "")
        FAST_STATE.update({"last_run_at": now_str(), "last_duration_ms": dur, "ok_count": ok_cnt, "err_count": err_cnt, "last_summary": summary})
        cache_invalidate(("dash:", "wan:", "top:", "spark:", "mstatus"))
        return True, summary
    finally:
        FAST_STATE["running"] = False; FAST_POLL_LOCK.release()


def _bucket_floor(ts, bucket_sec, local_off=0):
    return ((ts + local_off) // bucket_sec) * bucket_sec - local_off if bucket_sec >= 86400 else (ts // bucket_sec) * bucket_sec


def _rollup_from_raw(mc, bucket_sec, since_ts, until_ts, local_off=0):
    bexpr = f"(((ts + {local_off}) / {bucket_sec}) * {bucket_sec} - {local_off})" if bucket_sec >= 86400 else f"((ts / {bucket_sec}) * {bucket_sec})"
    mc.execute(
        f"""INSERT OR REPLACE INTO device_metrics_rollup
            (device_id, bucket_sec, bucket_ts, cpu_avg, cpu_max, mem_avg, mem_max, temp_max, sess_avg, sess_max, samples, ok_samples)
            SELECT device_id, ?, {bexpr} AS bts, AVG(cpu_pct), MAX(cpu_pct), AVG(mem_pct), MAX(mem_pct), MAX(temp_c),
                   AVG(session_count), MAX(session_count), COUNT(*), SUM(CASE WHEN poll_ok=1 THEN 1 ELSE 0 END)
            FROM device_metrics WHERE ts >= ? AND ts < ? GROUP BY device_id, bts""",
        (bucket_sec, since_ts, until_ts),
    )
    mc.execute(
        f"""INSERT OR REPLACE INTO port_metrics_rollup
            (device_id, if_index, bucket_sec, bucket_ts, in_avg, in_max, out_avg, out_max, in_bytes, out_bytes, speed_mbps, samples, up_samples)
            SELECT device_id, if_index, ?, {bexpr} AS bts,
                   CAST(ROUND(AVG(CASE WHEN oper_status=1 AND in_bps IS NOT NULL THEN in_bps END)) AS INTEGER),
                   MAX(CASE WHEN oper_status=1 THEN in_bps END),
                   CAST(ROUND(AVG(CASE WHEN oper_status=1 AND out_bps IS NOT NULL THEN out_bps END)) AS INTEGER),
                   MAX(CASE WHEN oper_status=1 THEN out_bps END),
                   CAST(ROUND(SUM(CASE WHEN oper_status=1 AND in_bps IS NOT NULL AND dt_sec > 0 THEN (in_bps * 1.0 * dt_sec) / 8.0 ELSE 0 END)) AS INTEGER),
                   CAST(ROUND(SUM(CASE WHEN oper_status=1 AND out_bps IS NOT NULL AND dt_sec > 0 THEN (out_bps * 1.0 * dt_sec) / 8.0 ELSE 0 END)) AS INTEGER),
                   MAX(speed_mbps), COUNT(*), SUM(CASE WHEN oper_status=1 THEN 1 ELSE 0 END)
            FROM port_metrics WHERE ts >= ? AND ts < ? GROUP BY device_id, if_index, bts""",
        (bucket_sec, since_ts, until_ts),
    )


def _rollup_from_tier(mc, src_bucket, dst_bucket, since_ts, until_ts, local_off=0):
    bexpr = f"(((bucket_ts + {local_off}) / {dst_bucket}) * {dst_bucket} - {local_off})" if dst_bucket >= 86400 else f"((bucket_ts / {dst_bucket}) * {dst_bucket})"
    mc.execute(
        f"""INSERT OR REPLACE INTO device_metrics_rollup
            (device_id, bucket_sec, bucket_ts, cpu_avg, cpu_max, mem_avg, mem_max, temp_max, sess_avg, sess_max, samples, ok_samples)
            SELECT device_id, ?, {bexpr} AS bts,
                   SUM(CASE WHEN cpu_avg IS NOT NULL THEN cpu_avg * ok_samples ELSE 0 END) * 1.0 / NULLIF(SUM(CASE WHEN cpu_avg IS NOT NULL THEN ok_samples ELSE 0 END), 0),
                   MAX(cpu_max),
                   SUM(CASE WHEN mem_avg IS NOT NULL THEN mem_avg * ok_samples ELSE 0 END) * 1.0 / NULLIF(SUM(CASE WHEN mem_avg IS NOT NULL THEN ok_samples ELSE 0 END), 0),
                   MAX(mem_max), MAX(temp_max),
                   SUM(CASE WHEN sess_avg IS NOT NULL THEN sess_avg * ok_samples ELSE 0 END) * 1.0 / NULLIF(SUM(CASE WHEN sess_avg IS NOT NULL THEN ok_samples ELSE 0 END), 0),
                   MAX(sess_max), SUM(samples), SUM(ok_samples)
            FROM device_metrics_rollup WHERE bucket_sec = ? AND bucket_ts >= ? AND bucket_ts < ? GROUP BY device_id, bts""",
        (dst_bucket, src_bucket, since_ts, until_ts),
    )
    mc.execute(
        f"""INSERT OR REPLACE INTO port_metrics_rollup
            (device_id, if_index, bucket_sec, bucket_ts, in_avg, in_max, out_avg, out_max, in_bytes, out_bytes, speed_mbps, samples, up_samples)
            SELECT device_id, if_index, ?, {bexpr} AS bts,
                   CAST(ROUND(SUM(CASE WHEN in_avg IS NOT NULL THEN in_avg * 1.0 * up_samples ELSE 0 END) / NULLIF(SUM(CASE WHEN in_avg IS NOT NULL THEN up_samples ELSE 0 END), 0)) AS INTEGER),
                   MAX(in_max),
                   CAST(ROUND(SUM(CASE WHEN out_avg IS NOT NULL THEN out_avg * 1.0 * up_samples ELSE 0 END) / NULLIF(SUM(CASE WHEN out_avg IS NOT NULL THEN up_samples ELSE 0 END), 0)) AS INTEGER),
                   MAX(out_max),
                   SUM(COALESCE(in_bytes, 0)), SUM(COALESCE(out_bytes, 0)),
                   MAX(speed_mbps), SUM(samples), SUM(up_samples)
            FROM port_metrics_rollup WHERE bucket_sec = ? AND bucket_ts >= ? AND bucket_ts < ? GROUP BY device_id, if_index, bts""",
        (dst_bucket, src_bucket, since_ts, until_ts),
    )


def _prune_table_batched(mc, sql_del, params, max_batches=50):
    deleted = 0
    for _ in range(max_batches):
        cur = mc.execute(sql_del, params)
        rc = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
        deleted += rc; mc.commit()
        if rc == 0: break
        time.sleep(0.01)
    return deleted


def run_metrics_rollup_and_prune(now_ts=None, force=False):
    now_ts = int(now_ts if now_ts is not None else time.time())
    ms = get_metrics_settings(); local_off = _local_utc_offset_sec()
    del_raw = del_5m = del_1h = del_1d = 0

    with METRICS_DB_LOCK:
        mc = get_metrics_conn()
        try:
            meta = {r["key"]: r["value"] for r in mc.execute("SELECT key, value FROM metrics_meta").fetchall()}
            def _last(k, default_ts):
                if force: return default_ts
                try: return int(meta.get(k) or default_ts)
                except Exception: return default_ts

            end_5m = _bucket_floor(now_ts, 300, local_off)
            start_5m = max(_last("last_rollup_300", end_5m - 86400 * ms["metrics_raw_days"]) - 600, end_5m - 86400 * (ms["metrics_raw_days"] + 1))
            if end_5m > start_5m:
                _rollup_from_raw(mc, 300, start_5m, end_5m, local_off)
                mc.execute("INSERT OR REPLACE INTO metrics_meta VALUES ('last_rollup_300', ?)", (str(end_5m),)); mc.commit()

            end_1h = _bucket_floor(now_ts, 3600, local_off)
            start_1h = max(_last("last_rollup_3600", end_1h - 86400 * ms["metrics_5m_days"]) - 7200, end_1h - 86400 * (ms["metrics_5m_days"] + 2))
            if end_1h > start_1h:
                _rollup_from_tier(mc, 300, 3600, start_1h, end_1h, local_off)
                mc.execute("INSERT OR REPLACE INTO metrics_meta VALUES ('last_rollup_3600', ?)", (str(end_1h),)); mc.commit()

            end_1d = _bucket_floor(now_ts, 86400, local_off)
            start_1d = max(_last("last_rollup_86400", end_1d - 86400 * ms["metrics_1h_days"]) - 172800, end_1d - 86400 * (ms["metrics_1h_days"] + 2))
            if end_1d > start_1d:
                _rollup_from_tier(mc, 3600, 86400, start_1d, end_1d, local_off)
                mc.execute("INSERT OR REPLACE INTO metrics_meta VALUES ('last_rollup_86400', ?)", (str(end_1d),)); mc.commit()

            cut_raw = now_ts - ms["metrics_raw_days"] * 86400
            cut_5m = now_ts - ms["metrics_5m_days"] * 86400
            cut_1h = now_ts - ms["metrics_1h_days"] * 86400
            cut_1d = now_ts - ms["metrics_1d_days"] * 86400

            del_raw += _prune_table_batched(mc, "DELETE FROM device_metrics WHERE (device_id, ts) IN (SELECT device_id, ts FROM device_metrics WHERE ts < ? LIMIT 20000)", (cut_raw,))
            del_raw += _prune_table_batched(mc, "DELETE FROM port_metrics WHERE (device_id, if_index, ts) IN (SELECT device_id, if_index, ts FROM port_metrics WHERE ts < ? LIMIT 20000)", (cut_raw,))
            del_5m += _prune_table_batched(mc, "DELETE FROM device_metrics_rollup WHERE (device_id, bucket_sec, bucket_ts) IN (SELECT device_id, bucket_sec, bucket_ts FROM device_metrics_rollup WHERE bucket_sec=300 AND bucket_ts < ? LIMIT 20000)", (cut_5m,))
            del_5m += _prune_table_batched(mc, "DELETE FROM port_metrics_rollup WHERE (device_id, if_index, bucket_sec, bucket_ts) IN (SELECT device_id, if_index, bucket_sec, bucket_ts FROM port_metrics_rollup WHERE bucket_sec=300 AND bucket_ts < ? LIMIT 20000)", (cut_5m,))
            del_1h += _prune_table_batched(mc, "DELETE FROM device_metrics_rollup WHERE (device_id, bucket_sec, bucket_ts) IN (SELECT device_id, bucket_sec, bucket_ts FROM device_metrics_rollup WHERE bucket_sec=3600 AND bucket_ts < ? LIMIT 20000)", (cut_1h,))
            del_1h += _prune_table_batched(mc, "DELETE FROM port_metrics_rollup WHERE (device_id, if_index, bucket_sec, bucket_ts) IN (SELECT device_id, if_index, bucket_sec, bucket_ts FROM port_metrics_rollup WHERE bucket_sec=3600 AND bucket_ts < ? LIMIT 20000)", (cut_1h,))
            del_1d += _prune_table_batched(mc, "DELETE FROM device_metrics_rollup WHERE (device_id, bucket_sec, bucket_ts) IN (SELECT device_id, bucket_sec, bucket_ts FROM device_metrics_rollup WHERE bucket_sec=86400 AND bucket_ts < ? LIMIT 20000)", (cut_1d,))
            del_1d += _prune_table_batched(mc, "DELETE FROM port_metrics_rollup WHERE (device_id, if_index, bucket_sec, bucket_ts) IN (SELECT device_id, if_index, bucket_sec, bucket_ts FROM port_metrics_rollup WHERE bucket_sec=86400 AND bucket_ts < ? LIMIT 20000)", (cut_1d,))
            del_1d += _prune_table_batched(mc, "DELETE FROM port_error_metrics WHERE (device_id, if_index, ts) IN (SELECT device_id, if_index, ts FROM port_error_metrics WHERE ts < ? LIMIT 20000)", (cut_1d,))

            if (del_raw + del_5m + del_1h + del_1d) > 0:
                mc.execute("PRAGMA incremental_vacuum(200);")
            mc.execute("INSERT OR REPLACE INTO metrics_meta VALUES ('last_prune_ts', ?)", (str(now_ts),)); mc.commit()
        finally:
            mc.close()

    FAST_STATE["last_rollup_at"] = now_str()
    FAST_STATE["last_prune_summary"] = f"raw={del_raw}, 5m={del_5m}, 1h={del_1h}, 1d={del_1d} dòng"
    cache_invalidate(("dash:", "wan:", "top:", "spark:", "mstatus"))
    return {"ok": True, "deleted": {"raw": del_raw, "r5m": del_5m, "r1h": del_1h, "r1d": del_1d}, "last_rollup_at": FAST_STATE["last_rollup_at"]}


def metrics_scheduler_loop():
    time.sleep(10)
    last_fast = last_maint = 0.0
    while True:
        try:
            ms = get_metrics_settings()
            if ms["metrics_enabled"]:
                now_f = time.time()
                if now_f - last_fast >= ms["metrics_interval_sec"]:
                    last_fast = now_f; fast_poll_cycle()
                if now_f - last_maint >= 3600.0:
                    last_maint = now_f; run_metrics_rollup_and_prune()
        except Exception as _e:
            print(f"[METRICS-SCHEDULER] {_e}", flush=True)
        time.sleep(5)


def _parse_range_bounds(qs):
    now_ts = int(time.time())
    rng = (qs.get("range", ["24h"])[0] or "24h").strip().lower()
    rng_secs = {"1h": 3600, "6h": 21600, "24h": 86400, "1d": 86400, "7d": 604800, "30d": 2592000, "90d": 7776000, "1y": 31536000, "365d": 31536000}
    if qs.get("from") and qs.get("to"):
        try:
            ft, tt = int(float(qs["from"][0])), int(float(qs["to"][0]))
            if tt > ft > 0: return "custom", ft, tt, tt - ft
        except Exception: pass
    sec = rng_secs.get(rng, 86400)
    return (rng if rng in rng_secs else "24h"), now_ts - sec, now_ts, sec


def _percentile(values, pct=95.0):
    clean = sorted(v for v in values if v is not None)
    if not clean: return None
    return clean[max(0, min(len(clean) - 1, int(math.ceil((pct / 100.0) * len(clean))) - 1))]


def _pick_source_tier(dur_sec, ms):
    if dur_sec <= min(2 * 86400, ms["metrics_raw_days"] * 86400): return "raw", 0
    if dur_sec <= min(8 * 86400, ms["metrics_5m_days"] * 86400): return "5m", 300
    if dur_sec <= 100 * 86400: return "1h", 3600
    return "1d", 86400


def _fmt_port_raw_rows(rows):
    pts = []
    for r in rows:
        dt = r["dt_sec"] or 0; ib, ob = r["in_bps"], r["out_bps"]
        pts.append({
            "ts": r["ts"], "in_avg": ib, "in_max": ib, "out_avg": ob, "out_max": ob,
            "in_bytes": int(round(ib * dt / 8.0)) if (ib is not None and dt > 0 and r["oper_status"] == 1) else 0,
            "out_bytes": int(round(ob * dt / 8.0)) if (ob is not None and dt > 0 and r["oper_status"] == 1) else 0,
            "oper": r["oper_status"], "speed": r["speed_mbps"] or 0, "dt": dt, "up_ratio": 1.0 if r["oper_status"] == 1 else 0.0,
        })
    return pts


def _fmt_port_rollup_rows(rows, b_sec):
    return [{
        "ts": r["bts"], "in_avg": r["in_avg"], "in_max": r["in_max"], "out_avg": r["out_avg"], "out_max": r["out_max"],
        "in_bytes": r["in_bytes"] or 0, "out_bytes": r["out_bytes"] or 0,
        "oper": 1 if (r["up_samples"] or 0) > 0 else 2, "speed": r["speed_mbps"] or 0, "dt": b_sec,
        "up_ratio": round((r["up_samples"] or 0) / (r["samples"] or 1), 2) if (r["samples"] or 0) > 0 else 0.0,
    } for r in rows]


def query_port_series(dev_id, if_index, from_ts, to_ts, rng_label="24h"):
    ms = get_metrics_settings()
    src_name, b_sec = _pick_source_tier(max(60, to_ts - from_ts), ms)
    local_off = _local_utc_offset_sec(); points = []
    mc = get_metrics_conn()
    try:
        if src_name == "raw":
            points = _fmt_port_raw_rows(mc.execute("SELECT ts, in_bps, out_bps, oper_status, speed_mbps, dt_sec FROM port_metrics WHERE device_id=? AND if_index=? AND ts >= ? AND ts <= ? ORDER BY ts", (dev_id, if_index, from_ts, to_ts)).fetchall())
        else:
            bexpr = f"(((ts + {local_off}) / {b_sec}) * {b_sec} - {local_off})" if b_sec >= 86400 else f"((ts / {b_sec}) * {b_sec})"
            rows = mc.execute("SELECT bucket_ts AS bts, in_avg, in_max, out_avg, out_max, in_bytes, out_bytes, speed_mbps, samples, up_samples FROM port_metrics_rollup WHERE device_id=? AND if_index=? AND bucket_sec=? AND bucket_ts >= ? AND bucket_ts <= ? ORDER BY bucket_ts", (dev_id, if_index, b_sec, from_ts - b_sec, to_ts)).fetchall()
            raw_agg_sql = f"""SELECT {bexpr} AS bts,
                CAST(ROUND(AVG(CASE WHEN oper_status=1 AND in_bps IS NOT NULL THEN in_bps END)) AS INTEGER) AS in_avg,
                MAX(CASE WHEN oper_status=1 THEN in_bps END) AS in_max,
                CAST(ROUND(AVG(CASE WHEN oper_status=1 AND out_bps IS NOT NULL THEN out_bps END)) AS INTEGER) AS out_avg,
                MAX(CASE WHEN oper_status=1 THEN out_bps END) AS out_max,
                CAST(ROUND(SUM(CASE WHEN oper_status=1 AND in_bps IS NOT NULL AND dt_sec > 0 THEN (in_bps * 1.0 * dt_sec) / 8.0 ELSE 0 END)) AS INTEGER) AS in_bytes,
                CAST(ROUND(SUM(CASE WHEN oper_status=1 AND out_bps IS NOT NULL AND dt_sec > 0 THEN (out_bps * 1.0 * dt_sec) / 8.0 ELSE 0 END)) AS INTEGER) AS out_bytes,
                MAX(speed_mbps) AS speed_mbps, COUNT(*) AS samples, SUM(CASE WHEN oper_status=1 THEN 1 ELSE 0 END) AS up_samples
                FROM port_metrics WHERE device_id=? AND if_index=? AND ts >= ? AND ts <= ? GROUP BY bts ORDER BY bts"""
            if rows:
                points = _fmt_port_rollup_rows(rows, b_sec)
                last_bts = rows[-1]["bts"]
                if last_bts + b_sec < to_ts:
                    points.extend(_fmt_port_rollup_rows(mc.execute(raw_agg_sql, (dev_id, if_index, max(from_ts, last_bts + b_sec), to_ts)).fetchall(), b_sec))
            else:
                src_name = f"raw→{src_name}"
                points = _fmt_port_rollup_rows(mc.execute(raw_agg_sql, (dev_id, if_index, from_ts, to_ts)).fetchall(), b_sec)
    finally:
        mc.close()

    in_vals = [p["in_avg"] for p in points if p["in_avg"] is not None]
    out_vals = [p["out_avg"] for p in points if p["out_avg"] is not None]
    in_maxs = [p["in_max"] for p in points if p["in_max"] is not None]
    out_maxs = [p["out_max"] for p in points if p["out_max"] is not None]
    up_cnt = sum(1 for p in points if p["oper"] == 1)
    summary = {
        "samples": len(points),
        "in_avg": int(round(sum(in_vals) / len(in_vals))) if in_vals else 0, "in_max": int(max(in_maxs)) if in_maxs else 0,
        "in_p95": int(_percentile(in_vals, 95) or 0), "in_total_bytes": int(sum(p["in_bytes"] for p in points)),
        "out_avg": int(round(sum(out_vals) / len(out_vals))) if out_vals else 0, "out_max": int(max(out_maxs)) if out_maxs else 0,
        "out_p95": int(_percentile(out_vals, 95) or 0), "out_total_bytes": int(sum(p["out_bytes"] for p in points)),
        "uptime_pct": round(up_cnt * 100.0 / len(points), 1) if points else 0.0,
        "speed_mbps": max((p["speed"] for p in points if p["speed"]), default=0),
    }
    return {"range": rng_label, "source": src_name, "bucket_sec": b_sec, "from_ts": from_ts, "to_ts": to_ts, "points": points, "summary": summary}


def _fmt_dev_rollup_rows(rows):
    return [{
        "ts": r["bts"],
        "cpu_avg": round(r["cpu_avg"], 1) if r["cpu_avg"] is not None else None, "cpu_max": r["cpu_max"],
        "mem_avg": round(r["mem_avg"], 1) if r["mem_avg"] is not None else None, "mem_max": round(r["mem_max"], 1) if r["mem_max"] is not None else None,
        "temp_max": round(r["temp_max"], 1) if r["temp_max"] is not None else None,
        "sess_avg": int(round(r["sess_avg"])) if r["sess_avg"] is not None else None, "sess_max": r["sess_max"],
        "ports_up": None, "ok": 1 if (r["ok_samples"] or 0) > 0 else 0,
    } for r in rows]


def query_device_series(dev_id, from_ts, to_ts, rng_label="24h"):
    ms = get_metrics_settings()
    src_name, b_sec = _pick_source_tier(max(60, to_ts - from_ts), ms)
    local_off = _local_utc_offset_sec(); points = []
    mc = get_metrics_conn()
    try:
        if src_name == "raw":
            rows = mc.execute("SELECT ts, cpu_pct, mem_pct, temp_c, session_count, ports_up, poll_ok FROM device_metrics WHERE device_id=? AND ts >= ? AND ts <= ? ORDER BY ts", (dev_id, from_ts, to_ts)).fetchall()
            points = [{"ts": r["ts"], "cpu_avg": r["cpu_pct"], "cpu_max": r["cpu_pct"], "mem_avg": r["mem_pct"], "mem_max": r["mem_pct"], "temp_max": r["temp_c"], "sess_avg": r["session_count"], "sess_max": r["session_count"], "ports_up": r["ports_up"], "ok": r["poll_ok"]} for r in rows]
        else:
            bexpr = f"(((ts + {local_off}) / {b_sec}) * {b_sec} - {local_off})" if b_sec >= 86400 else f"((ts / {b_sec}) * {b_sec})"
            rows = mc.execute("SELECT bucket_ts AS bts, cpu_avg, cpu_max, mem_avg, mem_max, temp_max, sess_avg, sess_max, samples, ok_samples FROM device_metrics_rollup WHERE device_id=? AND bucket_sec=? AND bucket_ts >= ? AND bucket_ts <= ? ORDER BY bucket_ts", (dev_id, b_sec, from_ts - b_sec, to_ts)).fetchall()
            raw_agg_sql = f"""SELECT {bexpr} AS bts, AVG(cpu_pct) AS cpu_avg, MAX(cpu_pct) AS cpu_max,
                AVG(mem_pct) AS mem_avg, MAX(mem_pct) AS mem_max, MAX(temp_c) AS temp_max,
                AVG(session_count) AS sess_avg, MAX(session_count) AS sess_max,
                COUNT(*) AS samples, SUM(CASE WHEN poll_ok=1 THEN 1 ELSE 0 END) AS ok_samples
                FROM device_metrics WHERE device_id=? AND ts >= ? AND ts <= ? GROUP BY bts ORDER BY bts"""
            if rows:
                points = _fmt_dev_rollup_rows(rows)
                last_bts = rows[-1]["bts"]
                if last_bts + b_sec < to_ts:
                    points.extend(_fmt_dev_rollup_rows(mc.execute(raw_agg_sql, (dev_id, max(from_ts, last_bts + b_sec), to_ts)).fetchall()))
            else:
                src_name = f"raw→{src_name}"
                points = _fmt_dev_rollup_rows(mc.execute(raw_agg_sql, (dev_id, from_ts, to_ts)).fetchall())
    finally:
        mc.close()

    def _s(ka, km):
        av = [p[ka] for p in points if p[ka] is not None]; mx = [p[km] for p in points if p[km] is not None]
        return {"avg": round(sum(av) / len(av), 1) if av else None, "max": round(max(mx), 1) if mx else None, "min": round(min(av), 1) if av else None}
    return {"range": rng_label, "source": src_name, "bucket_sec": b_sec, "from_ts": from_ts, "to_ts": to_ts, "points": points, "summary": {"samples": len(points), "cpu": _s("cpu_avg", "cpu_max"), "mem": _s("mem_avg", "mem_max"), "sess": _s("sess_avg", "sess_max")}}




def downsample_points(points, max_pts=180):
    """Giảm mật độ mảng điểm biểu đồ để thu gọn JSON cho Dashboard (giữ nguyên điểm đầu & cuối)."""
    n = len(points)
    if not max_pts or n <= max_pts:
        return points
    step = (n - 1) / float(max_pts - 1)
    out, last_i = [], -1
    for k in range(max_pts):
        idx = int(round(k * step))
        if idx != last_i and idx < n:
            out.append(points[idx])
            last_i = idx
    return out


def query_sparklines(hours=24, device_id=None):
    ckey = f"spark:{hours}:{device_id or 'all'}"
    cached = cache_get(ckey, 30)
    if cached is not None:
        return cached
    since = int(time.time()) - hours * 3600
    bsec = max(600, (hours * 3600) // 32)
    out = {}
    mc = get_metrics_conn()
    try:
        if device_id:
            rows = mc.execute(
                "SELECT (ts / ?) * ? AS bts, AVG(cpu_pct) AS c, AVG(mem_pct) AS m, AVG(session_count) AS s "
                "FROM device_metrics WHERE device_id=? AND ts >= ? GROUP BY bts ORDER BY bts",
                (bsec, bsec, int(device_id), since),
            ).fetchall()
            out[str(device_id)] = {
                "cpu": [round(r["c"], 1) if r["c"] is not None else None for r in rows],
                "mem": [round(r["m"], 1) if r["m"] is not None else None for r in rows],
                "sess": [int(round(r["s"])) if r["s"] is not None else None for r in rows],
            }
        else:
            rows = mc.execute(
                "SELECT device_id, (ts / ?) * ? AS bts, AVG(cpu_pct) AS c, AVG(mem_pct) AS m, AVG(session_count) AS s "
                "FROM device_metrics WHERE ts >= ? GROUP BY device_id, bts ORDER BY device_id, bts",
                (bsec, bsec, since),
            ).fetchall()
            for r in rows:
                sk = str(r["device_id"])
                ent = out.setdefault(sk, {"cpu": [], "mem": [], "sess": []})
                ent["cpu"].append(round(r["c"], 1) if r["c"] is not None else None)
                ent["mem"].append(round(r["m"], 1) if r["m"] is not None else None)
                ent["sess"].append(int(round(r["s"])) if r["s"] is not None else None)
    finally:
        mc.close()
    return cache_set(ckey, out)


def query_wan_summary(from_ts, to_ts, rng_label="24h", max_points=0):
    use_cache = rng_label != "custom"
    ckey = f"wan:{rng_label}:{max_points}"
    if use_cache:
        cached = cache_get(ckey, 20)
        if cached is not None:
            return cached

    conn = get_conn()
    try:
        gws = [dict(r) for r in conn.execute("SELECT * FROM devices WHERE role='gateway' AND enabled=1 ORDER BY id").fetchall()]
        hidden_keys = {r["link_key"] for r in conn.execute("SELECT link_key FROM topo_hidden_links").fetchall()}
        wan_meta_map = {r["wan_key"]: dict(r) for r in conn.execute("SELECT * FROM topo_wan_meta").fetchall()}
        wan_items, excluded_items = [], []
        for gw in gws:
            gw_mem = set()
            pr_all = [dict(r) for r in conn.execute("SELECT * FROM ports WHERE device_id=? ORDER BY if_index", (gw["id"],)).fetchall()]
            for p in pr_all:
                if p.get("is_lag") and p.get("member_ports"):
                    for mn in p["member_ports"].split(","):
                        if mn.strip():
                            gw_mem.add(mn.strip().lower())
            for p in pr_all:
                if is_wan_gateway_port(p, gw_mem):
                    wkey = f"wan_{gw['id']}_{p['if_index']}"
                    lkey = f"wan:{gw['id']}:{p['if_index']}"
                    wm = wan_meta_map.get(wkey, {})
                    is_hidden = (lkey in hidden_keys) or bool(int(wm.get("hidden") or 0))
                    alias = (p.get("description") or "").strip()
                    cname = (wm.get("cloud_name") or "").strip()
                    if cname:
                        lbl = cname if p["name"].lower() in cname.lower() else f"{cname} ({p['name']})"
                    else:
                        lbl = f"{alias} ({p['name']})" if (alias and alias.lower() != p["name"].lower()) else p["name"]
                    gw_ip_disp = (wm.get("gateway_ip") or "").strip() or (p.get("ip_addr") or "")
                    item = {
                        "device_id": gw["id"], "hostname": gw["hostname"], "if_index": p["if_index"],
                        "name": p["name"], "label": lbl, "cloud_name": cname or alias or p["name"],
                        "wan_key": wkey, "link_key": lkey, "hidden": is_hidden,
                        "oper_status": int(p.get("oper_status") or 2),
                        "speed_mbps": int(p.get("speed_mbps") or 0), "ip_addr": gw_ip_disp,
                    }
                    if is_hidden:
                        excluded_items.append(item)
                    else:
                        wan_items.append(item)
    finally:
        conn.close()

    raw_series, tot_in_by_ts, tot_out_by_ts = [], {}, {}
    tot_in_bytes = tot_out_bytes = 0
    source_used = "raw"
    for it in wan_items:
        qs = query_port_series(it["device_id"], it["if_index"], from_ts, to_ts, rng_label)
        source_used = qs["source"]
        pts_raw = qs["points"]
        tot_in_bytes += qs["summary"]["in_total_bytes"]
        tot_out_bytes += qs["summary"]["out_total_bytes"]
        for p in pts_raw:
            t = p["ts"]
            if p["in_avg"] is not None:
                tot_in_by_ts[t] = tot_in_by_ts.get(t, 0) + p["in_avg"]
            if p["out_avg"] is not None:
                tot_out_by_ts[t] = tot_out_by_ts.get(t, 0) + p["out_avg"]
        raw_series.append((it, qs, pts_raw))

    all_ts = sorted(set(tot_in_by_ts) | set(tot_out_by_ts))
    total_pts_full = [{"ts": t, "in_avg": tot_in_by_ts.get(t, 0), "out_avg": tot_out_by_ts.get(t, 0)} for t in all_ts]
    ti_vals, to_vals = [p["in_avg"] for p in total_pts_full], [p["out_avg"] for p in total_pts_full]
    keep_ts = set(downsample_points(all_ts, max_points)) if (max_points and len(all_ts) > max_points) else None
    total_pts_out = [p for p in total_pts_full if p["ts"] in keep_ts] if keep_ts is not None else total_pts_full

    series = []
    for it, qs, pts_raw in raw_series:
        if keep_ts is not None:
            pts_out = [{"ts": p["ts"], "in_avg": p["in_avg"], "out_avg": p["out_avg"]} for p in pts_raw if p["ts"] in keep_ts]
        elif max_points:
            pts_out = [{"ts": p["ts"], "in_avg": p["in_avg"], "out_avg": p["out_avg"]} for p in pts_raw]
        else:
            pts_out = pts_raw
        series.append({
            "device_id": it["device_id"], "if_index": it["if_index"], "label": it["label"],
            "cloud_name": it["cloud_name"], "wan_key": it["wan_key"], "link_key": it["link_key"],
            "name": it["name"], "ip_addr": it["ip_addr"], "oper_status": it["oper_status"],
            "speed_mbps": it["speed_mbps"], "summary": qs["summary"], "points": pts_out,
        })
    res = {
        "range": rng_label, "source": source_used, "from_ts": from_ts, "to_ts": to_ts,
        "wans": series, "excluded_wans": excluded_items, "total_points": total_pts_out,
        "total_summary": {
            "in_avg": int(round(sum(ti_vals) / len(ti_vals))) if ti_vals else 0,
            "in_max": int(max(ti_vals)) if ti_vals else 0,
            "in_p95": int(_percentile(ti_vals, 95) or 0), "in_total_bytes": int(tot_in_bytes),
            "out_avg": int(round(sum(to_vals) / len(to_vals))) if to_vals else 0,
            "out_max": int(max(to_vals)) if to_vals else 0,
            "out_p95": int(_percentile(to_vals, 95) or 0), "out_total_bytes": int(tot_out_bytes),
        },
    }
    return cache_set(ckey, res) if use_cache else res


def _query_port_agg_fast(mc, from_ts, to_ts, dur_sec, ms):
    """Tối ưu v3.0: Tính tổng GB & Peak bps cho mọi cổng trong 1 lần quét duy nhất.
    Với khoảng >= 6h, đọc port_metrics_rollup (5m/1h/1d) qua idx_pmr_bucket_ts + phần đuôi raw gần nhất."""
    agg = {}
    src_name = "raw"

    def _merge(rows):
        for r in rows:
            k = (r["device_id"], r["if_index"])
            tb, ib, ob, pk, sp = int(r["tot_bytes"] or 0), int(r["in_bytes"] or 0), int(r["out_bytes"] or 0), int(r["peak_bps"] or 0), int(r["speed_mbps"] or 0)
            cur = agg.get(k)
            if cur is None:
                agg[k] = [tb, ib, ob, pk, sp]
            else:
                cur[0] += tb; cur[1] += ib; cur[2] += ob
                if pk > cur[3]: cur[3] = pk
                if sp > cur[4]: cur[4] = sp

    b_sec = 0
    if dur_sec >= 6 * 3600:
        if dur_sec <= min(8 * 86400, ms["metrics_5m_days"] * 86400):
            b_sec, src_name = 300, "5m"
        elif dur_sec <= 100 * 86400:
            b_sec, src_name = 3600, "1h"
        else:
            b_sec, src_name = 86400, "1d"

    raw_start = from_ts
    if b_sec > 0:
        max_row = mc.execute(
            "SELECT MAX(bucket_ts) AS mx FROM port_metrics_rollup WHERE bucket_sec=? AND bucket_ts >= ? AND bucket_ts <= ?",
            (b_sec, from_ts - b_sec, to_ts),
        ).fetchone()
        max_bts = max_row["mx"] if (max_row and max_row["mx"] is not None) else None
        if max_bts is not None:
            r_rows = mc.execute(
                """SELECT device_id, if_index,
                          SUM(COALESCE(in_bytes,0)+COALESCE(out_bytes,0)) AS tot_bytes,
                          SUM(COALESCE(in_bytes,0)) AS in_bytes,
                          SUM(COALESCE(out_bytes,0)) AS out_bytes,
                          MAX(MAX(COALESCE(in_max,0), COALESCE(out_max,0))) AS peak_bps,
                          MAX(speed_mbps) AS speed_mbps
                   FROM port_metrics_rollup
                   WHERE bucket_sec=? AND bucket_ts >= ? AND bucket_ts <= ?
                   GROUP BY device_id, if_index""",
                (b_sec, from_ts, max_bts),
            ).fetchall()
            _merge(r_rows)
            raw_start = max_bts + b_sec
        else:
            src_name = "raw"

    if raw_start <= to_ts:
        raw_rows = mc.execute(
            """SELECT device_id, if_index,
                      CAST(ROUND(SUM(CASE WHEN oper_status=1 AND dt_sec > 0 THEN ((COALESCE(in_bps,0)+COALESCE(out_bps,0)) * 1.0 * dt_sec)/8.0 ELSE 0 END)) AS INTEGER) AS tot_bytes,
                      CAST(ROUND(SUM(CASE WHEN oper_status=1 AND dt_sec > 0 THEN (COALESCE(in_bps,0) * 1.0 * dt_sec)/8.0 ELSE 0 END)) AS INTEGER) AS in_bytes,
                      CAST(ROUND(SUM(CASE WHEN oper_status=1 AND dt_sec > 0 THEN (COALESCE(out_bps,0) * 1.0 * dt_sec)/8.0 ELSE 0 END)) AS INTEGER) AS out_bytes,
                      MAX(CASE WHEN oper_status=1 THEN MAX(COALESCE(in_bps,0), COALESCE(out_bps,0)) ELSE 0 END) AS peak_bps,
                      MAX(speed_mbps) AS speed_mbps
               FROM port_metrics
               WHERE ts >= ? AND ts <= ?
               GROUP BY device_id, if_index""",
            (raw_start, to_ts),
        ).fetchall()
        _merge(raw_rows)
    return src_name, agg


def query_top_ports_both(from_ts, to_ts, limit=15, devs=None, pmap=None, cache_tag=""):
    if cache_tag:
        cached = cache_get(f"top:both:{cache_tag}:{limit}", 30)
        if cached is not None:
            return cached
    ms = get_metrics_settings()
    if devs is None or pmap is None:
        conn = get_conn()
        try:
            devs = {r["id"]: dict(r) for r in conn.execute("SELECT id, hostname, ip, role, location, model FROM devices").fetchall()}
            pmap = {(r["device_id"], r["if_index"]): dict(r) for r in conn.execute("SELECT device_id, if_index, name, description, speed_mbps, media_type, is_lag, is_uplink FROM ports").fetchall()}
        finally:
            conn.close()
    mc = get_metrics_conn()
    try:
        src_name, agg = _query_port_agg_fast(mc, from_ts, to_ts, max(60, to_ts - from_ts), ms)
    finally:
        mc.close()

    enriched = []
    for (did, ifx), (tb, ib, ob, pk, sp) in agg.items():
        if tb <= 0 and pk <= 0:
            continue
        d = devs.get(did); p = pmap.get((did, ifx))
        if not d or not p:
            continue
        enriched.append({
            "device_id": did, "hostname": d["hostname"], "if_index": ifx,
            "port_name": p["name"], "description": p.get("description") or "",
            "media_type": p.get("media_type") or "",
            "is_lag": int(p.get("is_lag") or 0), "is_uplink": int(p.get("is_uplink") or 0),
            "speed_mbps": int(sp or p.get("speed_mbps") or 0),
            "in_bytes": ib, "out_bytes": ob, "total_bytes": tb, "peak_bps": pk,
        })
    top_gb = sorted(enriched, key=lambda x: x["total_bytes"], reverse=True)[:limit]
    top_peak = sorted(enriched, key=lambda x: x["peak_bps"], reverse=True)[:limit]
    res = {"source": src_name, "top_gb": top_gb, "top_peak": top_peak}
    return cache_set(f"top:both:{cache_tag}:{limit}", res) if cache_tag else res


def query_top_metrics(kind, from_ts, to_ts, limit=10, rng_label=""):
    use_cache = bool(rng_label and rng_label != "custom")
    ckey = f"top:{kind}:{rng_label}:{limit}"
    if use_cache:
        cached = cache_get(ckey, 30)
        if cached is not None:
            return cached

    if kind in ("port_gb", "port_peak"):
        both = query_top_ports_both(from_ts, to_ts, limit=limit, cache_tag=(rng_label if use_cache else ""))
        res = {"kind": kind, "source": both["source"], "from_ts": from_ts, "to_ts": to_ts, "items": both["top_gb"] if kind == "port_gb" else both["top_peak"]}
        return cache_set(ckey, res) if use_cache else res

    ms = get_metrics_settings()
    src_name, b_sec = _pick_source_tier(max(60, to_ts - from_ts), ms)
    conn = get_conn()
    try:
        devs = {r["id"]: dict(r) for r in conn.execute("SELECT id, hostname, ip, role, location, model FROM devices").fetchall()}
    finally:
        conn.close()

    items = []
    mc = get_metrics_conn()
    try:
        col_a, rcol_a, rcol_m = ("cpu_pct", "cpu_avg", "cpu_max") if kind == "cpu" else ("mem_pct", "mem_avg", "mem_max")
        if src_name == "raw":
            rows = mc.execute(f"SELECT device_id, AVG({col_a}) AS v_avg, MAX({col_a}) AS v_max, COUNT(*) AS cnt FROM device_metrics WHERE ts >= ? AND ts <= ? AND {col_a} IS NOT NULL GROUP BY device_id ORDER BY v_avg DESC LIMIT ?", (from_ts, to_ts, limit)).fetchall()
        else:
            rows = mc.execute(f"SELECT device_id, AVG({rcol_a}) AS v_avg, MAX({rcol_m}) AS v_max, SUM(samples) AS cnt FROM device_metrics_rollup WHERE bucket_sec=? AND bucket_ts >= ? AND bucket_ts <= ? AND {rcol_a} IS NOT NULL GROUP BY device_id ORDER BY v_avg DESC LIMIT ?", (b_sec, from_ts - b_sec, to_ts, limit)).fetchall()
            if not rows:
                src_name = "raw"
                rows = mc.execute(f"SELECT device_id, AVG({col_a}) AS v_avg, MAX({col_a}) AS v_max, COUNT(*) AS cnt FROM device_metrics WHERE ts >= ? AND ts <= ? AND {col_a} IS NOT NULL GROUP BY device_id ORDER BY v_avg DESC LIMIT ?", (from_ts, to_ts, limit)).fetchall()
        for r in rows:
            d = devs.get(r["device_id"])
            if d:
                items.append({"device_id": r["device_id"], "hostname": d["hostname"], "ip": d["ip"], "role": d["role"], "location": d["location"], "avg": round(r["v_avg"], 1), "max": round(r["v_max"], 1), "samples": r["cnt"]})
    finally:
        mc.close()
    res = {"kind": kind, "source": src_name, "from_ts": from_ts, "to_ts": to_ts, "items": items}
    return cache_set(ckey, res) if use_cache else res


def get_metrics_db_status(force_counts=False):
    sz_db = os.path.getsize(METRICS_DB_PATH) if os.path.exists(METRICS_DB_PATH) else 0
    sz_wal = os.path.getsize(METRICS_DB_PATH + "-wal") if os.path.exists(METRICS_DB_PATH + "-wal") else 0
    counts = None if force_counts else cache_get("mstatus:counts", 60)
    if counts is None:
        counts = {"device_raw": 0, "port_raw": 0, "device_rollup": 0, "port_rollup": 0}
        if os.path.exists(METRICS_DB_PATH):
            mc = get_metrics_conn()
            try:
                counts["device_raw"] = mc.execute("SELECT COUNT(*) FROM device_metrics").fetchone()[0]
                counts["port_raw"] = mc.execute("SELECT COUNT(*) FROM port_metrics").fetchone()[0]
                counts["device_rollup"] = mc.execute("SELECT COUNT(*) FROM device_metrics_rollup").fetchone()[0]
                counts["port_rollup"] = mc.execute("SELECT COUNT(*) FROM port_metrics_rollup").fetchone()[0]
            except Exception:
                pass
            finally:
                mc.close()
        cache_set("mstatus:counts", counts)
    return {
        "db_path": METRICS_DB_PATH, "db_bytes": sz_db, "wal_bytes": sz_wal, "total_bytes": sz_db + sz_wal,
        "counts": counts, "fast_state": FAST_STATE, "settings": get_metrics_settings(),
        "has_snmpbulkwalk": bool(shutil.which("snmpbulkwalk")),
    }


def delete_device_metrics(dev_id):
    with FAST_COUNTERS_LOCK:
        for k in [k for k in FAST_COUNTERS if k[0] == dev_id]:
            FAST_COUNTERS.pop(k, None)
    FAST_HEALTH_MODE.pop(dev_id, None)
    cache_invalidate()
    if not os.path.exists(METRICS_DB_PATH):
        return
    with METRICS_DB_LOCK:
        mc = get_metrics_conn()
        try:
            for tbl in ("device_metrics", "port_metrics", "device_metrics_rollup", "port_metrics_rollup", "port_error_metrics"):
                mc.execute(f"DELETE FROM {tbl} WHERE device_id=?", (dev_id,))
            mc.commit()
        finally:
            mc.close()
