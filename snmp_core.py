#!/usr/bin/env python3
"""SNMP OID constants, net-snmp wrappers (snmpget/snmpwalk/snmpbulkwalk), and pure parsing helpers."""
from datetime import datetime
import ipaddress, re, shutil, subprocess

V3_LEVELS = {"noAuthNoPriv", "authNoPriv", "authPriv"}
V3_AUTH_PROTOS = {"MD5", "SHA", "SHA-224", "SHA-256", "SHA-384", "SHA-512"}
V3_PRIV_PROTOS = {"DES", "AES", "AES-192", "AES-256"}

SKIP_IF_PREFIXES = (
    "vlan", "vl", "po", "port-channel", "lag", "ch", "null", "nu", "lo",
    "stack", "bvi", "tunnel", "tu", "mgmt", "oob", "cpu", "unrouted",
    "bluetooth", "appgigabitethernet", "ap", "usb", "console", "con", "aux",
    "svi", "vrf", "erspan", "internal", "virtual", "br", "switch", "dot1q",
    "mef", "l2", "l3", "eth-trunk", "nve", "veth", "docker", "sit", "dummy",
)
SKIP_DESCR_KEYWORDS = (
    "vlan", "loopback", "null", "tunnel", "virtual", "stack", "cpu",
    "out-of-band", "oob", "console", "usb", "port-channel", "port-aggregator",
    "link aggregation", "sub-interface", "software loopback", "internal",
    "unrouted", "bluetooth", "appgigabit",
)
PHYS_NAME_RE = re.compile(
    r"^(?:gi|gig|gigabit[-_]?ethernet|gigaethernet|ge|g|fa|fast[-_]?ethernet|"
    r"te|ten[-_]?gigabit[-_]?ethernet|tg|t|10g[-_]?ethernet|10ge|"
    r"twe|twentyfivegige|25g[-_]?ethernet|25ge|fo|forty[-_]?gigabit[-_]?ethernet|fg|"
    r"xe|xge|xg|eth|ethernet|sfp\+?|qsfp\+?|combo|port|interface)"
    r"\s*\d+(?:/\d+){0,2}$",
    re.I,
)
PHYS_IF_TYPES = {6, 7, 62, 69, 117, 169}
STACK_GHOST_RE = re.compile(r"^[a-z\-_]*([2-9]|\d{2,})/\d+/\d+$", re.I)

FGT_PHYS_RE = re.compile(r"^(?:port\d+|wan\d*|dmz\d*|mgmt\d*|ha\d*|x\d+|s\d+|internal\d+|lan\d*|aux\d*|sfp\d*|qsfp\d*|eth\d+|a|b)$", re.I)
FGT_SKIP_RE = re.compile(r"^(?:lo|loopback|null|npu|vlink|ssl\.|ssl$|l2t|naf|wqt|modem|wwan|vsys|gre|sit|dummy|for_)", re.I)
FGT_LAG_RE = re.compile(r"^(?:fortilink|agg\w*|lag\w*|lacp\w*|po\d+|port-channel\d*)$", re.I)
FGT_TUNNEL_RE = re.compile(r"(?:^|[_\-])(?:tun|tunnel|vpn|ipsec)(?:[_\-]|$|\d)", re.I)
AP_NAME_RE = re.compile(r"^(?:ap[-_]|uap|u6[-_]|u7[-_]|unifi|aruba[-_]?ap)", re.I)

# --- System & Entity MIB ---
OID_SYS_DESCR = ".1.3.6.1.2.1.1.1.0"
OID_SYS_OBJID = ".1.3.6.1.2.1.1.2.0"
OID_SYS_UPTIME = ".1.3.6.1.2.1.1.3.0"
OID_SYS_NAME = ".1.3.6.1.2.1.1.5.0"
OID_SYS_LOC = ".1.3.6.1.2.1.1.6.0"
OID_IP_FWD = ".1.3.6.1.2.1.4.1.0"

OID_ENT_DESCR = ".1.3.6.1.2.1.47.1.1.1.1.2"
OID_ENT_CLASS = ".1.3.6.1.2.1.47.1.1.1.1.5"
OID_ENT_SERIAL = ".1.3.6.1.2.1.47.1.1.1.1.11"
OID_ENT_MODEL = ".1.3.6.1.2.1.47.1.1.1.1.13"

# --- Fortinet System MIB ---
OID_FGT_SERIAL = ".1.3.6.1.4.1.12356.100.1.1.1.0"
OID_FGT_VERSION = ".1.3.6.1.4.1.12356.101.4.1.1.0"
OID_FGT_CPU = ".1.3.6.1.4.1.12356.101.4.1.3.0"
OID_FGT_MEM_PCT = ".1.3.6.1.4.1.12356.101.4.1.4.0"
OID_FGT_MEM_CAP_KB = ".1.3.6.1.4.1.12356.101.4.1.5.0"
OID_FGT_SESSIONS = ".1.3.6.1.4.1.12356.101.4.1.8.0"
OID_FGT_SENSOR_NAME = ".1.3.6.1.4.1.12356.101.4.3.2.1.2"
OID_FGT_SENSOR_VAL = ".1.3.6.1.4.1.12356.101.4.3.2.1.3"
OID_FGT_SENSOR_ALARM = ".1.3.6.1.4.1.12356.101.4.3.2.1.4"

# --- Health ---
OID_CISCO_CPU_5S_REV = ".1.3.6.1.4.1.9.9.109.1.1.1.1.6"
OID_CISCO_CPU_1M_REV = ".1.3.6.1.4.1.9.9.109.1.1.1.1.7"
OID_CISCO_CPU_5M_REV = ".1.3.6.1.4.1.9.9.109.1.1.1.1.8"
OID_CISCO_CPU_5S_OLD = ".1.3.6.1.4.1.9.9.109.1.1.1.1.3"
OID_CISCO_CPU_1M_OLD = ".1.3.6.1.4.1.9.9.109.1.1.1.1.4"
OID_CISCO_CPU_5M_OLD = ".1.3.6.1.4.1.9.9.109.1.1.1.1.5"
OID_CISCO_PROC_MEM_USED = ".1.3.6.1.4.1.9.9.109.1.1.1.1.12"
OID_CISCO_PROC_MEM_FREE = ".1.3.6.1.4.1.9.9.109.1.1.1.1.13"
OID_CISCO_MEM_NAME = ".1.3.6.1.4.1.9.9.48.1.1.1.2"
OID_CISCO_MEM_USED = ".1.3.6.1.4.1.9.9.48.1.1.1.5"
OID_CISCO_MEM_FREE = ".1.3.6.1.4.1.9.9.48.1.1.1.6"
OID_CISCO_TEMP_VAL = ".1.3.6.1.4.1.9.9.13.1.3.1.3"
OID_CISCO_TEMP_STATE = ".1.3.6.1.4.1.9.9.13.1.3.1.6"
OID_CISCO_FAN_STATE = ".1.3.6.1.4.1.9.9.13.1.4.1.3"
OID_CISCO_PSU_STATE = ".1.3.6.1.4.1.9.9.13.1.5.1.3"
OID_CISCOSB_CPU_1S = ".1.3.6.1.4.1.9.6.1.101.1.7.0"
OID_CISCOSB_CPU_1M = ".1.3.6.1.4.1.9.6.1.101.1.8.0"
OID_CISCOSB_CPU_5M = ".1.3.6.1.4.1.9.6.1.101.1.9.0"

