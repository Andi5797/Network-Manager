/* Network Manager v3.1 — Dashboard Module (Route: /) */
/* ==================== CUSTOMIZABLE NOC DASHBOARD ENGINE (v2.17) ==================== */
let dashState = {
  layouts: [],
  activeLayoutId: 0,
  activeLayoutName: "NOC Tổng quan",
  isDefault: true,
  cfg: null,
  data: null,
  editMode: false,
  dragId: null,
  allPortsCache: null,
};
let dashAutoTimer = null;

const DASH_WIDGET_CATALOG = [
  { type: "kpi_strip", name: "Thẻ KPI Tổng quan", cat: "Tổng quan", defSpan: 12, allowMulti: false,
    desc: "Hiển thị các thẻ chỉ số lớn (Thiết bị Online, Cổng mạng, WAN bps, Wi-Fi Clients, NAS, VPN, Cảnh báo, ARP) — chọn ẩn/hiện từng thẻ.",
    defOpts: { metrics: ["devices", "ports", "wan_bw", "wifi_clients", "nas_storage", "alerts"] } },
  { type: "alert_feed", name: "Trung tâm Cảnh báo & Sự cố", cat: "Giám sát", defSpan: 4, allowMulti: false,
    desc: "Tập hợp mọi cảnh báo: thiết bị offline, VPN down, lỗi L1/L2, quang DOM suy hao, ổ cứng/RAID NAS, AP 100M, Switch sắp đầy.",
    defOpts: { severity: "all", limit: 12 } },
  { type: "wan_chart", name: "Biểu đồ Lưu lượng WAN / Internet", cat: "Lưu lượng", defSpan: 8, allowMulti: false,
    desc: "Biểu đồ SVG tương tác tổng hợp Download/Upload toàn bộ đường WAN kèm bảng tóm tắt từng line ISP.",
    defOpts: { show_table: true, show_upload: true, mirror: false } },
  { type: "device_health", name: "Tình trạng Thiết bị (CPU / RAM / Temp)", cat: "Thiết bị", defSpan: 6, allowMulti: true,
    desc: "Bảng sức khỏe Switch / Firewall / AP / NAS kèm sparkline 24h — tùy chọn lọc theo vai trò, tầng và cột hiển thị.",
    defOpts: { role: "all", location: "", cols: ["cpu", "ram", "temp", "spark"], limit: 12 } },
  { type: "wifi_overview", name: "Tổng quan Wi-Fi (UniFi AP)", cat: "Thiết bị", defSpan: 6, allowMulti: false,
    desc: "Tổng số Wi-Fi Clients theo băng tần 2.4G / 5G / 6G, tải kênh RF (CU%) và cảnh báo AP chạy 100M.",
    defOpts: { sort_by: "clients", limit: 10 } },
  { type: "nas_storage", name: "Lưu trữ NAS / Storage (Synology)", cat: "Thiết bị", defSpan: 6, allowMulti: false,
    desc: "Dung lượng Volume, thanh trạng thái từng khay ổ đĩa, nhiệt độ/quạt/PSU và lịch sử biến động ổ cứng.",
    defOpts: { show_bays: true, show_events: true } },
  { type: "port_capacity", name: "Quy hoạch Cổng theo Tầng / Switch", cat: "Hạ tầng", defSpan: 6, allowMulti: true,
    desc: "Thống kê số cổng đang dùng / mới ngắt / trống và tỷ lệ lấp đầy theo từng tầng hoặc từng Switch.",
    defOpts: { view: "location", limit: 12 } },
  { type: "vpn_status", name: "Trạng thái Hầm VPN (Site-to-Site)", cat: "Biên mạng", defSpan: 6, allowMulti: false,
    desc: "Danh sách hầm VPN IPsec trên FortiGate: trạng thái Up/Down và lưu lượng tức thời In/Out.",
    defOpts: { only_active: false } },
  { type: "top_ports", name: "Top Cổng lưu lượng cao", cat: "Lưu lượng", defSpan: 6, allowMulti: true,
    desc: "Bảng xếp hạng cổng tải nhiều nhất theo Tổng GB hoặc Peak bps — hỗ trợ lọc bỏ cổng Uplink/LAG.",
    defOpts: { kind: "port_gb", limit: 8, exclude_uplink: false } },
  { type: "optical_dom", name: "Công suất Quang SFP / DOM", cat: "Chẩn đoán", defSpan: 6, allowMulti: false,
    desc: "Theo dõi Tx/Rx (dBm), nhiệt độ module quang SFP/SFP+ và lọc nhanh module có cảnh báo suy hao.",
    defOpts: { only_issues: false, limit: 10 } },
  { type: "pinned_port", name: "Biểu đồ Cổng ghim (Custom Port)", cat: "Lưu lượng", defSpan: 6, allowMulti: true,
    desc: "Ghim biểu đồ lưu lượng của BẤT KỲ cổng cụ thể nào (VD: Core Po1, WAN1, NAS bond0, AP eth0) ngay trên Dashboard.",
    defOpts: { target: "", mirror: false, show_kpi: true } },
  { type: "poll_status", name: "Trạng thái Hệ thống & Quét SNMP", cat: "Hệ thống", defSpan: 6, allowMulti: false,
    desc: "Theo dõi tiến trình quét chính, Fast Poller 60s, dung lượng metrics.db và nhật ký quét gần nhất.",
    defOpts: { show_logs: true } },
  { type: "custom_note", name: "Ghi chú / Checklist Vận hành", cat: "Tiện ích", defSpan: 4, allowMulti: true,
    desc: "Khung ghi chú tự do để lưu checklist ca trực, IP quan trọng, lịch bảo trì hoặc lưu ý vận hành.",
    defOpts: { text: "• Kiểm tra cảnh báo đỏ/vàng đầu ca sáng\n• Đối chiếu băng thông WAN giờ cao điểm (09:00–11:30)\n• Kiểm tra backup cấu hình switch & NAS hàng tuần" } },
];

const DASH_KPI_META = [
  { key: "devices", label: "Thiết bị Online" },
  { key: "ports", label: "Cổng mạng sử dụng" },
  { key: "wan_bw", label: "Lưu lượng WAN" },
  { key: "wifi_clients", label: "Wi-Fi Clients" },
  { key: "nas_storage", label: "Lưu trữ NAS" },
  { key: "vpn_tunnels", label: "Hầm VPN Site-to-Site" },
  { key: "alerts", label: "Cảnh báo hoạt động" },
  { key: "arp_count", label: "ARP / MAC toàn mạng" },
];

function stopDashAutoTimer() {
  if (dashAutoTimer) { clearInterval(dashAutoTimer); dashAutoTimer = null; }
}
function resetDashAutoTimer() {
  stopDashAutoTimer();
  const sec = Number(dashState.cfg?.auto_refresh_sec || 0);
  if (activeTab === "dashboard" && sec >= 15) {
    dashAutoTimer = setInterval(() => {
      if (activeTab === "dashboard" && !dashState.editMode && !document.getElementById("dashModal")) {
        loadDashboardDataOnly(true);
      }
    }, sec * 1000);
  }
}
function closeDashModal() { document.getElementById("dashModal")?.remove(); }

function _collectPinnedTargets() {
  const ws = dashState.cfg?.widgets || [];
  return [...new Set(ws.filter(w => w.type === "pinned_port" && w.options?.target).map(w => w.options.target))];
}

async function loadDashboardTab(forceReloadLayouts = false) {
  const mc = document.getElementById("mainContent");
  if (!dashState.data) {
    mc.innerHTML = `<div class="card" style="text-align:center;color:var(--muted);padding:34px;">Đang tải Dashboard NOC...</div>`;
  }
  try {
    if (forceReloadLayouts || !dashState.layouts.length || !dashState.cfg) {
      const lRes = await api("/api/dashboard/layouts");
      dashState.layouts = lRes.layouts || [];
      let chosen = dashState.layouts.find(x => x.id === dashState.activeLayoutId)
        || dashState.layouts.find(x => x.is_default)
        || dashState.layouts[0];
      if (chosen) {
        dashState.activeLayoutId = chosen.id;
        dashState.activeLayoutName = chosen.name;
        dashState.isDefault = !!chosen.is_default;
        dashState.cfg = JSON.parse(JSON.stringify(chosen.config || { range: "24h", auto_refresh_sec: 60, widgets: [] }));
      } else {
        dashState.activeLayoutId = 0;
        dashState.activeLayoutName = "NOC Tổng quan";
        dashState.cfg = { range: "24h", auto_refresh_sec: 60, widgets: [] };
      }
    }
    await loadDashboardDataOnly(false);
    resetDashAutoTimer();
  } catch (e) {
    mc.innerHTML = `<div class="alert-box">Lỗi tải Dashboard: ${esc(e.message)}</div>`;
  }
}

async function loadDashboardDataOnly(silent = false) {
  const rng = dashState.cfg?.range || "24h";
  const pinned = _collectPinnedTargets();
  const q = `range=${encodeURIComponent(rng)}` + (pinned.length ? `&pinned=${encodeURIComponent(pinned.join(","))}` : "");
  try {
    dashState.data = await api(`/api/dashboard/data?${q}`);
    renderNavState();
    renderDashboardView();
  } catch (e) {
    if (!silent) document.getElementById("mainContent").innerHTML = `<div class="alert-box">Lỗi tải dữ liệu Dashboard: ${esc(e.message)}</div>`;
  }
}

