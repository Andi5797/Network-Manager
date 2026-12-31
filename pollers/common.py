#!/usr/bin/env python3
"""Shared SNMP health collectors, entity discovery, Optical DOM & L1/L2 diagnostic engine."""
from datetime import datetime
import math, os, re
from db import METRICS_DB_LOCK, METRICS_DB_PATH, get_metrics_conn
from snmp_core import *

# ==================== HEALTH & AUTO-DISCOVERY ====================
def collect_entity_info(device, sys_obj_id, sys_descr, timeout, retries):
    model, serial = "", ""
    classes = walk_by_suffix(device, OID_ENT_CLASS, timeout=timeout, retries=retries)
    chassis_ids = [k for k, (_, v) in sorted(classes.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 999999) if parse_int(v, 0) == 3]
    if chassis_ids:
        models = walk_by_suffix(device, OID_ENT_MODEL, timeout=timeout, retries=retries)
        descrs = walk_by_suffix(device, OID_ENT_DESCR, timeout=timeout, retries=retries)
        serials = walk_by_suffix(device, OID_ENT_SERIAL, timeout=timeout, retries=retries)
        for cid in chassis_ids:
            mv = clean_str_val(models.get(cid,("",""))[1])
            if mv and mv.lower() not in ("unknown","n/a","chassis"): model = mv; break
        if not model:
            for cid in chassis_ids:
                dv = clean_str_val(descrs.get(cid,("",""))[1])
                if dv and len(dv) <= 60: model = dv; break
        for cid in chassis_ids:
            sv = clean_str_val(serials.get(cid,("",""))[1])
            if sv and sv.lower() not in ("unknown","n/a"): serial = sv; break
    sd = sys_descr or ""
    if not model or "internetwork operating system" in model.lower():
        m = re.search(r"(FortiGate[- ]?[A-Za-z0-9]+|WS-C[A-Za-z0-9\-]+|C\d{4}[A-Za-z0-9\-]+|CBS\d{3}[A-Za-z0-9\-]+|SG\d{3}[A-Za-z0-9\-]+|SX\d{3}[A-Za-z0-9\-]+|SGS[- ]?\d{4}[A-Za-z0-9\-]+|GS[- ]?\d{4}[A-Za-z0-9\-]+|XGS[- ]?\d{4}[A-Za-z0-9\-]+|pfSense)", sd, re.I)
        if m: model = ("PLANET " + m.group(1)) if ("planet" in sd.lower() and not m.group(1).lower().startswith("planet")) else m.group(1)
        elif not model and sd: model = sd.split(",")[0].strip()[:60]
    if model and (sys_obj_id or "").lstrip(".").startswith("1.3.6.1.4.1.9.") and not model.lower().startswith("cisco"):
        model = f"Cisco {model}"
    return model, serial


def valid_pct(val):
    v = parse_int(val, -1)
    return v if 0 <= v <= 100 else -1


def collect_switch_health(device, snmp_type, timeout, retries):
    h = {"cpu_pct": -1, "cpu_1m": -1, "cpu_5m": -1, "mem_used_bytes": 0, "mem_total_bytes": 0, "mem_pct": -1.0,
         "temp_c": -1.0, "temp_state": "", "fan_state": "", "psu_state": "", "session_count": -1}
    if snmp_type == "cisco_ios":
        for oid_pair, key in (((OID_CISCO_CPU_5S_REV, OID_CISCO_CPU_5S_OLD), "cpu_pct"),
                              ((OID_CISCO_CPU_1M_REV, OID_CISCO_CPU_1M_OLD), "cpu_1m"),
                              ((OID_CISCO_CPU_5M_REV, OID_CISCO_CPU_5M_OLD), "cpu_5m")):
            rows = walk_by_suffix(device, oid_pair[0], timeout=timeout, retries=retries) or walk_by_suffix(device, oid_pair[1], timeout=timeout, retries=retries)
            vals = [valid_pct(v[1]) for v in rows.values() if valid_pct(v[1]) >= 0]
            if vals: h[key] = max(vals)
    if h["cpu_pct"] < 0:
        sb = {o: valid_pct(v) for o, _, v in snmp_get(device, [OID_CISCOSB_CPU_1S, OID_CISCOSB_CPU_1M, OID_CISCOSB_CPU_5M], timeout=timeout, retries=0, raise_on_error=False)}
        for oid, key in ((OID_CISCOSB_CPU_1S, "cpu_pct"), (OID_CISCOSB_CPU_1M, "cpu_1m"), (OID_CISCOSB_CPU_5M, "cpu_5m")):
            if sb.get(oid, -1) >= 0: h[key] = sb[oid]
        if h["cpu_pct"] < 0 and h["cpu_1m"] >= 0: h["cpu_pct"] = h["cpu_1m"]
    if h["cpu_pct"] < 0:
        vals = [valid_pct(v[1]) for v in walk_by_suffix(device, OID_HR_PROC_LOAD, timeout=timeout, retries=0).values() if valid_pct(v[1]) >= 0]
        if vals: h["cpu_pct"] = int(round(sum(vals) / len(vals)))

    mem_names = walk_by_suffix(device, OID_CISCO_MEM_NAME, timeout=timeout, retries=retries)
    if mem_names:
        mem_used = walk_by_suffix(device, OID_CISCO_MEM_USED, timeout=timeout, retries=retries)
        mem_free = walk_by_suffix(device, OID_CISCO_MEM_FREE, timeout=timeout, retries=retries)
        pk = next((k for k, (_, v) in mem_names.items() if clean_str_val(v).lower() == "processor"), sorted(mem_names.keys(), key=lambda x: int(x) if x.isdigit() else 999)[0])
        if pk in mem_used and pk in mem_free:
            u, fr = max(0, parse_int(mem_used[pk][1], 0)), max(0, parse_int(mem_free[pk][1], 0))
            if u + fr > 0: h["mem_used_bytes"], h["mem_total_bytes"], h["mem_pct"] = u, u + fr, round((u / (u + fr)) * 100.0, 1)
    if h["mem_total_bytes"] == 0:
        pm_u = walk_by_suffix(device, OID_CISCO_PROC_MEM_USED, timeout=timeout, retries=0)
        pm_f = walk_by_suffix(device, OID_CISCO_PROC_MEM_FREE, timeout=timeout, retries=0)
        for k in sorted(pm_u.keys()):
            if k in pm_f:
                uk, fk = max(0, parse_int(pm_u[k][1], 0)), max(0, parse_int(pm_f[k][1], 0))
                if uk + fk > 0: h["mem_used_bytes"], h["mem_total_bytes"], h["mem_pct"] = uk * 1024, (uk + fk) * 1024, round((uk / (uk + fk)) * 100.0, 1); break
    if h["mem_total_bytes"] == 0:
        ram_idxs = [k for k, (_, v) in walk_by_suffix(device, OID_HR_STOR_TYPE, timeout=timeout, retries=0).items() if v.strip().lstrip(".") == OID_HR_STOR_RAM_TYPE.lstrip(".")]
        if ram_idxs:
            hd, hu, hs, hused = walk_by_suffix(device, OID_HR_STOR_DESCR, timeout=timeout, retries=0), walk_by_suffix(device, OID_HR_STOR_UNITS, timeout=timeout, retries=0), walk_by_suffix(device, OID_HR_STOR_SIZE, timeout=timeout, retries=0), walk_by_suffix(device, OID_HR_STOR_USED, timeout=timeout, retries=0)
            ram_idxs.sort(key=lambda k: 0 if any(w in clean_str_val(hd.get(k,("",""))[1]).lower() for w in ("physical","ram","system")) else 1)
            rk = ram_idxs[0]; units = max(1, parse_int(hu.get(rk,("","1"))[1], 1))
            tb, ub = max(0, parse_int(hs.get(rk,("","0"))[1], 0)) * units, max(0, parse_int(hused.get(rk,("","0"))[1], 0)) * units
            if tb > 0: h["mem_used_bytes"], h["mem_total_bytes"], h["mem_pct"] = ub, tb, round((ub / tb) * 100.0, 1)

    t_vals = walk_by_suffix(device, OID_CISCO_TEMP_VAL, timeout=timeout, retries=0)
    t_states = walk_by_suffix(device, OID_CISCO_TEMP_STATE, timeout=timeout, retries=0)
    if t_vals:
        vt = [parse_int(v[1], -1) for v in t_vals.values() if 0 < parse_int(v[1], -1) < 130]
        if vt: h["temp_c"] = float(max(vt))
    if t_states: h["temp_state"] = summarize_env_states([parse_int(v[1], 0) for v in t_states.values()])
    if h["temp_c"] < 0:
        c_keys = [k for k, (_, v) in walk_by_suffix(device, OID_ENT_SENS_TYPE, timeout=timeout, retries=0).items() if parse_int(v, 0) == 8]
        if c_keys:
            sc, pr, va, op = walk_by_suffix(device, OID_ENT_SENS_SCALE, timeout=timeout, retries=0), walk_by_suffix(device, OID_ENT_SENS_PREC, timeout=timeout, retries=0), walk_by_suffix(device, OID_ENT_SENS_VAL, timeout=timeout, retries=0), walk_by_suffix(device, OID_ENT_SENS_OPER, timeout=timeout, retries=0)
            temps = []
            for k in c_keys:
                if parse_int(op.get(k,("","1"))[1], 1) != 1: continue
                rv, p_val, s_val = parse_int(va.get(k,("","0"))[1], 0), max(0, min(6, parse_int(pr.get(k,("","0"))[1], 0))), parse_int(sc.get(k,("","9"))[1], 9)
                cv = (rv / (10 ** p_val)) * (10 ** (s_val - 9)) if 6 <= s_val <= 12 else rv / (10 ** p_val)
                if 0 < cv < 130: temps.append(cv)
            if temps:
                h["temp_c"] = round(max(temps), 1)
                h["temp_state"] = h["temp_state"] or ("Critical" if h["temp_c"] >= 75 else ("Warning" if h["temp_c"] >= 60 else "OK"))

    fan_st = walk_by_suffix(device, OID_CISCO_FAN_STATE, timeout=timeout, retries=0)
    if fan_st: h["fan_state"] = summarize_env_states([parse_int(v[1], 0) for v in fan_st.values()])
    psu_st = walk_by_suffix(device, OID_CISCO_PSU_STATE, timeout=timeout, retries=0)
    if psu_st: h["psu_state"] = summarize_env_states([parse_int(v[1], 0) for v in psu_st.values()])
    return h


