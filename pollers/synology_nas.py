#!/usr/bin/env python3
"""Synology NAS SNMP poller (SYNOLOGY-SYSTEM/DISK/RAID-MIB + anti-false-positive disk tracker)."""
import json, re, time
from db import DB_LOCK, get_conn, get_settings, now_str
from snmp_core import *
from pollers.common import (
    collect_ap_health, collect_port_error_counters, compute_port_error_deltas,
    diagnose_port_l1_l2, _record_port_error_deltas,
)

SYNO_DISK_STATUS_MAP = {
    1: "Normal", 2: "Initialized", 3: "Not Initialized",
    4: "System Partition Failed", 5: "Crashed",
}
SYNO_DISK_HEALTH_MAP = {
    1: "Normal", 2: "Warning", 3: "Critical", 4: "Failing",
}
SYNO_RAID_STATUS_MAP = {
    1: "Normal", 2: "Repairing", 3: "Migrating", 4: "Expanding",
    5: "Deleting", 6: "Creating", 7: "Syncing", 8: "Parity Checking",
    9: "Assembling", 10: "Canceling", 11: "Degraded", 12: "Crashed",
    13: "Data Scrubbing", 14: "Deploying", 15: "Undeploying",
    16: "Mount Cache", 17: "Unmount Cache", 18: "Expanding SHR",
    19: "Convert SHR to Pool", 20: "Migrate SHR1 to SHR2", 21: "Unknown",
}
SYNO_UPGRADE_MAP = {
    1: "Có bản cập nhật mới", 2: "Đã mới nhất", 3: "Đang kiểm tra",
    4: "Mất kết nối", 5: "Khác",
}