OID_HR_STOR_TYPE = ".1.3.6.1.2.1.25.2.3.1.2"
OID_HR_STOR_DESCR = ".1.3.6.1.2.1.25.2.3.1.3"
OID_HR_STOR_UNITS = ".1.3.6.1.2.1.25.2.3.1.4"
OID_HR_STOR_SIZE = ".1.3.6.1.2.1.25.2.3.1.5"
OID_HR_STOR_USED = ".1.3.6.1.2.1.25.2.3.1.6"
OID_HR_STOR_RAM_TYPE = ".1.3.6.1.2.1.25.2.1.2"
OID_HR_PROC_LOAD = ".1.3.6.1.2.1.25.3.3.1.2"

OID_ENT_SENS_TYPE = ".1.3.6.1.2.1.99.1.1.1.1"
OID_ENT_SENS_SCALE = ".1.3.6.1.2.1.99.1.1.1.2"
OID_ENT_SENS_PREC = ".1.3.6.1.2.1.99.1.1.1.3"
OID_ENT_SENS_VAL = ".1.3.6.1.2.1.99.1.1.1.4"
OID_ENT_SENS_OPER = ".1.3.6.1.2.1.99.1.1.1.5"

# --- IF-MIB / ifStackTable / IP-MIB / EtherLike / PoE ---
OID_IF_DESCR = ".1.3.6.1.2.1.2.2.1.2"
OID_IF_TYPE = ".1.3.6.1.2.1.2.2.1.3"
OID_IF_MTU = ".1.3.6.1.2.1.2.2.1.4"
OID_IF_SPEED = ".1.3.6.1.2.1.2.2.1.5"
OID_IF_ADMIN = ".1.3.6.1.2.1.2.2.1.7"
OID_IF_OPER = ".1.3.6.1.2.1.2.2.1.8"
OID_IF_NAME = ".1.3.6.1.2.1.31.1.1.1.1"
OID_IF_HC_IN_OCTETS = ".1.3.6.1.2.1.31.1.1.1.6"
OID_IF_HC_OUT_OCTETS = ".1.3.6.1.2.1.31.1.1.1.10"
OID_IF_HIGH_SPEED = ".1.3.6.1.2.1.31.1.1.1.15"
OID_IF_ALIAS = ".1.3.6.1.2.1.31.1.1.1.18"
OID_IF_STACK_STATUS = ".1.3.6.1.2.1.31.1.2.1.3"  # RFC 2863: .<higher>.<lower>
OID_DOT3_DUPLEX = ".1.3.6.1.2.1.10.7.2.1.19"
OID_POE_STATUS = ".1.3.6.1.2.1.105.1.1.1.6"
# --- Packet Errors, Discards & EtherLike L1/L2 Diagnostics ---
OID_IF_IN_UCAST_PKTS = ".1.3.6.1.2.1.2.2.1.11"
OID_IF_IN_DISCARDS = ".1.3.6.1.2.1.2.2.1.13"
OID_IF_IN_ERRORS = ".1.3.6.1.2.1.2.2.1.14"
OID_IF_OUT_UCAST_PKTS = ".1.3.6.1.2.1.2.2.1.17"
OID_IF_OUT_DISCARDS = ".1.3.6.1.2.1.2.2.1.19"
OID_IF_OUT_ERRORS = ".1.3.6.1.2.1.2.2.1.20"
OID_IF_HC_IN_UCAST_PKTS = ".1.3.6.1.2.1.31.1.1.1.7"
OID_IF_HC_OUT_UCAST_PKTS = ".1.3.6.1.2.1.31.1.1.1.11"
OID_DOT3_ALIGN_ERR = ".1.3.6.1.2.1.10.7.2.1.2"
OID_DOT3_FCS_ERR = ".1.3.6.1.2.1.10.7.2.1.3"
OID_DOT3_LATE_COLL = ".1.3.6.1.2.1.10.7.2.1.7"
OID_DOT3_TOO_LONG = ".1.3.6.1.2.1.10.7.2.1.13"
OID_DOT3_SYMBOL_ERR = ".1.3.6.1.2.1.10.7.2.1.16"
# --- Optical DOM (PLANET/BDCOM NMS-IF-MIB, Cisco SB CISCOSB-PHY-MIB, Cisco IOS ENTITY-SENSOR) ---
OID_PLANET_SFP_BASE = ".1.3.6.1.4.1.10456.9.63.1.7.1"
OID_CISCOSB_PHY_RES = ".1.3.6.1.4.1.9.6.1.101.90.1.2.1.3"
OID_CISCOSB_PHY_UNIT = ".1.3.6.1.4.1.9.6.1.101.90.1.2.1.4"
OID_CISCOSB_PHY_ALARM = ".1.3.6.1.4.1.9.6.1.101.90.1.2.1.5"
OID_CISCO_ENTSENS_TYPE = ".1.3.6.1.4.1.9.9.91.1.1.1.1.1"
OID_CISCO_ENTSENS_SCALE = ".1.3.6.1.4.1.9.9.91.1.1.1.1.2"
OID_CISCO_ENTSENS_PREC = ".1.3.6.1.4.1.9.9.91.1.1.1.1.3"
OID_CISCO_ENTSENS_VAL = ".1.3.6.1.4.1.9.9.91.1.1.1.1.4"
OID_CISCO_ENTSENS_STAT = ".1.3.6.1.4.1.9.9.91.1.1.1.1.5"
OID_ENT_NAME = ".1.3.6.1.2.1.47.1.1.1.1.7"
OID_LACP_SELECTED_AGG = ".1.2.840.10006.300.43.1.2.1.1.12"
OID_LACP_ATTACHED_AGG = ".1.2.840.10006.300.43.1.2.1.1.13"

# --- IP Addr Table (RFC 1213) & ARP ---
OID_IP_ADDR_IFIDX = ".1.3.6.1.2.1.4.20.1.2"
OID_IP_ADDR_MASK = ".1.3.6.1.2.1.4.20.1.3"
OID_ARP_LEGACY = ".1.3.6.1.2.1.4.22.1.2"
OID_ARP_NEW = ".1.3.6.1.2.1.4.35.1.4"

# --- Bridge / Q-Bridge / Cisco VTP ---
OID_BRIDGE_NUM_PORTS = ".1.3.6.1.2.1.17.1.2.0"
OID_BRIDGE_PORT_IFINDEX = ".1.3.6.1.2.1.17.1.4.1.2"
OID_DOT1D_FDB_PORT = ".1.3.6.1.2.1.17.4.3.1.2"
OID_DOT1Q_FDB_PORT = ".1.3.6.1.2.1.17.7.1.2.2.1.2"
OID_DOT1Q_CURRENT_EGRESS = ".1.3.6.1.2.1.17.7.1.4.2.1.4"
OID_DOT1Q_CURRENT_UNTAGGED = ".1.3.6.1.2.1.17.7.1.4.2.1.5"
OID_DOT1Q_STATIC_EGRESS = ".1.3.6.1.2.1.17.7.1.4.3.1.2"
OID_DOT1Q_STATIC_UNTAGGED = ".1.3.6.1.2.1.17.7.1.4.3.1.4"
OID_DOT1Q_PVID = ".1.3.6.1.2.1.17.7.1.4.5.1.1"

