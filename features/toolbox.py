#!/usr/bin/env python3
"""NetOps Toolbox (v3.2 — Ping, Traceroute, DNS, Port Scanner, Subnet Calc, MAC OUI, SNMP Quick)."""
import concurrent.futures
from datetime import datetime, timezone
import ipaddress, re, shutil, socket, ssl, subprocess, time
from db import get_conn
from snmp_core import (
    norm_mac, snmp_get, snmp_walk, validate_host_or_ip,
)

# Common Enterprise OUI Prefix Table (Offline, Zero External Dependency)
OUI_VENDORS = {
    "00:00:0c": "Cisco Systems", "00:1b:d5": "Cisco Systems", "00:26:cb": "Cisco Systems", "2c:31:24": "Cisco Systems",
    "34:db:fd": "Cisco Systems", "50:06:04": "Cisco Systems", "6c:41:6a": "Cisco Systems", "70:69:5a": "Cisco Systems",
    "88:5a:92": "Cisco Systems", "b0:fa:eb": "Cisco Systems", "c4:71:fe": "Cisco Systems", "d4:6d:50": "Cisco Systems",
    "e4:c7:22": "Cisco Systems", "f4:cf:e2": "Cisco Systems", "00:09:0f": "Fortinet", "08:5b:0e": "Fortinet",
    "70:4c:a5": "Fortinet", "90:6c:ac": "Fortinet", "e8:ed:f3": "Fortinet", "04:18:d6": "Ubiquiti",
    "18:e8:29": "Ubiquiti", "24:5a:4c": "Ubiquiti", "24:a4:3c": "Ubiquiti", "44:d9:e7": "Ubiquiti",
    "60:22:32": "Ubiquiti", "68:d7:9a": "Ubiquiti", "70:a7:41": "Ubiquiti", "74:83:c2": "Ubiquiti",
    "78:45:58": "Ubiquiti", "78:8a:20": "Ubiquiti", "80:2a:a8": "Ubiquiti", "9c:05:d6": "Ubiquiti",
    "ac:8b:a9": "Ubiquiti", "b4:fb:e4": "Ubiquiti", "d0:21:f9": "Ubiquiti", "dc:9f:db": "Ubiquiti",
    "e0:63:da": "Ubiquiti", "f0:9f:c2": "Ubiquiti", "fc:ec:da": "Ubiquiti", "00:11:32": "Synology",
    "90:09:d0": "Synology", "00:30:4f": "PLANET Technology", "a8:f7:e0": "PLANET Technology",
    "00:0c:29": "VMware", "00:50:56": "VMware", "00:05:69": "VMware", "52:54:00": "QEMU / KVM / Proxmox",
    "bc:24:11": "Proxmox Server Solutions", "00:15:5d": "Microsoft Hyper-V", "00:1c:42": "Parallels",
    "08:00:27": "Oracle VirtualBox", "d8:9e:f3": "Dell", "f8:bc:12": "Dell", "18:03:73": "Dell",
    "24:6e:96": "Dell", "34:17:eb": "Dell", "54:bf:64": "Dell", "b0:83:fe": "Dell", "d4:be:d9": "Dell",
    "00:14:22": "Dell", "3c:d9:2b": "HP / HPE", "9c:8e:99": "HP / HPE", "00:1e:0b": "HP / HPE",
    "10:60:4b": "HP / HPE", "14:02:ec": "HP / HPE", "2c:44:fd": "HP / HPE", "48:0f:cf": "HP / HPE",
    "6c:c2:17": "HP / HPE", "80:c1:6e": "HP / HPE", "b4:99:ba": "HP / HPE", "d4:c9:ef": "HP / HPE",
    "00:21:cc": "Lenovo", "28:d2:44": "Lenovo", "54:ee:75": "Lenovo", "98:fa:9b": "Lenovo",
    "c8:5b:76": "Lenovo", "e8:6a:64": "Lenovo", "00:1b:21": "Intel", "00:1e:67": "Intel",
    "3c:fd:fe": "Intel", "68:05:ca": "Intel", "8c:8d:28": "Intel", "a0:36:9f": "Intel", "b4:96:91": "Intel",
    "d4:3d:7e": "Micro-Star (MSI)", "00:e0:4c": "Realtek", "52:54:ab": "Realtek", "04:d9:f5": "ASUS",
    "1c:87:2c": "ASUS", "2c:fd:a1": "ASUS", "38:d5:47": "ASUS", "ac:9e:17": "ASUS", "f0:2f:74": "ASUS",
    "00:25:90": "Supermicro", "0c:c4:7a": "Supermicro", "3c:ec:ef": "Supermicro", "ac:1f:6b": "Supermicro",
    "00:1c:b3": "Apple", "28:cf:da": "Apple", "3c:15:c2": "Apple", "60:f8:1d": "Apple",
    "a4:83:e7": "Apple", "dc:a9:04": "Apple", "f0:18:98": "Apple", "00:15:65": "Yealink VoIP",
    "80:5e:c0": "Yealink VoIP", "80:5e:0c": "Yealink VoIP", "00:0b:82": "Grandstream VoIP",
    "c0:74:ad": "Grandstream VoIP", "0c:38:3e": "Fanvil VoIP", "00:a8:59": "Fanvil VoIP",
    "28:57:be": "Hikvision", "44:19:b6": "Hikvision", "54:c4:15": "Hikvision", "bc:ad:28": "Hikvision",
    "c0:56:e3": "Hikvision", "e0:ca:3c": "Dahua", "3c:ef:8c": "Dahua", "a0:bd:1d": "Dahua",
    "d4:ca:6d": "MikroTik", "4c:5e:0c": "MikroTik", "64:d1:54": "MikroTik", "74:4d:28": "MikroTik",
    "b8:69:f4": "MikroTik", "c4:ad:34": "MikroTik", "dc:2c:6e": "MikroTik", "00:1d:0f": "TP-Link",
    "50:c7:bf": "TP-Link", "98:da:c4": "TP-Link", "b0:be:76": "TP-Link", "c0:25:e9": "TP-Link",
    "e8:de:27": "TP-Link", "00:1a:1e": "Aruba / HPE", "20:4c:03": "Aruba / HPE", "24:de:c6": "Aruba / HPE",
    "6c:f3:7f": "Aruba / HPE", "9c:1c:12": "Aruba / HPE", "d8:c7:c8": "Aruba / HPE",
    "00:e0:fc": "Huawei", "48:46:fb": "Huawei", "70:7b:e8": "Huawei", "00:d0:f8": "Ruijie Networks",
    "58:69:6c": "Ruijie Networks", "00:05:85": "Juniper Networks", "2c:6b:f5": "Juniper Networks",
    "00:1f:29": "Canon", "00:00:48": "Epson", "00:80:77": "Brother", "00:1b:a9": "Brother",
    "b8:27:eb": "Raspberry Pi", "dc:a6:32": "Raspberry Pi", "e4:5f:01": "Raspberry Pi",
}

