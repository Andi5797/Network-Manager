#!/usr/bin/env python3
"""UniFi Wi-Fi AP SNMP poller (UBNT-UniFi-MIB Radio/VAP/SSID, Clients, RF CU%, Ethernet uplink)."""
import json, re, time
from db import DB_LOCK, get_conn, now_str
from snmp_core import *
from pollers.common import (
    collect_ap_health, collect_port_error_counters, compute_port_error_deltas,
    diagnose_port_l1_l2, _record_port_error_deltas,
)

def collect_unifi_ap_info(device, timeout=3, retries=1):
    """Đọc đầy đủ UBNT-UniFi-MIB (.1.3.6.1.4.1.41112.1.6): System, Radio (kênh/công suất/nhiễu CU%), VAP/SSID (số client, traffic, retries).
    Tự động nhận diện chuẩn 22 cột (có unifiVapExtChannel ở .5, EssId=.6, Name=.7, NumStations=.8, Radio=.9 — xác thực trên U6-LR)
    và tương thích ngược nếu firmware rút gọn 21 cột (không có ExtChannel)."""
    sys_r = {o: v for o, _, v in snmp_get(device, [OID_UNIFI_SYS_IP, OID_UNIFI_SYS_ISOLATED, OID_UNIFI_SYS_MODEL, OID_UNIFI_SYS_UPLINK, OID_UNIFI_SYS_UPTIME, OID_UNIFI_SYS_VERSION], timeout=timeout, retries=retries, raise_on_error=False)}
    model_raw = clean_str_val(sys_r.get(OID_UNIFI_SYS_MODEL, ""))
    version_raw = clean_str_val(sys_r.get(OID_UNIFI_SYS_VERSION, ""))
    uplink_raw = clean_str_val(sys_r.get(OID_UNIFI_SYS_UPLINK, ""))
    isolated_v = parse_int(sys_r.get(OID_UNIFI_SYS_ISOLATED), 2)

    # 1) VAP / SSID table: .1.3.6.1.4.1.41112.1.6.1.2.1.<col>.<idx>
    vap_raw = bulk_walk_by_suffix(device, OID_UNIFI_VAP_BASE, timeout=max(3, timeout), retries=0)
    vap_by_idx = {}
    for sk, (typ, val) in vap_raw.items():
        ps = sk.split(".")
        if len(ps) == 2 and ps[0].isdigit() and ps[1].isdigit():
            vap_by_idx.setdefault(int(ps[1]), {})[int(ps[0])] = (typ, val)

    # Auto-detect whether column 5 is unifiVapExtChannel (INTEGER) -> standard 22-col UBNT-UniFi-MIB
    # vs column 5 is unifiVapEssId (STRING) -> 21-col variant
    has_ext_ch = True
    if vap_by_idx:
        sample = next(iter(vap_by_idx.values()))
        c5 = sample.get(5)
        c8 = sample.get(8)
        c9 = sample.get(9)
        if c8 and not _is_int_snmp(c8[0], c8[1]) and c5 and not _is_int_snmp(c5[0], c5[1]):
            has_ext_ch = False
        elif c9 and "string" in (c9[0] or "").lower():
            has_ext_ch = True

    if has_ext_ch:
        C_BSSID, C_CCQ, C_CH, C_ESSID, C_NAME, C_STA, C_RAD = 2, 3, 4, 6, 7, 8, 9
        # Official UBNT-UniFi-MIB (verified on U6-LR): .19=TxPackets, .20=TxRetries(Counter32), .21=TxPower(INTEGER dBm), .22=Up(1/2), .23=Usage
        C_RXB, C_RXD, C_RXE, C_RXP, C_TXB, C_TXD, C_TXE, C_TXP, C_TXR, C_TXPW, C_UP, C_USG = 10, 12, 13, 15, 16, 17, 18, 19, 20, 21, 22, 23
        if vap_by_idx:
            s0 = next(iter(vap_by_idx.values()))
            t20 = (s0.get(20, ("", ""))[0] or "").lower()
            t21 = (s0.get(21, ("", ""))[0] or "").lower()
            if "counter" in t21 and "counter" not in t20:
                C_TXPW, C_TXR = 20, 21
    else:
        C_BSSID, C_CCQ, C_CH, C_ESSID, C_NAME, C_STA, C_RAD = 2, 3, 4, 5, 6, 7, 8
        C_RXB, C_RXD, C_RXE, C_RXP, C_TXB, C_TXD, C_TXE, C_TXP, C_TXR, C_TXPW, C_UP, C_USG = 9, 11, 12, 14, 15, 16, 17, 18, 19, 20, 21, 22

    vaps = []
    radio_meta_from_vap = {}
    for vidx in sorted(vap_by_idx):
        cols = vap_by_idx[vidx]
        def _vs(c): return clean_str_val(cols[c][1]) if c in cols else ""
        def _vi(c): return max(0, parse_int(cols[c][1], 0)) if c in cols else 0
        bssid_raw = cols.get(C_BSSID, ("", ""))
        bssid = norm_mac(bssid_raw[1]) or clean_str_val(bssid_raw[1])
        rcode = _vs(C_RAD)
        ch = _vi(C_CH)
        tx_pw = _vi(C_TXPW)
        if not rcode and ch > 0:
            rcode = "ng" if ch <= 14 else "na"
        band = _unifi_band_label(rcode)
        tx_pkts, tx_ret = _vi(C_TXP), _vi(C_TXR)
        ret_pct = round(tx_ret * 100.0 / (tx_pkts + tx_ret), 1) if (tx_pkts + tx_ret) > 0 else 0.0
        ccq_raw = _vi(C_CCQ)
        ccq_pct = round(ccq_raw / 10.0, 1) if ccq_raw > 100 else float(ccq_raw)
        usg = _vs(C_USG)
        if not usg and C_UP in cols and not _is_int_snmp(cols[C_UP][0], cols[C_UP][1]):
            usg = _vs(C_UP)
        if usg and re.fullmatch(r"\d+", usg):
            usg = ""
        if rcode and (ch > 0 or tx_pw > 0):
            rm = radio_meta_from_vap.setdefault(rcode.lower(), {"channel": 0, "tx_power": 0})
            if ch > 0 and not rm["channel"]: rm["channel"] = ch
            if tx_pw > 0 and not rm["tx_power"]: rm["tx_power"] = tx_pw
        vaps.append({
            "index": vidx,
            "name": _vs(C_NAME) or f"vap{vidx}",
            "essid": _vs(C_ESSID),
            "bssid": bssid,
            "radio_code": rcode,
            "band": band,
            "channel": ch,
            "clients": _vi(C_STA),
            "usage": usg,
            "rx_bytes": _vi(C_RXB), "tx_bytes": _vi(C_TXB),
            "rx_packets": _vi(C_RXP), "tx_packets": tx_pkts,
            "rx_dropped": _vi(C_RXD), "tx_dropped": _vi(C_TXD),
            "rx_errors": _vi(C_RXE), "tx_errors": _vi(C_TXE),
            "tx_retries": tx_ret, "tx_retry_pct": ret_pct,
            "tx_power": tx_pw, "ccq_pct": ccq_pct,
        })

    # 2) Radio table: .1.3.6.1.4.1.41112.1.6.1.1.1.<col>.<idx>
    # Official UBNT-UniFi-MIB: .1=Index, .2=Name, .3=Radio(ng/na), .6=CuTotal, .7=CuSelfRx, .8=CuSelfTx, .9=OtherBss
    # (Fallback if firmware places CuTotal..OtherBss at .4..7)
    rad_raw = bulk_walk_by_suffix(device, OID_UNIFI_RADIO_BASE, timeout=max(3, timeout), retries=0)
    rad_by_idx = {}
    for sk, (_, val) in rad_raw.items():
        ps = sk.split(".")
        if len(ps) == 2 and ps[0].isdigit() and ps[1].isdigit():
            rad_by_idx.setdefault(int(ps[1]), {})[int(ps[0])] = val
    radios = []
    for ridx in sorted(rad_by_idx):
        cols = rad_by_idx[ridx]
        rcode = clean_str_val(cols.get(3, ""))
        vm = radio_meta_from_vap.get(rcode.lower(), {})
        if any(k in cols for k in (8, 9)):
            cu_tot = max(0, min(100, parse_int(cols.get(6), 0)))
            cu_rx = max(0, min(100, parse_int(cols.get(7), 0)))
            cu_tx = max(0, min(100, parse_int(cols.get(8), 0)))
            cu_oth = max(0, min(100, parse_int(cols.get(9), 0)))
            ch_r = parse_int(cols.get(4), 0) or vm.get("channel", 0)
            pw_r = parse_int(cols.get(5), 0) or vm.get("tx_power", 0)
        else:
            cu_tot = max(0, min(100, parse_int(cols.get(4), 0)))
            cu_rx = max(0, min(100, parse_int(cols.get(5), 0)))
            cu_tx = max(0, min(100, parse_int(cols.get(6), 0)))
            cu_oth = max(0, min(100, parse_int(cols.get(7), 0)))
            ch_r = vm.get("channel", 0)
            pw_r = vm.get("tx_power", 0)
        radios.append({
            "index": ridx,
            "name": clean_str_val(cols.get(2, "")) or f"radio{ridx}",
            "radio_code": rcode,
            "band": _unifi_band_label(rcode),
            "channel": ch_r,
            "tx_power": pw_r,
            "cu_total": cu_tot,
            "cu_self_rx": cu_rx,
            "cu_self_tx": cu_tx,
            "cu_other_bss": cu_oth,
        })

    # Detect buggy UniFi MediaTek (U6-LR/U6-Lite) snmpd pointer garbage on unifiVapTxRetries (.20):
    # - VAP with 0 tx_packets & 0 tx_bytes reports huge tx_retries (>1000), OR
    # - >=2 VAPs with different tx_packets share an identical huge tx_retries (>=100,000), OR
    # - Any low-traffic VAP (<10,000 tx_packets) reports >1,000,000 tx_retries.
    tx_retries_bogus = False
    if vaps:
        if any(v["tx_packets"] == 0 and v["tx_bytes"] == 0 and v["tx_retries"] > 1000 for v in vaps):
            tx_retries_bogus = True
        elif any(v["tx_packets"] < 10000 and v["tx_retries"] > 1_000_000 for v in vaps):
            tx_retries_bogus = True
        else:
            seen_big = {}
            for v in vaps:
                tr = v["tx_retries"]
                if tr >= 100_000:
                    seen_big.setdefault(tr, set()).add(v["tx_packets"])
            if any(len(pkts) >= 2 for pkts in seen_big.values()):
                tx_retries_bogus = True

    if tx_retries_bogus:
        for v in vaps:
            v["tx_retries"] = None
            v["tx_retry_pct"] = None
    else:
        for v in vaps:
            if v["tx_packets"] == 0 and v["tx_retries"] == 0:
                v["tx_retry_pct"] = None

    tot_cl = sum(v["clients"] for v in vaps)
    c24 = sum(v["clients"] for v in vaps if v["band"] == "2.4 GHz")
    c5 = sum(v["clients"] for v in vaps if v["band"] == "5 GHz")
    c6 = sum(v["clients"] for v in vaps if v["band"] == "6 GHz")
    ssids = sorted({v["essid"] for v in vaps if v["essid"]})
    max_cu = max((r["cu_total"] for r in radios), default=0)
    return {
        "model_raw": model_raw,
        "version": version_raw,
        "uplink": uplink_raw or "wire",
        "isolated": isolated_v == 1,
        "system_ip": clean_str_val(sys_r.get(OID_UNIFI_SYS_IP, "")),
        "radios": radios,
        "vaps": vaps,
        "total_clients": tot_cl,
        "clients_24": c24, "clients_5": c5, "clients_6": c6,
        "ssids": ssids,
        "max_cu_pct": max_cu,
        "load_avg": [],
        "tx_retries_bogus": tx_retries_bogus,
    }