OID_CISCO_VTP_VLAN_STATE = ".1.3.6.1.4.1.9.9.46.1.3.1.1.2"
OID_CISCO_TRUNK_VLANS_1K = ".1.3.6.1.4.1.9.9.46.1.6.1.1.4"
OID_CISCO_TRUNK_NATIVE = ".1.3.6.1.4.1.9.9.46.1.6.1.1.5"
OID_CISCO_TRUNK_STATE = ".1.3.6.1.4.1.9.9.46.1.6.1.1.13"
OID_CISCO_TRUNK_STATUS = ".1.3.6.1.4.1.9.9.46.1.6.1.1.14"
OID_CISCO_TRUNK_VLANS_2K = ".1.3.6.1.4.1.9.9.46.1.6.1.1.17"
OID_CISCO_TRUNK_VLANS_3K = ".1.3.6.1.4.1.9.9.46.1.6.1.1.18"
OID_CISCO_TRUNK_VLANS_4K = ".1.3.6.1.4.1.9.9.46.1.6.1.1.19"
OID_CISCO_VM_VLAN = ".1.3.6.1.4.1.9.9.68.1.2.2.1.2"
OID_CISCO_VOICE_VLAN = ".1.3.6.1.4.1.9.9.68.1.5.1.1.1"

# --- LLDP & CDP ---
OID_LLDP_LOC_PORT_ID = ".1.0.8802.1.1.2.1.3.7.1.3"
OID_LLDP_LOC_PORT_DESC = ".1.0.8802.1.1.2.1.3.7.1.4"
OID_LLDP_REM_CHASSIS_ID = ".1.0.8802.1.1.2.1.4.1.1.5"
OID_LLDP_REM_PORT_ID = ".1.0.8802.1.1.2.1.4.1.1.7"
OID_LLDP_REM_PORT_DESC = ".1.0.8802.1.1.2.1.4.1.1.8"
OID_LLDP_REM_SYS_NAME = ".1.0.8802.1.1.2.1.4.1.1.9"
OID_LLDP_REM_SYS_DESC = ".1.0.8802.1.1.2.1.4.1.1.10"
OID_LLDP_REM_SYS_CAP = ".1.0.8802.1.1.2.1.4.1.1.12"
OID_CDP_ADDRESS = ".1.3.6.1.4.1.9.9.23.1.2.1.1.4"
OID_CDP_DEVICE_ID = ".1.3.6.1.4.1.9.9.23.1.2.1.1.6"
OID_CDP_DEVICE_PORT = ".1.3.6.1.4.1.9.9.23.1.2.1.1.7"
OID_CDP_PLATFORM = ".1.3.6.1.4.1.9.9.23.1.2.1.1.8"

# --- UniFi AP SNMP (UBNT-UniFi-MIB + FROGFOOT-RESOURCES-MIB + UCD-SNMP-MIB + IF-MIB 32-bit fallback) ---
OID_IF_IN_OCTETS_32 = ".1.3.6.1.2.1.2.2.1.10"
OID_IF_OUT_OCTETS_32 = ".1.3.6.1.2.1.2.2.1.16"
OID_UNIFI_SYS_IP = ".1.3.6.1.4.1.41112.1.6.3.1.0"
OID_UNIFI_SYS_ISOLATED = ".1.3.6.1.4.1.41112.1.6.3.2.0"
OID_UNIFI_SYS_MODEL = ".1.3.6.1.4.1.41112.1.6.3.3.0"
OID_UNIFI_SYS_UPLINK = ".1.3.6.1.4.1.41112.1.6.3.4.0"
OID_UNIFI_SYS_UPTIME = ".1.3.6.1.4.1.41112.1.6.3.5.0"
OID_UNIFI_SYS_VERSION = ".1.3.6.1.4.1.41112.1.6.3.6.0"
OID_UNIFI_RADIO_BASE = ".1.3.6.1.4.1.41112.1.6.1.1.1"
OID_UNIFI_VAP_BASE = ".1.3.6.1.4.1.41112.1.6.1.2.1"
OID_UNIFI_VAP_NUM_STATIONS = ".1.3.6.1.4.1.41112.1.6.1.2.1.8"
OID_UNIFI_VAP_NUM_STATIONS_ALT = ".1.3.6.1.4.1.41112.1.6.1.2.1.7"
OID_FROGFOOT_MEM_TOTAL = ".1.3.6.1.4.1.10002.1.1.1.1.1.0"
OID_FROGFOOT_MEM_FREE = ".1.3.6.1.4.1.10002.1.1.1.1.2.0"
OID_FROGFOOT_MEM_BUF = ".1.3.6.1.4.1.10002.1.1.1.1.3.0"
OID_FROGFOOT_MEM_CACHE = ".1.3.6.1.4.1.10002.1.1.1.1.4.0"
OID_FROGFOOT_LOAD_VAL = ".1.3.6.1.4.1.10002.1.1.1.4.2.1.3"
OID_UCD_CPU_IDLE = ".1.3.6.1.4.1.2021.11.11.0"
OID_UCD_LOAD_1M = ".1.3.6.1.4.1.2021.10.1.3.1"
OID_UCD_LOAD_5M = ".1.3.6.1.4.1.2021.10.1.3.2"
OID_UCD_LOAD_15M = ".1.3.6.1.4.1.2021.10.1.3.3"
OID_UCD_MEM_TOTAL = ".1.3.6.1.4.1.2021.4.5.0"
OID_UCD_MEM_AVAIL = ".1.3.6.1.4.1.2021.4.6.0"
OID_UCD_MEM_BUF = ".1.3.6.1.4.1.2021.4.14.0"
OID_UCD_MEM_CACHE = ".1.3.6.1.4.1.2021.4.15.0"

# --- Synology NAS SNMP (SYNOLOGY-SYSTEM-MIB, SYNOLOGY-DISK-MIB, SYNOLOGY-RAID-MIB) ---
OID_SYNO_SYS_STATUS = ".1.3.6.1.4.1.6574.1.1.0"
OID_SYNO_SYS_TEMP = ".1.3.6.1.4.1.6574.1.2.0"
OID_SYNO_POWER_STATUS = ".1.3.6.1.4.1.6574.1.3.0"
OID_SYNO_SYS_FAN = ".1.3.6.1.4.1.6574.1.4.1.0"
OID_SYNO_CPU_FAN = ".1.3.6.1.4.1.6574.1.4.2.0"
OID_SYNO_MODEL = ".1.3.6.1.4.1.6574.1.5.1.0"
OID_SYNO_SERIAL = ".1.3.6.1.4.1.6574.1.5.2.0"
OID_SYNO_VERSION = ".1.3.6.1.4.1.6574.1.5.3.0"
OID_SYNO_UPGRADE = ".1.3.6.1.4.1.6574.1.5.4.0"
OID_SYNO_DISK_BASE = ".1.3.6.1.4.1.6574.2.1.1"
OID_SYNO_RAID_BASE = ".1.3.6.1.4.1.6574.3.1.1"


def validate_host_or_ip(value):
    s = (value or "").strip()
    if not s or len(s) > 128: raise ValueError("IP / Hostname không hợp lệ.")
    try: ipaddress.ip_address(s); return s
    except ValueError:
        if re.match(r"^[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9\-]+)*$", s): return s
        raise ValueError("Địa chỉ IP hoặc Hostname sai định dạng.")


