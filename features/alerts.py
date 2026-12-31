#!/usr/bin/env python3
"""Telegram Alerting & Granular NOC Alert Engine (v3.2 — 100% Python Standard Library)."""
from datetime import datetime
import html, json, re, time, urllib.error, urllib.request
from db import (
    ALERT_DEFAULTS, ALERT_EVAL_LOCK, DB_LOCK,
    cache_invalidate, get_conn, get_settings, now_str,
)
from snmp_core import is_wan_gateway_port, classify_state
from features.diagnostics import query_diagnostics_overview

DEFAULT_TG_TPL_ALERT = (
    "{icon} <b>{prefix} · {tag}</b>\n"
    "• <b>Hạng mục:</b> {category}\n"
    "• <b>Sự kiện:</b> {title}\n"
    "• <b>Chi tiết:</b> {detail}\n"
    "• <b>Thời gian:</b> <code>{time}</code>\n"
    "{link_line}"
)

DEFAULT_TG_TPL_RESOLVED = (
    "🟢 <b>{prefix} · ĐÃ KHÔI PHỤC</b>\n"
    "• <b>Hạng mục:</b> {category}\n"
    "• <b>Sự kiện:</b> {title}\n"
    "• <b>Trạng thái:</b> {detail}\n"
    "• <b>Thời gian:</b> <code>{time}</code>\n"
    "{link_line}"
)

ALERT_RULE_CATALOG = [
    {
        "group_id": "device",
        "group_name": "Thiết bị & Hoạt động (SNMP)",
        "group_desc": "Trạng thái sống/chết SNMP và phát hiện khởi động lại bất thường của Switch, Firewall, AP, NAS.",
        "items": [
            {"id": "device_down", "name": "Thiết bị Offline / Mất SNMP", "desc": "Thiết bị không phản hồi SNMP quá số chu kỳ cấu hình.", "def_enabled": True, "def_level": "crit", "allow_auto": False},
            {"id": "device_reboot", "name": "Phát hiện Reboot bất thường", "desc": "Thời gian hoạt động (sysUpTime) giảm đột ngột so với lượt trước.", "def_enabled": True, "def_level": "warn", "allow_auto": False},
        ],
    },
    {
        "group_id": "wan_vpn",
        "group_name": "Đường truyền WAN & Hầm VPN",
        "group_desc": "Giám sát trạng thái Up/Down của các tuyến Internet WAN và VPN Site-to-Site trên Firewall.",
        "items": [
            {"id": "wan_down", "name": "Đường Internet WAN Down", "desc": "Cổng WAN (Admin Up) bị mất kết nối (Oper Down).", "def_enabled": True, "def_level": "crit", "allow_auto": False},
            {"id": "vpn_down", "name": "Hầm VPN IPsec Site-to-Site Down", "desc": "Đường hầm VPN đang bật nhưng chuyển trạng thái Down.", "def_enabled": True, "def_level": "crit", "allow_auto": False},
        ],
    },
    {
        "group_id": "ping",
        "group_name": "Ping Monitor & Chứng chỉ SSL",
        "group_desc": "Giám sát chủ động độ trễ ICMP/TCP/HTTP, mất gói và hạn sử dụng chứng chỉ HTTPS.",
        "items": [
            {"id": "ping_down", "name": "Đích Ping Monitor Offline (Down)", "desc": "Mất kết nối hoàn toàn (100% loss, TCP đóng hoặc HTTP lỗi).", "def_enabled": True, "def_level": "crit", "allow_auto": False},
            {"id": "ping_warn", "name": "Đích Ping chậm / Mất gói cao", "desc": "RTT hoặc tỷ lệ mất gói vượt ngưỡng đã đặt ở từng đích Ping.", "def_enabled": True, "def_level": "warn", "allow_auto": False},
            {"id": "ping_ssl", "name": "Chứng chỉ SSL/TLS sắp hết hạn", "desc": "Cảnh báo trước khi chứng chỉ HTTPS hết hạn (Auto: ≤7 ngày là Critical).", "def_enabled": True, "def_level": "auto", "allow_auto": True, "th_key": "ssl_days", "th_label": "Báo trước", "th_unit": "ngày", "th_min": 1, "th_max": 120, "th_def": 30},
        ],
    },
    {
        "group_id": "port_dom",
        "group_name": "Tầng vật lý L1/L2 & Quang SFP (DOM)",
        "group_desc": "Phân tích lỗi gói tin vật lý trên cổng Switch/Firewall và công suất thu/phát quang SFF-8472.",
        "items": [
            {"id": "l1l2_crit", "name": "Lỗi cổng L1/L2 Nghiêm trọng", "desc": "Lỗi CRC/FCS nặng, Late Collisions/Half-Duplex nghiêm trọng hoặc nghẽn Drop lớn.", "def_enabled": True, "def_level": "crit", "allow_auto": False},
            {"id": "l1l2_warn", "name": "Lỗi cổng L1/L2 Cảnh báo", "desc": "Tụt tốc độ cáp đồng 1G→100M, lệch MTU/Giants, lỗi hoặc nghẽn mức cảnh báo.", "def_enabled": True, "def_level": "warn", "allow_auto": False},
            {"id": "dom_crit", "name": "Quang SFP/SFP+ Nghiêm trọng (DOM)", "desc": "Mất tín hiệu quang (LOS), suy hao Rx quá yếu, chói quang Overload hoặc quá nhiệt.", "def_enabled": True, "def_level": "crit", "allow_auto": False},
            {"id": "dom_warn", "name": "Quang SFP/SFP+ Cảnh báo (DOM)", "desc": "Suy hao Rx mức cảnh báo, Tx suy giảm, nhiệt độ hoặc dòng Bias laser cao.", "def_enabled": True, "def_level": "warn", "allow_auto": False},
        ],
    },
    {
        "group_id": "wifi",
        "group_name": "Wi-Fi (UniFi AP)",
        "group_desc": "Giám sát kết nối uplink, trạng thái Isolated và tải kênh vô tuyến (RF Channel Utilization).",
        "items": [
            {"id": "ap_isolated", "name": "AP bị cô lập (Isolated)", "desc": "AP mất kết nối về gateway/controller và tự cô lập phát sóng.", "def_enabled": True, "def_level": "crit", "allow_auto": False},
            {"id": "ap_uplink_100m", "name": "AP tụt tốc độ dây Uplink 100M", "desc": "Cổng Ethernet trên AP chỉ đạt 100 Mbps thay vì 1 Gbps.", "def_enabled": True, "def_level": "warn", "allow_auto": False},
            {"id": "ap_rf_high", "name": "Tải kênh sóng RF cao (CU%)", "desc": "Kênh 2.4GHz / 5GHz đông hoặc nhiễu đồng kênh vượt ngưỡng.", "def_enabled": True, "def_level": "warn", "allow_auto": False, "th_key": "ap_rf_pct", "th_label": "CU ≥", "th_unit": "%", "th_min": 40, "th_max": 100, "th_def": 75},
        ],
    },
    {
        "group_id": "nas",
        "group_name": "Lưu trữ Synology NAS",
        "group_desc": "Giám sát trạng thái hệ thống DSM, mảng RAID, ổ đĩa vật lý và dung lượng Volume.",
        "items": [
            {"id": "nas_sys_raid", "name": "Lỗi hệ thống NAS / RAID Degraded", "desc": "Trạng thái DSM bất thường hoặc RAID/Pool bị Degraded / Crashed.", "def_enabled": True, "def_level": "crit", "allow_auto": False},
            {"id": "nas_disk", "name": "Ổ cứng NAS cảnh báo (SMART / Bad Sector / Reconnect)", "desc": "Ổ đĩa báo lỗi DSM, quá nhiệt ≥50°C, tăng Bad Sector hoặc Reconnect bất thường.", "def_enabled": True, "def_level": "auto", "allow_auto": True},
            {"id": "nas_vol", "name": "Dung lượng Volume NAS sắp đầy", "desc": "Tỷ lệ sử dụng Volume vượt ngưỡng (Auto: ≥93% nâng lên Critical).", "def_enabled": True, "def_level": "auto", "allow_auto": True, "th_key": "nas_vol_pct", "th_label": "Đầy ≥", "th_unit": "%", "th_min": 50, "th_max": 99, "th_def": 85},
        ],
    },
    {
        "group_id": "resource",
        "group_name": "Tài nguyên & Dung lượng Cổng",
        "group_desc": "Theo dõi tải CPU, RAM, nhiệt độ thiết bị và tỷ lệ lấp đầy cổng vật lý trên Switch.",
        "items": [
            {"id": "res_cpu", "name": "CPU thiết bị cao", "desc": "Tải CPU vượt ngưỡng (Auto: ≥95% nâng lên Critical).", "def_enabled": True, "def_level": "auto", "allow_auto": True, "th_key": "cpu_pct", "th_label": "CPU ≥", "th_unit": "%", "th_min": 50, "th_max": 100, "th_def": 90},
            {"id": "res_ram", "name": "RAM thiết bị cao", "desc": "Bộ nhớ RAM sử dụng vượt ngưỡng (Auto: ≥95% nâng lên Critical).", "def_enabled": True, "def_level": "auto", "allow_auto": True, "th_key": "ram_pct", "th_label": "RAM ≥", "th_unit": "%", "th_min": 50, "th_max": 100, "th_def": 90},
            {"id": "res_temp", "name": "Nhiệt độ thiết bị cao", "desc": "Cảm biến nhiệt độ vượt ngưỡng (Auto: cao hơn +10°C là Critical).", "def_enabled": True, "def_level": "auto", "allow_auto": True, "th_key": "temp_c", "th_label": "Nhiệt ≥", "th_unit": "°C", "th_min": 40, "th_max": 110, "th_def": 70},
            {"id": "sw_full", "name": "Switch sắp hết cổng trống", "desc": "Tỷ lệ cổng vật lý đang hoạt động trên Switch vượt ngưỡng.", "def_enabled": True, "def_level": "warn", "allow_auto": False, "th_key": "sw_full_pct", "th_label": "Đầy ≥", "th_unit": "%", "th_min": 50, "th_max": 100, "th_def": 90},
        ],
    },
]

