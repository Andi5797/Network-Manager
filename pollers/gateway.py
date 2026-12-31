#!/usr/bin/env python3
"""Firewall / Gateway SNMP poller (FortiGate health, ifStack hierarchy, WAN/VPN/VLAN, ARP)."""
import ipaddress, json, time
from db import DB_LOCK, get_conn, now_str
from snmp_core import *
from pollers.common import (
    collect_entity_info, collect_gateway_health, collect_port_error_counters,
    compute_port_error_deltas, detect_role, diagnose_port_l1_l2,
    _record_port_error_deltas,
)

def apply_ifstack_hierarchy(ports, stack_edges):
    """Giải mã quan hệ cha-con từ RFC 2863 ifStackStatus: (higher, lower)."""
    phys_lowers = {}
    for hi, lo in stack_edges:
        if hi in ports and lo in ports and ports[lo]["mode"] == "physical":
            phys_lowers.setdefault(hi, set()).add(lo)
    for hi, los in phys_lowers.items():
        p_hi = ports[hi]
        if (
            len(los) >= 2
            and p_hi["mode"] not in ("tunnel", "physical")
            and p_hi.get("if_type") != 135
            and "vlan" not in (p_hi.get("name") or "").lower()
            and "." not in (p_hi.get("name") or "")
        ):
            p_hi["mode"] = "lag"
            p_hi["vlan"] = "Aggregate/LAG"
            p_hi["is_lag"] = 1
            p_hi["is_uplink"] = 1
            p_hi["media_type"] = "LAG"

    lag_members = {}
    for hi, lo in stack_edges:
        if hi == lo or hi not in ports or lo not in ports:
            continue
        p_hi, p_lo = ports[hi], ports[lo]
        if p_hi["mode"] == "lag" and p_lo["mode"] == "physical":
            lag_members.setdefault(hi, set()).add(p_lo["name"])
            continue
        if p_hi["mode"] in ("vlan", "tunnel"):
            cur = p_hi.get("parent_if_index", 0)
            if cur == 0 or (ports.get(cur, {}).get("mode") == "physical" and p_lo["mode"] == "lag"):
                p_hi["parent_if_index"] = lo
                p_hi["parent_if_name"] = p_lo["name"]

    for lag_idx, names in lag_members.items():
        ports[lag_idx]["member_ports"] = ", ".join(sorted(names))

    for idx in ports:
        seen = {idx}
        cur = ports[idx].get("parent_if_index", 0)
        while cur and cur in ports:
            if cur in seen:
                ports[idx]["parent_if_index"] = 0
                ports[idx]["parent_if_name"] = ""
                break
            seen.add(cur)
            cur = ports[cur].get("parent_if_index", 0)




