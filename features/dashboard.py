#!/usr/bin/env python3
"""Customizable NOC Dashboard backend engine (v3.0 — cached, single-pass, downsampled)."""
import json
from db import FAST_STATE, POLL_STATE, cache_get, cache_set, get_conn, get_settings, now_str
from snmp_core import *
from metrics import (
    downsample_points, get_metrics_db_status, query_port_series,
    query_sparklines, query_top_ports_both, query_wan_summary,
)
from features.diagnostics import query_diagnostics_overview

def default_dashboard_layouts():
    noc_default = {
        "range": "24h",
        "auto_refresh_sec": 60,
        "widgets": [
            {
                "id": "w_kpi_main", "type": "kpi_strip", "title": "Tổng quan hệ thống", "span": 12,
                "options": {"metrics": ["devices", "ports", "wan_bw", "wifi_clients", "nas_storage", "alerts"]},
            },
            {
                "id": "w_wan_main", "type": "wan_chart", "title": "Lưu lượng WAN / Internet", "span": 8,
                "options": {"show_table": True, "show_upload": True, "mirror": False},
            },
            {
                "id": "w_alerts_main", "type": "alert_feed", "title": "Trung tâm Cảnh báo & Sự cố", "span": 4,
                "options": {"severity": "all", "limit": 12},
            },
            {
                "id": "w_health_main", "type": "device_health", "title": "Tình trạng Thiết bị (CPU / RAM / Temp)", "span": 6,
                "options": {"role": "all", "location": "", "cols": ["cpu", "ram", "temp", "spark"], "limit": 12},
            },
            {
                "id": "w_wifi_main", "type": "wifi_overview", "title": "Tổng quan Wi-Fi (UniFi AP)", "span": 6,
                "options": {"sort_by": "clients", "limit": 10},
            },
            {
                "id": "w_nas_main", "type": "nas_storage", "title": "Lưu trữ NAS / Storage (Synology)", "span": 6,
                "options": {"show_bays": True, "show_events": True},
            },
            {
                "id": "w_cap_main", "type": "port_capacity", "title": "Quy hoạch Cổng theo Tầng / Switch", "span": 6,
                "options": {"view": "location", "limit": 12},
            },
            {
                "id": "w_vpn_main", "type": "vpn_status", "title": "Trạng thái Hầm VPN (Site-to-Site)", "span": 6,
                "options": {"only_active": False},
            },
            {
                "id": "w_top_main", "type": "top_ports", "title": "Top Cổng lưu lượng cao", "span": 6,
                "options": {"kind": "port_gb", "limit": 8, "exclude_uplink": False},
            },
        ],
    }
    wan_fw_preset = {
        "range": "24h",
        "auto_refresh_sec": 60,
        "widgets": [
            {
                "id": "w_kpi_fw", "type": "kpi_strip", "title": "Chỉ số Biên mạng & Quang", "span": 12,
                "options": {"metrics": ["devices", "wan_bw", "vpn_tunnels", "alerts", "arp_count"]},
            },
            {
                "id": "w_wan_fw", "type": "wan_chart", "title": "Lưu lượng Tổng hợp WAN / Internet", "span": 12,
                "options": {"show_table": True, "show_upload": True, "mirror": False},
            },
            {
                "id": "w_vpn_fw", "type": "vpn_status", "title": "Hầm VPN Site-to-Site", "span": 6,
                "options": {"only_active": False},
            },
            {
                "id": "w_opt_fw", "type": "optical_dom", "title": "Công suất Quang SFP / DOM", "span": 6,
                "options": {"only_issues": False, "limit": 12},
            },
            {
                "id": "w_top_fw", "type": "top_ports", "title": "Top Cổng Peak bps", "span": 6,
                "options": {"kind": "port_peak", "limit": 10, "exclude_uplink": False},
            },
            {
                "id": "w_al_fw", "type": "alert_feed", "title": "Cảnh báo & Lỗi L1/L2", "span": 6,
                "options": {"severity": "all", "limit": 15},
            },
        ],
    }
    return [
        ("NOC Tổng quan (Mặc định)", 1, noc_default),
        ("WAN, Firewall & Quang", 0, wan_fw_preset),
    ]