WELL_KNOWN_PORTS = {
    21: "FTP", 22: "SSH", 23: "Telnet", 25: "SMTP", 53: "DNS", 67: "DHCP", 80: "HTTP",
    110: "POP3", 123: "NTP", 135: "RPC", 139: "NetBIOS", 143: "IMAP", 161: "SNMP",
    389: "LDAP", 443: "HTTPS", 445: "SMB", 465: "SMTPS", 514: "Syslog", 587: "SMTP-Sub",
    636: "LDAPS", 993: "IMAPS", 1433: "MSSQL", 1812: "RADIUS", 3306: "MySQL", 3389: "RDP",
    5000: "Synology-HTTP", 5001: "Synology-HTTPS", 5432: "PostgreSQL", 5900: "VNC",
    6379: "Redis", 8006: "Proxmox", 8080: "HTTP-Alt", 8091: "NetworkMgr", 8443: "HTTPS-Alt",
    9000: "Portainer", 10050: "Zabbix-Agent", 10051: "Zabbix-Server",
}


def tool_ping(host, count=4, size=56):
    target = validate_host_or_ip(host)
    c = max(1, min(20, int(count or 4)))
    sz = max(16, min(1472, int(size or 56)))
    if not shutil.which("ping"):
        raise RuntimeError("Không tìm thấy lệnh ping trên hệ thống.")
    cmd = ["ping", "-n", "-c", str(c), "-s", str(sz), "-W", "2", "-i", "0.25", target]
    res = subprocess.run(cmd, shell=False, capture_output=True, text=True, timeout=c * 2 + 8, errors="replace")
    out = (res.stdout or "") + (("\n" + res.stderr) if res.stderr else "")
    replies = []
    for line in out.splitlines():
        m = re.search(r"icmp_seq=(\d+)\s+ttl=(\d+)\s+time=([\d.]+)\s*ms", line)
        if m:
            replies.append({"seq": int(m.group(1)), "ttl": int(m.group(2)), "time_ms": float(m.group(3))})
    m_loss = re.search(r"(\d+(?:\.\d+)?)%\s*packet loss", out, re.I)
    m_rtt = re.search(r"=\s*([\d.]+)/([\d.]+)/([\d.]+)(?:/([\d.]+))?\s*ms", out)
    stats = {
        "transmitted": c, "received": len(replies),
        "loss_pct": float(m_loss.group(1)) if m_loss else (0.0 if replies else 100.0),
        "min_ms": float(m_rtt.group(1)) if m_rtt else (min(r["time_ms"] for r in replies) if replies else None),
        "avg_ms": float(m_rtt.group(2)) if m_rtt else (round(sum(r["time_ms"] for r in replies) / len(replies), 2) if replies else None),
        "max_ms": float(m_rtt.group(3)) if m_rtt else (max(r["time_ms"] for r in replies) if replies else None),
        "mdev_ms": float(m_rtt.group(4)) if (m_rtt and m_rtt.group(4)) else None,
    }
    return {"ok": True, "target": target, "replies": replies, "stats": stats, "raw": out.strip()}


