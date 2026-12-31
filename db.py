#!/usr/bin/env python3
"""Database connections, schema migrations, performance indexes, and thread-safe TTL cache."""
from datetime import datetime
import json, os, sqlite3, threading, time

APP_VERSION = "3.2"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("SWM_DB", os.path.join(BASE_DIR, "switch_manager.db"))
METRICS_DB_PATH = os.environ.get("SWM_METRICS_DB", os.path.join(BASE_DIR, "metrics.db"))
STATIC_DIR = os.path.join(BASE_DIR, "static")
INDEX_PATH = os.path.join(STATIC_DIR, "index.html")
HOST = os.environ.get("SWM_HOST", "0.0.0.0")
PORT = int(os.environ.get("SWM_PORT", "8091"))

DB_LOCK = threading.Lock()
METRICS_DB_LOCK = threading.Lock()
POLL_LOCK = threading.Lock()
FAST_POLL_LOCK = threading.Lock()
FAST_COUNTERS_LOCK = threading.Lock()

POLL_STATE = {"running": False, "started_at": None, "finished_at": None, "current": "", "last_summary": ""}
FAST_STATE = {
    "running": False, "last_run_at": "", "last_duration_ms": 0,
    "last_summary": "", "ok_count": 0, "err_count": 0,
    "last_rollup_at": "", "last_prune_summary": "",
}
FAST_COUNTERS = {}
FAST_HEALTH_MODE = {}

METRICS_DEFAULTS = {
    "metrics_enabled": "1",
    "metrics_interval_sec": "60",
    "metrics_raw_days": "7",
    "metrics_5m_days": "30",
    "metrics_1h_days": "365",
    "metrics_1d_days": "365",
}


PING_POLL_LOCK = threading.Lock()
ALERT_EVAL_LOCK = threading.Lock()
PING_STATE = {"running": False, "last_run_at": "", "last_duration_ms": 0, "ok_count": 0, "warn_count": 0, "down_count": 0, "last_summary": ""}
ALERT_DEFAULTS = {
    "tg_enabled": "0",
    "tg_bot_token": "",
    "tg_chat_id": "",
    "tg_thread_id": "",
    "tg_site_prefix": "[Network Manager]",
    "tg_web_url": "",
    "tg_silent_warn": "1",
    "tg_tpl_alert": '{icon} <b>{prefix} · {tag}</b>\n• <b>Hạng mục:</b> {category}\n• <b>Sự kiện:</b> {title}\n• <b>Chi tiết:</b> {detail}\n• <b>Thời gian:</b> <code>{time}</code>\n{link_line}',
    "tg_tpl_resolved": '🟢 <b>{prefix} · ĐÃ KHÔI PHỤC</b>\n• <b>Hạng mục:</b> {category}\n• <b>Sự kiện:</b> {title}\n• <b>Trạng thái:</b> {detail}\n• <b>Thời gian:</b> <code>{time}</code>\n{link_line}',
    "alert_min_level": "warn",
    "alert_fail_threshold": "2",
    "alert_cooldown_min": "60",
    "alert_send_resolved": "1",
    "alert_quiet_enabled": "0",
    "alert_quiet_start": "22:00",
    "alert_quiet_end": "07:00",
    "alert_quiet_allow_crit": "1",
    "alert_mute_until": "0",
    "alert_rule_device_down": "1",
    "alert_rule_reboot": "1",
    "alert_rule_wan_vpn": "1",
    "alert_rule_ping": "1",
    "alert_rule_l1l2": "1",
    "alert_rule_dom": "1",
    "alert_rule_wifi": "1",
    "alert_rule_nas": "1",
    "alert_rule_resource": "1",
    "alert_cpu_pct": "90",
    "alert_ram_pct": "90",
    "alert_temp_c": "70",
    "alert_nas_vol_pct": "85",
    "alert_sw_full_pct": "90",
    "ping_enabled": "1",
    "ping_retention_days": "30",
}