def canon_ifname(name):
    s = re.sub(r"\s*\([^()]*\)\s*$", "", (name or "").strip()).lower().replace(" ", "")
    for old, new in (
        ("twentyfivegigabitethernet", "twe"), ("twentyfivegige", "twe"), ("25g-ethernet", "twe"), ("25gethernet", "twe"), ("25ge", "twe"),
        ("fortygigabitethernet", "fo"), ("fortygigaethernet", "fo"), ("40g-ethernet", "fo"), ("40gethernet", "fo"), ("40ge", "fo"),
        ("tengigabitethernet", "te"), ("tengigaethernet", "te"), ("tgigaethernet", "te"), ("xgigaethernet", "te"),
        ("10g-ethernet", "te"), ("10gethernet", "te"), ("10ge", "te"), ("xge", "te"),
        ("gigabitethernet", "gi"), ("gigaethernet", "gi"), ("gigabit", "gi"),
        ("fastethernet", "fa"),
        ("port-aggregator", "po"), ("portaggregator", "po"), ("port-channel", "po"), ("portchannel", "po"),
        ("ethernet", "eth"),
    ):
        s = s.replace(old, new)
    if s.startswith("gig") and len(s) > 3 and s[3].isdigit(): s = "gi" + s[3:]
    if s.startswith("ge") and len(s) > 2 and s[2].isdigit(): s = "gi" + s[2:]
    if s.startswith("tg") and len(s) > 2 and s[2].isdigit(): s = "te" + s[2:]
    if s.startswith("xg") and len(s) > 2 and s[2].isdigit(): s = "te" + s[2:]
    if s.startswith("lag") and len(s) > 3 and s[3].isdigit(): s = "po" + s[3:]
    if s.startswith("ch") and len(s) > 2 and s[2].isdigit(): s = "po" + s[2:]
    return s


def trailing_num(name):
    m = re.search(r"(\d+)\s*$", str(name or ""))
    return int(m.group(1)) if m else 0


def is_fiber_name(name):
    return re.match(r"^(?:te|ten[-_]?gigabit|tg|10g|xe|xge|fo|fg|twe|25g|xg|sfp|qsfp|x\d+|s\d+)", (name or "").strip(), re.I) is not None


def is_lag_port(if_type, name):
    n = (name or "").strip().lower()
    return if_type == 161 or n.startswith(("po", "port-channel", "port-aggregator", "lag", "fortilink")) or re.match(r"^ch\d+$", n) is not None


PHYS_NAME_RE_STRICT = re.compile(
    r"^(?:gi|gig|gigabitethernet|ge|g|fa|fastethernet|te|tengigabitethernet|tg|t|"
    r"twe|twentyfivegige|25ge|fo|fortygigabitethernet|fg|xe|xge|xg|eth|ethernet|port|interface)"
    r"\s*\d+(?:/\d+){0,2}$",
    re.I,
)


def is_cisco_device(sys_obj_id="", sys_descr="", model=""):
    oid_l = (sys_obj_id or "").strip().lstrip(".")
    if oid_l.startswith("1.3.6.1.4.1.9."):
        return True
    txt = f"{sys_descr} {model}".lower()
    return any(k in txt for k in ("cisco", "catalyst", "c1300", "c1200", "cbs", "ws-c", "sg2", "sg3", "sg5", "sx3", "sx5"))


def is_physical_port(if_type, name, descr="", oper_status=None, strict_cisco=False):
    """Lọc cổng vật lý Switch:
    - Cisco (C1300, Catalyst, CBS, SG/SX): strict đúng chuẩn v2.4 (bỏ oper_status=6 notPresent, chỉ nhận ifType 6/62/117) để tránh hiện 24 cổng ảo.
    - Non-Cisco (PLANET SGS-6310-48T6X...): nới rộng ifType & chỉ bỏ ghost port stack unit >= 2."""
    n_raw = (name or "").strip()
    d_raw = (descr or "").strip()
    n = (n_raw if strict_cisco else re.sub(r"\s*\([^)]*\)\s*$", "", n_raw)).lower()
    d = (d_raw if strict_cisco else re.sub(r"\s*\([^)]*\)\s*$", "", d_raw)).lower()
    if not n or "." in n or is_lag_port(if_type, name):
        return False
    if strict_cisco:
        if oper_status == 6:
            return False
        if if_type not in (6, 62, 117):
            return False
    else:
        if oper_status == 6 and (STACK_GHOST_RE.match(n) or STACK_GHOST_RE.match(d)):
            return False
        if if_type is not None and if_type not in PHYS_IF_TYPES:
            return False
    for p in SKIP_IF_PREFIXES:
        if n == p or (n.startswith(p) and (len(n) == len(p) or n[len(p)].isdigit() or n[len(p)] in "-_/")):
            return False
    if re.match(r"^(?:fa|fastethernet)0$", n):
        return False
    if d and any(k in d for k in SKIP_DESCR_KEYWORDS):
        return False
    pat = PHYS_NAME_RE_STRICT if strict_cisco else PHYS_NAME_RE
    return bool(pat.match(n) or re.match(r"^\d{1,2}(?:/\d{1,2}){0,2}$", n) or (d and pat.match(d)))


def classify_fortigate_iface(if_type, name, descr="", oper_status=None):
    """Trả về ('physical' | 'lag' | 'tunnel' | 'vlan' | 'skip') cho FortiGate.
    Thứ tự ưu tiên: ifType chuẩn RFC (161/135/131/23) -> cổng vật lý -> từ khóa VLAN (name/alias) -> từ khóa Tunnel/ifType=1."""
    n = (name or "").strip()
    d = (descr or "").strip().lower()
    nl = n.lower()
    if not n or oper_status == 6:
        return "skip"
    if nl.endswith(".root") or FGT_SKIP_RE.match(nl) or if_type == 24:
        return "skip"
    if if_type == 161 or FGT_LAG_RE.match(nl):
        return "lag"
    if if_type == 135:
        return "vlan"
    if if_type in (131, 23):
        return "tunnel"
    if if_type in PHYS_IF_TYPES and "." not in nl and (FGT_PHYS_RE.match(nl) or PHYS_NAME_RE.match(nl)):
        return "physical"
    # Kiểm tra VLAN trước regex tên tunnel để tránh các VLAN đặt tên VPN-Transit / Tunnel-VLAN bị nhận nhầm
    if "." in nl or "vlan" in nl or "vlan" in d:
        return "vlan"
    if FGT_TUNNEL_RE.search(nl) or "tunnel" in d or "ipsec" in d or if_type == 1:
        return "tunnel"
    return "vlan"


