# Changelog — Network Manager

## [v3.2] — 2026-12-31
### Tính năng mới: Cảnh báo Telegram, Ping Monitor & NetOps Toolbox
- **Menu Cảnh báo & Telegram (`/alerts`):**
  - Bố cục cột menu dọc bên trái (4 mục: *Sự cố & Nhật ký*, *Cài đặt Telegram Bot*, *Mẫu & Preview tin nhắn*, *Luật & Ngưỡng cảnh báo*), mỗi mục chỉ giữ **1 nút `Lưu cài đặt`** duy nhất ở cuối trang kèm tự cuộn mượt lên dòng thông báo thành công màu xanh.
  - Cấu hình Telegram Bot Token (ẩn mật khẩu), nhiều Chat ID / Group ID, Forum Topic (`message_thread_id`), kiểm tra `getMe` và gửi tin nhắn thử tức thì.
  - **Tùy chỉnh Mẫu tin nhắn & Live Preview:** Tách riêng mẫu *Cảnh báo* và *Khôi phục*, chèn biến nhanh (`{icon}`, `{tag}`, `{prefix}`, `{category}`, `{title}`, `{detail}`, `{time}`, `{link_line}`), hỗ trợ thẻ HTML Telegram và xem trước thời gian thực trong khung chat Telegram mô phỏng.
  - **7 nhóm / 21 luật cảnh báo con mở rộng dạng Accordion:** Bật/tắt độc lập từng lỗi nhỏ, hiển thị & tùy chỉnh phân loại mức độ (**Critical / Warning / Auto**) và ngưỡng số ngay trên từng dòng luật.
  - Chống spam toàn diện: đếm số chu kỳ lỗi liên tiếp, Cooldown nhắc lại, tự gửi **ĐÃ KHÔI PHỤC**, Khung giờ yên lặng (Quiet Hours), Chế độ Bảo trì (Mute 30p/1h/4h) và tắt tiếng riêng từng sự cố.
- **Menu Ping Monitor (`/ping`):**
  - Giám sát chủ động 3 giao thức: **ICMP** (RTT Min/Avg/Max, Jitter & Packet Loss kiểu SmokePing), **TCP Port** và **HTTP/HTTPS** (tự động đếm ngày hết hạn chứng chỉ SSL).
  - Giao diện kiểu Uptime Kuma với dải 36 thanh Heartbeat, Uptime 24h/7d, biểu đồ Grafana (`1h/6h/24h/7d`), nhập nhanh thiết bị 1-click và liên kết trực tiếp Cảnh báo Telegram.
- **Menu NetOps Toolbox (`/toolbox`):**
  - Bộ 6 công cụ tác nghiệp chạy trực tiếp từ server (`shell=False`): **Ping tức thì**, **Traceroute** (PTR + thanh độ trễ), **DNS Lookup**, **TCP Port Scanner** (4 profile nhanh + TLS/banner), **Subnet Calculator** (CIDR + chia Subnet con), và **MAC OUI Offline + SNMP Quick Get/Walk**.

### Cải tiến Giao diện & Triển khai
- **Thu gọn Menu chính (`184px` ↔ `54px`) & Cột Thiết bị ghim bên phải (`252px`):** Bỏ popup thả nổi che nội dung và bỏ số đếm trên nút `Thiết bị`; cột Danh sách Thiết bị tối giản chỉ hiển thị tên nhóm, tên tầng và `Tên / IP · Model`.
- **Accordion đồng bộ toàn ứng dụng:** Mở một mục sẽ tự động thu gọn mục trước đó ở Menu phụ Thiết bị, Danh mục Luật cảnh báo và Cây Interface Firewall.
- **Chuẩn hóa đường dẫn triển khai:** Cập nhật mặc định sang `/opt/network-manager` và `network-manager.service` trong `deploy/install.sh`.

