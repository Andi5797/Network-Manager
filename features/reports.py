#!/usr/bin/env python3
"""Customizable Network Operations Report generator (Executive & Technical presets)."""
from datetime import datetime
import json, os, re, time
from db import METRICS_DB_PATH, get_conn, get_metrics_conn, get_settings, now_str
from snmp_core import *
from metrics import query_device_series, query_port_series, query_top_ports_both, query_wan_summary
from features.topology import build_topology_data
from features.diagnostics import query_diagnostics_overview

def _parse_uptime_seconds(uptime_str):
    s = (uptime_str or "").strip()
    if not s:
        return None
    days = 0
    m_d = re.search(r"(\d+)\s+days?", s, re.I)
    if m_d:
        days = int(m_d.group(1))
    m_t = re.search(r"(\d+):(\d{1,2}):(\d{1,2})", s)
    if m_t:
        return days * 86400 + int(m_t.group(1)) * 3600 + int(m_t.group(2)) * 60 + int(m_t.group(3))
    return days * 86400 if m_d else None


def _is_business_hour(ts):
    dt = datetime.fromtimestamp(ts)
    if dt.weekday() >= 5:
        return False
    mins = dt.hour * 60 + dt.minute
    return 480 <= mins <= 1050  # 08:00 - 17:30 Mon-Fri


def _analyze_port_series_stats(pts, speed_mbps=0, bucket_sec=0):
    biz_in, biz_out = [], []
    in_max = out_max = 0
    in_max_ts = out_max_ts = 0
    down_events = 0
    down_sec = 0.0
    prev_up = None
    for i, p in enumerate(pts):
        ts = p.get("ts") or 0
        op = p.get("oper", 1)
        is_up = (op == 1)
        if is_up:
            ia, oa = p.get("in_avg"), p.get("out_avg")
            im, om = p.get("in_max"), p.get("out_max")
            if _is_business_hour(ts):
                if ia is not None: biz_in.append(ia)
                if oa is not None: biz_out.append(oa)
            if im is not None and im >= in_max:
                in_max, in_max_ts = int(im), int(ts)
            if om is not None and om >= out_max:
                out_max, out_max_ts = int(om), int(ts)
            if bucket_sec > 0 and p.get("up_ratio") is not None and p["up_ratio"] < 0.99:
                down_sec += bucket_sec * (1.0 - float(p["up_ratio"]))
                if prev_up is not False and p["up_ratio"] < 0.5:
                    down_events += 1
        else:
            if prev_up is not False:
                down_events += 1
            if bucket_sec > 0:
                down_sec += bucket_sec
            else:
                dt = p.get("dt") or 0
                if not dt and i > 0:
                    dt = min(600, max(30, ts - (pts[i - 1].get("ts") or ts)))
                down_sec += dt if dt > 0 else 60
        prev_up = is_up

    peak_bps = max(in_max, out_max)
    peak_ts = in_max_ts if in_max >= out_max else out_max_ts
    spd_bps = (speed_mbps * 1_000_000) if speed_mbps > 0 else 0
    return {
        "biz_in_avg": int(round(sum(biz_in) / len(biz_in))) if biz_in else None,
        "biz_out_avg": int(round(sum(biz_out) / len(biz_out))) if biz_out else None,
        "biz_samples": len(biz_in),
        "in_max_ts": in_max_ts,
        "out_max_ts": out_max_ts,
        "peak_bps": peak_bps,
        "peak_ts": peak_ts,
        "peak_in_util": round(in_max * 100.0 / spd_bps, 1) if spd_bps else None,
        "peak_out_util": round(out_max * 100.0 / spd_bps, 1) if spd_bps else None,
        "peak_util_pct": round(peak_bps * 100.0 / spd_bps, 1) if spd_bps else None,
        "down_events": down_events,
        "down_minutes": round(down_sec / 60.0, 1),
    }