def detect_media_type(name, if_descr, speed_mbps, is_lag, model, copper_count, sfp_count, role="switch", kind=""):
    if kind == "tunnel": return "Tunnel"
    if kind == "vlan": return "VLAN"
    if is_lag or kind == "lag": return "LAG"
    n, d, m = (name or "").strip().lower(), (if_descr or "").strip().lower(), (model or "").strip().lower()
    if role == "gateway":
        if re.match(r"^x\d+$", n) or "sfp+" in d or "10g" in d: return "SFP+"
        if re.match(r"^s\d+$", n) or "sfp" in d or "fiber" in d: return "SFP"
        if re.match(r"^port(\d+)$", n) and "100f" in m:
            if 13 <= int(re.match(r"^port(\d+)$", n).group(1)) <= 20: return "SFP"
        return "SFP+" if speed_mbps >= 10000 else "RJ45"
    if n.startswith(("fo", "fg", "qsfp")) or "qsfp" in d: return "QSFP+"
    if is_fiber_name(n) or "sfp+" in d or "10g" in d or "xfp" in d: return "SFP+" if (speed_mbps >= 10000 or not n.startswith("sfp")) else "SFP"
    if "sfp" in d or "fiber" in d or "optical" in d: return "SFP+" if speed_mbps >= 10000 else "SFP"
    if re.search(r"(?:^|[\-\s])\d{1,2}f(?:[\-\s]|$)", m) or "sx350" in m or "sx550" in m or "xg-24f" in m:
        return "SFP+" if (speed_mbps >= 10000 or "xg" in m or "10g" in m) else "SFP"
    if copper_count > 0 and sfp_count > 0 and trailing_num(name) > copper_count:
        return "SFP+" if (speed_mbps >= 10000 or re.search(r"(?:^|[\-\s\d])\d+x\b", m)) else "SFP"
    return "RJ45"


def norm_mac(val):
    h = re.sub(r"[^0-9A-Fa-f]", "", str(val or "")).lower()
    return ":".join(h[i:i + 2] for i in range(0, 12, 2)) if len(h) == 12 else ""


def parse_int(val, default=0):
    if val is None: return default
    s = str(val).strip()
    if ":" in s and not re.match(r"^\-?\d", s): s = s.split(":", 1)[1].strip()
    m = re.search(r"\((\-?\d+)\)", s) or re.search(r"(\-?\d+)", s)
    return int(m.group(1)) if m else default


def parse_hex_bytes(val):
    h = re.sub(r"[^0-9A-Fa-f]", "", val or "")
    if not h or len(h) % 2 != 0: return b""
    try: return bytes.fromhex(h)
    except ValueError: return b""


def parse_octet_bytes(typ, val):
    t, s = (typ or "").lower(), (val or "").strip()
    if "hex" in t: return parse_hex_bytes(s)
    if "string" in t:
        if len(s) >= 2 and s[0] == '"' and s[-1] == '"': s = s[1:-1]
        s = s.replace('\\"', '"').replace("\\\\", "\\")
        try: return s.encode("latin1", errors="ignore")
        except Exception: return b""
    return parse_hex_bytes(s) if re.fullmatch(r"(?:[0-9A-Fa-f]{2}\s*)+", s) else b""


def decode_portlist(typ, val):
    bps = set()
    for bi, byte in enumerate(parse_octet_bytes(typ, val)):
        if byte:
            for bit in range(8):
                if byte & (0x80 >> bit): bps.add(bi * 8 + bit + 1)
    return bps


def decode_cisco_vlan_mask(typ, val, offset=0):
    vs = set()
    for bi, byte in enumerate(parse_octet_bytes(typ, val)):
        if byte:
            for bit in range(8):
                if byte & (0x80 >> bit):
                    vid = offset + bi * 8 + bit
                    if 1 <= vid <= 4094: vs.add(vid)
    return vs


def format_vlan_ranges(vlans):
    nums = sorted({int(v) for v in vlans if 1 <= int(v) <= 4094})
    if not nums: return ""
    if len(nums) >= 900 or (len(nums) >= 400 and nums[0] == 1 and nums[-1] >= 1005): return "1-4094"
    ranges, start, prev = [], nums[0], nums[0]
    for v in nums[1:]:
        if v == prev + 1: prev = v
        else: ranges.append(f"{start}-{prev}" if prev > start else str(start)); start = prev = v
    ranges.append(f"{start}-{prev}" if prev > start else str(start))
    txt = ",".join(ranges)
    return f"{len(nums)} VLAN" if len(txt) > 36 else txt


def clean_str_val(val):
    s = (val or "").strip()
    if s in ('""', "''"): return ""
    return s[1:-1].strip() if len(s) >= 2 and s[0] == '"' and s[-1] == '"' else s


def clean_hostname(sys_name, fallback_ip):
    s = (sys_name or "").strip()
    if not s: return fallback_ip
    return s.split(".")[0].strip() or s if (not re.match(r"^\d+\.\d+\.\d+\.\d+$", s) and "." in s) else s


def format_uptime(timeticks_str):
    s = (timeticks_str or "").strip()
    m = re.search(r"\(\d+\)\s*(.+)", s)
    return m.group(1).strip() if m else s


def extract_firmware(sys_descr):
    s = sys_descr or ""
    m = re.search(r"(?:Software\s+)?Version\s+([A-Za-z0-9.\(\)\-_]+)", s, re.I)
    if m: return m.group(1).rstrip(",")
    m2 = re.search(r"v\d+\.\d+(?:\.\d+)*(?:,\s*build\d+)?", s, re.I)
    return m2.group(0) if m2 else ""


def decode_lldp_caps(hex_str):
    raw = parse_hex_bytes(hex_str)
    if not raw: return ""
    b = raw[0]
    return ",".join(lbl for mask, lbl in ((0x80,"O"),(0x40,"r"),(0x20,"B"),(0x10,"W"),(0x08,"R"),(0x04,"T"),(0x02,"D"),(0x01,"H")) if b & mask)


def is_ap_neighbor(nb):
    caps = {c.strip() for c in (nb.get("capabilities") or "").split(",") if c.strip()}
    return ("W" in caps) or bool(AP_NAME_RE.match((nb.get("remote_name") or "").strip()))


def is_phone_neighbor(nb):
    caps = {c.strip() for c in (nb.get("capabilities") or "").split(",") if c.strip()}
    rn = (nb.get("remote_name") or "").strip().lower()
    return ("T" in caps) or rn.startswith(("x303", "x301", "x4", "yealink", "grandstream"))


def is_switch_neighbor(nb, known_switch_names, known_switch_ips):
    if is_ap_neighbor(nb) or is_phone_neighbor(nb): return False
    rn, rip = (nb.get("remote_name") or "").strip().lower(), (nb.get("remote_ip") or "").strip()
    if rn in known_switch_names or (rip and rip in known_switch_ips): return True
    caps = {c.strip() for c in (nb.get("capabilities") or "").split(",") if c.strip()}
    if "B" in caps or "R" in caps: return True
    rp = (nb.get("remote_platform") or "").lower()
    return any(k in rp for k in ("cisco c", "ws-c", "sg350", "sg300", "sgs-", "catalyst", "switch"))


def decode_duplex(val): return {3: "Full", 2: "Half"}.get(parse_int(val, 0), "")
def decode_poe_status(val): return {1: "Disabled", 2: "Searching", 3: "Delivering", 4: "Fault", 5: "Test", 6: "Other Fault"}.get(parse_int(val, 0), "")


def summarize_env_states(states):
    active = [s for s in states if s in (1, 2, 3, 4, 6)]
    if not active: return ""
    if any(s in (3, 4, 6) for s in active): return "Critical"
    return "Warning" if any(s == 2 for s in active) else "OK"


def mask_to_prefix(mask_str):
    try:
        return ipaddress.IPv4Network(f"0.0.0.0/{mask_str.strip()}").prefixlen
    except Exception:
        return None