## [v3.1] — 2026-12-31
### Giao diện & Trải nghiệm người dùng (NETworkManager + Grafana Style)
- Đổi tên sản phẩm thành **Network Manager v3.1** (giữ nguyên tương thích nâng cấp trực tiếp cho `/opt/switch_manager` và `switch-manager.service`).
- Chuyển thanh điều hướng sang **Thanh công cụ dọc bên trái (Vertical Sidebar)** có nút thu gọn icon-rail (`62px`), bộ icon SVG phẳng đồng bộ và nút **`Theme`** dạng popover (2 chế độ **Đen nhám / Sáng** + **5 màu nhấn**).
- Nâng cấp toàn bộ hệ thống biểu đồ sang phong cách **Grafana** (nền `#14171c`, lưới mảnh, gradient area, bảng màu Grafana Classic, giá trị đỉnh trên legend, tooltip căn cột thẳng hàng, xuất SVG/PNG giữ nguyên nền hiện tại).
- Thiết kế lại **Sơ đồ mạng Topology**: bộ icon vector phẳng lớn `1.38x`, nhãn thiết bị rút gọn chỉ giữ **Tên + IP**, tiêu đề phân khu gọn không hiện số lượng, chế độ `Nhãn: Gọn / Đủ / Hover` tránh chồng chéo và đồng bộ sang sơ đồ nhúng trong Báo cáo.
- Loại bỏ các dải chú thích/thông báo cồng kềnh khỏi màn hình — thay bằng biểu tượng **Info `ⓘ`** dạng bong bóng nổi (Popover); bổ sung phím tắt `Ctrl+K` tìm kiếm toàn mạng.

### Sửa lỗi & Bảo mật
- **Sửa lỗi biểu đồ WAN đứt khúc trên Dashboard (`metrics.py`):** Dùng chung một tập mốc thời gian `keep_ts` khi downsample cho tất cả các đường WAN và đường Tổng.
- **Sửa lỗi độ tương phản Dark Mode & Form Controls:** Chuyển toàn bộ màu chữ tối cố định sang biến CSS tương phản cao, đồng bộ nền tối/sáng cho toàn bộ `<input>`, `<select>`, `<textarea>` (kể cả ô lọc Interface/ARP của Firewall), khóa chiều rộng `.app-main` tránh tràn nút Topbar.
- **Bảo mật cho repo công khai:** Dọn sạch danh sách IP nội bộ mẫu khỏi `db.py` khi khởi tạo mới; đảm bảo 4 bảng hằng số Synology (`SYNO_*_MAP`) nằm đúng trong `pollers/synology_nas.py`.

## [v3.0] — 2026-12-30
### Kiến trúc Modular & URL Routing
- Tách toàn bộ backend `app.py` (6.900+ dòng) thành 17 module Python độc lập: `app.py`, `db.py`, `snmp_core.py`, `metrics.py`, `pollers/*`, `features/*`.
- Tách toàn bộ frontend `index.html` (450 KB) thành `static/index.html` (~2.7 KB), `static/css/app.css`, `static/js/core.js` và 10 file JS theo từng phân hệ, tự động lazy-load khi mở trang.
- Hỗ trợ URL Path sạch qua History API (`/`, `/devices/sw/:id`, `/devices/gw/:id`, `/devices/ap/:id`, `/devices/nas/:id`, `/topology`, `/stats`, `/diagnostics`, `/reports`, `/settings`).
- Bổ sung script triển khai nhanh `deploy/install.sh` hỗ trợ cả cài mới từ đầu lẫn nâng cấp an toàn từ v2.x.

### Tối ưu hiệu năng (Speedup 10x–500x)
- Bổ sung 11 Secondary Index cho `metrics.db` và `switch_manager.db`.
- Nâng cấp `SwitchManagerHandler` lên HTTP/1.1 Keep-Alive, nén Gzip tự động, tắt reverse-DNS lookup, cache file tĩnh kèm `ETag` / `304 Not Modified`.
- Thêm TTL cache trên RAM, gộp `Top GB` + `Top Peak` thành 1 lượt, dùng rollup 5m cho khung ≥6h, downsample điểm WAN trên Dashboard (≤180 điểm), cache 60s cho `COUNT(*)` của `metrics.db`.
- Frontend cập nhật Sparkline trực tiếp vào `.spark-slot` (không vẽ lại 2 lần); đổi Top N trong tab Thống kê chỉ gọi lại `/api/metrics/top`.