def tool_traceroute(host, max_hops=20):
    target = validate_host_or_ip(host)
    mh = max(3, min(30, int(max_hops or 20)))
    tool_used = ""
    if shutil.which("traceroute"):
        tool_used = "traceroute"
        cmd = ["traceroute", "-n", "-m", str(mh), "-w", "2", "-q", "2", target]
    elif shutil.which("tracepath"):
        tool_used = "tracepath"
        cmd = ["tracepath", "-n", "-m", str(mh), target]
    else:
        raise RuntimeError("Chưa cài traceroute/tracepath. Chạy: sudo apt install -y traceroute")
    try:
        res = subprocess.run(cmd, shell=False, capture_output=True, text=True, timeout=35, errors="replace")
        out = (res.stdout or "") + (("\n" + res.stderr) if res.stderr else "")
    except subprocess.TimeoutExpired as e:
        out = (e.stdout.decode("utf-8", errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")) + "\n[Quá thời gian 35s]"

    hops = []
    for line in out.splitlines():
        s = line.strip()
        if tool_used == "traceroute":
            mh_re = re.match(r"^(\d+)\s+(.+)$", s)
            if not mh_re: continue
            hnum, rest = int(mh_re.group(1)), mh_re.group(2)
            ips = re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", rest)
            rtts = [float(x) for x in re.findall(r"([\d.]+)\s*ms", rest)]
            ip_s = ips[0] if ips else "*"
            avg = round(sum(rtts) / len(rtts), 2) if rtts else None
            hops.append({"hop": hnum, "ip": ip_s, "hostname": "", "rtts": rtts, "avg_ms": avg})
        else:
            mh_re = re.match(r"^(\d+):\s+(.+)$", s)
            if not mh_re: continue
            hnum, rest = int(mh_re.group(1)), mh_re.group(2)
            ips = re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", rest)
            rtts = [float(x) for x in re.findall(r"([\d.]+)\s*ms", rest)]
            ip_s = ips[0] if ips else ("*" if "no reply" in rest.lower() else rest.split()[0])
            avg = round(sum(rtts) / len(rtts), 2) if rtts else None
            hops.append({"hop": hnum, "ip": ip_s, "hostname": "", "rtts": rtts, "avg_ms": avg})

    # Fast reverse PTR resolution for discovered hop IPs
    uniq_ips = [h["ip"] for h in hops if re.fullmatch(r"(?:\d{1,3}\.){3}\d{1,3}", h["ip"])]
    ptr_map = {}
    if uniq_ips:
        def _ptr(ip_x):
            try: return ip_x, socket.gethostbyaddr(ip_x)[0]
            except Exception: return ip_x, ""
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(uniq_ips))) as ex:
            for ip_x, nm in ex.map(_ptr, set(uniq_ips)):
                ptr_map[ip_x] = nm
        for h in hops:
            if h["ip"] in ptr_map:
                h["hostname"] = ptr_map[h["ip"]]
    return {"ok": True, "target": target, "tool": tool_used, "hops": hops, "raw": out.strip()}


