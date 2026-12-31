# Network Manager v3.2 — Enterprise Network Infrastructure Monitor

> Hệ thống giám sát hạ tầng mạng nội bộ **tự lưu trữ (self-hosted), 100% offline, không cần thư viện Python bên thứ ba hay Node.js/npm build** dành cho Ubuntu Server — xây dựng trên **Python 3 Standard Library + SQLite (WAL) + Net-SNMP**.

![Version](https://img.shields.io/badge/version-3.2-3b82f6?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.10%2B%20(Stdlib%20Only)-3776ab?style=flat-square&logo=python&logoColor=white)
![Database](https://img.shields.io/badge/SQLite-WAL%20%2B%2014%20Indexes-0f766e?style=flat-square&logo=sqlite&logoColor=white)
![Protocol](https://img.shields.io/badge/Protocol-SNMPv2c%2Fv3%20%2B%20ICMP%2FTCP%2FHTTP-16a34a?style=flat-square)
![Telegram](https://img.shields.io/badge/Alerts-Telegram%20Bot%20API-26A5E4?style=flat-square&logo=telegram&logoColor=white)
![Platform](https://img.shields.io/badge/Ubuntu-22.04%20%2F%2024.04%20LTS-e95420?style=flat-square&logo=ubuntu&logoColor=white)

<p align="center">
  <img src="docs/screenshots/preview_dashboard.png" alt="Network Manager v3.2 — NOC Dashboard & Grafana WAN Chart" width="100%">
</p>

---

## Mục lục

- [Điểm nổi bật ở phiên bản v3.2](#điểm-nổi-bật-ở-phiên-bản-v32)
- [Toàn bộ tính năng chính](#toàn-bộ-tính-năng-chính)
  - [1. NOC Dashboard tùy biến (13 Widget)](#1-noc-dashboard-tùy-biến-13-widget)
  - [2. Cảnh báo chủ động qua Telegram (7 Nhóm · 21 Luật con · Live Preview)](#2-cảnh-báo-chủ-động-qua-telegram-7-nhóm--21-luật-con--live-preview)
  - [3. Ping Monitor đa giao thức (ICMP / TCP / HTTP + SSL)](#3-ping-monitor-đa-giao-thức-icmp--tcp--http--ssl)
  - [4. NetOps Toolbox (6 Công cụ Tác nghiệp nhanh)](#4-netops-toolbox-6-công-cụ-tác-nghiệp-nhanh)
  - [5. Sơ đồ mạng tự động (Network Topology)](#5-sơ-đồ-mạng-tự-động-network-topology)
  - [6. Giám sát đa thiết bị chuyên sâu](#6-giám-sát-đa-thiết-bị-chuyên-sâu)
  - [7. Thống kê 1 năm, Chẩn đoán L1/L2 + Optical DOM & Báo cáo](#7-thống-kê-1-năm-chẩn-đoán-l1l2--optical-dom--báo-cáo)
- [Kiến trúc hệ thống & Hiệu năng](#kiến-trúc-hệ-thống--hiệu-năng)
- [Cấu trúc thư mục & Bản đồ URL](#cấu-trúc-thư-mục--bản-đồ-url)
- [Hướng dẫn Cài đặt & Nâng cấp](#hướng-dẫn-cài-đặt--nâng-cấp)
- [Vận hành, Sao lưu & Bảo mật](#vận-hành-sao-lưu--bảo-mật)

---

## Điểm nổi bật ở phiên bản v3.2

* **Hệ thống Cảnh báo Telegram chuyên sâu (`/alerts`):** Giao diện 2 cột gọn gàng, hỗ trợ nhiều Chat ID / Group ID & Forum Topic, **tùy chỉnh Mẫu tin nhắn HTML kèm khung Live Preview trực quan**, và **7 nhóm / 21 luật cảnh báo con** mở rộng dạng Accordion cho phép bật/tắt, chọn mức **Critical / Warning / Auto** và chỉnh ngưỡng ngay trên từng dòng.
* **Ping Monitor chủ động (`/ping`):** Kết hợp ưu điểm của *Uptime Kuma* (dải 36 thanh Heartbeat + Uptime 24h/7d) và *SmokePing* (biểu đồ Grafana RTT Min/Avg/Max + Jitter + Packet Loss) cho 3 giao thức **ICMP**, **TCP Port** và **HTTP/HTTPS + đếm ngày hết hạn SSL**.
* **NetOps Toolbox (`/toolbox`):** Bộ **6 công cụ tác nghiệp** chạy trực tiếp từ server Ubuntu (*Ping tức thì*, *Traceroute + PTR*, *DNS Lookup*, *TCP Port Scanner*, *Subnet Calculator*, *MAC OUI Offline + SNMP Quick Get/Walk*).
* **Giao diện tinh gọn & Accordion đồng bộ:** Thanh sidebar chính rút gọn (`184px` ↔ `54px`), **cột Danh sách Thiết bị ghim cố định ngay bên phải sidebar chính** (chỉ giữ Tên, IP và Model), tự động thu gọn mục cũ khi mở mục mới trên toàn ứng dụng, 2 nền **Đen nhám / Sáng** + **5 màu nhấn**.
* **100% Python 3 Standard Library & SQLite WAL:** Không cần `pip install`, không `virtualenv`, không `npm/build`; triển khai chuẩn hóa vào `/opt/network-manager` (`network-manager.service`).

---

## Toàn bộ tính năng chính

### 1. NOC Dashboard tùy biến (13 Widget)

Lưới 12 cột kéo-thả, lưu nhiều bố cục Preset (*NOC Tổng quan* và *WAN, Firewall & Quang*) và tự động làm mới định kỳ:

| Nhóm | Danh sách Widget hỗ trợ |
| :--- | :--- |
| **Tổng quan & Cảnh báo** | **Thẻ KPI Tổng quan** · **Trung tâm Cảnh báo & Sự cố** (bấm nhảy thẳng tới cổng lỗi) |
| **Lưu lượng & Băng thông** | **Biểu đồ Lưu lượng WAN / Internet** (Grafana Style, aligned downsample) · **Top Cổng lưu lượng cao** · **Biểu đồ Cổng ghim** |
| **Thiết bị & Hạ tầng** | **Tình trạng Thiết bị** (CPU/RAM/Temp + Sparkline 24h) · **Tổng quan Wi-Fi (UniFi AP)** · **Lưu trữ NAS (Synology)** · **Quy hoạch Cổng** · **Hầm VPN Site-to-Site** · **Công suất Quang SFP/DOM** |
| **Vận hành** | **Trạng thái Hệ thống & Quét SNMP** · **Ghi chú / Checklist Vận hành** |

---

### 2. Cảnh báo chủ động qua Telegram (7 Nhóm · 21 Luật con · Live Preview)

* **Cài đặt Telegram Bot:** Hỗ trợ Bot Token (ẩn mật khẩu), nhiều Chat ID / Group ID cùng lúc, Forum Topic (`message_thread_id`), tiền tố chi nhánh (`{prefix}`), gắn link mở Web UI, gửi im lặng cho Warning/Resolved, kiểm tra `getMe` và gửi tin nhắn thử ngay trên giao diện.
* **Mẫu tin nhắn tùy chỉnh & Live Preview:** Soạn riêng **Mẫu Cảnh báo** và **Mẫu Khôi phục** với các nút chèn biến nhanh (`{icon}`, `{tag}`, `{prefix}`, `{category}`, `{title}`, `{detail}`, `{time}`, `{link_line}`...), hỗ trợ thẻ HTML chuẩn Telegram (`<b>`, `<i>`, `<code>`, `<a>`) và xem trước trực tiếp trong khung chat Telegram (Dark/Light).
* **7 nhóm / 21 luật cảnh báo mở rộng dạng Accordion:**
  1. **Thiết bị & Hoạt động (SNMP):** Thiết bị Offline / Mất SNMP · Phát hiện Reboot bất thường.
  2. **Đường truyền WAN & Hầm VPN:** Đường Internet WAN Down · Hầm VPN IPsec Site-to-Site Down.
  3. **Ping Monitor & Chứng chỉ SSL:** Đích Ping Offline · Đích Ping chậm/mất gói · Chứng chỉ SSL/TLS sắp hết hạn (`≤ N ngày`).
  4. **Tầng vật lý L1/L2 & Quang SFP (DOM):** Lỗi cổng L1/L2 Nghiêm trọng · Lỗi cổng L1/L2 Cảnh báo · Quang DOM Nghiêm trọng · Quang DOM Cảnh báo.
  5. **Wi-Fi (UniFi AP):** AP Isolated · AP tụt tốc độ dây 100M · Tải kênh sóng RF cao (`CU ≥ %`).
  6. **Lưu trữ Synology NAS:** Lỗi hệ thống / RAID Degraded · Ổ cứng cảnh báo (SMART/Bad Sector/Reconnect) · Dung lượng Volume sắp đầy (`≥ %`).
  7. **Tài nguyên & Dung lượng Cổng:** CPU cao (`≥ %`) · RAM cao (`≥ %`) · Nhiệt độ cao (`≥ °C`) · Switch sắp hết cổng trống (`≥ %`).
* **Chống spam & Bảo trì:** Đếm số chu kỳ lỗi liên tiếp trước khi gửi, thời gian Cooldown nhắc lại, tự gửi **ĐÃ KHÔI PHỤC (RESOLVED)**, **Khung giờ yên lặng (Quiet Hours)** (cho phép ngoại lệ Critical), **Chế độ Bảo trì (Mute 30p / 1h / 4h)** và tắt tiếng riêng từng sự cố lẻ.

---

### 3. Ping Monitor đa giao thức (ICMP / TCP / HTTP + SSL)

* **3 chế độ đo chủ động:** **ICMP** (4 gói đo `Min / Avg / Max RTT`, `Jitter` và `Packet Loss %`), **TCP Port** (đo thời gian bắt tay cổng dịch vụ) và **HTTP / HTTPS** (kiểm tra mã `200..399` kèm tự động kiểm tra số ngày còn lại của chứng chỉ TLS/SSL).
* **Giao diện & Lưu trữ:** Dải **36 thanh Heartbeat** xanh/vàng/đỏ, tỷ lệ **Uptime 24h / 7d**, biểu đồ Grafana (`1h / 6h / 24h / 7d`) vẽ `RTT Avg`, `RTT Max`, `Jitter` + thanh trạng thái `Up/Dn`, lưu chuỗi thời gian trong `metrics.db` (`ping_samples`), hỗ trợ **`+ Nhập từ thiết bị`** chỉ với 1 cú bấm.

---

### 4. NetOps Toolbox (6 Công cụ Tác nghiệp nhanh)

Tất cả chạy trực tiếp từ server Ubuntu với kiểm tra đầu vào chặt (`shell=False`):

| # | Công cụ | Chức năng chính |
| :---: | :--- | :--- |
| 1 | **Ping Tức thì** | Chọn 4/10/20 gói, kích thước gói, chọn nhanh thiết bị, KPI Min/Avg/Max/Jitter/Loss + output đầy đủ |
| 2 | **Traceroute** | Truy vết từng Hop, tự phân giải ngược **PTR Hostname** và vẽ thanh bar độ trễ |
| 3 | **DNS Lookup** | Tra cứu `A / AAAA / PTR / MX / NS / TXT / CNAME / SOA` với DNS Server tùy chọn (OS, 8.8.8.8, 1.1.1.1, AD DNS) |
| 4 | **Port Scanner** | Quét đa luồng tối đa 128 cổng TCP/lượt, 4 profile nhanh (*Web/Proxy*, *Windows/AD*, *Thiết bị mạng*, *Linux/NAS/DB*), đọc banner & TLS |
| 5 | **Subnet Calculator** | Tính CIDR, dải Host khả dụng, Subnet Mask, Wildcard, nhị phân và bảng **chia Subnet con (`/24` → `/30`)** |
| 6 | **MAC OUI & SNMP** | Tra hãng sản xuất từ địa chỉ MAC (từ điển OUI offline), tìm **Switch & Port** đang cắm MAC đó + **SNMPv2c Quick Get / Walk** |

---

### 5. Sơ đồ mạng tự động (Network Topology)

<p align="center">
  <img src="docs/screenshots/preview_topology.png" alt="Network Manager v3.2 — Network Topology Dark Mode" width="100%">
</p>

* Dựng đồ thị **Pure SVG** tự động từ **LLDP, CDP, bảng WAN**, lọc liên kết CDP đi xuyên switch trung gian, bộ icon phần cứng phẳng lớn (`1.38x`), nhãn gọn **Tên + IP**, 3 chế độ nhãn **`Nhãn: Gọn` / `Đủ` / `Hover`**, kéo-thả lưu tọa độ, mini-chart 6h và xuất **SVG / PNG** giữ nguyên theme.

---

### 6. Giám sát đa thiết bị chuyên sâu

<p align="center">
  <img src="docs/screenshots/preview_devices.png" alt="Switch Faceplate, Optical DOM & FortiGate Interface Tree" width="100%">
</p>

<p align="center">
  <img src="docs/screenshots/preview_storage_wifi.png" alt="Synology NAS Bays/Volumes & UniFi AP RF/SSID" width="100%">
</p>

* **Switch (Cisco Catalyst/IOS/C1200/C1300/CBS/SG-SX, PLANET SGS/XGS):** Faceplate RJ45 & SFP+ 3 màu trạng thái, VLAN Access/Trunk/Voice, LAG members, PoE, MAC ↔ IP ARP và lưu lịch sử thiết bị cắm gần nhất.
* **Firewall / Gateway (FortiGate):** Cây phân cấp Interface dạng Accordion từ `ifStackTable` (`Physical → LAG → VLAN → VPN Tunnel`), sửa layout cha-con/loại, Health (CPU/RAM/Sessions/Temp/Fan/PSU) và bảng ARP đối chiếu về Switch/Port.
* **Synology NAS & UniFi Wi-Fi AP:** Khay ổ cứng, Storage Pool/Volume, cơ chế chống cảnh báo giả cho Reconnect/SMART; sóng Radio RF (CU% Self/Nhiễu), SSID/VAP, Clients theo băng tần và tự lọc lỗi `TxRetries` chipset MediaTek.

---

### 7. Thống kê 1 năm, Chẩn đoán L1/L2 + Optical DOM & Báo cáo

* **Fast Poller 60 giây & Rollup 1 năm (`metrics.db`):** Raw 7d → 5m (30d) → 1h (365d) → 1d (365d); biểu đồ Grafana hỗ trợ Zoom kéo chuột, Live 5s, so sánh tối đa 6 cổng, xuất CSV/SVG/PNG.
* **Chẩn đoán L1/L2 & Quang DOM:** Phân tích delta CRC/FCS, Half-Duplex, tụt 1G→100M, Discards, VPN rớt gói và công suất quang Rx/Tx/Temp/Bias (PLANET DDM, Cisco SB, Cisco IOS).
* **Trình tạo Báo cáo Quản trị & Kỹ thuật:** 11 mục tùy biến, nhúng trực tiếp Sơ đồ mạng, xem trước nền giấy trắng chuẩn in **PDF / xuất HTML độc lập**.

---

## Kiến trúc hệ thống & Hiệu năng

```mermaid
flowchart LR
    subgraph Devices["Hạ tầng Mạng"]
        SW["Switch<br/>Cisco / PLANET"]
        FW["Firewall<br/>FortiGate"]
        AP["Wi-Fi AP<br/>UniFi"]
        NAS["NAS Storage<br/>Synology"]
        EXT["Đích Ping / Web<br/>ICMP · TCP · HTTPS"]
    end

    subgraph Backend["Network Manager v3.2 (Python 3 Stdlib)"]
        POLL["Main Poller (5m)<br/>pollers/*"]
        FAST["Fast Poller (60s)<br/>metrics.py"]
        PING["Ping Monitor<br/>ping_monitor.py"]
        ALRT["Alert Engine<br/>alerts.py"]
        HTTP["HTTP/1.1 Server (:8091)<br/>Keep-Alive · Gzip · ETag 304"]
    end

    subgraph Storage["SQLite WAL + 14 Indexes"]
        DB1[("switch_manager.db")]
        DB2[("metrics.db")]
    end

    TG["Telegram Bot API<br/>(Custom HTML + Resolved)"]
    UI["SPA Frontend (14 Lazy JS)<br/>Dark/Light · Grafana Charts"]

    Devices --> POLL
    Devices --> FAST
    EXT --> PING
    POLL --> DB1
    FAST --> DB2
    PING --> DB1
    PING --> DB2
    POLL --> ALRT
    PING --> ALRT
    ALRT -->|HTTPS POST| TG
    DB1 --> HTTP
    DB2 --> HTTP
    HTTP <-->|REST API + Gzip| UI
```

---

## Cấu trúc thư mục & Bản đồ URL

```text
/opt/network-manager/
├── app.py                        # Entrypoint, HTTP/1.1 + Gzip Server, SPA & REST API Router
├── db.py                         # SQLite WAL, auto-migration, 14 secondary indexes, TTL cache
├── snmp_core.py                  # Bảng OID chuẩn/vendor, wrapper net-snmp, hàm parse
├── metrics.py                    # Fast Poller 60s, rollup/prune 1 năm, aligned WAN downsample
├── pollers/                      # common.py, switch.py, gateway.py, unifi_ap.py, synology_nas.py, scheduler.py
├── features/                     # dashboard.py, topology.py, diagnostics.py, reports.py, search.py,
│                                 # alerts.py, ping_monitor.py, toolbox.py
├── static/
│   ├── index.html                # Khung SPA: Compact Sidebar + Docked Device Sub-Sidebar + Topbar
│   ├── css/                      # app.css, theme-v31.css
│   └── js/                       # 14 module JS (core.js + 13 module lazy-load theo route)
├── deploy/
│   ├── install.sh                # Script cài mới / nâng cấp tự động (tự backup DB)
│   └── network-manager.service   # Systemd unit chuẩn (/opt/network-manager, cổng 8091)
└── docs/
    ├── screenshots/              # 4 ảnh minh họa giao diện
    └── Network_Manager_v3.2_Operational_Manual_FullCode.docx
```

| URL Path | Module JS tải động | Chức năng |
| :--- | :--- | :--- |
| `/` hoặc `/dashboard` | `dashboard.js` | Trang chủ NOC Dashboard 13 widget |
| `/devices/{sw\|gw\|ap\|nas}/<id>` | `switch/gateway/ap/nas.js` | Chi tiết thiết bị + cột Danh sách Thiết bị bên phải sidebar |
| `/topology` | `topology.js` | Sơ đồ mạng Pure SVG tương tác |
| `/ping` | `ping.js` | Ping Monitor (ICMP / TCP / HTTP + SSL Expiry) |
| `/stats` | `stats.js` | Thống kê WAN, Top N & So sánh đa cổng |
| `/diagnostics` | `diagnostics.js` | Chẩn đoán L1/L2 & Công suất quang DOM toàn mạng |
| `/alerts` | `alerts.js` | Trung tâm Cảnh báo, Telegram Bot, Mẫu Live Preview & 21 Luật |
| `/toolbox` | `toolbox.js` | NetOps Toolbox (6 công cụ tác nghiệp) |
| `/reports` | `reports.js` + `topology.js` | Trình tạo Báo cáo & In PDF / Xuất HTML |
| `/settings` | `settings.js` | Cấu hình SNMP, CRUD thiết bị & bảo trì `metrics.db` |

---

## Hướng dẫn Cài đặt & Nâng cấp

### Yêu cầu hệ thống
* Ubuntu Server 22.04 LTS / 24.04 LTS (`x86_64` / `ARM64`).
* Gói hệ thống: `python3` (≥ 3.10), `snmp`, `curl`, `unzip`, `traceroute`, `dnsutils`.
* Tường lửa: Mở chiều ra `UDP/161` (SNMP), `ICMP` (Ping), `TCP/443` (Telegram API nếu bật cảnh báo); mở chiều vào `TCP/8091` cho Web UI.

### Cài mới hoặc Nâng cấp nhanh bằng Script tự động

```bash
# 1. Cài gói hỗ trợ bổ sung cho NetOps Toolbox (tùy chọn)
sudo apt update && sudo apt install -y python3 snmp curl unzip traceroute dnsutils

# 2. Giải nén gói phát hành vào /tmp và chạy script triển khai
rm -rf /tmp/network_manager_v32
unzip network_manager_v3.2_final_github.zip -d /tmp/network_manager_v32
cd /tmp/network_manager_v32
sudo bash deploy/install.sh
rm -rf /tmp/network_manager_v32
```

*(Script tự động sao lưu nguyên vẹn `switch_manager.db` và `metrics.db` vào `/opt/network-manager/backups/pre_v32_<timestamp>/`, tạo các bảng & index mới và khởi động `network-manager.service`. Xong nhấn `Ctrl + F5` trên trình duyệt.)*

---

## Vận hành, Sao lưu & Bảo mật

```bash
# Trạng thái & log dịch vụ
sudo systemctl status network-manager --no-pager
sudo journalctl -u network-manager -n 50 --no-pager

# Sao lưu nóng (Hot Backup) cho SQLite WAL
sudo sqlite3 /opt/network-manager/switch_manager.db \
  ".backup '/opt/network-manager/backups/nm_$(date +%F).db'"
```

* Không commit file `*.db`, `*.db-wal`, `*.db-shm` lên Git (đã chặn sẵn trong `.gitignore`) vì chứa SNMP credentials & Telegram Bot Token.
* Khuyên dùng Nginx HTTPS Reverse Proxy nếu truy cập từ mạng mở rộng và giới hạn SNMP ACL chỉ cho phép IP server Network Manager.