## [v2.17] — 2026-12-30
- Ra mắt trang NOC Dashboard tùy biến 13 widget làm trang chủ mặc định, lưu nhiều Preset vào SQLite (`dashboard_layouts`).

## [v2.16] — 2026-12-30
- Bổ sung giám sát Synology NAS / Storage (`SYNOLOGY-SYSTEM/DISK/RAID-MIB`) kèm cơ chế chống cảnh báo giả `Reconnect` (`diskRetry`) và lịch sử biến động ổ đĩa.

## [v2.15] — 2026-12-28
### Tính năng mới — Giám sát Wi-Fi AP (UniFi SNMP) & Menu Thiết bị thu gọn
- **Hỗ trợ UniFi Wi-Fi AP (`role = ap`, `snmp_type = unifi`):**
  - Tự động nhận diện UniFi AP trong quá trình dò SNMP (`discover_device`) thông qua `UBNT-UniFi-MIB` (`.1.3.6.1.4.1.41112.1.6.*`) và `FROGFOOT-RESOURCES-MIB`.
  - Đọc đầy đủ bảng **Radio RF Health** (`unifiRadioTable`: băng tần, kênh, Tx Power, tải kênh `CU%`, `Self Tx`, `Self Rx`, `Other BSS`) và bảng **SSID / VAP** (`unifiVapTable`: ESSID, BSSID, interface, số clients, lưu lượng Rx/Tx, lỗi/drop, CCQ).
  - Tự động tương thích cả firmware 22/23 cột (có `unifiVapExtChannel` ở `.5`, xác thực trên U6-LR) lẫn biến thể rút gọn 21 cột.
  - Đọc CPU / Load Avg (1m/5m/15m) và RAM qua `UCD-SNMP-MIB`, `FROGFOOT-RESOURCES-MIB` và fallback `HOST-RESOURCES-MIB`.
  - Truy vết tự động **Switch & cổng cắm Uplink** của từng AP (ưu tiên LLDP/CDP, fallback bảng MAC/ARP) kèm nút nhảy trực tiếp tới cổng Switch.
  - Tích hợp thu thập lịch sử số Clients / CPU / RAM của AP vào `metrics.db` (Fast Poller 60s) và hỗ trợ tìm kiếm AP/SSID qua Global Search.
- **Tối ưu giao diện Menu Thiết bị & Danh sách SSID/VAP:**
  - Chuyển danh mục trong dropdown **Thiết bị** sang dạng thu gọn mở rộng được (**Switch**, **Wi-Fi AP**, **Firewall / Gateway**); thêm bộ lọc vai trò trên trang **Cài đặt** và nút `+ Thêm Wi-Fi AP`.
  - Tách riêng mục **Danh sách SSID / VAP đang phát** thành các khối độc lập theo băng tần (**5 GHz**, **2.4 GHz**, hỗ trợ sẵn **6 GHz**), tổng hợp sẵn kênh và tổng client trên tiêu đề từng băng tần.
  - Rút gọn cột `Băng tần / Kênh` thành cột **`Kênh`** (`Ch 36`, `Ch 149`, `Ch 6`).
  - Gắn nhãn **`Hệ thống UniFi`** kèm tooltip giải thích cho các SSID ẩn `element-*`.