async function saveDashLayoutAuto(toastMsg = "") {
  if (!dashState.cfg) return;
  try {
    const res = await api("/api/dashboard/layouts", {
      method: "POST",
      body: JSON.stringify({
        id: dashState.activeLayoutId,
        name: dashState.activeLayoutName || "Dashboard NOC",
        is_default: dashState.isDefault,
        config: dashState.cfg,
      }),
    });
    dashState.activeLayoutId = res.id;
    const lRes = await api("/api/dashboard/layouts");
    dashState.layouts = lRes.layouts || [];
    if (toastMsg) showDashBannerMsg(toastMsg);
  } catch (e) { alert("Lỗi lưu bố cục Dashboard: " + e.message); }
}

function showDashBannerMsg(txt) {
  const el = document.getElementById("dashSaveStatus");
  if (!el) return;
  el.textContent = "✓ " + txt;
  el.style.opacity = "1";
  clearTimeout(window._dashMsgT);
  window._dashMsgT = setTimeout(() => { if (el) el.style.opacity = "0.55"; }, 2200);
}

async function switchDashLayout(idStr) {
  const id = parseInt(idStr || "0", 10);
  const lay = dashState.layouts.find(x => x.id === id);
  if (!lay) return;
  dashState.activeLayoutId = lay.id;
  dashState.activeLayoutName = lay.name;
  dashState.isDefault = !!lay.is_default;
  dashState.cfg = JSON.parse(JSON.stringify(lay.config || { range: "24h", auto_refresh_sec: 60, widgets: [] }));
  renderNavState();
  await loadDashboardDataOnly(false);
  resetDashAutoTimer();
}

async function createNewDashLayout() {
  const nm = prompt("Nhập tên trang Dashboard mới (VD: Giám sát Tầng 5, Ca trực đêm...):", "Dashboard mới");
  if (!nm || !nm.trim()) return;
  const baseCfg = JSON.parse(JSON.stringify(dashState.cfg || { range: "24h", auto_refresh_sec: 60, widgets: [] }));
  try {
    const res = await api("/api/dashboard/layouts", {
      method: "POST",
      body: JSON.stringify({ id: 0, name: nm.trim(), is_default: false, config: baseCfg }),
    });
    const lRes = await api("/api/dashboard/layouts");
    dashState.layouts = lRes.layouts || [];
    await switchDashLayout(res.id);
    showDashBannerMsg("Đã tạo Dashboard mới");
  } catch (e) { alert(e.message); }
}

async function renameActiveDashLayout() {
  const nm = prompt("Đổi tên Dashboard hiện tại:", dashState.activeLayoutName || "");
  if (!nm || !nm.trim()) return;
  dashState.activeLayoutName = nm.trim();
  await saveDashLayoutAuto("Đã đổi tên Dashboard");
  renderDashboardView();
  renderNavState();
}

async function setActiveDashDefault() {
  dashState.isDefault = true;
  await saveDashLayoutAuto("Đã đặt làm Dashboard mặc định");
  renderDashboardView();
}

async function deleteActiveDashLayout() {
  if ((dashState.layouts || []).length <= 1) { alert("Không thể xóa Dashboard duy nhất còn lại."); return; }
  if (!confirm(`Xóa trang Dashboard "${dashState.activeLayoutName}"?`)) return;
  try {
    await api("/api/dashboard/layouts/" + dashState.activeLayoutId, { method: "DELETE" });
    dashState.activeLayoutId = 0;
    await loadDashboardTab(true);
  } catch (e) { alert(e.message); }
}

async function resetActiveDashLayout() {
  if (!confirm("Khôi phục danh sách widget của Dashboard này về bố cục NOC mặc định?")) return;
  try {
    const res = await api("/api/dashboard/reset", { method: "POST", body: JSON.stringify({ id: dashState.activeLayoutId }) });
    dashState.cfg = JSON.parse(JSON.stringify(res.config));
    await loadDashboardDataOnly(false);
    showDashBannerMsg("Đã khôi phục mặc định");
  } catch (e) { alert(e.message); }
}

function setDashRange(rng) {
  if (!dashState.cfg) return;
  dashState.cfg.range = rng;
  saveDashLayoutAuto();
  loadDashboardDataOnly(false);
}

function setDashAutoRefresh(val) {
  if (!dashState.cfg) return;
  dashState.cfg.auto_refresh_sec = parseInt(val || "0", 10);
  saveDashLayoutAuto("Đã lưu tự làm mới");
  resetDashAutoTimer();
}

function toggleDashEditMode() {
  dashState.editMode = !dashState.editMode;
  renderDashboardView();
}

function openDashAddWidgetModal() {
  closeDashModal();
  const existingTypes = new Set((dashState.cfg?.widgets || []).map(w => w.type));
  const cards = DASH_WIDGET_CATALOG.map(meta => {
    const already = existingTypes.has(meta.type);
    const disabled = already && !meta.allowMulti;
    return `<div class="dash-gallery-item">
      <div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:4px;">
          <b style="font-size:13px;">${esc(meta.name)}</b>
          <span class="bc-pill" style="font-size:10.5px;">${esc(meta.cat)}</span>
        </div>
        <div style="font-size:11.8px;color:var(--muted);line-height:1.45;">${esc(meta.desc)}</div>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <span style="font-size:11px;color:var(--muted);">Rộng mặc định: ${meta.defSpan}/12</span>
        ${disabled
          ? `<span class="badge b-active" style="font-size:10.8px;">Đã có trên trang</span>`
          : `<button class="btn btn-primary btn-sm" onclick="addDashWidget('${meta.type}')">+ Thêm${already ? " bản nữa" : ""}</button>`}
      </div>
    </div>`;
  }).join("");

  const wrap = document.createElement("div");
  wrap.id = "dashModal"; wrap.className = "modal-backdrop";
  wrap.onclick = (e) => { if (e.target === wrap) closeDashModal(); };
  wrap.innerHTML = `<div class="modal-box" style="width:780px;max-width:95vw;">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
      <div><div style="font-size:15.5px;font-weight:700;">&#10133; Kho Widget Dashboard (${DASH_WIDGET_CATALOG.length} loại)</div>
      <div style="font-size:12px;color:var(--muted);">Chọn thêm bất kỳ widget nào; các widget như Biểu đồ Cổng ghim, Tình trạng Thiết bị hay Ghi chú có thể thêm nhiều bản độc lập.</div></div>
      <button class="ti-close" onclick="closeDashModal()">×</button>
    </div>
    <div class="dash-gallery-grid">${cards}</div>
    <div style="display:flex;justify-content:flex-end;margin-top:12px;"><button class="btn btn-sm" onclick="closeDashModal()">Đóng</button></div>
  </div>`;
  document.body.appendChild(wrap);
}

async function addDashWidget(type) {
  const meta = DASH_WIDGET_CATALOG.find(x => x.type === type);
  if (!meta || !dashState.cfg) return;
  const newW = {
    id: `w_${type}_${Date.now().toString(36)}`,
    type: meta.type,
    title: meta.name,
    span: meta.defSpan,
    options: JSON.parse(JSON.stringify(meta.defOpts || {})),
  };
  dashState.cfg.widgets = dashState.cfg.widgets || [];
  dashState.cfg.widgets.push(newW);
  closeDashModal();
  await saveDashLayoutAuto("Đã thêm widget");
  renderDashboardView();
  if (type === "pinned_port" || type === "custom_note") {
    openDashWidgetConfigModal(newW.id);
  } else {
    setTimeout(() => document.getElementById("dw_" + newW.id)?.scrollIntoView({ behavior: "smooth", block: "center" }), 60);
  }
}

async function removeDashWidget(wid) {
  if (!dashState.cfg) return;
  dashState.cfg.widgets = (dashState.cfg.widgets || []).filter(w => w.id !== wid);
  await saveDashLayoutAuto("Đã gỡ widget");
  renderDashboardView();
}

async function setDashWidgetSpan(wid, span) {
  const w = (dashState.cfg?.widgets || []).find(x => x.id === wid);
  if (!w) return;
  w.span = span;
  await saveDashLayoutAuto("Đã đổi kích thước");
  renderDashboardView();
}

async function moveDashWidget(wid, dir) {
  const arr = dashState.cfg?.widgets || [];
  const i = arr.findIndex(x => x.id === wid), j = i + dir;
  if (i < 0 || j < 0 || j >= arr.length) return;
  [arr[i], arr[j]] = [arr[j], arr[i]];
  await saveDashLayoutAuto("Đã đổi vị trí");
  renderDashboardView();
}