def collect_gateway_health(device, timeout, retries):
    h = {"cpu_pct": -1, "cpu_1m": -1, "cpu_5m": -1, "mem_used_bytes": 0, "mem_total_bytes": 0, "mem_pct": -1.0,
         "temp_c": -1.0, "temp_state": "", "fan_state": "", "psu_state": "", "session_count": -1}
    serial, fw_ver = "", ""
    fgt = {o: v for o, _, v in snmp_get(device, [OID_FGT_SERIAL, OID_FGT_VERSION, OID_FGT_CPU, OID_FGT_MEM_PCT, OID_FGT_MEM_CAP_KB, OID_FGT_SESSIONS], timeout=timeout, retries=0, raise_on_error=False)}
    if fgt:
        serial = clean_str_val(fgt.get(OID_FGT_SERIAL, ""))
        fw_ver = clean_str_val(fgt.get(OID_FGT_VERSION, ""))
        if OID_FGT_CPU in fgt: h["cpu_pct"] = valid_pct(fgt[OID_FGT_CPU])
        if OID_FGT_MEM_PCT in fgt:
            mp = valid_pct(fgt[OID_FGT_MEM_PCT])
            if mp >= 0: h["mem_pct"] = float(mp)
        if OID_FGT_MEM_CAP_KB in fgt:
            cap_b = max(0, parse_int(fgt[OID_FGT_MEM_CAP_KB], 0)) * 1024
            if cap_b > 0:
                h["mem_total_bytes"] = cap_b
                if h["mem_pct"] >= 0: h["mem_used_bytes"] = int(round(cap_b * h["mem_pct"] / 100.0))
        if OID_FGT_SESSIONS in fgt:
            sc = parse_int(fgt[OID_FGT_SESSIONS], -1)
            if sc >= 0: h["session_count"] = sc
    s_names = walk_by_suffix(device, OID_FGT_SENSOR_NAME, timeout=timeout, retries=0)
    if s_names:
        s_vals = walk_by_suffix(device, OID_FGT_SENSOR_VAL, timeout=timeout, retries=0)
        s_alrm = walk_by_suffix(device, OID_FGT_SENSOR_ALARM, timeout=timeout, retries=0)
        temps, temp_al, fan_al, psu_al, has_fan, has_psu = [], False, False, False, False, False
        for k, (_, raw_nm) in s_names.items():
            nm = clean_str_val(raw_nm).lower()
            al = parse_int(s_alrm.get(k, ("", "0"))[1], 0) != 0
            raw_v = clean_str_val(s_vals.get(k, ("", ""))[1])
            if "psu" in nm or "power" in nm:
                has_psu = True
                if al or raw_v == "0": psu_al = True
            elif "fan" in nm:
                has_fan = True
                if al: fan_al = True
            elif "temp" in nm:
                try:
                    tv = float(raw_v)
                    if 0.0 < tv < 130.0: temps.append(tv)
                except ValueError: pass
                if al: temp_al = True
        if temps:
            h["temp_c"] = round(max(temps), 1)
            h["temp_state"] = "Critical" if (temp_al or h["temp_c"] >= 80.0) else ("Warning" if h["temp_c"] >= 70.0 else "OK")
        if has_fan: h["fan_state"] = "Critical" if fan_al else "OK"
        if has_psu: h["psu_state"] = "Critical" if psu_al else "OK"

    if h["cpu_pct"] < 0 or h["mem_pct"] < 0:
        fb = collect_switch_health(device, "qbridge", timeout, retries)
        for k in ("cpu_pct", "mem_used_bytes", "mem_total_bytes", "mem_pct", "temp_c", "temp_state", "fan_state", "psu_state"):
            if (isinstance(h[k], (int, float)) and h[k] <= 0) or (isinstance(h[k], str) and not h[k]): h[k] = fb[k]
    return h, serial, fw_ver


def detect_role(sys_obj_id, sys_descr, ip_fwd=0, bridge_ports=0, model="", unifi_model="", syno_model=""):
    oid_l = (sys_obj_id or "").strip().lstrip(".")
    text = f"{sys_descr} {model} {unifi_model} {syno_model}".lower()
    if syno_model or oid_l.startswith("1.3.6.1.4.1.6574"):
        return "nas"
    if any(k in text for k in ("synology", "diskstation", "rackstation", "flashstation")):
        return "nas"
    if oid_l.startswith("1.3.6.1.4.1.12356"): return "gateway"
    if any(k in text for k in ("fortigate","fortios","pfsense","opnsense","pan-os","palo alto","firepower","sophos","sonicwall","watchguard","checkpoint","vyos","edgerouter","udm-","usg-")):
        return "gateway"
    if any(k in text for k in ("switch","catalyst","ws-c","c2960","c3560","c3650","c3750","c3850","c9200","c9300","c9400","c1200","c1300","cbs","sg2","sg3","sg5","sx3","sx5","sf3","sgs-","xgs-","planet","nexus","fortiswitch","tl-sg","t1600","t2600","jetstream","aruba","procurve","dgs-","des-","rg-s","ruijie","usw-","unifi switch","gs19","gs72","crs","managed","stackable","24-port","48-port","16-port","8-port")):
        return "switch"
    if unifi_model:
        return "ap"
    if oid_l.startswith(("1.3.6.1.4.1.41112.1.6", "1.3.6.1.4.1.10002.1")):
        return "ap"
    if any(k in text for k in ("uap-", "u6-", "u7-", "u6 ", "u7 ", "unifi ap", "nanohd", "flexhd", "ac-pro", "ac-lr", "ac-lite", "ac-mesh", "ac-hd", "iw-hd")):
        return "ap"
    if bridge_ports >= 8: return "switch"
    return "gateway" if (any(k in text for k in ("routeros","mikrotik","srx")) or ip_fwd == 1) else "switch"



