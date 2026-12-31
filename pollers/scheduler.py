#!/usr/bin/env python3
"""SNMP auto-discovery, concurrent polling orchestrator, and periodic scheduler."""
import concurrent.futures, re, time
from db import DB_LOCK, POLL_LOCK, POLL_STATE, cache_invalidate, get_conn, get_settings, now_str
from snmp_core import *
from pollers.common import (
    collect_entity_info, detect_ios_vlans, detect_port_counts,
    detect_role, detect_snmp_type,
)
from pollers.gateway import poll_gateway
from pollers.switch import poll_switch
from pollers.unifi_ap import poll_ap
from pollers.synology_nas import poll_nas

def discover_device(device, timeout=3, retries=1):
    t0 = time.time()
    sys_map = {o: v for o, _, v in snmp_get(device, [OID_SYS_NAME, OID_SYS_UPTIME, OID_SYS_DESCR], timeout=timeout, retries=retries)}
    sys_name_raw, sys_descr = clean_str_val(sys_map.get(OID_SYS_NAME,"")), clean_str_val(sys_map.get(OID_SYS_DESCR,""))
    sys_uptime = format_uptime(sys_map.get(OID_SYS_UPTIME,""))
    ext_map = {o: v for o, _, v in snmp_get(device, [OID_SYS_OBJID, OID_SYS_LOC], timeout=timeout, retries=retries, raise_on_error=False)}
    sys_obj_id, sys_loc = clean_str_val(ext_map.get(OID_SYS_OBJID,"")), clean_str_val(ext_map.get(OID_SYS_LOC,""))
    fwd_e = snmp_get(device, [OID_IP_FWD], timeout=timeout, retries=0, raise_on_error=False)
    bp_e = snmp_get(device, [OID_BRIDGE_NUM_PORTS], timeout=timeout, retries=0, raise_on_error=False)
    unifi_r = {o: v for o, _, v in snmp_get(device, [OID_UNIFI_SYS_MODEL, OID_UNIFI_SYS_VERSION], timeout=timeout, retries=0, raise_on_error=False)}
    unifi_model = clean_str_val(unifi_r.get(OID_UNIFI_SYS_MODEL, ""))
    unifi_ver = clean_str_val(unifi_r.get(OID_UNIFI_SYS_VERSION, ""))
    syno_r = {o: v for o, _, v in snmp_get(device, [OID_SYNO_MODEL, OID_SYNO_SERIAL, OID_SYNO_VERSION], timeout=timeout, retries=0, raise_on_error=False)}
    syno_model = clean_str_val(syno_r.get(OID_SYNO_MODEL, ""))
    syno_serial = clean_str_val(syno_r.get(OID_SYNO_SERIAL, ""))
    syno_ver = clean_str_val(syno_r.get(OID_SYNO_VERSION, ""))
    model, serial = collect_entity_info(device, sys_obj_id, sys_descr, timeout, retries)
    role = detect_role(sys_obj_id, sys_descr, parse_int(fwd_e[0][2],0) if fwd_e else 0, parse_int(bp_e[0][2],0) if bp_e else 0, model, unifi_model=unifi_model, syno_model=syno_model)
    if role == "ap":
        if unifi_model:
            model = unifi_model if unifi_model.lower().startswith("unifi") else f"UniFi {unifi_model}"
        if unifi_ver and unifi_ver not in sys_descr:
            sys_descr = f"UniFi {unifi_model} Version {unifi_ver}" if unifi_model else f"UniFi Version {unifi_ver}"
    elif role == "nas":
        if syno_model:
            model = syno_model if syno_model.lower().startswith("synology") else f"Synology {syno_model}"
        if syno_serial:
            serial = syno_serial
        if syno_ver:
            sys_descr = f"{model or 'Synology NAS'} {syno_ver}"
    hostname = clean_hostname(sys_name_raw, device["ip"])
    snmp_type, copper_count, sfp_count, ios_vlans_str = ("unifi" if role == "ap" else ("synology" if role == "nas" else "qbridge")), 0, 0, ""

    if role == "gateway" and not serial:
        sn_e = snmp_get(device, [OID_FGT_SERIAL], timeout=timeout, retries=0, raise_on_error=False)
        if sn_e: serial = clean_str_val(sn_e[0][2])
    if_names = walk_by_suffix(device, OID_IF_NAME, timeout=timeout, retries=retries)
    if_descrs = walk_by_suffix(device, OID_IF_DESCR, timeout=timeout, retries=retries)
    if_types = walk_by_suffix(device, OID_IF_TYPE, timeout=max(4, timeout), retries=retries)
    if len(if_types) < max(len(if_names), len(if_descrs)):
        if_types = walk_by_suffix(device, OID_IF_TYPE, timeout=max(6, timeout + 2), retries=retries + 1) or if_types
    if_opers = walk_by_suffix(device, OID_IF_OPER, timeout=max(4, timeout), retries=retries)

    if role == "switch":
        snmp_type = detect_snmp_type(device, sys_obj_id, sys_descr, model, timeout, retries)
        strict_c = is_cisco_device(sys_obj_id, sys_descr, model)
        phys_list = []
        for idx in sorted({int(k) for k in set(if_names) | set(if_descrs) if k.isdigit()}):
            sk = str(idx); nm = clean_str_val(if_names.get(sk,("",""))[1]) or clean_str_val(if_descrs.get(sk,("",""))[1])
            ds = clean_str_val(if_descrs.get(sk,("",""))[1])
            it = parse_int(if_types[sk][1], None) if sk in if_types else None
            op = parse_int(if_opers[sk][1], None) if sk in if_opers else None
            if is_physical_port(it, nm, ds, op, strict_cisco=strict_c):
                phys_list.append({"name": nm, "descr": ds})
        copper_count, sfp_count = detect_port_counts(phys_list, model)
        if snmp_type == "cisco_ios": ios_vlans_str = ",".join(str(v) for v in detect_ios_vlans(device, timeout, retries))
    elif role in ("ap", "nas"):
        snmp_type = "unifi" if role == "ap" else "synology"
        for idx in sorted({int(k) for k in set(if_names) | set(if_descrs) if k.isdigit()}):
            sk = str(idx); nm = clean_str_val(if_names.get(sk,("",""))[1]) or clean_str_val(if_descrs.get(sk,("",""))[1])
            if re.match(r"^(?:eth|enp|ens)\d+", nm.strip(), re.I):
                copper_count += 1
        if copper_count == 0:
            copper_count = 1
    else:
        for idx in sorted({int(k) for k in set(if_names) | set(if_descrs) if k.isdigit()}):
            sk = str(idx); nm = clean_str_val(if_names.get(sk,("",""))[1]) or clean_str_val(if_descrs.get(sk,("",""))[1])
            ds = clean_str_val(if_descrs.get(sk,("",""))[1])
            it = parse_int(if_types[sk][1], 0) if sk in if_types else 0
            op = parse_int(if_opers[sk][1], 2) if sk in if_opers else 2
            if classify_fortigate_iface(it, nm, ds, op) == "physical":
                mt = detect_media_type(nm, ds, 0, False, model, 0, 0, role="gateway", kind="physical")
                if mt in ("SFP", "SFP+", "QSFP+"): sfp_count += 1
                else: copper_count += 1

    return {"hostname": hostname, "sys_name": sys_name_raw, "sys_descr": sys_descr, "sys_uptime": sys_uptime,
            "sys_object_id": sys_obj_id, "sys_location": sys_loc, "role": role, "model": model, "serial_num": serial,
            "snmp_type": snmp_type, "copper_count": copper_count, "sfp_count": sfp_count, "ios_vlans": ios_vlans_str,
            "latency_ms": int((time.time() - t0) * 1000)}



