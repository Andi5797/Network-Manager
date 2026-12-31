# Network Manager v3.1 — Enterprise Network Infrastructure Monitor

> Hệ thống giám sát hạ tầng mạng nội bộ **tự lưu trữ (self-hosted), 100% offline, không cần thư viện Python bên thứ ba hay Node.js/npm build** dành cho Ubuntu Server — xây dựng trên **Python 3 Standard Library + SQLite (WAL) + Net-SNMP**.

![Version](https://img.shields.io/badge/version-3.1-3b82f6?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.10%2B%20(Stdlib%20Only)-3776ab?style=flat-square&logo=python&logoColor=white)
![Database](https://img.shields.io/badge/SQLite-WAL%20%2B%2011%20Indexes-0f766e?style=flat-square&logo=sqlite&logoColor=white)
![Protocol](https://img.shields.io/badge/Protocol-SNMPv2c%20%2F%20SNMPv3-16a34a?style=flat-square)
![Platform](https://img.shields.io/badge/Ubuntu-22.04%20%2F%2024.04%20LTS-e95420?style=flat-square&logo=ubuntu&logoColor=white)
![Offline](https://img.shields.io/badge/Deploy-100%25%20Offline-475569?style=flat-square)

---

## Mục lục

- [Điểm nổi bật](#điểm-nổi-bật)
- [Toàn bộ tính năng chính](#toàn-bộ-tính-năng-chính)
  - [1. NOC Dashboard tùy biến (13 Widget)](#1-noc-dashboard-tùy-biến-13-widget)
  - [2. Sơ đồ mạng tự động (Network Topology)](#2-sơ-đồ-mạng-tự-động-network-topology)
  - [3. Giám sát đa thiết bị chuyên sâu](#3-giám-sát-đa-thiết-bị-chuyên-sâu)
  - [4. Thống kê lưu lượng & Lịch sử 1 năm (Grafana Style)](#4-thống-kê-lưu-lượng--lịch-sử-1-năm-grafana-style)
  - [5. Chẩn đoán tầng vật lý L1/L2 & Công suất quang (Optical DOM)](#5-chẩn-đoán-tầng-vật-lý-l1l2--công-suất-quang-optical-dom)
  - [6. Trình tạo Báo cáo Quản trị & Kỹ thuật](#6-trình-tạo-báo-cáo-quản-trị--kỹ-thuật)
  - [7. Tìm kiếm toàn mạng & Giao diện v3.1](#7-tìm-kiếm-toàn-mạng--giao-diện-v31)
- [Kiến trúc hệ thống & Luồng dữ liệu](#kiến-trúc-hệ-thống--luồng-dữ-liệu)
- [Tối ưu hiệu năng](#tối-ưu-hiệu-năng)
- [Cấu trúc thư mục & Bản đồ URL](#cấu-trúc-thư-mục--bản-đồ-url)
- [Hướng dẫn Cài đặt & Nâng cấp](#hướng-dẫn-cài-đặt--nâng-cấp)
- [Vận hành, Sao lưu & Bảo mật](#vận-hành-sao-lưu--bảo-mật)

---

## Điểm nổi bật

* **Không phụ thuộc thư viện ngoài:** Chỉ cần `python3` và gói `snmp` có sẵn trên Ubuntu — không `pip install`, không `virtualenv`, không `npm/webpack`, không cần kết nối Internet khi vận hành.
* **Tự động nhận diện thiết bị qua SNMP (Auto-Discovery):** Chỉ cần nhập IP và thông tin SNMPv2c/v3 — hệ thống tự nhận diện loại thiết bị (**Switch**, **Firewall/Gateway**, **UniFi Wi-Fi AP**, **Synology NAS**), model, serial, firmware và cấu hình số cổng RJ45/SFP.
* **Giao diện chuyên nghiệp:** Thanh công cụ dọc thu gọn được (`228px` ↔ `62px`), 2 chế độ nền **Đen nhám / Sáng**, **5 màu nhấn**, biểu đồ và bong bóng chú thích **`ⓘ` Info Popover** gọn gàng.
* **Siêu nhẹ & phản hồi tính bằng mili-giây:** Kiến trúc modular (17 module Python + 11 module JS lazy-load), SQLite WAL với 11 Secondary Index, HTTP/1.1 Keep-Alive + Gzip + ETag 304 và TTL Cache trên RAM.

---

## Toàn bộ tính năng chính

### 1. NOC Dashboard tùy biến (13 Widget)

Xây dựng trang giám sát trung tâm theo đúng nhu cầu vận hành với lưới 12 cột kéo-thả, tùy chỉnh độ rộng (`4 / 6 / 8 / 12`), lưu nhiều bố cục Preset (mặc định có sẵn **NOC Tổng quan** và **WAN, Firewall & Quang**) và tự động làm mới định kỳ:

| Nhóm | Danh sách Widget hỗ trợ |
| :--- | :--- |
| **Tổng quan & Cảnh báo** | **Thẻ KPI Tổng quan** (chọn hiển thị thiết bị, cổng, WAN, Wi-Fi, NAS, VPN, ARP, cảnh báo) · **Trung tâm Cảnh báo & Sự cố** (lọc theo mức độ, bấm nhảy thẳng tới cổng lỗi) |
| **Lưu lượng & Băng thông** | **Biểu đồ Lưu lượng WAN / Internet** (tùy chọn chế độ Mirror & bảng chi tiết từng ISP) · **Top Cổng lưu lượng cao** (theo GB hoặc Peak bps, tùy chọn ẩn Uplink) · **Biểu đồ Cổng ghim** (ghim tối đa nhiều cổng bất kỳ lên Dashboard) |
| **Thiết bị & Hạ tầng** | **Tình trạng Thiết bị** (CPU / RAM / Temp / Uptime + Sparkline 24h, lọc theo vai trò/tầng) · **Tổng quan Wi-Fi (UniFi AP)** · **Lưu trữ NAS / Storage (Synology)** · **Quy hoạch Cổng theo Tầng / Switch** · **Trạng thái Hầm VPN (Site-to-Site)** · **Công suất Quang SFP / DOM** |
| **Vận hành** | **Trạng thái Hệ thống & Quét SNMP** (chu kỳ 5p, Fast Poll 60s, dung lượng `metrics.db`) · **Ghi chú / Checklist Vận hành** |

---

### 2. Sơ đồ mạng tự động (Network Topology)

* **Tự động dựng đồ thị Pure SVG** từ dữ liệu **LLDP, CDP, bảng cổng WAN** và phân nhóm trực quan theo từng tầng / phòng Server / khối WAN-ISP.
* **Bộ lọc thông minh CDP đi xuyên switch trung gian:** Tự động loại bỏ liên kết ảo khi switch non-Cisco (như PLANET) cho gói multicast CDP đi xuyên qua làm 2 switch Cisco hai đầu nhìn nhầm nhau.
* **Thiết kế trực quan v3.1:** Bộ icon phần cứng vector phẳng lớn (`1.38x`), nhãn thiết bị gọn chỉ giữ **Tên + IP**, trạng thái qua chấm LED trên icon và 3 chế độ hiển thị nhãn liên kết **`Nhãn: Gọn` → `Nhãn: Đủ` → `Nhãn: Hover`** tránh rối mắt khi có nhiều AP/NAS.
* **Tương tác & Chỉnh sửa linh hoạt:** Kéo-thả sắp xếp vị trí thiết bị (tự lưu tọa độ vào SQLite), chế độ **Tự xếp** theo tầng/cấp độ, thêm/ẩn liên kết thủ công (kèm đo bps thực tế), đổi tên WAN Cloud, bảng Inspector bên phải kèm mini-chart 6h, và **xuất file SVG / PNG** giữ nguyên theme hiện tại.

---

### 3. Giám sát đa thiết bị chuyên sâu

#### Switch & Firewall / Gateway

* **Switch (Cisco Catalyst / IOS / C1200 / C1300 / CBS / SG-SX, PLANET SGS/XGS và switch chuẩn Q-BRIDGE-MIB):**
  * Vẽ **mặt trước thiết bị (Faceplate)** mô phỏng thực tế cụm cổng **Đồng RJ45** & **Quang SFP/SFP+** với 3 trạng thái: **Xanh** (đang dùng), **Vàng** (mới ngắt trong vòng `N` ngày), **Xám** (chưa sử dụng).
  * Thu thập đầy đủ cấu hình **Access / Trunk / Native VLAN / Voice VLAN** (hỗ trợ cả `Q-BRIDGE-MIB` lẫn `Cisco per-VLAN VTP`), **cổng gộp LAG / Port-Channel** kèm danh sách cổng thành viên (`ifStack` + `LACP`), trạng thái **PoE**, bảng **MAC** tự ghép **IP từ ARP của Firewall**, lưu lại lịch sử thiết bị từng cắm gần nhất khi cổng tắt.
* **Firewall / Gateway (FortiGate & router chuẩn IF-MIB):**
  * Hiển thị **cây phân cấp Interface** từ RFC 2863 `ifStackTable` (`Physical → LAG → VLAN/Sub-If → VPN Tunnel`), hỗ trợ lọc nhanh và chế độ **Sửa layout** (gán tay loại VLAN/Tunnel hoặc interface cha, lưu cố định trong SQLite).
  * Theo dõi **CPU, RAM, Active Sessions, cảm biến phần cứng (Temp / Fan / PSU)**, băng thông In/Out từng WAN/VPN và **bảng ARP toàn mạng** đối chiếu ngược về đúng Switch & Port.

#### Synology NAS & UniFi Wi-Fi AP

* **Synology NAS / Storage (`SYNOLOGY-SYSTEM/DISK/RAID-MIB`):**
  * Giám sát nhiệt độ hệ thống, quạt System/CPU, nguồn PSU, danh sách **Storage Pool & Volume** (cảnh báo vàng ≥80%, đỏ ≥90% hoặc RAID Degraded/Crashed) và mô phỏng dải **khay ổ cứng vật lý (Bays)**.
  * **Cơ chế chống cảnh báo giả cho ổ cứng:** Theo dõi biến động tăng mới (delta) cho các bộ đếm cộng dồn (`Reconnect`, `Bad Sector`, `ID Fail`) kèm nhật ký sự kiện — phân biệt rõ chỉ số cũ đứng yên trong ngưỡng an toàn với lỗi mới phát sinh.
  * Tự động xác định cổng Switch mà NAS đang cắm (qua LLDP/CDP hoặc MAC/ARP) để nhảy nhanh sang cổng Switch tương ứng.
* **UniFi Wi-Fi AP (`UBNT-UniFi-MIB` + `UCD/FROGFOOT-MIB`):**
  * Theo dõi sức khỏe sóng vô tuyến (**RF Health**) theo từng băng tần `2.4 / 5 / 6 GHz`: kênh phát, công suất Tx, **Channel Utilization (Self Tx / Rx / Nhiễu đồng kênh Other BSS)**.
  * Thống kê danh sách **SSID / VAP**, số lượng **Clients** theo từng băng tần, trạng thái cổng Uplink Ethernet/PoE (cảnh báo khi tụt 100M hoặc AP bị Isolated), và tự phát hiện lỗi bộ đếm `unifiVapTxRetries` trên firmware chipset MediaTek (U6-LR/U6-Lite) để tránh hiển thị số rác.

---

### 4. Thống kê lưu lượng & Lịch sử 1 năm

* **Fast Poller 60 giây độc lập:** Chạy song song bằng `snmpbulkwalk`, ghi chuỗi thời gian vào file `metrics.db` riêng biệt (chế độ WAL + `WITHOUT ROWID`) để không ảnh hưởng luồng quét chính.
* **Biểu đồ Pure SVG:** Nền tối `#14171c` liền khối (tự chuyển nền trắng ở chế độ Light), lưới mảnh, đồ thị chuyển sắc dọc mượt, hiển thị giá trị đỉnh ngay trên legend, tooltip căn cột thẳng hàng, thanh trạng thái Up/Down dưới trục X, kéo chuột để **Zoom** sâu và xuất **CSV / SVG / PNG**.
* **Phân tích đa chiều:**
  * **Tổng hợp WAN / Internet:** Gộp băng thông đa đường truyền (Avg / P95 / Peak / Tổng GB), hỗ trợ bật/tắt cổng khỏi tổng hợp WAN (đồng bộ với Sơ đồ mạng).
  * **Top N toàn mạng:** Xếp hạng theo Tổng lưu lượng (GB), Peak bps, CPU (%) và RAM (%).
  * **So sánh đa cổng (Compare Overlay):** Chồng tối đa 6 cổng bất kỳ lên cùng một biểu đồ để đối chiếu tải.
  * **Chế độ Live 5 giây:** Đọc trực tiếp counter SNMP 64-bit mỗi 5 giây trên giao diện mà không làm phình cơ sở dữ liệu.

---

### 5. Chẩn đoán tầng vật lý L1/L2 & Công suất quang (Optical DOM)

* **Phân tích lỗi gói tin L1/L2 (IF-MIB & EtherLike-MIB):** Tính delta tốc độ tăng (`/phút`) và tỷ lệ `%` so với tổng số gói qua cổng để lọc nhiễu, phát hiện chính xác: **lỗi CRC/FCS**, **Alignment**, **Late Collisions / Half-Duplex**, **lệch MTU / Jumbo Frame**, **tụt tốc độ cáp đồng `1G → 100M`**, **nghẽn bộ đệm In/Out Discards**, và **rớt gói / Down hầm VPN IPsec**.
* **Giám sát công suất quang SFP / SFP+ (Optical DOM / SFF-8472):** Đọc **Rx (dBm), Tx (dBm), Nhiệt độ, Điện áp, Dòng Bias laser** (hỗ trợ PLANET DDM, Cisco Small Business `CISCOSB-PHY-MIB` và Cisco IOS `ENTITY-SENSOR-MIB`), ưu tiên ngưỡng EEPROM riêng của từng module và đưa ra gợi ý xử lý cụ thể (suy hao, mất quang LOS, chói quang Overload, lão hóa laser).

---

### 6. Trình tạo Báo cáo Quản trị & Kỹ thuật

* Hỗ trợ tùy biến **11 mục báo cáo** (bật/tắt, đổi tiêu đề, sắp xếp thứ tự, thêm mục nhận xét tùy chỉnh) và lưu nhiều mẫu (**Báo cáo Quản trị gửi Lãnh đạo** & **Báo cáo Kỹ thuật Vận hành**).
* Tích hợp sẵn phân tích chuyên sâu: **Executive KPI**, **nhúng trực tiếp Sơ đồ mạng**, **hiệu năng WAN giờ hành chính**, **trạng thái VPN chi nhánh**, **phát hiện thiết bị Reboot trong kỳ**, **Top Uplink bão hòa (%) & Top Access**, **quy hoạch cổng trống theo tầng**, **chẩn đoán L1/L2**, **Optical DOM** và **Kiểm kê tài sản (Inventory)**.
* Bản xem trước luôn giữ định dạng **giấy trắng chuyên nghiệp** kể cả khi đang bật Dark Mode; hỗ trợ **In / Lưu PDF** trực tiếp hoặc **Xuất file HTML độc lập**.

---

### 7. Tìm kiếm toàn mạng & Giao diện v3.1

* **Tìm kiếm tức thì (`Ctrl + K`):** Gõ bất kỳ **IP, địa chỉ MAC, Hostname, Description cổng, tên AP hoặc NAS** để tra cứu trên toàn mạng và nhảy thẳng tới đúng Switch, tự cuộn và nhấp nháy đúng cổng đang cắm trên mặt trước thiết bị.
* **Tối ưu trải nghiệm người dùng:** Thanh công cụ dọc thu gọn được, nút **`Theme`** dạng popover ở đáy sidebar (**Đen nhám / Sáng + 5 màu nhấn**), phím tắt `Esc` đóng nhanh mọi hộp thoại, và hệ thống **`ⓘ` Info Popover** thay cho các thanh ghi chú dài chiếm diện tích màn hình.

---

## Tối ưu hiệu năng

Phiên bản v3.1 duy trì toàn bộ cơ chế tăng tốc của kiến trúc v3.0 và bổ sung **đồng bộ mốc thời gian (`keep_ts`)** khi giảm mật độ điểm WAN trên Dashboard:

| API / Tài nguyên | Thời gian phản hồi (Cold / Warm) | Payload sau Gzip | Cơ chế tối ưu |
| :--- | :---: | :---: | :--- |
| `/api/dashboard/data?range=24h` | ~100 ms / **4.7 ms** | ~6.4 KB | Single-pass Top GB+Peak, rollup 5m, aligned WAN downsample ≤180 điểm, TTL cache 20s |
| `/api/metrics/top?kind=port_gb` | ~39 ms / **2.2 ms** | ~0.5 KB | Secondary Index `idx_pm_ts` & `idx_pmr_bucket_ts`, ưu tiên rollup 5m cho khung ≥6h |
| `/api/topology` | ~6.8 ms / **2.2 ms** | ~1.5 KB | TTL cache 15s (tự xóa khi poll hoặc sửa sơ đồ) + Gzip |
| `/api/overview` | ~4.4 ms / **3.6 ms** | ~1.1 KB | Gom đếm cổng & ARP thành 2 query toàn cục thay vì N query |
| `/api/settings` | ~3.8 ms / **3.9 ms** | ~1.2 KB | Cache 60s cho 4 truy vấn `SELECT COUNT(*)` của `metrics.db` |
| Static HTML / CSS / JS | **ETag 304 (0 B)** | ~4.6 KB HTML | HTTP/1.1 Keep-Alive, nén Gzip sẵn trong RAM, Lazy-load JS theo trang |

---

## Cấu trúc thư mục & Bản đồ URL

```text
network-manager/
├── app.py                        # Entrypoint, HTTP/1.1 + Gzip Server, SPA & REST API Router
├── db.py                         # SQLite WAL, auto-migration, 11 secondary indexes, TTL cache
├── snmp_core.py                  # Bảng OID chuẩn/vendor, wrapper net-snmp, hàm parse
├── metrics.py                    # Fast Poller 60s, multi-tier rollup/prune 1 năm, Top/WAN/Sparklines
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
│   └── search.py                 # Tìm kiếm thông minh toàn mạng & bulk SNMP apply
├── static/
│   ├── index.html                # Khung SPA Vertical Sidebar, Theme Popover & Info Popover
│   ├── css/
│   │   ├── app.css               # Stylesheet lõi (bảng, faceplate chassis, báo cáo)
│   │   └── theme-v31.css         # Hệ thống Dark/Light, 5 Accent, Grafana Charts & Topology
│   └── js/                       # 11 module JS (core.js + 10 module lazy-load theo trang)
├── deploy/
│   ├── install.sh                # Script cài mới / nâng cấp tự động (tự backup DB)
│   └── switch-manager.service    # Systemd unit mẫu
└── docs/
    ├── screenshots/              # Ảnh minh họa giao diện cho README
    └── Network_Manager_v3.1_Operational_Manual_FullCode.docx
```

| URL Path | Module JS tải động | Chức năng |
| :--- | :--- | :--- |
| `/` hoặc `/dashboard` | `dashboard.js` | Trang chủ NOC Dashboard 13 widget |
| `/devices/sw/<id>` | `switch.js` | Chi tiết Switch (mặt trước RJ45/SFP, VLAN, MAC, DOM) |
| `/devices/gw/<id>` | `gateway.js` | Chi tiết Firewall / Gateway (cây interface, WAN/VPN, ARP) |
| `/devices/ap/<id>` | `ap.js` | Chi tiết UniFi Wi-Fi AP (Radio RF, SSID, Clients, Uplink) |
| `/devices/nas/<id>` | `nas.js` | Chi tiết Synology NAS (khay đĩa, RAID/Volume, sự kiện ổ) |
| `/topology` | `topology.js` | Sơ đồ mạng Pure SVG tương tác |
| `/stats` | `stats.js` | Thống kê WAN, Top N & So sánh đa cổng |
| `/diagnostics` | `diagnostics.js` | Chẩn đoán L1/L2 & Công suất quang DOM toàn mạng |
| `/reports` | `reports.js` + `topology.js` | Trình tạo Báo cáo & In PDF / Xuất HTML |
| `/settings` | `settings.js` | Cấu hình SNMP, CRUD thiết bị & bảo trì `metrics.db` |

---

## Hướng dẫn Cài đặt & Nâng cấp

### Yêu cầu hệ thống
* **Hệ điều hành:** Ubuntu Server 22.04 LTS hoặc 24.04 LTS (`x86_64` / `ARM64`).
* **Gói hệ thống:** `python3` (≥ 3.10), `snmp` (`snmpget`, `snmpwalk`, `snmpbulkwalk`), `curl`, `unzip`.
* **Tường lửa:** Mở chiều ra `UDP/161` tới các thiết bị mạng; mở chiều vào `TCP/8091` (hoặc cổng tùy chỉnh) cho trình duyệt quản trị.

### Cài đặt nhanh bằng Script tự động

```bash
# 1. Tải mã nguồn về thư mục tạm
git clone https://github.com/Andi5797/Network-Manager.git /tmp/network-manager-src
cd /tmp/network-manager-src

# 2. Chạy script triển khai (tự cài gói snmp nếu thiếu, backup DB cũ, đánh index và bật systemd)
sudo bash deploy/install.sh --dir /opt/network-manager --port 8091

# 3. Dọn thư mục tạm
rm -rf /tmp/network-manager-src
```

> **Lưu ý khi nâng cấp từ bản cũ (`/opt/switch_manager`):** Script tự động dừng dịch vụ cũ, sao lưu nguyên vẹn `switch_manager.db` và `metrics.db` vào thư mục `backups/` trước khi ghi đè mã nguồn. Sau khi nâng cấp, nhấn **`Ctrl + F5`** trên trình duyệt để nạp CSS/JS mới.

### Biến môi trường cấu hình (tùy chọn trong systemd)

| Biến môi trường | Mặc định | Mô tả |
| :--- | :--- | :--- |
| `SWM_HOST` | `0.0.0.0` | Địa chỉ lắng nghe (nên đặt `127.0.0.1` nếu chạy sau Nginx HTTPS Reverse Proxy) |
| `SWM_PORT` | `8091` | Cổng HTTP của giao diện Web |
| `SWM_DB` | `<BASE_DIR>/switch_manager.db` | Đường dẫn file CSDL cấu hình & thiết bị |
| `SWM_METRICS_DB` | `<BASE_DIR>/metrics.db` | Đường dẫn file CSDL lịch sử chuỗi thời gian 1 năm |

---

## Vận hành, Sao lưu & Bảo mật

```bash
# Kiểm tra trạng thái & nhật ký dịch vụ
sudo systemctl status network-manager --no-pager
sudo journalctl -u network-manager -n 50 --no-pager

# Sao lưu nóng (Hot Backup) an toàn cho SQLite WAL
sudo sqlite3 /opt/network-manager/switch_manager.db \
  ".backup '/opt/network-manager/backups/nm_$(date +%F).db'"

# Kiểm tra danh sách Index trên metrics.db (cần sudo do chế độ WAL)
sudo sqlite3 /opt/network-manager/metrics.db \
  "SELECT name, tbl_name FROM sqlite_master WHERE type='index';"
```

### Khuyến nghị bảo mật
* **Tuyệt đối không commit file `*.db`, `*.db-wal`, `*.db-shm`** lên Git (đã được chặn sẵn trong `.gitignore`) vì `switch_manager.db` chứa chuỗi SNMP Community / mật khẩu SNMPv3 của thiết bị.
* **Khuyên dùng Reverse Proxy HTTPS (Nginx / Caddy)** phía trước cổng `8091` nếu truy cập qua mạng doanh nghiệp mở rộng hoặc VPN.
* **Ưu tiên SNMPv3 (`authPriv` SHA/AES)** hoặc tối thiểu cấu hình **SNMP ACL** trên Switch/Firewall chỉ cho phép duy nhất IP của máy chủ Network Manager truy vấn Read-Only.
````[cite: 14, 15]