function onDashDragStart(ev, wid) {
  if (!dashState.editMode) { ev.preventDefault(); return; }
  dashState.dragId = wid;
  ev.dataTransfer.effectAllowed = "move";
  try { ev.dataTransfer.setData("text/plain", wid); } catch (_) {}
  ev.currentTarget.classList.add("dragging");
}
function onDashDragOver(ev, wid) {
  if (!dashState.editMode || !dashState.dragId || dashState.dragId === wid) return;
  ev.preventDefault();
  ev.currentTarget.classList.add("drag-over");
}
function onDashDragLeave(ev) { ev.currentTarget.classList.remove("drag-over"); }
function onDashDragEnd(ev) {
  dashState.dragId = null;
  document.querySelectorAll(".dash-card.dragging,.dash-card.drag-over").forEach(el => el.classList.remove("dragging", "drag-over"));
}
async function onDashDrop(ev, targetId) {
  ev.preventDefault();
  ev.currentTarget.classList.remove("drag-over");
  const srcId = dashState.dragId;
  dashState.dragId = null;
  if (!srcId || srcId === targetId) return;
  const arr = dashState.cfg?.widgets || [];
  const si = arr.findIndex(x => x.id === srcId), ti = arr.findIndex(x => x.id === targetId);
  if (si < 0 || ti < 0) return;
  const [moved] = arr.splice(si, 1);
  arr.splice(ti, 0, moved);
  await saveDashLayoutAuto("Đã sắp xếp lại widget");
  renderDashboardView();
}

async function openDashWidgetConfigModal(wid) {
  const w = (dashState.cfg?.widgets || []).find(x => x.id === wid);
  if (!w) return;
  closeDashModal();
  const opts = w.options || {};
  const locs = dashState.data?.locations || [];
  let extraFields = "";

  if (w.type === "kpi_strip") {
    const sel = new Set(opts.metrics || DASH_KPI_META.map(m => m.key));
    extraFields = `<label style="margin-top:8px;">Chọn các thẻ KPI hiển thị</label>
      <div class="dash-chk-grid">${DASH_KPI_META.map(m => `<label class="dash-chk-lbl"><input type="checkbox" name="dwKpiM" value="${m.key}" ${sel.has(m.key)?"checked":""}>${esc(m.label)}</label>`).join("")}</div>`;
  } else if (w.type === "alert_feed") {
    extraFields = `<label>Mức độ hiển thị</label>
      <select id="dwSev" style="width:100%;padding:6px;border:1px solid #cbd5e1;border-radius:6px;">
        <option value="all" ${(opts.severity||"all")==="all"?"selected":""}>Tất cả (Nghiêm trọng + Cảnh báo)</option>
        <option value="crit" ${opts.severity==="crit"?"selected":""}>Chỉ lỗi Nghiêm trọng (Đỏ)</option>
      </select>
      <label>Số cảnh báo tối đa</label><input id="dwLim" type="number" min="3" max="50" value="${opts.limit||12}">`;
  } else if (w.type === "wan_chart") {
    extraFields = `<div class="dash-chk-grid" style="margin-top:8px;">
      <label class="dash-chk-lbl"><input id="dwShowTbl" type="checkbox" ${opts.show_table!==false?"checked":""}>Hiện bảng chi tiết từng WAN</label>
      <label class="dash-chk-lbl"><input id="dwShowUp" type="checkbox" ${opts.show_upload!==false?"checked":""}>Hiện đường Tổng Upload</label>
      <label class="dash-chk-lbl"><input id="dwMirror" type="checkbox" ${opts.mirror?"checked":""}>Chế độ Mirror (Upload hướng xuống)</label>
    </div>`;
  } else if (w.type === "device_health") {
    const cols = new Set(opts.cols || ["cpu", "ram", "temp", "spark"]);
    extraFields = `<div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
        <div><label>Lọc vai trò thiết bị</label><select id="dwRole" style="width:100%;padding:6px;border:1px solid #cbd5e1;border-radius:6px;">
          <option value="all" ${(opts.role||"all")==="all"?"selected":""}>Tất cả thiết bị</option>
          <option value="switch" ${opts.role==="switch"?"selected":""}>Chỉ Switch</option>
          <option value="gateway" ${opts.role==="gateway"?"selected":""}>Chỉ Firewall / Gateway</option>
          <option value="ap" ${opts.role==="ap"?"selected":""}>Chỉ Wi-Fi AP</option>
          <option value="nas" ${opts.role==="nas"?"selected":""}>Chỉ NAS / Storage</option>
        </select></div>
        <div><label>Lọc theo Tầng / Vị trí</label><select id="dwLoc" style="width:100%;padding:6px;border:1px solid #cbd5e1;border-radius:6px;">
          <option value="">Tất cả vị trí</option>${locs.map(l => `<option value="${esc(l)}" ${opts.location===l?"selected":""}>${esc(l)}</option>`).join("")}
        </select></div>
      </div>
      <label>Các cột thông tin hiển thị</label>
      <div class="dash-chk-grid">
        <label class="dash-chk-lbl"><input type="checkbox" name="dwHCol" value="cpu" ${cols.has("cpu")?"checked":""}>CPU %</label>
        <label class="dash-chk-lbl"><input type="checkbox" name="dwHCol" value="ram" ${cols.has("ram")?"checked":""}>RAM %</label>
        <label class="dash-chk-lbl"><input type="checkbox" name="dwHCol" value="temp" ${cols.has("temp")?"checked":""}>Nhiệt độ (°C)</label>
        <label class="dash-chk-lbl"><input type="checkbox" name="dwHCol" value="uptime" ${cols.has("uptime")?"checked":""}>Uptime</label>
        <label class="dash-chk-lbl"><input type="checkbox" name="dwHCol" value="spark" ${cols.has("spark")?"checked":""}>Sparkline 24h</label>
      </div>
      <label>Số thiết bị tối đa</label><input id="dwLim" type="number" min="3" max="50" value="${opts.limit||12}">`;
  } else if (w.type === "wifi_overview") {
    extraFields = `<label>Sắp xếp danh sách AP theo</label>
      <select id="dwSort" style="width:100%;padding:6px;border:1px solid #cbd5e1;border-radius:6px;">
        <option value="clients" ${(opts.sort_by||"clients")==="clients"?"selected":""}>Số Clients giảm dần</option>
        <option value="cu" ${opts.sort_by==="cu"?"selected":""}>Tải kênh RF (CU%) giảm dần</option>
        <option value="name" ${opts.sort_by==="name"?"selected":""}>Tên AP (A → Z)</option>
      </select>
      <label>Số AP hiển thị tối đa</label><input id="dwLim" type="number" min="3" max="40" value="${opts.limit||10}">`;
  } else if (w.type === "nas_storage") {
    extraFields = `<div class="dash-chk-grid" style="margin-top:8px;">
      <label class="dash-chk-lbl"><input id="dwBays" type="checkbox" ${opts.show_bays!==false?"checked":""}>Hiện thanh khay ổ đĩa (Bays)</label>
      <label class="dash-chk-lbl"><input id="dwEvts" type="checkbox" ${opts.show_events!==false?"checked":""}>Hiện lịch sử biến động ổ mới nhất</label>
    </div>`;
  } else if (w.type === "port_capacity") {
    extraFields = `<label>Chế độ hiển thị</label>
      <select id="dwView" style="width:100%;padding:6px;border:1px solid #cbd5e1;border-radius:6px;">
        <option value="location" ${(opts.view||"location")==="location"?"selected":""}>Gom theo Tầng / Vị trí</option>
        <option value="switch" ${opts.view==="switch"?"selected":""}>Chi tiết từng Switch (xếp theo % đầy)</option>
      </select>
      <label>Số dòng tối đa</label><input id="dwLim" type="number" min="3" max="40" value="${opts.limit||12}">`;
  } else if (w.type === "vpn_status") {
    extraFields = `<label class="dash-chk-lbl" style="margin-top:8px;"><input id="dwOnlyAct" type="checkbox" ${opts.only_active?"checked":""}>Chỉ hiện hầm VPN đang Up hoặc lỗi</label>`;
  } else if (w.type === "top_ports") {
    extraFields = `<label>Tiêu chí xếp hạng</label>
      <select id="dwKind" style="width:100%;padding:6px;border:1px solid #cbd5e1;border-radius:6px;">
        <option value="port_gb" ${(opts.kind||"port_gb")==="port_gb"?"selected":""}>Tổng dung lượng (GB)</option>
        <option value="port_peak" ${opts.kind==="port_peak"?"selected":""}>Tốc độ đỉnh (Peak bps)</option>
      </select>
      <label>Số cổng hiển thị</label><input id="dwLim" type="number" min="3" max="15" value="${opts.limit||8}">
      <label class="dash-chk-lbl" style="margin-top:8px;"><input id="dwExUp" type="checkbox" ${opts.exclude_uplink?"checked":""}>Ẩn cổng Uplink / LAG (chỉ xem cổng Access)</label>`;
  } else if (w.type === "optical_dom") {
    extraFields = `<label class="dash-chk-lbl" style="margin-top:8px;"><input id="dwOnlyIss" type="checkbox" ${opts.only_issues?"checked":""}>Chỉ hiện module quang có cảnh báo / lỗi</label>
      <label>Số module hiển thị tối đa</label><input id="dwLim" type="number" min="3" max="30" value="${opts.limit||10}">`;
  } else if (w.type === "pinned_port") {
    if (!dashState.allPortsCache) {
      try { dashState.allPortsCache = (await api("/api/metrics/all-ports")).ports || []; } catch (_) { dashState.allPortsCache = []; }
    }
    const curT = opts.target || "";
    extraFields = `<label>Tìm nhanh thiết bị / cổng</label>
      <input id="dwPinFilter" placeholder="Gõ tên switch, wan, po1, eth0..." oninput="filterDashPinSelect()">
      <label>Chọn cổng cần ghim biểu đồ</label>
      <select id="dwPinTarget" style="width:100%;padding:6px;border:1px solid #cbd5e1;border-radius:6px;"></select>
      <div class="dash-chk-grid" style="margin-top:8px;">
        <label class="dash-chk-lbl"><input id="dwMirror" type="checkbox" ${opts.mirror?"checked":""}>Chế độ Mirror</label>
        <label class="dash-chk-lbl"><input id="dwShowKpi" type="checkbox" ${opts.show_kpi!==false?"checked":""}>Hiện thông số Avg/Peak/GB</label>
      </div>`;
    window._dashPinCurVal = curT;
  } else if (w.type === "poll_status") {
    extraFields = `<label class="dash-chk-lbl" style="margin-top:8px;"><input id="dwShowLogs" type="checkbox" ${opts.show_logs!==false?"checked":""}>Hiện nhật ký quét gần nhất</label>`;
  } else if (w.type === "custom_note") {
    extraFields = `<label>Nội dung ghi chú / Checklist</label>
      <textarea id="dwNoteText" rows="6" style="width:100%;padding:7px;border:1px solid #cbd5e1;border-radius:6px;font-size:12.5px;">${esc(opts.text || "")}</textarea>`;
  }

  const wrap = document.createElement("div");
  wrap.id = "dashModal"; wrap.className = "modal-backdrop";
  wrap.onclick = (e) => { if (e.target === wrap) closeDashModal(); };
  wrap.innerHTML = `<div class="modal-box" style="width:520px;max-width:95vw;">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
      <div style="font-size:15px;font-weight:700;">&#9881; Tùy chỉnh Widget</div>
      <button class="ti-close" onclick="closeDashModal()">×</button>
    </div>
    <div class="ti-form">
      <div style="display:grid;grid-template-columns:1fr 120px;gap:8px;">
        <div><label>Tiêu đề Widget</label><input id="dwTitle" value="${esc(w.title || "")}"></div>
        <div><label>Độ rộng</label><select id="dwSpan" style="width:100%;padding:6px;border:1px solid #cbd5e1;border-radius:6px;">
          <option value="4" ${w.span==4?"selected":""}>1/3 hàng (4)</option>
          <option value="6" ${w.span==6?"selected":""}>1/2 hàng (6)</option>
          <option value="8" ${w.span==8?"selected":""}>2/3 hàng (8)</option>
          <option value="12" ${w.span==12?"selected":""}>Toàn hàng (12)</option>
        </select></div>
      </div>
      ${extraFields}
      <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:14px;">
        <button class="btn" onclick="closeDashModal()">Hủy</button>
        <button class="btn btn-primary" onclick="submitDashWidgetConfig('${wid}')">Lưu tùy chỉnh</button>
      </div>
    </div>
  </div>`;
  document.body.appendChild(wrap);
  if (w.type === "pinned_port") filterDashPinSelect();
}