_CACHE_LOCK = threading.Lock()
_CACHE_STORE = {}


def cache_get(key, ttl_sec):
    now = time.monotonic()
    with _CACHE_LOCK:
        entry = _CACHE_STORE.get(key)
        if entry is not None and (now - entry[0]) <= ttl_sec:
            return entry[1]
    return None


def cache_set(key, val):
    with _CACHE_LOCK:
        if len(_CACHE_STORE) > 256:
            now = time.monotonic()
            for k in [k for k, v in _CACHE_STORE.items() if now - v[0] > 120]:
                _CACHE_STORE.pop(k, None)
        _CACHE_STORE[key] = (time.monotonic(), val)
    return val


def cache_invalidate(prefixes=None):
    with _CACHE_LOCK:
        if not prefixes:
            _CACHE_STORE.clear()
            return
        if isinstance(prefixes, str):
            prefixes = (prefixes,)
        for k in [k for k in _CACHE_STORE if any(k.startswith(p) for p in prefixes)]:
            _CACHE_STORE.pop(k, None)


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=15000;")
    return conn


def get_metrics_conn():
    conn = sqlite3.connect(METRICS_DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000;")
    conn.execute("PRAGMA temp_store=MEMORY;")
    conn.execute("PRAGMA cache_size=-16000;")
    return conn


def get_settings(conn=None):
    close = conn is None
    if close:
        conn = get_conn()
    try:
        return {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM settings").fetchall()}
    finally:
        if close:
            conn.close()


def get_metrics_settings(conn=None):
    st = get_settings(conn)
    def _gi(k, lo, hi, df):
        try:
            return max(lo, min(hi, int(st.get(k) if st.get(k) not in (None, "") else df)))
        except Exception:
            return df
    return {
        "metrics_enabled": str(st.get("metrics_enabled", "1")).strip() not in ("0", "false", "False"),
        "metrics_interval_sec": _gi("metrics_interval_sec", 30, 900, 60),
        "metrics_raw_days": _gi("metrics_raw_days", 1, 90, 7),
        "metrics_5m_days": _gi("metrics_5m_days", 7, 365, 30),
        "metrics_1h_days": _gi("metrics_1h_days", 30, 1095, 365),
        "metrics_1d_days": _gi("metrics_1d_days", 30, 1825, 365),
    }


def init_db():
    from features.dashboard import default_dashboard_layouts
    with DB_LOCK:
        conn = get_conn()
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
                CREATE TABLE IF NOT EXISTS devices (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    hostname TEXT NOT NULL, ip TEXT NOT NULL UNIQUE,
                    role TEXT NOT NULL DEFAULT 'switch', location TEXT DEFAULT '', model TEXT DEFAULT '',
                    snmp_type TEXT NOT NULL DEFAULT 'qbridge', snmp_version TEXT NOT NULL DEFAULT '2c',
                    snmp_community TEXT DEFAULT '', snmp_v3_user TEXT DEFAULT '',
                    snmp_v3_level TEXT DEFAULT 'authPriv', snmp_v3_auth_proto TEXT DEFAULT 'SHA',
                    snmp_v3_auth_pass TEXT DEFAULT '', snmp_v3_priv_proto TEXT DEFAULT 'AES',
                    snmp_v3_priv_pass TEXT DEFAULT '', ios_vlans TEXT DEFAULT '',
                    copper_count INTEGER NOT NULL DEFAULT 24, sfp_count INTEGER NOT NULL DEFAULT 4,
                    enabled INTEGER NOT NULL DEFAULT 1, sort_order INTEGER NOT NULL DEFAULT 100,
                    auto_override INTEGER NOT NULL DEFAULT 0, sys_descr TEXT DEFAULT '',
                    sys_uptime TEXT DEFAULT '', serial_num TEXT DEFAULT '',
                    cpu_pct INTEGER DEFAULT -1, cpu_1m INTEGER DEFAULT -1, cpu_5m INTEGER DEFAULT -1,
                    mem_used_bytes INTEGER DEFAULT 0, mem_total_bytes INTEGER DEFAULT 0, mem_pct REAL DEFAULT -1,
                    temp_c REAL DEFAULT -1, temp_state TEXT DEFAULT '',
                    fan_state TEXT DEFAULT '', psu_state TEXT DEFAULT '',
                    session_count INTEGER DEFAULT -1,
                    last_poll_at TEXT DEFAULT '', last_poll_status TEXT DEFAULT 'pending', last_poll_error TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS ports (
                    device_id INTEGER NOT NULL, if_index INTEGER NOT NULL, name TEXT NOT NULL,
                    description TEXT DEFAULT '', if_type INTEGER DEFAULT 6, media_type TEXT DEFAULT 'RJ45',
                    mtu INTEGER DEFAULT 0, duplex TEXT DEFAULT '',
                    admin_status INTEGER DEFAULT 2, oper_status INTEGER DEFAULT 2, speed_mbps INTEGER DEFAULT 0,
                    mode TEXT DEFAULT '', vlan TEXT DEFAULT '', voice_vlan TEXT DEFAULT '',
                    ip_addr TEXT DEFAULT '', parent_if_index INTEGER DEFAULT 0,
                    parent_if_name TEXT DEFAULT '', member_ports TEXT DEFAULT '',
                    in_octets INTEGER DEFAULT 0, out_octets INTEGER DEFAULT 0,
                    in_bps INTEGER DEFAULT 0, out_bps INTEGER DEFAULT 0,
                    poe_status TEXT DEFAULT '', traffic_updated_at REAL DEFAULT 0,
                    is_uplink INTEGER DEFAULT 0, is_lag INTEGER DEFAULT 0, is_physical INTEGER DEFAULT 1,
                    last_seen_up TEXT DEFAULT '', last_devices_json TEXT DEFAULT '[]',
                    current_mac_count INTEGER DEFAULT 0, updated_at TEXT DEFAULT '',
                    PRIMARY KEY (device_id, if_index),
                    FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS port_parent_overrides (
                    device_id INTEGER NOT NULL,
                    if_index INTEGER NOT NULL,
                    parent_if_index INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (device_id, if_index),
                    FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS port_type_overrides (
                    device_id INTEGER NOT NULL,
                    if_index INTEGER NOT NULL,
                    mode_override TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (device_id, if_index),
                    FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS topo_positions (
                    node_key TEXT PRIMARY KEY,
                    x REAL NOT NULL DEFAULT 0,
                    y REAL NOT NULL DEFAULT 0,
                    zone TEXT DEFAULT '',
                    updated_at TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS topo_manual_links (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    src_key TEXT NOT NULL,
                    src_if_index INTEGER DEFAULT 0,
                    src_port_name TEXT DEFAULT '',
                    dst_key TEXT NOT NULL,
                    dst_if_index INTEGER DEFAULT 0,
                    dst_port_name TEXT DEFAULT '',
                    label TEXT DEFAULT '',
                    speed_mbps INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS topo_hidden_links (
                    link_key TEXT PRIMARY KEY,
                    hidden_at TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS topo_wan_meta (
                    wan_key TEXT PRIMARY KEY,
                    cloud_name TEXT DEFAULT '',
                    gateway_ip TEXT DEFAULT '',
                    hidden INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS mac_entries (
                    device_id INTEGER NOT NULL, if_index INTEGER NOT NULL, vlan INTEGER NOT NULL DEFAULT 0,
                    mac TEXT NOT NULL, ip TEXT DEFAULT '',
                    PRIMARY KEY (device_id, if_index, vlan, mac),
                    FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS neighbors (
                    device_id INTEGER NOT NULL, if_index INTEGER NOT NULL, protocol TEXT NOT NULL,
                    remote_name TEXT DEFAULT '', remote_port TEXT DEFAULT '', remote_platform TEXT DEFAULT '',
                    remote_ip TEXT DEFAULT '', remote_mac TEXT DEFAULT '', capabilities TEXT DEFAULT '',
                    FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS arp_table (
                    ip TEXT NOT NULL, mac TEXT NOT NULL, gateway_id INTEGER NOT NULL,
                    if_index INTEGER DEFAULT 0, if_name TEXT DEFAULT '', updated_at TEXT DEFAULT '',
                    PRIMARY KEY (ip, mac, gateway_id),
                    FOREIGN KEY (gateway_id) REFERENCES devices(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS poll_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT, finished_at TEXT, status TEXT, summary TEXT
                );
                CREATE TABLE IF NOT EXISTS report_templates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    is_default INTEGER NOT NULL DEFAULT 0,
                    config_json TEXT NOT NULL,
                    updated_at TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS dashboard_layouts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    is_default INTEGER NOT NULL DEFAULT 0,
                    config_json TEXT NOT NULL,
                    updated_at TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS alert_states (
                    alert_key TEXT PRIMARY KEY,
                    category TEXT DEFAULT '',
                    level TEXT DEFAULT 'warn',
                    title TEXT DEFAULT '',
                    detail TEXT DEFAULT '',
                    device_id INTEGER DEFAULT 0,
                    role TEXT DEFAULT '',
                    if_index INTEGER DEFAULT 0,
                    target_id INTEGER DEFAULT 0,
                    fail_count INTEGER NOT NULL DEFAULT 0,
                    active INTEGER NOT NULL DEFAULT 0,
                    muted_until INTEGER NOT NULL DEFAULT 0,
                    first_seen_ts INTEGER NOT NULL DEFAULT 0,
                    last_seen_ts INTEGER NOT NULL DEFAULT 0,
                    last_sent_ts INTEGER NOT NULL DEFAULT 0,
                    last_resolved_ts INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS alert_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts INTEGER NOT NULL,
                    time_str TEXT DEFAULT '',
                    event_type TEXT NOT NULL DEFAULT 'alert',
                    level TEXT DEFAULT 'warn',
                    category TEXT DEFAULT '',
                    alert_key TEXT DEFAULT '',
                    title TEXT DEFAULT '',
                    detail TEXT DEFAULT '',
                    tg_status TEXT DEFAULT 'skipped',
                    tg_response TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS device_uptime_track (
                    device_id INTEGER PRIMARY KEY,
                    uptime_sec INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT DEFAULT '',
                    FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS ping_targets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    host TEXT NOT NULL,
                    probe_type TEXT NOT NULL DEFAULT 'icmp',
                    port INTEGER NOT NULL DEFAULT 0,
                    group_name TEXT DEFAULT 'Internet / DNS',
                    interval_sec INTEGER NOT NULL DEFAULT 60,
                    warn_ms REAL NOT NULL DEFAULT 80.0,
                    crit_ms REAL NOT NULL DEFAULT 200.0,
                    warn_loss_pct REAL NOT NULL DEFAULT 20.0,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    last_status TEXT DEFAULT 'pending',
                    last_rtt_ms REAL,
                    last_rtt_min REAL,
                    last_rtt_max REAL,
                    last_jitter_ms REAL,
                    last_loss_pct REAL,
                    last_status_code INTEGER DEFAULT 0,
                    ssl_days_left INTEGER DEFAULT -1,
                    last_detail TEXT DEFAULT '',
                    last_checked_at TEXT DEFAULT '',
                    created_at TEXT DEFAULT ''
                );
                """
            )
            dev_cols = {r["name"] for r in conn.execute("PRAGMA table_info(devices)").fetchall()}
            for col_name, col_def in (
                ("auto_override", "INTEGER NOT NULL DEFAULT 0"),
                ("serial_num", "TEXT DEFAULT ''"), ("cpu_pct", "INTEGER DEFAULT -1"),
                ("cpu_1m", "INTEGER DEFAULT -1"), ("cpu_5m", "INTEGER DEFAULT -1"),
                ("mem_used_bytes", "INTEGER DEFAULT 0"), ("mem_total_bytes", "INTEGER DEFAULT 0"),
                ("mem_pct", "REAL DEFAULT -1"), ("temp_c", "REAL DEFAULT -1"),
                ("temp_state", "TEXT DEFAULT ''"), ("fan_state", "TEXT DEFAULT ''"),
                ("psu_state", "TEXT DEFAULT ''"), ("session_count", "INTEGER DEFAULT -1"),
                ("clients_count", "INTEGER DEFAULT -1"), ("ap_json", "TEXT DEFAULT ''"), ("nas_json", "TEXT DEFAULT ''"),
            ):
                if col_name not in dev_cols:
                    conn.execute(f"ALTER TABLE devices ADD COLUMN {col_name} {col_def}")

            port_cols = {r["name"] for r in conn.execute("PRAGMA table_info(ports)").fetchall()}
            for col_name, col_def in (
                ("media_type", "TEXT DEFAULT 'RJ45'"), ("mtu", "INTEGER DEFAULT 0"),
                ("duplex", "TEXT DEFAULT ''"), ("in_octets", "INTEGER DEFAULT 0"),
                ("out_octets", "INTEGER DEFAULT 0"), ("in_bps", "INTEGER DEFAULT 0"),
                ("out_bps", "INTEGER DEFAULT 0"), ("poe_status", "TEXT DEFAULT ''"),
                ("traffic_updated_at", "REAL DEFAULT 0"), ("ip_addr", "TEXT DEFAULT ''"),
                ("parent_if_index", "INTEGER DEFAULT 0"), ("parent_if_name", "TEXT DEFAULT ''"),
                ("member_ports", "TEXT DEFAULT ''"),
                ("in_errors", "INTEGER DEFAULT 0"), ("out_errors", "INTEGER DEFAULT 0"),
                ("in_discards", "INTEGER DEFAULT 0"), ("out_discards", "INTEGER DEFAULT 0"),
                ("fcs_errors", "INTEGER DEFAULT 0"), ("align_errors", "INTEGER DEFAULT 0"),
                ("late_collisions", "INTEGER DEFAULT 0"), ("frame_too_longs", "INTEGER DEFAULT 0"),
                ("symbol_errors", "INTEGER DEFAULT 0"),
                ("err_in_rate", "REAL DEFAULT 0"), ("err_out_rate", "REAL DEFAULT 0"),
                ("disc_in_rate", "REAL DEFAULT 0"), ("disc_out_rate", "REAL DEFAULT 0"),
                ("fcs_rate", "REAL DEFAULT 0"), ("prev_speed_mbps", "INTEGER DEFAULT 0"),
                ("diag_level", "TEXT DEFAULT 'ok'"), ("diag_summary", "TEXT DEFAULT ''"),
                ("diag_json", "TEXT DEFAULT '[]'"), ("dom_json", "TEXT DEFAULT ''"), ("err_updated_at", "REAL DEFAULT 0"),
                ("in_ucast_pkts", "INTEGER DEFAULT 0"), ("out_ucast_pkts", "INTEGER DEFAULT 0"),
                ("err_in_pct", "REAL DEFAULT 0"), ("err_out_pct", "REAL DEFAULT 0"),
                ("disc_in_pct", "REAL DEFAULT 0"), ("disc_out_pct", "REAL DEFAULT 0"),
            ):
                if col_name not in port_cols:
                    conn.execute(f"ALTER TABLE ports ADD COLUMN {col_name} {col_def}")

            arp_cols = {r["name"] for r in conn.execute("PRAGMA table_info(arp_table)").fetchall()}
            if "if_index" not in arp_cols: conn.execute("ALTER TABLE arp_table ADD COLUMN if_index INTEGER DEFAULT 0")
            if "if_name" not in arp_cols: conn.execute("ALTER TABLE arp_table ADD COLUMN if_name TEXT DEFAULT ''")

            _def_settings = {
                "poll_interval_min": "5", "yellow_days": "7", "snmp_timeout": "3",
                "snmp_retries": "1", "default_snmp_version": "2c", "default_snmp_community": "",
            }
            _def_settings.update(METRICS_DEFAULTS)
            _def_settings.update(ALERT_DEFAULTS)
            for k, v in _def_settings.items():
                conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

            if conn.execute("SELECT COUNT(*) FROM report_templates").fetchone()[0] == 0:
                _t_ts = now_str()
                _tpl_tech = {
                    "title": "BÁO CÁO KỸ THUẬT VẬN HÀNH HẠ TẦNG MẠNG",
                    "org": "Phòng Hạ tầng CNTT / Hệ thống Mạng",
                    "author": "IT Systems & Network Admin",
                    "range": "7d",
                    "location_filter": "",
                    "top_limit": 10,
                    "topo_mode": "compact",
                    "topo_show_wan": True,
                    "notes": "Hệ thống mạng vận hành ổn định trong kỳ báo cáo. Rà soát các thiết bị có dấu hiệu khởi động lại, đường trục tải đỉnh >70%, cảnh báo L1/L2 và suy hao quang DOM (nếu có) trong khung bảo trì định kỳ.",
                    "sections": [
                        {"id": "kpi", "title": "1. Tóm tắt điều hành (Executive KPI)", "enabled": True},
                        {"id": "topology", "title": "2. Mô hình kết nối mạng (Network Topology)", "enabled": True},
                        {"id": "wan", "title": "3. Hiệu năng & Độ ổn định đường truyền Internet (WAN)", "enabled": True},
                        {"id": "vpn", "title": "4. Trạng thái & Lưu lượng hầm VPN chi nhánh (Site-to-Site)", "enabled": True},
                        {"id": "health", "title": "5. Sức khỏe, Độ ổn định & Phát hiện Reboot thiết bị", "enabled": True},
                        {"id": "top_ports", "title": "6. Phân tích lưu lượng: Đường trục (% bão hòa) & Top cổng đầu cuối", "enabled": True},
                        {"id": "capacity", "title": "7. Quy hoạch cổng, Switch sắp đầy & Dấu chân đầu cuối", "enabled": True},
                        {"id": "diagnostics", "title": "8. Chẩn đoán Lỗi gói tin & Tầng vật lý (L1/L2)", "enabled": True},
                        {"id": "optical", "title": "9. Giám sát Công suất quang SFP / SFP+ (Optical DOM)", "enabled": True},
                        {"id": "inventory", "title": "10. Kiểm kê tài sản thiết bị mạng (Inventory)", "enabled": False},
                        {"id": "notes", "title": "11. Nhận xét & Kế hoạch kỳ tới", "enabled": True},
                    ],
                }
                _tpl_exec = {
                    "title": "BÁO CÁO QUẢN TRỊ HẠ TẦNG MẠNG (BAN LÃNH ĐẠO)",
                    "org": "Phòng Hạ tầng CNTT",
                    "author": "IT Systems",
                    "range": "30d",
                    "location_filter": "",
                    "top_limit": 5,
                    "topo_mode": "compact",
                    "topo_show_wan": True,
                    "notes": "Tổng hợp tình trạng sẵn sàng hệ thống, mô hình kết nối, hiệu năng đường truyền Internet giờ hành chính, kết nối VPN chi nhánh và năng lực cổng trống toàn văn phòng.",
                    "sections": [
                        {"id": "kpi", "title": "1. Chỉ số tổng quan hệ thống", "enabled": True},
                        {"id": "topology", "title": "2. Mô hình hạ tầng mạng hiện tại", "enabled": True},
                        {"id": "wan", "title": "3. Hiệu năng & Độ ổn định đường truyền Internet (WAN)", "enabled": True},
                        {"id": "vpn", "title": "4. Kết nối VPN chi nhánh (Site-to-Site)", "enabled": True},
                        {"id": "capacity", "title": "5. Quy hoạch cổng & Cảnh báo mở rộng theo tầng", "enabled": True},
                        {"id": "diagnostics", "title": "6. Cảnh báo sự cố cần lưu ý", "enabled": True},
                        {"id": "health", "title": "7. Sức khỏe thiết bị", "enabled": False},
                        {"id": "top_ports", "title": "8. Phân tích lưu lượng Uplink & Access", "enabled": False},
                        {"id": "optical", "title": "9. Công suất quang SFP", "enabled": False},
                        {"id": "inventory", "title": "10. Kiểm kê tài sản thiết bị", "enabled": False},
                        {"id": "notes", "title": "11. Đề xuất & Kế hoạch kỳ tới", "enabled": True},
                    ],
                }
                conn.executemany(
                    "INSERT INTO report_templates (name, is_default, config_json, updated_at) VALUES (?,?,?,?)",
                    [
                        ("Báo cáo Quản trị (Gửi Lãnh đạo — Gọn + Mô hình)", 1, json.dumps(_tpl_exec, ensure_ascii=False), _t_ts),
                        ("Báo cáo Kỹ thuật (Vận hành chi tiết đầy đủ)", 0, json.dumps(_tpl_tech, ensure_ascii=False), _t_ts),
                    ],
                )
            if conn.execute("SELECT COUNT(*) FROM dashboard_layouts").fetchone()[0] == 0:
                _d_ts = now_str()
                conn.executemany(
                    "INSERT INTO dashboard_layouts (name, is_default, config_json, updated_at) VALUES (?,?,?,?)",
                    [(nm, is_d, json.dumps(cfg, ensure_ascii=False), _d_ts) for nm, is_d, cfg in default_dashboard_layouts()],
                )
            conn.executescript(
                """
                CREATE INDEX IF NOT EXISTS idx_neighbors_dev ON neighbors(device_id, if_index);
                CREATE INDEX IF NOT EXISTS idx_arp_gw ON arp_table(gateway_id, ip);
                CREATE INDEX IF NOT EXISTS idx_arp_mac ON arp_table(mac);
                CREATE INDEX IF NOT EXISTS idx_mac_ip ON mac_entries(ip);
                CREATE INDEX IF NOT EXISTS idx_mac_mac ON mac_entries(mac);
                CREATE INDEX IF NOT EXISTS idx_ports_mode ON ports(device_id, mode);
                CREATE INDEX IF NOT EXISTS idx_alert_hist_ts ON alert_history(ts DESC);
                CREATE INDEX IF NOT EXISTS idx_alert_states_act ON alert_states(active, level);
                """
            )
            if conn.execute("SELECT COUNT(*) FROM ping_targets").fetchone()[0] == 0:
                _p_ts = now_str()
                conn.executemany(
                    "INSERT INTO ping_targets (name, host, probe_type, port, group_name, interval_sec, warn_ms, crit_ms, warn_loss_pct, enabled, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    [
                        ("Cloudflare DNS", "1.1.1.1", "icmp", 0, "Internet / DNS", 60, 60.0, 150.0, 20.0, 1, _p_ts),
                        ("Google DNS", "8.8.8.8", "icmp", 0, "Internet / DNS", 60, 60.0, 150.0, 20.0, 1, _p_ts),
                    ],
                )
            conn.commit()
        finally:
            conn.close()


def init_metrics_db():
    with METRICS_DB_LOCK:
        is_new = not os.path.exists(METRICS_DB_PATH) or os.path.getsize(METRICS_DB_PATH) == 0
        conn = sqlite3.connect(METRICS_DB_PATH, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            if is_new:
                conn.execute("PRAGMA page_size = 4096;")
                conn.execute("PRAGMA auto_vacuum = INCREMENTAL;")
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS metrics_meta (key TEXT PRIMARY KEY, value TEXT);
                CREATE TABLE IF NOT EXISTS device_metrics (
                    device_id INTEGER NOT NULL,
                    ts INTEGER NOT NULL,
                    cpu_pct INTEGER,
                    mem_pct REAL,
                    temp_c REAL,
                    session_count INTEGER,
                    ports_up INTEGER,
                    poll_ok INTEGER NOT NULL DEFAULT 1,
                    PRIMARY KEY (device_id, ts)
                ) WITHOUT ROWID;
                CREATE TABLE IF NOT EXISTS port_metrics (
                    device_id INTEGER NOT NULL,
                    if_index INTEGER NOT NULL,
                    ts INTEGER NOT NULL,
                    in_bps INTEGER,
                    out_bps INTEGER,
                    oper_status INTEGER,
                    speed_mbps INTEGER,
                    dt_sec INTEGER,
                    PRIMARY KEY (device_id, if_index, ts)
                ) WITHOUT ROWID;
                CREATE TABLE IF NOT EXISTS device_metrics_rollup (
                    device_id INTEGER NOT NULL,
                    bucket_sec INTEGER NOT NULL,
                    bucket_ts INTEGER NOT NULL,
                    cpu_avg REAL,
                    cpu_max INTEGER,
                    mem_avg REAL,
                    mem_max REAL,
                    temp_max REAL,
                    sess_avg REAL,
                    sess_max INTEGER,
                    samples INTEGER NOT NULL DEFAULT 0,
                    ok_samples INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (device_id, bucket_sec, bucket_ts)
                ) WITHOUT ROWID;
                CREATE TABLE IF NOT EXISTS port_metrics_rollup (
                    device_id INTEGER NOT NULL,
                    if_index INTEGER NOT NULL,
                    bucket_sec INTEGER NOT NULL,
                    bucket_ts INTEGER NOT NULL,
                    in_avg INTEGER,
                    in_max INTEGER,
                    out_avg INTEGER,
                    out_max INTEGER,
                    in_bytes INTEGER,
                    out_bytes INTEGER,
                    speed_mbps INTEGER,
                    samples INTEGER NOT NULL DEFAULT 0,
                    up_samples INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (device_id, if_index, bucket_sec, bucket_ts)
                ) WITHOUT ROWID;
                CREATE TABLE IF NOT EXISTS port_error_metrics (
                    device_id INTEGER NOT NULL,
                    if_index INTEGER NOT NULL,
                    ts INTEGER NOT NULL,
                    in_err_d INTEGER DEFAULT 0,
                    out_err_d INTEGER DEFAULT 0,
                    fcs_d INTEGER DEFAULT 0,
                    in_disc_d INTEGER DEFAULT 0,
                    out_disc_d INTEGER DEFAULT 0,
                    PRIMARY KEY (device_id, if_index, ts)
                ) WITHOUT ROWID;
                CREATE TABLE IF NOT EXISTS ping_samples (
                    target_id INTEGER NOT NULL,
                    ts INTEGER NOT NULL,
                    ok INTEGER NOT NULL DEFAULT 0,
                    rtt_ms REAL,
                    rtt_min REAL,
                    rtt_max REAL,
                    jitter_ms REAL,
                    loss_pct REAL,
                    status_code INTEGER DEFAULT 0,
                    PRIMARY KEY (target_id, ts)
                ) WITHOUT ROWID;
                """
            )
            conn.executescript(
                """
                CREATE INDEX IF NOT EXISTS idx_pm_ts ON port_metrics(ts);
                CREATE INDEX IF NOT EXISTS idx_dm_ts ON device_metrics(ts);
                CREATE INDEX IF NOT EXISTS idx_pmr_bucket_ts ON port_metrics_rollup(bucket_sec, bucket_ts);
                CREATE INDEX IF NOT EXISTS idx_dmr_bucket_ts ON device_metrics_rollup(bucket_sec, bucket_ts);
                CREATE INDEX IF NOT EXISTS idx_pem_ts ON port_error_metrics(ts);
                CREATE INDEX IF NOT EXISTS idx_pings_ts ON ping_samples(ts);
                """
            )
            conn.commit()
        finally:
            conn.close()