def collect_ap_health(device, timeout, retries):
    """Đọc sức khỏe UniFi AP (CPU / Load Avg / RAM) từ UCD-SNMP-MIB, FROGFOOT-RESOURCES-MIB và HOST-RESOURCES-MIB."""
    h = {"cpu_pct": -1, "cpu_1m": -1, "cpu_5m": -1, "mem_used_bytes": 0, "mem_total_bytes": 0, "mem_pct": -1.0,
         "temp_c": -1.0, "temp_state": "", "fan_state": "", "psu_state": "", "session_count": -1, "load_avg": []}

    ucd = {o: v for o, _, v in snmp_get(device, [OID_UCD_CPU_IDLE, OID_UCD_LOAD_1M, OID_UCD_LOAD_5M, OID_UCD_LOAD_15M, OID_UCD_MEM_TOTAL, OID_UCD_MEM_AVAIL, OID_UCD_MEM_BUF, OID_UCD_MEM_CACHE], timeout=timeout, retries=0, raise_on_error=False)}
    if OID_UCD_CPU_IDLE in ucd:
        idle = valid_pct(ucd[OID_UCD_CPU_IDLE])
        if idle >= 0:
            h["cpu_pct"] = max(0, min(100, 100 - idle))
    if h["cpu_pct"] < 0:
        vals = [valid_pct(v[1]) for v in walk_by_suffix(device, OID_HR_PROC_LOAD, timeout=timeout, retries=0).values() if valid_pct(v[1]) >= 0]
        if vals:
            h["cpu_pct"] = int(round(sum(vals) / len(vals)))

    ff_loads = walk_by_suffix(device, OID_FROGFOOT_LOAD_VAL, timeout=timeout, retries=0)
    if ff_loads:
        la = []
        for idx_s in ("1", "2", "3"):
            if idx_s in ff_loads:
                fv = _parse_float_safe(ff_loads[idx_s][1])
                if fv is not None: la.append(round(fv, 2))
        if la: h["load_avg"] = la
    if not h["load_avg"] and ucd:
        la = []
        for oid in (OID_UCD_LOAD_1M, OID_UCD_LOAD_5M, OID_UCD_LOAD_15M):
            if oid in ucd:
                fv = _parse_float_safe(ucd[oid])
                if fv is not None: la.append(round(fv, 2))
        if la: h["load_avg"] = la

    ff_mem = {o: v for o, _, v in snmp_get(device, [OID_FROGFOOT_MEM_TOTAL, OID_FROGFOOT_MEM_FREE, OID_FROGFOOT_MEM_BUF, OID_FROGFOOT_MEM_CACHE], timeout=timeout, retries=0, raise_on_error=False)}
    if OID_FROGFOOT_MEM_TOTAL in ff_mem and OID_FROGFOOT_MEM_FREE in ff_mem:
        tot_kb = max(0, parse_int(ff_mem[OID_FROGFOOT_MEM_TOTAL], 0))
        free_kb = max(0, parse_int(ff_mem[OID_FROGFOOT_MEM_FREE], 0))
        buf_kb = max(0, parse_int(ff_mem.get(OID_FROGFOOT_MEM_BUF), 0))
        cache_kb = max(0, parse_int(ff_mem.get(OID_FROGFOOT_MEM_CACHE), 0))
        if tot_kb > 0:
            avail_kb = free_kb + buf_kb + cache_kb if (free_kb + buf_kb + cache_kb) <= tot_kb else free_kb
            used_kb = max(0, tot_kb - avail_kb)
            h["mem_total_bytes"] = tot_kb * 1024
            h["mem_used_bytes"] = used_kb * 1024
            h["mem_pct"] = round(used_kb * 100.0 / tot_kb, 1)

    if h["mem_total_bytes"] == 0 and OID_UCD_MEM_TOTAL in ucd and OID_UCD_MEM_AVAIL in ucd:
        tot_kb = max(0, parse_int(ucd[OID_UCD_MEM_TOTAL], 0))
        free_kb = max(0, parse_int(ucd[OID_UCD_MEM_AVAIL], 0))
        buf_kb = max(0, parse_int(ucd.get(OID_UCD_MEM_BUF), 0))
        cache_kb = max(0, parse_int(ucd.get(OID_UCD_MEM_CACHE), 0))
        if tot_kb > 0:
            avail_kb = free_kb + buf_kb + cache_kb if (free_kb + buf_kb + cache_kb) <= tot_kb else free_kb
            used_kb = max(0, tot_kb - avail_kb)
            h["mem_total_bytes"] = tot_kb * 1024
            h["mem_used_bytes"] = used_kb * 1024
            h["mem_pct"] = round(used_kb * 100.0 / tot_kb, 1)

    if h["mem_total_bytes"] == 0:
        fb = collect_switch_health(device, "qbridge", timeout, 0)
        h["mem_total_bytes"] = fb["mem_total_bytes"]
        h["mem_used_bytes"] = fb["mem_used_bytes"]
        h["mem_pct"] = fb["mem_pct"]
        if h["temp_c"] < 0 and fb["temp_c"] >= 0:
            h["temp_c"] = fb["temp_c"]; h["temp_state"] = fb["temp_state"]
    return h



def detect_snmp_type(device, sys_obj_id, sys_descr, model, timeout, retries):
    text = f"{sys_descr} {model}".lower()
    if any(k in text for k in ("c1200","c1300","cbs","sg200","sg250","sg300","sg350","sg500","sg550","sx300","sx350","sx500","sx550","sf300","sf350","small business","planet","sgs-","xgs-")):
        return "qbridge"
    if any(k in text for k in ("cisco ios","catalyst","ws-c","c2960","c3560","c3650","c3750","c3850","c9200","c9300","c9400","ios-xe")):
        return "cisco_ios"
    if (sys_obj_id or "").lstrip(".").startswith("1.3.6.1.4.1.9."):
        if walk_by_suffix(device, OID_CISCO_VTP_VLAN_STATE, timeout=timeout, retries=retries) and not walk_by_suffix(device, OID_DOT1Q_FDB_PORT, timeout=timeout, retries=retries):
            return "cisco_ios"
    return "qbridge"


def detect_port_counts(phys_ports, model):
    total = len(phys_ports)
    if total == 0: return 0, 0
    fiber = [p for p in phys_ports if is_fiber_name(p.get("name")) or "sfp" in (p.get("descr") or "").lower() or "fiber" in (p.get("descr") or "").lower()]
    if len(fiber) == total: return 0, total
    if 0 < len(fiber) < total: return total - len(fiber), len(fiber)
    fa = [p for p in phys_ports if canon_ifname(p.get("name")).startswith("fa")]
    gi = [p for p in phys_ports if canon_ifname(p.get("name")).startswith("gi")]
    if fa and gi and len(fa) + len(gi) == total: return len(fa), len(gi)
    m_all_f = re.search(r"(?:^|[\-\s])(\d{1,2})F(?:[\-\s]|$)", model or "", re.I)
    if m_all_f and int(m_all_f.group(1)) == total: return 0, total
    m_pair = re.search(r"(?:^|[\-\s])(\d{1,2})(?:T|TS|P|PS|FP|LP|G|U|X)[A-Z0-9]*[\-_]?(\d{1,2})(?:G|X|S|F|SFP|M)", model or "", re.I)
    if m_pair and int(m_pair.group(1)) + int(m_pair.group(2)) == total: return int(m_pair.group(1)), int(m_pair.group(2))
    return {10:(8,2),12:(8,4),18:(16,2),20:(16,4),26:(24,2),28:(24,4),50:(48,2),52:(48,4),54:(48,6)}.get(total, (total, 0))