def _evaluate_synology_disks(disks, prev_nas_info=None, now_epoch=None, ts_str=None, safe_window_days=7):
    """Đánh giá sức khỏe từng ổ cứng Synology theo cơ chế chống false-positive:
    - Lưu baseline & lịch sử biến động (disk_events) cho các bộ đếm cộng dồn (Reconnect, Bad Sector, ID Fail).
    - Reconnect (diskRetry) cũ nhỏ (1..9) đứng yên quá ngưỡng thời gian an toàn, hoặc phát sinh đơn lẻ ≤2
      chỉ ghi nhận vào lịch sử theo dõi, KHÔNG bật cảnh báo vàng giả.
    - Cảnh báo ngay khi trạng thái/sức khỏe DSM bất thường, nhiệt độ cao, SSD yếu, hoặc bộ đếm tăng mới vượt ngưỡng."""
    now_epoch = float(now_epoch if now_epoch is not None else time.time())
    ts_str = ts_str or now_str()
    safe_days = max(1, min(365, int(safe_window_days or 7)))
    safe_sec = safe_days * 86400.0

    prev_info = prev_nas_info if isinstance(prev_nas_info, dict) else {}
    prev_tracker = prev_info.get("disk_tracker") if isinstance(prev_info.get("disk_tracker"), dict) else {}
    events = list(prev_info.get("disk_events") or [])
    new_tracker = {}
    new_events = []

    def _add_event(disk_name, metric, old_v, new_v, delta, kind, level, note):
        new_events.append({
            "ts": int(now_epoch),
            "time": ts_str,
            "disk": disk_name,
            "metric": metric,
            "old": old_v,
            "new": new_v,
            "delta": delta,
            "kind": kind,
            "level": level,
            "note": note,
        })

    for d in disks:
        dkey = f"{d['index']}:{d['id']}"
        pt = prev_tracker.get(dkey)
        is_baseline = pt is None
        cur_r, cur_b, cur_i = int(d["retry_count"] or 0), int(d["bad_sectors"] or 0), int(d["identify_fail"] or 0)

        if is_baseline:
            last_r_ts, last_r_at = 0.0, ""
            last_b_ts, last_b_at = 0.0, ""
            last_i_ts, last_i_at = 0.0, ""
            retry_hist = []
            if cur_r > 0:
                _add_event(d["name"], "Reconnect", None, cur_r, 0, "baseline", "info",
                           f"Ghi nhận bộ đếm cộng dồn sẵn có ({cur_r}) — theo dõi biến động")
            if cur_b > 0:
                _add_event(d["name"], "Bad Sector", None, cur_b, 0, "baseline", "warn",
                           f"Ghi nhận {cur_b} bad sector có sẵn từ trước")
            if cur_i > 0:
                _add_event(d["name"], "ID Fail", None, cur_i, 0, "baseline", "warn",
                           f"Ghi nhận {cur_i} identify fail có sẵn từ trước")
        else:
            prev_r = int(pt.get("retry_count") or 0)
            prev_b = int(pt.get("bad_sectors") or 0)
            prev_i = int(pt.get("identify_fail") or 0)
            last_r_ts, last_r_at = float(pt.get("last_retry_inc_ts") or 0), str(pt.get("last_retry_inc_at") or "")
            last_b_ts, last_b_at = float(pt.get("last_bad_inc_ts") or 0), str(pt.get("last_bad_inc_at") or "")
            last_i_ts, last_i_at = float(pt.get("last_id_fail_inc_ts") or 0), str(pt.get("last_id_fail_inc_at") or "")
            retry_hist = [x for x in (pt.get("retry_hist") or []) if isinstance(x, list) and len(x) == 2 and (now_epoch - float(x[0])) <= safe_sec]

            if cur_r > prev_r:
                dr = cur_r - prev_r
                last_r_ts, last_r_at = now_epoch, ts_str
                retry_hist.append([int(now_epoch), dr])
                r_sum_tmp = sum(int(x[1]) for x in retry_hist)
                ev_lvl = "crit" if (r_sum_tmp >= 5 or cur_r >= 50) else ("warn" if (r_sum_tmp >= 2 or cur_r >= 3) else "info")
                ev_note = (f"Tăng +{dr} lần kết nối lại (trong ngưỡng an toàn ≤2, đã lưu lịch sử)"
                           if ev_lvl == "info" else f"Tăng mới +{dr} lần kết nối lại (tổng {cur_r}, {safe_days} ngày qua +{r_sum_tmp})")
                _add_event(d["name"], "Reconnect", prev_r, cur_r, dr, "increase", ev_lvl, ev_note)
            elif cur_r < prev_r:
                last_r_ts, last_r_at, retry_hist = 0.0, "", []
                _add_event(d["name"], "Reconnect", prev_r, cur_r, cur_r - prev_r, "reset", "info", "Bộ đếm reset / ổ cứng mới thay")

            if cur_b > prev_b:
                db = cur_b - prev_b
                last_b_ts, last_b_at = now_epoch, ts_str
                _add_event(d["name"], "Bad Sector", prev_b, cur_b, db, "increase", "crit", f"Phát sinh thêm +{db} bad sector (tổng {cur_b})")
            elif cur_b < prev_b:
                last_b_ts, last_b_at = 0.0, ""
                _add_event(d["name"], "Bad Sector", prev_b, cur_b, cur_b - prev_b, "reset", "info", "Bộ đếm reset / ổ cứng mới thay")

            if cur_i > prev_i:
                di = cur_i - prev_i
                last_i_ts, last_i_at = now_epoch, ts_str
                _add_event(d["name"], "ID Fail", prev_i, cur_i, di, "increase", "crit", f"Phát sinh thêm +{di} lỗi nhận diện ổ (tổng {cur_i})")
            elif cur_i < prev_i:
                last_i_ts, last_i_at = 0.0, ""
                _add_event(d["name"], "ID Fail", prev_i, cur_i, cur_i - prev_i, "reset", "info", "Bộ đếm reset / ổ cứng mới thay")

        retry_recent_delta = sum(int(x[1]) for x in retry_hist)
        recent_r = last_r_ts > 0 and (now_epoch - last_r_ts) <= safe_sec
        recent_b = last_b_ts > 0 and (now_epoch - last_b_ts) <= safe_sec
        recent_i = last_i_ts > 0 and (now_epoch - last_i_ts) <= safe_sec

        sev = "ok"
        alert_reasons = []
        history_notes = []

        def _push_alert(lvl, msg):
            nonlocal sev
            alert_reasons.append(msg)
            if lvl == "crit" or (lvl == "warn" and sev == "ok"):
                sev = lvl

        st_code, hl_code, temp_c, rem_life = d["status_code"], d["health_code"], d["temp_c"], d["remain_life"]
        # 1) DSM Status / Health (luôn báo thật)
        if st_code in (4, 5) or hl_code in (3, 4):
            _push_alert("crit", f"Trạng thái DSM: {d['health']} / {d['status']}")
        elif st_code in (2, 3) or hl_code == 2:
            _push_alert("warn", f"Trạng thái DSM: {d['health']} / {d['status']}")

        # 2) Nhiệt độ ổ cứng
        if temp_c is not None:
            if temp_c >= 58:
                _push_alert("crit", f"Nhiệt độ quá cao ({temp_c}°C)")
            elif temp_c >= 50:
                _push_alert("warn", f"Nhiệt độ cao ({temp_c}°C)")

        # 3) Tuổi thọ SSD
        if rem_life is not None:
            if rem_life <= 10:
                _push_alert("crit", f"Tuổi thọ SSD thấp ({rem_life}%)")
            elif rem_life <= 20:
                _push_alert("warn", f"Tuổi thọ SSD giảm ({rem_life}%)")

        # 4) Reconnect (diskRetry — bộ đếm cộng dồn, chống false-positive)
        retry_state = "ok"
        if retry_recent_delta >= 5 or cur_r >= 50:
            retry_state = "crit"
            _push_alert("crit", f"Reconnect tăng cao (tổng {cur_r}" + (f", +{retry_recent_delta} trong {safe_days}d" if retry_recent_delta else "") + ")")
        elif recent_r and (retry_recent_delta >= 2 or cur_r >= 3):
            retry_state = "warn"
            _push_alert("warn", f"Reconnect mới tăng +{retry_recent_delta} trong {safe_days}d (gần nhất {last_r_at})")
        elif cur_r >= 10:
            retry_state = "warn"
            _push_alert("warn", f"Tổng Reconnect tích lũy cao ({cur_r})")
        elif cur_r > 0:
            retry_state = "history"
            if recent_r:
                history_notes.append(f"Reconnect = {cur_r} (+{retry_recent_delta} mới, trong ngưỡng an toàn ≤2)")
            else:
                history_notes.append(f"{cur_r} reconnect cũ (đứng yên, trong ngưỡng an toàn)")

        # 5) Bad Sectors
        if recent_b or cur_b >= 5:
            _push_alert("crit", f"Bad Sector: {cur_b}" + (f" (mới tăng lúc {last_b_at})" if recent_b else " (tích lũy cao)"))
        elif cur_b > 0:
            _push_alert("warn", f"Bad Sector cũ đứng yên ({cur_b}) — nên kiểm tra S.M.A.R.T.")

        # 6) Identify Fail
        if recent_i or cur_i >= 3:
            _push_alert("crit", f"Identify Fail: {cur_i}" + (f" (mới tăng lúc {last_i_at})" if recent_i else ""))
        elif cur_i > 0:
            _push_alert("warn", f"Identify Fail cũ đứng yên ({cur_i})")

        d["severity"] = sev
        d["retry_state"] = retry_state
        d["retry_recent_delta"] = retry_recent_delta
        d["last_retry_inc_at"] = last_r_at
        d["alert_reasons"] = alert_reasons
        d["history_notes"] = history_notes

        new_tracker[dkey] = {
            "retry_count": cur_r, "bad_sectors": cur_b, "identify_fail": cur_i,
            "last_retry_inc_ts": int(last_r_ts), "last_retry_inc_at": last_r_at,
            "last_bad_inc_ts": int(last_b_ts), "last_bad_inc_at": last_b_at,
            "last_id_fail_inc_ts": int(last_i_ts), "last_id_fail_inc_at": last_i_at,
            "retry_hist": retry_hist[-30:],
        }

    merged_events = (list(reversed(new_events)) + events)[:80]
    return new_tracker, merged_events, safe_days