def query_dashboard_data(rng_label, from_ts, to_ts, pinned_str=""):
    use_cache = rng_label != "custom"
    ckey = f"dash:{rng_label}:{pinned_str}"
    if use_cache:
        cached = cache_get(ckey, 20)
        if cached is not None:
            cached["poll_state"] = POLL_STATE
            cached["fast_state"] = FAST_STATE
            return cached
    conn = get_conn()
    try:
        st = get_settings(conn)
        y_days = int(st.get("yellow_days") or 7)
        devs = [dict(r) for r in conn.execute("SELECT * FROM devices WHERE enabled=1 ORDER BY role, location, sort_order, hostname").fetchall()]
        dev_by_id = {d["id"]: d for d in devs}
        ports_rows = [dict(r) for r in conn.execute("SELECT * FROM ports ORDER BY device_id, if_index").fetchall() if r["device_id"] in dev_by_id]
        type_ov = {(r["device_id"], r["if_index"]): r["mode_override"] for r in conn.execute("SELECT device_id, if_index, mode_override FROM port_type_overrides").fetchall()}
        all_nbs = [dict(r) for r in conn.execute("SELECT * FROM neighbors").fetchall() if r["device_id"] in dev_by_id]
        arp_total = conn.execute("SELECT COUNT(*) FROM arp_table").fetchone()[0]
        uniq_macs = conn.execute("SELECT COUNT(DISTINCT mac) FROM mac_entries").fetchone()[0]
        poll_logs = [dict(r) for r in conn.execute("SELECT * FROM poll_logs ORDER BY id DESC LIMIT 8").fetchall()]
    finally:
        conn.close()

    for p in ports_rows:
        ovm = type_ov.get((p["device_id"], p["if_index"]))
        if ovm in ("vlan", "tunnel"):
            p["mode"] = ovm
            p["media_type"] = "VLAN" if ovm == "vlan" else "Tunnel"

    ports_by_dev = {d["id"]: [] for d in devs}
    for p in ports_rows:
        ports_by_dev[p["device_id"]].append(p)

    ap_by_sw, ph_by_sw = {}, {}
    seen_ap, seen_ph = set(), set()
    for nb in all_nbs:
        did, ifx = nb["device_id"], nb["if_index"]
        rn = (nb.get("remote_name") or nb.get("remote_ip") or nb.get("remote_mac") or "").strip().lower()
        if is_ap_neighbor(nb):
            if (did, ifx, rn) not in seen_ap:
                seen_ap.add((did, ifx, rn))
                ap_by_sw[did] = ap_by_sw.get(did, 0) + 1
        elif is_phone_neighbor(nb):
            if (did, ifx, rn) not in seen_ph:
                seen_ph.add((did, ifx, rn))
                ph_by_sw[did] = ph_by_sw.get(did, 0) + 1

    try:
        sparks = query_sparklines(24)
    except Exception:
        sparks = {}

    alerts = []
    def push_alert(level, category, title, detail, dev_id=0, role="switch", if_index=0):
        alerts.append({
            "level": level, "category": category, "title": title, "detail": detail,
            "device_id": dev_id, "role": role, "if_index": if_index,
        })

    role_counts = {"switch": [0, 0], "gateway": [0, 0], "ap": [0, 0], "nas": [0, 0]}
    devices_health = []
    wifi_aps = []
    nas_devices = []
    cap_by_loc = {}
    switch_capacity = []
    tot_active = tot_recent = tot_unused = tot_phys = 0
    tot_wifi_clients = tot_c24 = tot_c5 = tot_c6 = 0
    tot_nas_used = tot_nas_total = 0
    nas_max_vol_pct = 0.0

    for d in devs:
        did = d["id"]
        role = d["role"] or "switch"
        loc = (d.get("location") or "").strip() or "Chưa phân tầng"
        is_ok = (d.get("last_poll_status") == "ok")
        if role in role_counts:
            role_counts[role][1] += 1
            if is_ok:
                role_counts[role][0] += 1

        if d.get("last_poll_status") == "error":
            push_alert("crit", "Thiết bị", f"{d['hostname']} lỗi quét SNMP / Offline",
                       (d.get("last_poll_error") or "Không phản hồi SNMP")[:140], did, role, 0)

        p_list = ports_by_dev.get(did, [])
        a_cnt = r_cnt = u_cnt = poe_cnt = 0
        if role in ("switch", "gateway"):
            for p in p_list:
                if not p.get("is_physical"):
                    continue
                st_p = classify_state(p["oper_status"], p["last_seen_up"], y_days)
                if st_p == "active": a_cnt += 1
                elif st_p == "recent": r_cnt += 1
                else: u_cnt += 1
                if p.get("poe_status") == "Delivering":
                    poe_cnt += 1
            tot_p = a_cnt + r_cnt + u_cnt
            if tot_p == 0:
                tot_p = u_cnt = int(d.get("copper_count") or 0) + int(d.get("sfp_count") or 0)
            tot_active += a_cnt; tot_recent += r_cnt; tot_unused += u_cnt; tot_phys += tot_p
            lc = cap_by_loc.setdefault(loc, {"location": loc, "devices": 0, "active": 0, "recent": 0, "unused": 0, "total": 0, "ap_count": 0, "poe_count": 0})
            lc["devices"] += 1; lc["active"] += a_cnt; lc["recent"] += r_cnt; lc["unused"] += u_cnt; lc["total"] += tot_p
            lc["ap_count"] += ap_by_sw.get(did, 0); lc["poe_count"] += poe_cnt
            if role == "switch":
                util_s = round(a_cnt * 100.0 / tot_p, 1) if tot_p else 0.0
                switch_capacity.append({
                    "device_id": did, "hostname": d["hostname"], "ip": d["ip"], "location": loc,
                    "model": d.get("model") or "—", "active": a_cnt, "recent": r_cnt, "unused": u_cnt, "total": tot_p,
                    "util_pct": util_s, "poe_count": poe_cnt, "ap_count": ap_by_sw.get(did, 0),
                })
                if util_s >= 85.0 and tot_p >= 8:
                    push_alert("warn", "Dung lượng cổng", f"Switch {d['hostname']} sắp đầy ({util_s}%)",
                               f"Đang dùng {a_cnt}/{tot_p} cổng (còn trống {u_cnt}) tại {loc}", did, "switch", 0)

        if role == "ap":
            try:
                ai = json.loads(d.get("ap_json") or "{}")
            except Exception:
                ai = {}
            cl = int(ai.get("total_clients") if ai.get("total_clients") is not None else max(0, int(d.get("clients_count") or 0)))
            c24, c5, c6 = int(ai.get("clients_24") or 0), int(ai.get("clients_5") or 0), int(ai.get("clients_6") or 0)
            tot_wifi_clients += cl; tot_c24 += c24; tot_c5 += c5; tot_c6 += c6
            max_cu = int(ai.get("max_cu_pct") or 0)
            eth0 = next((p for p in p_list if p.get("is_physical")), None)
            eth_spd = int(eth0.get("speed_mbps") or 0) if (eth0 and eth0.get("oper_status") == 1) else 0
            if ai.get("isolated"):
                push_alert("crit", "Wi-Fi AP", f"AP {d['hostname']} đang bị Isolated",
                           f"Mất kết nối về gateway/controller tại {loc}", did, "ap", 0)
            if eth_spd == 100:
                push_alert("warn", "Wi-Fi AP", f"AP {d['hostname']} tụt tốc độ Uplink 100M",
                           f"Cổng {eth0['name']} đang chạy 100 Mbps thay vì 1G — kiểm tra dây cáp", did, "ap", eth0["if_index"])
            if max_cu >= 70:
                push_alert("warn", "Wi-Fi RF", f"AP {d['hostname']} tải kênh RF cao ({max_cu}%)",
                           f"Kênh phát sóng đang đông/nhiễu tại {loc} ({cl} clients)", did, "ap", 0)
            wifi_aps.append({
                "device_id": did, "hostname": d["hostname"], "ip": d["ip"], "location": loc,
                "model": d.get("model") or ai.get("model_raw") or "UniFi AP",
                "status": d.get("last_poll_status") or "pending",
                "clients": cl, "clients_24": c24, "clients_5": c5, "clients_6": c6,
                "max_cu_pct": max_cu, "isolated": bool(ai.get("isolated")), "uplink": ai.get("uplink") or "wire",
                "eth_speed_mbps": eth_spd, "ssids": ai.get("ssids") or [],
                "radios": [{"band": r.get("band"), "channel": r.get("channel"), "cu_total": r.get("cu_total", 0)} for r in (ai.get("radios") or [])],
            })

        if role == "nas":
            try:
                ni = json.loads(d.get("nas_json") or "{}")
            except Exception:
                ni = {}
            tot_nas_used += int(ni.get("used_vol_bytes") or 0)
            tot_nas_total += int(ni.get("total_vol_bytes") or 0)
            mvp = float(ni.get("max_vol_pct") or 0.0)
            if mvp > nas_max_vol_pct:
                nas_max_vol_pct = mvp
            if (ni.get("system_status") or "OK") != "OK":
                push_alert("crit", "NAS / Storage", f"NAS {d['hostname']} báo lỗi hệ thống",
                           f"Trạng thái hệ thống: {ni.get('system_status')}", did, "nas", 0)
            if int(ni.get("raid_issues") or 0) > 0:
                push_alert("crit", "NAS / Storage", f"NAS {d['hostname']}: {ni['raid_issues']} RAID/Volume bất thường",
                           "Kiểm tra ngay Storage Manager trên Synology DSM", did, "nas", 0)
            for vol in (ni.get("volumes") or []):
                if float(vol.get("used_pct") or 0) >= 90.0:
                    push_alert("crit", "NAS / Storage", f"NAS {d['hostname']} — {vol['name']} sắp đầy ({vol['used_pct']}%)",
                               f"Còn trống {vol.get('free_bytes', 0) / (1024**3):.1f} GB", did, "nas", 0)
                elif float(vol.get("used_pct") or 0) >= 80.0:
                    push_alert("warn", "NAS / Storage", f"NAS {d['hostname']} — {vol['name']} đã dùng {vol['used_pct']}%",
                               f"Còn trống {vol.get('free_bytes', 0) / (1024**3):.1f} GB", did, "nas", 0)
            for dk in (ni.get("disks") or []):
                if dk.get("severity") in ("crit", "warn"):
                    push_alert(dk["severity"], "NAS Ổ cứng", f"NAS {d['hostname']} — {dk['name']}",
                               "; ".join(dk.get("alert_reasons") or [dk.get("status") or "Cảnh báo"]), did, "nas", 0)
            nas_devices.append({
                "device_id": did, "hostname": d["hostname"], "ip": d["ip"], "location": loc,
                "model": d.get("model") or ni.get("model_raw") or "Synology NAS",
                "version": ni.get("version") or "", "status": d.get("last_poll_status") or "pending",
                "system_status": ni.get("system_status") or "OK",
                "temp_c": d.get("temp_c") if (d.get("temp_c") is not None and d.get("temp_c") >= 0) else None,
                "fan_state": d.get("fan_state") or "", "psu_state": d.get("psu_state") or "",
                "disk_total": int(ni.get("disk_total") or 0), "disk_ok": int(ni.get("disk_ok") or 0),
                "disk_warn": int(ni.get("disk_warn") or 0), "disk_crit": int(ni.get("disk_crit") or 0),
                "disk_history_notes": int(ni.get("disk_history_notes") or 0),
                "raid_issues": int(ni.get("raid_issues") or 0),
                "max_vol_pct": mvp,
                "volumes": ni.get("volumes") or [],
                "disks": [{"name": dk.get("name"), "temp_c": dk.get("temp_c"), "severity": dk.get("severity", "ok"),
                           "retry_count": dk.get("retry_count", 0), "bad_sectors": dk.get("bad_sectors", 0),
                           "status": dk.get("status", ""), "alert_reasons": dk.get("alert_reasons") or [],
                           "history_notes": dk.get("history_notes") or []} for dk in (ni.get("disks") or [])],
                "disk_events": (ni.get("disk_events") or [])[:6],
            })

        sp = sparks.get(str(did), {})
        devices_health.append({
            "device_id": did, "hostname": d["hostname"], "ip": d["ip"], "role": role, "location": loc,
            "model": d.get("model") or "—", "status": d.get("last_poll_status") or "pending",
            "uptime": d.get("sys_uptime") or "—",
            "cpu_pct": d.get("cpu_pct") if (d.get("cpu_pct") is not None and d.get("cpu_pct") >= 0) else None,
            "mem_pct": d.get("mem_pct") if (d.get("mem_pct") is not None and d.get("mem_pct") >= 0) else None,
            "temp_c": d.get("temp_c") if (d.get("temp_c") is not None and d.get("temp_c") >= 0) else None,
            "session_count": d.get("session_count") if (d.get("session_count") is not None and d.get("session_count") >= 0) else None,
            "clients_count": int(d["clients_count"]) if (role == "ap" and d.get("clients_count") is not None and d.get("clients_count") >= 0) else None,
            "spark_cpu": sp.get("cpu") or [], "spark_mem": sp.get("mem") or [],
        })

    vpn_tunnels = []
    for d in devs:
        if d["role"] != "gateway":
            continue
        for p in ports_by_dev.get(d["id"], []):
            if (p.get("mode") or "").lower() != "tunnel":
                continue
            if p.get("oper_status") != 1 and not (p.get("last_seen_up") or "").strip():
                continue
            vpn_tunnels.append({
                "device_id": d["id"], "hostname": d["hostname"], "if_index": p["if_index"],
                "name": p["name"], "description": p.get("description") or "",
                "oper_status": int(p.get("oper_status") or 2), "admin_status": int(p.get("admin_status") or 2),
                "in_bps": int(p.get("in_bps") or 0), "out_bps": int(p.get("out_bps") or 0),
                "last_seen_up": p.get("last_seen_up") or "", "diag_level": p.get("diag_level") or "ok",
            })
    vpn_tunnels.sort(key=lambda x: (0 if x["oper_status"] != 1 else 1, -(x["in_bps"] + x["out_bps"]), x["name"]))

    diag_res = query_diagnostics_overview("", devs_pre=devs, ports_pre=ports_rows)
    for er in diag_res["errors"]:
        if er["diag_level"] in ("crit", "warn"):
            push_alert(er["diag_level"], "L1/L2 Port", f"{er['hostname']} → {er['port_name']}",
                       er.get("diag_summary") or "Phát sinh lỗi gói tin / tầng vật lý",
                       er["device_id"], er["role"], er["if_index"])
    for opt in diag_res["optical"]:
        dst = (opt.get("dom") or {}).get("status") or "ok"
        if dst in ("crit", "warn"):
            push_alert(dst, "Quang DOM", f"{opt['hostname']} → {opt['port_name']}",
                       f"{opt['dom'].get('summary', 'Cảnh báo quang')} (Rx {opt['dom'].get('rx_dbm')} dBm)",
                       opt["device_id"], opt["role"], opt["if_index"])

    sev_rank = {"crit": 0, "warn": 1, "info": 2}
    alerts.sort(key=lambda a: (sev_rank.get(a["level"], 2), a["category"], a["title"]))

    wan_res = query_wan_summary(from_ts, to_ts, rng_label, max_points=180)
    _pmap_dash = {(p["device_id"], p["if_index"]): p for p in ports_rows}
    _top_both = query_top_ports_both(from_ts, to_ts, 15, devs=dev_by_id, pmap=_pmap_dash, cache_tag=(rng_label if use_cache else ""))
    top_gb = {"items": _top_both["top_gb"]}
    top_peak = {"items": _top_both["top_peak"]}

    pinned_ports = {}
    if pinned_str:
        seen_pin = set()
        for tok in pinned_str.split(","):
            tok = tok.strip()
            if ":" not in tok or tok in seen_pin or len(seen_pin) >= 6:
                continue
            a, b = tok.split(":", 1)
            if not (a.isdigit() and b.isdigit()):
                continue
            did, ifx = int(a), int(b)
            d_obj = dev_by_id.get(did)
            p_obj = next((p for p in ports_by_dev.get(did, []) if p["if_index"] == ifx), None)
            if not d_obj or not p_obj:
                continue
            seen_pin.add(tok)
            qs_p = query_port_series(did, ifx, from_ts, to_ts, rng_label)
            pinned_ports[tok] = {
                "device_id": did, "hostname": d_obj["hostname"], "role": d_obj["role"],
                "if_index": ifx, "port_name": p_obj["name"], "description": p_obj.get("description") or "",
                "oper_status": int(p_obj.get("oper_status") or 2), "speed_mbps": int(p_obj.get("speed_mbps") or 0),
                "source": qs_p["source"], "summary": qs_p["summary"], "points": downsample_points(qs_p["points"], 180),
            }

    total_devs = len(devs)
    online_devs = sum(1 for d in devs if d.get("last_poll_status") == "ok")
    vpn_up = sum(1 for v in vpn_tunnels if v["oper_status"] == 1)
    crit_alerts = sum(1 for a in alerts if a["level"] == "crit")
    warn_alerts = sum(1 for a in alerts if a["level"] == "warn")

    _res = {
        "updated_at": now_str(),
        "range": rng_label, "from_ts": from_ts, "to_ts": to_ts,
        "kpi": {
            "total_devices": total_devs, "online_devices": online_devs, "offline_devices": total_devs - online_devs,
            "by_role": {k: {"online": v[0], "total": v[1]} for k, v in role_counts.items()},
            "ports_active": tot_active, "ports_recent": tot_recent, "ports_unused": tot_unused, "ports_total": tot_phys,
            "ports_util_pct": round(tot_active * 100.0 / tot_phys, 1) if tot_phys else 0.0,
            "wan_count": len(wan_res["wans"]),
            "wan_in_avg": wan_res["total_summary"]["in_avg"], "wan_out_avg": wan_res["total_summary"]["out_avg"],
            "wan_in_max": wan_res["total_summary"]["in_max"], "wan_out_max": wan_res["total_summary"]["out_max"],
            "wan_in_bytes": wan_res["total_summary"]["in_total_bytes"], "wan_out_bytes": wan_res["total_summary"]["out_total_bytes"],
            "wifi_clients": tot_wifi_clients, "wifi_c24": tot_c24, "wifi_c5": tot_c5, "wifi_c6": tot_c6, "wifi_aps": len(wifi_aps),
            "nas_count": len(nas_devices), "nas_used_bytes": tot_nas_used, "nas_total_bytes": tot_nas_total, "nas_max_vol_pct": nas_max_vol_pct,
            "vpn_up": vpn_up, "vpn_total": len(vpn_tunnels),
            "arp_total": arp_total, "unique_macs": uniq_macs,
            "alerts_total": len(alerts), "alerts_crit": crit_alerts, "alerts_warn": warn_alerts,
            "optical_total": diag_res["summary"]["optical_total"],
            "optical_issues": diag_res["summary"]["optical_crit"] + diag_res["summary"]["optical_warn"],
        },
        "alerts": alerts,
        "wan": wan_res,
        "vpn": vpn_tunnels,
        "devices_health": devices_health,
        "wifi_aps": wifi_aps,
        "nas_devices": nas_devices,
        "capacity_by_location": sorted(cap_by_loc.values(), key=lambda x: x["location"]),
        "switch_capacity": sorted(switch_capacity, key=lambda x: (-x["util_pct"], x["unused"], x["hostname"])),
        "top_gb": top_gb["items"],
        "top_peak": top_peak["items"],
        "optical": diag_res["optical"],
        "pinned_ports": pinned_ports,
        "poll_state": POLL_STATE,
        "fast_state": FAST_STATE,
        "metrics_status": get_metrics_db_status(),
        "poll_logs": poll_logs,
        "locations": sorted({(d.get("location") or "").strip() or "Chưa phân tầng" for d in devs}),
    }
    return cache_set(ckey, _res) if use_cache else _res