def detect_ios_vlans(device, timeout, retries):
    vs = set()
    for suffix, (_, val) in walk_by_suffix(device, OID_CISCO_VTP_VLAN_STATE, timeout=timeout, retries=retries).items():
        parts = suffix.split(".")
        if parts and parts[-1].isdigit() and parse_int(val, 0) == 1:
            v = int(parts[-1])
            if 1 <= v <= 4094 and not (1002 <= v <= 1005): vs.add(v)
    return sorted(vs)



# ==================== OPTICAL DOM & LAYER 1/2 DIAGNOSTIC ENGINE (v2.13) ====================
def _eval_dom_status_and_advice(dom):
    issues = []
    worst = "ok"
    def add_iss(level, title, detail, suggestion):
        nonlocal worst
        issues.append({"code": "optical", "level": level, "title": title, "detail": detail, "suggestion": suggestion})
        if level == "crit" or (level == "warn" and worst == "ok"):
            worst = level

    th = dom.get("thresholds") or {}
    alarms = dom.get("alarms") or {}
    rx, tx, temp, bias, volt = dom.get("rx_dbm"), dom.get("tx_dbm"), dom.get("temp_c"), dom.get("bias_ma"), dom.get("voltage_v")
    dist_m = dom.get("distance_m") or 0

    rx_hi_a, rx_hi_w = th.get("rx_hi_alarm", 0.5), th.get("rx_hi_warn", -0.5)
    rx_lo_w, rx_lo_a = th.get("rx_lo_warn", -13.0), th.get("rx_lo_alarm", -17.0)
    tx_hi_a, tx_hi_w = th.get("tx_hi_alarm", 2.0), th.get("tx_hi_warn", 1.0)
    tx_lo_w, tx_lo_a = th.get("tx_lo_warn", -8.5), th.get("tx_lo_alarm", -10.5)
    tp_hi_a, tp_hi_w = th.get("temp_hi_alarm", 70.0), th.get("temp_hi_warn", 58.0)
    bi_hi_a, bi_hi_w = th.get("bias_hi_alarm", 80.0), th.get("bias_hi_warn", 60.0)

    if rx is not None:
        if rx <= -30.0:
            add_iss("crit", "Mất tín hiệu quang thu (LOS)", f"Rx = {rx:.2f} dBm",
                    "Kiểm tra dây nhảy quang có bị rút/đứt không, thử đảo 2 sợi Tx/Rx hoặc soi đèn laser VFL thông tuyến.")
        elif alarms.get("rx") == "lowAlarm" or rx <= rx_lo_a:
            add_iss("crit", "Suy hao quang thu nghiêm trọng (Rx rất yếu)", f"Rx = {rx:.2f} dBm (ngưỡng lỗi ≤ {rx_lo_a:.1f} dBm)",
                    "Vệ sinh đầu nối LC/SC bằng bút lau quang, kiểm tra dây nhảy bị gập góc, đo suy hao mối hàn/ODF và kiểm tra Tx đầu đối diện.")
        elif alarms.get("rx") == "lowWarning" or rx <= rx_lo_w:
            add_iss("warn", "Suy hao quang thu mức cảnh báo (Rx yếu)", f"Rx = {rx:.2f} dBm (ngưỡng cảnh báo ≤ {rx_lo_w:.1f} dBm)",
                    "Nên vệ sinh đầu nối quang và kiểm tra dây nhảy/hộp ODF trong kỳ bảo trì để tránh chập chờn hoặc phát sinh lỗi CRC.")
        elif alarms.get("rx") == "highAlarm" or rx >= rx_hi_a:
            add_iss("crit", "Chói quang đầu thu (Receiver Overload)", f"Rx = {rx:.2f} dBm (ngưỡng ≥ {rx_hi_a:.1f} dBm)",
                    "Công suất thu quá mạnh dễ gây lỗi FCS/hỏng diode thu. Lắp đầu suy hao (Attenuator 5–10 dB) hoặc đổi sang module cự ly ngắn hơn (SR).")
        elif alarms.get("rx") == "highWarning" or rx >= rx_hi_w:
            add_iss("warn", "Công suất quang thu hơi cao", f"Rx = {rx:.2f} dBm (ngưỡng ≥ {rx_hi_w:.1f} dBm)" + (f" · Module {dist_m//1000}km" if dist_m >= 10000 else ""),
                    "Theo dõi lỗi FCS trên cổng; nếu cắm dây ngắn trong cùng tủ rack với module 10–20km nên cân nhắc lắp Attenuator 3–5 dB.")

    if tx is not None:
        if tx <= -30.0:
            add_iss("crit", "Laser phát đang tắt / hỏng (Tx LOS)", f"Tx = {tx:.2f} dBm",
                    "Kiểm tra trạng thái cổng Admin/Oper; nếu cổng đang bật mà Tx ≤ -30 dBm thì module SFP có khả năng hỏng bộ phát laser.")
        elif alarms.get("tx") == "lowAlarm" or tx <= tx_lo_a:
            add_iss("crit", "Công suất phát yếu nghiêm trọng (Tx thấp)", f"Tx = {tx:.2f} dBm (ngưỡng ≤ {tx_lo_a:.1f} dBm)",
                    "Bộ phát laser của module SFP đang suy yếu mạnh — chuẩn bị thay thế module SFP dự phòng.")
        elif alarms.get("tx") == "lowWarning" or tx <= tx_lo_w:
            add_iss("warn", "Công suất phát suy giảm (Tx cảnh báo)", f"Tx = {tx:.2f} dBm (ngưỡng ≤ {tx_lo_w:.1f} dBm)",
                    "Theo dõi thêm dòng Bias laser; nếu Bias tăng đồng thời Tx giảm thì module quang đang lão hóa.")
        elif alarms.get("tx") == "highAlarm" or tx >= tx_hi_a:
            add_iss("warn", "Công suất phát vượt ngưỡng cao", f"Tx = {tx:.2f} dBm",
                    "Kiểm tra nhiệt độ module và nguồn cấp SFP.")

    if temp is not None:
        if alarms.get("temp") == "highAlarm" or temp >= tp_hi_a:
            add_iss("crit", "Nhiệt độ module quang quá cao", f"Temp = {temp:.1f}°C (ngưỡng ≥ {tp_hi_a:.0f}°C)",
                    "Kiểm tra quạt tản nhiệt switch, quạt hút tủ rack và khe thoáng quanh cụm cổng SFP+.")
        elif alarms.get("temp") == "highWarning" or temp >= tp_hi_w:
            add_iss("warn", "Nhiệt độ module quang cao", f"Temp = {temp:.1f}°C (ngưỡng ≥ {tp_hi_w:.0f}°C)",
                    "Kiểm tra lưu thông gió tủ rack; tránh cắm dày đặc nhiều module 10G-T/20km sát nhau nếu không đủ gió.")

    if bias is not None:
        if alarms.get("bias") == "highAlarm" or bias >= bi_hi_a:
            add_iss("crit", "Dòng Bias laser quá cao (Lão hóa SFP)", f"Bias = {bias:.2f} mA (ngưỡng ≥ {bi_hi_a:.0f} mA)",
                    "Laser đang phải đẩy dòng lớn để bù suy hao nội bộ — lên kế hoạch thay module quang sớm.")
        elif alarms.get("bias") == "highWarning" or bias >= bi_hi_w:
            add_iss("warn", "Dòng Bias laser tăng cao", f"Bias = {bias:.2f} mA",
                    "Theo dõi xu hướng công suất Tx; chuẩn bị sẵn module dự phòng.")

    if volt is not None and (volt < 3.0 or volt > 3.6):
        add_iss("warn", "Điện áp cấp SFP bất thường", f"Voltage = {volt:.3f} V (chuẩn 3.15–3.45 V)",
                "Kiểm tra nguồn cấp switch hoặc thử cắm module sang khe SFP khác.")

    dom["status"] = worst
    dom["issues"] = issues
    dom["summary"] = issues[0]["title"] if issues else "Tín hiệu quang bình thường"
    return dom