function filterDashPinSelect() {
  const sel = document.getElementById("dwPinTarget");
  if (!sel) return;
  const q = (document.getElementById("dwPinFilter")?.value || "").trim().toLowerCase();
  const cur = sel.value || window._dashPinCurVal || "";
  const list = (dashState.allPortsCache || []).filter(p => !q || `${p.hostname} ${p.name} ${p.description||""} ${p.media_type||""}`.toLowerCase().includes(q));
  sel.innerHTML = `<option value="">— Chọn cổng —</option>` + list.slice(0, 250).map(p => {
    const val = `${p.device_id}:${p.if_index}`;
    const lbl = `${p.hostname} · ${p.is_lag?"[LAG] ":""}${p.name}${p.description?" ("+p.description+")":""}${p.oper_status===1?"":" [Down]"}`;
    return `<option value="${val}" ${val===cur?"selected":""}>${esc(lbl)}</option>`;
  }).join("");
}

async function submitDashWidgetConfig(wid) {
  const w = (dashState.cfg?.widgets || []).find(x => x.id === wid);
  if (!w) return;
  w.title = (document.getElementById("dwTitle")?.value || "").trim() || w.title;
  w.span = parseInt(document.getElementById("dwSpan")?.value || String(w.span || 6), 10);
  const o = (w.options = w.options || {});
  let needRefetch = false;

  if (w.type === "kpi_strip") {
    o.metrics = [...document.querySelectorAll('input[name="dwKpiM"]:checked')].map(el => el.value);
  } else if (w.type === "alert_feed") {
    o.severity = document.getElementById("dwSev").value;
    o.limit = Math.max(3, Math.min(50, parseInt(document.getElementById("dwLim").value || "12", 10)));
  } else if (w.type === "wan_chart") {
    o.show_table = document.getElementById("dwShowTbl").checked;
    o.show_upload = document.getElementById("dwShowUp").checked;
    o.mirror = document.getElementById("dwMirror").checked;
  } else if (w.type === "device_health") {
    o.role = document.getElementById("dwRole").value;
    o.location = document.getElementById("dwLoc").value;
    o.cols = [...document.querySelectorAll('input[name="dwHCol"]:checked')].map(el => el.value);
    o.limit = Math.max(3, Math.min(50, parseInt(document.getElementById("dwLim").value || "12", 10)));
  } else if (w.type === "wifi_overview") {
    o.sort_by = document.getElementById("dwSort").value;
    o.limit = Math.max(3, Math.min(40, parseInt(document.getElementById("dwLim").value || "10", 10)));
  } else if (w.type === "nas_storage") {
    o.show_bays = document.getElementById("dwBays").checked;
    o.show_events = document.getElementById("dwEvts").checked;
  } else if (w.type === "port_capacity") {
    o.view = document.getElementById("dwView").value;
    o.limit = Math.max(3, Math.min(40, parseInt(document.getElementById("dwLim").value || "12", 10)));
  } else if (w.type === "vpn_status") {
    o.only_active = document.getElementById("dwOnlyAct").checked;
  } else if (w.type === "top_ports") {
    o.kind = document.getElementById("dwKind").value;
    o.limit = Math.max(3, Math.min(15, parseInt(document.getElementById("dwLim").value || "8", 10)));
    o.exclude_uplink = document.getElementById("dwExUp").checked;
  } else if (w.type === "optical_dom") {
    o.only_issues = document.getElementById("dwOnlyIss").checked;
    o.limit = Math.max(3, Math.min(30, parseInt(document.getElementById("dwLim").value || "10", 10)));
  } else if (w.type === "pinned_port") {
    const nt = document.getElementById("dwPinTarget").value;
    if (nt !== o.target) needRefetch = true;
    o.target = nt;
    o.mirror = document.getElementById("dwMirror").checked;
    o.show_kpi = document.getElementById("dwShowKpi").checked;
  } else if (w.type === "poll_status") {
    o.show_logs = document.getElementById("dwShowLogs").checked;
  } else if (w.type === "custom_note") {
    o.text = document.getElementById("dwNoteText").value;
  }

  closeDashModal();
  await saveDashLayoutAuto("Đã cập nhật widget");
  if (needRefetch) await loadDashboardDataOnly(false);
  else renderDashboardView();
}

function _dashJumpDevice(did, role) {
  if (!did) return;
  selectTab(role === "gateway" ? ("gw_" + did) : (role === "ap" ? ("ap_" + did) : (role === "nas" ? ("nas_" + did) : did)));
}