def poll_ap(device, timeout, retries):
    """Thu thập toàn bộ thông số UniFi Wi-Fi AP qua SNMP: System, Radio, VAP/SSID, Clients, Health và IF-MIB."""
    ts, poll_epoch = now_str(), time.time()
    sys_map = {o: v for o, _, v in snmp_get(device, [OID_SYS_NAME, OID_SYS_UPTIME, OID_SYS_DESCR], timeout=timeout, retries=retries)}
    sys_name_raw, sys_descr = clean_str_val(sys_map.get(OID_SYS_NAME, "")), clean_str_val(sys_map.get(OID_SYS_DESCR, ""))
    sys_uptime = format_uptime(sys_map.get(OID_SYS_UPTIME, ""))
    auto_ov = int(device.get("auto_override") or 0)
    new_hostname = clean_hostname(sys_name_raw, device["ip"]) if not auto_ov else device["hostname"]

    ap_info = collect_unifi_ap_info(device, timeout=timeout, retries=retries)
    health = collect_ap_health(device, timeout, retries)
    ap_info["load_avg"] = health.get("load_avg") or []

    # Khi OID unifiVapTxRetries hợp lệ (Qualcomm/non-buggy firmware), tính % theo delta giữa 2 lượt quét cho sát Controller
    if not ap_info.get("tx_retries_bogus") and device.get("ap_json"):
        try:
            prev_info = json.loads(device["ap_json"])
            prev_vaps = {(pv.get("bssid") or pv.get("name")): pv for pv in (prev_info.get("vaps") or [])}
            for v in ap_info["vaps"]:
                pv = prev_vaps.get(v.get("bssid") or v.get("name"))
                if not pv or pv.get("tx_retries") is None or v.get("tx_retries") is None:
                    continue
                dp = int(v["tx_packets"] or 0) - int(pv.get("tx_packets") or 0)
                dr = int(v["tx_retries"] or 0) - int(pv.get("tx_retries") or 0)
                if dp > 0 and dr >= 0:
                    v["tx_retry_pct"] = round(dr * 100.0 / (dp + dr), 1)
                    v["tx_retry_delta"] = dr
        except Exception:
            pass

    new_model = device.get("model") or ""
    if not auto_ov and ap_info["model_raw"]:
        new_model = ap_info["model_raw"] if ap_info["model_raw"].lower().startswith("unifi") else f"UniFi {ap_info['model_raw']}"
    if ap_info["version"] and ap_info["version"] not in sys_descr:
        sys_descr = f"{new_model or 'UniFi AP'} Version {ap_info['version']}"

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

    vap_by_ifname = {v["name"].lower(): v for v in ap_info["vaps"] if v.get("name")}
    ports = {}
    for idx in sorted({int(k) for k in set(if_names) | set(if_descrs) if k.isdigit()}):
        sk = str(idx)
        name = clean_str_val(if_names.get(sk, ("", ""))[1]) or clean_str_val(if_descrs.get(sk, ("", ""))[1])
        nl = name.strip().lower()
        if not nl or nl.startswith(("lo", "sit", "gre", "tun", "ip6", "dummy", "ifb", "teql", "vwire")):
            continue
        is_eth = bool(re.match(r"^eth\d+$", nl))
        is_vap = (nl in vap_by_ifname) or bool(re.match(r"^(?:ath|ra|rai|wlan|wifi)\d+$", nl))
        is_br = bool(re.match(r"^br\d+$", nl))
        if not (is_eth or is_vap or is_br):
            continue
        it = parse_int(if_types[sk][1], 6) if sk in if_types else 6
        op = parse_int(if_opers[sk][1], 2) if sk in if_opers else 2
        adm = parse_int(if_admins[sk][1], 2) if sk in if_admins else 2
        hs = parse_int(if_hspeeds.get(sk, ("", "0"))[1], 0) or (parse_int(if_speeds.get(sk, ("", "0"))[1], 0) // 1_000_000)
        in_o = parse_int(if_hc_in[sk][1], 0) if sk in if_hc_in else parse_int(if_32_in.get(sk, ("", "0"))[1], 0)
        out_o = parse_int(if_hc_out[sk][1], 0) if sk in if_hc_out else parse_int(if_32_out.get(sk, ("", "0"))[1], 0)
        vobj = vap_by_ifname.get(nl)
        descr = ""
        if vobj:
            descr = f"SSID: {vobj['essid']} ({vobj['band']} · Ch {vobj['channel']})" if vobj["essid"] else f"Wi-Fi {vobj['band']}"
        elif is_eth:
            descr = "Uplink Ethernet (PoE)" if nl == "eth0" else "Secondary Ethernet"
        elif is_br:
            descr = "Management Bridge"
        ports[idx] = {
            "if_index": idx, "name": name, "description": descr,
            "if_type": it, "media_type": "RJ45" if is_eth else ("WiFi" if is_vap else "Bridge"),
            "mtu": parse_int(if_mtus.get(sk, ("", "0"))[1], 0),
            "duplex": decode_duplex(duplex_map.get(sk, ("", "0"))[1]),
            "admin_status": adm, "oper_status": op, "speed_mbps": hs,
            "mode": "uplink" if is_eth else ("wifi" if is_vap else "bridge"),
            "vlan": (vobj["band"] if vobj else ("Ethernet" if is_eth else "Bridge")),
            "voice_vlan": "", "ip_addr": ap_info["system_ip"] if is_br else "",
            "parent_if_index": 0, "parent_if_name": "", "member_ports": "",
            "in_octets": in_o, "out_octets": out_o, "in_bps": 0, "out_bps": 0,
            "poe_status": "", "is_uplink": 1 if is_eth else 0, "is_lag": 0,
            "is_physical": 1 if is_eth else 0,
            "current_mac_count": vobj["clients"] if vobj else 0,
        }

    eth_cnt = sum(1 for p in ports.values() if p["is_physical"]) or 1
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
                     p["is_uplink"], p["is_lag"], p["is_physical"], seen_up, "[]", p["current_mac_count"], ts,
                     p["in_errors"], p["out_errors"], p["in_discards"], p["out_discards"], p["fcs_errors"], p["align_errors"], p["late_collisions"], p["frame_too_longs"], p["symbol_errors"],
                     p["in_ucast_pkts"], p["out_ucast_pkts"],
                     deltas["err_in_rate"], deltas["err_out_rate"], deltas["disc_in_rate"], deltas["disc_out_rate"], deltas["fcs_rate"],
                     deltas["err_in_pct"], deltas["err_out_pct"], deltas["disc_in_pct"], deltas["disc_out_pct"],
                     p["prev_speed_mbps"], diag_lvl, diag_sum, diag_json_str, ""),
                )
            conn.execute(
                """UPDATE devices SET hostname=?, model=?, snmp_type='unifi', copper_count=?, sfp_count=0,
                   sys_descr=?, sys_uptime=?, cpu_pct=?, cpu_1m=?, cpu_5m=?,
                   mem_used_bytes=?, mem_total_bytes=?, mem_pct=?, temp_c=?, temp_state=?,
                   clients_count=?, ap_json=?, last_poll_at=?, last_poll_status='ok', last_poll_error='' WHERE id=?""",
                (new_hostname, new_model, eth_cnt, sys_descr, sys_uptime,
                 health["cpu_pct"], health["cpu_1m"], health["cpu_5m"],
                 health["mem_used_bytes"], health["mem_total_bytes"], health["mem_pct"],
                 health["temp_c"], health["temp_state"],
                 ap_info["total_clients"], json.dumps(ap_info, ensure_ascii=False), ts, device["id"]),
            )
            conn.commit()
        finally:
            conn.close()
    _record_port_error_deltas(device["id"], int(poll_epoch), err_delta_batch)
    return f"{new_hostname}: {ap_info['total_clients']} clients, {len(ap_info['radios'])} radio, {len(ap_info['ssids'])} SSID"