def collect_optical_dom(device, ports, sys_obj_id="", sys_descr="", model="", timeout=3):
    dom_by_if = {}
    oid_l = (sys_obj_id or "").strip().lstrip(".")
    txt = f"{sys_descr} {model}".lower()

    if oid_l.startswith("1.3.6.1.4.1.10456.") or "planet" in txt or "sgs-" in txt:
        raw_tbl = bulk_walk_by_suffix(device, OID_PLANET_SFP_BASE, timeout=max(3, timeout), retries=0)
        by_idx = {}
        for sk, (_, val) in raw_tbl.items():
            ps = sk.split(".")
            if len(ps) == 2 and ps[0].isdigit() and ps[1].isdigit():
                by_idx.setdefault(int(ps[1]), {})[int(ps[0])] = val
        for ifx, cols in by_idx.items():
            if ifx not in ports: continue
            def _pi(c):
                v = parse_int(cols.get(c), -65535)
                return None if (v == -65535 or v <= -65000) else v
            tx_r, rx_r, tp_r, vl_r, bi_r = _pi(2), _pi(3), _pi(4), _pi(5), _pi(6)
            if tx_r is None and rx_r is None and tp_r is None: continue
            th = {}
            for col_i, tk, div in (
                (24, "volt_hi_alarm", 10000.0), (25, "volt_hi_warn", 10000.0), (26, "volt_lo_warn", 10000.0), (27, "volt_lo_alarm", 10000.0),
                (28, "temp_hi_alarm", 256.0), (29, "temp_hi_warn", 256.0), (30, "temp_lo_warn", 256.0), (31, "temp_lo_alarm", 256.0),
                (32, "bias_hi_alarm", 500.0), (33, "bias_hi_warn", 500.0), (34, "bias_lo_warn", 500.0), (35, "bias_lo_alarm", 500.0),
                (36, "tx_hi_alarm", 100.0), (37, "tx_hi_warn", 100.0), (38, "tx_lo_warn", 100.0), (39, "tx_lo_alarm", 100.0),
                (40, "rx_hi_alarm", 100.0), (41, "rx_hi_warn", 100.0), (42, "rx_lo_warn", 100.0), (43, "rx_lo_alarm", 100.0),
            ):
                tv = _pi(col_i)
                if tv is not None: th[tk] = round(tv / div, 2)
            dom = {
                "source": "PLANET-DDM",
                "vendor": clean_str_val(cols.get(7, "")),
                "model": clean_str_val(cols.get(44, "")),
                "serial": clean_str_val(cols.get(23, "")),
                "distance_m": _pi(18) or 0,
                "wavelength_nm": _pi(19) or 0,
                "tx_dbm": round(tx_r / 100.0, 2) if tx_r is not None else None,
                "rx_dbm": round(rx_r / 100.0, 2) if rx_r is not None else None,
                "temp_c": round(tp_r / 256.0, 1) if tp_r is not None else None,
                "voltage_v": round(vl_r / 10000.0, 3) if vl_r is not None else None,
                "bias_ma": round(bi_r * 0.002, 2) if bi_r is not None else None,
                "thresholds": th, "alarms": {},
            }
            dom_by_if[ifx] = _eval_dom_status_and_advice(dom)
        return dom_by_if

    is_csb = any(k in txt for k in ("c1200", "c1300", "cbs", "sg2", "sg3", "sg5", "sx3", "sx5", "small business"))
    if is_csb:
        fiber_ifs = [idx for idx, p in ports.items() if p.get("is_physical") and p.get("oper_status") == 1 and (p.get("media_type") in ("SFP", "SFP+", "QSFP+") or is_fiber_name(p.get("name")))]
        alarm_lbl = {1: "notRelevant", 2: "noAlarm", 3: "lowWarning", 4: "highWarning", 5: "lowAlarm", 6: "highAlarm"}
        for ifx in fiber_ifs[:16]:
            oids = []
            for tt in (5, 6, 7, 8, 9):
                oids.extend([f"{OID_CISCOSB_PHY_RES}.{ifx}.{tt}", f"{OID_CISCOSB_PHY_UNIT}.{ifx}.{tt}", f"{OID_CISCOSB_PHY_ALARM}.{ifx}.{tt}"])
            res_map = {o: v for o, _, v in snmp_get(device, oids, timeout=max(4, timeout), retries=0, raise_on_error=False)}
            if not res_map: continue
            def _csb_val(tt):
                rk = f"{OID_CISCOSB_PHY_RES}.{ifx}.{tt}"
                if rk not in res_map: return None, None, "noAlarm"
                rv = parse_int(res_map[rk], None)
                uv = parse_int(res_map.get(f"{OID_CISCOSB_PHY_UNIT}.{ifx}.{tt}"), 0)
                av = alarm_lbl.get(parse_int(res_map.get(f"{OID_CISCOSB_PHY_ALARM}.{ifx}.{tt}"), 2), "noAlarm")
                return rv, uv, av
            t_v, t_u, t_a = _csb_val(5); v_v, v_u, v_a = _csb_val(6); b_v, b_u, b_a = _csb_val(7); tx_v, tx_u, tx_a = _csb_val(8); rx_v, rx_u, rx_a = _csb_val(9)
            if all(x is None for x in (t_v, tx_v, rx_v)): continue
            def _scale_pwr(val, unit):
                if val is None: return None
                if unit == 17: return round(val / 1000.0, 2)
                if unit == 16: return round(val / 10.0, 2)
                if unit == 11 and val > 0: return round(10.0 * math.log10(val / 1000.0), 2)
                return round(val / 1000.0, 2)
            dom = {
                "source": "CISCOSB-PHY",
                "vendor": "", "model": "", "serial": "", "distance_m": 0, "wavelength_nm": 0,
                "temp_c": round(float(t_v), 1) if t_v is not None else None,
                "voltage_v": round(v_v / (1_000_000.0 if v_u == 8 else 1000.0), 3) if v_v is not None else None,
                "bias_ma": round(b_v / (1000.0 if b_u == 10 else 1.0), 2) if b_v is not None else None,
                "tx_dbm": _scale_pwr(tx_v, tx_u), "rx_dbm": _scale_pwr(rx_v, rx_u),
                "thresholds": {}, "alarms": {"temp": t_a, "volt": v_a, "bias": b_a, "tx": tx_a, "rx": rx_a},
            }
            dom_by_if[ifx] = _eval_dom_status_and_advice(dom)
        return dom_by_if

    if oid_l.startswith("1.3.6.1.4.1.9."):
        s_vals = bulk_walk_by_suffix(device, OID_CISCO_ENTSENS_VAL, timeout=timeout, retries=0)
        if s_vals:
            s_types = bulk_walk_by_suffix(device, OID_CISCO_ENTSENS_TYPE, timeout=timeout, retries=0)
            s_scales = bulk_walk_by_suffix(device, OID_CISCO_ENTSENS_SCALE, timeout=timeout, retries=0)
            s_precs = bulk_walk_by_suffix(device, OID_CISCO_ENTSENS_PREC, timeout=timeout, retries=0)
            s_stats = bulk_walk_by_suffix(device, OID_CISCO_ENTSENS_STAT, timeout=timeout, retries=0)
            e_names = bulk_walk_by_suffix(device, OID_ENT_NAME, timeout=timeout, retries=0)
            cname_to_if = {canon_ifname(p["name"]): idx for idx, p in ports.items()}
            scale_pow = {1:-24,2:-21,3:-18,4:-15,5:-12,6:-9,7:-6,8:-3,9:0,10:3,11:6,12:9,13:12,14:15,15:18,16:21,17:24}
            grouped = {}
            for ek, (_, rv_s) in s_vals.items():
                if parse_int(s_stats.get(ek, ("", "1"))[1], 1) != 1: continue
                enm = clean_str_val(e_names.get(ek, ("", ""))[1])
                if not enm: continue
                m_if = re.match(r"^([A-Za-z]+\d+(?:/\d+){1,2})\s+(.+)$", enm)
                if not m_if: continue
                ifx = cname_to_if.get(canon_ifname(m_if.group(1)))
                if ifx is None: continue
                styp = parse_int(s_types.get(ek, ("", "0"))[1], 0)
                spow = scale_pow.get(parse_int(s_scales.get(ek, ("", "9"))[1], 9), 0)
                prec = max(0, min(6, parse_int(s_precs.get(ek, ("", "0"))[1], 0)))
                val = parse_int(rv_s, 0) * (10 ** (spow - prec))
                kind_txt = m_if.group(2).lower()
                g = grouped.setdefault(ifx, {"source": "CISCO-DOM", "vendor": "", "model": "", "serial": "", "distance_m": 0, "wavelength_nm": 0, "thresholds": {}, "alarms": {}})
                if "receive" in kind_txt or "rx" in kind_txt:
                    g["rx_dbm"] = round(val, 2) if styp == 14 else (round(10.0 * math.log10(val * 1000.0), 2) if val > 0 else -40.0)
                elif "transmit" in kind_txt or "tx" in kind_txt:
                    g["tx_dbm"] = round(val, 2) if styp == 14 else (round(10.0 * math.log10(val * 1000.0), 2) if val > 0 else -40.0)
                elif "temp" in kind_txt and styp == 8: g["temp_c"] = round(val, 1)
                elif "volt" in kind_txt: g["voltage_v"] = round(val, 3)
                elif "bias" in kind_txt or "current" in kind_txt: g["bias_ma"] = round(val * 1000.0, 2)
            for ifx, dom in grouped.items():
                if dom.get("rx_dbm") is not None or dom.get("tx_dbm") is not None:
                    dom_by_if[ifx] = _eval_dom_status_and_advice(dom)
    return dom_by_if