def _analyze_device_downtime(pts, bucket_sec=0):
    off_events = 0
    off_sec = 0.0
    prev_ok = None
    for i, p in enumerate(pts):
        is_ok = (p.get("ok") == 1)
        if not is_ok:
            if prev_ok is not False:
                off_events += 1
            if bucket_sec > 0:
                off_sec += bucket_sec
            else:
                dt = 60
                if i > 0:
                    dt = min(600, max(30, (p.get("ts") or 0) - (pts[i - 1].get("ts") or 0)))
                off_sec += dt
        prev_ok = is_ok
    return off_events, round(off_sec / 60.0, 1)


def generate_network_report(cfg):
    now_ts = int(time.time())
    rng = str(cfg.get("range") or "7d").strip().lower()
    loc_f = str(cfg.get("location_filter") or "").strip()
    top_lim = max(3, min(30, int(cfg.get("top_limit") or 10)))

    if rng == "prev_month":
        dt_now = datetime.now()
        first_this = dt_now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        end_prev_ts = int(first_this.timestamp()) - 1
        dt_prev = datetime.fromtimestamp(end_prev_ts)
        start_prev = dt_prev.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        ft, tt = int(start_prev.timestamp()), end_prev_ts
        period_label = f"Tháng {start_prev.strftime('%m/%Y')} ({start_prev.strftime('%d/%m/%Y')} – {dt_prev.strftime('%d/%m/%Y')})"
    elif rng == "custom" and cfg.get("from_date") and cfg.get("to_date"):
        try:
            d1 = datetime.strptime(str(cfg["from_date"])[:10], "%Y-%m-%d")
            d2 = datetime.strptime(str(cfg["to_date"])[:10], "%Y-%m-%d").replace(hour=23, minute=59, second=59)
            ft, tt = int(d1.timestamp()), int(d2.timestamp())
            if tt <= ft: ft, tt = now_ts - 7 * 86400, now_ts
            period_label = f"{d1.strftime('%d/%m/%Y')} – {d2.strftime('%d/%m/%Y')}"
        except Exception:
            ft, tt, period_label = now_ts - 7 * 86400, now_ts, "7 ngày gần nhất"
    else:
        rng_map = {"24h": (86400, "24 giờ gần nhất"), "7d": (7*86400, "7 ngày gần nhất"), "30d": (30*86400, "30 ngày gần nhất"), "90d": (90*86400, "90 ngày gần nhất"), "1y": (365*86400, "1 năm gần nhất")}
        sec, lbl = rng_map.get(rng, (7*86400, "7 ngày gần nhất"))
        ft, tt = now_ts - sec, now_ts
        period_label = f"{lbl} ({datetime.fromtimestamp(ft).strftime('%d/%m/%Y')} – {datetime.fromtimestamp(tt).strftime('%d/%m/%Y')})"

    period_sec = max(60, tt - ft)
    conn = get_conn()
    try:
        y_days = int(get_settings(conn).get("yellow_days") or 7)
        all_devs = [dict(r) for r in conn.execute("SELECT * FROM devices WHERE enabled=1 ORDER BY role, location, sort_order, hostname").fetchall()]
        all_locations = sorted({(d.get("location") or "").strip() or "Chưa phân tầng" for d in all_devs})
        devs = [d for d in all_devs if (not loc_f or ((d.get("location") or "").strip() or "Chưa phân tầng").lower() == loc_f.lower())]
        dev_ids = {d["id"] for d in devs}
        all_ports_rows = [dict(r) for r in conn.execute("SELECT * FROM ports").fetchall()]
        ports_rows = [p for p in all_ports_rows if p["device_id"] in dev_ids]
        type_ov = {(r["device_id"], r["if_index"]): r["mode_override"] for r in conn.execute("SELECT device_id, if_index, mode_override FROM port_type_overrides").fetchall()}
        all_nbs = [dict(r) for r in conn.execute("SELECT * FROM neighbors").fetchall() if r["device_id"] in dev_ids]
        arp_total = conn.execute("SELECT COUNT(*) FROM arp_table").fetchone()[0]
        uniq_macs = conn.execute("SELECT COUNT(DISTINCT mac) FROM mac_entries").fetchone()[0]
        topo_data = build_topology_data(conn)
    finally:
        conn.close()

    for p in all_ports_rows:
        ovm = type_ov.get((p["device_id"], p["if_index"]))
        if ovm in ("vlan", "tunnel"):
            p["mode"] = ovm
            p["media_type"] = "VLAN" if ovm == "vlan" else "Tunnel"

    gw_wan_keys = set()
    for d in all_devs:
        if d["role"] != "gateway": continue
        g_ports = [p for p in all_ports_rows if p["device_id"] == d["id"]]
        g_mem = set()
        for gp in g_ports:
            if gp.get("is_lag") and gp.get("member_ports"):
                for mn in gp["member_ports"].split(","):
                    if mn.strip(): g_mem.add(mn.strip().lower())
        for gp in g_ports:
            if is_wan_gateway_port(gp, g_mem):
                gw_wan_keys.add((d["id"], gp["if_index"]))

    ap_by_dev, ph_by_dev, nb_label_by_port = {}, {}, {}
    seen_ap, seen_ph = set(), set()
    for nb in all_nbs:
        did, ifx = nb["device_id"], nb["if_index"]
        rn = (nb.get("remote_name") or nb.get("remote_ip") or nb.get("remote_mac") or "").strip()
        if rn and (did, ifx) not in nb_label_by_port:
            nb_label_by_port[(did, ifx)] = rn
        if is_ap_neighbor(nb):
            k = (did, ifx, rn.lower())
            if k not in seen_ap:
                seen_ap.add(k)
                ap_by_dev[did] = ap_by_dev.get(did, 0) + 1
        elif is_phone_neighbor(nb):
            k = (did, ifx, rn.lower())
            if k not in seen_ph:
                seen_ph.add(k)
                ph_by_dev[did] = ph_by_dev.get(did, 0) + 1

    cap_by_loc = {}
    sw_cap_list = []
    tot_phys = tot_active = tot_recent = tot_unused = 0
    tot_poe = tot_100m = tot_half = 0
    for d in devs:
        loc = (d.get("location") or "").strip() or "Chưa phân tầng"
        c = cap_by_loc.setdefault(loc, {
            "location": loc, "devices": 0, "switches": 0, "gateways": 0,
            "active": 0, "recent": 0, "unused": 0, "total": 0,
            "ap_count": 0, "phone_count": 0, "poe_count": 0, "ports_100m": 0, "ports_half": 0,
        })
        c["devices"] += 1
        c["ap_count"] += ap_by_dev.get(d["id"], 0)
        c["phone_count"] += ph_by_dev.get(d["id"], 0)
        if d["role"] == "gateway": c["gateways"] += 1
        elif d["role"] in ("ap", "nas"): c["ap_count"] = max(c["ap_count"], 0)
        else: c["switches"] += 1

    dev_loc = {d["id"]: ((d.get("location") or "").strip() or "Chưa phân tầng") for d in devs}
    dev_port_stats = {d["id"]: {"active": 0, "recent": 0, "unused": 0, "total": 0, "poe": 0, "p100": 0} for d in devs}
    port_meta_map = {(p["device_id"], p["if_index"]): p for p in all_ports_rows}

    ap_dev_ids = {d["id"] for d in devs if d["role"] in ("ap", "nas")}
    for p in ports_rows:
        if not p.get("is_physical"): continue
        did = p["device_id"]
        if did in ap_dev_ids: continue
        st = classify_state(p["oper_status"], p["last_seen_up"], y_days)
        c = cap_by_loc[dev_loc[did]]
        ds_p = dev_port_stats[did]
        c[st] += 1; c["total"] += 1
        ds_p[st] += 1; ds_p["total"] += 1
        tot_phys += 1
        if st == "active": tot_active += 1
        elif st == "recent": tot_recent += 1
        else: tot_unused += 1
        if p.get("poe_status") == "Delivering":
            c["poe_count"] += 1; ds_p["poe"] += 1; tot_poe += 1
        if p.get("oper_status") == 1:
            if int(p.get("speed_mbps") or 0) == 100:
                c["ports_100m"] += 1; ds_p["p100"] += 1; tot_100m += 1
            if (p.get("duplex") or "") == "Half":
                c["ports_half"] += 1; tot_half += 1

    for d in devs:
        if d["role"] != "switch": continue
        ps = dev_port_stats[d["id"]]
        tot_s = ps["total"] or (int(d.get("copper_count") or 0) + int(d.get("sfp_count") or 0))
        util_s = round(ps["active"] * 100.0 / tot_s, 1) if tot_s else 0.0
        sw_cap_list.append({
            "device_id": d["id"], "hostname": d["hostname"], "ip": d["ip"],
            "location": dev_loc[d["id"]], "model": d.get("model") or "—",
            "active": ps["active"], "recent": ps["recent"], "unused": ps["unused"], "total": tot_s,
            "util_pct": util_s, "poe_count": ps["poe"], "ap_count": ap_by_dev.get(d["id"], 0),
        })
    sw_cap_list.sort(key=lambda x: (-x["util_pct"], x["unused"], x["hostname"]))
    switches_over_80 = sum(1 for x in sw_cap_list if x["util_pct"] >= 80.0)

    dev_health, inventory_list, online_ratios = [], [], []
    rebooted_count = 0
    for d in devs:
        ds = query_device_series(d["id"], ft, tt, rng)
        pts = ds["points"]
        ok_pct = round(sum(1 for x in pts if x.get("ok") == 1) * 100.0 / len(pts), 2) if pts else (100.0 if d.get("last_poll_status") == "ok" else 0.0)
        online_ratios.append(ok_pct)
        off_ev, off_min = _analyze_device_downtime(pts, ds.get("bucket_sec") or 0)
        up_sec = _parse_uptime_seconds(d.get("sys_uptime") or "")
        rebooted = bool(up_sec is not None and up_sec < period_sec)
        if rebooted: rebooted_count += 1
        sm = ds["summary"]
        temp_vals = [x["temp_max"] for x in pts if x.get("temp_max") is not None]
        dev_health.append({
            "device_id": d["id"], "hostname": d["hostname"], "ip": d["ip"], "role": d["role"],
            "location": dev_loc[d["id"]], "model": d.get("model") or "—",
            "uptime": d.get("sys_uptime") or "—", "uptime_sec": up_sec, "rebooted": rebooted,
            "status": d.get("last_poll_status") or "pending",
            "online_pct": ok_pct, "offline_events": off_ev, "offline_minutes": off_min,
            "cpu_avg": sm["cpu"]["avg"], "cpu_max": sm["cpu"]["max"],
            "mem_avg": sm["mem"]["avg"], "mem_max": sm["mem"]["max"],
            "sess_avg": sm["sess"]["avg"], "sess_max": sm["sess"]["max"],
            "temp_max": round(max(temp_vals), 1) if temp_vals else (d.get("temp_c") if (d.get("temp_c") or -1) >= 0 else None),
            "fan_state": d.get("fan_state") or "", "psu_state": d.get("psu_state") or "",
        })
        inventory_list.append({
            "device_id": d["id"], "hostname": d["hostname"], "ip": d["ip"], "role": d["role"],
            "location": dev_loc[d["id"]], "model": d.get("model") or "—",
            "serial_num": d.get("serial_num") or "—", "firmware": extract_firmware(d.get("sys_descr") or "") or "—",
            "copper_count": int(d.get("copper_count") or 0), "sfp_count": int(d.get("sfp_count") or 0),
            "uptime": d.get("sys_uptime") or "—", "status": d.get("last_poll_status") or "pending",
        })

    wan_res = query_wan_summary(ft, tt, rng)
    wan_bsec = {"raw": 0, "5m": 300, "1h": 3600, "1d": 86400}.get(wan_res.get("source", "raw").split("→")[-1], 0)
    tot_wan_down_events = 0
    for w in wan_res["wans"]:
        ex = _analyze_port_series_stats(w.get("points") or [], w.get("speed_mbps") or 0, wan_bsec)
        w["extra"] = ex
        tot_wan_down_events += ex["down_events"]
    tot_pts_norm = [{"ts": p["ts"], "in_avg": p["in_avg"], "in_max": p["in_avg"], "out_avg": p["out_avg"], "out_max": p["out_avg"], "oper": 1} for p in (wan_res.get("total_points") or [])]
    wan_res["total_extra"] = _analyze_port_series_stats(tot_pts_norm, 0, wan_bsec)

    hist_err_by_port = {}
    if os.path.exists(METRICS_DB_PATH):
        mc = get_metrics_conn()
        try:
            for r in mc.execute("SELECT device_id, if_index, SUM(in_err_d) AS ie, SUM(out_err_d) AS oe, SUM(fcs_d) AS fc, SUM(in_disc_d) AS idc, SUM(out_disc_d) AS odc FROM port_error_metrics WHERE ts >= ? AND ts <= ? GROUP BY device_id, if_index", (ft, tt)).fetchall():
                hist_err_by_port[(r["device_id"], r["if_index"])] = {"in_err": r["ie"] or 0, "out_err": r["oe"] or 0, "fcs": r["fc"] or 0, "in_disc": r["idc"] or 0, "out_disc": r["odc"] or 0}
        finally:
            mc.close()

    vpn_list = []
    for d in all_devs:
        if d["role"] != "gateway": continue
        for p in all_ports_rows:
            if p["device_id"] != d["id"]: continue
            if (p.get("mode") or "").lower() != "tunnel": continue
            if p.get("oper_status") != 1 and not (p.get("last_seen_up") or "").strip():
                continue
            qs = query_port_series(d["id"], p["if_index"], ft, tt, rng)
            ex = _analyze_port_series_stats(qs.get("points") or [], 0, qs.get("bucket_sec") or 0)
            pe = hist_err_by_port.get((d["id"], p["if_index"]), {})
            vpn_list.append({
                "device_id": d["id"], "hostname": d["hostname"], "if_index": p["if_index"],
                "name": p["name"], "description": p.get("description") or "",
                "oper_status": int(p.get("oper_status") or 2), "admin_status": int(p.get("admin_status") or 2),
                "last_seen_up": p.get("last_seen_up") or "",
                "uptime_pct": qs["summary"]["uptime_pct"],
                "down_events": ex["down_events"], "down_minutes": ex["down_minutes"],
                "in_total_bytes": qs["summary"]["in_total_bytes"], "out_total_bytes": qs["summary"]["out_total_bytes"],
                "total_bytes": qs["summary"]["in_total_bytes"] + qs["summary"]["out_total_bytes"],
                "in_avg": qs["summary"]["in_avg"], "out_avg": qs["summary"]["out_avg"],
                "in_max": qs["summary"]["in_max"], "out_max": qs["summary"]["out_max"],
                "peak_bps": ex["peak_bps"], "peak_ts": ex["peak_ts"],
                "err_in_pct": float(p.get("err_in_pct") or 0), "err_out_pct": float(p.get("err_out_pct") or 0),
                "period_err_in": pe.get("in_err", 0), "period_err_out": pe.get("out_err", 0),
                "diag_level": p.get("diag_level") or "ok", "diag_summary": p.get("diag_summary") or "",
            })
    vpn_list.sort(key=lambda x: (0 if x["oper_status"] != 1 else 1, -x["total_bytes"], x["name"]))

    _both_top = query_top_ports_both(ft, tt, 60)
    raw_peak, raw_gb = _both_top["top_peak"], _both_top["top_gb"]
    top_uplinks, top_access = [], []
    for it in raw_peak:
        key = (it["device_id"], it["if_index"])
        if loc_f and it["device_id"] not in dev_ids: continue
        if key in gw_wan_keys: continue
        pm = port_meta_map.get(key) or {}
        if (pm.get("mode") or "").lower() in ("tunnel", "vlan"): continue
        if not (it.get("is_uplink") or it.get("is_lag") or pm.get("is_uplink") or pm.get("is_lag")): continue
        spd = int(it.get("speed_mbps") or pm.get("speed_mbps") or 0)
        util = round(it["peak_bps"] * 100.0 / (spd * 1_000_000), 1) if spd > 0 else 0.0
        top_uplinks.append({
            **it, "speed_mbps": spd, "peak_util_pct": util,
            "member_ports": pm.get("member_ports") or "",
        })
    top_uplinks.sort(key=lambda x: (-x["peak_util_pct"], -x["peak_bps"]))
    top_uplinks = top_uplinks[:top_lim]

    for it in raw_gb:
        key = (it["device_id"], it["if_index"])
        if loc_f and it["device_id"] not in dev_ids: continue
        if key in gw_wan_keys: continue
        pm = port_meta_map.get(key) or {}
        if (pm.get("mode") or "").lower() in ("tunnel", "vlan"): continue
        if it.get("is_uplink") or it.get("is_lag") or pm.get("is_uplink") or pm.get("is_lag"): continue
        if not pm.get("is_physical"): continue
        hint = nb_label_by_port.get(key, "")
        if not hint:
            try:
                ld = json.loads(pm.get("last_devices_json") or "[]")
                if ld: hint = str(ld[0])
            except Exception:
                pass
        spd = int(it.get("speed_mbps") or pm.get("speed_mbps") or 0)
        top_access.append({
            **it, "speed_mbps": spd, "endpoint_hint": hint[:48],
            "vlan": pm.get("vlan") or "",
        })
    top_access = top_access[:top_lim]

    diag_res = query_diagnostics_overview(loc_f)
    for er in diag_res["errors"]:
        er["period_delta"] = hist_err_by_port.get((er["device_id"], er["if_index"]), None)

    avg_online = round(sum(online_ratios) / len(online_ratios), 2) if online_ratios else 0.0
    gw_cnt = sum(1 for d in devs if d["role"] == "gateway")
    ap_cnt = sum(1 for d in devs if d["role"] == "ap")
    nas_cnt = sum(1 for d in devs if d["role"] == "nas")
    wifi_cl_tot = sum(max(0, int(d.get("clients_count") or 0)) for d in devs if d["role"] == "ap")
    vpn_up_cnt = sum(1 for v in vpn_list if v["oper_status"] == 1)
    return {
        "generated_at": now_str(),
        "period_label": period_label, "from_ts": ft, "to_ts": tt, "range": rng,
        "locations_available": all_locations, "location_filter": loc_f,
        "kpi": {
            "total_devices": len(devs), "gateway_count": gw_cnt, "switch_count": len(devs) - gw_cnt - ap_cnt - nas_cnt,
            "ap_monitored": ap_cnt, "nas_monitored": nas_cnt, "wifi_clients_total": wifi_cl_tot,
            "avg_online_pct": avg_online, "rebooted_count": rebooted_count,
            "ports_active": tot_active, "ports_recent": tot_recent, "ports_unused": tot_unused, "ports_total": tot_phys,
            "ports_util_pct": round(tot_active * 100.0 / tot_phys, 1) if tot_phys else 0.0,
            "switches_over_80": switches_over_80,
            "wan_count": len(wan_res["wans"]),
            "wan_down_bytes": wan_res["total_summary"]["in_total_bytes"],
            "wan_up_bytes": wan_res["total_summary"]["out_total_bytes"],
            "wan_peak_down": wan_res["total_summary"]["in_max"],
            "wan_peak_up": wan_res["total_summary"]["out_max"],
            "wan_biz_down": wan_res["total_extra"]["biz_in_avg"],
            "wan_biz_up": wan_res["total_extra"]["biz_out_avg"],
            "wan_down_events": tot_wan_down_events,
            "vpn_total": len(vpn_list), "vpn_up": vpn_up_cnt,
            "diag_issues": diag_res["summary"]["diag_crit"] + diag_res["summary"]["diag_warn"],
            "optical_total": diag_res["summary"]["optical_total"],
            "optical_issues": diag_res["summary"]["optical_crit"] + diag_res["summary"]["optical_warn"],
        },
        "wan": wan_res, "vpn": vpn_list, "device_health": dev_health, "inventory": inventory_list,
        "diagnostics": diag_res,
        "capacity": sorted(cap_by_loc.values(), key=lambda x: x["location"]),
        "switch_capacity": sw_cap_list,
        "footprint": {
            "arp_total": arp_total, "unique_macs": uniq_macs,
            "ap_total": sum(ap_by_dev.values()), "phone_total": sum(ph_by_dev.values()),
            "poe_delivering": tot_poe, "ports_100m": tot_100m, "ports_half": tot_half,
            "switches_over_80": switches_over_80,
        },
        "top_uplinks": top_uplinks, "top_access": top_access,
        "top_gb": raw_gb[:top_lim], "top_peak": raw_peak[:top_lim],
        "topology": topo_data,
    }