_LEGACY_GROUP_MAP = {
    "device_down": "alert_rule_device_down", "device_reboot": "alert_rule_reboot",
    "wan_down": "alert_rule_wan_vpn", "vpn_down": "alert_rule_wan_vpn",
    "ping_down": "alert_rule_ping", "ping_warn": "alert_rule_ping", "ping_ssl": "alert_rule_ping",
    "l1l2_crit": "alert_rule_l1l2", "l1l2_warn": "alert_rule_l1l2",
    "dom_crit": "alert_rule_dom", "dom_warn": "alert_rule_dom",
    "ap_isolated": "alert_rule_wifi", "ap_uplink_100m": "alert_rule_wifi", "ap_rf_high": "alert_rule_wifi",
    "nas_sys_raid": "alert_rule_nas", "nas_disk": "alert_rule_nas", "nas_vol": "alert_rule_nas",
    "res_cpu": "alert_rule_resource", "res_ram": "alert_rule_resource", "res_temp": "alert_rule_resource", "sw_full": "alert_rule_resource",
}


def _b(st, key, default=False):
    val = st.get(key)
    if val is None or val == "":
        return default
    return str(val).strip().lower() not in ("0", "false", "no", "off")


def _i(st, key, lo, hi, default):
    try:
        v = st.get(key)
        return max(lo, min(hi, int(float(v)))) if v not in (None, "") else default
    except Exception:
        return default


def _load_subrules(st):
    saved = {}
    raw = (st.get("alert_subrules_json") or "").strip()
    if raw:
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict): saved = obj
        except Exception: saved = {}
    out = {}
    for grp in ALERT_RULE_CATALOG:
        for it in grp["items"]:
            rid = it["id"]
            sv = saved.get(rid) if isinstance(saved.get(rid), dict) else None
            if sv is not None:
                en = bool(sv.get("enabled", it["def_enabled"]))
                lv = str(sv.get("level") or it["def_level"]).lower()
            else:
                leg_k = _LEGACY_GROUP_MAP.get(rid)
                en = _b(st, leg_k, it["def_enabled"]) if leg_k else it["def_enabled"]
                lv = it["def_level"]
            allowed_lv = ("crit", "warn", "auto") if it.get("allow_auto") else ("crit", "warn")
            if lv not in allowed_lv: lv = it["def_level"]
            entry = {"enabled": en, "level": lv}
            if it.get("th_key"):
                tk = it["th_key"]
                lo, hi, df = it["th_min"], it["th_max"], it["th_def"]
                if sv is not None and sv.get("threshold") not in (None, ""):
                    try: entry["threshold"] = max(lo, min(hi, int(float(sv["threshold"]))))
                    except Exception: entry["threshold"] = _i(st, f"alert_{tk}", lo, hi, df)
                else:
                    entry["threshold"] = _i(st, f"alert_{tk}", lo, hi, df)
            out[rid] = entry
    return out


def _resolve_level(subrules, rule_id, auto_level="warn"):
    sr = subrules.get(rule_id) or {}
    lv = sr.get("level") or "warn"
    if lv in ("crit", "warn"): return lv
    return "crit" if auto_level == "crit" else "warn"