def build_snmp_auth_args(device, vlan_ctx=None):
    ver = device.get("snmp_version") or "2c"
    if ver == "3":
        user = (device.get("snmp_v3_user") or "").strip()
        if not user: raise ValueError("Chưa cấu hình SNMPv3 username.")
        level = device.get("snmp_v3_level") if device.get("snmp_v3_level") in V3_LEVELS else "authPriv"
        args = ["-v3", "-u", user, "-l", level]
        if level in ("authNoPriv", "authPriv"):
            args += ["-a", device.get("snmp_v3_auth_proto") if device.get("snmp_v3_auth_proto") in V3_AUTH_PROTOS else "SHA", "-A", device.get("snmp_v3_auth_pass") or ""]
        if level == "authPriv":
            args += ["-x", device.get("snmp_v3_priv_proto") if device.get("snmp_v3_priv_proto") in V3_PRIV_PROTOS else "AES", "-X", device.get("snmp_v3_priv_pass") or ""]
        if vlan_ctx is not None: args += ["-n", f"vlan-{vlan_ctx}"]
        return args
    comm = (device.get("snmp_community") or "").strip()
    if not comm: raise ValueError("Chưa cấu hình SNMP community.")
    return ["-v2c", "-c", f"{comm}@{vlan_ctx}" if vlan_ctx is not None else comm]


def parse_snmp_lines(stdout):
    entries, cur_oid, cur_type, cur_val = [], None, "", ""
    line_re = re.compile(r"^(\.\d+(?:\.\d+)*)\s*=\s*(?:([A-Za-z0-9\-]+):\s*)?(.*)$")
    for raw_line in stdout.splitlines():
        line = raw_line.rstrip("\r\n")
        if not line or any(t in line for t in ("No Such Object", "No Such Instance", "No more variables")): continue
        m = line_re.match(line)
        if m:
            if cur_oid is not None: entries.append((cur_oid, cur_type, cur_val))
            cur_oid, cur_type, cur_val = m.group(1), (m.group(2) or ""), m.group(3)
        elif cur_oid is not None: cur_val += " " + line.strip()
    if cur_oid is not None: entries.append((cur_oid, cur_type, cur_val))
    return entries


def snmp_walk(device, oid, timeout=3, retries=1, vlan_ctx=None, hex_strings=False, raise_on_error=False):
    if not shutil.which("snmpwalk"): raise RuntimeError("Chưa cài net-snmp (snmpwalk). Chạy: sudo apt install -y snmp")
    ip = validate_host_or_ip(device["ip"])
    cmd = ["snmpwalk", "-On"] + (["-Ox"] if hex_strings else []) + build_snmp_auth_args(device, vlan_ctx) + ["-t", str(max(1, int(timeout))), "-r", str(max(0, int(retries))), ip, oid]
    try:
        res = subprocess.run(cmd, shell=False, capture_output=True, text=True, timeout=max(20, int(timeout) * (int(retries) + 2) + 15), errors="replace")
    except subprocess.TimeoutExpired:
        if raise_on_error: raise RuntimeError(f"Quá thời gian chờ SNMP khi quét {ip} ({oid})")
        return []
    if res.returncode != 0 and not res.stdout.strip():
        if raise_on_error: raise RuntimeError((res.stderr or res.stdout or "Lỗi SNMP").strip().splitlines()[0])
        return []
    if "Timeout: No Response" in (res.stderr or "") and not res.stdout.strip():
        if raise_on_error: raise RuntimeError(f"Timeout: Không nhận được phản hồi SNMP từ {ip}")
        return []
    return parse_snmp_lines(res.stdout)


def snmp_get(device, oids, timeout=3, retries=1, raise_on_error=True):
    if not shutil.which("snmpget"): raise RuntimeError("Chưa cài net-snmp (snmpget). Chạy: sudo apt install -y snmp")
    ip = validate_host_or_ip(device["ip"])
    cmd = ["snmpget", "-On"] + build_snmp_auth_args(device) + ["-t", str(max(1, int(timeout))), "-r", str(max(0, int(retries))), ip] + list(oids)
    try:
        res = subprocess.run(cmd, shell=False, capture_output=True, text=True, timeout=max(10, int(timeout) * (int(retries) + 2) + 5), errors="replace")
    except subprocess.TimeoutExpired:
        if raise_on_error: raise RuntimeError(f"Timeout SNMP get {ip}")
        return []
    if res.returncode != 0 and not res.stdout.strip():
        if raise_on_error: raise RuntimeError((res.stderr or res.stdout or "Lỗi SNMP").strip())
        return []
    return parse_snmp_lines(res.stdout)


def walk_by_suffix(device, base_oid, **kwargs):
    prefix = base_oid + "."
    return {oid[len(prefix):]: (typ, val) for oid, typ, val in snmp_walk(device, base_oid, **kwargs) if oid.startswith(prefix)}


def snmp_bulk_walk(device, oid, timeout=2, retries=0, max_rep=25, raise_on_error=False):
    """Dùng snmpbulkwalk (GETBULK) tăng tốc Fast Poller; tự fallback snmpwalk nếu thiếu binary hoặc thiết bị không hỗ trợ."""
    if not shutil.which("snmpbulkwalk"):
        return snmp_walk(device, oid, timeout=timeout, retries=retries, raise_on_error=raise_on_error)
    ip = validate_host_or_ip(device["ip"])
    cmd = (
        ["snmpbulkwalk", "-On", f"-Cr{max(5, min(50, int(max_rep)))}"]
        + build_snmp_auth_args(device)
        + ["-t", str(max(1, int(timeout))), "-r", str(max(0, int(retries))), ip, oid]
    )
    try:
        res = subprocess.run(cmd, shell=False, capture_output=True, text=True, timeout=max(12, int(timeout) * (int(retries) + 2) + 8), errors="replace")
    except subprocess.TimeoutExpired:
        if raise_on_error:
            raise RuntimeError(f"Timeout snmpbulkwalk {ip} ({oid})")
        return []
    if res.returncode != 0 and not res.stdout.strip():
        return snmp_walk(device, oid, timeout=timeout, retries=retries, raise_on_error=raise_on_error)
    if "Timeout: No Response" in (res.stderr or "") and not res.stdout.strip():
        if raise_on_error:
            raise RuntimeError(f"Timeout: Không nhận được phản hồi SNMP từ {ip}")
        return []
    return parse_snmp_lines(res.stdout)


def bulk_walk_by_suffix(device, base_oid, **kwargs):
    prefix = base_oid + "."
    return {oid[len(prefix):]: (typ, val) for oid, typ, val in snmp_bulk_walk(device, base_oid, **kwargs) if oid.startswith(prefix)}



def _unifi_band_label(radio_code):
    c = (radio_code or "").strip().lower()
    if c in ("ng", "2g", "2.4g", "2.4ghz", "b", "g", "bg", "bgn"): return "2.4 GHz"
    if c in ("na", "5g", "5ghz", "a", "an", "ac", "ax5"): return "5 GHz"
    if c in ("6e", "6g", "6ghz"): return "6 GHz"
    return c.upper() if c else "—"


def _parse_float_safe(val, default=None):
    s = clean_str_val(val)
    if not s: return default
    m = re.search(r"(\-?\d+(?:\.\d+)?)", s)
    if not m: return default
    try: return float(m.group(1))
    except ValueError: return default