ERR_COUNTER_KEYS = (
    "in_errors", "out_errors", "in_discards", "out_discards",
    "fcs_errors", "align_errors", "late_collisions", "frame_too_longs", "symbol_errors",
    "in_ucast_pkts", "out_ucast_pkts",
)


def collect_port_error_counters(device, timeout=3):
    """Thu thập bộ đếm lỗi gói tin IF-MIB & EtherLike-MIB + tổng số gói (64-bit fallback 32-bit) để tính tỷ lệ lỗi (%)."""
    out, ok_keys = {}, set()
    to_sec = max(3, int(timeout))
    for oid, key in (
        (OID_IF_IN_DISCARDS, "in_discards"), (OID_IF_IN_ERRORS, "in_errors"),
        (OID_IF_OUT_DISCARDS, "out_discards"), (OID_IF_OUT_ERRORS, "out_errors"),
        (OID_DOT3_FCS_ERR, "fcs_errors"), (OID_DOT3_ALIGN_ERR, "align_errors"),
        (OID_DOT3_LATE_COLL, "late_collisions"), (OID_DOT3_TOO_LONG, "frame_too_longs"),
        (OID_DOT3_SYMBOL_ERR, "symbol_errors"),
    ):
        res = bulk_walk_by_suffix(device, oid, timeout=to_sec, retries=1)
        if res:
            ok_keys.add(key)
            for sk, (_, val) in res.items():
                if sk.isdigit():
                    out.setdefault(int(sk), {})[key] = max(0, parse_int(val, 0))
    # Packet counters (64-bit ưu tiên, fallback 32-bit nếu thiết bị không trả HC)
    for hc_oid, lo_oid, key in (
        (OID_IF_HC_IN_UCAST_PKTS, OID_IF_IN_UCAST_PKTS, "in_ucast_pkts"),
        (OID_IF_HC_OUT_UCAST_PKTS, OID_IF_OUT_UCAST_PKTS, "out_ucast_pkts"),
    ):
        res = bulk_walk_by_suffix(device, hc_oid, timeout=to_sec, retries=1) or bulk_walk_by_suffix(device, lo_oid, timeout=to_sec, retries=0)
        if res:
            ok_keys.add(key)
            for sk, (_, val) in res.items():
                if sk.isdigit():
                    out.setdefault(int(sk), {})[key] = max(0, parse_int(val, 0))
    return out, ok_keys