def tool_dns_lookup(query, qtype="A", server=""):
    q = (query or "").strip()
    if not q or len(q) > 200 or not re.match(r"^[A-Za-z0-9._:-]+$", q):
        raise ValueError("Tên miền hoặc IP truy vấn DNS không hợp lệ.")
    qt = str(qtype or "A").strip().upper()
    if qt not in ("A", "AAAA", "PTR", "MX", "NS", "TXT", "CNAME", "SOA", "ANY"):
        qt = "A"
    srv = (server or "").strip()
    if srv:
        srv = validate_host_or_ip(srv)

    t0 = time.monotonic()
    records = []
    raw_out = ""
    if shutil.which("dig"):
        cmd = ["dig", "+noall", "+answer", "+stats", "+time=3", "+tries=1"]
        if srv: cmd.append("@" + srv)
        if qt == "PTR" and re.fullmatch(r"(?:\d{1,3}\.){3}\d{1,3}", q):
            cmd += ["-x", q]
        else:
            cmd += [q, qt]
        res = subprocess.run(cmd, shell=False, capture_output=True, text=True, timeout=8, errors="replace")
        raw_out = (res.stdout or res.stderr or "").strip()
        for line in raw_out.splitlines():
            if not line or line.startswith(";"): continue
            parts = line.split(None, 4)
            if len(parts) >= 5:
                records.append({"name": parts[0], "ttl": parts[1], "class": parts[2], "type": parts[3], "value": parts[4]})
    else:
        # Pure Python socket fallback (A/AAAA/PTR)
        if qt == "PTR":
            try:
                hn, aliases, _ = socket.gethostbyaddr(q)
                records.append({"name": q, "ttl": "—", "class": "IN", "type": "PTR", "value": hn})
            except Exception as e:
                raw_out = str(e)
        else:
            fam = socket.AF_INET6 if qt == "AAAA" else socket.AF_INET
            try:
                infos = socket.getaddrinfo(q, None, fam, socket.SOCK_STREAM)
                for ip_v in sorted({x[4][0] for x in infos}):
                    records.append({"name": q, "ttl": "—", "class": "IN", "type": qt, "value": ip_v})
            except Exception as e:
                raw_out = str(e)
        if not raw_out:
            raw_out = "\n".join(f"{r['name']} {r['type']} {r['value']}" for r in records) or "Không có bản ghi."
    elapsed = round((time.monotonic() - t0) * 1000.0, 1)
    return {"ok": True, "query": q, "qtype": qt, "server": srv or "System Default", "elapsed_ms": elapsed, "records": records, "raw": raw_out}


def _parse_ports_spec(spec):
    ports = []
    seen = set()
    for part in re.split(r"[\s,;]+", str(spec or "").strip()):
        if not part: continue
        if "-" in part:
            a, b = part.split("-", 1)
            if a.isdigit() and b.isdigit():
                lo, hi = int(a), int(b)
                if 1 <= lo <= hi <= 65535 and (hi - lo) <= 128:
                    for p in range(lo, hi + 1):
                        if p not in seen: seen.add(p); ports.append(p)
        elif part.isdigit():
            p = int(part)
            if 1 <= p <= 65535 and p not in seen:
                seen.add(p); ports.append(p)
        if len(ports) >= 128:
            break
    if not ports:
        raise ValueError("Danh sách cổng không hợp lệ (ví dụ: 22,80,443,3389 hoặc 8000-8095, tối đa 128 cổng).")
    return ports[:128]