function renderDashWidgetInner(w, d) {
  const o = w.options || {}, k = d.kpi || {};
  if (w.type === "kpi_strip") {
    const list = (o.metrics && o.metrics.length) ? o.metrics : ["devices", "ports", "wan_bw", "wifi_clients", "nas_storage", "alerts"];
    const br = k.by_role || {};
    const tiles = {
      devices: `<div class="dash-kpi-tile" onclick="selectTab('topo')">
        <div class="dash-kpi-top"><span class="dash-kpi-lbl">Thiết bị Online</span><span class="badge ${k.offline_devices>0?'b-err':'b-active'}">${k.offline_devices>0?k.offline_devices+' lỗi':'100% OK'}</span></div>
        <div class="dash-kpi-val" style="color:${k.offline_devices>0?'var(--warn-txt)':'var(--active-txt)'};">${k.online_devices}/${k.total_devices}</div>
        <div class="dash-kpi-sub">SW ${br.switch?.online||0}/${br.switch?.total||0} · FW ${br.gateway?.online||0}/${br.gateway?.total||0}${br.ap?.total?` · AP ${br.ap.online}/${br.ap.total}`:""}${br.nas?.total?` · NAS ${br.nas.online}/${br.nas.total}`:""}</div>
      </div>`,
      ports: `<div class="dash-kpi-tile" onclick="selectTab('report')">
        <div class="dash-kpi-top"><span class="dash-kpi-lbl">Cổng mạng sử dụng</span><span class="bc-pill mono">${k.ports_util_pct}%</span></div>
        <div class="dash-kpi-val">${k.ports_active}/${k.ports_total}</div>
        <div class="dash-kpi-sub">Mới ngắt: <b>${k.ports_recent}</b> · Trống: <b>${k.ports_unused}</b></div>
      </div>`,
      wan_bw: `<div class="dash-kpi-tile" onclick="selectTab('stats')">
        <div class="dash-kpi-top"><span class="dash-kpi-lbl">WAN / Internet (${k.wan_count})</span><span class="bc-pill mono">${esc(d.range)}</span></div>
        <div class="dash-kpi-val" style="font-size:16px;color:var(--active-txt);">↓ ${esc(formatBps(k.wan_in_avg))}</div>
        <div class="dash-kpi-sub">↑ ${esc(formatBps(k.wan_out_avg))} · Tổng ${esc(formatBytes((k.wan_in_bytes||0)+(k.wan_out_bytes||0)))}</div>
      </div>`,
      wifi_clients: `<div class="dash-kpi-tile" onclick="${(d.wifi_aps||[]).length?`_dashJumpDevice(${d.wifi_aps[0].device_id},'ap')`:"selectTab('settings')"}">
        <div class="dash-kpi-top"><span class="dash-kpi-lbl">Wi-Fi Clients</span><span class="b-ap">${k.wifi_aps||0} AP</span></div>
        <div class="dash-kpi-val" style="color:var(--active-txt);">${k.wifi_clients||0}</div>
        <div class="dash-kpi-sub">5G: <b>${k.wifi_c5||0}</b> · 2.4G: <b>${k.wifi_c24||0}</b>${k.wifi_c6?` · 6G: <b>${k.wifi_c6}</b>`:""}</div>
      </div>`,
      nas_storage: `<div class="dash-kpi-tile" onclick="${(d.nas_devices||[]).length?`_dashJumpDevice(${d.nas_devices[0].device_id},'nas')`:"selectTab('settings')"}">
        <div class="dash-kpi-top"><span class="dash-kpi-lbl">Lưu trữ NAS</span><span class="b-nas">${k.nas_count||0} NAS</span></div>
        <div class="dash-kpi-val" style="color:${k.nas_max_vol_pct>=90?'var(--danger-txt)':(k.nas_max_vol_pct>=80?'var(--warn-txt)':'var(--purple-txt)')};">${k.nas_count?(k.nas_max_vol_pct+"%"):"—"}</div>
        <div class="dash-kpi-sub">${k.nas_total_bytes?`${formatBytes(k.nas_used_bytes)} / ${formatBytes(k.nas_total_bytes)}`:"Chưa thêm NAS"}</div>
      </div>`,
      vpn_tunnels: `<div class="dash-kpi-tile" onclick="${(d.vpn||[]).length?`_dashJumpDevice(${d.vpn[0].device_id},'gateway')`:"selectTab('stats')"}">
        <div class="dash-kpi-top"><span class="dash-kpi-lbl">Hầm VPN Site-to-Site</span><span class="b-tunnel">IPsec</span></div>
        <div class="dash-kpi-val" style="color:${k.vpn_total>0 && k.vpn_up<k.vpn_total?'var(--warn-txt)':'var(--cyan-txt)'};">${k.vpn_up||0}/${k.vpn_total||0}</div>
        <div class="dash-kpi-sub">${k.vpn_total>0?(k.vpn_up===k.vpn_total?"Tất cả hầm đang Up":`${k.vpn_total-k.vpn_up} hầm đang Down`):"Chưa có hầm VPN"}</div>
      </div>`,
      alerts: `<div class="dash-kpi-tile" onclick="selectTab('diag')">
        <div class="dash-kpi-top"><span class="dash-kpi-lbl">Cảnh báo hoạt động</span><span class="badge ${k.alerts_crit>0?'b-err':(k.alerts_warn>0?'b-recent':'b-active')}">${k.alerts_total===0?'Ổn định':(k.alerts_crit>0?'Cần xử lý':'Theo dõi')}</span></div>
        <div class="dash-kpi-val" style="color:${k.alerts_crit>0?'var(--danger-txt)':(k.alerts_warn>0?'var(--warn-txt)':'var(--active-txt)')};">${k.alerts_total||0}</div>
        <div class="dash-kpi-sub">Nghiêm trọng: <b style="color:var(--danger-txt);">${k.alerts_crit||0}</b> · Cảnh báo: <b style="color:var(--warn-txt);">${k.alerts_warn||0}</b></div>
      </div>`,
      arp_count: `<div class="dash-kpi-tile" onclick="${(overview.gateways||[]).length?`_dashJumpDevice(${overview.gateways[0].id},'gateway')`:"selectTab('topo')"}">
        <div class="dash-kpi-top"><span class="dash-kpi-lbl">ARP / MAC hoạt động</span><span class="bc-pill">L2/L3</span></div>
        <div class="dash-kpi-val">${(k.arp_total||0).toLocaleString("vi-VN")}</div>
        <div class="dash-kpi-sub">MAC duy nhất trên Switch: <b>${(k.unique_macs||0).toLocaleString("vi-VN")}</b></div>
      </div>`,
    };
    return `<div class="dash-kpi-grid">${list.map(mk => tiles[mk] || "").join("")}</div>`;
  }

  if (w.type === "alert_feed") {
    let al = d.alerts || [];
    if (o.severity === "crit") al = al.filter(x => x.level === "crit");
    al = al.slice(0, o.limit || 12);
    if (!al.length) return `<div class="dash-empty-box"><div style="font-size:24px;margin-bottom:4px;">&#9989;</div><b style="color:var(--active-txt);">Không có cảnh báo nào!</b><div style="margin-top:3px;">Toàn bộ thiết bị, đường quang, VPN và lưu trữ đang ổn định.</div></div>`;
    return `<div class="dash-alert-list">${al.map(a => `<div class="dash-alert-item ${a.level}" onclick="${a.if_index>0?`jumpToDiagPort(${a.device_id},'${a.role}',${a.if_index})`:`_dashJumpDevice(${a.device_id},'${a.role}')`}">
      <div style="min-width:0;">
        <div style="font-weight:700;color:var(--text);">${esc(a.title)}</div>
        <div style="font-size:11.3px;color:var(--muted);margin-top:2px;">${esc(a.detail)}</div>
      </div>
      <span class="badge ${a.level==='crit'?'b-err':'b-recent'}" style="flex-shrink:0;">${esc(a.category)}</span>
    </div>`).join("")}</div>`;
  }

  if (w.type === "wan_chart") {
    const ws = d.wan?.wans || [];
    const tbl = (o.show_table !== false && ws.length)
      ? `<div class="tbl-wrap" style="margin-top:8px;"><table><thead><tr><th>Đường WAN</th><th>Trạng thái</th><th>Download Avg / Peak</th><th>Upload Avg / Peak</th><th>Tổng</th></tr></thead><tbody>
        ${ws.map((wn, i) => `<tr style="cursor:pointer;" onclick="openPortMetricsModal(${wn.device_id},${wn.if_index})">
          <td><span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${CHART_COLORS[(i+2)%CHART_COLORS.length]};margin-right:6px;"></span><b>${esc(wn.label)}</b></td>
          <td>${wn.oper_status===1?'<span class="badge b-active">Up</span>':'<span class="badge b-err">Down</span>'}</td>
          <td class="mono" style="font-size:11.5px;">${esc(formatBps(wn.summary.in_avg))} / <b>${esc(formatBps(wn.summary.in_max))}</b></td>
          <td class="mono" style="font-size:11.5px;">${esc(formatBps(wn.summary.out_avg))} / <b>${esc(formatBps(wn.summary.out_max))}</b></td>
          <td class="mono" style="font-size:11.5px;">${esc(formatBytes((wn.summary.in_total_bytes||0)+(wn.summary.out_total_bytes||0)))}</td>
        </tr>`).join("")}</tbody></table></div>` : "";
    return `<div id="dc_${w.id}" class="chart-svg-wrap" style="padding:5px;"></div>${tbl}`;
  }

  if (w.type === "device_health") {
    let list = d.devices_health || [];
    if (o.role && o.role !== "all") list = list.filter(x => x.role === o.role);
    if (o.location) list = list.filter(x => x.location === o.location);
    list = list.slice(0, o.limit || 12);
    if (!list.length) return `<div class="dash-empty-box">Không có thiết bị khớp bộ lọc.</div>`;
    const cols = new Set(o.cols || ["cpu", "ram", "temp", "spark"]);
    return `<div class="tbl-wrap"><table><thead><tr>
      <th>Thiết bị</th>${cols.has("cpu")?"<th>CPU</th>":""}${cols.has("ram")?"<th>RAM</th>":""}${cols.has("temp")?"<th>Nhiệt</th>":""}${cols.has("uptime")?"<th>Uptime</th>":""}${cols.has("spark")?"<th>CPU 24h</th>":""}
    </tr></thead><tbody>${list.map(x => {
      const dot = x.status==="ok"?"ds-ok":(x.status==="error"?"ds-err":"ds-pending");
      const rTag = x.role==="gateway"?"FW":(x.role==="ap"?"AP":(x.role==="nas"?"NAS":"SW"));
      const cpuClr = x.cpu_pct!==null ? (x.cpu_pct>=85?"color:var(--danger-txt);font-weight:700;":(x.cpu_pct>=60?"color:var(--warn-txt);font-weight:700;":"")) : "color:var(--muted);";
      const memClr = x.mem_pct!==null ? (x.mem_pct>=85?"color:var(--danger-txt);font-weight:700;":(x.mem_pct>=60?"color:var(--warn-txt);font-weight:700;":"")) : "color:var(--muted);";
      return `<tr style="cursor:pointer;" onclick="_dashJumpDevice(${x.device_id},'${x.role}')">
        <td><span class="dev-status-dot ${dot}" style="display:inline-block;margin-right:6px;"></span><b>${esc(x.hostname)}</b> <span class="bc-pill" style="font-size:10px;padding:1px 5px;">${rTag}</span><div class="mono" style="font-size:10.8px;color:var(--muted);">${esc(x.ip)} · ${esc(x.location)}</div></td>
        ${cols.has("cpu")?`<td class="mono" style="${cpuClr}">${x.cpu_pct!==null?x.cpu_pct+"%":"—"}</td>`:""}
        ${cols.has("ram")?`<td class="mono" style="${memClr}">${x.mem_pct!==null?x.mem_pct+"%":"—"}</td>`:""}
        ${cols.has("temp")?`<td class="mono">${x.temp_c!==null?x.temp_c+"°C":"—"}</td>`:""}
        ${cols.has("uptime")?`<td style="font-size:11.2px;color:var(--muted);">${esc(x.uptime)}</td>`:""}
        ${cols.has("spark")?`<td style="width:95px;" onclick="event.stopPropagation();openDeviceMetricsModal(${x.device_id},'cpu')">${renderSparklineHtml(x.spark_cpu,"#2563eb",x.device_id,"cpu","Biểu đồ CPU")}</td>`:""}
      </tr>`;
    }).join("")}</tbody></table></div>`;
  }

  if (w.type === "wifi_overview") {
    let aps = [...(d.wifi_aps || [])];
    if (!aps.length) return `<div class="dash-empty-box">Chưa có Wi-Fi AP nào được thêm. Vào <b>Cài đặt → + Thêm Wi-Fi AP</b>.</div>`;
    if (o.sort_by === "cu") aps.sort((a, b) => (b.max_cu_pct||0) - (a.max_cu_pct||0));
    else if (o.sort_by === "name") aps.sort((a, b) => a.hostname.localeCompare(b.hostname, "vi"));
    else aps.sort((a, b) => (b.clients||0) - (a.clients||0));
    aps = aps.slice(0, o.limit || 10);
    const p5 = k.wifi_clients ? Math.round((k.wifi_c5 || 0) * 100 / k.wifi_clients) : 0;
    return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;font-size:12px;">
        <span>Tổng: <b style="color:var(--active-txt);font-size:14px;">${k.wifi_clients||0} clients</b> (${aps.length} AP)</span>
        <span class="mono" style="font-size:11.5px;"><span class="b-wifi-5g">5G: ${k.wifi_c5||0} (${p5}%)</span> <span class="b-wifi-24g">2.4G: ${k.wifi_c24||0}</span></span>
      </div>
      <div class="tbl-wrap"><table><thead><tr><th>AP Wi-Fi</th><th>Clients (5G/2.4G)</th><th>Max RF CU%</th><th>Uplink</th></tr></thead><tbody>
        ${aps.map(a => {
          const cuCls = a.max_cu_pct>=65?"b-err":(a.max_cu_pct>=40?"b-recent":"b-active");
          const spdCls = a.eth_speed_mbps===100?"color:var(--warn-txt);font-weight:700;":"";
          return `<tr style="cursor:pointer;" onclick="_dashJumpDevice(${a.device_id},'ap')">
            <td><b>${esc(a.hostname)}</b>${a.isolated?' <span class="badge b-err">Isolated</span>':""}<div style="font-size:10.8px;color:var(--muted);">${esc(a.location)} · ${esc(a.model)}</div></td>
            <td class="mono"><b>${a.clients}</b> <span style="color:var(--muted);font-size:11px;">(${a.clients_5}/${a.clients_24})</span></td>
            <td><span class="badge ${cuCls}">${a.max_cu_pct}%</span></td>
            <td class="mono" style="font-size:11.5px;${spdCls}">${a.eth_speed_mbps?(a.eth_speed_mbps>=1000?(a.eth_speed_mbps/1000)+"G":a.eth_speed_mbps+"M"):"—"}</td>
          </tr>`;
        }).join("")}
      </tbody></table></div>`;
  }

  if (w.type === "nas_storage") {
    const nass = d.nas_devices || [];
    if (!nass.length) return `<div class="dash-empty-box">Chưa có NAS nào được thêm. Vào <b>Cài đặt → + Thêm NAS</b>.</div>`;
    return nass.map(n => {
      const vols = (n.volumes || []).map(v => {
        const bc = v.used_pct>=90?"crit":(v.used_pct>=80?"warn":"ok");
        return `<div style="margin-top:7px;">
          <div style="display:flex;justify-content:space-between;font-size:12px;"><span><b>${esc(v.name)}</b> <span class="badge ${v.status_code===1?'b-active':'b-err'}" style="font-size:10px;padding:1px 6px;">${esc(v.status)}</span></span><span class="mono"><b>${v.used_pct}%</b> (${esc(formatBytes(v.used_bytes))} / ${esc(formatBytes(v.total_bytes))})</span></div>
          <div class="hp-bar" style="margin-top:4px;"><div class="hp-fill ${bc}" style="width:${Math.min(100,v.used_pct)}%"></div></div>
        </div>`;
      }).join("");
      const bays = (o.show_bays !== false && (n.disks || []).length)
        ? `<div style="display:flex;flex-wrap:wrap;gap:5px;margin-top:9px;">${n.disks.map(dk => {
            const c = dk.severity==="crit"?"b-err":(dk.severity==="warn"?"b-recent":"b-active");
            const tip = `${dk.name}: ${dk.status} · ${dk.temp_c??"—"}°C · Reconnect: ${dk.retry_count} · Bad: ${dk.bad_sectors}`;
            return `<span class="badge ${c}" style="font-size:10.8px;" title="${esc(tip)}">${esc(dk.name.replace(/^Drive\s*/i,"B"))} · ${dk.temp_c??"—"}°C</span>`;
          }).join("")}</div>` : "";
      const evs = (o.show_events !== false && (n.disk_events || []).length)
        ? `<div style="margin-top:8px;padding-top:7px;border-top:1px dashed #e2e8f0;font-size:11.3px;color:var(--muted);"><b>Sự kiện ổ đĩa gần nhất:</b> ${esc(n.disk_events[0].time)} — <b>${esc(n.disk_events[0].disk)}</b>: ${esc(n.disk_events[0].note)}</div>` : "";
      return `<div style="background:var(--elev);border:1px solid #e2e8f0;border-radius:8px;padding:10px 12px;margin-bottom:8px;cursor:pointer;" onclick="_dashJumpDevice(${n.device_id},'nas')">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
          <div><b>${esc(n.hostname)}</b> <span class="mono" style="font-size:11.5px;color:var(--muted);">${esc(n.model)}</span></div>
          <div style="display:flex;gap:5px;align-items:center;font-size:11.5px;">
            ${n.temp_c!==null?`<span class="bc-pill mono">${n.temp_c}°C</span>`:""}
            <span class="badge ${n.disk_crit||n.raid_issues?'b-err':(n.disk_warn?'b-recent':'b-active')}">${n.disk_ok}/${n.disk_total} ổ OK</span>
          </div>
        </div>
        ${vols}${bays}${evs}
      </div>`;
    }).join("");
  }

  if (w.type === "port_capacity") {
    const view = o.view || "location", lim = o.limit || 12;
    if (view === "switch") {
      const list = (d.switch_capacity || []).slice(0, lim);
      if (!list.length) return `<div class="dash-empty-box">Chưa có dữ liệu Switch.</div>`;
      return `<div class="tbl-wrap"><table><thead><tr><th>Switch</th><th>Đang dùng / Tổng</th><th>Trống</th><th style="width:130px;">Tỷ lệ</th></tr></thead><tbody>
        ${list.map(x => {
          const bc = x.util_pct>=85?"#dc2626":(x.util_pct>=70?"#d97706":"#2563eb");
          return `<tr style="cursor:pointer;" onclick="_dashJumpDevice(${x.device_id},'switch')">
            <td><b>${esc(x.hostname)}</b><div style="font-size:10.8px;color:var(--muted);">${esc(x.location)} · ${x.ap_count} AP</div></td>
            <td class="mono"><b>${x.active}</b> / ${x.total}</td>
            <td class="mono">${x.unused}</td>
            <td><div style="display:flex;align-items:center;gap:6px;"><div class="bar-bg"><div class="bar-fill" style="width:${Math.min(100,x.util_pct)}%;background:${bc};"></div></div><span class="mono" style="font-size:11.5px;font-weight:700;color:${bc};">${x.util_pct}%</span></div></td>
          </tr>`;
        }).join("")}</tbody></table></div>`;
    }
    const caps = (d.capacity_by_location || []).slice(0, lim);
    if (!caps.length) return `<div class="dash-empty-box">Chưa có dữ liệu cổng theo tầng.</div>`;
    return `<div class="tbl-wrap"><table><thead><tr><th>Tầng / Vị trí</th><th>Đang dùng</th><th>Mới ngắt</th><th>Trống</th><th style="width:130px;">Tỷ lệ</th></tr></thead><tbody>
      ${caps.map(c => {
        const pct = c.total ? Math.round(c.active * 100 / c.total) : 0;
        const bc = pct>=85?"#dc2626":(pct>=70?"#d97706":"#2563eb");
        return `<tr><td><b>${esc(c.location)}</b> <span style="font-size:11px;color:var(--muted);">(${c.devices} TB · ${c.ap_count} AP)</span></td>
          <td class="mono" style="color:var(--active-txt);font-weight:700;">${c.active}</td>
          <td class="mono" style="color:var(--warn-txt);">${c.recent}</td>
          <td class="mono">${c.unused}</td>
          <td><div style="display:flex;align-items:center;gap:6px;"><div class="bar-bg"><div class="bar-fill" style="width:${pct}%;background:${bc};"></div></div><span class="mono" style="font-size:11.5px;">${pct}%</span></div></td>
        </tr>`;
      }).join("")}</tbody></table></div>`;
  }

  if (w.type === "vpn_status") {
    let vpns = d.vpn || [];
    if (o.only_active) vpns = vpns.filter(v => v.oper_status === 1 || v.diag_level !== "ok");
    if (!vpns.length) return `<div class="dash-empty-box">Không có hầm VPN Site-to-Site nào trên Firewall.</div>`;
    return `<div class="tbl-wrap"><table><thead><tr><th>Hầm VPN</th><th>Trạng thái</th><th>Lưu lượng (In / Out)</th><th></th></tr></thead><tbody>
      ${vpns.map(v => `<tr style="cursor:pointer;" onclick="openPortMetricsModal(${v.device_id},${v.if_index})">
        <td><b>${esc(v.description || v.name)}</b>${v.description && v.description!==v.name?`<div class="mono" style="font-size:10.8px;color:var(--muted);">${esc(v.name)}</div>`:""}</td>
        <td>${v.oper_status===1?'<span class="badge b-active">Up</span>':'<span class="badge b-err">Down</span>'}</td>
        <td class="mono" style="font-size:11.5px;">${v.oper_status===1?`↓ ${formatBps(v.in_bps)} / ↑ ${formatBps(v.out_bps)}`:`<span style="color:var(--muted);">Cuối: ${esc(v.last_seen_up||"—")}</span>`}</td>
        <td><button class="btn btn-sm" onclick="event.stopPropagation();openPortMetricsModal(${v.device_id},${v.if_index},true)">Live</button></td>
      </tr>`).join("")}
    </tbody></table></div>`;
  }

  if (w.type === "top_ports") {
    const isPeak = o.kind === "port_peak";
    let list = [...(isPeak ? (d.top_peak || []) : (d.top_gb || []))];
    if (o.exclude_uplink) list = list.filter(x => !x.is_uplink && !x.is_lag);
    list = list.slice(0, o.limit || 8);
    if (!list.length) return `<div class="dash-empty-box">Chưa có dữ liệu Top cổng trong khung thời gian này.</div>`;
    const maxV = Math.max(1, ...list.map(x => isPeak ? x.peak_bps : x.total_bytes));
    return `<div class="tbl-wrap"><table><thead><tr><th>Cổng</th><th>${isPeak?"Peak bps":"Tổng lưu lượng"}</th><th style="width:110px;">Tỷ trọng</th></tr></thead><tbody>
      ${list.map(it => {
        const val = isPeak ? it.peak_bps : it.total_bytes;
        const pct = Math.min(100, Math.round(val * 100 / maxV));
        return `<tr style="cursor:pointer;" onclick="openPortMetricsModal(${it.device_id},${it.if_index})">
          <td><b>${esc(it.hostname)}</b> → <span class="mono" style="color:var(--accent);font-weight:700;">${esc(it.port_name)}</span>${it.description?`<div style="font-size:10.8px;color:var(--muted);">${esc(it.description)}</div>`:""}</td>
          <td class="mono" style="font-size:11.8px;"><b>${esc(isPeak ? formatBps(it.peak_bps) : formatBytes(it.total_bytes))}</b></td>
          <td><div class="bar-bg"><div class="bar-fill" style="width:${pct}%;"></div></div></td>
        </tr>`;
      }).join("")}</tbody></table></div>`;
  }

  if (w.type === "optical_dom") {
    let list = d.optical || [];
    if (o.only_issues) list = list.filter(x => (x.dom?.status || "ok") !== "ok");
    list = list.slice(0, o.limit || 10);
    if (!list.length) return `<div class="dash-empty-box">${o.only_issues?"✓ Không có module quang nào bị cảnh báo.":"Chưa có dữ liệu Optical DOM."}</div>`;
    return `<div class="tbl-wrap"><table><thead><tr><th>Cổng quang</th><th>Tx / Rx (dBm)</th><th>Temp</th><th>Trạng thái</th></tr></thead><tbody>
      ${list.map(x => {
        const dm = x.dom || {}, th = dm.thresholds || {};
        const rxCls = _domValCls(dm.rx_dbm, th.rx_lo_warn ?? -13, th.rx_lo_alarm ?? -17, th.rx_hi_warn ?? -0.5, th.rx_hi_alarm ?? 0.5);
        return `<tr style="cursor:pointer;" onclick="jumpToDiagPort(${x.device_id},'${x.role}',${x.if_index})">
          <td><b>${esc(x.hostname)}</b> → <span class="mono">${esc(x.port_name)}</span></td>
          <td class="mono" style="font-size:11.5px;">${dm.tx_dbm!==null?dm.tx_dbm.toFixed(1):"—"} / <b class="${rxCls}">${dm.rx_dbm!==null?dm.rx_dbm.toFixed(1):"—"}</b></td>
          <td class="mono">${dm.temp_c!==null?dm.temp_c.toFixed(0)+"°C":"—"}</td>
          <td>${diagBadgeHtml(dm.status)}</td>
        </tr>`;
      }).join("")}</tbody></table></div>`;
  }

  if (w.type === "pinned_port") {
    const tgt = o.target || "";
    const pObj = tgt ? (d.pinned_ports || {})[tgt] : null;
    if (!tgt || !pObj) {
      return `<div class="dash-empty-box">Chưa chọn cổng để ghim biểu đồ.<br><button class="btn btn-primary btn-sm" style="margin-top:8px;" onclick="openDashWidgetConfigModal('${w.id}')">Chọn cổng ngay</button></div>`;
    }
    const sm = pObj.summary || {};
    const kpiBar = o.show_kpi !== false ? `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:11.5px;margin-bottom:6px;">
      <span><b>${esc(pObj.hostname)}</b> → <span class="mono">${esc(pObj.port_name)}</span>${pObj.description?` (${esc(pObj.description)})`:""} ${pObj.oper_status===1?'<span class="badge b-active" style="font-size:10px;">Up</span>':'<span class="badge b-err" style="font-size:10px;">Down</span>'}</span>
      <span class="mono">↓ ${esc(formatBps(sm.in_avg))} (max ${esc(formatBps(sm.in_max))}) · ↑ ${esc(formatBps(sm.out_avg))}</span>
    </div>` : "";
    return `${kpiBar}<div id="dc_${w.id}" class="chart-svg-wrap" style="padding:5px;"></div>
      <div style="display:flex;justify-content:flex-end;gap:6px;margin-top:6px;">
        <button class="btn btn-sm" onclick="openPortMetricsModal(${pObj.device_id},${pObj.if_index},false)">Phóng to</button>
        <button class="btn btn-sm btn-danger" onclick="openPortMetricsModal(${pObj.device_id},${pObj.if_index},true)">Live 5s</button>
      </div>`;
  }

  if (w.type === "poll_status") {
    const ps = d.poll_state || {}, fs = d.fast_state || {}, ms = d.metrics_status || {}, logs = d.poll_logs || [];
    const logTbl = (o.show_logs !== false && logs.length)
      ? `<div class="tbl-wrap" style="margin-top:8px;"><table><thead><tr><th>Thời điểm</th><th>Trạng thái</th><th>Tóm tắt</th></tr></thead><tbody>
        ${logs.slice(0, 5).map(l => `<tr><td class="mono" style="font-size:11px;">${esc(l.finished_at||l.started_at)}</td>
          <td><span class="badge ${l.status==='ok'?'b-active':(l.status==='partial'?'b-recent':'b-err')}">${esc(l.status)}</span></td>
          <td style="font-size:11.5px;">${esc(l.summary)}</td></tr>`).join("")}</tbody></table></div>` : "";
    return `<div class="metrics-stat-grid" style="margin-bottom:0;">
      <div class="ms-box"><div class="ms-lbl">Quét chính (5p)</div><div class="ms-val" style="font-size:11.8px;">${ps.running?"Đang quét...":esc(ps.finished_at||"Sẵn sàng")}</div><div class="field-hint">${esc(ps.last_summary||"—")}</div></div>
      <div class="ms-box"><div class="ms-lbl">Fast Poll (60s)</div><div class="ms-val" style="font-size:11.8px;">${esc(fs.last_run_at||"Chờ chu kỳ")}</div><div class="field-hint">${esc(fs.last_summary||"—")}</div></div>
      <div class="ms-box"><div class="ms-lbl">Dung lượng metrics.db</div><div class="ms-val" style="font-size:13px;">${esc(formatBytes(ms.total_bytes||0))}</div><div class="field-hint">Raw: ${(ms.counts?.port_raw||0).toLocaleString("vi-VN")} mẫu cổng</div></div>
    </div>${logTbl}`;
  }

  if (w.type === "custom_note") {
    return `<div class="dash-note-box">${esc(o.text || "Bấm ⚙ Tùy chỉnh để nhập ghi chú vận hành...")}</div>`;
  }
  return `<div class="dash-empty-box">Widget không xác định (${esc(w.type)})</div>`;
}

function renderDashboardView() {
  const cfg = dashState.cfg, d = dashState.data;
  if (!cfg || !d) return;
  const rng = cfg.range || "24h", ar = Number(cfg.auto_refresh_sec || 0);
  const widgets = cfg.widgets || [];
  const layOpts = (dashState.layouts || []).map(l => `<option value="${l.id}" ${l.id===dashState.activeLayoutId?"selected":""}>${esc(l.name)}${l.is_default?" ★":""}</option>`).join("");

  const cardsHtml = widgets.length ? widgets.map((w, idx) => {
    const span = [4, 6, 8, 12].includes(Number(w.span)) ? Number(w.span) : 6;
    const ctrlBar = dashState.editMode ? `<div class="dash-wctrl">
      <button class="dash-span-pill ${span===4?'on':''}" onclick="setDashWidgetSpan('${w.id}',4)" title="1/3 hàng">1/3</button>
      <button class="dash-span-pill ${span===6?'on':''}" onclick="setDashWidgetSpan('${w.id}',6)" title="1/2 hàng">1/2</button>
      <button class="dash-span-pill ${span===8?'on':''}" onclick="setDashWidgetSpan('${w.id}',8)" title="2/3 hàng">2/3</button>
      <button class="dash-span-pill ${span===12?'on':''}" onclick="setDashWidgetSpan('${w.id}',12)" title="Toàn hàng">Full</button>
      <button class="btn btn-sm" style="padding:1px 6px;" ${idx===0?"disabled":""} onclick="moveDashWidget('${w.id}',-1)" title="Dịch lên / trái">←</button>
      <button class="btn btn-sm" style="padding:1px 6px;" ${idx===widgets.length-1?"disabled":""} onclick="moveDashWidget('${w.id}',1)" title="Dịch xuống / phải">→</button>
      <button class="btn btn-sm" style="padding:1px 6px;" onclick="openDashWidgetConfigModal('${w.id}')" title="Tùy chỉnh thông tin widget">&#9881;</button>
      <button class="btn btn-sm btn-danger" style="padding:1px 6px;" onclick="removeDashWidget('${w.id}')" title="Gỡ widget">×</button>
    </div>` : `<div class="dash-wctrl"><button class="btn btn-sm" style="padding:1px 6px;opacity:.7;" onclick="openDashWidgetConfigModal('${w.id}')" title="Tùy chỉnh widget này">&#9881;</button></div>`;

    return `<div id="dw_${w.id}" class="dash-card span-${span} ${dashState.editMode?'editing':''}"
      draggable="${dashState.editMode?'true':'false'}"
      ondragstart="onDashDragStart(event,'${w.id}')" ondragover="onDashDragOver(event,'${w.id}')"
      ondragleave="onDashDragLeave(event)" ondrop="onDashDrop(event,'${w.id}')" ondragend="onDashDragEnd(event)">
      <div class="dash-whdr">
        <div class="dash-wtitle">${dashState.editMode?'<span class="dash-drag-handle" title="Kéo thả để sắp xếp">&#9776;</span>':""}<span>${esc(w.title || w.type)}</span></div>
        ${ctrlBar}
      </div>
      <div class="dash-wbody">${renderDashWidgetInner(w, d)}</div>
    </div>`;
  }).join("") : `<div class="card" style="grid-column:span 12;text-align:center;padding:36px;color:var(--muted);">Dashboard này chưa có widget nào.<br><button class="btn btn-primary" style="margin-top:10px;" onclick="openDashAddWidgetModal()">+ Thêm Widget đầu tiên</button></div>`;

  document.getElementById("mainContent").innerHTML = `
    <div class="card" style="padding:10px 14px;margin-bottom:12px;">
      <div class="dash-toolbar">
        <div class="dash-tb-left">
          <select class="dash-sel" onchange="switchDashLayout(this.value)" title="Chuyển trang Dashboard">${layOpts}</select>
          <div class="rng-group">
            ${["1h","6h","24h","7d","30d"].map(r => `<button class="rng-btn ${rng===r?'active':''}" onclick="setDashRange('${r}')">${r}</button>`).join("")}
          </div>
          <select class="dash-sel" style="font-weight:500;font-size:12px;" onchange="setDashAutoRefresh(this.value)" title="Tự động cập nhật dữ liệu">
            <option value="0" ${ar===0?"selected":""}>Tự làm mới: Tắt</option>
            <option value="30" ${ar===30?"selected":""}>Tự làm mới: 30s</option>
            <option value="60" ${ar===60?"selected":""}>Tự làm mới: 60s</option>
            <option value="300" ${ar===300?"selected":""}>Tự làm mới: 5p</option>
          </select>
          <span id="dashSaveStatus" style="font-size:11.5px;color:var(--muted);">Cập nhật: <b class="mono">${esc(d.updated_at||"")}</b></span>
        </div>
        <div class="dash-tb-right">
          <button class="btn btn-sm" onclick="loadDashboardDataOnly(false)">↻ Làm mới</button>
          <button class="btn btn-primary btn-sm" onclick="openDashAddWidgetModal()">+ Thêm Widget</button>
          <button class="btn btn-sm ${dashState.editMode?'btn-primary':''}" onclick="toggleDashEditMode()">${dashState.editMode?'&#10003; Xong':'&#9998; Tùy chỉnh'}</button>
        </div>
      </div>
    </div>
    ${dashState.editMode ? `<div class="dash-edit-banner">
      <span>Đang ở chế độ <b>Tùy chỉnh Dashboard</b> — kéo thả widget để đổi thứ tự, bấm <b>1/3 · 1/2 · 2/3 · Full</b> để đổi kích thước, bấm <b>&#9881;</b> để tùy chỉnh cột/bộ lọc từng widget (tự lưu).</span>
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <button class="btn btn-sm" onclick="createNewDashLayout()">+ Tạo trang mới</button>
        <button class="btn btn-sm" onclick="renameActiveDashLayout()">Đổi tên</button>
        ${!dashState.isDefault?`<button class="btn btn-sm" onclick="setActiveDashDefault()">★ Đặt mặc định</button>`:""}
        <button class="btn btn-sm" onclick="resetActiveDashLayout()">↺ Mặc định</button>
        ${(dashState.layouts||[]).length>1?`<button class="btn btn-sm btn-danger" onclick="deleteActiveDashLayout()">Xóa trang</button>`:""}
      </div>
    </div>` : ""}
    <div class="dash-grid">${cardsHtml}</div>`;

  widgets.forEach(w => {
    const o = w.options || {};
    if (w.type === "wan_chart") {
      const wanRes = d.wan || { wans: [], total_points: [] };
      const tsSet = new Set((wanRes.total_points || []).map(p => p.ts));
      wanRes.wans.forEach(wn => (wn.points || []).forEach(p => tsSet.add(p.ts)));
      const tsArr = [...tsSet].sort((a, b) => a - b);
      const totM = {}; (wanRes.total_points || []).forEach(p => totM[p.ts] = p);
      const wMaps = wanRes.wans.map(wn => { const m = {}; (wn.points || []).forEach(p => m[p.ts] = p); return m; });
      const pts = tsArr.map(t => {
        const obj = { ts: t, tot_in: totM[t]?.in_avg ?? null, tot_out: totM[t]?.out_avg ?? null };
        wanRes.wans.forEach((wn, i) => { obj["w" + i] = wMaps[i][t]?.in_avg ?? null; });
        return obj;
      });
      const series = [{ key: "tot_in", label: "Tổng Download", color: "#73BF69", width: 2.2 }];
      if (o.show_upload !== false) series.push({ key: "tot_out", label: "Tổng Upload", color: "#5794F2", width: 1.7, area: !!o.mirror, neg: !!o.mirror });
      wanRes.wans.forEach((wn, i) => series.push({ key: "w" + i, label: wn.label + " (In)", color: CHART_COLORS[(i + 2) % CHART_COLORS.length], width: 1.3, area: false }));
      renderInteractiveChart("dc_" + w.id, { points: pts, height: 225, mirror: !!o.mirror, series, fmtY: v => formatBps(Math.abs(v)), hintText: `Khung ${rng}` });
    } else if (w.type === "pinned_port" && o.target && (d.pinned_ports || {})[o.target]) {
      const pObj = d.pinned_ports[o.target];
      renderInteractiveChart("dc_" + w.id, {
        points: pObj.points || [], height: 215, mirror: !!o.mirror, statusStrip: true,
        ceiling: pObj.speed_mbps ? pObj.speed_mbps * 1e6 : 0, fmtY: v => formatBps(Math.abs(v)),
        hintText: `${pObj.source} · ${rng}`,
        series: [
          { key: "in_avg", peakKey: "in_max", label: "Download (In)", color: "#73BF69" },
          { key: "out_avg", peakKey: "out_max", label: "Upload (Out)", color: "#5794F2", neg: !!o.mirror },
        ],
      });
    }
  });
}

