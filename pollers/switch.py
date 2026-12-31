#!/usr/bin/env python3
"""Switch SNMP poller (Q-BRIDGE-MIB, Cisco IOS per-VLAN, LAG members, LLDP/CDP, Optical DOM, L1/L2)."""
import json, re, time
from db import DB_LOCK, get_conn, now_str
from snmp_core import *
from pollers.common import (
    collect_entity_info, collect_optical_dom, collect_port_error_counters,
    collect_switch_health, compute_port_error_deltas, detect_ios_vlans,
    detect_port_counts, detect_snmp_type, diagnose_port_l1_l2,
    _record_port_error_deltas,
)

def collect_ios_vlans_and_ports(device, ports, timeout, retries):
    vm_vlan = {int(k): parse_int(v[1], 0) for k, v in walk_by_suffix(device, OID_CISCO_VM_VLAN, timeout=timeout, retries=retries).items() if k.isdigit()}
    voice_vlan = {int(k): parse_int(v[1], 0) for k, v in walk_by_suffix(device, OID_CISCO_VOICE_VLAN, timeout=timeout, retries=retries).items() if k.isdigit()}
    trunk_st = {int(k): parse_int(v[1], 2) for k, v in walk_by_suffix(device, OID_CISCO_TRUNK_STATUS, timeout=timeout, retries=retries).items() if k.isdigit()}
    trunk_state = {int(k): parse_int(v[1], 2) for k, v in walk_by_suffix(device, OID_CISCO_TRUNK_STATE, timeout=timeout, retries=retries).items() if k.isdigit()}
    trunk_nat = {int(k): parse_int(v[1], 1) for k, v in walk_by_suffix(device, OID_CISCO_TRUNK_NATIVE, timeout=timeout, retries=retries).items() if k.isdigit()}
    allowed_by_if = {}
    for base_oid, offset in ((OID_CISCO_TRUNK_VLANS_1K,0),(OID_CISCO_TRUNK_VLANS_2K,1024),(OID_CISCO_TRUNK_VLANS_3K,2048),(OID_CISCO_TRUNK_VLANS_4K,3072)):
        for k, (typ, val) in walk_by_suffix(device, base_oid, timeout=timeout, retries=retries, hex_strings=True).items():
            if k.isdigit() and int(k) in ports:
                vs = decode_cisco_vlan_mask(typ, val, offset)
                if vs: allowed_by_if.setdefault(int(k), set()).update(vs)
    for idx, p in ports.items():
        vv = voice_vlan.get(idx, 0)
        if vv and vv not in (0, 4096): p["voice_vlan"] = str(vv)
        if trunk_st.get(idx) == 1 or (trunk_st.get(idx) is None and trunk_state.get(idx) in (1, 5)):
            p["mode"] = "trunk"
            nat, alw = trunk_nat.get(idx, 1), format_vlan_ranges(allowed_by_if.get(idx, set()))
            p["vlan"] = f"Trunk {alw} (N:{nat})" if alw else f"Trunk (N:{nat})"
        elif vm_vlan.get(idx, 0) > 0:
            p["mode"], p["vlan"] = "access", f"VLAN {vm_vlan[idx]}" + (f" / V:{p['voice_vlan']}" if p["voice_vlan"] else "")
        elif p["voice_vlan"]:
            p["mode"], p["vlan"] = "access", f"Voice {p['voice_vlan']}"
    return bool(vm_vlan or trunk_st or voice_vlan or trunk_state), vm_vlan, voice_vlan, trunk_nat