def _is_int_snmp(typ, val):
    t = (typ or "").lower()
    if any(k in t for k in ("int", "gauge", "counter")):
        return True
    s = clean_str_val(val)
    return bool(s and re.fullmatch(r"-?\d+", s))



def classify_state(oper_status, last_seen_up, yellow_days):
    if oper_status == 1: return "active"
    if last_seen_up and yellow_days > 0:
        try:
            if (datetime.now() - datetime.strptime(last_seen_up, "%Y-%m-%d %H:%M:%S")).total_seconds() <= yellow_days * 86400:
                return "recent"
        except ValueError: pass
    return "unused"



def has_credentials(device):
    return bool((device.get("snmp_v3_user") or "").strip() if device.get("snmp_version") == "3" else (device.get("snmp_community") or "").strip())



WAN_PORT_RE = re.compile(r"^(?:wan\d*|pppoe)", re.I)
WAN_HINT_RE = re.compile(r"(?:^|[_\-\s])(?:wan\d*|isp\d*|cmc\d*|vnpt\d*|fpt\d*|viettel\d*|pppoe|internet)(?:[_\-\s\d]|$)", re.I)


def is_public_ipv4(ip_cidr):
    ip_s = (ip_cidr or "").split("/", 1)[0].strip()
    if not ip_s:
        return False
    try:
        addr = ipaddress.IPv4Address(ip_s)
        return not (addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast or addr.is_reserved)
    except Exception:
        return False


def short_port_label(name):
    s = re.sub(r"\s*\([^()]*\)\s*$", "", (name or "").strip())
    s = re.sub(r"^TwentyFiveGig(?:abitEthernet|E)", "Twe", s, flags=re.I)
    s = re.sub(r"^FortyGiga(?:bit)?[-_]?Ethernet", "Fo", s, flags=re.I)
    s = re.sub(r"^Ten[-_]?Giga(?:bit)?[-_]?Ethernet", "Te", s, flags=re.I)
    s = re.sub(r"^TGigaEthernet", "Te", s, flags=re.I)
    s = re.sub(r"^XGigaEthernet", "Te", s, flags=re.I)
    s = re.sub(r"^10G[-_]?Ethernet", "Te", s, flags=re.I)
    s = re.sub(r"^Giga(?:bit)?[-_]?Ethernet", "Gi", s, flags=re.I)
    s = re.sub(r"^Fast[-_]?Ethernet", "Fa", s, flags=re.I)
    s = re.sub(r"^Port[-_]?(?:channel|aggregator)", "Po", s, flags=re.I)
    s = re.sub(r"^Ethernet", "Eth", s, flags=re.I)
    s = re.sub(r"^gi(?=\d)", "Gi", s, flags=re.I)
    s = re.sub(r"^te(?=\d)", "Te", s, flags=re.I)
    s = re.sub(r"^fa(?=\d)", "Fa", s, flags=re.I)
    s = re.sub(r"^fo(?=\d)", "Fo", s, flags=re.I)
    s = re.sub(r"^twe(?=\d)", "Twe", s, flags=re.I)
    s = re.sub(r"^po(?=\d)", "Po", s, flags=re.I)
    s = re.sub(r"^eth(?=\d)", "Eth", s, flags=re.I)
    return s


def _port_sort_key_nat(name):
    nums = tuple(int(x) for x in re.findall(r"\d+", str(name or "")))
    return (nums if nums else (999999,), str(name or "").lower())


def format_port_list_compact(names):
    """Rút gọn danh sách cổng cùng prefix:
    ['GigaEthernet0/39'..'0/44'] -> 'Gi0/39-44'
    ['GigaEthernet0/37','GigaEthernet0/39','GigaEthernet0/41'] -> 'Gi0/37,39,41'
    """
    uniq = sorted({short_port_label(n) for n in names if str(n or "").strip()}, key=_port_sort_key_nat)
    if not uniq:
        return ""
    if len(uniq) == 1:
        return uniq[0]
    groups = {}
    group_order = []
    singles = []
    for nm in uniq:
        m = re.match(r"^(.*?)(\d+)$", nm)
        if m:
            pfx, num = m.group(1), int(m.group(2))
            if pfx not in groups:
                groups[pfx] = []
                group_order.append(pfx)
            groups[pfx].append(num)
        else:
            singles.append(nm)
    out = []
    for pfx in group_order:
        nums = sorted(set(groups[pfx]))
        parts = []
        s = e = nums[0]
        for n in nums[1:]:
            if n == e + 1:
                e = n
            else:
                parts.append(f"{s}-{e}" if e > s else str(s))
                s = e = n
        parts.append(f"{s}-{e}" if e > s else str(s))
        out.append(pfx + ",".join(parts))
    out.extend(singles)
    return ", ".join(out)


def is_wan_gateway_port(p, member_names_lower):
    if p.get("mode") in ("vlan", "tunnel"):
        return False
    nm = (p.get("name") or "").strip()
    ds = (p.get("description") or "").strip()
    if nm.lower() in member_names_lower:
        return False
    if WAN_PORT_RE.match(nm):
        return True
    if ds and WAN_HINT_RE.search(ds):
        return True
    for tok in (p.get("ip_addr") or "").split(","):
        if is_public_ipv4(tok):
            return True
    return False


def _norm_host_key(s):
    h = clean_hostname(s or "", "").strip().lower()
    return re.sub(r"[^a-z0-9]", "", h)



