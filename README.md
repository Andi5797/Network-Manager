# Network Manager v3.1 — Enterprise Network Infrastructure Monitor

Hệ thống giám sát hạ tầng mạng nội bộ tự lưu trữ (self-hosted, 100% offline, không cần thư viện Python bên thứ ba hay Node.js/npm build) dành cho Ubuntu Server, sử dụng **Python 3 + SQLite (WAL) + Net-SNMP (`snmpget`/`snmpwalk`/`snmpbulkwalk`)**.

## Điểm nổi bật ở phiên bản v3.1

1. **Giao diện Network Manager mới (phong cách NETworkManager & Grafana):**
   - **Thanh công cụ dọc bên trái (Vertical Sidebar)** có nút thu gọn thành icon-rail `62px`, bộ icon vector SVG phẳng đồng bộ và danh sách Thiết bị mở trượt sang phải.
   - **Chế độ Đen nhám (Matte Dark) & Sáng (Light)** kèm **5 màu nhấn (Accent Colors)** gọn trong nút `Theme` dạng popover ở đáy sidebar và nút đổi nhanh trên Topbar.
   - **Biểu đồ phong cách Grafana:** Nền tối đồng bộ `#14171c`, lưới mảnh liền nét, bảng màu Grafana Classic nổi bật, đổ bóng chuyển sắc mượt (vertical gradient), thống kê giá trị đỉnh ngay trên legend và tooltip căn cột thẳng hàng.
   - **Sơ đồ mạng Topology thiết kế lại:** Bộ icon phần cứng vector phẳng phóng lớn (`1.38x`), thẻ nhãn gọn chỉ giữ **Tên + IP**, tiêu đề phân khu gọn không kèm số đếm, chế độ nhãn thông minh (`Nhãn: Gọn` / `Đủ` / `Hover`) tránh chồng lấp.
   - **Tối giản thông báo trên màn hình:** Bỏ các dải chú thích/banner cồng kềnh, thay bằng biểu tượng **`ⓘ`** dạng bong bóng nổi (Info Popover) và phím tắt `Ctrl+K` tìm kiếm toàn mạng.
2. **Kiến trúc Modular & Hiệu năng cao:**
   - 17 module Python backend (`app.py`, `db.py`, `snmp_core.py`, `metrics.py`, `pollers/*`, `features/*`) + 11 module JS lazy-load theo URL Path.
   - 11 Secondary Index trên SQLite, HTTP/1.1 Keep-Alive + Gzip + ETag 304, TTL Cache, đồng bộ mốc thời gian khi downsample biểu đồ WAN trên Dashboard (không còn đứt khúc).
   - Giám sát đầy đủ: **Switch** (Cisco Catalyst/C1200/C1300, PLANET SGS/XGS), **Firewall FortiGate**, **UniFi Wi-Fi AP**, **Synology NAS / Storage** (đã tích hợp bản vá hằng số `SYNO_*_MAP`).

## Triển khai nhanh (Cài mới hoặc Nâng cấp an toàn từ v2.x / v3.0)

```bash
rm -rf /tmp/network_manager_v31
unzip network_manager_v3.1_github.zip -d /tmp/network_manager_v31
cd /tmp/network_manager_v31
sudo bash deploy/install.sh
```

Script tự động sao lưu `switch_manager.db` và `metrics.db` cũ vào `/opt/switch_manager/backups/pre_v31_<timestamp>/` trước khi cập nhật, giữ nguyên 100% danh sách thiết bị và dữ liệu lịch sử. Sau khi chạy xong, nhấn `Ctrl+F5` trên trình duyệt.