def collect_qbridge_vlans(device, ports, bp_map, timeout, retries):
    def parse_pl(base_oid, has_tm=False):
        latest, out = {}, {}
        for suffix, (typ, val) in walk_by_suffix(device, base_oid, timeout=timeout, retries=retries, hex_strings=True).items():
            parts = suffix.split(".")
            if has_tm:
                if len(parts) < 2 or not parts[0].isdigit() or not parts[1].isdigit(): continue
                tm, vid = int(parts[0]), int(parts[1])
                if vid in latest and tm < latest[vid]: continue
                latest[vid] = tm
            else:
                if not suffix.isdigit(): continue
                vid = int(suffix)
            if 1 <= vid <= 4094:
                bps = decode_portlist(typ, val)
                if bps: out[vid] = bps
        return out

    eg_vid = parse_pl(OID_DOT1Q_STATIC_EGRESS, False); eg_vid.update(parse_pl(OID_DOT1Q_CURRENT_EGRESS, True))
    un_vid = parse_pl(OID_DOT1Q_STATIC_UNTAGGED, False); un_vid.update(parse_pl(OID_DOT1Q_CURRENT_UNTAGGED, True))
    port_eg, port_un = {}, {}
    for vid, bps in eg_vid.items():
        for bp in bps:
            i = bp_map.get(bp) if bp_map else (bp if bp in ports else None)
            if i in ports: port_eg.setdefault(i, set()).add(vid)
    for vid, bps in un_vid.items():
        for bp in bps:
            i = bp_map.get(bp) if bp_map else (bp if bp in ports else None)
            if i in ports: port_un.setdefault(i, set()).add(vid)
    pvids = {}
    for k, (_, val) in walk_by_suffix(device, OID_DOT1Q_PVID, timeout=timeout, retries=retries).items():
        if k.isdigit():
            bp = parse_int(k); i = bp_map.get(bp) if bp_map else (bp if bp in ports else None)
            pv = parse_int(val, 0)
            if i in ports and 1 <= pv <= 4094: pvids[i] = pv
    for idx, p in ports.items():
        eg, un = port_eg.get(idx, set()), port_un.get(idx, set())
        pvid = pvids.get(idx, 0) or (next(iter(un)) if len(un) == 1 else 0)
        if len(eg - un) > 0 or len(eg) > 1:
            p["mode"], vt = "trunk", format_vlan_ranges(eg)
            p["vlan"] = f"Trunk {vt} (N:{pvid})" if pvid else f"Trunk {vt}"
        elif len(eg) == 1: p["mode"], p["vlan"] = "access", f"VLAN {next(iter(eg))}"
        elif pvid: p["mode"], p["vlan"] = "access", f"VLAN {pvid}"
    return bool(port_eg or pvids), pvids



def populate_switch_lag_members(device, ports, timeout=3):
    """Thu thập cổng thành viên Po/LAG trên Switch (Cisco IOS, C1200/C1300, PLANET...):
    1) RFC 2863 ifStackStatus: .<higher=LAG>.<lower=member> = 1 (active) — hỗ trợ cả Static EtherChannel lẫn LACP.
    2) IEEE 802.3ad dot3adAggPortAttachedAggID (.13) & SelectedAggID (.12) — lọc agg_idx > 0 tránh dừng sớm vì toàn số 0.
    """
    lag_members = {}
    for sk, (_, val) in walk_by_suffix(device, OID_IF_STACK_STATUS, timeout=timeout, retries=0).items():
        if parse_int(val, 0) != 1:
            continue
        parts = sk.split(".")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            hi, lo = int(parts[0]), int(parts[1])
            if hi in ports and ports[hi]["is_lag"] and lo in ports and ports[lo]["is_physical"]:
                lag_members.setdefault(hi, set()).add(ports[lo]["name"])
    for lacp_oid in (OID_LACP_ATTACHED_AGG, OID_LACP_SELECTED_AGG):
        for sk, (_, val) in walk_by_suffix(device, lacp_oid, timeout=timeout, retries=0).items():
            if not sk.isdigit():
                continue
            mem_idx, agg_idx = int(sk), parse_int(val, 0)
            if agg_idx > 0 and agg_idx in ports and ports[agg_idx]["is_lag"] and mem_idx in ports and ports[mem_idx]["is_physical"]:
                lag_members.setdefault(agg_idx, set()).add(ports[mem_idx]["name"])
    for agg_idx, mnames in lag_members.items():
        ports[agg_idx]["member_ports"] = ", ".join(
            sorted(mnames, key=lambda nm: (tuple(int(x) for x in re.findall(r"\d+", nm)), nm))
        )



