#!/usr/bin/env python3
"""Device masking, SNMP form helpers, bulk SNMP apply, and global network search."""
import json, re
from db import get_settings
from snmp_core import *

def mask_device_row(r):
    d = dict(r)
    d["has_secret"] = bool((d.get("snmp_v3_user") or "").strip() if d.get("snmp_version") == "3" else (d.get("snmp_community") or "").strip())
    for k in ("snmp_community", "snmp_v3_auth_pass", "snmp_v3_priv_pass"): d.pop(k, None)
    d["firmware"] = extract_firmware(d.get("sys_descr", ""))
    d["auto_override"] = int(d.get("auto_override") or 0)
    d["clients_count"] = int(d["clients_count"]) if d.get("clients_count") is not None else -1
    raw_ap = d.pop("ap_json", "") or ""
    if d.get("role") == "ap" and raw_ap:
        try:
            ai = json.loads(raw_ap)
            if ai.get("version"): d["firmware"] = ai["version"]
            d["ap_summary"] = {
                "total_clients": ai.get("total_clients", 0),
                "clients_24": ai.get("clients_24", 0), "clients_5": ai.get("clients_5", 0), "clients_6": ai.get("clients_6", 0),
                "ssids": ai.get("ssids", []), "max_cu_pct": ai.get("max_cu_pct", 0),
                "uplink": ai.get("uplink", "wire"), "isolated": bool(ai.get("isolated", False)),
                "load_avg": ai.get("load_avg", []),
                "channels": [f"{r.get('band')}:Ch{r.get('channel')}" for r in ai.get("radios", []) if r.get("channel")],
            }
        except ValueError:
            pass
    raw_nas = d.pop("nas_json", "") or ""
    if d.get("role") == "nas" and raw_nas:
        try:
            ni = json.loads(raw_nas)
            if ni.get("version"): d["firmware"] = ni["version"]
            d["nas_summary"] = {
                "disk_total": ni.get("disk_total", 0),
                "disk_ok": ni.get("disk_ok", 0),
                "disk_warn": ni.get("disk_warn", 0),
                "disk_crit": ni.get("disk_crit", 0),
                "raid_issues": ni.get("raid_issues", 0),
                "max_vol_pct": ni.get("max_vol_pct", 0.0),
                "total_vol_bytes": ni.get("total_vol_bytes", 0),
                "used_vol_bytes": ni.get("used_vol_bytes", 0),
                "system_status": ni.get("system_status", "OK"),
                "max_disk_temp": ni.get("max_disk_temp"),
            }
        except ValueError:
            pass
    return d


def build_temp_snmp_device(body, saved=None, default_community=""):
    dev = saved.copy() if saved else {}
    if body.get("ip"): dev["ip"] = validate_host_or_ip(body["ip"])
    ver = "3" if (body.get("snmp_version") or dev.get("snmp_version") or "2c") == "3" else "2c"
    dev["snmp_version"] = ver
    if ver == "2c":
        comm = (body.get("snmp_community") or "").strip()
        if comm: dev["snmp_community"] = comm
        elif not (dev.get("snmp_community") or "").strip() and default_community: dev["snmp_community"] = default_community
    else:
        for k, allowed in (("snmp_v3_level", V3_LEVELS), ("snmp_v3_auth_proto", V3_AUTH_PROTOS), ("snmp_v3_priv_proto", V3_PRIV_PROTOS)):
            if body.get(k) in allowed: dev[k] = body[k]
        if (body.get("snmp_v3_user") or "").strip(): dev["snmp_v3_user"] = body["snmp_v3_user"].strip()
        for k in ("snmp_v3_auth_pass", "snmp_v3_priv_pass"):
            if body.get(k): dev[k] = body[k]
    return dev


