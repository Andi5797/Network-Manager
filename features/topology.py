#!/usr/bin/env python3
"""Auto-discovered + manual network topology graph builder (CDP/LLDP/WAN/SQLite)."""
import re
from db import POLL_STATE, cache_get, cache_set, get_settings, now_str
from snmp_core import *

def build_topology_data(conn):
    st = get_settings(conn)
    y_days = int(st.get("yellow_days") or 7)
    devs = [dict(r) for r in conn.execute("SELECT * FROM devices WHERE enabled=1 ORDER BY role, location, sort_order, id").fetchall()]
    dev_by_id = {d["id"]: d for d in devs}
    cisco_flag = {d["id"]: is_cisco_device("", d.get("sys_descr") or "", d.get("model") or "") for d in devs}

    pos_map = {r["node_key"]: dict(r) for r in conn.execute("SELECT * FROM topo_positions").fetchall()}
    hidden_keys = {r["link_key"] for r in conn.execute("SELECT link_key FROM topo_hidden_links").fetchall()}
    wan_meta_map = {r["wan_key"]: dict(r) for r in conn.execute("SELECT * FROM topo_wan_meta").fetchall()}
    manual_rows = [dict(r) for r in conn.execute("SELECT * FROM topo_manual_links ORDER BY id").fetchall()]

    ports_by_dev = {}
    port_lookup = {}
    member_to_lag = {}
    gw_member_names = {}
    ip_to_dev = {}

    for d in devs:
        ip_to_dev[d["ip"].strip()] = d["id"]
        ports_by_dev[d["id"]] = []

    for pr in conn.execute("SELECT * FROM ports ORDER BY device_id, if_index").fetchall():
        p = dict(pr)
        did = p["device_id"]
        if did not in dev_by_id:
            continue
        p["state"] = classify_state(p["oper_status"], p["last_seen_up"], y_days)
        ports_by_dev[did].append(p)
        port_lookup[(did, p["if_index"])] = p
        if p.get("ip_addr"):
            for tok in p["ip_addr"].split(","):
                ip_part = tok.split("/", 1)[0].strip()
                if ip_part and ip_part not in ip_to_dev and ip_part != "0.0.0.0":
                    ip_to_dev[ip_part] = did
        if p.get("is_lag") and p.get("member_ports"):
            for mn in [x.strip() for x in p["member_ports"].split(",") if x.strip()]:
                member_to_lag[(did, canon_ifname(mn))] = p
                member_to_lag[(did, mn.lower())] = p
                if dev_by_id[did]["role"] == "gateway":
                    gw_member_names.setdefault(did, set()).add(mn.lower())

    arp_count_by_gw = {}
    mac_to_dev = {}
    for ar in conn.execute("SELECT ip, mac, gateway_id FROM arp_table").fetchall():
        arp_count_by_gw[ar["gateway_id"]] = arp_count_by_gw.get(ar["gateway_id"], 0) + 1
        ip_s = (ar["ip"] or "").strip()
        mac_s = norm_mac(ar["mac"])
        if ip_s in ip_to_dev and mac_s:
            mac_to_dev[mac_s] = ip_to_dev[ip_s]

    dev_by_name = {}
    dev_by_norm = {}
    gw_ids = [d["id"] for d in devs if d["role"] == "gateway"]
    for d in devs:
        hn = clean_hostname(d["hostname"], d["ip"]).strip().lower()
        if hn and hn != d["ip"].lower():
            dev_by_name[hn] = d["id"]
            nk = _norm_host_key(hn)
            if nk:
                dev_by_norm.setdefault(nk, []).append(d["id"])
    dev_by_norm_uniq = {k: v[0] for k, v in dev_by_norm.items() if len(v) == 1}

    def match_peer_device(nb, local_dev_id):
        rip = (nb.get("remote_ip") or "").strip()
        if rip and rip in ip_to_dev and ip_to_dev[rip] != local_dev_id:
            return ip_to_dev[rip]
        rn = (nb.get("remote_name") or "").strip()
        if rn:
            rlow = clean_hostname(rn, "").strip().lower()
            if rlow in dev_by_name and dev_by_name[rlow] != local_dev_id:
                return dev_by_name[rlow]
            first_tok = re.split(r"[\s(\[]", rlow)[0].strip()
            if first_tok in dev_by_name and dev_by_name[first_tok] != local_dev_id:
                return dev_by_name[first_tok]
            nk = _norm_host_key(first_tok or rn)
            if nk in dev_by_norm_uniq and dev_by_norm_uniq[nk] != local_dev_id:
                return dev_by_norm_uniq[nk]
            if len(gw_ids) == 1 and gw_ids[0] != local_dev_id:
                rp = (nb.get("remote_platform") or "").lower()
                if "fortigate" in rlow or "fortigate" in rp or "fortios" in rp:
                    return gw_ids[0]
        rmac = norm_mac(nb.get("remote_mac") or "")
        if rmac and rmac in mac_to_dev and mac_to_dev[rmac] != local_dev_id:
            return mac_to_dev[rmac]
        return None

    def resolve_remote_port(peer_id, remote_port_str):
        rps = (remote_port_str or "").strip()
        if not rps:
            return None
        ck = canon_ifname(rps)
        if (peer_id, rps.lower()) in member_to_lag:
            return member_to_lag[(peer_id, rps.lower())]
        if (peer_id, ck) in member_to_lag:
            return member_to_lag[(peer_id, ck)]
        for p in ports_by_dev.get(peer_id, []):
            if p["name"].lower() == rps.lower() or canon_ifname(p["name"]) == ck:
                return p
            if p.get("description") and p["description"].strip().lower() == rps.lower():
                return p
        return None

    def rollup_local_port(did, ifx):
        p = port_lookup.get((did, ifx))
        if not p:
            return None
        ck = canon_ifname(p["name"])
        if (did, p["name"].lower()) in member_to_lag:
            return member_to_lag[(did, p["name"].lower())]
        if (did, ck) in member_to_lag:
            return member_to_lag[(did, ck)]
        return p

    ap_count_by_dev = {}
    phone_count_by_dev = {}
    all_nbs = [dict(r) for r in conn.execute("SELECT * FROM neighbors").fetchall()]
    seen_ap_if = set()
    seen_ph_if = set()
    for nb in all_nbs:
        did = nb["device_id"]
        if did not in dev_by_id:
            continue
        if is_ap_neighbor(nb):
            k = (did, nb["if_index"], (nb.get("remote_name") or nb.get("remote_mac") or "").lower())
            if k not in seen_ap_if:
                seen_ap_if.add(k)
                ap_count_by_dev[did] = ap_count_by_dev.get(did, 0) + 1
        elif is_phone_neighbor(nb):
            k = (did, nb["if_index"], (nb.get("remote_name") or nb.get("remote_mac") or "").lower())
            if k not in seen_ph_if:
                seen_ph_if.add(k)
                phone_count_by_dev[did] = phone_count_by_dev.get(did, 0) + 1

    pair_obs = {}
    for nb in all_nbs:
        a = nb["device_id"]
        if a not in dev_by_id:
            continue
        b = match_peer_device(nb, a)
        if not b or b not in dev_by_id or a == b:
            continue
        pair = (min(a, b), max(a, b))
        lp_raw = port_lookup.get((a, nb["if_index"]))
        lp = rollup_local_port(a, nb["if_index"])
        rp_raw = (nb.get("remote_port") or "").strip()
        rp = resolve_remote_port(b, rp_raw)
        proto = (nb.get("protocol") or "LLDP").upper()
        entry = pair_obs.setdefault(pair, {
            "protocols": set(), "ports_a": {}, "ports_b": {},
            "phys_obs_a": set(), "phys_obs_b": set(),
            "phys_pairs": set(), "raw_ports_a": set(), "raw_ports_b": set(),
        })
        entry["protocols"].add(proto)
        u, v = pair
        if a == u:
            if lp: entry["ports_a"][lp["if_index"]] = lp
            if lp_raw and lp_raw.get("is_physical"): entry["phys_obs_a"].add(lp_raw["name"])
            if rp:
                entry["ports_b"][rp["if_index"]] = rp
                if not rp.get("is_lag") and rp.get("is_physical"): entry["phys_obs_b"].add(rp["name"])
                elif rp_raw and canon_ifname(rp_raw) != canon_ifname(rp["name"]): entry["phys_obs_b"].add(rp_raw)
            elif rp_raw:
                entry["raw_ports_b"].add(rp_raw)
            if lp and rp: entry["phys_pairs"].add((lp_raw["name"] if lp_raw else lp["name"], rp_raw or rp["name"]))
        else:
            if lp: entry["ports_b"][lp["if_index"]] = lp
            if lp_raw and lp_raw.get("is_physical"): entry["phys_obs_b"].add(lp_raw["name"])
            if rp:
                entry["ports_a"][rp["if_index"]] = rp
                if not rp.get("is_lag") and rp.get("is_physical"): entry["phys_obs_a"].add(rp["name"])
                elif rp_raw and canon_ifname(rp_raw) != canon_ifname(rp["name"]): entry["phys_obs_a"].add(rp_raw)
            elif rp_raw:
                entry["raw_ports_a"].add(rp_raw)
            if lp and rp: entry["phys_pairs"].add((rp_raw or rp["name"], lp_raw["name"] if lp_raw else lp["name"]))

    # Detect CDP-passthrough phantom links across non-Cisco transit switches
    def expand_pair_ports(side_info_ports, side_phys_obs):
        out = set()
        for p in side_info_ports.values():
            out.add(canon_ifname(p["name"]))
            if p.get("member_ports"):
                for mn in [x.strip() for x in p["member_ports"].split(",") if x.strip()]:
                    out.add(canon_ifname(mn))
        for nm in side_phys_obs:
            out.add(canon_ifname(nm))
        return {x for x in out if x}

    cdp_passthrough_via = {}
    for (u, v), info in sorted(pair_obs.items()):
        protos = info["protocols"]
        if "LLDP" in protos or "CDP" not in protos:
            continue
        u_ab = expand_pair_ports(info["ports_a"], info["phys_obs_a"])
        v_ab = expand_pair_ports(info["ports_b"], info["phys_obs_b"])
        for c in dev_by_id:
            if c in (u, v):
                continue
            p_uc = (min(u, c), max(u, c))
            p_vc = (min(v, c), max(v, c))
            if p_uc not in pair_obs or p_vc not in pair_obs:
                continue
            i_uc, i_vc = pair_obs[p_uc], pair_obs[p_vc]
            both_lldp = ("LLDP" in i_uc["protocols"]) and ("LLDP" in i_vc["protocols"])
            if not (both_lldp or not cisco_flag.get(c, True)):
                continue
            u_uc = expand_pair_ports(i_uc["ports_a"] if u == p_uc[0] else i_uc["ports_b"], i_uc["phys_obs_a"] if u == p_uc[0] else i_uc["phys_obs_b"])
            v_vc = expand_pair_ports(i_vc["ports_a"] if v == p_vc[0] else i_vc["ports_b"], i_vc["phys_obs_a"] if v == p_vc[0] else i_vc["phys_obs_b"])
            if (u_ab and u_uc and (u_ab & u_uc)) or (v_ab and v_vc and (v_ab & v_vc)):
                cdp_passthrough_via[(u, v)] = dev_by_id[c]["hostname"]
                break

    def preliminary_rank(d):
        if d["role"] == "gateway":
            return 0
        if d["role"] == "ap":
            return 4
        txt = f"{d['hostname']} {d['model']}".lower()
        if "core" in txt or "sgs-" in txt or "xgs-" in txt or "planet" in txt or "plannet" in txt or int(d.get("sfp_count") or 0) >= 6:
            return 1
        if "dist" in txt:
            return 2
        return 3

    auto_links = []
    filtered_links = []
    for (u, v), info in sorted(pair_obs.items()):
        link_key = f"auto:dev_{u}|dev_{v}"
        du, dv = dev_by_id[u], dev_by_id[v]
        if preliminary_rank(dv) < preliminary_rank(du):
            src_id, dst_id = v, u
            src_ports_d, dst_ports_d = info["ports_b"], info["ports_a"]
            src_phys_obs, dst_phys_obs = info["phys_obs_b"], info["phys_obs_a"]
            raw_src, raw_dst = info["raw_ports_b"], info["raw_ports_a"]
            pair_labels = [(b_nm, a_nm) for (a_nm, b_nm) in sorted(info["phys_pairs"])]
        else:
            src_id, dst_id = u, v
            src_ports_d, dst_ports_d = info["ports_a"], info["ports_b"]
            src_phys_obs, dst_phys_obs = info["phys_obs_a"], info["phys_obs_b"]
            raw_src, raw_dst = info["raw_ports_a"], info["raw_ports_b"]
            pair_labels = sorted(info["phys_pairs"])

        def pick_display_ports(pd):
            vals = list(pd.values())
            lags = [p for p in vals if p.get("is_lag")]
            return sorted(lags, key=lambda x: _port_sort_key_nat(x["name"])) if lags else sorted(vals, key=lambda x: _port_sort_key_nat(x["name"]))

        sp_list = pick_display_ports(src_ports_d)
        dp_list = pick_display_ports(dst_ports_d)
        measure_list = sp_list if sp_list else dp_list
        if measure_list:
            up_cnt = sum(1 for p in measure_list if p["oper_status"] == 1)
            status = "up" if up_cnt == len(measure_list) else ("degraded" if up_cnt > 0 else "down")
            speed_mbps = sum(int(p.get("speed_mbps") or 0) for p in measure_list if p["oper_status"] == 1) or sum(int(p.get("speed_mbps") or 0) for p in measure_list)
            in_bps = sum(int(p.get("in_bps") or 0) for p in measure_list if p["oper_status"] == 1)
            out_bps = sum(int(p.get("out_bps") or 0) for p in measure_list if p["oper_status"] == 1)
            in_oct = sum(int(p.get("in_octets") or 0) for p in measure_list)
            out_oct = sum(int(p.get("out_octets") or 0) for p in measure_list)
            if not sp_list:
                in_bps, out_bps = out_bps, in_bps
                in_oct, out_oct = out_oct, in_oct
            measured_on = dev_by_id[src_id]["hostname"] if sp_list else dev_by_id[dst_id]["hostname"]
        else:
            status, speed_mbps, in_bps, out_bps, in_oct, out_oct, measured_on = "unknown", 0, 0, 0, 0, 0, ""

        def collect_members(plist, phys_obs):
            snmp_mems = []
            for p in plist:
                if p.get("is_lag") and p.get("member_ports"):
                    snmp_mems.extend([x.strip() for x in p["member_ports"].split(",") if x.strip()])
            if snmp_mems:
                return sorted(set(snmp_mems), key=_port_sort_key_nat)
            if any(p.get("is_lag") for p in plist) and phys_obs:
                return sorted(set(phys_obs), key=_port_sort_key_nat)
            if len(plist) >= 2:
                return sorted({p["name"] for p in plist}, key=_port_sort_key_nat)
            return []

        src_mem_list = collect_members(sp_list, src_phys_obs)
        dst_mem_list = collect_members(dp_list, dst_phys_obs)
        src_lbl = (format_port_list_compact([p["name"] for p in sp_list]) if sp_list
                   else (format_port_list_compact(raw_src) if raw_src else "—"))
        dst_lbl = (format_port_list_compact([p["name"] for p in dp_list]) if dp_list
                   else (format_port_list_compact(raw_dst) if raw_dst else "—"))
        mem_count = max(len(src_ports_d), len(dst_ports_d), len(src_mem_list), len(dst_mem_list), 1)
        is_lag_link = any(p.get("is_lag") for p in sp_list + dp_list) or mem_count >= 2
        util_pct = round(max(in_bps, out_bps) / (speed_mbps * 1_000_000) * 100.0, 1) if (status == "up" and speed_mbps > 0) else 0.0

        via = cdp_passthrough_via.get((u, v))
        is_hidden = link_key in hidden_keys
        link_obj = {
            "link_key": link_key,
            "source": "lldp" if "LLDP" in info["protocols"] else "cdp",
            "protocols": sorted(info["protocols"]),
            "src_key": f"dev_{src_id}",
            "dst_key": f"dev_{dst_id}",
            "src_if_index": sp_list[0]["if_index"] if sp_list else 0,
            "dst_if_index": dp_list[0]["if_index"] if dp_list else 0,
            "src_port": src_lbl,
            "dst_port": dst_lbl,
            "src_is_lag": any(p.get("is_lag") for p in sp_list),
            "dst_is_lag": any(p.get("is_lag") for p in dp_list),
            "label": f"{src_lbl} ↔ {dst_lbl}",
            "members": [f"{short_port_label(a)} ↔ {short_port_label(b)}" for (a, b) in pair_labels],
            "member_ports_src": ", ".join(short_port_label(x) for x in src_mem_list),
            "member_ports_dst": ", ".join(short_port_label(x) for x in dst_mem_list),
            "member_compact_src": format_port_list_compact(src_mem_list) if any(p.get("is_lag") for p in sp_list) else "",
            "member_compact_dst": format_port_list_compact(dst_mem_list) if any(p.get("is_lag") for p in dp_list) else "",
            "status": status,
            "speed_mbps": speed_mbps,
            "in_bps": in_bps,
            "out_bps": out_bps,
            "in_octets": in_oct,
            "out_octets": out_oct,
            "util_pct": util_pct,
            "measured_on": measured_on,
            "is_lag": is_lag_link,
            "is_wan": False,
            "hidden": is_hidden,
            "cdp_passthrough_via": via or "",
            "manual_id": None,
        }
        if via and not is_hidden:
            filtered_links.append({
                "link_key": link_key,
                "src_name": dev_by_id[src_id]["hostname"],
                "dst_name": dev_by_id[dst_id]["hostname"],
                "label": link_obj["label"],
                "via": via,
                "reason": f"CDP đi xuyên qua {via} (trùng cổng uplink)",
            })
        else:
            auto_links.append(link_obj)

    wan_nodes = []
    wan_links = []
    for gw in devs:
        if gw["role"] != "gateway":
            continue
        mem_low = gw_member_names.get(gw["id"], set())
        for p in ports_by_dev.get(gw["id"], []):
            if not is_wan_gateway_port(p, mem_low):
                continue
            wkey = f"wan_{gw['id']}_{p['if_index']}"
            lkey = f"wan:{gw['id']}:{p['if_index']}"
            wm = wan_meta_map.get(wkey, {})
            is_hidden = (lkey in hidden_keys) or bool(int(wm.get("hidden") or 0))
            alias = (p.get("description") or "").strip()
            pname = (p.get("name") or "").strip()
            default_cloud = alias if alias else pname.upper()
            cloud_name = (wm.get("cloud_name") or "").strip() or default_cloud
            gw_ip_disp = (wm.get("gateway_ip") or "").strip() or (p.get("ip_addr") or "").split(",", 1)[0].strip()
            pm = pos_map.get(wkey, {})
            status = "up" if p["oper_status"] == 1 else "down"
            speed = int(p.get("speed_mbps") or 0)
            in_b, out_b = int(p.get("in_bps") or 0), int(p.get("out_bps") or 0)
            util_pct = round(max(in_b, out_b) / (speed * 1_000_000) * 100.0, 1) if (status == "up" and speed > 0) else 0.0
            wan_nodes.append({
                "key": wkey,
                "device_id": gw["id"],
                "if_index": p["if_index"],
                "hostname": cloud_name,
                "ip": gw_ip_disp or "ISP",
                "port_name": pname,
                "port_alias": alias,
                "role": "wan",
                "tier": "wan",
                "location": "WAN / ISP",
                "zone_override": pm.get("zone") or "",
                "status": "ok" if status == "up" else "error",
                "oper_status": p["oper_status"],
                "x": pm.get("x"),
                "y": pm.get("y"),
                "has_pos": wkey in pos_map,
                "hidden": is_hidden,
            })
            wan_links.append({
                "link_key": lkey,
                "source": "wan",
                "protocols": ["SNMP"],
                "src_key": f"dev_{gw['id']}",
                "dst_key": wkey,
                "src_if_index": p["if_index"],
                "dst_if_index": 0,
                "src_port": f"{alias} ({pname})" if (alias and alias.lower() != pname.lower()) else pname,
                "dst_port": cloud_name,
                "src_is_lag": False,
                "dst_is_lag": False,
                "label": f"{alias or pname}",
                "members": [],
                "member_ports_src": "",
                "member_ports_dst": "",
                "member_compact_src": "",
                "member_compact_dst": "",
                "status": status,
                "speed_mbps": speed,
                "in_bps": in_b,
                "out_bps": out_b,
                "in_octets": int(p.get("in_octets") or 0),
                "out_octets": int(p.get("out_octets") or 0),
                "util_pct": util_pct,
                "measured_on": gw["hostname"],
                "is_lag": False,
                "is_wan": True,
                "hidden": is_hidden,
                "cdp_passthrough_via": "",
                "manual_id": None,
            })

    manual_links = []
    valid_dev_keys = {f"dev_{d['id']}" for d in devs}
    valid_wan_keys = {wn["key"] for wn in wan_nodes}
    for ml in manual_rows:
        sk, dk = ml["src_key"], ml["dst_key"]
        if (sk not in valid_dev_keys and sk not in valid_wan_keys) or (dk not in valid_dev_keys and dk not in valid_wan_keys):
            continue
        sdid = int(sk[4:]) if sk.startswith("dev_") else 0
        ddid = int(dk[4:]) if dk.startswith("dev_") else 0
        sp = port_lookup.get((sdid, int(ml["src_if_index"] or 0))) if sdid else None
        dp = port_lookup.get((ddid, int(ml["dst_if_index"] or 0))) if ddid else None
        mp = sp or dp
        if mp:
            status = "up" if mp["oper_status"] == 1 else "down"
            speed = int(ml.get("speed_mbps") or 0) or int(mp.get("speed_mbps") or 0)
            in_b, out_b = int(mp.get("in_bps") or 0), int(mp.get("out_bps") or 0)
            in_oct, out_oct = int(mp.get("in_octets") or 0), int(mp.get("out_octets") or 0)
            if not sp and dp:
                in_b, out_b = out_b, in_b
                in_oct, out_oct = out_oct, in_oct
            measured_on = dev_by_id[sdid]["hostname"] if sp else dev_by_id[ddid]["hostname"]
        else:
            status, speed, in_b, out_b, in_oct, out_oct, measured_on = "unknown", int(ml.get("speed_mbps") or 0), 0, 0, 0, 0, ""

        slbl = short_port_label(sp["name"]) if sp else (ml.get("src_port_name") or "—")
        dlbl = short_port_label(dp["name"]) if dp else (ml.get("dst_port_name") or "—")
        disp_lbl = (ml.get("label") or "").strip() or f"{slbl} ↔ {dlbl}"
        smems = [x.strip() for x in (sp.get("member_ports") or "").split(",") if x.strip()] if (sp and sp.get("is_lag")) else []
        dmems = [x.strip() for x in (dp.get("member_ports") or "").split(",") if x.strip()] if (dp and dp.get("is_lag")) else []
        util_pct = round(max(in_b, out_b) / (speed * 1_000_000) * 100.0, 1) if (status == "up" and speed > 0) else 0.0
        manual_links.append({
            "link_key": f"manual:{ml['id']}",
            "source": "manual",
            "protocols": ["MANUAL"],
            "src_key": sk,
            "dst_key": dk,
            "src_if_index": int(ml["src_if_index"] or 0),
            "dst_if_index": int(ml["dst_if_index"] or 0),
            "src_port": slbl,
            "dst_port": dlbl,
            "src_is_lag": bool(sp and sp.get("is_lag")),
            "dst_is_lag": bool(dp and dp.get("is_lag")),
            "label": disp_lbl,
            "members": [],
            "member_ports_src": ", ".join(short_port_label(x) for x in smems),
            "member_ports_dst": ", ".join(short_port_label(x) for x in dmems),
            "member_compact_src": format_port_list_compact(smems) if smems else "",
            "member_compact_dst": format_port_list_compact(dmems) if dmems else "",
            "status": status,
            "speed_mbps": speed,
            "in_bps": in_b,
            "out_bps": out_b,
            "in_octets": in_oct,
            "out_octets": out_oct,
            "util_pct": util_pct,
            "measured_on": measured_on,
            "is_lag": bool((sp and sp.get("is_lag")) or (dp and dp.get("is_lag"))),
            "is_wan": dk.startswith("wan_") or sk.startswith("wan_"),
            "hidden": False,
            "cdp_passthrough_via": "",
            "manual_id": ml["id"],
        })

    all_links = auto_links + wan_links + manual_links
    active_lan_links = [lk for lk in all_links if not lk["hidden"] and not lk["is_wan"]]
    neighbors_by_node = {}
    for lk in active_lan_links:
        neighbors_by_node.setdefault(lk["src_key"], set()).add(lk["dst_key"])
        neighbors_by_node.setdefault(lk["dst_key"], set()).add(lk["src_key"])

    gw_keys = {f"dev_{gid}" for gid in gw_ids}
    device_nodes = []
    port_options = {}
    for d in devs:
        nkey = f"dev_{d['id']}"
        p_list = ports_by_dev.get(d["id"], [])
        a = sum(1 for p in p_list if p["is_physical"] and p["state"] == "active")
        r_c = sum(1 for p in p_list if p["is_physical"] and p["state"] == "recent")
        u_c = sum(1 for p in p_list if p["is_physical"] and p["state"] == "unused")
        tot = a + r_c + u_c
        if tot == 0:
            tot = u_c = int(d["copper_count"] or 0) + int(d["sfp_count"] or 0)

        deg = len(neighbors_by_node.get(nkey, set()))
        txt = f"{d['hostname']} {d['model']}".lower()
        if d["role"] == "gateway":
            tier = "firewall"
        elif d["role"] == "ap":
            tier = "ap"
        elif d["role"] == "nas":
            tier = "nas"
        elif "core" in txt or "sgs-" in txt or "xgs-" in txt or "planet" in txt or "plannet" in txt or int(d.get("sfp_count") or 0) >= 6 or (neighbors_by_node.get(nkey, set()) & gw_keys):
            tier = "core"
        elif "dist" in txt or deg >= 3:
            tier = "dist"
        else:
            tier = "access"

        pm = pos_map.get(nkey, {})
        device_nodes.append({
            "key": nkey,
            "device_id": d["id"],
            "hostname": d["hostname"],
            "ip": d["ip"],
            "role": d["role"],
            "tier": tier,
            "location": (d.get("location") or "").strip() or "Chưa phân tầng",
            "zone_override": pm.get("zone") or "",
            "model": d.get("model") or "",
            "firmware": extract_firmware(d.get("sys_descr") or ""),
            "sys_uptime": d.get("sys_uptime") or "",
            "cpu_pct": d.get("cpu_pct") if d.get("cpu_pct") is not None else -1,
            "mem_pct": d.get("mem_pct") if d.get("mem_pct") is not None else -1,
            "session_count": d.get("session_count") if d.get("session_count") is not None else -1,
            "arp_count": arp_count_by_gw.get(d["id"], 0),
            "ap_count": ap_count_by_dev.get(d["id"], 0),
            "clients_count": int(d["clients_count"]) if d.get("clients_count") is not None else -1,
            "phone_count": phone_count_by_dev.get(d["id"], 0),
            "counts": {"active": a, "recent": r_c, "unused": u_c, "total": tot},
            "status": d.get("last_poll_status") or "pending",
            "last_poll_at": d.get("last_poll_at") or "",
            "last_poll_error": d.get("last_poll_error") or "",
            "degree": deg,
            "x": pm.get("x"),
            "y": pm.get("y"),
            "has_pos": nkey in pos_map,
            "hidden": False,
        })

        opts = [
            {
                "if_index": p["if_index"],
                "name": p["name"],
                "description": p.get("description") or "",
                "media_type": p.get("media_type") or "",
                "mode": p.get("mode") or "",
                "member_ports": p.get("member_ports") or "",
                "is_lag": int(p.get("is_lag") or 0),
                "oper_status": int(p.get("oper_status") or 2),
                "speed_mbps": int(p.get("speed_mbps") or 0),
            }
            for p in p_list
            if p.get("is_lag") or p.get("is_physical")
        ]
        opts.sort(key=lambda x: (0 if x["is_lag"] else 1, _port_sort_key_nat(x["name"])))
        port_options[nkey] = opts

    unlinked_count = sum(1 for n in device_nodes if n["degree"] == 0 and n["role"] == "switch")
    return {
        "nodes": device_nodes + wan_nodes,
        "links": all_links,
        "filtered_links": filtered_links,
        "port_options": port_options,
        "hidden_count": sum(1 for lk in all_links if lk["hidden"]),
        "unlinked_count": unlinked_count,
        "poll_state": POLL_STATE,
        "updated_at": now_str(),
    }




def get_topology_cached(conn):
    cached = cache_get("topo:main", 15)
    if cached is not None:
        cached["poll_state"] = POLL_STATE
        return cached
    return cache_set("topo:main", build_topology_data(conn))