def poll_gateway(device, timeout, retries):
    ts, poll_epoch = now_str(), time.time()
    sys_map = {o: v for o, _, v in snmp_get(device, [OID_SYS_NAME, OID_SYS_UPTIME, OID_SYS_DESCR], timeout=timeout, retries=retries)}
    sys_name_raw, sys_descr = clean_str_val(sys_map.get(OID_SYS_NAME,"")), clean_str_val(sys_map.get(OID_SYS_DESCR,""))
    sys_uptime = format_uptime(sys_map.get(OID_SYS_UPTIME,""))
    auto_ov = int(device.get("auto_override") or 0)
    new_hostname = clean_hostname(sys_name_raw, device["ip"]) if not auto_ov else device["hostname"]
    new_model, new_serial, new_role = device.get("model") or "", device.get("serial_num") or "", device.get("role") or "gateway"

    if not auto_ov:
        ext = snmp_get(device, [OID_SYS_OBJID], timeout=timeout, retries=retries, raise_on_error=False)
        objid = clean_str_val(ext[0][2]) if ext else ""
        dm, ds = collect_entity_info(device, objid, sys_descr, timeout, retries)
        if dm: new_model = dm
        if ds: new_serial = ds
        bp_e = snmp_get(device, [OID_BRIDGE_NUM_PORTS], timeout=timeout, retries=0, raise_on_error=False)
        fwd_e = snmp_get(device, [OID_IP_FWD], timeout=timeout, retries=0, raise_on_error=False)
        new_role = detect_role(objid, sys_descr, parse_int(fwd_e[0][2],0) if fwd_e else 0, parse_int(bp_e[0][2],0) if bp_e else 0, new_model)

    if new_role == "switch":
        with DB_LOCK:
            conn = get_conn()
            conn.execute("UPDATE devices SET role='switch', hostname=?, model=?, serial_num=? WHERE id=?", (new_hostname, new_model, new_serial, device["id"]))
            conn.commit(); conn.close()
        d2 = dict(device); d2.update({"role": "switch", "hostname": new_hostname, "model": new_model, "serial_num": new_serial})
        from pollers.switch import poll_switch
        return poll_switch(d2, timeout, retries, set(), set())

    health, fgt_serial, fgt_ver = collect_gateway_health(device, timeout, retries)
    if fgt_serial: new_serial = fgt_serial
    if fgt_ver and not sys_descr: sys_descr = fgt_ver

    if_names = walk_by_suffix(device, OID_IF_NAME, timeout=timeout, retries=retries)
    if_descrs = walk_by_suffix(device, OID_IF_DESCR, timeout=timeout, retries=retries)
    if_aliases = walk_by_suffix(device, OID_IF_ALIAS, timeout=timeout, retries=retries)
    if_types = walk_by_suffix(device, OID_IF_TYPE, timeout=timeout, retries=retries)
    if_mtus = walk_by_suffix(device, OID_IF_MTU, timeout=timeout, retries=retries)
    if_admins = walk_by_suffix(device, OID_IF_ADMIN, timeout=timeout, retries=retries)
    if_opers = walk_by_suffix(device, OID_IF_OPER, timeout=timeout, retries=retries)
    if_hspeeds = walk_by_suffix(device, OID_IF_HIGH_SPEED, timeout=timeout, retries=retries)
    if_speeds = walk_by_suffix(device, OID_IF_SPEED, timeout=timeout, retries=retries)
    if_hc_in = walk_by_suffix(device, OID_IF_HC_IN_OCTETS, timeout=timeout, retries=retries)
    if_hc_out = walk_by_suffix(device, OID_IF_HC_OUT_OCTETS, timeout=timeout, retries=retries)
    duplex_map = walk_by_suffix(device, OID_DOT3_DUPLEX, timeout=timeout, retries=retries)

    ip_ifidx = walk_by_suffix(device, OID_IP_ADDR_IFIDX, timeout=timeout, retries=retries)
    ip_masks = walk_by_suffix(device, OID_IP_ADDR_MASK, timeout=timeout, retries=retries)
    ip_masks_4 = {}
    for mk, mv in ip_masks.items():
        mp = mk.split(".")
        if len(mp) >= 4 and all(x.isdigit() for x in mp[:4]):
            ip_masks_4.setdefault(".".join(mp[:4]), mv)
    ips_by_if = {}
    for raw_key, (_, val) in ip_ifidx.items():
        parts = raw_key.split(".")
        if len(parts) < 4 or not all(x.isdigit() for x in parts[:4]):
            continue
        ip_str = ".".join(parts[:4])
        if ip_str in ("0.0.0.0", "127.0.0.1") or ip_str.startswith("127."):
            continue
        try:
            ipaddress.IPv4Address(ip_str)
        except ValueError:
            continue
        ifx = parse_int(val, 0)
        if ifx <= 0:
            continue
        mask_entry = ip_masks.get(raw_key) or ip_masks_4.get(ip_str) or ("", "")
        pfx = mask_to_prefix(clean_str_val(mask_entry[1]))
        ips_by_if.setdefault(ifx, set()).add(f"{ip_str}/{pfx}" if pfx is not None else ip_str)

    if_name_lookup, ports = {}, {}
    for idx in sorted({int(k) for k in set(if_names) | set(if_descrs) if k.isdigit()}):
        sk = str(idx)
        name = clean_str_val(if_names.get(sk,("",""))[1]) or clean_str_val(if_descrs.get(sk,("",""))[1])
        if_d = clean_str_val(if_descrs.get(sk,("",""))[1])
        it = parse_int(if_types[sk][1], 0) if sk in if_types else 0
        op = parse_int(if_opers[sk][1], 2) if sk in if_opers else 2
        if name: if_name_lookup[idx] = name
        kind = classify_fortigate_iface(it, name, if_d, op)
        if kind == "skip": continue
        hs = parse_int(if_hspeeds.get(sk,("","0"))[1], 0) or (parse_int(if_speeds.get(sk,("","0"))[1], 0) // 1_000_000)
        is_phys, is_lag = (1 if kind == "physical" else 0), (1 if kind == "lag" else 0)
        mt = detect_media_type(name, if_d, hs, bool(is_lag), new_model, 0, 0, role="gateway", kind=kind)
        ports[idx] = {
            "if_index": idx, "name": name, "description": clean_str_val(if_aliases.get(sk,("",""))[1]),
            "if_type": it, "media_type": mt, "mtu": parse_int(if_mtus.get(sk,("","0"))[1], 0),
            "duplex": decode_duplex(duplex_map.get(sk,("","0"))[1]),
            "admin_status": parse_int(if_admins.get(sk,("","2"))[1], 2), "oper_status": op,
            "speed_mbps": hs, "mode": kind,
            "vlan": {"lag":"Aggregate/LAG", "vlan":"VLAN/Sub-If", "tunnel":"VPN Tunnel", "physical":"Physical"}.get(kind, kind),
            "voice_vlan": "", "ip_addr": ", ".join(sorted(ips_by_if.get(idx, []))),
            "parent_if_index": 0, "parent_if_name": "", "member_ports": "",
            "in_octets": parse_int(if_hc_in.get(sk,("","0"))[1], 0), "out_octets": parse_int(if_hc_out.get(sk,("","0"))[1], 0),
            "in_bps": 0, "out_bps": 0, "poe_status": "",
            "is_uplink": is_lag, "is_lag": is_lag, "is_physical": is_phys, "current_mac_count": 0,
        }

    stack_edges = []
    for suffix, (_, val) in walk_by_suffix(device, OID_IF_STACK_STATUS, timeout=timeout, retries=retries).items():
        if parse_int(val, 0) != 1: continue
        parts = suffix.split(".")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            hi, lo = int(parts[0]), int(parts[1])
            if hi > 0 and lo > 0 and hi != lo: stack_edges.append((hi, lo))
    apply_ifstack_hierarchy(ports, stack_edges)

    copper_cnt = sum(1 for p in ports.values() if p["is_physical"] and p["media_type"] not in ("SFP", "SFP+", "QSFP+"))
    sfp_cnt = sum(1 for p in ports.values() if p["is_physical"] and p["media_type"] in ("SFP", "SFP+", "QSFP+"))

    arp = {}
    for oid, need_ip4 in ((OID_ARP_LEGACY, False), (OID_ARP_NEW, True)):
        for suffix, (_, val) in walk_by_suffix(device, oid, timeout=timeout, retries=retries, hex_strings=True).items():
            parts = suffix.split(".")
            if (not need_ip4 and len(parts) >= 5) or (need_ip4 and len(parts) >= 7 and parts[1] == "1" and parts[2] == "4"):
                mac = norm_mac(val)
                if mac and mac != "00:00:00:00:00:00":
                    ifx = int(parts[0]) if parts[0].isdigit() else 0
                    arp[(".".join(parts[-4:]), mac)] = (ifx, if_name_lookup.get(ifx, ""), ts)

    arp_count_by_if = {}
    for (ifx, _nm, _t) in arp.values(): arp_count_by_if[ifx] = arp_count_by_if.get(ifx, 0) + 1
    err_map, err_ok_keys = collect_port_error_counters(device, timeout=timeout)
    for idx, p in ports.items():
        p["current_mac_count"] = arp_count_by_if.get(idx, 0)

    err_delta_batch = []
    with DB_LOCK:
        conn = get_conn()
        try:
            old = {
                r["if_index"]: dict(r)
                for r in conn.execute("SELECT if_index, last_seen_up, in_octets, out_octets, traffic_updated_at, err_updated_at, oper_status, speed_mbps, prev_speed_mbps, in_errors, out_errors, in_discards, out_discards, fcs_errors, align_errors, late_collisions, frame_too_longs, symbol_errors, in_ucast_pkts, out_ucast_pkts, err_in_rate, err_out_rate, disc_in_rate, disc_out_rate, fcs_rate, err_in_pct, err_out_pct, disc_in_pct, disc_out_pct, diag_level, diag_summary, diag_json FROM ports WHERE device_id=?", (device["id"],)).fetchall()
            }
            conn.execute("DELETE FROM ports WHERE device_id=?", (device["id"],))
            conn.execute("DELETE FROM arp_table WHERE gateway_id=?", (device["id"],))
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
                else: seen_up = ps
                p["last_seen_up"] = seen_up
                deltas, save_err_ts, keep_diag, raw_t = compute_port_error_deltas(p, o, err_map.get(idx, {}), err_ok_keys, poll_epoch)
                if raw_t:
                    err_delta_batch.append((device["id"], idx, int(poll_epoch), *raw_t))
                if keep_diag and o:
                    diag_lvl, diag_sum, diag_json_str = o.get("diag_level") or "ok", o.get("diag_summary") or "", o.get("diag_json") or "[]"
                else:
                    diag_lvl, diag_sum, diag_items = diagnose_port_l1_l2(p, deltas, None)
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
                     p["is_uplink"], p["is_lag"], p["is_physical"], seen_up, "[]", p["current_mac_count"], ts,
                     p["in_errors"], p["out_errors"], p["in_discards"], p["out_discards"], p["fcs_errors"], p["align_errors"], p["late_collisions"], p["frame_too_longs"], p["symbol_errors"],
                     p["in_ucast_pkts"], p["out_ucast_pkts"],
                     deltas["err_in_rate"], deltas["err_out_rate"], deltas["disc_in_rate"], deltas["disc_out_rate"], deltas["fcs_rate"],
                     deltas["err_in_pct"], deltas["err_out_pct"], deltas["disc_in_pct"], deltas["disc_out_pct"],
                     p["prev_speed_mbps"], diag_lvl, diag_sum, diag_json_str, ""),
                )
            conn.executemany(
                "INSERT OR REPLACE INTO arp_table (ip, mac, gateway_id, if_index, if_name, updated_at) VALUES (?,?,?,?,?,?)",
                [(ip, mac, device["id"], ifx, iname, t) for (ip, mac), (ifx, iname, t) in arp.items()],
            )
            conn.execute(
                """UPDATE devices SET hostname=?, model=?, serial_num=?, copper_count=?, sfp_count=?, sys_descr=?, sys_uptime=?,
                   cpu_pct=?, cpu_1m=?, cpu_5m=?, mem_used_bytes=?, mem_total_bytes=?, mem_pct=?,
                   temp_c=?, temp_state=?, fan_state=?, psu_state=?, session_count=?,
                   last_poll_at=?, last_poll_status='ok', last_poll_error='' WHERE id=?""",
                (new_hostname, new_model, new_serial, copper_cnt, sfp_cnt, sys_descr, sys_uptime,
                 health["cpu_pct"], health["cpu_1m"], health["cpu_5m"],
                 health["mem_used_bytes"], health["mem_total_bytes"], health["mem_pct"],
                 health["temp_c"], health["temp_state"], health["fan_state"], health["psu_state"],
                 health["session_count"], ts, device["id"]),
            )
            conn.commit()
        finally:
            conn.close()
    _record_port_error_deltas(device["id"], int(poll_epoch), err_delta_batch)
    return f"{new_hostname}: {copper_cnt}+{sfp_cnt} cổng, {len(ports)} interface, {len(arp)} ARP"