def apply_default_snmp_logic(conn, body):
    mode = (body.get("mode") or ("all" if body.get("overwrite") else "empty_only")).strip().lower()
    raw_comm = (body.get("community") or "").strip()
    if raw_comm: conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('default_snmp_community', ?)", (raw_comm,)); comm = raw_comm
    else: comm = (get_settings(conn).get("default_snmp_community") or "").strip()
    if not comm: raise ValueError("Chưa có SNMP Community. Hãy nhập vào ô 'SNMP Community mặc định' trước khi áp dụng.")
    if mode == "selected":
        ids = []
        for x in (body.get("device_ids") or []):
            try: ids.append(int(x))
            except (TypeError, ValueError): pass
        if not ids: raise ValueError("Chưa tích chọn thiết bị nào trong bảng danh sách thiết bị.")
        rows = conn.execute(f"SELECT id, hostname FROM devices WHERE id IN ({','.join('?' for _ in ids)})", ids).fetchall()
    elif mode == "all":
        rows = conn.execute("SELECT id, hostname FROM devices").fetchall()
    else:
        rows = conn.execute("SELECT id, hostname FROM devices WHERE (snmp_version='2c' AND (snmp_community IS NULL OR TRIM(snmp_community)='')) OR (snmp_version='3' AND (snmp_v3_user IS NULL OR TRIM(snmp_v3_user)=''))").fetchall()
    t_ids, t_names = [r["id"] for r in rows], [r["hostname"] for r in rows]
    if t_ids:
        conn.execute(f"""UPDATE devices SET snmp_version='2c', snmp_community=?, snmp_v3_user='', snmp_v3_auth_pass='', snmp_v3_priv_pass='',
                         last_poll_status=CASE WHEN last_poll_status='error' THEN 'pending' ELSE last_poll_status END, last_poll_error=''
                         WHERE id IN ({','.join('?' for _ in t_ids)})""", [comm] + t_ids)
    conn.commit()
    return {"ok": True, "mode": mode, "updated": len(t_ids), "updated_names": t_names,
            "message": f"Đã lưu Community mặc định và cập nhật SNMPv2c cho {len(t_ids)} thiết bị" + (f": {', '.join(t_names[:6])}{'...' if len(t_names)>6 else ''}." if t_names else ".")}


