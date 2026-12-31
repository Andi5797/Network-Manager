#!/usr/bin/env python3
"""Network Manager v3.2 — Modular Entrypoint, HTTP/1.1 Keep-Alive + Gzip Server & SPA Router."""
from datetime import datetime
import gzip, json, os, re, shutil, sqlite3, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from db import (
    APP_VERSION, DB_LOCK, FAST_STATE, HOST, INDEX_PATH, METRICS_DB_PATH,
    POLL_STATE, PORT, STATIC_DIR,
    cache_invalidate, get_conn, get_settings, init_db, init_metrics_db, now_str,
)
from snmp_core import (
    OID_IF_HC_IN_OCTETS, OID_IF_HC_OUT_OCTETS, OID_IF_HIGH_SPEED, OID_IF_OPER,
    V3_AUTH_PROTOS, V3_LEVELS, V3_PRIV_PROTOS,
    classify_state, clean_hostname, has_credentials, parse_int, snmp_get, validate_host_or_ip,
)
from pollers.scheduler import discover_device, run_poll, scheduler_loop
from metrics import (
    _parse_range_bounds, delete_device_metrics, fast_poll_cycle,
    get_metrics_db_status, metrics_scheduler_loop, query_device_series,
    query_port_series, query_sparklines, query_top_metrics, query_wan_summary,
    run_metrics_rollup_and_prune,
)
from features.search import apply_default_snmp_logic, build_temp_snmp_device, mask_device_row, search_network
from features.topology import get_topology_cached
from features.diagnostics import query_diagnostics_overview
from features.reports import generate_network_report
from features.dashboard import default_dashboard_layouts, query_dashboard_data
from features.alerts import (
    check_telegram_bot, clear_alert_history, evaluate_alerts,
    get_alert_config, mute_single_alert, query_alerts_overview,
    save_alert_config, send_test_telegram, set_maintenance_mute,
)
from features.ping_monitor import (
    delete_ping_target, import_devices_to_ping, ping_scheduler_loop,
    query_ping_overview, query_ping_series, run_ping_cycle, upsert_ping_target,
)
from features.toolbox import (
    query_toolbox_presets, tool_dns_lookup, tool_mac_lookup, tool_ping,
    tool_port_scan, tool_snmp_quick, tool_subnet_calc, tool_traceroute,
)


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


_STATIC_CACHE = {}
_STATIC_MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
}
SPA_PATH_RE = re.compile(
    r"^/(?:|index\.html|dashboard|topology|stats|diagnostics|reports|alerts|ping|toolbox|settings|devices/(?:sw|gw|ap|nas)/\d+)$"
)


def _read_static_cached(fpath):
    st = os.stat(fpath)
    key = (fpath, st.st_mtime_ns, st.st_size)
    hit = _STATIC_CACHE.get(fpath)
    if hit and hit[0] == key:
        return hit[1], hit[2], hit[3]
    with open(fpath, "rb") as f:
        raw = f.read()
    gz = gzip.compress(raw, compresslevel=6) if len(raw) >= 512 else None
    etag = f'W/"{st.st_mtime_ns:x}-{st.st_size:x}"'
    _STATIC_CACHE[fpath] = (key, raw, gz, etag)
    return raw, gz, etag


class SwitchManagerHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        return

    def address_string(self):
        return self.client_address[0]

    def _accepts_gzip(self):
        return "gzip" in (self.headers.get("Accept-Encoding") or "").lower()

    def _send_bytes(self, data, content_type, status=200, cache_control="no-store", etag=None, pre_gz=None):
        if etag and self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", cache_control)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        use_gz = self._accepts_gzip() and (pre_gz is not None or len(data) >= 1024)
        payload = (pre_gz if pre_gz is not None else gzip.compress(data, compresslevel=5)) if use_gz else data
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        if use_gz:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", cache_control)
        if etag:
            self.send_header("ETag", etag)
        self.end_headers()
        self.wfile.write(payload)

    def send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send_bytes(body, "application/json; charset=utf-8", status=status, cache_control="no-store")

    def send_csv(self, filename, csv_text):
        body = ("\ufeff" + csv_text).encode("utf-8")
        safe_fn = re.sub(r"[^A-Za-z0-9_.-]+", "_", filename)
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{safe_fn}"')
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(body)

    def read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(min(n, 1_000_000)).decode("utf-8")) if n > 0 else {}

    def do_GET(self):
        parsed = urlparse(self.path); path, qs = parsed.path, parse_qs(parsed.query)
        try:
            if path.startswith("/static/"):
                rel = os.path.normpath(path[len("/static/"):]).lstrip(os.sep)
                if rel.startswith("..") or os.path.isabs(rel):
                    return self.send_json({"error": "Forbidden"}, 403)
                fpath = os.path.join(STATIC_DIR, rel)
                if not os.path.isfile(fpath):
                    return self.send_json({"error": "Not found"}, 404)
                raw, gz, etag = _read_static_cached(fpath)
                ext = os.path.splitext(fpath)[1].lower()
                mime = _STATIC_MIME.get(ext, "application/octet-stream")
                self._send_bytes(raw, mime, status=200, cache_control="public, max-age=3600", etag=etag, pre_gz=gz)
                return

            if SPA_PATH_RE.match(path):
                raw, gz, etag = _read_static_cached(INDEX_PATH)
                self._send_bytes(raw, "text/html; charset=utf-8", status=200, cache_control="no-cache", etag=etag, pre_gz=gz)
                return

            if path == "/api/overview":
                conn = get_conn()
                try:
                    settings = get_settings(conn); y_days = int(settings.get("yellow_days") or 7)
                    _port_cnts = {}
                    for pr in conn.execute("SELECT device_id, oper_status, last_seen_up FROM ports WHERE is_physical=1").fetchall():
                        c_d = _port_cnts.setdefault(pr["device_id"], [0, 0, 0])
                        st_p = classify_state(pr["oper_status"], pr["last_seen_up"], y_days)
                        if st_p == "active": c_d[0] += 1
                        elif st_p == "recent": c_d[1] += 1
                        else: c_d[2] += 1
                    _arp_cnts = {r["gateway_id"]: r["cnt"] for r in conn.execute("SELECT gateway_id, COUNT(*) AS cnt FROM arp_table GROUP BY gateway_id").fetchall()}

                    def build_counts(did, cop, sfp):
                        a, r, u = _port_cnts.get(did, (0, 0, 0))
                        tot = a + r + u
                        if tot == 0: tot = u = cop + sfp
                        return {"active": a, "recent": r, "unused": u, "total": tot}

                    sws = []
                    for r in conn.execute("SELECT * FROM devices WHERE role='switch' AND enabled=1 ORDER BY location, sort_order, hostname").fetchall():
                        d = mask_device_row(r); d["counts"] = build_counts(d["id"], d["copper_count"], d["sfp_count"]); sws.append(d)
                    gws = []
                    for gr in conn.execute("SELECT * FROM devices WHERE role='gateway' AND enabled=1 ORDER BY location, sort_order, hostname").fetchall():
                        gd = mask_device_row(gr); gd["counts"] = build_counts(gd["id"], gd["copper_count"], gd["sfp_count"])
                        gd["arp_count"] = _arp_cnts.get(gd["id"], 0); gws.append(gd)
                    aps = []
                    for ar in conn.execute("SELECT * FROM devices WHERE role='ap' AND enabled=1 ORDER BY location, sort_order, hostname").fetchall():
                        ad = mask_device_row(ar); ad["counts"] = build_counts(ad["id"], ad["copper_count"], ad["sfp_count"]); aps.append(ad)
                    nas_list = []
                    for nr_d in conn.execute("SELECT * FROM devices WHERE role='nas' AND enabled=1 ORDER BY location, sort_order, hostname").fetchall():
                        nd = mask_device_row(nr_d); nd["counts"] = build_counts(nd["id"], nd["copper_count"], nd["sfp_count"]); nas_list.append(nd)
                    return self.send_json({"switches": sws, "gateways": gws, "aps": aps, "nas": nas_list, "poll_state": POLL_STATE, "fast_state": FAST_STATE, "yellow_days": y_days, "poll_interval_min": int(settings.get("poll_interval_min") or 5), "has_snmpwalk": bool(shutil.which("snmpwalk"))})
                finally: conn.close()

            m = re.match(r"^/api/switches/(\d+)$", path)
            if m:
                sw_id = int(m.group(1)); conn = get_conn()
                try:
                    y_days = int(get_settings(conn).get("yellow_days") or 7)
                    row = conn.execute("SELECT * FROM devices WHERE id=?", (sw_id,)).fetchone()
                    if not row: return self.send_json({"error": "Không tìm thấy thiết bị."}, 404)
                    sw = mask_device_row(row); nb_map, mac_map = {}, {}
                    for nr in conn.execute("SELECT * FROM neighbors WHERE device_id=?", (sw_id,)).fetchall(): nb_map.setdefault(nr["if_index"], []).append(dict(nr))
                    for mr in conn.execute("SELECT if_index, vlan, mac, ip FROM mac_entries WHERE device_id=? ORDER BY ip, mac", (sw_id,)).fetchall(): mac_map.setdefault(mr["if_index"], []).append(dict(mr))
                    ports_out = []
                    for pr in conn.execute("SELECT * FROM ports WHERE device_id=? ORDER BY if_index", (sw_id,)).fetchall():
                        p = dict(pr); p["state"] = classify_state(p["oper_status"], p["last_seen_up"], y_days)
                        try: p["last_devices"] = json.loads(p.get("last_devices_json") or "[]")
                        except ValueError: p["last_devices"] = []
                        p.pop("last_devices_json", None)
                        try: p["diag_items"] = json.loads(p.get("diag_json") or "[]")
                        except ValueError: p["diag_items"] = []
                        try: p["dom"] = json.loads(p["dom_json"]) if p.get("dom_json") else None
                        except ValueError: p["dom"] = None
                        p.pop("diag_json", None); p.pop("dom_json", None)
                        p["neighbors"] = nb_map.get(p["if_index"], []); p["macs"] = mac_map.get(p["if_index"], [])[:100]; ports_out.append(p)
                    return self.send_json({"switch": sw, "ports": ports_out, "yellow_days": y_days})
                finally: conn.close()

            mg = re.match(r"^/api/gateways/(\d+)$", path)
            if mg:
                gw_id = int(mg.group(1)); conn = get_conn()
                try:
                    y_days = int(get_settings(conn).get("yellow_days") or 7)
                    row = conn.execute("SELECT * FROM devices WHERE id=?", (gw_id,)).fetchone()
                    if not row: return self.send_json({"error": "Không tìm thấy Gateway."}, 404)
                    gw = mask_device_row(row)
                    ov_map = {r["if_index"]: r["parent_if_index"] for r in conn.execute("SELECT if_index, parent_if_index FROM port_parent_overrides WHERE device_id=?", (gw_id,)).fetchall()}
                    type_ov_map = {r["if_index"]: r["mode_override"] for r in conn.execute("SELECT if_index, mode_override FROM port_type_overrides WHERE device_id=?", (gw_id,)).fetchall()}
                    raw_ports = [dict(pr) for pr in conn.execute("SELECT * FROM ports WHERE device_id=? ORDER BY if_index", (gw_id,)).fetchall()]
                    name_by_idx = {p["if_index"]: p["name"] for p in raw_ports}
                    ports_out = []
                    for p in raw_ports:
                        p["state"] = classify_state(p["oper_status"], p["last_seen_up"], y_days)
                        p["auto_mode"] = p.get("mode") or ""
                        p["is_mode_override"] = p["if_index"] in type_ov_map
                        if p["if_index"] in type_ov_map and type_ov_map[p["if_index"]] in ("vlan", "tunnel"):
                            mo = type_ov_map[p["if_index"]]
                            p["mode"] = mo
                            p["media_type"] = "VLAN" if mo == "vlan" else "Tunnel"
                            p["vlan"] = "VLAN/Sub-If" if mo == "vlan" else "VPN Tunnel"
                            p["is_lag"] = 0
                            p["is_physical"] = 0
                        p["auto_parent_if_index"] = int(p.get("parent_if_index") or 0)
                        p["is_parent_override"] = p["if_index"] in ov_map
                        if p["if_index"] in ov_map:
                            ov_pid = int(ov_map[p["if_index"]] or 0)
                            p["parent_if_index"] = ov_pid if (ov_pid == 0 or ov_pid in name_by_idx) else 0
                            p["parent_if_name"] = name_by_idx.get(p["parent_if_index"], "")
                        p.pop("last_devices_json", None)
                        try: p["diag_items"] = json.loads(p.get("diag_json") or "[]")
                        except ValueError: p["diag_items"] = []
                        try: p["dom"] = json.loads(p["dom_json"]) if p.get("dom_json") else None
                        except ValueError: p["dom"] = None
                        p.pop("diag_json", None); p.pop("dom_json", None)
                        ports_out.append(p)

                    pmap = {p["if_index"]: p for p in ports_out}
                    for p in ports_out:
                        seen = {p["if_index"]}; cur = p.get("parent_if_index", 0)
                        while cur and cur in pmap:
                            if cur in seen:
                                p["parent_if_index"] = 0; p["parent_if_name"] = ""; break
                            seen.add(cur); cur = pmap[cur].get("parent_if_index", 0)

                    sw_devs = {r["id"]: r["hostname"] for r in conn.execute("SELECT id, hostname FROM devices WHERE role='switch'").fetchall()}
                    port_info = {(r["device_id"], r["if_index"]): (r["name"], r["is_uplink"]) for r in conn.execute("SELECT device_id, if_index, name, is_uplink FROM ports").fetchall()}
                    mac_loc = {}
                    for mr in conn.execute("SELECT device_id, if_index, vlan, mac FROM mac_entries").fetchall():
                        pi = port_info.get((mr["device_id"], mr["if_index"]))
                        if not pi: continue
                        cand = (pi[1], f"{sw_devs.get(mr['device_id'], '')} → {pi[0]}", mr["vlan"])
                        if mr["mac"] not in mac_loc or cand[0] < mac_loc[mr["mac"]][0]: mac_loc[mr["mac"]] = cand
                    arp_rows = []
                    for ar in conn.execute("SELECT ip, mac, if_index, if_name, updated_at FROM arp_table WHERE gateway_id=? ORDER BY ip", (gw_id,)).fetchall():
                        loc = mac_loc.get(ar["mac"])
                        arp_rows.append({"ip": ar["ip"], "mac": ar["mac"], "if_index": ar["if_index"], "if_name": ar["if_name"],
                                         "updated_at": ar["updated_at"], "switch_port": loc[1] if loc else "", "vlan": loc[2] if loc else 0})
                    return self.send_json({"gateway": gw, "ports": ports_out, "arp": arp_rows, "yellow_days": y_days})
                finally: conn.close()

            ma = re.match(r"^/api/aps/(\d+)$", path)
            if ma:
                ap_id = int(ma.group(1)); conn = get_conn()
                try:
                    y_days = int(get_settings(conn).get("yellow_days") or 7)
                    row = conn.execute("SELECT * FROM devices WHERE id=?", (ap_id,)).fetchone()
                    if not row: return self.send_json({"error": "Không tìm thấy Wi-Fi AP."}, 404)
                    raw_ap_json = row["ap_json"] or ""
                    ap = mask_device_row(row)
                    try: ap_info = json.loads(raw_ap_json) if raw_ap_json else {}
                    except ValueError: ap_info = {}
                    ports_out = []
                    for pr in conn.execute("SELECT * FROM ports WHERE device_id=? ORDER BY is_physical DESC, if_index", (ap_id,)).fetchall():
                        p = dict(pr); p["state"] = classify_state(p["oper_status"], p["last_seen_up"], y_days)
                        try: p["diag_items"] = json.loads(p.get("diag_json") or "[]")
                        except ValueError: p["diag_items"] = []
                        p.pop("diag_json", None); p.pop("dom_json", None); p.pop("last_devices_json", None)
                        ports_out.append(p)
                    uplink_sw = None
                    ap_hn_low = clean_hostname(ap["hostname"], ap["ip"]).lower()
                    ap_ip = ap["ip"].strip()
                    sw_devs = {r["id"]: dict(r) for r in conn.execute("SELECT id, hostname, ip, location FROM devices WHERE role='switch'").fetchall()}
                    for nr in conn.execute("SELECT * FROM neighbors").fetchall():
                        if nr["device_id"] not in sw_devs: continue
                        rn = clean_hostname(nr["remote_name"] or "", "").lower()
                        rip = (nr["remote_ip"] or "").strip()
                        if (rip and rip == ap_ip) or (rn and rn == ap_hn_low):
                            pr = conn.execute("SELECT if_index, name, speed_mbps, poe_status, vlan, oper_status FROM ports WHERE device_id=? AND if_index=?", (nr["device_id"], nr["if_index"])).fetchone()
                            if pr:
                                swd = sw_devs[nr["device_id"]]
                                uplink_sw = {"device_id": swd["id"], "hostname": swd["hostname"], "location": swd["location"],
                                             "if_index": pr["if_index"], "port_name": pr["name"], "speed_mbps": pr["speed_mbps"],
                                             "poe_status": pr["poe_status"], "vlan": pr["vlan"], "oper_status": pr["oper_status"], "via": nr["protocol"]}
                                break
                    if not uplink_sw:
                        mr = conn.execute("""SELECT m.device_id, m.if_index, p.name, p.speed_mbps, p.poe_status, p.vlan, p.oper_status, p.is_uplink
                                             FROM mac_entries m JOIN ports p ON p.device_id=m.device_id AND p.if_index=m.if_index
                                             WHERE m.ip=? ORDER BY p.is_uplink ASC LIMIT 1""", (ap_ip,)).fetchone()
                        if mr and mr["device_id"] in sw_devs:
                            swd = sw_devs[mr["device_id"]]
                            uplink_sw = {"device_id": swd["id"], "hostname": swd["hostname"], "location": swd["location"],
                                         "if_index": mr["if_index"], "port_name": mr["name"], "speed_mbps": mr["speed_mbps"],
                                         "poe_status": mr["poe_status"], "vlan": mr["vlan"], "oper_status": mr["oper_status"], "via": "MAC/ARP"}
                    return self.send_json({"ap": ap, "ap_info": ap_info, "ports": ports_out, "uplink_switch": uplink_sw, "yellow_days": y_days})
                finally:
                    conn.close()

            mn = re.match(r"^/api/nas/(\d+)$", path)
            if mn:
                nas_id = int(mn.group(1)); conn = get_conn()
                try:
                    y_days = int(get_settings(conn).get("yellow_days") or 7)
                    row = conn.execute("SELECT * FROM devices WHERE id=?", (nas_id,)).fetchone()
                    if not row: return self.send_json({"error": "Không tìm thấy NAS."}, 404)
                    raw_nas_json = row["nas_json"] or ""
                    nas = mask_device_row(row)
                    try: nas_info = json.loads(raw_nas_json) if raw_nas_json else {}
                    except ValueError: nas_info = {}
                    ports_out = []
                    nas_ips = {nas["ip"].strip()}
                    for pr in conn.execute("SELECT * FROM ports WHERE device_id=? ORDER BY is_lag DESC, is_physical DESC, if_index", (nas_id,)).fetchall():
                        p = dict(pr); p["state"] = classify_state(p["oper_status"], p["last_seen_up"], y_days)
                        for tok in (p.get("ip_addr") or "").split(","):
                            ip_p = tok.split("/", 1)[0].strip()
                            if ip_p: nas_ips.add(ip_p)
                        try: p["diag_items"] = json.loads(p.get("diag_json") or "[]")
                        except ValueError: p["diag_items"] = []
                        p.pop("diag_json", None); p.pop("dom_json", None); p.pop("last_devices_json", None)
                        ports_out.append(p)
                    uplink_switches = []
                    seen_up = set()
                    nas_hn_low = clean_hostname(nas["hostname"], nas["ip"]).lower()
                    sw_devs = {r["id"]: dict(r) for r in conn.execute("SELECT id, hostname, ip, location FROM devices WHERE role='switch'").fetchall()}
                    for nr in conn.execute("SELECT * FROM neighbors").fetchall():
                        if nr["device_id"] not in sw_devs: continue
                        rn = clean_hostname(nr["remote_name"] or "", "").lower()
                        rip = (nr["remote_ip"] or "").strip()
                        if (rip and rip in nas_ips) or (rn and rn == nas_hn_low):
                            key_u = (nr["device_id"], nr["if_index"])
                            if key_u in seen_up: continue
                            pr = conn.execute("SELECT if_index, name, speed_mbps, vlan, oper_status FROM ports WHERE device_id=? AND if_index=?", key_u).fetchone()
                            if pr:
                                seen_up.add(key_u)
                                swd = sw_devs[nr["device_id"]]
                                uplink_switches.append({"device_id": swd["id"], "hostname": swd["hostname"], "location": swd["location"],
                                                        "if_index": pr["if_index"], "port_name": pr["name"], "speed_mbps": pr["speed_mbps"],
                                                        "vlan": pr["vlan"], "oper_status": pr["oper_status"], "via": nr["protocol"]})
                    if not uplink_switches and nas_ips:
                        ph = ",".join("?" for _ in nas_ips)
                        for mr in conn.execute(f"""SELECT m.device_id, m.if_index, p.name, p.speed_mbps, p.vlan, p.oper_status, p.is_uplink
                                                  FROM mac_entries m JOIN ports p ON p.device_id=m.device_id AND p.if_index=m.if_index
                                                  WHERE m.ip IN ({ph}) AND p.is_uplink=0""", list(nas_ips)).fetchall():
                            key_u = (mr["device_id"], mr["if_index"])
                            if key_u in seen_up or mr["device_id"] not in sw_devs: continue
                            seen_up.add(key_u)
                            swd = sw_devs[mr["device_id"]]
                            uplink_switches.append({"device_id": swd["id"], "hostname": swd["hostname"], "location": swd["location"],
                                                    "if_index": mr["if_index"], "port_name": mr["name"], "speed_mbps": mr["speed_mbps"],
                                                    "vlan": mr["vlan"], "oper_status": mr["oper_status"], "via": "MAC/ARP"})
                    return self.send_json({"nas": nas, "nas_info": nas_info, "ports": ports_out, "uplink_switches": uplink_switches, "yellow_days": y_days})
                finally:
                    conn.close()

            if path == "/api/search":
                conn = get_conn()
                try: return self.send_json(search_network(conn, qs.get("q", [""])[0], show_all=qs.get("all", ["0"])[0] in ("1","true")))
                finally: conn.close()

            if path == "/api/topology":
                conn = get_conn()
                try: return self.send_json(get_topology_cached(conn))
                finally: conn.close()

            if path == "/api/metrics/status":
                return self.send_json(get_metrics_db_status())

            if path == "/api/metrics/sparklines":
                hrs = max(1, min(168, int(qs.get("hours", ["24"])[0] or 24)))
                dev_f = int(qs.get("device_id", ["0"])[0] or 0) or None
                return self.send_json({"hours": hrs, "sparklines": query_sparklines(hrs, device_id=dev_f)})

            if path == "/api/metrics/wan-summary":
                rng, ft, tt, _ = _parse_range_bounds(qs)
                return self.send_json(query_wan_summary(ft, tt, rng))

            if path == "/api/metrics/top":
                rng, ft, tt, _ = _parse_range_bounds(qs)
                kind = (qs.get("kind", ["port_gb"])[0] or "port_gb").strip()
                if kind not in ("port_gb", "port_peak", "cpu", "mem"): kind = "port_gb"
                lim = max(1, min(50, int(qs.get("limit", ["10"])[0] or 10)))
                return self.send_json(query_top_metrics(kind, ft, tt, lim, rng_label=rng))

            if path == "/api/metrics/compare":
                rng, ft, tt, _ = _parse_range_bounds(qs)
                raw_t = (qs.get("targets", [""])[0] or "").strip()
                pairs = []
                for tok in raw_t.split(","):
                    if ":" in tok:
                        a, b = tok.split(":", 1)
                        if a.strip().isdigit() and b.strip().isdigit():
                            pairs.append((int(a), int(b)))
                pairs = pairs[:6]
                conn = get_conn()
                try:
                    devs = {r["id"]: r["hostname"] for r in conn.execute("SELECT id, hostname FROM devices").fetchall()}
                    ports_l = {(r["device_id"], r["if_index"]): (r["name"], r["description"] or "", int(r["speed_mbps"] or 0)) for r in conn.execute("SELECT device_id, if_index, name, description, speed_mbps FROM ports").fetchall()}
                finally:
                    conn.close()
                series = []
                for did, ifx in pairs:
                    if (did, ifx) not in ports_l: continue
                    nm, ds, spd = ports_l[(did, ifx)]
                    qres = query_port_series(did, ifx, ft, tt, rng)
                    series.append({
                        "device_id": did, "if_index": ifx, "hostname": devs.get(did, str(did)),
                        "port_name": nm, "description": ds, "speed_mbps": spd,
                        "label": f"{devs.get(did, did)} · {nm}" + (f" ({ds})" if ds else ""),
                        "source": qres["source"], "summary": qres["summary"], "points": qres["points"],
                    })
                return self.send_json({"range": rng, "from_ts": ft, "to_ts": tt, "series": series})

            if path == "/api/metrics/all-ports":
                conn = get_conn()
                try:
                    rows = conn.execute(
                        """SELECT p.device_id, d.hostname, d.role, p.if_index, p.name, p.description, p.media_type, p.speed_mbps, p.is_lag, p.oper_status
                           FROM ports p JOIN devices d ON d.id = p.device_id
                           WHERE d.enabled = 1
                           ORDER BY d.role, d.hostname, p.is_lag DESC, p.if_index"""
                    ).fetchall()
                    return self.send_json({"ports": [dict(r) for r in rows]})
                finally:
                    conn.close()

            mm_dev = re.match(r"^/api/metrics/device/(\d+)$", path)
            if mm_dev:
                did = int(mm_dev.group(1)); rng, ft, tt, _ = _parse_range_bounds(qs)
                conn = get_conn()
                try: row = conn.execute("SELECT id, hostname, ip, role, model, location FROM devices WHERE id=?", (did,)).fetchone()
                finally: conn.close()
                if not row: return self.send_json({"error": "Không tìm thấy thiết bị."}, 404)
                res = query_device_series(did, ft, tt, rng); res["device"] = dict(row)
                return self.send_json(res)

            mm_port = re.match(r"^/api/metrics/port/(\d+)/(\d+)$", path)
            if mm_port:
                did, ifx = int(mm_port.group(1)), int(mm_port.group(2)); rng, ft, tt, _ = _parse_range_bounds(qs)
                conn = get_conn()
                try:
                    drow = conn.execute("SELECT id, hostname, ip, role FROM devices WHERE id=?", (did,)).fetchone()
                    prow = conn.execute("SELECT if_index, name, description, speed_mbps, media_type, oper_status, member_ports, is_lag FROM ports WHERE device_id=? AND if_index=?", (did, ifx)).fetchone()
                finally: conn.close()
                if not drow or not prow: return self.send_json({"error": "Không tìm thấy cổng."}, 404)
                res = query_port_series(did, ifx, ft, tt, rng); res["device"] = dict(drow); res["port"] = dict(prow)
                return self.send_json(res)

            if path == "/api/metrics/export":
                rng, ft, tt, _ = _parse_range_bounds(qs)
                typ = (qs.get("type", ["port"])[0] or "port").strip()
                did = int(qs.get("id", ["0"])[0] or 0); ifx = int(qs.get("if_index", ["0"])[0] or 0)
                if typ == "device" and did > 0:
                    data = query_device_series(did, ft, tt, rng)
                    csv_lines = ["timestamp,iso_time,cpu_avg,cpu_max,mem_avg,mem_max,temp_max,sess_avg,sess_max,poll_ok"]
                    for p in data["points"]:
                        iso = datetime.fromtimestamp(p["ts"]).strftime("%Y-%m-%d %H:%M:%S")
                        csv_lines.append(f"{p['ts']},{iso},{p['cpu_avg'] if p['cpu_avg'] is not None else ''},{p['cpu_max'] if p['cpu_max'] is not None else ''},{p['mem_avg'] if p['mem_avg'] is not None else ''},{p['mem_max'] if p['mem_max'] is not None else ''},{p['temp_max'] if p['temp_max'] is not None else ''},{p['sess_avg'] if p['sess_avg'] is not None else ''},{p['sess_max'] if p['sess_max'] is not None else ''},{p['ok']}")
                    return self.send_csv(f"device_{did}_{rng}.csv", "\n".join(csv_lines))
                if did > 0 and ifx > 0:
                    data = query_port_series(did, ifx, ft, tt, rng)
                    csv_lines = ["timestamp,iso_time,in_bps_avg,in_bps_max,out_bps_avg,out_bps_max,in_bytes,out_bytes,oper_status,speed_mbps"]
                    for p in data["points"]:
                        iso = datetime.fromtimestamp(p["ts"]).strftime("%Y-%m-%d %H:%M:%S")
                        csv_lines.append(f"{p['ts']},{iso},{p['in_avg'] if p['in_avg'] is not None else ''},{p['in_max'] if p['in_max'] is not None else ''},{p['out_avg'] if p['out_avg'] is not None else ''},{p['out_max'] if p['out_max'] is not None else ''},{p['in_bytes']},{p['out_bytes']},{p['oper']},{p['speed']}")
                    return self.send_csv(f"port_{did}_{ifx}_{rng}.csv", "\n".join(csv_lines))
                return self.send_json({"error": "Thiếu tham số export."}, 400)

            mlive = re.match(r"^/api/live/port/(\d+)/(\d+)$", path)
            if mlive:
                did, ifx = int(mlive.group(1)), int(mlive.group(2))
                conn = get_conn()
                try: row = conn.execute("SELECT * FROM devices WHERE id=?", (did,)).fetchone()
                finally: conn.close()
                if not row: return self.send_json({"error": "Không tìm thấy thiết bị."}, 404)
                dev = dict(row)
                if not has_credentials(dev): return self.send_json({"error": "Chưa cấu hình SNMP."}, 400)
                oids = [f"{OID_IF_HC_IN_OCTETS}.{ifx}", f"{OID_IF_HC_OUT_OCTETS}.{ifx}", f"{OID_IF_OPER}.{ifx}", f"{OID_IF_HIGH_SPEED}.{ifx}"]
                res_map = {o: v for o, _, v in snmp_get(dev, oids, timeout=2, retries=0, raise_on_error=False)}
                if not res_map: return self.send_json({"error": "Không nhận được phản hồi SNMP Live."}, 504)
                return self.send_json({
                    "device_id": did, "if_index": ifx, "ts": round(time.time(), 3),
                    "in_octets": parse_int(res_map.get(oids[0]), -1), "out_octets": parse_int(res_map.get(oids[1]), -1),
                    "oper_status": parse_int(res_map.get(oids[2]), 2), "speed_mbps": parse_int(res_map.get(oids[3]), 0),
                })

            if path == "/api/diagnostics":
                loc_f = (qs.get("location", [""])[0] or "").strip()
                return self.send_json(query_diagnostics_overview(loc_f))

            if path == "/api/dashboard/layouts":
                conn = get_conn()
                try:
                    rows = conn.execute("SELECT id, name, is_default, config_json, updated_at FROM dashboard_layouts ORDER BY is_default DESC, id").fetchall()
                    out = []
                    for r in rows:
                        try: cfg_o = json.loads(r["config_json"])
                        except ValueError: cfg_o = {}
                        out.append({"id": r["id"], "name": r["name"], "is_default": int(r["is_default"] or 0), "config": cfg_o, "updated_at": r["updated_at"]})
                    return self.send_json({"layouts": out})
                finally:
                    conn.close()

            if path == "/api/dashboard/data":
                rng, ft, tt, _ = _parse_range_bounds(qs)
                pinned = (qs.get("pinned", [""])[0] or "").strip()
                return self.send_json(query_dashboard_data(rng, ft, tt, pinned_str=pinned))

            if path == "/api/reports/templates":
                conn = get_conn()
                try:
                    rows = conn.execute("SELECT id, name, is_default, config_json, updated_at FROM report_templates ORDER BY is_default DESC, id").fetchall()
                    tpls = []
                    for r in rows:
                        try: cfg_o = json.loads(r["config_json"])
                        except ValueError: cfg_o = {}
                        tpls.append({"id": r["id"], "name": r["name"], "is_default": int(r["is_default"] or 0), "config": cfg_o, "updated_at": r["updated_at"]})
                    return self.send_json({"templates": tpls})
                finally:
                    conn.close()

            if path == "/api/alerts":
                return self.send_json(query_alerts_overview())
            if path == "/api/ping/overview":
                return self.send_json(query_ping_overview())
            mping_s = re.match(r"^/api/ping/series/(\d+)$", path)
            if mping_s:
                rng, ft, tt, _ = _parse_range_bounds(qs)
                return self.send_json(query_ping_series(int(mping_s.group(1)), ft, tt, rng))
            if path == "/api/toolbox/presets":
                return self.send_json(query_toolbox_presets())
            if path == "/api/settings":
                conn = get_conn()
                try:
                    st = get_settings(conn)
                    return self.send_json({
                        "settings": {"poll_interval_min": int(st.get("poll_interval_min") or 5), "yellow_days": int(st.get("yellow_days") or 7),
                                     "snmp_timeout": int(st.get("snmp_timeout") or 3), "snmp_retries": int(st.get("snmp_retries") or 1),
                                     "default_snmp_version": st.get("default_snmp_version") or "2c", "has_default_community": bool((st.get("default_snmp_community") or "").strip())},
                        "devices": [mask_device_row(r) for r in conn.execute("SELECT * FROM devices ORDER BY role, location, sort_order, id").fetchall()],
                        "logs": [dict(r) for r in conn.execute("SELECT * FROM poll_logs ORDER BY id DESC LIMIT 12").fetchall()],
                        "arp_count": conn.execute("SELECT COUNT(*) FROM arp_table").fetchone()[0],
                        "poll_state": POLL_STATE, "metrics_status": get_metrics_db_status(), "has_snmpwalk": bool(shutil.which("snmpwalk")),
                    })
                finally: conn.close()
            return self.send_json({"error": "Not found"}, 404)
        except Exception as e: return self.send_json({"error": str(e)}, 500)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            body = self.read_json()

            mp = re.match(r"^/api/gateways/(\d+)/set-parent$", path)
            if mp:
                gw_id = int(mp.group(1)); if_idx = int(body.get("if_index") or 0); parent_idx = body.get("parent_if_index")
                if if_idx <= 0: return self.send_json({"error": "if_index không hợp lệ."}, 400)
                with DB_LOCK:
                    conn = get_conn()
                    try:
                        if parent_idx is None or str(parent_idx) == "auto":
                            conn.execute("DELETE FROM port_parent_overrides WHERE device_id=? AND if_index=?", (gw_id, if_idx))
                            msg = "Đã trả về chế độ tự động nhận diện từ SNMP."
                        else:
                            p_int = int(parent_idx)
                            if p_int == if_idx: return self.send_json({"error": "Không thể gắn interface làm cha của chính nó."}, 400)
                            conn.execute("INSERT OR REPLACE INTO port_parent_overrides (device_id, if_index, parent_if_index) VALUES (?,?,?)", (gw_id, if_idx, p_int))
                            msg = "Đã lưu liên kết cha–con."
                        conn.commit()
                    finally: conn.close()
                return self.send_json({"ok": True, "message": msg})

            mt = re.match(r"^/api/gateways/(\d+)/set-type$", path)
            if mt:
                gw_id = int(mt.group(1)); if_idx = int(body.get("if_index") or 0)
                mode_val = str(body.get("mode") or "auto").strip().lower()
                if if_idx <= 0: return self.send_json({"error": "if_index không hợp lệ."}, 400)
                if mode_val not in ("auto", "vlan", "tunnel"):
                    return self.send_json({"error": "Loại interface không hợp lệ (auto | vlan | tunnel)."}, 400)
                with DB_LOCK:
                    conn = get_conn()
                    try:
                        if mode_val == "auto":
                            conn.execute("DELETE FROM port_type_overrides WHERE device_id=? AND if_index=?", (gw_id, if_idx))
                            msg = "Đã trả loại interface về chế độ tự động."
                        else:
                            conn.execute("INSERT OR REPLACE INTO port_type_overrides (device_id, if_index, mode_override) VALUES (?,?,?)", (gw_id, if_idx, mode_val))
                            msg = f"Đã đổi loại interface sang {'VLAN' if mode_val == 'vlan' else 'Tunnel'}."
                        conn.commit()
                    finally: conn.close()
                return self.send_json({"ok": True, "message": msg})

            if path == "/api/settings/global":
                pairs = [("poll_interval_min", str(max(1, min(1440, int(body.get("poll_interval_min") or 5))))),
                         ("yellow_days", str(max(0, min(365, int(body.get("yellow_days") if body.get("yellow_days") not in (None, "") else 7))))),
                         ("snmp_timeout", str(max(1, min(15, int(body.get("snmp_timeout") or 3))))),
                         ("snmp_retries", str(max(0, min(5, int(body.get("snmp_retries") if body.get("snmp_retries") not in (None, "") else 1))))),
                         ("default_snmp_version", "3" if body.get("default_snmp_version") == "3" else "2c")]
                if body.get("default_snmp_community") is not None and str(body["default_snmp_community"]).strip():
                    pairs.append(("default_snmp_community", str(body["default_snmp_community"]).strip()))
                with DB_LOCK:
                    conn = get_conn(); conn.executemany("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)", pairs); conn.commit(); conn.close()
                cache_invalidate(); return self.send_json({"ok": True, "message": "Đã lưu cấu hình chung."})

            if path == "/api/settings/apply-default-snmp":
                with DB_LOCK:
                    conn = get_conn()
                    try: return self.send_json(apply_default_snmp_logic(conn, body))
                    finally: conn.close()

            if path in ("/api/settings/discover-snmp", "/api/settings/test-snmp"):
                conn = get_conn(); st = get_settings(conn)
                timeout, retries, def_comm = int(st.get("snmp_timeout") or 3), int(st.get("snmp_retries") or 1), (st.get("default_snmp_community") or "").strip()
                saved = None
                if body.get("device_id"):
                    r = conn.execute("SELECT * FROM devices WHERE id=?", (int(body["device_id"]),)).fetchone()
                    if not r: conn.close(); return self.send_json({"error": "Không tìm thấy thiết bị."}, 404)
                    saved = dict(r)
                conn.close()
                tdev = build_temp_snmp_device(body, saved=saved, default_community=def_comm)
                if not tdev.get("ip"): return self.send_json({"error": "Vui lòng nhập IP."}, 400)
                if not has_credentials(tdev): return self.send_json({"error": "Chưa có SNMP Community / SNMPv3."}, 400)
                info = discover_device(tdev, timeout=timeout, retries=retries)
                if saved and not int(saved.get("auto_override") or 0):
                    with DB_LOCK:
                        conn = get_conn()
                        conn.execute("UPDATE devices SET hostname=?, role=?, model=?, serial_num=?, snmp_type=?, copper_count=?, sfp_count=?, ios_vlans=?, location=?, sys_descr=?, sys_uptime=?, last_poll_at=?, last_poll_status='ok', last_poll_error='' WHERE id=?",
                                     (info["hostname"], info["role"], info["model"], info["serial_num"], info["snmp_type"], info["copper_count"], info["sfp_count"], info["ios_vlans"], saved.get("location") or info["sys_location"], info["sys_descr"], info["sys_uptime"], now_str(), saved["id"]))
                        conn.commit(); conn.close()
                return self.send_json({"ok": True, "discovered": info, "latency_ms": info["latency_ms"], "sys_name": info["sys_name"], "sys_uptime": info["sys_uptime"]})

            if path == "/api/devices":
                ip, location = validate_host_or_ip(body.get("ip")), (body.get("location") or "").strip()
                auto_ov, ver = (1 if body.get("auto_override") else 0), ("3" if body.get("snmp_version") == "3" else "2c")
                enabled, sort_order = (1 if body.get("enabled", True) else 0), int(body.get("sort_order") or 100)
                v3_lvl = body.get("snmp_v3_level") if body.get("snmp_v3_level") in V3_LEVELS else "authPriv"
                v3_ap = body.get("snmp_v3_auth_proto") if body.get("snmp_v3_auth_proto") in V3_AUTH_PROTOS else "SHA"
                v3_pp = body.get("snmp_v3_priv_proto") if body.get("snmp_v3_priv_proto") in V3_PRIV_PROTOS else "AES"
                conn = get_conn(); st = get_settings(conn); conn.close()
                comm = (body.get("snmp_community") or "").strip() or (st.get("default_snmp_community") or "").strip() if ver == "2c" else ""
                timeout, retries = min(4, int(st.get("snmp_timeout") or 3)), min(1, int(st.get("snmp_retries") or 1))
                req_role = body.get("role") if body.get("role") in ("switch", "gateway", "ap", "nas") else "switch"
                req_stype = body.get("snmp_type") if body.get("snmp_type") in ("qbridge", "cisco_ios", "unifi", "synology") else ("unifi" if req_role == "ap" else ("synology" if req_role == "nas" else "qbridge"))
                hostname, role, model, serial, snmp_type = (body.get("hostname") or "").strip() or ip, req_role, (body.get("model") or "").strip(), "", req_stype
                copper, sfp, ios_vlans = max(0, min(96, int(body.get("copper_count") or 0))), max(0, min(48, int(body.get("sfp_count") or 0))), (body.get("ios_vlans") or "").strip()
                sys_descr = sys_uptime = last_at = last_err = warn = ""; last_st = "pending"
                tmp = {"ip": ip, "snmp_version": ver, "snmp_community": comm, "snmp_v3_user": (body.get("snmp_v3_user") or "").strip(), "snmp_v3_level": v3_lvl, "snmp_v3_auth_proto": v3_ap, "snmp_v3_auth_pass": body.get("snmp_v3_auth_pass") or "", "snmp_v3_priv_proto": v3_pp, "snmp_v3_priv_pass": body.get("snmp_v3_priv_pass") or ""}
                if not auto_ov and has_credentials(tmp):
                    try:
                        info = discover_device(tmp, timeout=timeout, retries=retries)
                        hostname, role, model, serial, snmp_type, copper, sfp, ios_vlans, sys_descr, sys_uptime = info["hostname"], info["role"], info["model"], info["serial_num"], info["snmp_type"], info["copper_count"], info["sfp_count"], info["ios_vlans"], info["sys_descr"], info["sys_uptime"]
                        if not location and info["sys_location"]: location = info["sys_location"]
                        last_at, last_st = now_str(), "ok"
                    except Exception as e: last_at, last_st, last_err, warn = now_str(), "error", str(e)[:300], f"Đã lưu IP, nhưng chưa dò được SNMP: {e}"
                elif not has_credentials(tmp): last_st, last_err, warn = "error", "Chưa cấu hình SNMP", "Đã lưu thiết bị (chưa có SNMP để tự nhận diện)."
                with DB_LOCK:
                    conn = get_conn()
                    try:
                        cur = conn.execute(
                            """INSERT INTO devices (hostname, ip, role, location, model, serial_num, snmp_type, snmp_version, snmp_community, snmp_v3_user, snmp_v3_level, snmp_v3_auth_proto, snmp_v3_auth_pass, snmp_v3_priv_proto, snmp_v3_priv_pass, ios_vlans, copper_count, sfp_count, enabled, sort_order, auto_override, sys_descr, sys_uptime, last_poll_at, last_poll_status, last_poll_error) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (hostname, ip, role, location, model, serial, snmp_type, ver, comm, tmp["snmp_v3_user"], v3_lvl, v3_ap, tmp["snmp_v3_auth_pass"], v3_pp, tmp["snmp_v3_priv_pass"], ios_vlans, copper, sfp, enabled, sort_order, auto_ov, sys_descr, sys_uptime, last_at, last_st, last_err))
                        conn.commit(); new_id = cur.lastrowid
                    except sqlite3.IntegrityError: return self.send_json({"error": f"IP {ip} đã tồn tại trong danh sách."}, 400)
                    finally: conn.close()
                if last_st == "ok" and enabled and not POLL_STATE["running"]: threading.Thread(target=run_poll, args=(new_id,), daemon=True).start()
                return self.send_json({"ok": True, "id": new_id, "role": role, "message": (f"Đã thêm & tự nhận diện: {hostname} ({model or role}, {copper}+{sfp} cổng)." if last_st=="ok" else (warn or "Đã thêm thiết bị.")), "warning": warn})

            if path == "/api/topology/layout":
                items = body.get("positions") or []
                ts = now_str()
                with DB_LOCK:
                    conn = get_conn()
                    try:
                        for it in items:
                            nk = str(it.get("node_key") or "").strip()
                            if not nk or len(nk) > 80:
                                continue
                            x, y = float(it.get("x") or 0), float(it.get("y") or 0)
                            z = str(it.get("zone") or "").strip()[:60]
                            conn.execute(
                                "INSERT OR REPLACE INTO topo_positions (node_key, x, y, zone, updated_at) VALUES (?,?,?,?,?)",
                                (nk, round(x, 1), round(y, 1), z, ts),
                            )
                        conn.commit()
                    finally:
                        conn.close()
                cache_invalidate(); return self.send_json({"ok": True, "saved": len(items)})

            if path == "/api/topology/reset-layout":
                with DB_LOCK:
                    conn = get_conn()
                    try:
                        conn.execute("DELETE FROM topo_positions")
                        conn.commit()
                    finally:
                        conn.close()
                cache_invalidate(); return self.send_json({"ok": True, "message": "Đã đặt lại bố cục tự động."})

            if path == "/api/topology/links":
                sk = str(body.get("src_key") or "").strip()
                dk = str(body.get("dst_key") or "").strip()
                if not sk or not dk or sk == dk:
                    return self.send_json({"error": "Thiết bị nguồn và đích phải khác nhau."}, 400)
                sif = int(body.get("src_if_index") or 0)
                dif = int(body.get("dst_if_index") or 0)
                spn = str(body.get("src_port_name") or "").strip()[:60]
                dpn = str(body.get("dst_port_name") or "").strip()[:60]
                lbl = str(body.get("label") or "").strip()[:80]
                spd = max(0, int(body.get("speed_mbps") or 0))
                with DB_LOCK:
                    conn = get_conn()
                    try:
                        cur = conn.execute(
                            "INSERT INTO topo_manual_links (src_key, src_if_index, src_port_name, dst_key, dst_if_index, dst_port_name, label, speed_mbps, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                            (sk, sif, spn, dk, dif, dpn, lbl, spd, now_str()),
                        )
                        conn.commit()
                        lid = cur.lastrowid
                    finally:
                        conn.close()
                cache_invalidate(); return self.send_json({"ok": True, "id": lid, "message": "Đã thêm liên kết thủ công."})

            if path == "/api/topology/hide-link":
                lk = str(body.get("link_key") or "").strip()
                if not lk:
                    return self.send_json({"error": "Thiếu link_key."}, 400)
                hid = bool(body.get("hidden", True))
                with DB_LOCK:
                    conn = get_conn()
                    try:
                        if hid:
                            conn.execute("INSERT OR REPLACE INTO topo_hidden_links (link_key, hidden_at) VALUES (?,?)", (lk, now_str()))
                        else:
                            conn.execute("DELETE FROM topo_hidden_links WHERE link_key=?", (lk,))
                        conn.commit()
                    finally:
                        conn.close()
                cache_invalidate(); return self.send_json({"ok": True, "hidden": hid})

            if path == "/api/topology/unhide-all":
                with DB_LOCK:
                    conn = get_conn()
                    try:
                        conn.execute("DELETE FROM topo_hidden_links")
                        conn.execute("UPDATE topo_wan_meta SET hidden=0")
                        conn.commit()
                    finally:
                        conn.close()
                cache_invalidate(); return self.send_json({"ok": True, "message": "Đã hiện lại toàn bộ liên kết đã ẩn."})

            if path == "/api/topology/wan-meta":
                wk = str(body.get("wan_key") or "").strip()
                if not wk.startswith("wan_"):
                    return self.send_json({"error": "wan_key không hợp lệ."}, 400)
                cname = str(body.get("cloud_name") or "").strip()[:60]
                gip = str(body.get("gateway_ip") or "").strip()[:60]
                hid = 1 if body.get("hidden") else 0
                with DB_LOCK:
                    conn = get_conn()
                    try:
                        conn.execute(
                            "INSERT OR REPLACE INTO topo_wan_meta (wan_key, cloud_name, gateway_ip, hidden) VALUES (?,?,?,?)",
                            (wk, cname, gip, hid),
                        )
                        if not hid:
                            wm_m = re.match(r"^wan_(\d+)_(\d+)$", wk)
                            if wm_m:
                                conn.execute("DELETE FROM topo_hidden_links WHERE link_key=?", (f"wan:{wm_m.group(1)}:{wm_m.group(2)}",))
                        conn.commit()
                    finally:
                        conn.close()
                cache_invalidate(); return self.send_json({"ok": True, "message": "Đã lưu thông tin WAN Cloud."})

            if path == "/api/metrics/settings":
                pairs = [
                    ("metrics_enabled", "1" if body.get("metrics_enabled", True) else "0"),
                    ("metrics_interval_sec", str(max(30, min(900, int(body.get("metrics_interval_sec") or 60))))),
                    ("metrics_raw_days", str(max(1, min(90, int(body.get("metrics_raw_days") or 7))))),
                    ("metrics_5m_days", str(max(7, min(365, int(body.get("metrics_5m_days") or 30))))),
                    ("metrics_1h_days", str(max(30, min(1095, int(body.get("metrics_1h_days") or 365))))),
                    ("metrics_1d_days", str(max(30, min(1825, int(body.get("metrics_1d_days") or 365))))),
                ]
                with DB_LOCK:
                    conn = get_conn(); conn.executemany("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)", pairs); conn.commit(); conn.close()
                return self.send_json({"ok": True, "message": "Đã lưu cấu hình lịch sử Metrics & Fast Poller.", "metrics_status": get_metrics_db_status()})

            if path == "/api/metrics/maintenance":
                mres = run_metrics_rollup_and_prune(force=bool(body.get("force", False)))
                mres["metrics_status"] = get_metrics_db_status()
                mres["message"] = f"Đã hoàn tất rollup & dọn dữ liệu cũ ({FAST_STATE['last_prune_summary']})."
                return self.send_json(mres)

            if path == "/api/metrics/wan-toggle":
                wk = str(body.get("wan_key") or "").strip()
                wm_m = re.match(r"^wan_(\d+)_(\d+)$", wk)
                if not wm_m:
                    return self.send_json({"error": "wan_key không hợp lệ."}, 400)
                hid = 1 if body.get("hidden") else 0
                lkey = f"wan:{wm_m.group(1)}:{wm_m.group(2)}"
                with DB_LOCK:
                    conn = get_conn()
                    try:
                        cur = conn.execute("SELECT cloud_name, gateway_ip FROM topo_wan_meta WHERE wan_key=?", (wk,)).fetchone()
                        cname = str(body["cloud_name"]).strip()[:60] if "cloud_name" in body and body["cloud_name"] is not None else ((cur["cloud_name"] or "") if cur else "")
                        gip = str(body["gateway_ip"]).strip()[:60] if "gateway_ip" in body and body["gateway_ip"] is not None else ((cur["gateway_ip"] or "") if cur else "")
                        conn.execute(
                            "INSERT OR REPLACE INTO topo_wan_meta (wan_key, cloud_name, gateway_ip, hidden) VALUES (?,?,?,?)",
                            (wk, cname, gip, hid),
                        )
                        if not hid:
                            conn.execute("DELETE FROM topo_hidden_links WHERE link_key=?", (lkey,))
                        conn.commit()
                    finally:
                        conn.close()
                msg = "Đã bỏ cổng khỏi tổng hợp WAN (và ẩn trên Sơ đồ mạng)." if hid else "Đã bật lại cổng trong tổng hợp WAN."
                cache_invalidate(); return self.send_json({"ok": True, "wan_key": wk, "hidden": bool(hid), "message": msg})

            if path == "/api/metrics/poll-now":
                if FAST_STATE["running"]:
                    return self.send_json({"ok": False, "message": "Fast Poller đang chạy, vui lòng chờ vài giây."}, 409)
                threading.Thread(target=fast_poll_cycle, daemon=True).start()
                return self.send_json({"ok": True, "message": "Đã kích hoạt 1 lượt Fast Poll (metrics 60s)."})

            if path == "/api/dashboard/layouts":
                lname = str(body.get("name") or "").strip()[:80]
                if not lname:
                    return self.send_json({"error": "Vui lòng nhập tên Dashboard."}, 400)
                cfg_obj = body.get("config") or {}
                is_def = 1 if body.get("is_default") else 0
                lid = int(body.get("id") or 0)
                with DB_LOCK:
                    conn = get_conn()
                    try:
                        if is_def:
                            conn.execute("UPDATE dashboard_layouts SET is_default=0")
                        if lid > 0:
                            conn.execute("UPDATE dashboard_layouts SET name=?, is_default=?, config_json=?, updated_at=? WHERE id=?",
                                         (lname, is_def, json.dumps(cfg_obj, ensure_ascii=False), now_str(), lid))
                            saved_id = lid
                        else:
                            cur = conn.execute("INSERT INTO dashboard_layouts (name, is_default, config_json, updated_at) VALUES (?,?,?,?)",
                                               (lname, is_def, json.dumps(cfg_obj, ensure_ascii=False), now_str()))
                            saved_id = cur.lastrowid
                        conn.commit()
                    finally:
                        conn.close()
                return self.send_json({"ok": True, "id": saved_id, "message": f"Đã lưu Dashboard '{lname}'."})

            if path == "/api/dashboard/reset":
                lid = int(body.get("id") or 0)
                def_name, _, def_cfg = default_dashboard_layouts()[0]
                with DB_LOCK:
                    conn = get_conn()
                    try:
                        if lid > 0:
                            conn.execute("UPDATE dashboard_layouts SET config_json=?, updated_at=? WHERE id=?",
                                         (json.dumps(def_cfg, ensure_ascii=False), now_str(), lid))
                        else:
                            conn.execute("DELETE FROM dashboard_layouts")
                            _d_ts = now_str()
                            conn.executemany(
                                "INSERT INTO dashboard_layouts (name, is_default, config_json, updated_at) VALUES (?,?,?,?)",
                                [(nm, is_d, json.dumps(c, ensure_ascii=False), _d_ts) for nm, is_d, c in default_dashboard_layouts()],
                            )
                        conn.commit()
                    finally:
                        conn.close()
                return self.send_json({"ok": True, "config": def_cfg, "message": "Đã khôi phục bố cục Dashboard mặc định."})

            if path == "/api/reports/generate":
                return self.send_json(generate_network_report(body))

            if path == "/api/reports/templates":
                tname = str(body.get("name") or "").strip()[:80]
                if not tname:
                    return self.send_json({"error": "Vui lòng nhập tên mẫu báo cáo."}, 400)
                cfg_obj = body.get("config") or {}
                is_def = 1 if body.get("is_default") else 0
                tid = int(body.get("id") or 0)
                with DB_LOCK:
                    conn = get_conn()
                    try:
                        if is_def: conn.execute("UPDATE report_templates SET is_default=0")
                        if tid > 0:
                            conn.execute("UPDATE report_templates SET name=?, is_default=?, config_json=?, updated_at=? WHERE id=?",
                                         (tname, is_def, json.dumps(cfg_obj, ensure_ascii=False), now_str(), tid))
                            saved_id = tid
                        else:
                            cur = conn.execute("INSERT INTO report_templates (name, is_default, config_json, updated_at) VALUES (?,?,?,?)",
                                               (tname, is_def, json.dumps(cfg_obj, ensure_ascii=False), now_str()))
                            saved_id = cur.lastrowid
                        conn.commit()
                    finally:
                        conn.close()
                return self.send_json({"ok": True, "id": saved_id, "message": f"Đã lưu mẫu báo cáo '{tname}'."})

            if path == "/api/alerts/config":
                return self.send_json({"ok": True, "config": save_alert_config(body), "message": "Đã lưu cấu hình cảnh báo & Telegram."})
            if path == "/api/alerts/check-bot":
                return self.send_json(check_telegram_bot(body.get("tg_bot_token") or ""))
            if path == "/api/alerts/test":
                return self.send_json(send_test_telegram(body))
            if path == "/api/alerts/evaluate":
                return self.send_json(evaluate_alerts(scope="all"))
            if path == "/api/alerts/mute-global":
                return self.send_json(set_maintenance_mute(body.get("minutes") or 0))
            if path == "/api/alerts/mute-item":
                return self.send_json(mute_single_alert(body.get("alert_key"), body.get("minutes") or 0))
            if path == "/api/alerts/clear-history":
                return self.send_json(clear_alert_history())
            if path == "/api/ping/targets":
                res = upsert_ping_target(body, target_id=None)
                if res.get("ok") and res.get("id"):
                    threading.Thread(target=run_ping_cycle, kwargs={"target_id": res["id"]}, daemon=True).start()
                return self.send_json(res)
            if path == "/api/ping/run":
                tid = int(body["target_id"]) if body.get("target_id") else None
                threading.Thread(target=run_ping_cycle, kwargs={"force_all": tid is None, "target_id": tid}, daemon=True).start()
                return self.send_json({"ok": True, "message": "Đã kích hoạt kiểm tra Ping Monitor."})
            if path == "/api/ping/import-devices":
                res = import_devices_to_ping(body.get("device_ids") or [])
                if res.get("added", 0) > 0:
                    threading.Thread(target=run_ping_cycle, kwargs={"force_all": True}, daemon=True).start()
                return self.send_json(res)
            if path == "/api/toolbox/ping":
                return self.send_json(tool_ping(body.get("host"), body.get("count", 4), body.get("size", 56)))
            if path == "/api/toolbox/traceroute":
                return self.send_json(tool_traceroute(body.get("host"), body.get("max_hops", 20)))
            if path == "/api/toolbox/dns":
                return self.send_json(tool_dns_lookup(body.get("query"), body.get("qtype", "A"), body.get("server", "")))
            if path == "/api/toolbox/portscan":
                return self.send_json(tool_port_scan(body.get("host"), body.get("ports", "22,80,443,445,3389,8091"), body.get("timeout", 1.5)))
            if path == "/api/toolbox/subnet":
                return self.send_json(tool_subnet_calc(body.get("cidr"), body.get("split_prefix")))
            if path == "/api/toolbox/mac":
                return self.send_json(tool_mac_lookup(body.get("mac")))
            if path == "/api/toolbox/snmp":
                return self.send_json(tool_snmp_quick(body.get("ip"), body.get("community"), body.get("oid", ".1.3.6.1.2.1.1.1.0"), body.get("mode", "get")))
            if path == "/api/poll":
                dev_id = int(body["device_id"]) if body.get("device_id") else None
                if POLL_STATE["running"]: return self.send_json({"ok": False, "message": "Đang có tiến trình quét chạy, vui lòng chờ."}, 409)
                threading.Thread(target=run_poll, args=(dev_id,), daemon=True).start()
                return self.send_json({"ok": True, "message": "Đã bắt đầu quét SNMP."})

            return self.send_json({"error": "Not found"}, 404)
        except ValueError as e: return self.send_json({"error": str(e)}, 400)
        except Exception as e: return self.send_json({"error": str(e)}, 500)

    def do_PUT(self):
        p_put = urlparse(self.path).path
        mp_t = re.match(r"^/api/ping/targets/(\d+)$", p_put)
        if mp_t:
            try:
                body = self.read_json()
                res = upsert_ping_target(body, target_id=int(mp_t.group(1)))
                if res.get("ok"):
                    threading.Thread(target=run_ping_cycle, kwargs={"target_id": int(mp_t.group(1))}, daemon=True).start()
                return self.send_json(res)
            except ValueError as e: return self.send_json({"error": str(e)}, 400)
            except Exception as e: return self.send_json({"error": str(e)}, 500)
        m = re.match(r"^/api/devices/(\d+)$", p_put)
        if not m: return self.send_json({"error": "Not found"}, 404)
        dev_id = int(m.group(1))
        try:
            body = self.read_json()
            ip, location = validate_host_or_ip(body.get("ip")), (body.get("location") or "").strip()
            auto_ov, ver = (1 if body.get("auto_override") else 0), ("3" if body.get("snmp_version") == "3" else "2c")
            enabled, sort_order = (1 if body.get("enabled", True) else 0), int(body.get("sort_order") or 100)
            v3_lvl = body.get("snmp_v3_level") if body.get("snmp_v3_level") in V3_LEVELS else "authPriv"
            v3_ap = body.get("snmp_v3_auth_proto") if body.get("snmp_v3_auth_proto") in V3_AUTH_PROTOS else "SHA"
            v3_pp = body.get("snmp_v3_priv_proto") if body.get("snmp_v3_priv_proto") in V3_PRIV_PROTOS else "AES"
            conn = get_conn(); row = conn.execute("SELECT * FROM devices WHERE id=?", (dev_id,)).fetchone(); st = get_settings(conn); conn.close()
            if not row: return self.send_json({"error": "Không tìm thấy thiết bị."}, 404)
            old = dict(row); comm_in = (body.get("snmp_community") or "").strip(); comm = comm_in or old["snmp_community"]
            v3_u, v3_apw, v3_ppw = (body.get("snmp_v3_user") or "").strip() or old["snmp_v3_user"], body.get("snmp_v3_auth_pass") or old["snmp_v3_auth_pass"], body.get("snmp_v3_priv_pass") or old["snmp_v3_priv_pass"]
            hostname, role, model, serial, snmp_type, copper, sfp, ios_vlans = old["hostname"], old["role"], old["model"], old.get("serial_num") or "", old["snmp_type"], old["copper_count"], old["sfp_count"], old["ios_vlans"]
            sys_descr, sys_uptime, last_at, last_st, last_err, warn = old["sys_descr"], old["sys_uptime"], old["last_poll_at"], old["last_poll_status"], old["last_poll_error"], ""
            if auto_ov:
                req_role = body.get("role") if body.get("role") in ("switch", "gateway", "ap", "nas") else "switch"
                req_stype = body.get("snmp_type") if body.get("snmp_type") in ("qbridge", "cisco_ios", "unifi", "synology") else ("unifi" if req_role == "ap" else ("synology" if req_role == "nas" else "qbridge"))
                hostname, role, model, snmp_type = (body.get("hostname") or "").strip() or old["hostname"] or ip, req_role, (body.get("model") or "").strip(), req_stype
                copper, sfp, ios_vlans = max(0, min(96, int(body.get("copper_count") or 0))), max(0, min(48, int(body.get("sfp_count") or 0))), (body.get("ios_vlans") or "").strip()
            else:
                tmp = {"ip": ip, "snmp_version": ver, "snmp_community": comm, "snmp_v3_user": v3_u, "snmp_v3_level": v3_lvl, "snmp_v3_auth_proto": v3_ap, "snmp_v3_auth_pass": v3_apw, "snmp_v3_priv_proto": v3_pp, "snmp_v3_priv_pass": v3_ppw}
                if (comm_in or body.get("snmp_v3_auth_pass") or body.get("snmp_v3_priv_pass") or ip != old["ip"] or ver != old["snmp_version"] or old.get("auto_override")==1 or body.get("run_discover") or not model or hostname==ip) and has_credentials(tmp):
                    try:
                        info = discover_device(tmp, min(4, int(st.get("snmp_timeout") or 3)), min(1, int(st.get("snmp_retries") or 1)))
                        hostname, role, model, serial, snmp_type, copper, sfp, ios_vlans, sys_descr, sys_uptime = info["hostname"], info["role"], info["model"], info["serial_num"], info["snmp_type"], info["copper_count"], info["sfp_count"], info["ios_vlans"], info["sys_descr"], info["sys_uptime"]
                        if not location and info["sys_location"]: location = info["sys_location"]
                        last_at, last_st, last_err = now_str(), "ok", ""
                    except Exception as e: last_at, last_st, last_err, warn = now_str(), "error", str(e)[:300], f"Đã lưu thay đổi, nhưng chưa dò được SNMP: {e}"
            with DB_LOCK:
                conn = get_conn()
                try:
                    conn.execute("""UPDATE devices SET hostname=?, ip=?, role=?, location=?, model=?, serial_num=?, snmp_type=?, snmp_version=?, snmp_community=?, snmp_v3_user=?, snmp_v3_level=?, snmp_v3_auth_proto=?, snmp_v3_auth_pass=?, snmp_v3_priv_proto=?, snmp_v3_priv_pass=?, ios_vlans=?, copper_count=?, sfp_count=?, enabled=?, sort_order=?, auto_override=?, sys_descr=?, sys_uptime=?, last_poll_at=?, last_poll_status=?, last_poll_error=? WHERE id=?""",
                                 (hostname, ip, role, location, model, serial, snmp_type, ver, comm, v3_u, v3_lvl, v3_ap, v3_apw, v3_pp, v3_ppw, ios_vlans, copper, sfp, enabled, sort_order, auto_ov, sys_descr, sys_uptime, last_at, last_st, last_err, dev_id))
                    conn.commit()
                except sqlite3.IntegrityError: return self.send_json({"error": f"IP {ip} đã bị trùng với thiết bị khác."}, 400)
                finally: conn.close()
            return self.send_json({"ok": True, "message": warn or f"Đã cập nhật {hostname}.", "warning": warn})
        except ValueError as e: return self.send_json({"error": str(e)}, 400)
        except Exception as e: return self.send_json({"error": str(e)}, 500)

    def do_DELETE(self):
        p = urlparse(self.path).path
        mp_d = re.match(r"^/api/ping/targets/(\d+)$", p)
        if mp_d:
            return self.send_json(delete_ping_target(int(mp_d.group(1))))
        md = re.match(r"^/api/dashboard/layouts/(\d+)$", p)
        if md:
            with DB_LOCK:
                conn = get_conn()
                try:
                    cnt = conn.execute("SELECT COUNT(*) FROM dashboard_layouts").fetchone()[0]
                    if cnt <= 1:
                        return self.send_json({"error": "Không thể xóa Dashboard duy nhất còn lại."}, 400)
                    conn.execute("DELETE FROM dashboard_layouts WHERE id=?", (int(md.group(1)),))
                    conn.commit()
                finally:
                    conn.close()
            return self.send_json({"ok": True, "message": "Đã xóa Dashboard."})
        mr = re.match(r"^/api/reports/templates/(\d+)$", p)
        if mr:
            with DB_LOCK:
                conn = get_conn()
                conn.execute("DELETE FROM report_templates WHERE id=?", (int(mr.group(1)),))
                conn.commit(); conn.close()
            return self.send_json({"ok": True, "message": "Đã xóa mẫu báo cáo."})
        mt = re.match(r"^/api/topology/links/(\d+)$", p)
        if mt:
            with DB_LOCK:
                conn = get_conn()
                conn.execute("DELETE FROM topo_manual_links WHERE id=?", (int(mt.group(1)),))
                conn.commit(); conn.close()
            cache_invalidate(); return self.send_json({"ok": True, "message": "Đã xóa liên kết thủ công."})
        m = re.match(r"^/api/devices/(\d+)$", p)
        if not m: return self.send_json({"error": "Not found"}, 404)
        did = int(m.group(1))
        dkey = f"dev_{did}"
        with DB_LOCK:
            conn = get_conn()
            conn.execute("DELETE FROM devices WHERE id=?", (did,))
            conn.execute("DELETE FROM topo_positions WHERE node_key=? OR node_key LIKE ?", (dkey, f"wan_{did}_%"))
            conn.execute("DELETE FROM topo_manual_links WHERE src_key=? OR dst_key=? OR src_key LIKE ? OR dst_key LIKE ?", (dkey, dkey, f"wan_{did}_%", f"wan_{did}_%"))
            conn.execute("DELETE FROM topo_wan_meta WHERE wan_key LIKE ?", (f"wan_{did}_%",))
            conn.commit(); conn.close()
        delete_device_metrics(did)
        cache_invalidate(); return self.send_json({"ok": True, "message": "Đã xóa thiết bị."})




def main():
    init_db()
    init_metrics_db()
    threading.Thread(target=scheduler_loop, daemon=True).start()
    threading.Thread(target=metrics_scheduler_loop, daemon=True).start()
    threading.Thread(target=ping_scheduler_loop, daemon=True).start()
    server = ReusableThreadingHTTPServer((HOST, PORT), SwitchManagerHandler)
    print(f"Network Manager v{APP_VERSION} đang chạy tại http://{HOST}:{PORT} (metrics DB: {METRICS_DB_PATH})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


if __name__ == "__main__":
    main()