def compute_port_error_deltas(p, o, ec, ok_keys, poll_epoch):
    """Tính delta, tốc độ tăng (/phút) và tỷ lệ lỗi (%) so với tổng số gói tin qua cổng.
    Chống lỗi baseline lượt đầu, chống timeout reset 0, và chống khuếch đại khi bấm Quét ngay < 25s."""
    o_err_ts = float(o.get("err_updated_at") or 0)
    pop = int(o.get("oper_status") or 2)
    dt_err = poll_epoch - o_err_ts if o_err_ts > 0 else 0.0

    if p["oper_status"] == 1 and pop == 1 and o_err_ts > 0 and 0 < dt_err < 25.0:
        for ek in ERR_COUNTER_KEYS:
            p[ek] = int(o.get(ek) or 0)
        deltas = {
            "err_in_rate": float(o.get("err_in_rate") or 0), "err_out_rate": float(o.get("err_out_rate") or 0),
            "disc_in_rate": float(o.get("disc_in_rate") or 0), "disc_out_rate": float(o.get("disc_out_rate") or 0),
            "fcs_rate": float(o.get("fcs_rate") or 0),
            "err_in_pct": float(o.get("err_in_pct") or 0), "err_out_pct": float(o.get("err_out_pct") or 0),
            "disc_in_pct": float(o.get("disc_in_pct") or 0), "disc_out_pct": float(o.get("disc_out_pct") or 0),
            "d_ein": 0, "d_eout": 0, "d_din": 0, "d_dout": 0, "d_fcs": 0,
            "d_late": 0, "d_align": 0, "d_long": 0, "d_sym": 0,
            "d_in_pkts": 0, "d_out_pkts": 0,
        }
        return deltas, o_err_ts, True, None

    valid_cols = set()
    for ek in ERR_COUNTER_KEYS:
        if ek in ok_keys and ek in ec:
            p[ek] = ec[ek]
            valid_cols.add(ek)
        else:
            p[ek] = int(o.get(ek) or 0)

    deltas = {
        "err_in_rate": 0.0, "err_out_rate": 0.0, "disc_in_rate": 0.0, "disc_out_rate": 0.0, "fcs_rate": 0.0,
        "err_in_pct": 0.0, "err_out_pct": 0.0, "disc_in_pct": 0.0, "disc_out_pct": 0.0,
        "d_ein": 0, "d_eout": 0, "d_din": 0, "d_dout": 0, "d_fcs": 0,
        "d_late": 0, "d_align": 0, "d_long": 0, "d_sym": 0,
        "d_in_pkts": 0, "d_out_pkts": 0,
    }
    raw_tuple = None
    if p["oper_status"] == 1 and pop == 1 and o_err_ts > 0 and dt_err >= 25.0:
        dt_min = max(dt_err / 60.0, 0.5)
        def _diff(ek):
            if ek not in valid_cols:
                return 0
            old_v = int(o.get(ek) or 0)
            return (p[ek] - old_v) if p[ek] >= old_v else 0

        d_ein, d_eout = _diff("in_errors"), _diff("out_errors")
        d_din, d_dout = _diff("in_discards"), _diff("out_discards")
        d_fcs = _diff("fcs_errors")
        d_late, d_align, d_long, d_sym = _diff("late_collisions"), _diff("align_errors"), _diff("frame_too_longs"), _diff("symbol_errors")

        # Tổng gói tin chiều In / Out; fallback ước lượng từ delta bytes (~700B/gói) nếu thiết bị không trả counter gói
        d_in_pkts = _diff("in_ucast_pkts")
        d_out_pkts = _diff("out_ucast_pkts")
        if d_in_pkts == 0:
            pi = int(o.get("in_octets") or 0)
            if p.get("in_octets", 0) > pi and pi > 0:
                d_in_pkts = (p["in_octets"] - pi) // 700
        if d_out_pkts == 0:
            po = int(o.get("out_octets") or 0)
            if p.get("out_octets", 0) > po and po > 0:
                d_out_pkts = (p["out_octets"] - po) // 700

        def _pct(err_d, pkt_d):
            if err_d <= 0:
                return 0.0
            denom = pkt_d + err_d
            return round((err_d * 100.0) / denom, 2) if denom > 0 else 0.0

        deltas.update({
            "err_in_rate": round(d_ein / dt_min, 2), "err_out_rate": round(d_eout / dt_min, 2),
            "disc_in_rate": round(d_din / dt_min, 2), "disc_out_rate": round(d_dout / dt_min, 2),
            "fcs_rate": round(d_fcs / dt_min, 2),
            "err_in_pct": _pct(d_ein, d_in_pkts), "err_out_pct": _pct(d_eout, d_out_pkts),
            "disc_in_pct": _pct(d_din, d_in_pkts), "disc_out_pct": _pct(d_dout, d_out_pkts),
            "d_ein": d_ein, "d_eout": d_eout, "d_din": d_din, "d_dout": d_dout, "d_fcs": d_fcs,
            "d_late": d_late, "d_align": d_align, "d_long": d_long, "d_sym": d_sym,
            "d_in_pkts": d_in_pkts, "d_out_pkts": d_out_pkts,
        })
        if (d_ein + d_eout + d_fcs + d_din + d_dout) > 0:
            raw_tuple = (d_ein, d_eout, d_fcs, d_din, d_dout)
    return deltas, poll_epoch, False, raw_tuple