def collect_synology_nas_info(device, timeout=3, retries=1, prev_nas_info=None, safe_window_days=7, now_epoch=None, ts_str=None):
    """Đọc đầy đủ SYNOLOGY-SYSTEM-MIB (.6574.1), SYNOLOGY-DISK-MIB (.6574.2) và SYNOLOGY-RAID-MIB (.6574.3)."""
    sys_r = {o: v for o, _, v in snmp_get(device, [
        OID_SYNO_SYS_STATUS, OID_SYNO_SYS_TEMP, OID_SYNO_POWER_STATUS,
        OID_SYNO_SYS_FAN, OID_SYNO_CPU_FAN, OID_SYNO_MODEL,
        OID_SYNO_SERIAL, OID_SYNO_VERSION, OID_SYNO_UPGRADE,
    ], timeout=timeout, retries=retries, raise_on_error=False)}

    model_raw = clean_str_val(sys_r.get(OID_SYNO_MODEL, ""))
    serial_raw = clean_str_val(sys_r.get(OID_SYNO_SERIAL, ""))
    version_raw = clean_str_val(sys_r.get(OID_SYNO_VERSION, ""))
    sys_st_i = parse_int(sys_r.get(OID_SYNO_SYS_STATUS), 0)
    temp_i = parse_int(sys_r.get(OID_SYNO_SYS_TEMP), -1)
    pwr_i = parse_int(sys_r.get(OID_SYNO_POWER_STATUS), 0)
    sfan_i = parse_int(sys_r.get(OID_SYNO_SYS_FAN), 0)
    cfan_i = parse_int(sys_r.get(OID_SYNO_CPU_FAN), 0)
    upg_i = parse_int(sys_r.get(OID_SYNO_UPGRADE), 0)

    def _ok_fail(v):
        return "OK" if v == 1 else ("Critical" if v == 2 else "")

    # 1) Disk table: .1.3.6.1.4.1.6574.2.1.1.<col>.<idx>
    # .1=Index, .2=ID, .3=Model, .4=Type, .5=Status, .6=Temp, .7=Role,
    # .8=Retry(Reconnect), .9=BadSector, .10=IdentifyFail, .11=RemainLife, .12=Name, .13=HealthStatus
    disk_raw = bulk_walk_by_suffix(device, OID_SYNO_DISK_BASE, timeout=max(3, timeout), retries=0)
    disk_by_idx = {}
    for sk, (_, val) in disk_raw.items():
        ps = sk.split(".")
        if len(ps) == 2 and ps[0].isdigit() and ps[1].isdigit():
            disk_by_idx.setdefault(int(ps[1]), {})[int(ps[0])] = val

    disks = []
    for didx in sorted(disk_by_idx):
        cols = disk_by_idx[didx]
        def _ds(c): return clean_str_val(cols[c]) if c in cols else ""
        def _di(c, df=0): return parse_int(cols[c], df) if c in cols else df
        st_code = _di(5, 0)
        hl_code = _di(13, 0)
        temp_c = _di(6, -1)
        retry_cnt = max(0, _di(8, 0))
        bad_sec = max(0, _di(9, 0))
        id_fail = max(0, _di(10, 0))
        rem_life = _di(11, -1)
        st_lbl = SYNO_DISK_STATUS_MAP.get(st_code, f"Code {st_code}" if st_code else "—")
        hl_lbl = SYNO_DISK_HEALTH_MAP.get(hl_code, st_lbl if st_code else "—")

        disks.append({
            "index": didx,
            "id": _ds(2) or f"Disk {didx + 1}",
            "name": _ds(12) or _ds(2) or f"Drive {didx + 1}",
            "model": _ds(3),
            "type": _ds(4),
            "status_code": st_code,
            "status": st_lbl,
            "health_code": hl_code,
            "health": hl_lbl,
            "temp_c": temp_c if 0 <= temp_c < 130 else None,
            "role": _ds(7),
            "retry_count": retry_cnt,
            "bad_sectors": bad_sec,
            "identify_fail": id_fail,
            "remain_life": rem_life if 0 <= rem_life <= 100 else None,
            "severity": "ok",
        })

    disk_tracker, disk_events, eff_safe_days = _evaluate_synology_disks(
        disks, prev_nas_info=prev_nas_info, now_epoch=now_epoch, ts_str=ts_str, safe_window_days=safe_window_days
    )

    # 2) RAID / Volume table: .1.3.6.1.4.1.6574.3.1.1.<col>.<idx>
    # .1=Index, .2=Name, .3=Status, .4=FreeSize(Counter64), .5=TotalSize(Counter64), .6=HotspareCnt
    raid_raw = bulk_walk_by_suffix(device, OID_SYNO_RAID_BASE, timeout=max(3, timeout), retries=0)
    raid_by_idx = {}
    for sk, (_, val) in raid_raw.items():
        ps = sk.split(".")
        if len(ps) == 2 and ps[0].isdigit() and ps[1].isdigit():
            raid_by_idx.setdefault(int(ps[1]), {})[int(ps[0])] = val

    raids = []
    for ridx in sorted(raid_by_idx):
        cols = raid_by_idx[ridx]
        nm = clean_str_val(cols.get(2, "")) or f"RAID {ridx + 1}"
        st_code = parse_int(cols.get(3), 0)
        free_b = max(0, parse_int(cols.get(4), 0))
        tot_b = max(0, parse_int(cols.get(5), 0))
        used_b = max(0, tot_b - free_b) if tot_b >= free_b else 0
        used_pct = round(used_b * 100.0 / tot_b, 1) if tot_b > 0 else 0.0
        hs_cnt = max(0, parse_int(cols.get(6), 0))
        kind = "pool" if ("pool" in nm.lower() or "raid" in nm.lower()) else "volume"
        st_lbl = SYNO_RAID_STATUS_MAP.get(st_code, f"Code {st_code}" if st_code else "—")
        sev = "ok"
        if st_code in (11, 12):
            sev = "crit"
        elif st_code not in (0, 1):
            sev = "warn"
        elif kind == "volume" and used_pct >= 90.0:
            sev = "crit"
        elif kind == "volume" and used_pct >= 80.0:
            sev = "warn"
        raids.append({
            "index": ridx,
            "name": nm,
            "kind": kind,
            "status_code": st_code,
            "status": st_lbl,
            "free_bytes": free_b,
            "total_bytes": tot_b,
            "used_bytes": used_b,
            "used_pct": used_pct,
            "hotspare_cnt": hs_cnt,
            "severity": sev,
        })

    volumes = [r for r in raids if r["kind"] == "volume"]
    pools = [r for r in raids if r["kind"] == "pool"]
    max_vol_pct = max((v["used_pct"] for v in volumes), default=(max((r["used_pct"] for r in raids), default=0.0)))
    tot_vol_bytes = sum(v["total_bytes"] for v in volumes)
    used_vol_bytes = sum(v["used_bytes"] for v in volumes)
    disk_crit = sum(1 for d in disks if d["severity"] == "crit")
    disk_warn = sum(1 for d in disks if d["severity"] == "warn")
    disk_hist_notes = sum(1 for d in disks if d["severity"] == "ok" and d.get("history_notes"))
    raid_issues = sum(1 for r in raids if r["status_code"] not in (0, 1))
    max_disk_temp = max((d["temp_c"] for d in disks if d["temp_c"] is not None), default=None)

    return {
        "model_raw": model_raw,
        "serial_raw": serial_raw,
        "version": version_raw,
        "system_status": _ok_fail(sys_st_i) or "OK",
        "temp_c": float(temp_i) if 0 < temp_i < 130 else -1.0,
        "power_status": _ok_fail(pwr_i),
        "sys_fan_status": _ok_fail(sfan_i),
        "cpu_fan_status": _ok_fail(cfan_i),
        "upgrade_code": upg_i,
        "upgrade_label": SYNO_UPGRADE_MAP.get(upg_i, ""),
        "disks": disks,
        "raids": raids,
        "volumes": volumes,
        "pools": pools,
        "disk_total": len(disks),
        "disk_ok": len(disks) - disk_crit - disk_warn,
        "disk_warn": disk_warn,
        "disk_crit": disk_crit,
        "disk_history_notes": disk_hist_notes,
        "safe_window_days": eff_safe_days,
        "disk_tracker": disk_tracker,
        "disk_events": disk_events,
        "max_disk_temp": max_disk_temp,
        "raid_issues": raid_issues,
        "max_vol_pct": max_vol_pct,
        "total_vol_bytes": tot_vol_bytes,
        "used_vol_bytes": used_vol_bytes,
        "load_avg": [],
    }



