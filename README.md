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
  - [2. Trung tâm Cảnh báo & Telegram (Mẫu HTML · Live Preview · 7 Nhóm / 21 Luật)](#2-trung-tâm-cảnh-báo--telegram-mẫu-html--live-preview--7-nhóm--21-luật)
  - [3. Ping Monitor đa giao thức (ICMP / TCP / HTTP + SSL)](#3-ping-monitor-đa-giao-thức-icmp--tcp--http--ssl)
  - [4. NetOps Toolbox (6 Công cụ Tác nghiệp nhanh)](#4-netops-toolbox-6-công-cụ-tác-nghiệp-nhanh)
  - [5. Sơ đồ mạng tự động (Network Topology)](#5-sơ-đồ-mạng-tự-động-network-topology)
  - [6. Giám sát đa thiết bị chuyên sâu (Switch · Firewall · NAS · Wi-Fi AP)](#6-giám-sát-đa-thiết-bị-chuyên-sâu-switch--firewall--nas--wi-fi-ap)
  - [7. Thống kê 1 năm, Chẩn đoán L1/L2 + Optical DOM & Báo cáo](#7-thống-kê-1-năm-chẩn-đoán-l1l2--optical-dom--báo-cáo)
- [Kiến trúc hệ thống & Luồng dữ liệu](#kiến-trúc-hệ-thống--luồng-dữ-liệu)
- [Tối ưu hiệu năng](#tối-ưu-hiệu-năng)
- [Cấu trúc thư mục & Bản đồ URL](#cấu-trúc-thư-mục--bản-đồ-url)
- [Hướng dẫn Cài đặt & Nâng cấp](#hướng-dẫn-cài-đặt--nâng-cấp)
- [Vận hành, Sao lưu & Bảo mật](#vận-hành-sao-lưu--bảo-mật)

---

## Điểm nổi bật ở phiên bản v3.2

* **Không phụ thuộc thư viện ngoài:** Chỉ cần `python3` và `snmp` có sẵn trên Ubuntu — không `pip install`, không `virtualenv`, không `npm/webpack`, vận hành ổn định trong mạng nội bộ không cần Internet (chỉ cần HTTPS ra ngoài nếu bật gửi Telegram).
* **Trung tâm Cảnh báo Telegram chuyên sâu (`/alerts`):** Bố cục 2 cột với menu dọc bên trái, hỗ trợ gửi nhiều Chat ID / Group ID & Forum Topic, **tùy chỉnh Mẫu tin nhắn HTML với khung Live Preview**, và **7 nhóm / 21 luật cảnh báo con dạng Accordion** cho phép phân loại **Critical / Warning / Auto** và chỉnh ngưỡng ngay trên từng dòng.
* **Ping Monitor chủ động (`/ping`):** Kết hợp trực quan giữa *Uptime Kuma* (dải 36 thanh Heartbeat + Uptime 24h/7d) và *SmokePing* (biểu đồ Grafana RTT Avg/Max + Jitter + Packet Loss) cho 3 giao thức **ICMP**, **TCP Port** và **HTTP/HTTPS + đếm ngày hết hạn SSL**.
* **NetOps Toolbox (`/toolbox`):** Bộ **6 công cụ tác nghiệp** chạy trực tiếp từ server Ubuntu với `shell=False` (*Ping tức thì*, *Traceroute + PTR*, *DNS Lookup*, *Port Scanner*, *Subnet Calculator*, *MAC OUI Offline & SNMP Quick*).
* **Giao diện tinh gọn & Accordion đồng bộ:** Thanh sidebar chính gọn (`184px` ↔ `54px`), **cột Danh sách Thiết bị (`252px`) ghim cố định ngay bên phải sidebar chính** (chỉ giữ Tên, IP và Model), tự động thu gọn mục cũ khi mở mục mới trên toàn ứng dụng, 2 chế độ nền **Đen nhám / Sáng** + **5 màu nhấn**.

---

## Toàn bộ tính năng chính

### 1. NOC Dashboard tùy biến (13 Widget)

Xây dựng trang giám sát trung tâm theo lưới 12 cột kéo-thả, tùy chỉnh độ rộng (`4 / 6 / 8 / 12`), lưu nhiều bố cục Preset (có sẵn **NOC Tổng quan** và **WAN, Firewall & Quang**) và tự động làm mới định kỳ:

| Nhóm | Danh sách Widget hỗ trợ |
| :--- | :--- |
| **Tổng quan & Cảnh báo** | **Thẻ KPI Tổng quan** (thiết bị, cổng, WAN, Wi-Fi, NAS, VPN, ARP, cảnh báo) · **Trung tâm Cảnh báo & Sự cố** (bấm nhảy thẳng tới thiết bị/cổng lỗi) |
| **Lưu lượng & Băng thông** | **Biểu đồ Lưu lượng WAN / Internet** (Grafana Style, aligned downsample ≤180 điểm) · **Top Cổng lưu lượng cao** (theo GB / Peak bps) · **Biểu đồ Cổng ghim** |
| **Thiết bị & Hạ tầng** | **Tình trạng Thiết bị** (CPU / RAM / Temp / Uptime + Sparkline 24h) · **Tổng quan Wi-Fi (UniFi AP)** · **Lưu trữ NAS (Synology)** · **Quy hoạch Cổng theo Tầng/Switch** · **Hầm VPN Site-to-Site** · **Công suất Quang SFP/DOM** |
| **Vận hành** | **Trạng thái Hệ thống & Quét SNMP** (chu kỳ 5p, Fast Poll 60s, dung lượng `metrics.db`) · **Ghi chú / Checklist Vận hành** |

---

### 2. Trung tâm Cảnh báo & Telegram (Mẫu HTML · Live Preview · 7 Nhóm / 21 Luật)

<p align="center">
  <img src="docs/screenshots/preview_alerts.png" alt="Network Manager v3.2 — Telegram Alerts, Live Preview & Accordion Rules" width="100%">
</p>

* **Cài đặt Telegram Bot:** Nhập Bot Token (tự ẩn mật khẩu), hỗ trợ gửi đồng thời tới **nhiều Chat ID / Group ID** và **Forum Topic (`message_thread_id`)**, tiền tố hệ thống (`{prefix}`), link mở nhanh Web UI, gửi im lặng cho Warning/Resolved, nút **Kiểm tra Bot (`getMe`)** và **Gửi tin nhắn thử**.
* **Tùy chỉnh Mẫu tin nhắn & Xem trước trực tiếp (Live Preview):** Soạn riêng **Mẫu Cảnh báo** và **Mẫu Khôi phục**, bấm chèn nhanh 10 biến (`{icon}`, `{tag}`, `{prefix}`, `{category}`, `{title}`, `{detail}`, `{time}`, `{link_line}`, `{web_url}`, `{level}`), hỗ trợ định dạng HTML chuẩn của Telegram (`<b>`, `<i>`, `<code>`, `<a>`) và xem trước ngay trong khung chat Telegram (Dark/Light).
* **7 nhóm / 21 luật cảnh báo con mở rộng dạng Accordion:**
  1. **Thiết bị & Hoạt động (SNMP):** Thiết bị Offline / Mất SNMP · Phát hiện Reboot bất thường.
  2. **Đường truyền WAN & Hầm VPN:** Đường Internet WAN Down · Hầm VPN IPsec Site-to-Site Down.
  3. **Ping Monitor & Chứng chỉ SSL:** Đích Ping Offline · Đích Ping chậm/mất gói · Chứng chỉ SSL/TLS sắp hết hạn (`≤ N ngày`).
  4. **Tầng vật lý L1/L2 & Quang SFP (DOM):** Lỗi cổng L1/L2 Nghiêm trọng · Lỗi cổng L1/L2 Cảnh báo · Quang DOM Nghiêm trọng · Quang DOM Cảnh báo.
  5. **Wi-Fi (UniFi AP):** AP bị Isolated · AP tụt tốc độ dây 100M · Tải kênh sóng RF cao (`CU ≥ %`).
  6. **Lưu trữ Synology NAS:** Lỗi hệ thống / RAID Degraded · Ổ cứng cảnh báo (SMART / Bad Sector / Reconnect) · Dung lượng Volume sắp đầy (`≥ %`).
  7. **Tài nguyên & Dung lượng Cổng:** CPU cao (`≥ %`) · RAM cao (`≥ %`) · Nhiệt độ cao (`≥ °C`) · Switch sắp hết cổng trống (`≥ %`).
* **Chống spam & Bảo trì:** Đếm số chu kỳ lỗi liên tiếp trước khi báo, thời gian Cooldown nhắc lại, tự gửi **ĐÃ KHÔI PHỤC (RESOLVED)**, **Khung giờ yên lặng (Quiet Hours)** (cho phép ngoại lệ Critical), **Chế độ Bảo trì (Mute 30p / 1h / 4h)** và tắt tiếng riêng từng sự cố.

---

### 3. Ping Monitor đa giao thức (ICMP / TCP / HTTP + SSL)

<p align="center">
  <img src="docs/screenshots/preview_ping.png" alt="Network Manager v3.2 — Active Ping Monitor (ICMP, TCP, HTTP & SSL Expiry)" width="100%">
</p>

* **3 giao thức kiểm tra chủ động:**
  * **ICMP Ping (4 gói/lượt):** Đo `Min / Avg / Max RTT (ms)`, `Jitter (mdev)` và `Packet Loss (%)`.
  * **TCP Port:** Kiểm tra cổng dịch vụ (`22`, `443`, `636`, `1812`, `3389`, `8091`...) và đo thời gian bắt tay TCP.
  * **HTTP / HTTPS + SSL Expiry:** Kiểm tra mã phản hồi `HTTP 200..399`, độ trễ phản hồi và **tự đếm số ngày còn lại của chứng chỉ TLS/SSL** (tự cảnh báo Telegram khi sắp hết hạn).
* **Trực quan & Liên kết chặt:** Hiển thị **dải 36 thanh Heartbeat** gần nhất (xanh / vàng / đỏ), **Uptime 24h / 7d**, biểu đồ Grafana (`1h / 6h / 24h / 7d`) vẽ `RTT Avg`, `RTT Max`, `Jitter` kèm thanh trạng thái `Up/Dn`, lưu dữ liệu vào `metrics.db` (`ping_samples`) và hỗ trợ **`+ Nhập từ thiết bị`** chỉ với 1 cú bấm.

---

### 4. NetOps Toolbox (6 Công cụ Tác nghiệp nhanh)

<p align="center">
  <img src="docs/screenshots/preview_toolbox.png" alt="Network Manager v3.2 — NetOps Toolbox (6 Tools)" width="100%">
</p>

Tất cả chạy trực tiếp từ máy chủ Ubuntu với kiểm tra đầu vào chặt (`shell=False`, chống command injection):

| # | Công cụ | Chức năng chính |
| :---: | :--- | :--- |
| 1 | **Ping Tức thì** | Chọn 4 / 10 / 20 gói, kích thước gói, chọn nhanh từ danh sách thiết bị, hiển thị KPI Min/Avg/Max/Jitter/Loss + output đầy đủ |
| 2 | **Traceroute** | Truy vết từng chặng (Hop), tự phân giải ngược **PTR Hostname** và vẽ thanh bar độ trễ từng Hop |
| 3 | **DNS Lookup** | Tra cứu `A / AAAA / PTR / MX / NS / TXT / CNAME / SOA` với DNS Server tùy chọn (OS mặc định, `8.8.8.8`, `1.1.1.1`, AD DNS nội bộ) |
| 4 | **Port Scanner** | Quét đa luồng tối đa 128 cổng TCP/lượt, 4 profile nhanh (*Web/Proxy*, *Windows/AD*, *Thiết bị mạng*, *Linux/NAS/DB*), đọc banner & phiên bản TLS |
| 5 | **Subnet Calculator** | Tính CIDR, dải Host khả dụng, Subnet Mask, Wildcard, dạng nhị phân và bảng **chia Subnet con (`/24` → `/30`)** |
| 6 | **MAC OUI & SNMP** | Tra hãng sản xuất từ MAC (từ điển OUI offline ~180 hãng), đối chiếu ngay **Switch & Port đang cắm MAC đó** + **SNMPv2c Quick Get / Walk** |

---

### 5. Sơ đồ mạng tự động (Network Topology)

<p align="center">
  <img src="docs/screenshots/preview_topology.png" alt="Network Manager v3.2 — Network Topology Dark Mode" width="100%">
</p>

* **Tự động dựng đồ thị Pure SVG** từ dữ liệu **LLDP, CDP, bảng cổng WAN** và phân nhóm trực quan theo từng tầng / Server Room / WAN-ISP.
* **Lọc thông minh CDP đi xuyên switch trung gian:** Loại bỏ liên kết ảo khi switch non-Cisco cho gói multicast CDP đi xuyên qua.
* **Trực quan & Tương tác:** Icon phần cứng vector phẳng lớn (`1.38x`), nhãn thiết bị gọn **Tên + IP**, 3 chế độ nhãn liên kết (**`Nhãn: Gọn` / `Đủ` / `Hover`**), kéo-thả lưu tọa độ vào SQLite, thêm/ẩn liên kết thủ công, mini-chart 6h và **xuất file SVG / PNG** giữ nguyên theme.

---

### 6. Giám sát đa thiết bị chuyên sâu (Switch · Firewall · NAS · Wi-Fi AP)

#### Switch & Firewall / Gateway (với Cột Danh sách Thiết bị ghim bên phải Sidebar chính)

<p align="center">
  <img src="docs/screenshots/preview_devices.png" alt="Switch Faceplate, Optical DOM, FortiGate Accordion Tree & Docked Device Subbar" width="100%">
</p>

* **Cột Danh sách Thiết bị ghim bên phải menu chính (`252px`):** Chỉ hiển thị tên nhóm, tên tầng và `Tên / IP · Model` gọn gàng; mở nhóm mới tự thu gọn nhóm cũ (Accordion), có ô lọc nhanh và nút thu tạm `‹` khi cần xem rộng toàn màn hình.
* **Switch (Cisco Catalyst / IOS / C1200 / C1300 / CBS / SG-SX, PLANET SGS/XGS):** Faceplate mô phỏng cụm cổng **RJ45** & **SFP/SFP+** 3 trạng thái (**Xanh** đang dùng / **Vàng** mới ngắt ≤ `N` ngày / **Xám** trống), VLAN Access/Trunk/Native/Voice, cổng gộp LAG + danh sách thành viên, PoE, bảng MAC tự ghép IP ARP và lưu lịch sử thiết bị cắm gần nhất.
* **Firewall / Gateway (FortiGate):** Cây phân cấp Interface dạng Accordion từ RFC 2863 `ifStackTable` (`Physical → LAG → VLAN → VPN Tunnel`), chế độ **Sửa layout** (gán tay cha–con/loại), theo dõi CPU/RAM/Sessions/Temp/Fan/PSU và bảng ARP toàn mạng đối chiếu về đúng Switch & Port.

#### Synology NAS & UniFi Wi-Fi AP

<p align="center">
  <img src="docs/screenshots/preview_storage_wifi.png" alt="Synology NAS Bays/Volumes & UniFi AP RF/SSID" width="100%">
</p>

* **Synology NAS / Storage (`SYNOLOGY-SYSTEM/DISK/RAID-MIB`):** Giám sát nhiệt độ, quạt, nguồn PSU, Storage Pool & Volume, mô phỏng dải **khay ổ cứng vật lý**, tự xác định cổng Switch đang cắm NAS và tích hợp **cơ chế chống cảnh báo giả SMART/Reconnect** (tách bạch bộ đếm cộng dồn cũ với lỗi mới phát sinh).
* **UniFi Wi-Fi AP (`UBNT-UniFi-MIB`):** Giám sát sóng vô tuyến (**RF Health**) `2.4 / 5 / 6 GHz` (kênh, công suất Tx, **Channel Utilization Self Tx/Rx/Nhiễu**), bảng SSID/VAP, số lượng Clients, trạng thái Uplink PoE và tự phát hiện lỗi bộ đếm `unifiVapTxRetries` trên chipset MediaTek (U6-LR/U6-Lite).

---

### 7. Thống kê 1 năm, Chẩn đoán L1/L2 + Optical DOM & Báo cáo

* **Thống kê lưu lượng & Lịch sử 1 năm (`metrics.db`):** Fast Poller 60s độc lập bằng `snmpbulkwalk`, tự động rollup 4 tầng (**Raw 7d → 5m 30d → 1h 365d → 1d 365d**), biểu đồ Grafana hỗ trợ Zoom kéo chuột, **Live 5 giây**, so sánh chồng tối đa 6 cổng và xuất **CSV / SVG / PNG**.
* **Chẩn đoán L1/L2 & Quang DOM:** Tính delta tốc độ tăng (`/phút`) và tỷ lệ `%` so với tổng số gói để phát hiện chính xác lỗi CRC/FCS, Half-Duplex, tụt cáp `1G → 100M`, lệch MTU, Out Discards, VPN rớt gói và đọc công suất quang Rx/Tx/Temp/Bias (PLANET DDM, Cisco SB, Cisco IOS).
* **Trình tạo Báo cáo Quản trị & Kỹ thuật:** 11 mục báo cáo tùy biến (bật/tắt, đổi tiêu đề, sắp xếp thứ tự), nhúng trực tiếp Sơ đồ mạng, xem trước nền giấy trắng chuẩn **In / Lưu PDF** hoặc **Xuất HTML độc lập**.

---

## Kiến trúc hệ thống & Luồng dữ liệu

```mermaid
flowchart LR
    subgraph Devices["Hạ tầng Mạng & Đích đo"]
        SW["Switch<br/>Cisco / PLANET"]
        FW["Firewall<br/>FortiGate"]
        AP["Wi-Fi AP<br/>UniFi"]
        NAS["NAS Storage<br/>Synology"]
        EXT["Ping / Web / SSL<br/>ICMP · TCP · HTTPS"]
    end

    subgraph Backend["Network Manager v3.2 (Python 3 Stdlib)"]
        POLL["Main Poller (5m)<br/>pollers/*"]
        FAST["Fast Poller (60s)<br/>metrics.py"]
        PING["Ping Monitor<br/>ping_monitor.py"]
        ALRT["Alert Engine (21 Rules)<br/>alerts.py"]
        HTTP["HTTP/1.1 Server (:8091)<br/>Keep-Alive · Gzip · ETag 304"]
    end

    subgraph Storage["SQLite WAL + 14 Indexes"]
        DB1[("switch_manager.db")]
        DB2[("metrics.db")]
    end

    TG["Telegram Bot API<br/>(Custom HTML + Resolved)"]
    UI["SPA Frontend (14 Lazy JS)<br/>Compact Sidebar · Grafana Charts"]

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

## Tối ưu hiệu năng

| API / Tài nguyên | Thời gian phản hồi (Cold / Warm) | Payload sau Gzip | Cơ chế tối ưu |
| :--- | :---: | :---: | :--- |
| `/api/dashboard/data?range=24h` | ~100 ms / **4.7 ms** | ~6.4 KB | Single-pass Top GB+Peak, rollup 5m, aligned WAN downsample ≤180 điểm, TTL cache 20s |
| `/api/metrics/top?kind=port_gb` | ~39 ms / **2.2 ms** | ~0.5 KB | Secondary Index `idx_pm_ts` & `idx_pmr_bucket_ts`, ưu tiên rollup 5m cho khung ≥6h |
| `/api/topology` | ~6.8 ms / **2.2 ms** | ~1.5 KB | TTL cache 15s (tự xóa khi poll hoặc sửa sơ đồ) + Gzip |
| `/api/overview` | ~4.4 ms / **3.6 ms** | ~1.1 KB | Gom đếm cổng & ARP thành 2 truy vấn toàn cục thay vì N truy vấn |
| `/api/alerts` & `/api/ping/overview` | **~4 ms** | ~1.8 KB | 3 Secondary Index bổ sung (`idx_alert_hist_ts`, `idx_alert_states_act`, `idx_pings_ts`) |
| Static HTML / CSS / JS | **ETag 304 (0 B)** | ~4.6 KB HTML | HTTP/1.1 Keep-Alive, nén Gzip sẵn trong RAM, Lazy-load 13 module JS theo route |

---

## Cấu trúc thư mục & Bản đồ URL

```text
/opt/network-manager/
├── app.py                        # Entrypoint, HTTP/1.1 + Gzip Server, SPA & REST API Router
├── db.py                         # SQLite WAL, auto-migration, 14 secondary indexes, TTL cache
├── snmp_core.py                  # Bảng OID chuẩn/vendor, wrapper net-snmp, hàm parse
├── metrics.py                    # Fast Poller 60s, rollup/prune 1 năm, aligned WAN downsample
├── pollers/
│   ├── common.py                 # Entity discovery, Health, Optical DOM & chẩn đoán L1/L2
│   ├── switch.py                 # Switch poller (Q-BRIDGE, Cisco IOS per-VLAN, LAG, LLDP/CDP)
│   ├── gateway.py                # Firewall/Gateway poller (FortiGate, ifStack, WAN/VPN, ARP)
│   ├── unifi_ap.py               # UniFi AP poller (UBNT-UniFi-MIB Radio/VAP/SSID/Clients)
│   ├── synology_nas.py           # Synology NAS poller (Disk/RAID/Volume + chống false-positive)
│   └── scheduler.py              # Auto-discovery SNMP & lập lịch quét song song
├── features/
│   ├── dashboard.py              # Engine NOC Dashboard 13 widget
│   ├── topology.py               # Engine Sơ đồ mạng CDP/LLDP/WAN + lọc CDP xuyên
│   ├── diagnostics.py            # Tổng hợp lỗi gói tin L1/L2 & Quang DOM toàn mạng
│   ├── reports.py                # Engine Báo cáo điều hành & kỹ thuật tùy biến
│   ├── search.py                 # Tìm kiếm thông minh toàn mạng & bulk SNMP apply
│   ├── alerts.py                 # Engine Cảnh báo Telegram (Custom HTML + 7 nhóm / 21 luật)
│   ├── ping_monitor.py           # Engine Ping Monitor (ICMP / TCP / HTTP + SSL Expiry)
│   └── toolbox.py                # Engine NetOps Toolbox (6 công cụ, shell=False)
├── static/
│   ├── index.html                # Khung SPA: Compact Sidebar + Docked Device Subbar + Topbar
│   ├── css/                      # app.css, theme-v31.css
│   └── js/                       # 14 module JS (core.js + 13 module lazy-load theo trang)
├── deploy/
│   ├── install.sh                # Script cài mới / nâng cấp tự động (tự backup DB)
│   └── network-manager.service   # Systemd unit chuẩn (/opt/network-manager, cổng 8091)
└── docs/
    ├── screenshots/              # 7 ảnh minh họa giao diện v3.2 cho README
    └── Network_Manager_v3.2_Operational_Manual_FullCode.docx
```

| URL Path | Module JS tải động | Chức năng |
| :--- | :--- | :--- |
| `/` hoặc `/dashboard` | `dashboard.js` | Trang chủ NOC Dashboard 13 widget |
| `/devices/{sw\|gw\|ap\|nas}/<id>` | `switch/gateway/ap/nas.js` | Chi tiết thiết bị + cột Danh sách Thiết bị ghim bên phải sidebar |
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
* **Hệ điều hành:** Ubuntu Server 22.04 LTS hoặc 24.04 LTS (`x86_64` / `ARM64`).
* **Gói hệ thống:** `python3` (≥ 3.10), `snmp`, `curl`, `unzip`, `traceroute`, `dnsutils`.
* **Tường lửa:** Mở chiều ra `UDP/161` (SNMP), `ICMP` (Ping), `TCP/443` (Telegram API nếu bật cảnh báo); mở chiều vào `TCP/8091` cho trình duyệt quản trị.

### Cài mới hoặc Nâng cấp nhanh bằng Script tự động

```bash
# 1. Cài gói hệ thống (SNMP + công cụ cho NetOps Toolbox)
sudo apt update && sudo apt install -y python3 snmp curl unzip traceroute dnsutils

# 2. Tải mã nguồn (hoặc giải nén file .zip phát hành)
git clone https://github.com/<USERNAME>/<REPO>.git /tmp/network-manager-src
cd /tmp/network-manager-src

# 3. Chạy script triển khai tự động (tự backup DB cũ, tạo bảng mới và bật systemd)
sudo bash deploy/install.sh

# 4. Dọn thư mục tạm
rm -rf /tmp/network-manager-src
```

> **Lưu ý khi nâng cấp:** Script tự động sao lưu nguyên vẹn `switch_manager.db` và `metrics.db` vào `/opt/network-manager/backups/pre_v32_<timestamp>/` trước khi ghi đè mã nguồn. Sau khi nâng cấp, nhấn **`Ctrl + F5`** trên trình duyệt để nạp giao diện mới.

### Biến môi trường cấu hình (tùy chọn trong systemd)

| Biến môi trường | Mặc định | Mô tả |
| :--- | :--- | :--- |
| `SWM_HOST` | `0.0.0.0` | Địa chỉ lắng nghe (nên đặt `127.0.0.1` nếu chạy sau Nginx HTTPS Reverse Proxy) |
| `SWM_PORT` | `8091` | Cổng HTTP của giao diện Web |
| `SWM_DB` | `<BASE_DIR>/switch_manager.db` | Đường dẫn CSDL cấu hình, thiết bị, cảnh báo & đích Ping |
| `SWM_METRICS_DB` | `<BASE_DIR>/metrics.db` | Đường dẫn CSDL lịch sử chuỗi thời gian 1 năm & `ping_samples` |

---

## Vận hành, Sao lưu & Bảo mật

```bash
# Kiểm tra trạng thái & nhật ký dịch vụ
sudo systemctl status network-manager --no-pager
sudo journalctl -u network-manager -n 50 --no-pager

# Sao lưu nóng (Hot Backup) an toàn cho SQLite WAL
sudo sqlite3 /opt/network-manager/switch_manager.db \
  ".backup '/opt/network-manager/backups/nm_$(date +%F).db'"
```

### Khuyến nghị bảo mật
* **Tuyệt đối không commit file `*.db`, `*.db-wal`, `*.db-shm`** lên Git (đã chặn sẵn trong `.gitignore`) vì `switch_manager.db` chứa chuỗi SNMP Community / mật khẩu SNMPv3 và Telegram Bot Token.
* **Khuyên dùng Reverse Proxy HTTPS (Nginx / Caddy)** phía trước cổng `8091` nếu truy cập qua mạng doanh nghiệp mở rộng hoặc VPN.
* **Ưu tiên SNMPv3 (`authPriv` SHA/AES)** hoặc tối thiểu cấu hình **SNMP ACL** trên Switch/Firewall chỉ cho phép duy nhất IP của máy chủ Network Manager truy vấn Read-Only.