def get_alert_config(conn=None, mask_token=True):
    st = get_settings(conn)
    tok = (st.get("tg_bot_token") or "").strip()
    now_ts = int(time.time())
    mute_until = _i(st, "alert_mute_until", 0, 2**31 - 1, 0)
    subrules = _load_subrules(st)
    cfg = {
        "tg_enabled": _b(st, "tg_enabled", False),
        "has_bot_token": bool(tok),
        "tg_bot_token_masked": (f"{tok[:8]}...{tok[-4:]}" if len(tok) > 14 else ("***" if tok else "")),
        "tg_chat_id": (st.get("tg_chat_id") or "").strip(),
        "tg_thread_id": (st.get("tg_thread_id") or "").strip(),
        "tg_site_prefix": (st.get("tg_site_prefix") or "[Network Manager]").strip(),
        "tg_web_url": (st.get("tg_web_url") or "").strip(),
        "tg_silent_warn": _b(st, "tg_silent_warn", True),
        "tg_tpl_alert": (st.get("tg_tpl_alert") or DEFAULT_TG_TPL_ALERT),
        "tg_tpl_resolved": (st.get("tg_tpl_resolved") or DEFAULT_TG_TPL_RESOLVED),
        "default_tpl_alert": DEFAULT_TG_TPL_ALERT,
        "default_tpl_resolved": DEFAULT_TG_TPL_RESOLVED,
        "alert_min_level": (st.get("alert_min_level") or "warn").strip().lower(),
        "alert_fail_threshold": _i(st, "alert_fail_threshold", 1, 10, 2),
        "alert_cooldown_min": _i(st, "alert_cooldown_min", 0, 1440, 60),
        "alert_send_resolved": _b(st, "alert_send_resolved", True),
        "alert_quiet_enabled": _b(st, "alert_quiet_enabled", False),
        "alert_quiet_start": (st.get("alert_quiet_start") or "22:00").strip(),
        "alert_quiet_end": (st.get("alert_quiet_end") or "07:00").strip(),
        "alert_quiet_allow_crit": _b(st, "alert_quiet_allow_crit", True),
        "alert_mute_until": mute_until if mute_until > now_ts else 0,
        "alert_mute_remaining_min": max(0, int((mute_until - now_ts + 59) // 60)) if mute_until > now_ts else 0,
        "subrules": subrules,
        "rule_catalog": ALERT_RULE_CATALOG,
        "rules": {
            "device_down": subrules["device_down"]["enabled"],
            "reboot": subrules["device_reboot"]["enabled"],
            "wan_vpn": subrules["wan_down"]["enabled"] or subrules["vpn_down"]["enabled"],
            "ping": subrules["ping_down"]["enabled"] or subrules["ping_warn"]["enabled"] or subrules["ping_ssl"]["enabled"],
            "l1l2": subrules["l1l2_crit"]["enabled"] or subrules["l1l2_warn"]["enabled"],
            "dom": subrules["dom_crit"]["enabled"] or subrules["dom_warn"]["enabled"],
            "wifi": subrules["ap_isolated"]["enabled"] or subrules["ap_uplink_100m"]["enabled"] or subrules["ap_rf_high"]["enabled"],
            "nas": subrules["nas_sys_raid"]["enabled"] or subrules["nas_disk"]["enabled"] or subrules["nas_vol"]["enabled"],
            "resource": subrules["res_cpu"]["enabled"] or subrules["res_ram"]["enabled"] or subrules["res_temp"]["enabled"] or subrules["sw_full"]["enabled"],
        },
        "thresholds": {
            "cpu_pct": subrules["res_cpu"]["threshold"], "ram_pct": subrules["res_ram"]["threshold"],
            "temp_c": subrules["res_temp"]["threshold"], "nas_vol_pct": subrules["nas_vol"]["threshold"],
            "sw_full_pct": subrules["sw_full"]["threshold"], "ap_rf_pct": subrules["ap_rf_high"]["threshold"],
            "ssl_days": subrules["ping_ssl"]["threshold"],
        },
    }
    if not mask_token: cfg["tg_bot_token"] = tok
    return cfg


def save_alert_config(body):
    pairs = []
    if "tg_enabled" in body: pairs.append(("tg_enabled", "1" if body.get("tg_enabled") else "0"))
    if body.get("clear_bot_token"): pairs.append(("tg_bot_token", ""))
    elif body.get("tg_bot_token") is not None and str(body["tg_bot_token"]).strip():
        pairs.append(("tg_bot_token", str(body["tg_bot_token"]).strip()))
    for k in ("tg_chat_id", "tg_thread_id", "tg_site_prefix", "tg_web_url", "alert_quiet_start", "alert_quiet_end"):
        if k in body and body[k] is not None: pairs.append((k, str(body[k]).strip()[:200]))
    if "tg_silent_warn" in body: pairs.append(("tg_silent_warn", "1" if body.get("tg_silent_warn") else "0"))
    if "tg_tpl_alert" in body and body["tg_tpl_alert"] is not None:
        pairs.append(("tg_tpl_alert", str(body["tg_tpl_alert"]).strip()[:2500] or DEFAULT_TG_TPL_ALERT))
    if "tg_tpl_resolved" in body and body["tg_tpl_resolved"] is not None:
        pairs.append(("tg_tpl_resolved", str(body["tg_tpl_resolved"]).strip()[:2500] or DEFAULT_TG_TPL_RESOLVED))
    if "alert_min_level" in body:
        lv = str(body.get("alert_min_level") or "warn").strip().lower()
        pairs.append(("alert_min_level", lv if lv in ("warn", "crit") else "warn"))
    for k, lo, hi, df in (("alert_fail_threshold", 1, 10, 2), ("alert_cooldown_min", 0, 1440, 60)):
        if k in body and body[k] is not None:
            try: pairs.append((k, str(max(lo, min(hi, int(body[k]))))))
            except Exception: pairs.append((k, str(df)))
    for k in ("alert_send_resolved", "alert_quiet_enabled", "alert_quiet_allow_crit"):
        if k in body: pairs.append((k, "1" if body.get(k) else "0"))

    if isinstance(body.get("subrules"), dict):
        in_sr = body["subrules"]
        clean_sr = {}
        for grp in ALERT_RULE_CATALOG:
            for it in grp["items"]:
                rid = it["id"]
                cur = in_sr.get(rid) if isinstance(in_sr.get(rid), dict) else {}
                en = bool(cur.get("enabled", it["def_enabled"]))
                lv = str(cur.get("level") or it["def_level"]).lower()
                allowed_lv = ("crit", "warn", "auto") if it.get("allow_auto") else ("crit", "warn")
                if lv not in allowed_lv: lv = it["def_level"]
                ent = {"enabled": en, "level": lv}
                if it.get("th_key"):
                    lo, hi, df = it["th_min"], it["th_max"], it["th_def"]
                    try: ent["threshold"] = max(lo, min(hi, int(float(cur.get("threshold")))))
                    except Exception: ent["threshold"] = df
                    pairs.append((f"alert_{it['th_key']}", str(ent["threshold"])))
                clean_sr[rid] = ent
        pairs.append(("alert_subrules_json", json.dumps(clean_sr, ensure_ascii=False)))

    with DB_LOCK:
        conn = get_conn()
        try:
            if pairs:
                conn.executemany("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)", pairs)
                conn.commit()
        finally: conn.close()
    cache_invalidate()
    return get_alert_config(mask_token=True)


def set_maintenance_mute(minutes):
    mins = max(0, min(10080, int(minutes or 0)))
    until_ts = int(time.time()) + mins * 60 if mins > 0 else 0
    with DB_LOCK:
        conn = get_conn()
        try:
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('alert_mute_until', ?)", (str(until_ts),))
            conn.commit()
        finally: conn.close()
    return {"ok": True, "alert_mute_until": until_ts, "minutes": mins}


def mute_single_alert(alert_key, minutes=0):
    mins = max(0, min(43200, int(minutes or 0)))
    until_ts = int(time.time()) + mins * 60 if mins > 0 else 0
    with DB_LOCK:
        conn = get_conn()
        try:
            conn.execute("UPDATE alert_states SET muted_until=? WHERE alert_key=?", (until_ts, str(alert_key or "")))
            conn.commit()
        finally: conn.close()
    return {"ok": True, "alert_key": alert_key, "muted_until": until_ts}


def telegram_api_call(token, method, payload=None, timeout=10):
    tok = (token or "").strip()
    if not tok: return False, "Chưa cấu hình Telegram Bot Token.", {}
    url = f"https://api.telegram.org/bot{tok}/{method}"
    data = json.dumps(payload or {}, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json; charset=utf-8", "User-Agent": "NetworkManager/3.2"}, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            obj = json.loads(resp.read().decode("utf-8", errors="replace"))
            if obj.get("ok"): return True, "OK", obj.get("result") or {}
            return False, str(obj.get("description") or "Telegram API trả về ok=false"), obj
    except urllib.error.HTTPError as e:
        try:
            err_body = e.read().decode("utf-8", errors="replace")
            desc = json.loads(err_body).get("description") or err_body[:200]
        except Exception: desc = f"HTTP {e.code}"
        return False, f"HTTP {e.code}: {desc}", {}
    except Exception as e:
        return False, str(e), {}


def check_telegram_bot(token_override=""):
    cfg = get_alert_config(mask_token=False)
    tok = (token_override or "").strip() or cfg.get("tg_bot_token") or ""
    ok, msg, res = telegram_api_call(tok, "getMe", None, timeout=8)
    if not ok: return {"ok": False, "error": msg}
    return {"ok": True, "bot_id": res.get("id"), "username": res.get("username") or "", "first_name": res.get("first_name") or "", "message": f"Kết nối Bot thành công: @{res.get('username', '')} ({res.get('first_name', '')})"}


def _parse_chat_ids(raw_chat_ids):
    out = []
    for tok in re.split(r"[\s,;]+", str(raw_chat_ids or "").strip()):
        t = tok.strip()
        if t and t not in out: out.append(t)
    return out


def send_telegram_text(text_html, silent=False, cfg=None, token_override="", chat_override="", thread_override=None):
    c = cfg or get_alert_config(mask_token=False)
    tok = (token_override or "").strip() or c.get("tg_bot_token") or ""
    chats = _parse_chat_ids(chat_override if chat_override else c.get("tg_chat_id"))
    tid_raw = str(thread_override if thread_override is not None else c.get("tg_thread_id") or "").strip()
    thread_id = int(tid_raw) if tid_raw.isdigit() and int(tid_raw) > 0 else None
    if not tok: return False, "Thiếu Bot Token"
    if not chats: return False, "Thiếu Chat ID / Group ID"
    ok_list, err_list = [], []
    for cid in chats:
        payload = {"chat_id": int(cid) if re.fullmatch(r"-?\d+", cid) else cid, "text": text_html[:4000], "parse_mode": "HTML", "disable_notification": bool(silent), "link_preview_options": {"is_disabled": True}}
        if thread_id is not None: payload["message_thread_id"] = thread_id
        ok, msg, res = telegram_api_call(tok, "sendMessage", payload, timeout=10)
        if ok: ok_list.append(f"{cid} (msg#{res.get('message_id', '?')})")
        else: err_list.append(f"{cid}: {msg}")
    if ok_list and not err_list: return True, "Đã gửi tới " + ", ".join(ok_list)
    if ok_list: return True, "Gửi 1 phần — OK: " + ", ".join(ok_list) + " | Lỗi: " + "; ".join(err_list)
    return False, "; ".join(err_list)


def send_test_telegram(body=None):
    body = body or {}
    cfg = get_alert_config(mask_token=False)
    tok = (body.get("tg_bot_token") or "").strip() or cfg.get("tg_bot_token") or ""
    chat = (body.get("tg_chat_id") or "").strip() or cfg.get("tg_chat_id") or ""
    tid = body.get("tg_thread_id") if body.get("tg_thread_id") is not None else cfg.get("tg_thread_id")
    prefix = (body.get("tg_site_prefix") or cfg.get("tg_site_prefix") or "[Network Manager]").strip()
    web_url = (body.get("tg_web_url") if body.get("tg_web_url") is not None else (cfg.get("tg_web_url") or "")).strip()
    ts = now_str()
    custom_tpl = (body.get("custom_template") or "").strip()
    sample_kind = (body.get("sample_kind") or "").strip().lower()
    if custom_tpl or sample_kind in ("crit", "warn", "resolved"):
        c_tmp = dict(cfg); c_tmp["tg_site_prefix"] = prefix; c_tmp["tg_web_url"] = web_url
        if sample_kind == "resolved":
            msg = _format_tg_alert(c_tmp, "resolved", "crit", "WAN / Internet", "Đường WAN ISP-1 (wan1) trên FW-EDGE-01", "Kết nối đã ổn định trở lại (Test mẫu)", ts, template_override=custom_tpl)
        elif sample_kind == "warn":
            msg = _format_tg_alert(c_tmp, "alert", "warn", "L1/L2 Port", "SW-ACC-F5-02 → Gi0/18", "Tụt tốc độ cổng từ 1G xuống 100M (Test mẫu)", ts, template_override=custom_tpl)
        else:
            msg = _format_tg_alert(c_tmp, "alert", "crit", "Quang DOM", "SW-DIST-F7 → Te1/0/2 (Quang DOM)", "Suy hao quang thu nghiêm trọng · Rx -17.2 dBm (Test mẫu)", ts, template_override=custom_tpl)
    else:
        msg = (
            f"✅ <b>{html.escape(prefix)} — Kiểm tra kết nối Telegram</b>\n"
            f"• Hệ thống: <code>Network Manager v3.2</code>\n"
            f"• Thời gian: <code>{html.escape(ts)}</code>\n"
            f"• Trạng thái: Kênh thông báo cảnh báo hoạt động bình thường."
        )
        if web_url:
            msg += f'\n• Giao diện: <a href="{html.escape(web_url, quote=True)}">{html.escape(web_url)}</a>'
    ok, resp = send_telegram_text(msg, silent=False, cfg=cfg, token_override=tok, chat_override=chat, thread_override=tid)
    _log_alert_history(int(time.time()), ts, "test", "info", "Telegram", "test:manual", "Kiểm tra gửi tin nhắn Telegram", resp, "sent" if ok else "error", resp)
    return {"ok": ok, "message": resp if ok else f"Gửi thất bại: {resp}", "error": "" if ok else resp}


def _in_quiet_hours(cfg):
    if not cfg.get("alert_quiet_enabled"): return False
    try:
        sh, sm = [int(x) for x in cfg["alert_quiet_start"].split(":")]
        eh, em = [int(x) for x in cfg["alert_quiet_end"].split(":")]
        now = datetime.now()
        cur, s_min, e_min = now.hour * 60 + now.minute, sh * 60 + sm, eh * 60 + em
        if s_min == e_min: return False
        return (s_min <= cur < e_min) if s_min < e_min else (cur >= s_min or cur < e_min)
    except Exception: return False


def _parse_uptime_seconds(up_str):
    s = (up_str or "").strip()
    if not s: return -1
    md = re.search(r"(\d+)\s*days?", s, re.I)
    days = int(md.group(1)) if md else 0
    mt = re.search(r"(\d+):(\d+):(\d+)", s)
    return (days * 86400 + int(mt.group(1)) * 3600 + int(mt.group(2)) * 60 + int(mt.group(3))) if mt else -1


def _log_alert_history(ts_i, ts_str, ev_type, level, cat, key, title, detail, tg_status, tg_resp):
    with DB_LOCK:
        conn = get_conn()
        try:
            conn.execute(
                "INSERT INTO alert_history (ts, time_str, event_type, level, category, alert_key, title, detail, tg_status, tg_response) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (ts_i, ts_str, ev_type, level, cat, key, title[:220], detail[:400], tg_status, str(tg_resp or "")[:300]),
            )
            conn.execute("DELETE FROM alert_history WHERE id NOT IN (SELECT id FROM alert_history ORDER BY id DESC LIMIT 300)")
            conn.commit()
        finally: conn.close()


def _format_tg_alert(cfg, ev_type, level, category, title, detail, ts_str, template_override=None):
    prefix = (cfg.get("tg_site_prefix") or "[Network Manager]").strip()
    if ev_type == "resolved": ico, tag, lvl_en = "🟢", "ĐÃ KHÔI PHỤC", "RESOLVED"
    elif level == "crit": ico, tag, lvl_en = "🔴", "NGHIÊM TRỌNG", "CRITICAL"
    else: ico, tag, lvl_en = "🟡", "CẢNH BÁO", "WARNING"
    web_url = (cfg.get("tg_web_url") or "").strip()
    link_line = f'• <a href="{html.escape(web_url, quote=True)}">Mở Network Manager →</a>' if web_url else ""
    tpl = (template_override or "").strip()
    if not tpl:
        tpl = (cfg.get("tg_tpl_resolved") or DEFAULT_TG_TPL_RESOLVED) if ev_type == "resolved" else (cfg.get("tg_tpl_alert") or DEFAULT_TG_TPL_ALERT)
    vals = {
        "icon": ico, "tag": html.escape(tag), "level": html.escape(lvl_en),
        "prefix": html.escape(prefix), "category": html.escape(str(category or "")),
        "title": html.escape(str(title or "")), "detail": html.escape(str(detail or "—")),
        "time": html.escape(str(ts_str or "")), "web_url": html.escape(web_url), "link_line": link_line,
    }
    rendered = re.sub(r"\{([a-z_]+)\}", lambda m: vals.get(m.group(1), m.group(0)), tpl)
    return re.sub(r"\n{3,}", "\n\n", rendered).strip()


def _collect_current_conditions(cfg, scope="all"):
    sr = cfg["subrules"]
    conds, reboots = {}, []
    conn = get_conn()
    try:
        st = get_settings(conn)
        y_days = int(st.get("yellow_days") or 7)
        devs = [dict(r) for r in conn.execute("SELECT * FROM devices WHERE enabled=1").fetchall()]
        ports = [dict(r) for r in conn.execute("SELECT * FROM ports").fetchall()]
        type_ov = {(r["device_id"], r["if_index"]): r["mode_override"] for r in conn.execute("SELECT device_id, if_index, mode_override FROM port_type_overrides").fetchall()}
        prev_ups = {r["device_id"]: int(r["uptime_sec"] or 0) for r in conn.execute("SELECT device_id, uptime_sec FROM device_uptime_track").fetchall()}
        hidden_links = {r["link_key"] for r in conn.execute("SELECT link_key FROM topo_hidden_links").fetchall()}
        wan_meta = {r["wan_key"]: dict(r) for r in conn.execute("SELECT * FROM topo_wan_meta").fetchall()}
        ping_rows = [dict(r) for r in conn.execute("SELECT * FROM ping_targets WHERE enabled=1").fetchall()]
    finally: conn.close()

    if scope in ("all", "poll"):
        for p in ports:
            ovm = type_ov.get((p["device_id"], p["if_index"]))
            if ovm in ("vlan", "tunnel"):
                p["mode"], p["media_type"] = ovm, ("VLAN" if ovm == "vlan" else "Tunnel")
        ports_by_dev = {}
        for p in ports: ports_by_dev.setdefault(p["device_id"], []).append(p)

        new_ups = []
        for d in devs:
            did, role, hn = d["id"], d["role"] or "switch", d["hostname"]
            loc = (d.get("location") or "").strip() or "—"
            p_list = ports_by_dev.get(did, [])

            if sr["device_down"]["enabled"] and d.get("last_poll_status") == "error":
                conds[f"dev_down:{did}"] = {"category": "Thiết bị", "level": _resolve_level(sr, "device_down", "crit"), "title": f"{hn} ({d['ip']}) mất kết nối SNMP", "detail": (d.get("last_poll_error") or "Không phản hồi SNMP")[:180], "device_id": did, "role": role, "if_index": 0, "target_id": 0}

            cur_up = _parse_uptime_seconds(d.get("sys_uptime") or "")
            if d.get("last_poll_status") == "ok" and cur_up >= 0:
                prev_u = prev_ups.get(did, -1)
                if sr["device_reboot"]["enabled"] and prev_u > 900 and cur_up + 300 < prev_u:
                    reboots.append({"alert_key": f"reboot:{did}:{int(time.time()) // 600}", "category": "Khởi động lại", "level": _resolve_level(sr, "device_reboot", "warn"), "title": f"{hn} ({d['ip']}) vừa Reboot bất thường", "detail": f"Uptime giảm về {d.get('sys_uptime') or '—'} (vị trí: {loc})", "device_id": did, "role": role})
                new_ups.append((did, cur_up, now_str()))

            if d.get("last_poll_status") == "ok":
                cpu_th = sr["res_cpu"]["threshold"]
                if sr["res_cpu"]["enabled"] and d.get("cpu_pct") is not None and d["cpu_pct"] >= cpu_th:
                    conds[f"res_cpu:{did}"] = {"category": "Tài nguyên", "level": _resolve_level(sr, "res_cpu", "crit" if d["cpu_pct"] >= 95 else "warn"), "title": f"{hn}: CPU cao ({d['cpu_pct']}%)", "detail": f"Ngưỡng ≥ {cpu_th}% · IP {d['ip']} ({loc})", "device_id": did, "role": role, "if_index": 0, "target_id": 0}
                ram_th = sr["res_ram"]["threshold"]
                if sr["res_ram"]["enabled"] and d.get("mem_pct") is not None and d["mem_pct"] >= ram_th:
                    conds[f"res_ram:{did}"] = {"category": "Tài nguyên", "level": _resolve_level(sr, "res_ram", "crit" if d["mem_pct"] >= 95 else "warn"), "title": f"{hn}: RAM cao ({d['mem_pct']}%)", "detail": f"Ngưỡng ≥ {ram_th}% · IP {d['ip']} ({loc})", "device_id": did, "role": role, "if_index": 0, "target_id": 0}
                tmp_th = sr["res_temp"]["threshold"]
                if sr["res_temp"]["enabled"] and d.get("temp_c") is not None and d["temp_c"] >= tmp_th:
                    conds[f"res_temp:{did}"] = {"category": "Nhiệt độ", "level": _resolve_level(sr, "res_temp", "crit" if d["temp_c"] >= tmp_th + 10 else "warn"), "title": f"{hn}: Nhiệt độ cao ({d['temp_c']}°C)", "detail": f"Ngưỡng ≥ {tmp_th}°C · Vị trí: {loc}", "device_id": did, "role": role, "if_index": 0, "target_id": 0}

            if role == "gateway" and d.get("last_poll_status") == "ok" and (sr["wan_down"]["enabled"] or sr["vpn_down"]["enabled"]):
                gw_mem = {mn.strip().lower() for p in p_list if p.get("is_lag") and p.get("member_ports") for mn in p["member_ports"].split(",") if mn.strip()}
                for p in p_list:
                    if sr["wan_down"]["enabled"] and is_wan_gateway_port(p, gw_mem):
                        wkey, lkey = f"wan_{did}_{p['if_index']}", f"wan:{did}:{p['if_index']}"
                        is_hid = (lkey in hidden_links) or bool(int((wan_meta.get(wkey) or {}).get("hidden") or 0))
                        if not is_hid and int(p.get("admin_status") or 2) == 1 and int(p.get("oper_status") or 2) != 1:
                            lbl = (wan_meta.get(wkey) or {}).get("cloud_name") or p.get("description") or p["name"]
                            conds[f"wan_down:{did}:{p['if_index']}"] = {"category": "WAN / Internet", "level": _resolve_level(sr, "wan_down", "crit"), "title": f"Đường WAN {lbl} ({p['name']}) trên {hn} bị Down", "detail": f"Admin: Up · Oper: Down · IP: {p.get('ip_addr') or '—'}", "device_id": did, "role": "gateway", "if_index": p["if_index"], "target_id": 0}
                    elif sr["vpn_down"]["enabled"] and (p.get("mode") or "").lower() == "tunnel":
                        if int(p.get("admin_status") or 2) == 1 and int(p.get("oper_status") or 2) != 1 and (p.get("last_seen_up") or "").strip():
                            conds[f"vpn_down:{did}:{p['if_index']}"] = {"category": "VPN IPsec", "level": _resolve_level(sr, "vpn_down", "crit"), "title": f"Hầm VPN {p['name']} trên {hn} bị Down", "detail": f"Hoạt động gần nhất: {p.get('last_seen_up')}", "device_id": did, "role": "gateway", "if_index": p["if_index"], "target_id": 0}

            if sr["sw_full"]["enabled"] and role == "switch":
                phys = [p for p in p_list if p.get("is_physical")]
                if len(phys) >= 8:
                    act_c = sum(1 for p in phys if classify_state(p["oper_status"], p["last_seen_up"], y_days) == "active")
                    util_s = round(act_c * 100.0 / len(phys), 1)
                    sw_th = sr["sw_full"]["threshold"]
                    if util_s >= sw_th:
                        conds[f"sw_full:{did}"] = {"category": "Dung lượng cổng", "level": _resolve_level(sr, "sw_full", "warn"), "title": f"Switch {hn} sắp hết cổng ({util_s}%)", "detail": f"Đang dùng {act_c}/{len(phys)} cổng (ngưỡng ≥ {sw_th}%) tại {loc}", "device_id": did, "role": "switch", "if_index": 0, "target_id": 0}

            if role == "ap" and d.get("last_poll_status") == "ok":
                try: ai = json.loads(d.get("ap_json") or "{}")
                except Exception: ai = {}
                if sr["ap_isolated"]["enabled"] and ai.get("isolated"):
                    conds[f"ap_iso:{did}"] = {"category": "Wi-Fi AP", "level": _resolve_level(sr, "ap_isolated", "crit"), "title": f"AP {hn} đang bị Isolated", "detail": f"Mất kết nối về gateway/controller tại {loc}", "device_id": did, "role": "ap", "if_index": 0, "target_id": 0}
                eth0 = next((p for p in p_list if p.get("is_physical")), None)
                if sr["ap_uplink_100m"]["enabled"] and eth0 and int(eth0.get("oper_status") or 2) == 1 and int(eth0.get("speed_mbps") or 0) == 100:
                    conds[f"ap_100m:{did}"] = {"category": "Wi-Fi AP", "level": _resolve_level(sr, "ap_uplink_100m", "warn"), "title": f"AP {hn} tụt tốc độ Uplink xuống 100M", "detail": f"Cổng {eth0['name']} đang chạy 100 Mbps ({loc})", "device_id": did, "role": "ap", "if_index": eth0["if_index"], "target_id": 0}
                rf_th = sr["ap_rf_high"]["threshold"]
                if sr["ap_rf_high"]["enabled"] and int(ai.get("max_cu_pct") or 0) >= rf_th:
                    conds[f"ap_rf:{did}"] = {"category": "Wi-Fi RF", "level": _resolve_level(sr, "ap_rf_high", "warn"), "title": f"AP {hn} tải kênh sóng cao ({ai['max_cu_pct']}%)", "detail": f"Ngưỡng ≥ {rf_th}% · Vị trí: {loc} · {ai.get('total_clients', 0)} clients", "device_id": did, "role": "ap", "if_index": 0, "target_id": 0}

            if role == "nas" and d.get("last_poll_status") == "ok":
                try: ni = json.loads(d.get("nas_json") or "{}")
                except Exception: ni = {}
                if sr["nas_sys_raid"]["enabled"]:
                    if (ni.get("system_status") or "OK") != "OK":
                        conds[f"nas_sys:{did}"] = {"category": "NAS / Storage", "level": _resolve_level(sr, "nas_sys_raid", "crit"), "title": f"NAS {hn} báo lỗi hệ thống", "detail": f"Trạng thái DSM: {ni.get('system_status')}", "device_id": did, "role": "nas", "if_index": 0, "target_id": 0}
                    if int(ni.get("raid_issues") or 0) > 0:
                        conds[f"nas_raid:{did}"] = {"category": "NAS / Storage", "level": _resolve_level(sr, "nas_sys_raid", "crit"), "title": f"NAS {hn}: {ni['raid_issues']} RAID/Volume bất thường", "detail": "Kiểm tra ngay Storage Manager trên Synology DSM", "device_id": did, "role": "nas", "if_index": 0, "target_id": 0}
                if sr["nas_vol"]["enabled"]:
                    vol_th = sr["nas_vol"]["threshold"]
                    for vol in (ni.get("volumes") or []):
                        pct = float(vol.get("used_pct") or 0)
                        if pct >= vol_th:
                            conds[f"nas_vol:{did}:{vol.get('name','v')}"] = {"category": "NAS / Storage", "level": _resolve_level(sr, "nas_vol", "crit" if pct >= 93 else "warn"), "title": f"NAS {hn} — {vol.get('name')} đạt {pct}%", "detail": f"Ngưỡng ≥ {vol_th}% · Còn trống {vol.get('free_bytes', 0) / (1024**3):.1f} GB", "device_id": did, "role": "nas", "if_index": 0, "target_id": 0}
                if sr["nas_disk"]["enabled"]:
                    for dk in (ni.get("disks") or []):
                        if dk.get("severity") in ("crit", "warn"):
                            conds[f"nas_disk:{did}:{dk.get('name','d')}"] = {"category": "NAS Ổ cứng", "level": _resolve_level(sr, "nas_disk", dk["severity"]), "title": f"NAS {hn} — {dk.get('name')} cảnh báo", "detail": "; ".join(dk.get("alert_reasons") or [dk.get("status") or "Cảnh báo"])[:200], "device_id": did, "role": "nas", "if_index": 0, "target_id": 0}

        if new_ups:
            with DB_LOCK:
                conn = get_conn()
                try:
                    conn.executemany("INSERT OR REPLACE INTO device_uptime_track (device_id, uptime_sec, updated_at) VALUES (?,?,?)", new_ups)
                    conn.commit()
                finally: conn.close()

        need_diag = any(sr[k]["enabled"] for k in ("l1l2_crit", "l1l2_warn", "dom_crit", "dom_warn"))
        if need_diag:
            diag_res = query_diagnostics_overview("", devs_pre=devs, ports_pre=ports)
            for er in diag_res["errors"]:
                dl = er.get("diag_level")
                if dl == "crit" and sr["l1l2_crit"]["enabled"]:
                    conds[f"l1l2:{er['device_id']}:{er['if_index']}"] = {"category": "L1/L2 Port", "level": _resolve_level(sr, "l1l2_crit", "crit"), "title": f"{er['hostname']} → {er['port_name']}", "detail": er.get("diag_summary") or "Lỗi gói tin / tầng vật lý nghiêm trọng", "device_id": er["device_id"], "role": er["role"], "if_index": er["if_index"], "target_id": 0}
                elif dl == "warn" and sr["l1l2_warn"]["enabled"]:
                    conds[f"l1l2:{er['device_id']}:{er['if_index']}"] = {"category": "L1/L2 Port", "level": _resolve_level(sr, "l1l2_warn", "warn"), "title": f"{er['hostname']} → {er['port_name']}", "detail": er.get("diag_summary") or "Cảnh báo lỗi cổng L1/L2", "device_id": er["device_id"], "role": er["role"], "if_index": er["if_index"], "target_id": 0}
            for opt in diag_res["optical"]:
                dst = (opt.get("dom") or {}).get("status") or "ok"
                if dst == "crit" and sr["dom_crit"]["enabled"]:
                    conds[f"dom:{opt['device_id']}:{opt['if_index']}"] = {"category": "Quang DOM", "level": _resolve_level(sr, "dom_crit", "crit"), "title": f"{opt['hostname']} → {opt['port_name']} (Quang DOM)", "detail": f"{opt['dom'].get('summary', 'Lỗi quang')} · Rx {opt['dom'].get('rx_dbm')} dBm", "device_id": opt["device_id"], "role": opt["role"], "if_index": opt["if_index"], "target_id": 0}
                elif dst == "warn" and sr["dom_warn"]["enabled"]:
                    conds[f"dom:{opt['device_id']}:{opt['if_index']}"] = {"category": "Quang DOM", "level": _resolve_level(sr, "dom_warn", "warn"), "title": f"{opt['hostname']} → {opt['port_name']} (Quang DOM)", "detail": f"{opt['dom'].get('summary', 'Cảnh báo quang')} · Rx {opt['dom'].get('rx_dbm')} dBm", "device_id": opt["device_id"], "role": opt["role"], "if_index": opt["if_index"], "target_id": 0}

    if scope in ("all", "ping"):
        ssl_th = sr["ping_ssl"]["threshold"]
        for pt in ping_rows:
            tid, st_p = pt["id"], pt.get("last_status") or "pending"
            if sr["ping_down"]["enabled"] and st_p == "down":
                conds[f"ping_down:{tid}"] = {"category": "Ping Monitor", "level": _resolve_level(sr, "ping_down", "crit"), "title": f"Ping Monitor DOWN: {pt['name']} ({pt['host']})", "detail": pt.get("last_detail") or f"Mất kết nối ({pt['probe_type'].upper()})", "device_id": 0, "role": "ping", "if_index": 0, "target_id": tid}
            elif sr["ping_warn"]["enabled"] and st_p == "warn":
                conds[f"ping_warn:{tid}"] = {"category": "Ping Monitor", "level": _resolve_level(sr, "ping_warn", "warn"), "title": f"Ping Monitor chậm/mất gói: {pt['name']} ({pt['host']})", "detail": pt.get("last_detail") or f"RTT {pt.get('last_rtt_ms')}ms · Loss {pt.get('last_loss_pct')}%", "device_id": 0, "role": "ping", "if_index": 0, "target_id": tid}
            ssl_d = int(pt.get("ssl_days_left") if pt.get("ssl_days_left") is not None else -1)
            if sr["ping_ssl"]["enabled"] and pt.get("probe_type") == "http" and 0 <= ssl_d <= ssl_th:
                conds[f"ping_ssl:{tid}"] = {"category": "Chứng chỉ SSL", "level": _resolve_level(sr, "ping_ssl", "crit" if ssl_d <= 7 else "warn"), "title": f"SSL sắp hết hạn ({ssl_d} ngày): {pt['name']}", "detail": f"Host: {pt['host']} · Còn lại {ssl_d} ngày (ngưỡng ≤ {ssl_th} ngày)", "device_id": 0, "role": "ping", "if_index": 0, "target_id": tid}

    return conds, reboots


def _scope_matches_key(scope, key):
    if scope == "all": return True
    if scope == "ping": return key.startswith("ping_")
    if scope == "poll": return not key.startswith("ping_")
    return True


def evaluate_alerts(scope="all"):
    if not ALERT_EVAL_LOCK.acquire(blocking=False):
        return {"ok": False, "message": "Đang có tiến trình đánh giá cảnh báo khác chạy."}
    try:
        cfg = get_alert_config(mask_token=False)
        now_ts, ts_str = int(time.time()), now_str()
        conds, reboots = _collect_current_conditions(cfg, scope=scope)

        fail_th = max(1, int(cfg["alert_fail_threshold"]))
        cooldown_sec = max(0, int(cfg["alert_cooldown_min"])) * 60
        min_lvl = cfg["alert_min_level"]
        can_send_tg = bool(cfg["tg_enabled"] and cfg.get("tg_bot_token") and cfg.get("tg_chat_id"))
        global_muted = cfg["alert_mute_until"] > now_ts
        quiet = _in_quiet_hours(cfg)

        def _allow_send(level):
            if not can_send_tg or global_muted:
                return False, "muted" if global_muted else "disabled"
            if min_lvl == "crit" and level != "crit":
                return False, "below_min_level"
            if quiet and not (level == "crit" and cfg["alert_quiet_allow_crit"]):
                return False, "quiet_hours"
            return True, ""

        sent_count = resolved_count = 0
        with DB_LOCK:
            conn = get_conn()
            prev_states = {r["alert_key"]: dict(r) for r in conn.execute("SELECT * FROM alert_states").fetchall()}
            conn.close()

        to_send, upserts = [], []
        for key, info in conds.items():
            prev = prev_states.get(key)
            fc = (int(prev["fail_count"]) + 1) if prev else 1
            first_ts = int(prev["first_seen_ts"]) if (prev and prev["first_seen_ts"] and prev["fail_count"] > 0) else now_ts
            muted_until = int(prev["muted_until"]) if prev else 0
            last_sent = int(prev["last_sent_ts"]) if prev else 0
            last_res = int(prev["last_resolved_ts"]) if prev else 0
            is_active = 1 if fc >= fail_th else 0

            need_notify = False
            if is_active and muted_until <= now_ts:
                if last_sent == 0 or last_sent < first_ts: need_notify = True
                elif cooldown_sec > 0 and (now_ts - last_sent) >= cooldown_sec: need_notify = True

            if need_notify:
                allow, reason = _allow_send(info["level"])
                if allow:
                    to_send.append(("alert", key, info))
                    last_sent = now_ts
                elif reason in ("muted", "quiet_hours", "disabled") and last_sent == 0:
                    _log_alert_history(now_ts, ts_str, "alert", info["level"], info["category"], key, info["title"], info["detail"], f"skipped:{reason}", "")

            upserts.append((key, info["category"], info["level"], info["title"], info["detail"], info["device_id"], info["role"], info["if_index"], info["target_id"], fc, is_active, muted_until, first_ts, now_ts, last_sent, last_res))

        for key, prev in prev_states.items():
            if not _scope_matches_key(scope, key) or key in conds: continue
            if int(prev["active"] or 0) == 1 or int(prev["fail_count"] or 0) > 0:
                was_sent = int(prev["last_sent_ts"] or 0) >= int(prev["first_seen_ts"] or 0) and int(prev["last_sent_ts"] or 0) > 0
                if int(prev["active"] or 0) == 1 and was_sent and cfg["alert_send_resolved"]:
                    allow, reason = _allow_send("crit" if prev["level"] == "crit" else "warn")
                    if allow:
                        to_send.append(("resolved", key, prev))
                        resolved_count += 1
                    else:
                        _log_alert_history(now_ts, ts_str, "resolved", prev["level"], prev["category"], key, prev["title"], "Đã trở lại bình thường", f"skipped:{reason}", "")
                upserts.append((key, prev["category"], prev["level"], prev["title"], prev["detail"], prev["device_id"], prev["role"], prev["if_index"], prev["target_id"], 0, 0, int(prev["muted_until"] or 0), 0, now_ts, int(prev["last_sent_ts"] or 0), now_ts))

        if upserts:
            with DB_LOCK:
                conn = get_conn()
                try:
                    conn.executemany(
                        """INSERT OR REPLACE INTO alert_states
                           (alert_key, category, level, title, detail, device_id, role, if_index, target_id,
                            fail_count, active, muted_until, first_seen_ts, last_seen_ts, last_sent_ts, last_resolved_ts)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        upserts,
                    )
                    conn.commit()
                finally: conn.close()

        for rb in reboots:
            allow, reason = _allow_send(rb["level"])
            if allow: to_send.append(("alert", rb["alert_key"], rb))
            else: _log_alert_history(now_ts, ts_str, "alert", rb["level"], rb["category"], rb["alert_key"], rb["title"], rb["detail"], f"skipped:{reason}", "")

        for ev_type, key, info in to_send[:12]:
            lvl = info.get("level", "warn")
            txt = _format_tg_alert(cfg, ev_type, lvl, info.get("category", ""), info.get("title", ""), ("Sự cố đã tự phục hồi." if ev_type == "resolved" else info.get("detail", "")), ts_str)
            silent = bool(cfg["tg_silent_warn"] and lvl != "crit") or (ev_type == "resolved")
            ok, resp = send_telegram_text(txt, silent=silent, cfg=cfg)
            if ok: sent_count += 1
            _log_alert_history(now_ts, ts_str, ev_type, lvl, info.get("category", ""), key, info.get("title", ""), ("Đã khôi phục" if ev_type == "resolved" else info.get("detail", "")), "sent" if ok else "error", resp)

        return {"ok": True, "active_conditions": len(conds), "sent": sent_count, "resolved": resolved_count}
    finally:
        ALERT_EVAL_LOCK.release()


def query_alerts_overview():
    cfg = get_alert_config(mask_token=True)
    now_ts, day_ago = int(time.time()), int(time.time()) - 86400
    conn = get_conn()
    try:
        active_rows = [dict(r) for r in conn.execute("SELECT * FROM alert_states WHERE active=1 OR fail_count>0 ORDER BY active DESC, CASE level WHEN 'crit' THEN 0 ELSE 1 END, last_seen_ts DESC").fetchall()]
        history_rows = [dict(r) for r in conn.execute("SELECT * FROM alert_history ORDER BY id DESC LIMIT 80").fetchall()]
        sent_24h = conn.execute("SELECT COUNT(*) FROM alert_history WHERE ts >= ? AND tg_status='sent'", (day_ago,)).fetchone()[0]
        err_24h = conn.execute("SELECT COUNT(*) FROM alert_history WHERE ts >= ? AND tg_status='error'", (day_ago,)).fetchone()[0]
    finally: conn.close()
    for a in active_rows:
        mu = int(a.get("muted_until") or 0)
        a["is_muted"] = mu > now_ts
        a["mute_remaining_min"] = max(0, int((mu - now_ts + 59) // 60)) if mu > now_ts else 0
    act_only = [a for a in active_rows if a["active"] == 1]
    return {
        "config": cfg,
        "summary": {
            "active_total": len(act_only),
            "active_crit": sum(1 for a in act_only if a["level"] == "crit"),
            "active_warn": sum(1 for a in act_only if a["level"] == "warn"),
            "pending_total": sum(1 for a in active_rows if a["active"] == 0),
            "sent_24h": sent_24h, "err_24h": err_24h, "in_quiet_hours": _in_quiet_hours(cfg),
        },
        "active_alerts": active_rows, "history": history_rows, "updated_at": now_str(),
    }


def clear_alert_history():
    with DB_LOCK:
        conn = get_conn()
        try:
            conn.execute("DELETE FROM alert_history")
            conn.commit()
        finally: conn.close()
    return {"ok": True, "message": "Đã xóa toàn bộ nhật ký cảnh báo."}
