#!/usr/bin/env python3
"""Layer 1/2 packet error & Optical DOM diagnostics overview."""
import json
from db import get_conn, now_str
from snmp_core import _port_sort_key_nat


def query_diagnostics_overview(location_filter="", devs_pre=None, ports_pre=None):
    if devs_pre is None or ports_pre is None:
        conn = get_conn()
        try:
            devs = [dict(r) for r in conn.execute("SELECT * FROM devices WHERE enabled=1 ORDER BY role, location, sort_order, hostname").fetchall()]
            rows = conn.execute("SELECT * FROM ports ORDER BY device_id, if_index").fetchall()
        finally:
            conn.close()
    else:
        devs = list(devs_pre)
        rows = ports_pre

    if location_filter:
        lf = location_filter.strip().lower()
        devs = [d for d in devs if (d.get("location") or "").strip().lower() == lf]
    dev_map = {d["id"]: d for d in devs}

    optical_items, error_items = [], []
    cnt_crit = cnt_warn = cnt_speed_drop = cnt_dom_warn = cnt_dom_crit = 0
    for pr in rows:
        d = dev_map.get(pr["device_id"])
        if not d: continue
        p = dict(pr)
        try: diag_items = json.loads(p.get("diag_json") or "[]")
        except ValueError: diag_items = []
        try: dom = json.loads(p["dom_json"]) if p.get("dom_json") else None
        except ValueError: dom = None

        if dom:
            ds = dom.get("status") or "ok"
            if ds == "crit": cnt_dom_crit += 1
            elif ds == "warn": cnt_dom_warn += 1
            optical_items.append({
                "device_id": d["id"], "hostname": d["hostname"], "ip": d["ip"], "role": d["role"], "location": d.get("location") or "—",
                "if_index": p["if_index"], "port_name": p["name"], "description": p.get("description") or "",
                "oper_status": p["oper_status"], "speed_mbps": p["speed_mbps"], "media_type": p.get("media_type") or "SFP",
                "dom": dom,
            })

        tot_err = int(p.get("in_errors") or 0) + int(p.get("out_errors") or 0) + int(p.get("fcs_errors") or 0)
        tot_disc = int(p.get("in_discards") or 0) + int(p.get("out_discards") or 0)
        lvl = p.get("diag_level") or "ok"
        if lvl == "crit": cnt_crit += 1
        elif lvl == "warn": cnt_warn += 1
        if any(it.get("code") == "speed_drop" for it in diag_items): cnt_speed_drop += 1

        if lvl in ("warn", "crit") or tot_err > 0 or tot_disc > 0 or (p.get("duplex") == "Half" and p.get("oper_status") == 1):
            error_items.append({
                "device_id": d["id"], "hostname": d["hostname"], "ip": d["ip"], "role": d["role"], "location": d.get("location") or "—",
                "if_index": p["if_index"], "port_name": p["name"], "description": p.get("description") or "",
                "oper_status": p["oper_status"], "speed_mbps": p["speed_mbps"], "prev_speed_mbps": int(p.get("prev_speed_mbps") or 0),
                "duplex": p.get("duplex") or "", "media_type": p.get("media_type") or "",
                "in_errors": int(p.get("in_errors") or 0), "out_errors": int(p.get("out_errors") or 0),
                "fcs_errors": int(p.get("fcs_errors") or 0), "in_discards": int(p.get("in_discards") or 0),
                "out_discards": int(p.get("out_discards") or 0), "late_collisions": int(p.get("late_collisions") or 0),
                "frame_too_longs": int(p.get("frame_too_longs") or 0),
                "err_in_rate": float(p.get("err_in_rate") or 0), "err_out_rate": float(p.get("err_out_rate") or 0),
                "disc_in_rate": float(p.get("disc_in_rate") or 0), "disc_out_rate": float(p.get("disc_out_rate") or 0),
                "fcs_rate": float(p.get("fcs_rate") or 0),
                "err_in_pct": float(p.get("err_in_pct") or 0), "err_out_pct": float(p.get("err_out_pct") or 0),
                "disc_in_pct": float(p.get("disc_in_pct") or 0), "disc_out_pct": float(p.get("disc_out_pct") or 0),
                "diag_level": lvl, "diag_summary": p.get("diag_summary") or "", "diag_items": diag_items,
            })

    lvl_ord = {"crit": 0, "warn": 1, "ok": 2}
    optical_items.sort(key=lambda x: (lvl_ord.get(x["dom"].get("status", "ok"), 2), x["hostname"], _port_sort_key_nat(x["port_name"])))
    error_items.sort(key=lambda x: (lvl_ord.get(x["diag_level"], 2), -(x["fcs_rate"] + x["err_in_rate"] + x["err_out_rate"] + x["disc_out_rate"]), -(x["in_errors"] + x["out_errors"] + x["fcs_errors"] + x["out_discards"]), x["hostname"]))
    return {
        "updated_at": now_str(),
        "summary": {
            "diag_crit": cnt_crit, "diag_warn": cnt_warn, "speed_drop": cnt_speed_drop,
            "optical_total": len(optical_items), "optical_warn": cnt_dom_warn, "optical_crit": cnt_dom_crit,
            "ports_with_counters": len(error_items),
        },
        "optical": optical_items,
        "errors": error_items,
    }