__all__ = ['AP_NAME_RE', 'FGT_LAG_RE', 'FGT_PHYS_RE', 'FGT_SKIP_RE', 'FGT_TUNNEL_RE', 'OID_ARP_LEGACY', 'OID_ARP_NEW', 'OID_BRIDGE_NUM_PORTS', 'OID_BRIDGE_PORT_IFINDEX', 'OID_CDP_ADDRESS', 'OID_CDP_DEVICE_ID', 'OID_CDP_DEVICE_PORT', 'OID_CDP_PLATFORM', 'OID_CISCOSB_CPU_1M', 'OID_CISCOSB_CPU_1S', 'OID_CISCOSB_CPU_5M', 'OID_CISCOSB_PHY_ALARM', 'OID_CISCOSB_PHY_RES', 'OID_CISCOSB_PHY_UNIT', 'OID_CISCO_CPU_1M_OLD', 'OID_CISCO_CPU_1M_REV', 'OID_CISCO_CPU_5M_OLD', 'OID_CISCO_CPU_5M_REV', 'OID_CISCO_CPU_5S_OLD', 'OID_CISCO_CPU_5S_REV', 'OID_CISCO_ENTSENS_PREC', 'OID_CISCO_ENTSENS_SCALE', 'OID_CISCO_ENTSENS_STAT', 'OID_CISCO_ENTSENS_TYPE', 'OID_CISCO_ENTSENS_VAL', 'OID_CISCO_FAN_STATE', 'OID_CISCO_MEM_FREE', 'OID_CISCO_MEM_NAME', 'OID_CISCO_MEM_USED', 'OID_CISCO_PROC_MEM_FREE', 'OID_CISCO_PROC_MEM_USED', 'OID_CISCO_PSU_STATE', 'OID_CISCO_TEMP_STATE', 'OID_CISCO_TEMP_VAL', 'OID_CISCO_TRUNK_NATIVE', 'OID_CISCO_TRUNK_STATE', 'OID_CISCO_TRUNK_STATUS', 'OID_CISCO_TRUNK_VLANS_1K', 'OID_CISCO_TRUNK_VLANS_2K', 'OID_CISCO_TRUNK_VLANS_3K', 'OID_CISCO_TRUNK_VLANS_4K', 'OID_CISCO_VM_VLAN', 'OID_CISCO_VOICE_VLAN', 'OID_CISCO_VTP_VLAN_STATE', 'OID_DOT1D_FDB_PORT', 'OID_DOT1Q_CURRENT_EGRESS', 'OID_DOT1Q_CURRENT_UNTAGGED', 'OID_DOT1Q_FDB_PORT', 'OID_DOT1Q_PVID', 'OID_DOT1Q_STATIC_EGRESS', 'OID_DOT1Q_STATIC_UNTAGGED', 'OID_DOT3_ALIGN_ERR', 'OID_DOT3_DUPLEX', 'OID_DOT3_FCS_ERR', 'OID_DOT3_LATE_COLL', 'OID_DOT3_SYMBOL_ERR', 'OID_DOT3_TOO_LONG', 'OID_ENT_CLASS', 'OID_ENT_DESCR', 'OID_ENT_MODEL', 'OID_ENT_NAME', 'OID_ENT_SENS_OPER', 'OID_ENT_SENS_PREC', 'OID_ENT_SENS_SCALE', 'OID_ENT_SENS_TYPE', 'OID_ENT_SENS_VAL', 'OID_ENT_SERIAL', 'OID_FGT_CPU', 'OID_FGT_MEM_CAP_KB', 'OID_FGT_MEM_PCT', 'OID_FGT_SENSOR_ALARM', 'OID_FGT_SENSOR_NAME', 'OID_FGT_SENSOR_VAL', 'OID_FGT_SERIAL', 'OID_FGT_SESSIONS', 'OID_FGT_VERSION', 'OID_FROGFOOT_LOAD_VAL', 'OID_FROGFOOT_MEM_BUF', 'OID_FROGFOOT_MEM_CACHE', 'OID_FROGFOOT_MEM_FREE', 'OID_FROGFOOT_MEM_TOTAL', 'OID_HR_PROC_LOAD', 'OID_HR_STOR_DESCR', 'OID_HR_STOR_RAM_TYPE', 'OID_HR_STOR_SIZE', 'OID_HR_STOR_TYPE', 'OID_HR_STOR_UNITS', 'OID_HR_STOR_USED', 'OID_IF_ADMIN', 'OID_IF_ALIAS', 'OID_IF_DESCR', 'OID_IF_HC_IN_OCTETS', 'OID_IF_HC_IN_UCAST_PKTS', 'OID_IF_HC_OUT_OCTETS', 'OID_IF_HC_OUT_UCAST_PKTS', 'OID_IF_HIGH_SPEED', 'OID_IF_IN_DISCARDS', 'OID_IF_IN_ERRORS', 'OID_IF_IN_OCTETS_32', 'OID_IF_IN_UCAST_PKTS', 'OID_IF_MTU', 'OID_IF_NAME', 'OID_IF_OPER', 'OID_IF_OUT_DISCARDS', 'OID_IF_OUT_ERRORS', 'OID_IF_OUT_OCTETS_32', 'OID_IF_OUT_UCAST_PKTS', 'OID_IF_SPEED', 'OID_IF_STACK_STATUS', 'OID_IF_TYPE', 'OID_IP_ADDR_IFIDX', 'OID_IP_ADDR_MASK', 'OID_IP_FWD', 'OID_LACP_ATTACHED_AGG', 'OID_LACP_SELECTED_AGG', 'OID_LLDP_LOC_PORT_DESC', 'OID_LLDP_LOC_PORT_ID', 'OID_LLDP_REM_CHASSIS_ID', 'OID_LLDP_REM_PORT_DESC', 'OID_LLDP_REM_PORT_ID', 'OID_LLDP_REM_SYS_CAP', 'OID_LLDP_REM_SYS_DESC', 'OID_LLDP_REM_SYS_NAME', 'OID_PLANET_SFP_BASE', 'OID_POE_STATUS', 'OID_SYNO_CPU_FAN', 'OID_SYNO_DISK_BASE', 'OID_SYNO_MODEL', 'OID_SYNO_POWER_STATUS', 'OID_SYNO_RAID_BASE', 'OID_SYNO_SERIAL', 'OID_SYNO_SYS_FAN', 'OID_SYNO_SYS_STATUS', 'OID_SYNO_SYS_TEMP', 'OID_SYNO_UPGRADE', 'OID_SYNO_VERSION', 'OID_SYS_DESCR', 'OID_SYS_LOC', 'OID_SYS_NAME', 'OID_SYS_OBJID', 'OID_SYS_UPTIME', 'OID_UCD_CPU_IDLE', 'OID_UCD_LOAD_15M', 'OID_UCD_LOAD_1M', 'OID_UCD_LOAD_5M', 'OID_UCD_MEM_AVAIL', 'OID_UCD_MEM_BUF', 'OID_UCD_MEM_CACHE', 'OID_UCD_MEM_TOTAL', 'OID_UNIFI_RADIO_BASE', 'OID_UNIFI_SYS_IP', 'OID_UNIFI_SYS_ISOLATED', 'OID_UNIFI_SYS_MODEL', 'OID_UNIFI_SYS_UPLINK', 'OID_UNIFI_SYS_UPTIME', 'OID_UNIFI_SYS_VERSION', 'OID_UNIFI_VAP_BASE', 'OID_UNIFI_VAP_NUM_STATIONS', 'OID_UNIFI_VAP_NUM_STATIONS_ALT', 'PHYS_IF_TYPES', 'PHYS_NAME_RE', 'PHYS_NAME_RE_STRICT', 'SKIP_DESCR_KEYWORDS', 'SKIP_IF_PREFIXES', 'STACK_GHOST_RE', 'V3_AUTH_PROTOS', 'V3_LEVELS', 'V3_PRIV_PROTOS', 'WAN_HINT_RE', 'WAN_PORT_RE', '_is_int_snmp', '_norm_host_key', '_parse_float_safe', '_port_sort_key_nat', '_unifi_band_label', 'build_snmp_auth_args', 'bulk_walk_by_suffix', 'canon_ifname', 'classify_fortigate_iface', 'classify_state', 'clean_hostname', 'clean_str_val', 'decode_cisco_vlan_mask', 'decode_duplex', 'decode_lldp_caps', 'decode_poe_status', 'decode_portlist', 'detect_media_type', 'extract_firmware', 'format_port_list_compact', 'format_uptime', 'format_vlan_ranges', 'has_credentials', 'is_ap_neighbor', 'is_cisco_device', 'is_fiber_name', 'is_lag_port', 'is_phone_neighbor', 'is_physical_port', 'is_public_ipv4', 'is_switch_neighbor', 'is_wan_gateway_port', 'mask_to_prefix', 'norm_mac', 'parse_hex_bytes', 'parse_int', 'parse_octet_bytes', 'parse_snmp_lines', 'short_port_label', 'snmp_bulk_walk', 'snmp_get', 'snmp_walk', 'summarize_env_states', 'trailing_num', 'validate_host_or_ip', 'walk_by_suffix']