def search_network(conn, q, show_all=False):
    q = (q or "").strip()
    if len(q) < 2: return {"results": [], "hidden_uplink_count": 0}
    ql, q_mac = q.lower(), re.sub(r"[^0-9a-f]", "", q.lower())
    is_mac_like = len(q_mac) >= 4 and re.fullmatch(r"[0-9a-fA-F:\-\.]+", q) is not None
    y_days = int(get_settings(conn).get("yellow_days") or 7)
    devs = {r["id"]: dict(r) for r in conn.execute("SELECT id, hostname, ip, location FROM devices WHERE role='switch'").fetchall()}
    prows = conn.execute("SELECT * FROM ports").fetchall()
    plook = {(r["device_id"], r["if_index"]): dict(r) for r in prows}
    nb_map = {}
    for nr in conn.execute("SELECT * FROM neighbors").fetchall():
        nb_map.setdefault((nr["device_id"], nr["if_index"]), []).append(dict(nr))

    def effective_uplink(did, ifx, p):
        if p["is_lag"]: return 1
        nbs = nb_map.get((did, ifx), [])
        if any(is_ap_neighbor(n) for n in nbs) or any(is_phone_neighbor(n) for n in nbs): return 0
        return int(p["is_uplink"] or 0)

    def edge_label(did, ifx):
        nbs = nb_map.get((did, ifx), [])
        aps = [n["remote_name"] for n in nbs if is_ap_neighbor(n) and n.get("remote_name")]
        if aps: return "AP Wi-Fi: " + ", ".join(sorted(set(aps))[:2])
        phs = [n["remote_name"] for n in nbs if is_phone_neighbor(n) and n.get("remote_name")]
        if phs and len(phs) <= 2: return "IP Phone: " + ", ".join(sorted(set(phs)))
        return ""

    hits = {}
    def add_hit(did, ifx, reason, priority_match=0):
        p, d = plook.get((did, ifx)), devs.get(did)
        if not p or not d: return
        eff_up = effective_uplink(did, ifx, p)
        if (did, ifx) in hits:
            if reason not in hits[(did, ifx)]["reasons"]: hits[(did, ifx)]["reasons"].append(reason)
            hits[(did, ifx)]["priority_match"] = min(hits[(did, ifx)]["priority_match"], priority_match)
            return
        hits[(did, ifx)] = {
            "device_id": did, "hostname": d["hostname"], "location": d["location"],
            "if_index": ifx, "port": p["name"], "state": classify_state(p["oper_status"], p["last_seen_up"], y_days),
            "vlan": p["vlan"], "description": p["description"], "is_uplink": eff_up,
            "edge_label": edge_label(did, ifx), "mac_count": p["current_mac_count"],
            "reasons": [reason], "priority_match": priority_match,
        }

    for nr in conn.execute("SELECT * FROM neighbors").fetchall():
        txt = f"{nr['remote_name']} {nr['remote_ip']} {nr['remote_mac']} {nr['remote_platform']}".lower()
        if ql in txt or (is_mac_like and q_mac in re.sub(r"[^0-9a-f]", "", (nr["remote_mac"] or "").lower())):
            add_hit(nr["device_id"], nr["if_index"], f"{nr['protocol']}: {nr['remote_name'] or nr['remote_ip'] or nr['remote_mac']}", 0)
    for mr in conn.execute("SELECT * FROM mac_entries").fetchall():
        if (mr["ip"] and ql in mr["ip"].lower()) or (is_mac_like and q_mac in mr["mac"].replace(":","").lower()) or ql in mr["mac"].lower():
            add_hit(mr["device_id"], mr["if_index"], f"MAC/IP: {mr['ip'] + ' ' if mr['ip'] else ''}{mr['mac']}", 1)
    for pr in prows:
        dl, ll = (pr["description"] or "").lower(), (pr["last_devices_json"] or "").lower()
        if ql in dl: add_hit(pr["device_id"], pr["if_index"], f"Description: {pr['description']}", 0)
        elif ql in ll or (is_mac_like and q_mac in re.sub(r"[^0-9a-f]", "", ll)):
            add_hit(pr["device_id"], pr["if_index"], f"{'Gần nhất' if pr['oper_status'] != 1 else 'Thiết bị'}: khớp lịch sử cổng", 2)

    for ar in conn.execute("SELECT id, hostname, ip, location, model, clients_count, ap_json, last_poll_status FROM devices WHERE role='ap' AND enabled=1").fetchall():
        ap_j = ar["ap_json"] or ""
        hay = f"{ar['hostname']} {ar['ip']} {ar['location']} {ar['model']} {ap_j}".lower()
        if ql in hay:
            ssids_m = []
            try:
                ssids_m = json.loads(ap_j).get("ssids", [])
            except Exception:
                pass
            rsn = [f"Wi-Fi AP ({ar['ip']}) · {max(0, ar['clients_count'] or 0)} clients"]
            if ssids_m: rsn.append("SSID: " + ", ".join(ssids_m[:3]))
            hits[("ap", ar["id"])] = {
                "device_id": ar["id"], "role": "ap", "hostname": ar["hostname"], "location": ar["location"] or "",
                "if_index": 0, "port": "Wi-Fi AP", "state": "active" if ar["last_poll_status"] == "ok" else "unused",
                "vlan": "", "description": ar["model"] or "", "is_uplink": 0,
                "edge_label": f"{max(0, ar['clients_count'] or 0)} clients", "mac_count": max(0, ar["clients_count"] or 0),
                "reasons": rsn, "priority_match": 0,
            }

    for nr_nas in conn.execute("SELECT id, hostname, ip, location, model, serial_num, nas_json, last_poll_status FROM devices WHERE role='nas' AND enabled=1").fetchall():
        nas_j = nr_nas["nas_json"] or ""
        hay = f"{nr_nas['hostname']} {nr_nas['ip']} {nr_nas['location']} {nr_nas['model']} {nr_nas['serial_num']} {nas_j}".lower()
        if ql in hay:
            ns_lbl = "NAS"
            rsn = [f"NAS / Storage ({nr_nas['ip']}) · {nr_nas['model'] or 'Synology'}"]
            try:
                ni = json.loads(nas_j) if nas_j else {}
                ns_lbl = f"{ni.get('disk_total', 0)} ổ · {ni.get('max_vol_pct', 0)}%"
                if ni.get("version"): rsn.append(ni["version"])
            except Exception:
                pass
            hits[("nas", nr_nas["id"])] = {
                "device_id": nr_nas["id"], "role": "nas", "hostname": nr_nas["hostname"], "location": nr_nas["location"] or "",
                "if_index": 0, "port": "NAS / Storage", "state": "active" if nr_nas["last_poll_status"] == "ok" else "unused",
                "vlan": "", "description": nr_nas["model"] or "", "is_uplink": 0,
                "edge_label": ns_lbl, "mac_count": 0, "reasons": rsn, "priority_match": 0,
            }

    all_sorted = sorted(hits.values(), key=lambda h: (0 if h["state"]=="active" else 1, h["is_uplink"], h["priority_match"], h["mac_count"], h["hostname"], h["port"]))
    edge_hits = [h for h in all_sorted if not h["is_uplink"]]
    uplink_hits = [h for h in all_sorted if h["is_uplink"]]
    if not show_all and edge_hits:
        return {"results": edge_hits[:30], "hidden_uplink_count": len(uplink_hits)}
    return {"results": all_sorted[:30], "hidden_uplink_count": 0}