def poll_switch(device, timeout, retries, known_switch_names, known_switch_ips):
    ts, poll_epoch = now_str(), time.time()
    sys_map = {o: v for o, _, v in snmp_get(device, [OID_SYS_NAME, OID_SYS_UPTIME, OID_SYS_DESCR], timeout=timeout, retries=retries)}
    sys_name_raw, sys_descr = clean_str_val(sys_map.get(OID_SYS_NAME,"")), clean_str_val(sys_map.get(OID_SYS_DESCR,""))
    sys_uptime = format_uptime(sys_map.get(OID_SYS_UPTIME,""))
    ext = snmp_get(device, [OID_SYS_OBJID], timeout=timeout, retries=retries, raise_on_error=False)
    sys_obj_id = clean_str_val(ext[0][2]) if ext else ""

    auto_ov = int(device.get("auto_override") or 0)
    new_hostname = clean_hostname(sys_name_raw, device["ip"]) if not auto_ov else device["hostname"]
    dm, new_serial = collect_entity_info(device, sys_obj_id, sys_descr, timeout, retries)
    new_model = (dm or device.get("model") or "") if not auto_ov else (device.get("model") or "")
    new_serial = new_serial or device.get("serial_num") or ""
    new_snmp_type = detect_snmp_type(device, sys_obj_id, sys_descr, new_model, timeout, retries) if not auto_ov else (device.get("snmp_type") or "qbridge")
    health = collect_switch_health(device, new_snmp_type, timeout, retries)

    if_to = max(4, int(timeout))
    if_names = walk_by_suffix(device, OID_IF_NAME, timeout=if_to, retries=retries, raise_on_error=False)
    if_descrs = walk_by_suffix(device, OID_IF_DESCR, timeout=if_to, retries=retries, raise_on_error=not bool(if_names))
    if_aliases = walk_by_suffix(device, OID_IF_ALIAS, timeout=if_to, retries=retries)
    if_types = walk_by_suffix(device, OID_IF_TYPE, timeout=if_to, retries=retries)
    if len(if_types) < max(len(if_names), len(if_descrs)):
        if_types = walk_by_suffix(device, OID_IF_TYPE, timeout=if_to + 2, retries=retries + 1) or if_types
    if_mtus = walk_by_suffix(device, OID_IF_MTU, timeout=if_to, retries=retries)
    if_admins = walk_by_suffix(device, OID_IF_ADMIN, timeout=if_to, retries=retries)
    if_opers = walk_by_suffix(device, OID_IF_OPER, timeout=if_to, retries=retries)
    if_hspeeds = walk_by_suffix(device, OID_IF_HIGH_SPEED, timeout=if_to, retries=retries)
    if_speeds = walk_by_suffix(device, OID_IF_SPEED, timeout=if_to, retries=retries)
    if_hc_in = walk_by_suffix(device, OID_IF_HC_IN_OCTETS, timeout=if_to, retries=retries)
    if_hc_out = walk_by_suffix(device, OID_IF_HC_OUT_OCTETS, timeout=if_to, retries=retries)
    duplex_map = walk_by_suffix(device, OID_DOT3_DUPLEX, timeout=if_to, retries=retries)

    poe_by_pnum = {}
    for suffix, (_, val) in walk_by_suffix(device, OID_POE_STATUS, timeout=timeout, retries=0).items():
        parts = suffix.split(".")
        if len(parts) == 2 and parts[0] == "1" and parts[1].isdigit():
            st = decode_poe_status(val)
            if st: poe_by_pnum[int(parts[1])] = st

    all_if_idx = sorted({int(k) for k in set(if_names) | set(if_descrs) if k.isdigit()})
    if not all_if_idx: raise RuntimeError("Không đọc được bảng cổng IF-MIB.")

    strict_c = is_cisco_device(sys_obj_id, sys_descr, new_model)
    ports, canon_to_if, phys_cnt = {}, {}, []
    for idx in all_if_idx:
        sk = str(idx)
        name = clean_str_val(if_names.get(sk,("",""))[1]) or clean_str_val(if_descrs.get(sk,("",""))[1])
        if_d = clean_str_val(if_descrs.get(sk,("",""))[1])
        it = parse_int(if_types[sk][1], None) if sk in if_types else None
        op = parse_int(if_opers[sk][1], 2) if sk in if_opers else 2
        lag = 1 if (is_lag_port(it, name) and op != 6) else 0
        phys = 1 if is_physical_port(it, name, if_d, op, strict_cisco=strict_c) else 0
        if not phys and not lag: continue
        if phys: phys_cnt.append({"name": name, "descr": if_d})
        hs = parse_int(if_hspeeds.get(sk,("","0"))[1], 0) or (parse_int(if_speeds.get(sk,("","0"))[1], 0) // 1_000_000)
        ports[idx] = {
            "if_index": idx, "name": name, "if_descr": if_d, "description": clean_str_val(if_aliases.get(sk,("",""))[1]),
            "if_type": it if it is not None else 6, "media_type": "RJ45", "mtu": parse_int(if_mtus.get(sk,("","0"))[1], 0),
            "duplex": decode_duplex(duplex_map.get(sk,("","0"))[1]),
            "admin_status": parse_int(if_admins.get(sk,("","2"))[1], 2), "oper_status": op,
            "speed_mbps": hs, "mode": "", "vlan": "", "voice_vlan": "",
            "ip_addr": "", "parent_if_index": 0, "parent_if_name": "", "member_ports": "",
            "in_octets": parse_int(if_hc_in.get(sk,("","0"))[1], 0), "out_octets": parse_int(if_hc_out.get(sk,("","0"))[1], 0),
            "in_bps": 0, "out_bps": 0, "poe_status": "",
            "is_uplink": lag, "is_lag": lag, "is_physical": phys, "current_mac_count": 0,
        }
        ck = canon_ifname(name)
        if ck: canon_to_if[ck] = idx

    if any(p["is_lag"] for p in ports.values()):
        populate_switch_lag_members(device, ports, timeout)

    new_copper, new_sfp = detect_port_counts(phys_cnt, new_model) if not auto_ov else (int(device.get("copper_count") or 0), int(device.get("sfp_count") or 0))
    for p in ports.values():
        p["media_type"] = detect_media_type(p["name"], p["if_descr"], p["speed_mbps"], bool(p["is_lag"]), new_model, new_copper, new_sfp)
        if p["media_type"] == "RJ45" and poe_by_pnum:
            p["poe_status"] = poe_by_pnum.get(trailing_num(p["name"]), "")

    mac_rows, new_ios_vlans = [], device.get("ios_vlans") or ""
    if new_snmp_type == "cisco_ios":
        found_ios, vm_v, voice_v, tr_nat = collect_ios_vlans_and_ports(device, ports, timeout, retries)
        if not found_ios:
            bp_fb = {parse_int(k): parse_int(v[1]) for k, v in walk_by_suffix(device, OID_BRIDGE_PORT_IFINDEX, timeout=timeout, retries=retries).items() if k.isdigit()}
            collect_qbridge_vlans(device, ports, bp_fb, timeout, retries)
        if auto_ov and (device.get("ios_vlans") or "").strip():
            vlan_list = sorted({int(x) for x in re.split(r"[,\s]+", device["ios_vlans"].strip()) if x.isdigit() and 1 <= int(x) <= 4094})
        else:
            vlan_list = sorted({v for v in (detect_ios_vlans(device, timeout, retries) + list(vm_v.values()) + list(voice_v.values()) + list(tr_nat.values())) if 1 <= v <= 4094})
            if vlan_list: new_ios_vlans = ",".join(str(v) for v in vlan_list)
        vlan_list = vlan_list or [1]
        seen = set()
        for vl in vlan_list:
            bp_map = {parse_int(k): parse_int(v[1]) for k, v in walk_by_suffix(device, OID_BRIDGE_PORT_IFINDEX, timeout=timeout, retries=retries, vlan_ctx=vl).items() if k.isdigit()}
            if not bp_map: continue
            for suffix, (_, val) in walk_by_suffix(device, OID_DOT1D_FDB_PORT, timeout=timeout, retries=retries, vlan_ctx=vl).items():
                octets = suffix.split(".")
                if len(octets) != 6: continue
                if_idx = bp_map.get(parse_int(val))
                if if_idx not in ports: continue
                try: mac = ":".join(f"{int(x):02x}" for x in octets)
                except ValueError: continue
                if mac != "00:00:00:00:00:00" and (if_idx, vl, mac) not in seen:
                    seen.add((if_idx, vl, mac)); mac_rows.append((if_idx, vl, mac))
    else:
        bp_map = {parse_int(k): parse_int(v[1]) for k, v in walk_by_suffix(device, OID_BRIDGE_PORT_IFINDEX, timeout=timeout, retries=retries).items() if k.isdigit()}
        found_qb, pvids = collect_qbridge_vlans(device, ports, bp_map, timeout, retries)
        if not found_qb: collect_ios_vlans_and_ports(device, ports, timeout, retries)
        seen = set()
        q_entries = walk_by_suffix(device, OID_DOT1Q_FDB_PORT, timeout=timeout, retries=retries)
        if q_entries:
            for suffix, (_, val) in q_entries.items():
                parts = suffix.split(".")
                if len(parts) != 7: continue
                bp = parse_int(val); if_idx = bp_map.get(bp) if bp_map else (bp if bp in ports else None)
                if if_idx not in ports: continue
                try: vl, mac = int(parts[0]), ":".join(f"{int(x):02x}" for x in parts[1:])
                except ValueError: continue
                if mac != "00:00:00:00:00:00" and (if_idx, vl, mac) not in seen:
                    seen.add((if_idx, vl, mac)); mac_rows.append((if_idx, vl, mac))
        else:
            for suffix, (_, val) in walk_by_suffix(device, OID_DOT1D_FDB_PORT, timeout=timeout, retries=retries).items():
                octets = suffix.split(".")
                if len(octets) != 6: continue
                bp = parse_int(val); if_idx = bp_map.get(bp) if bp_map else (bp if bp in ports else None)
                if if_idx not in ports: continue
                try: mac = ":".join(f"{int(x):02x}" for x in octets)
                except ValueError: continue
                vl = pvids.get(if_idx, 0)
                if mac != "00:00:00:00:00:00" and (if_idx, vl, mac) not in seen:
                    seen.add((if_idx, vl, mac)); mac_rows.append((if_idx, vl, mac))

    mac_vlans = {}
    for if_idx, vl, _ in mac_rows:
        if 1 <= vl <= 4094: mac_vlans.setdefault(if_idx, set()).add(vl)
    for idx, p in ports.items():
        mvs = mac_vlans.get(idx, set())
        if not mvs: continue
        non1 = {v for v in mvs if v != 1}
        if not p["vlan"]:
            p["mode"], p["vlan"] = ("trunk", f"Trunk {format_vlan_ranges(mvs)}") if len(mvs) > 1 else ("access", f"VLAN {next(iter(mvs))}")
        elif p["mode"] == "access" and p["vlan"] == "VLAN 1" and non1:
            p["mode"], p["vlan"] = ("trunk", f"Trunk {format_vlan_ranges(mvs)} (N:1)") if len(mvs) > 1 else ("access", f"VLAN {next(iter(non1))}")

    loc_map = {}
    for oid in (OID_LLDP_LOC_PORT_DESC, OID_LLDP_LOC_PORT_ID):
        for k, (_, val) in walk_by_suffix(device, oid, timeout=timeout, retries=retries).items():
            if k.isdigit() and int(k) not in loc_map:
                ck = canon_ifname(clean_str_val(val))
                if ck in canon_to_if: loc_map[int(k)] = canon_to_if[ck]
    lldp_g = {}
    for oid, f, hx in (
        (OID_LLDP_REM_SYS_NAME, "name", False),
        (OID_LLDP_REM_PORT_ID, "port_id", False),
        (OID_LLDP_REM_PORT_DESC, "port_desc", False),
        (OID_LLDP_REM_CHASSIS_ID, "chassis_id", True),
        (OID_LLDP_REM_SYS_DESC, "desc", False),
        (OID_LLDP_REM_SYS_CAP, "cap", True),
    ):
        for suffix, (typ, val) in walk_by_suffix(device, oid, timeout=timeout, retries=retries, hex_strings=hx).items():
            parts = suffix.split(".")
            if len(parts) >= 3 and parts[1].isdigit() and parts[2].isdigit():
                lldp_g.setdefault((int(parts[1]), int(parts[2])), {})[f] = (typ, val)
    neighbors = []
    for (lp, _), info in lldp_g.items():
        if_idx = loc_map.get(lp) or (lp if lp in ports else None)
        if if_idx not in ports: continue
        rn = clean_str_val(info.get("name", ("", ""))[1])
        rpr = clean_str_val(info.get("port_id", ("", ""))[1])
        rpd = clean_str_val(info.get("port_desc", ("", ""))[1])
        rpm = norm_mac(rpr) if ("Hex" in info.get("port_id", ("", ""))[0] or re.match(r"^[0-9a-fA-F:\-\.]{12,17}$", rpr)) else ""
        if rpd and (rpm or rpr.isdigit() or not rpr):
            best_rport = rpd
        else:
            best_rport = rpm or rpr or rpd
        rmac = rpm or norm_mac(info.get("chassis_id", ("", ""))[1])
        neighbors.append({"if_index": if_idx, "protocol": "LLDP", "remote_name": rn or rmac, "remote_port": best_rport,
                          "remote_platform": clean_str_val(info.get("desc", ("", ""))[1])[:120], "remote_ip": "", "remote_mac": rmac,
                          "capabilities": decode_lldp_caps(info.get("cap", ("", ""))[1])})
    cdp_g = {}
    for oid, f, hx in ((OID_CDP_DEVICE_ID,"name",False),(OID_CDP_DEVICE_PORT,"port",False),(OID_CDP_PLATFORM,"platform",False),(OID_CDP_ADDRESS,"ip",True)):
        for suffix, (typ, val) in walk_by_suffix(device, oid, timeout=timeout, retries=retries, hex_strings=hx).items():
            parts = suffix.split(".")
            if len(parts) >= 2 and parts[0].isdigit(): cdp_g.setdefault((int(parts[0]), parts[1]), {})[f] = (typ, val)
    for (if_idx, _), info in cdp_g.items():
        if if_idx not in ports: continue
        ip_b = parse_hex_bytes(info.get("ip",("",""))[1])
        neighbors.append({"if_index": if_idx, "protocol": "CDP", "remote_name": clean_str_val(info.get("name",("",""))[1]),
                          "remote_port": clean_str_val(info.get("port",("",""))[1]), "remote_platform": clean_str_val(info.get("platform",("",""))[1])[:120],
                          "remote_ip": ".".join(str(b) for b in ip_b) if len(ip_b) == 4 else "", "remote_mac": "", "capabilities": ""})

    nb_by_if = {}
    for nb in neighbors: nb_by_if.setdefault(nb["if_index"], []).append(nb)

    for idx, p in ports.items():
        nbs = nb_by_if.get(idx, [])
        has_sw = any(is_switch_neighbor(nb, known_switch_names, known_switch_ips) for nb in nbs)
        has_ap = any(is_ap_neighbor(nb) for nb in nbs)
        has_ph = any(is_phone_neighbor(nb) for nb in nbs)
        if p["is_lag"] or has_sw: p["is_uplink"] = 1
        elif has_ap or has_ph: p["is_uplink"] = 0
        elif p["mode"] == "trunk" and not nbs: p["is_uplink"] = 1
        else: p["is_uplink"] = 0

    with DB_LOCK:
        conn = get_conn()
        mac_to_ip = {r["mac"]: r["ip"] for r in conn.execute("SELECT mac, ip FROM arp_table").fetchall()}
        conn.close()

    mac_final, mac_by_if = [], {}
    for if_idx, vl, mac in mac_rows:
        ip = mac_to_ip.get(mac, "")
        mac_final.append((device["id"], if_idx, vl, mac, ip))
        mac_by_if.setdefault(if_idx, []).append((mac, ip, vl))

    port_devs = {}
    for idx, p in ports.items():
        p["current_mac_count"] = len(mac_by_if.get(idx, ()))
        items, seen_l = [], set()
        for nb in nb_by_if.get(idx, []):
            lbl = nb["remote_name"] or nb["remote_mac"] or nb["remote_ip"]
            if not lbl: continue
            extra = " | ".join(x for x in (nb["remote_ip"], nb["remote_mac"]) if x and x != lbl)
            full = f"{lbl} ({extra})" if extra else lbl
            if full.lower() not in seen_l: seen_l.add(full.lower()); items.append(full)
        if not items:
            for mac, ip, _ in mac_by_if.get(idx, [])[:6]:
                lbl = f"{ip} ({mac})" if ip else mac
                if lbl not in seen_l: seen_l.add(lbl); items.append(lbl)
        port_devs[idx] = items[:8]

    err_map, err_ok_keys = collect_port_error_counters(device, timeout=timeout)
    dom_map = collect_optical_dom(device, ports, sys_obj_id=sys_obj_id, sys_descr=sys_descr, model=new_model, timeout=timeout)

    err_delta_batch = []
    with DB_LOCK:
        conn = get_conn()
        try:
            old = {
                r["if_index"]: dict(r)
                for r in conn.execute("SELECT if_index, last_seen_up, last_devices_json, in_octets, out_octets, traffic_updated_at, err_updated_at, oper_status, speed_mbps, prev_speed_mbps, in_errors, out_errors, in_discards, out_discards, fcs_errors, align_errors, late_collisions, frame_too_longs, symbol_errors, in_ucast_pkts, out_ucast_pkts, err_in_rate, err_out_rate, disc_in_rate, disc_out_rate, fcs_rate, err_in_pct, err_out_pct, disc_in_pct, disc_out_pct, diag_level, diag_summary, diag_json FROM ports WHERE device_id=?", (device["id"],)).fetchall()
            }
            conn.execute("DELETE FROM ports WHERE device_id=?", (device["id"],))
            conn.execute("DELETE FROM mac_entries WHERE device_id=?", (device["id"],))
            conn.execute("DELETE FROM neighbors WHERE device_id=?", (device["id"],))

            for idx, p in ports.items():
                o = old.get(idx) or {}
                ps, pd = o.get("last_seen_up") or "", o.get("last_devices_json") or "[]"
                pi, po = int(o.get("in_octets") or 0), int(o.get("out_octets") or 0)
                pep, pop = float(o.get("traffic_updated_at") or 0), int(o.get("oper_status") or 2)
                prev_max_spd = max(int(o.get("prev_speed_mbps") or 0), int(o.get("speed_mbps") or 0) if pop == 1 else 0)
                p["prev_speed_mbps"] = max(prev_max_spd, int(p["speed_mbps"] or 0) if p["oper_status"] == 1 else 0)
                if p["oper_status"] == 1:
                    seen_up = ts
                    devs_json = json.dumps(port_devs[idx], ensure_ascii=False) if port_devs[idx] else pd
                    if pep > 0 and poll_epoch > pep + 5 and pop == 1:
                        dt, max_b = poll_epoch - pep, (p["speed_mbps"] or 10000) * 1_200_000
                        if p["in_octets"] >= pi:
                            rin = int(((p["in_octets"] - pi) * 8) / dt)
                            if rin <= max_b: p["in_bps"] = rin
                        if p["out_octets"] >= po:
                            rout = int(((p["out_octets"] - po) * 8) / dt)
                            if rout <= max_b: p["out_bps"] = rout
                else: seen_up, devs_json = ps, pd
                p["last_seen_up"] = seen_up
                dom_obj = dom_map.get(idx)
                deltas, save_err_ts, keep_diag, raw_t = compute_port_error_deltas(p, o, err_map.get(idx, {}), err_ok_keys, poll_epoch)
                if raw_t:
                    err_delta_batch.append((device["id"], idx, int(poll_epoch), *raw_t))
                if keep_diag and o:
                    diag_lvl, diag_sum, diag_json_str = o.get("diag_level") or "ok", o.get("diag_summary") or "", o.get("diag_json") or "[]"
                else:
                    diag_lvl, diag_sum, diag_items = diagnose_port_l1_l2(p, deltas, dom_obj)
                    diag_json_str = json.dumps(diag_items, ensure_ascii=False)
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
                     p["is_uplink"], p["is_lag"], p["is_physical"], seen_up, devs_json, p["current_mac_count"], ts,
                     p["in_errors"], p["out_errors"], p["in_discards"], p["out_discards"], p["fcs_errors"], p["align_errors"], p["late_collisions"], p["frame_too_longs"], p["symbol_errors"],
                     p["in_ucast_pkts"], p["out_ucast_pkts"],
                     deltas["err_in_rate"], deltas["err_out_rate"], deltas["disc_in_rate"], deltas["disc_out_rate"], deltas["fcs_rate"],
                     deltas["err_in_pct"], deltas["err_out_pct"], deltas["disc_in_pct"], deltas["disc_out_pct"],
                     p["prev_speed_mbps"], diag_lvl, diag_sum, diag_json_str, json.dumps(dom_obj, ensure_ascii=False) if dom_obj else ""),
                )
            if mac_final: conn.executemany("INSERT OR REPLACE INTO mac_entries (device_id, if_index, vlan, mac, ip) VALUES (?,?,?,?,?)", mac_final)
            if neighbors: conn.executemany("INSERT INTO neighbors (device_id, if_index, protocol, remote_name, remote_port, remote_platform, remote_ip, remote_mac, capabilities) VALUES (?,?,?,?,?,?,?,?,?)",
                                           [(device["id"], n["if_index"], n["protocol"], n["remote_name"], n["remote_port"], n["remote_platform"], n["remote_ip"], n["remote_mac"], n["capabilities"]) for n in neighbors])
            conn.execute(
                """UPDATE devices SET hostname=?, model=?, serial_num=?, snmp_type=?, copper_count=?, sfp_count=?, ios_vlans=?,
                   sys_descr=?, sys_uptime=?, cpu_pct=?, cpu_1m=?, cpu_5m=?, mem_used_bytes=?, mem_total_bytes=?, mem_pct=?,
                   temp_c=?, temp_state=?, fan_state=?, psu_state=?, last_poll_at=?, last_poll_status='ok', last_poll_error='' WHERE id=?""",
                (new_hostname, new_model, new_serial, new_snmp_type, new_copper, new_sfp, new_ios_vlans,
                 sys_descr, sys_uptime, health["cpu_pct"], health["cpu_1m"], health["cpu_5m"],
                 health["mem_used_bytes"], health["mem_total_bytes"], health["mem_pct"],
                 health["temp_c"], health["temp_state"], health["fan_state"], health["psu_state"], ts, device["id"]),
            )
            conn.commit()
        finally:
            conn.close()
    _record_port_error_deltas(device["id"], int(poll_epoch), err_delta_batch)
    return f"{new_hostname}: {len(ports)} cổng ({new_copper}+{new_sfp} vật lý), {len(mac_final)} MAC" + (f", {len(dom_map)} DOM" if dom_map else "")