def diagnose_port_l1_l2(p, deltas, dom=None):
    items = []
    worst = "ok"
    def push(level, code, title, detail, suggestion):
        nonlocal worst
        items.append({"code": code, "level": level, "title": title, "detail": detail, "suggestion": suggestion})
        if level == "crit" or (level == "warn" and worst == "ok"):
            worst = level

    mode = (p.get("mode") or "").lower()
    media = (p.get("media_type") or "").upper()
    is_tunnel = (mode == "tunnel" or media == "TUNNEL")
    is_vlan = (mode == "vlan" or media == "VLAN")
    is_fiber = (media in ("SFP", "SFP+", "QSFP+"))

    # Cảnh báo ngay nếu đường hầm VPN đã từng hoạt động (Admin Up) nhưng hiện bị Down
    if is_tunnel and int(p.get("admin_status") or 2) == 1 and p.get("oper_status") != 1:
        last_up = (p.get("last_seen_up") or "").strip()
        if last_up:
            lvl = "crit"
            try:
                age_days = (datetime.now() - datetime.strptime(last_up, "%Y-%m-%d %H:%M:%S")).total_seconds() / 86400.0
                if age_days > 7.0:
                    lvl = "warn"
            except ValueError:
                pass
            push(lvl, "vpn_down", "Đường hầm VPN đang Down",
                 f"Admin: Up · Oper: Down · Hoạt động cuối: {last_up}",
                 "Kiểm tra trạng thái Phase 1 / Phase 2 IPsec, kết nối đường Internet WAN hai đầu và log VPN trên FortiGate.")

    if p.get("oper_status") == 1:
        fcs_r, ein_r, eout_r = deltas.get("fcs_rate", 0.0), deltas.get("err_in_rate", 0.0), deltas.get("err_out_rate", 0.0)
        din_r, dout_r = deltas.get("disc_in_rate", 0.0), deltas.get("disc_out_rate", 0.0)
        ein_pct, eout_pct = deltas.get("err_in_pct", 0.0), deltas.get("err_out_pct", 0.0)
        din_pct, dout_pct = deltas.get("disc_in_pct", 0.0), deltas.get("disc_out_pct", 0.0)
        d_ein, d_eout = deltas.get("d_ein", 0), deltas.get("d_eout", 0)
        d_din, d_dout, d_fcs = deltas.get("d_din", 0), deltas.get("d_dout", 0), deltas.get("d_fcs", 0)
        d_in_pkts, d_out_pkts = deltas.get("d_in_pkts", 0), deltas.get("d_out_pkts", 0)
        d_late, d_align, d_long, d_sym = deltas.get("d_late", 0), deltas.get("d_align", 0), deltas.get("d_long", 0), deltas.get("d_sym", 0)
        duplex, spd, prev_spd = p.get("duplex") or "", int(p.get("speed_mbps") or 0), int(p.get("prev_speed_mbps") or 0)

        if is_tunnel:
            # VPN IPsec: chỉ cảnh báo khi tỷ lệ rớt gói thực sự ảnh hưởng (>= 1.5% cảnh báo, >= 5% nghiêm trọng)
            # và có lưu lượng thực (>= 200 gói) hoặc tốc độ rớt rất lớn (>= 120-180 gói/phút)
            in_warn = d_ein >= 30 and ein_r >= 20.0 and ((d_in_pkts >= 200 and ein_pct >= 1.5) or ein_r >= 120.0)
            out_warn = d_eout >= 50 and eout_r >= 30.0 and ((d_out_pkts >= 200 and eout_pct >= 1.5) or eout_r >= 180.0)
            in_crit = d_ein >= 100 and ein_r >= 60.0 and ((d_in_pkts >= 200 and ein_pct >= 5.0) or ein_r >= 300.0)
            out_crit = d_eout >= 150 and eout_r >= 100.0 and ((d_out_pkts >= 200 and eout_pct >= 5.0) or eout_r >= 400.0)
            if in_warn or out_warn or in_crit or out_crit:
                lvl = "crit" if (in_crit or out_crit) else "warn"
                parts = []
                if ein_r > 0: parts.append(f"InErr +{ein_r:.1f}/p ({ein_pct:.2f}%)")
                if eout_r > 0: parts.append(f"OutErr +{eout_r:.1f}/p ({eout_pct:.2f}%)")
                push(lvl, "vpn_err", "Rớt gói cao trên đường hầm VPN IPsec",
                     " · ".join(parts) or f"InErr +{ein_r:.1f}/p · OutErr +{eout_r:.1f}/p",
                     "Thường do packet loss/jitter trên đường Internet WAN, gói ESP đến lệch thứ tự (anti-replay), rekey Phase 2, lệch MTU/TCP-MSS hoặc route đẩy traffic không khớp Phase 2 Selector. Kiểm tra chất lượng đường WAN đi chi nhánh, log IPsec và tỷ lệ txe/txp trên FortiGate.")
        elif is_vlan:
            if d_dout >= 100 and dout_r >= 50.0 and ((d_out_pkts >= 500 and dout_pct >= 1.5) or dout_r >= 300.0):
                push("warn", "vlan_disc", "Nghẽn / Drop gói trên VLAN Sub-interface",
                     f"OutDiscards +{dout_r:.1f}/p ({dout_pct:.2f}%, +{d_dout})",
                     "Kiểm tra lưu lượng băng thông tổng của interface vật lý/LAG chứa VLAN này và các chính sách traffic shaper/QoS.")
        else:
            # Cổng vật lý / LAG (Đồng RJ45 hoặc Quang SFP/SFP+)
            if duplex == "Half" or d_late >= 2:
                lvl = "crit" if (d_late >= 2 or ein_r >= 2.0) else "warn"
                push(lvl, "duplex", "Lệch chế độ Duplex / Half Duplex",
                     f"Duplex: {duplex or '—'} · Late Collisions +{d_late} · Alignment +{d_align}",
                     "Kiểm tra 2 đầu xem có 1 đầu đang ép cứng 100/Full còn đầu kia để Auto-Negotiation không; đồng thời kiểm tra chiều dài cáp đồng (<100m).")

            # Chỉ cảnh báo tụt 1G -> 100M (lỗi đứt cặp dây). Bỏ qua 10M Full không lỗi (Sleep / Wake-on-LAN).
            if (not is_fiber) and p.get("is_physical") and prev_spd >= 1000 and spd == 100:
                push("warn", "speed_drop", "Tụt tốc độ cổng từ 1G xuống 100M",
                     f"Tốc độ hiện tại 100M (trước đây từng chạy {prev_spd}M)",
                     "Dấu hiệu điển hình của đứt ngầm 1/4 cặp dây đồng hoặc lỏng chân tiếp xúc RJ45. Dùng máy đo cáp test đủ 8 sợi, bấm lại đầu hạt hoặc thay dây patch cord.")

            # Lỗi CRC / Input Errors trên cổng vật lý: kết hợp số gói + tỷ lệ % hợp lý (bỏ qua nhiễu cực nhỏ <0.1% trên cổng tải lớn)
            crc_warn = (d_fcs >= 3 and fcs_r >= 1.0 and (ein_pct >= 0.1 or fcs_r >= 10.0)) or (d_ein >= 5 and ein_r >= 2.0 and (ein_pct >= 0.2 or ein_r >= 20.0)) or d_sym >= 5
            crc_crit = (d_fcs >= 20 and fcs_r >= 10.0 and (ein_pct >= 1.0 or fcs_r >= 50.0)) or (d_ein >= 30 and ein_r >= 20.0 and (ein_pct >= 2.0 or ein_r >= 100.0))
            if crc_warn or crc_crit:
                lvl = "crit" if crc_crit else "warn"
                pct_s = f" ({ein_pct:.2f}%)" if ein_pct > 0 else ""
                if is_fiber:
                    rx_note = f" · Rx DOM: {dom['rx_dbm']} dBm" if (dom and dom.get("rx_dbm") is not None) else ""
                    push(lvl, "crc_fiber", "Phát sinh lỗi khung tin / CRC trên tuyến quang",
                         f"InErr +{ein_r:.1f}/p{pct_s} · FCS +{fcs_r:.1f}/p · Symbol +{d_sym}{rx_note}",
                         "Kiểm tra công suất thu Rx DOM (suy hao hoặc chói quang), lau sạch đầu nối LC/SC và kiểm tra dây nhảy quang.")
                else:
                    push(lvl, "crc_copper", "Phát sinh lỗi CRC / Lỗi vật lý trên cáp đồng",
                         f"InErr +{ein_r:.1f}/p{pct_s} · FCS +{fcs_r:.1f}/p · Align +{d_align}",
                         "Kiểm tra hạt mạng RJ45 hai đầu, dây nhảy patch panel, hoặc đường dây đi sát nguồn điện/đèn huỳnh quang gây nhiễu.")

            if d_eout >= 10 and eout_r >= 3.0 and (eout_pct >= 0.5 or eout_r >= 25.0):
                push("warn", "out_err", "Phát sinh lỗi chiều gửi (Out Errors)",
                     f"OutErr +{eout_r:.1f}/p ({eout_pct:.2f}%, tổng {p.get('out_errors', 0)})",
                     "Kiểm tra trạng thái đàm phán tốc độ/duplex với thiết bị đầu bên kia hoặc thử đổi sang cổng switch khác để loại trừ lỗi phần cứng cổng.")

            if d_long >= 3 and (d_ein > 0 or mode != "trunk"):
                push("warn", "mtu", "Lệch kích thước MTU / Jumbo Frame (Giants)",
                     f"FrameTooLongs tăng +{d_long} (MTU cổng: {p.get('mtu') or 1500})",
                     "Một đầu đang bật Jumbo Frame (MTU 9000) trong khi đầu kia để 1500. Đồng bộ lại MTU giữa 2 thiết bị.")

            # Nghẽn bộ đệm đầu ra (Out Discards): chỉ báo khi >= 1.5% gói bị drop hoặc burst rất nặng >= 250 gói/p
            if d_dout >= 50 and dout_r >= 20.0 and ((d_out_pkts >= 500 and dout_pct >= 1.5) or dout_r >= 250.0):
                lvl = "crit" if (d_dout >= 500 and dout_r >= 200.0 and ((d_out_pkts >= 1000 and dout_pct >= 5.0) or dout_r >= 1000.0)) else "warn"
                push(lvl, "out_disc", "Nghẽn bộ đệm đầu ra (Out Discards)",
                     f"OutDiscards +{dout_r:.1f}/p ({dout_pct:.2f}%, +{d_dout}, tổng {p.get('out_discards', 0)})",
                     "Thường gặp khi lưu lượng burst cao hoặc đổ từ cổng 10G/1G xuống cổng tốc độ thấp hơn. Xem biểu đồ Peak băng thông; nếu thường xuyên >70% nên cân nhắc gộp LAG hoặc nâng uplink.")

            if d_din >= 50 and din_r >= 20.0 and ein_r < 2.0 and ((d_in_pkts >= 500 and din_pct >= 1.5) or din_r >= 250.0):
                push("warn", "in_disc", "Gói tin đầu vào bị loại bỏ (In Discards)",
                     f"InDiscards +{din_r:.1f}/p ({din_pct:.2f}%, +{d_din}, tổng {p.get('in_discards', 0)})",
                     "Không phải lỗi cáp — thường do storm-control broadcast, ACL, QoS hoặc VLAN chưa được allow trên cổng Trunk.")

    if dom and dom.get("issues"):
        for di in dom["issues"]:
            push(di["level"], "dom", di["title"], di["detail"], di["suggestion"])

    tot_hist = int(p.get("in_errors", 0)) + int(p.get("out_errors", 0)) + int(p.get("fcs_errors", 0))
    if not items and tot_hist > 0:
        summary = f"Có {tot_hist:,} lỗi lịch sử (hiện không tăng thêm)"
    elif items:
        summary = items[0]["title"] + (f" (+{len(items)-1} mục)" if len(items) > 1 else "")
    else:
        summary = ""
    return worst, summary, items


def _record_port_error_deltas(device_id, ts_int, err_batch):
    if not err_batch or not os.path.exists(METRICS_DB_PATH):
        return
    with METRICS_DB_LOCK:
        mc = get_metrics_conn()
        try:
            mc.executemany(
                "INSERT OR REPLACE INTO port_error_metrics (device_id, if_index, ts, in_err_d, out_err_d, fcs_d, in_disc_d, out_disc_d) VALUES (?,?,?,?,?,?,?,?)",
                err_batch,
            )
            mc.commit()
        finally:
            mc.close()