def tool_port_scan(host, ports_spec="22,80,443,445,3389,8091", timeout=1.5):
    target = validate_host_or_ip(host)
    ports = _parse_ports_spec(ports_spec)
    to_s = max(0.3, min(5.0, float(timeout or 1.5)))
    try:
        resolved_ip = socket.gethostbyname(target)
    except Exception:
        resolved_ip = target

    def _scan_one(p):
        t0 = time.monotonic()
        try:
            with socket.create_connection((resolved_ip, p), timeout=to_s) as s:
                ms = round((time.monotonic() - t0) * 1000.0, 1)
                banner = ""
                if p in (443, 8443, 5001, 8006, 636):
                    try:
                        ctx = ssl.create_default_context()
                        ctx.check_hostname = False
                        ctx.verify_mode = ssl.CERT_NONE
                        with socket.create_connection((resolved_ip, p), timeout=2.0) as s2:
                            with ctx.wrap_socket(s2, server_hostname=target) as ss:
                                banner = f"TLS {ss.version() or ''}".strip()
                    except Exception:
                        pass
                elif p in (21, 22, 25, 110, 143):
                    try:
                        s.settimeout(0.6)
                        b = s.recv(120)
                        if b: banner = b.decode("utf-8", errors="replace").splitlines()[0].strip()[:80]
                    except Exception:
                        pass
                return {"port": p, "open": True, "service": WELL_KNOWN_PORTS.get(p, "—"), "rtt_ms": ms, "banner": banner}
        except Exception:
            return {"port": p, "open": False, "service": WELL_KNOWN_PORTS.get(p, "—"), "rtt_ms": None, "banner": ""}

    t_all = time.monotonic()
    res = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(32, len(ports))) as ex:
        for r in ex.map(_scan_one, ports):
            res.append(r)
    res.sort(key=lambda x: (0 if x["open"] else 1, x["port"]))
    return {
        "ok": True, "target": target, "resolved_ip": resolved_ip,
        "scanned": len(ports), "open_count": sum(1 for r in res if r["open"]),
        "elapsed_ms": round((time.monotonic() - t_all) * 1000.0, 1),
        "results": res,
    }


def tool_subnet_calc(cidr, split_prefix=None):
    s = (cidr or "").strip()
    try:
        iface = ipaddress.IPv4Interface(s)
        net = iface.network
    except Exception:
        raise ValueError("Định dạng CIDR không hợp lệ (ví dụ: 192.168.10.0/22 hoặc 10.10.1.5/24).")
    usable = max(0, net.num_addresses - 2) if net.prefixlen <= 30 else (2 if net.prefixlen == 31 else 1)
    first_ip = str(net.network_address + 1) if net.prefixlen <= 30 else str(net.network_address)
    last_ip = str(net.broadcast_address - 1) if net.prefixlen <= 30 else str(net.broadcast_address)
    first_oct = int(str(net.network_address).split(".")[0])
    cls = "A" if first_oct < 128 else ("B" if first_oct < 192 else ("C" if first_oct < 224 else "D/E"))
    splits = []
    if split_prefix:
        sp = int(split_prefix)
        if net.prefixlen < sp <= 30 and (sp - net.prefixlen) <= 6:
            for sub in list(net.subnets(new_prefix=sp))[:64]:
                splits.append({
                    "cidr": str(sub), "network": str(sub.network_address), "broadcast": str(sub.broadcast_address),
                    "range": f"{sub.network_address + 1} – {sub.broadcast_address - 1}",
                    "usable": max(0, sub.num_addresses - 2),
                })
    return {
        "ok": True, "input": s, "cidr": str(net), "ip": str(iface.ip),
        "network": str(net.network_address), "broadcast": str(net.broadcast_address),
        "netmask": str(net.netmask), "wildcard": str(net.hostmask),
        "prefix": net.prefixlen, "first_usable": first_ip, "last_usable": last_ip,
        "total_addresses": net.num_addresses, "usable_hosts": usable,
        "is_private": net.is_private, "ip_class": cls,
        "binary_ip": ".".join(f"{int(o):08b}" for o in str(iface.ip).split(".")),
        "binary_mask": ".".join(f"{int(o):08b}" for o in str(net.netmask).split(".")),
        "splits": splits,
    }