def mark_device_error(device_id, err_msg):
    with DB_LOCK:
        conn = get_conn()
        conn.execute("UPDATE devices SET last_poll_at=?, last_poll_status='error', last_poll_error=? WHERE id=?", (now_str(), str(err_msg)[:300], device_id))
        conn.commit(); conn.close()



def run_poll(target_device_id=None):
    if not POLL_LOCK.acquire(blocking=False): return False, "Đang có tiến trình quét chạy, vui lòng chờ."
    started = now_str()
    POLL_STATE.update({"running": True, "started_at": started, "current": "Đang chuẩn bị...", "last_summary": ""})
    ok_msgs, err_msgs, skip_count = [], [], 0
    try:
        conn = get_conn(); settings = get_settings(conn)
        timeout, retries = int(settings.get("snmp_timeout") or 3), int(settings.get("snmp_retries") or 1)
        all_devs = [dict(r) for r in conn.execute("SELECT * FROM devices ORDER BY sort_order, id").fetchall()]
        conn.close()
        sw_names = {d["hostname"].strip().lower() for d in all_devs if d["role"] == "switch"}
        sw_ips = {d["ip"].strip() for d in all_devs}
        targets = [d for d in all_devs if (d["id"] == target_device_id if target_device_id is not None else d["enabled"])]

        for gw in (d for d in targets if d["role"] == "gateway"):
            if not has_credentials(gw): skip_count += 1; mark_device_error(gw["id"], "Chưa cấu hình SNMP"); continue
            POLL_STATE["current"] = f"Quét Gateway: {gw['hostname']} ({gw['ip']})"
            try: ok_msgs.append(poll_gateway(gw, timeout, retries))
            except Exception as e: mark_device_error(gw["id"], e); err_msgs.append(f"{gw['hostname']}: {e}")

        runnable = []
        for sw in (d for d in targets if d["role"] == "switch"):
            if not has_credentials(sw): skip_count += 1; mark_device_error(sw["id"], "Chưa cấu hình SNMP")
            else: runnable.append(sw)

        if runnable:
            POLL_STATE["current"] = f"Đang quét {len(runnable)} switch..."
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(runnable))) as ex:
                fmap = {ex.submit(poll_switch, sw, timeout, retries, sw_names, sw_ips): sw for sw in runnable}
                for fut in concurrent.futures.as_completed(fmap):
                    sw = fmap[fut]
                    try: ok_msgs.append(fut.result())
                    except Exception as e: mark_device_error(sw["id"], e); err_msgs.append(f"{sw['hostname']}: {e}")

        runnable_aps = []
        for ap in (d for d in targets if d["role"] == "ap"):
            if not has_credentials(ap): skip_count += 1; mark_device_error(ap["id"], "Chưa cấu hình SNMP")
            else: runnable_aps.append(ap)

        if runnable_aps:
            POLL_STATE["current"] = f"Đang quét {len(runnable_aps)} Wi-Fi AP..."
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(runnable_aps))) as ex:
                fmap = {ex.submit(poll_ap, ap, timeout, retries): ap for ap in runnable_aps}
                for fut in concurrent.futures.as_completed(fmap):
                    ap = fmap[fut]
                    try: ok_msgs.append(fut.result())
                    except Exception as e: mark_device_error(ap["id"], e); err_msgs.append(f"{ap['hostname']}: {e}")

        runnable_nas = []
        for nd in (d for d in targets if d["role"] == "nas"):
            if not has_credentials(nd): skip_count += 1; mark_device_error(nd["id"], "Chưa cấu hình SNMP")
            else: runnable_nas.append(nd)

        if runnable_nas:
            POLL_STATE["current"] = f"Đang quét {len(runnable_nas)} NAS / Storage..."
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(runnable_nas))) as ex:
                fmap = {ex.submit(poll_nas, nd, timeout, retries): nd for nd in runnable_nas}
                for fut in concurrent.futures.as_completed(fmap):
                    nd = fmap[fut]
                    try: ok_msgs.append(fut.result())
                    except Exception as e: mark_device_error(nd["id"], e); err_msgs.append(f"{nd['hostname']}: {e}")

        finished = now_str()
        status = "ok" if not err_msgs else ("partial" if ok_msgs else "error")
        parts = ([f"Thành công {len(ok_msgs)}"] if ok_msgs else []) + ([f"Lỗi {len(err_msgs)} ({'; '.join(err_msgs[:2])})"] if err_msgs else []) + ([f"Chưa điền SNMP: {skip_count}"] if skip_count else [])
        summary = " | ".join(parts) or "Không có thiết bị để quét."
        with DB_LOCK:
            conn = get_conn()
            conn.execute("INSERT INTO poll_logs (started_at, finished_at, status, summary) VALUES (?,?,?,?)", (started, finished, status, summary[:500]))
            conn.execute("DELETE FROM poll_logs WHERE id NOT IN (SELECT id FROM poll_logs ORDER BY id DESC LIMIT 50)")
            conn.commit(); conn.close()
        POLL_STATE.update({"finished_at": finished, "current": "", "last_summary": summary})
        cache_invalidate()
        try:
            from features.alerts import evaluate_alerts
            evaluate_alerts(scope="poll")
        except Exception as _ae:
            print(f"[POLL-ALERT] {_ae}", flush=True)
        return True, summary
    finally:
        POLL_STATE["running"] = False; POLL_LOCK.release()


def scheduler_loop():
    time.sleep(5); last_run = 0
    while True:
        try:
            interval = max(1, int(get_settings().get("poll_interval_min") or 5)) * 60
            if time.time() - last_run >= interval: last_run = time.time(); run_poll()
        except Exception as _e: print(f"[SCHEDULER] {_e}", flush=True)
        time.sleep(15)