def poll_nas(device, timeout, retries):
    """Thu thập toàn bộ thông số Synology NAS qua SNMP: System/Fans/PSU/Temp, Disks, RAID/Volumes, CPU/RAM và IF-MIB."""
    ts, poll_epoch = now_str(), time.time()
    sys_map = {o: v for o, _, v in snmp_get(device, [OID_SYS_NAME, OID_SYS_UPTIME, OID_SYS_DESCR], timeout=timeout, retries=retries)}
    sys_name_raw, sys_descr = clean_str_val(sys_map.get(OID_SYS_NAME, "")), clean_str_val(sys_map.get(OID_SYS_DESCR, ""))
    sys_uptime = format_uptime(sys_map.get(OID_SYS_UPTIME, ""))
    auto_ov = int(device.get("auto_override") or 0)
    new_hostname = clean_hostname(sys_name_raw, device["ip"]) if not auto_ov else device["hostname"]

    prev_nas = None
    if device.get("nas_json"):
        try: prev_nas = json.loads(device["nas_json"])
        except Exception: prev_nas = None
    try: safe_days = max(1, int(get_settings().get("yellow_days") or 7))
    except Exception: safe_days = 7
    nas_info = collect_synology_nas_info(device, timeout=timeout, retries=retries, prev_nas_info=prev_nas, safe_window_days=safe_days, now_epoch=poll_epoch, ts_str=ts)
    health = collect_ap_health(device, timeout, retries)
    nas_info["load_avg"] = health.get("load_avg") or []

    new_model = device.get("model") or ""
    if not auto_ov and nas_info["model_raw"]:
        new_model = nas_info["model_raw"] if nas_info["model_raw"].lower().startswith("synology") else f"Synology {nas_info['model_raw']}"
    new_serial = nas_info["serial_raw"] or device.get("serial_num") or ""
    if nas_info["version"]:
        sys_descr = f"{new_model or 'Synology NAS'} {nas_info['version']}"

    temp_c = nas_info["temp_c"] if nas_info["temp_c"] >= 0 else health["temp_c"]
    temp_state = ("Critical" if temp_c >= 65 else ("Warning" if temp_c >= 52 else "OK")) if temp_c >= 0 else ""
    fan_st = ""
    if nas_info["sys_fan_status"] or nas_info["cpu_fan_status"]:
        fan_st = "Critical" if ("Critical" in (nas_info["sys_fan_status"], nas_info["cpu_fan_status"])) else "OK"
    psu_st = nas_info["power_status"] or ""

    if_to = max(3, int(timeout))
    if_names = bulk_walk_by_suffix(device, OID_IF_NAME, timeout=if_to, retries=retries)
    if_descrs = bulk_walk_by_suffix(device, OID_IF_DESCR, timeout=if_to, retries=retries)
    if_types = bulk_walk_by_suffix(device, OID_IF_TYPE, timeout=if_to, retries=retries)
    if_mtus = bulk_walk_by_suffix(device, OID_IF_MTU, timeout=if_to, retries=0)
    if_admins = bulk_walk_by_suffix(device, OID_IF_ADMIN, timeout=if_to, retries=retries)
    if_opers = bulk_walk_by_suffix(device, OID_IF_OPER, timeout=if_to, retries=retries)
    if_hspeeds = bulk_walk_by_suffix(device, OID_IF_HIGH_SPEED, timeout=if_to, retries=0)
    if_speeds = bulk_walk_by_suffix(device, OID_IF_SPEED, timeout=if_to, retries=0)
    if_hc_in = bulk_walk_by_suffix(device, OID_IF_HC_IN_OCTETS, timeout=if_to, retries=0)
    if_hc_out = bulk_walk_by_suffix(device, OID_IF_HC_OUT_OCTETS, timeout=if_to, retries=0)
    if_32_in = bulk_walk_by_suffix(device, OID_IF_IN_OCTETS_32, timeout=if_to, retries=0) if not if_hc_in else {}
    if_32_out = bulk_walk_by_suffix(device, OID_IF_OUT_OCTETS_32, timeout=if_to, retries=0) if not if_hc_out else {}
    duplex_map = bulk_walk_by_suffix(device, OID_DOT3_DUPLEX, timeout=if_to, retries=0)
    err_map, err_ok_keys = collect_port_error_counters(device, timeout=timeout)

    ip_ifidx = bulk_walk_by_suffix(device, OID_IP_ADDR_IFIDX, timeout=if_to, retries=0)
    ip_masks = bulk_walk_by_suffix(device, OID_IP_ADDR_MASK, timeout=if_to, retries=0)
    ips_by_if = {}
    for raw_key, (_, val) in ip_ifidx.items():
        ps = raw_key.split(".")
        if len(ps) >= 4 and all(x.isdigit() for x in ps[:4]):
            ip_s = ".".join(ps[:4])
            if ip_s in ("0.0.0.0", "127.0.0.1") or ip_s.startswith("127."):
                continue
            ifx = parse_int(val, 0)
            if ifx > 0:
                pfx = mask_to_prefix(clean_str_val(ip_masks.get(raw_key, ("", ""))[1]))
                ips_by_if.setdefault(ifx, set()).add(f"{ip_s}/{pfx}" if pfx is not None else ip_s)

    ports = {}
    for idx in sorted({int(k) for k in set(if_names) | set(if_descrs) if k.isdigit()}):
        sk = str(idx)
        name = clean_str_val(if_names.get(sk, ("", ""))[1]) or clean_str_val(if_descrs.get(sk, ("", ""))[1])
        nl = name.strip().lower()
        if not nl or nl.startswith(("lo", "sit", "gre", "tun", "ip6", "dummy", "docker", "veth", "br-", "virbr", "tailscale")):
            continue
        is_eth = bool(re.match(r"^(?:eth|enp|ens)\d+", nl))
        is_bond = bool(re.match(r"^(?:bond|ovs_bond)\d+", nl))
        is_ovs = bool(re.match(r"^ovs_eth\d+", nl))
        if not (is_eth or is_bond or is_ovs):
            continue
        it = parse_int(if_types[sk][1], 6) if sk in if_types else 6
        op = parse_int(if_opers[sk][1], 2) if sk in if_opers else 2
        adm = parse_int(if_admins[sk][1], 2) if sk in if_admins else 2
        hs = parse_int(if_hspeeds.get(sk, ("", "0"))[1], 0) or (parse_int(if_speeds.get(sk, ("", "0"))[1], 0) // 1_000_000)
        in_o = parse_int(if_hc_in[sk][1], 0) if sk in if_hc_in else parse_int(if_32_in.get(sk, ("", "0"))[1], 0)
        out_o = parse_int(if_hc_out[sk][1], 0) if sk in if_hc_out else parse_int(if_32_out.get(sk, ("", "0"))[1], 0)
        mt = "LAG" if is_bond else ("SFP+" if hs >= 10000 else "RJ45")
        descr = "Cổng gộp LACP / Bond" if is_bond else ("Open vSwitch Bridge" if is_ovs else f"LAN {nl.upper()}")
        ports[idx] = {
            "if_index": idx, "name": name, "description": descr,
            "if_type": it, "media_type": mt,
            "mtu": parse_int(if_mtus.get(sk, ("", "0"))[1], 0),
            "duplex": decode_duplex(duplex_map.get(sk, ("", "0"))[1]),
            "admin_status": adm, "oper_status": op, "speed_mbps": hs,
            "mode": "lag" if is_bond else ("physical" if is_eth else "bridge"),
            "vlan": "Bond / LAG" if is_bond else "Ethernet",
            "voice_vlan": "", "ip_addr": ", ".join(sorted(ips_by_if.get(idx, []))),
            "parent_if_index": 0, "parent_if_name": "", "member_ports": "",
            "in_octets": in_o, "out_octets": out_o, "in_bps": 0, "out_bps": 0,
            "poe_status": "", "is_uplink": 1 if is_bond else 0, "is_lag": 1 if is_bond else 0,
            "is_physical": 1 if is_eth else 0, "current_mac_count": 0,
        }

    cop_cnt = sum(1 for p in ports.values() if p["is_physical"] and p["media_type"] == "RJ45")
    sfp_cnt = sum(1 for p in ports.values() if p["is_physical"] and p["media_type"] != "RJ45")
    err_delta_batch = []
    with DB_LOCK:
        conn = get_conn()
        try:
            old = {
                r["if_index"]: dict(r)
                for r in conn.execute("SELECT if_index, last_seen_up, in_octets, out_octets, traffic_updated_at, err_updated_at, oper_status, speed_mbps, prev_speed_mbps, in_errors, out_errors, in_discards, out_discards, fcs_errors, align_errors, late_collisions, frame_too_longs, symbol_errors, in_ucast_pkts, out_ucast_pkts, err_in_rate, err_out_rate, disc_in_rate, disc_out_rate, fcs_rate, err_in_pct, err_out_pct, disc_in_pct, disc_out_pct, diag_level, diag_summary, diag_json FROM ports WHERE device_id=?", (device["id"],)).fetchall()
            }
            conn.execute("DELETE FROM ports WHERE device_id=?", (device["id"],))
            for idx, p in ports.items():
                o = old.get(idx) or {}
                ps = o.get("last_seen_up") or ""
                pi, po = int(o.get("in_octets") or 0), int(o.get("out_octets") or 0)
                pep, pop = float(o.get("traffic_updated_at") or 0), int(o.get("oper_status") or 2)
                prev_max_spd = max(int(o.get("prev_speed_mbps") or 0), int(o.get("speed_mbps") or 0) if pop == 1 else 0)
                p["prev_speed_mbps"] = max(prev_max_spd, int(p["speed_mbps"] or 0) if p["oper_status"] == 1 else 0)
                if p["oper_status"] == 1:
                    seen_up = ts
                    if pep > 0 and poll_epoch > pep + 5 and pop == 1:
                        dt, max_b = poll_epoch - pep, (p["speed_mbps"] or 10000) * 1_200_000
                        if p["in_octets"] >= pi:
                            rin = int(((p["in_octets"] - pi) * 8) / dt)
                            if rin <= max_b: p["in_bps"] = rin
                        if p["out_octets"] >= po:
                            rout = int(((p["out_octets"] - po) * 8) / dt)
                            if rout <= max_b: p["out_bps"] = rout
                else:
                    seen_up = ps
                p["last_seen_up"] = seen_up
                deltas, save_err_ts, keep_diag, raw_t = compute_port_error_deltas(p, o, err_map.get(idx, {}), err_ok_keys, poll_epoch)
                if raw_t and p["is_physical"]:
                    err_delta_batch.append((device["id"], idx, int(poll_epoch), *raw_t))
                if p["is_physical"]:
                    if keep_diag and o:
                        diag_lvl, diag_sum, diag_json_str = o.get("diag_level") or "ok", o.get("diag_summary") or "", o.get("diag_json") or "[]"
                    else:
                        diag_lvl, diag_sum, diag_items = diagnose_port_l1_l2(p, deltas, None)
                        diag_json_str = json.dumps(diag_items, ensure_ascii=False)
                else:
                    diag_lvl, diag_sum, diag_json_str = "ok", "", "[]"
                conn.execute(
                    """INSERT INTO ports (device_id, if_index, name, description, if_type, media_type, mtu, duplex,
                        admin_status, oper_status, speed_mbps, mode, vlan, voice_vlan,
                        ip_addr, parent_if_index, parent_if_name, member_ports,
                        in_octets, out_octets, in_bps, out_bps, poe_status, traffic_updated_at, err_updated_at,
                        is_uplink, is_lag, is_physical, last_seen_up, last_devices_json, current_mac_count, updated_at,
                        in_errors, out_errors, in_discards, out_discards, fcs_errors, align_errors, late_collisions, frame_too_longs, symbol_errors,
                        in_ucast_pkts, out_ucast_pkts,
                        err_in_rate, err_out_rate, disc_in_rate, disc_out_rate, fcs_rate,
                        err_in_pct, err_out_pct, disc_in_pct, disc_out_pct,
                        prev_speed_mbps, diag_level, diag_summary, diag_json, dom_json)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (device["id"], idx, p["name"], p["description"], p["if_type"], p["media_type"], p["mtu"], p["duplex"],
                     p["admin_status"], p["oper_status"], p["speed_mbps"], p["mode"], p["vlan"], p["voice_vlan"],
                     p["ip_addr"], p["parent_if_index"], p["parent_if_name"], p["member_ports"],
                     p["in_octets"], p["out_octets"], p["in_bps"], p["out_bps"], p["poe_status"], poll_epoch, save_err_ts,
                     p["is_uplink"], p["is_lag"], p["is_physical"], seen_up, "[]", 0, ts,
                     p["in_errors"], p["out_errors"], p["in_discards"], p["out_discards"], p["fcs_errors"], p["align_errors"], p["late_collisions"], p["frame_too_longs"], p["symbol_errors"],
                     p["in_ucast_pkts"], p["out_ucast_pkts"],
                     deltas["err_in_rate"], deltas["err_out_rate"], deltas["disc_in_rate"], deltas["disc_out_rate"], deltas["fcs_rate"],
                     deltas["err_in_pct"], deltas["err_out_pct"], deltas["disc_in_pct"], deltas["disc_out_pct"],
                     p["prev_speed_mbps"], diag_lvl, diag_sum, diag_json_str, ""),
                )
            conn.execute(
                """UPDATE devices SET hostname=?, model=?, serial_num=?, snmp_type='synology', copper_count=?, sfp_count=?,
                   sys_descr=?, sys_uptime=?, cpu_pct=?, cpu_1m=?, cpu_5m=?,
                   mem_used_bytes=?, mem_total_bytes=?, mem_pct=?, temp_c=?, temp_state=?,
                   fan_state=?, psu_state=?, nas_json=?, last_poll_at=?, last_poll_status='ok', last_poll_error='' WHERE id=?""",
                (new_hostname, new_model, new_serial, cop_cnt, sfp_cnt, sys_descr, sys_uptime,
                 health["cpu_pct"], health["cpu_1m"], health["cpu_5m"],
                 health["mem_used_bytes"], health["mem_total_bytes"], health["mem_pct"],
                 temp_c, temp_state, fan_st, psu_st,
                 json.dumps(nas_info, ensure_ascii=False), ts, device["id"]),
            )
            conn.commit()
        finally:
            conn.close()
    _record_port_error_deltas(device["id"], int(poll_epoch), err_delta_batch)
    return f"{new_hostname}: {nas_info['disk_total']} ổ cứng, {len(nas_info['volumes'])} volume ({nas_info['max_vol_pct']}%), {temp_c}°C"