def tool_mac_lookup(mac_str):
    mac = norm_mac(mac_str)
    if not mac:
        raise ValueError("Địa chỉ MAC không hợp lệ (ví dụ: 00:11:32:aa:bb:cc hoặc 0011.32aa.bbcc).")
    prefix = mac[:8]
    first_byte = int(mac[:2], 16)
    is_local = bool(first_byte & 0x02)
    is_multicast = bool(first_byte & 0x01)
    vendor = OUI_VENDORS.get(prefix, "Không có trong từ điển OUI nội bộ" + (" (Random/Locally Administered MAC)" if is_local else ""))
    # Also search local switch_manager.db to see where this MAC is plugged in!
    found_locs = []
    arp_ips = []
    conn = get_conn()
    try:
        for r in conn.execute(
            """SELECT d.id, d.hostname, d.location, p.if_index, p.name AS port_name, p.is_uplink, m.vlan, m.ip
               FROM mac_entries m JOIN devices d ON d.id=m.device_id
               JOIN ports p ON p.device_id=m.device_id AND p.if_index=m.if_index
               WHERE LOWER(m.mac)=? ORDER BY p.is_uplink ASC LIMIT 12""", (mac,)
        ).fetchall():
            found_locs.append(dict(r))
        for r in conn.execute("SELECT ip, if_name, updated_at FROM arp_table WHERE LOWER(mac)=? LIMIT 10", (mac,)).fetchall():
            arp_ips.append(dict(r))
    finally:
        conn.close()
    return {
        "ok": True, "mac": mac.upper(), "oui": prefix.upper(), "vendor": vendor,
        "is_locally_administered": is_local, "is_multicast": is_multicast,
        "switch_locations": found_locs, "arp_entries": arp_ips,
    }


def tool_snmp_quick(ip, community, oid=".1.3.6.1.2.1.1.1.0", mode="get"):
    target = validate_host_or_ip(ip)
    comm = (community or "").strip()
    if not comm:
        raise ValueError("Vui lòng nhập SNMPv2c Community.")
    oid_s = (oid or ".1.3.6.1.2.1.1.1.0").strip()
    if not re.fullmatch(r"\.?\d+(?:\.\d+)+", oid_s):
        raise ValueError("OID số không hợp lệ (ví dụ: .1.3.6.1.2.1.1.1.0).")
    if not oid_s.startswith("."):
        oid_s = "." + oid_s
    dev = {"ip": target, "snmp_version": "2c", "snmp_community": comm}
    t0 = time.monotonic()
    if mode == "walk":
        rows = snmp_walk(dev, oid_s, timeout=3, retries=1, raise_on_error=True)[:100]
    else:
        rows = snmp_get(dev, [oid_s], timeout=3, retries=1, raise_on_error=True)
    ms = round((time.monotonic() - t0) * 1000.0, 1)
    return {
        "ok": True, "ip": target, "oid": oid_s, "mode": mode, "elapsed_ms": ms, "count": len(rows),
        "rows": [{"oid": o, "type": t, "value": v} for o, t, v in rows],
    }


def query_toolbox_presets():
    """Trả về danh sách MAC/ARP gần đây & thiết bị để chọn nhanh cho Wake-on-LAN / Ping / Port Scan."""
    conn = get_conn()
    try:
        devs = [dict(r) for r in conn.execute("SELECT id, hostname, ip, role, location FROM devices WHERE enabled=1 ORDER BY role, hostname").fetchall()]
        arps = [dict(r) for r in conn.execute("SELECT ip, mac, if_name FROM arp_table ORDER BY updated_at DESC LIMIT 80").fetchall()]
    finally:
        conn.close()
    return {
        "devices": devs,
        "arp_hosts": arps,
        "has_traceroute": bool(shutil.which("traceroute") or shutil.which("tracepath")),
        "has_dig": bool(shutil.which("dig")),
    }