### Sửa lỗi (Bug Fixes)
- Sửa lệch cột `UBNT-UniFi-MIB` trên U6-LR: tách chuẩn `.20 = unifiVapTxRetries`, `.21 = unifiVapTxPower (dBm)`, `.22 = unifiVapUp`, `.23 = unifiVapUsage` — khắc phục triệt để lỗi hiển thị thừa số `1` cạnh tên SSID và lỗi đọc nhầm Tx Power (6/17 dBm) sang Tx Retries.
- Bổ sung cơ chế **tự động phát hiện dữ liệu rác ở `unifiVapTxRetries (.20)`** trên firmware UniFi chipset MediaTek (trả địa chỉ con trỏ cố định như `301657056` / `301648992` kể cả trên VAP có `0 packets`), tự động ẩn thành `—` kèm ghi chú thay vì báo đỏ sai `39.9%–100%`.
- Với các dòng AP không bị lỗi firmware (trả counter retry hợp lệ), bổ sung tính `% Tx Retries` theo **delta giữa 2 lượt quét** cho sát số liệu trên UniFi Controller.

---

## [v2.14] — Báo cáo Tổng quan nâng cao & Nhúng Mô hình mạng
- Bổ sung nhúng trực tiếp **Sơ đồ Topology SVG** (chế độ *Gọn* / *Đầy đủ*, tùy chọn hiện/ẩn WAN) vào báo cáo.
- Bổ sung phân tích **WAN giờ hành chính (`08:00–17:30`, T2–T6)**, thời điểm đạt đỉnh và số lần rớt mạng.
- Bổ sung mục **Hầm VPN Site-to-Site**, **Phát hiện thiết bị vừa Reboot**, tách **Top Uplink (% bão hòa)** riêng với **Top cổng đầu cuối**, cảnh báo **Switch đầy cổng ≥ 80%** và mục **Kiểm kê tài sản (Inventory)**.
- Hỗ trợ 2 mẫu mặc định (*Báo cáo Quản trị Lãnh đạo* & *Báo cáo Kỹ thuật*), cho phép lưu/xóa mẫu và xuất **In PDF / HTML Offline / CSV**.

## [v2.13] — Chẩn đoán Layer 1/2 & Giám sát Công suất quang (Optical DOM)
- Bổ sung tab **Chẩn đoán** đọc bộ đếm lỗi `IF-MIB` & `EtherLike-MIB` (FCS/CRC, Alignment, Late Collisions, FrameTooLongs, In/Out Discards) và tính tỷ lệ lỗi `%` theo delta gói tin.
- Đọc Optical DOM (Tx/Rx dBm, Temp, Bias, Voltage) cho PLANET DDM, Cisco C1200/C1300/CBS và Cisco IOS, kèm gợi ý xử lý sự cố tự động.

## [v2.12] — Nâng cấp tab Thống kê
- Hỗ trợ chỉnh sửa danh sách đường WAN (ẩn cổng test / đổi tên, đồng bộ với Sơ đồ mạng), kéo-để-phóng sâu (drag-to-zoom) trên biểu đồ WAN & Compare, và bộ lọc thiết bị/tìm kiếm cổng nhanh cho Compare Overlay.

## [v2.11] — Fast Metrics Poller & Biểu đồ Pure SVG (`metrics.db`)
- Tách riêng CSDL chuỗi thời gian `metrics.db` (Fast Poller 60s dùng `snmpbulkwalk`, rollup 5m/1h/1d, tự dọn xoay vòng 1 năm).
- Thêm biểu đồ tương tác Pure SVG 100% offline, sparkline CPU/RAM/Sessions, chế độ **Live 5 giây** và xuất CSV/SVG/PNG.

## [v2.9] — Sơ đồ mạng Topology tương tác
- Dựng sơ đồ mạng tự động từ LLDP/CDP/WAN Cloud, tự lọc liên kết CDP đi xuyên switch trung gian, lưu vị trí kéo thả và hỗ trợ thêm link thủ công.

## [v2.7] — Cây Interface FortiGate & Tự động hóa SNMP
- Giao diện cây phân cấp Interface → VLAN / Tunnel trên FortiGate kèm chế độ *Sửa layout*, lưu override vào SQLite.