/* Network Manager v3.1 — Report Builder Module (Route: /reports) */
/* ==================== TAB: BÁO CÁO TỔNG QUAN & TÙY BIẾN MẪU (v2.14) ==================== */
const _V214_CANON_SECTIONS = [
  { id: "kpi", title: "1. Tóm tắt điều hành (Executive KPI)", enabled: true },
  { id: "topology", title: "2. Mô hình kết nối mạng (Network Topology)", enabled: true },
  { id: "wan", title: "3. Hiệu năng & Độ ổn định đường truyền Internet (WAN)", enabled: true },
  { id: "vpn", title: "4. Trạng thái & Lưu lượng hầm VPN chi nhánh (Site-to-Site)", enabled: true },
  { id: "health", title: "5. Sức khỏe, Độ ổn định & Phát hiện Reboot thiết bị", enabled: true },
  { id: "top_ports", title: "6. Phân tích lưu lượng: Đường trục (% bão hòa) & Top cổng đầu cuối", enabled: true },
  { id: "capacity", title: "7. Quy hoạch cổng, Switch sắp đầy & Dấu chân đầu cuối", enabled: true },
  { id: "diagnostics", title: "8. Chẩn đoán Lỗi gói tin & Tầng vật lý (L1/L2)", enabled: true },
  { id: "optical", title: "9. Giám sát Công suất quang SFP / SFP+ (Optical DOM)", enabled: true },
  { id: "inventory", title: "10. Kiểm kê tài sản thiết bị mạng (Inventory)", enabled: false },
  { id: "notes", title: "11. Nhận xét & Kế hoạch kỳ tới", enabled: true },
];
function _reportPresetCfg(kind = "tech") {
  if (kind === "exec") {
    return {
      title: "BÁO CÁO QUẢN TRỊ HẠ TẦNG MẠNG (BAN LÃNH ĐẠO)",
      org: "Phòng Hạ tầng CNTT",
      author: "IT Systems",
      range: "30d", from_date: "", to_date: "", location_filter: "", top_limit: 5,
      topo_mode: "compact", topo_show_wan: true,
      notes: "Tổng hợp tình trạng sẵn sàng hệ thống, mô hình kết nối, hiệu năng đường truyền Internet giờ hành chính, kết nối VPN chi nhánh và năng lực cổng trống toàn văn phòng.",
      sections: [
        { id: "kpi", title: "1. Chỉ số tổng quan hệ thống", enabled: true },
        { id: "topology", title: "2. Mô hình hạ tầng mạng hiện tại", enabled: true },
        { id: "wan", title: "3. Hiệu năng & Độ ổn định đường truyền Internet (WAN)", enabled: true },
        { id: "vpn", title: "4. Kết nối VPN chi nhánh (Site-to-Site)", enabled: true },
        { id: "capacity", title: "5. Quy hoạch cổng & Cảnh báo mở rộng theo tầng", enabled: true },
        { id: "diagnostics", title: "6. Cảnh báo sự cố cần lưu ý", enabled: true },
        { id: "health", title: "7. Sức khỏe thiết bị", enabled: false },
        { id: "top_ports", title: "8. Phân tích lưu lượng Uplink & Access", enabled: false },
        { id: "optical", title: "9. Công suất quang SFP", enabled: false },
        { id: "inventory", title: "10. Kiểm kê tài sản thiết bị", enabled: false },
        { id: "notes", title: "11. Đề xuất & Kế hoạch kỳ tới", enabled: true },
      ],
    };
  }
  return {
    title: "BÁO CÁO KỸ THUẬT VẬN HÀNH HẠ TẦNG MẠNG",
    org: "Phòng Hạ tầng CNTT / Hệ thống Mạng",
    author: "IT Systems & Network Admin",
    range: "7d", from_date: "", to_date: "", location_filter: "", top_limit: 10,
    topo_mode: "compact", topo_show_wan: true,
    notes: "Hệ thống mạng vận hành ổn định trong kỳ báo cáo. Rà soát các thiết bị vừa khởi động lại, đường trục tải đỉnh >70%, cảnh báo L1/L2 và suy hao quang DOM (nếu có) trong khung bảo trì định kỳ.",
    sections: _V214_CANON_SECTIONS.map(x => ({ ...x })),
  };
}
function _defaultReportCfg() { return _reportPresetCfg("tech"); }
function _ensureV214ReportCfg(cfg) {
  const c = cfg ? JSON.parse(JSON.stringify(cfg)) : _defaultReportCfg();
  if (!c.topo_mode) c.topo_mode = "compact";
  if (c.topo_show_wan === undefined) c.topo_show_wan = true;
  if (!Array.isArray(c.sections)) c.sections = _V214_CANON_SECTIONS.map(x => ({ ...x }));
  const have = new Set(c.sections.map(s => s.id));
  const insertAfter = (afterId, item) => {
    const idx = c.sections.findIndex(s => s.id === afterId);
    if (idx >= 0) c.sections.splice(idx + 1, 0, item);
    else c.sections.unshift(item);
  };
  if (!have.has("topology")) insertAfter("kpi", { id: "topology", title: "Mô hình kết nối mạng (Network Topology)", enabled: true });
  if (!have.has("vpn")) insertAfter("wan", { id: "vpn", title: "Trạng thái & Lưu lượng hầm VPN chi nhánh (Site-to-Site)", enabled: true });
  if (!have.has("inventory")) {
    const nIdx = c.sections.findIndex(s => s.id === "notes");
    const invItem = { id: "inventory", title: "Kiểm kê tài sản thiết bị mạng (Inventory)", enabled: false };
    if (nIdx >= 0) c.sections.splice(nIdx, 0, invItem); else c.sections.push(invItem);
  }
  return c;
}
function applyReportPreset(kind) {
  reportState.cfg = _reportPresetCfg(kind);
  reportState.templateName = kind === "exec" ? "Báo cáo Quản trị (Gửi Lãnh đạo)" : "Báo cáo Kỹ thuật (Vận hành chi tiết)";
  generateReportNow();
}
async function loadReportTab() {
  const mc = document.getElementById("mainContent");
  mc.innerHTML = `<div class="card" style="text-align:center;color:var(--muted);padding:32px;">Đang khởi tạo trình tạo Báo cáo...</div>`;
  try {
    const tRes = await api("/api/reports/templates");
    reportState.templates = tRes.templates || [];
    if (!reportState.cfg) {
      const def = reportState.templates.find(t => t.is_default) || reportState.templates[0];
      if (def) {
        reportState.activeTemplateId = def.id; reportState.templateName = def.name; reportState.isDefault = !!def.is_default;
        reportState.cfg = _ensureV214ReportCfg(def.config);
      } else {
        reportState.activeTemplateId = 0; reportState.cfg = _defaultReportCfg();
      }
    }
    await generateReportNow();
  } catch (e) {
    mc.innerHTML = `<div class="alert-box">Lỗi tải tab Báo cáo: ${esc(e.message)}</div>`;
  }
}
async function selectReportTemplate(idVal) {
  const id = parseInt(idVal || "0", 10);
  const t = reportState.templates.find(x => x.id === id);
  if (!t) return;
  reportState.activeTemplateId = t.id; reportState.templateName = t.name; reportState.isDefault = !!t.is_default;
  reportState.cfg = _ensureV214ReportCfg(t.config);
  await generateReportNow();
}
function syncReportFormToCfg() {
  if (!reportState.cfg) return;
  const g = id => document.getElementById(id);
  if (g("rpTitle")) reportState.cfg.title = g("rpTitle").value;
  if (g("rpOrg")) reportState.cfg.org = g("rpOrg").value;
  if (g("rpAuthor")) reportState.cfg.author = g("rpAuthor").value;
  if (g("rpRange")) reportState.cfg.range = g("rpRange").value;
  if (g("rpFrom")) reportState.cfg.from_date = g("rpFrom").value;
  if (g("rpTo")) reportState.cfg.to_date = g("rpTo").value;
  if (g("rpLoc")) reportState.cfg.location_filter = g("rpLoc").value;
  if (g("rpTop")) reportState.cfg.top_limit = parseInt(g("rpTop").value || "10", 10);
  if (g("rpTopoMode")) reportState.cfg.topo_mode = g("rpTopoMode").value;
  if (g("rpTopoWan")) reportState.cfg.topo_show_wan = g("rpTopoWan").checked;
  if (g("rpNotes")) reportState.cfg.notes = g("rpNotes").value;
  if (g("rpTplName")) reportState.templateName = g("rpTplName").value;
}
function toggleReportSection(idx, ck) {
  syncReportFormToCfg();
  if (reportState.cfg.sections[idx]) reportState.cfg.sections[idx].enabled = ck;
  renderReportPreviewOnly();
}
function updateReportSectionTitle(idx, val) {
  if (reportState.cfg.sections[idx]) reportState.cfg.sections[idx].title = val;
  renderReportPreviewOnly();
}
function updateCustomSectionBody(idx, val) {
  if (reportState.cfg.sections[idx]) reportState.cfg.sections[idx].body = val;
  renderReportPreviewOnly();
}
function moveReportSection(idx, dir) {
  syncReportFormToCfg();
  const arr = reportState.cfg.sections, j = idx + dir;
  if (j < 0 || j >= arr.length) return;
  [arr[idx], arr[j]] = [arr[j], arr[idx]];
  renderReportView();
}
function addCustomReportSection() {
  syncReportFormToCfg();
  const name = prompt("Nhập tiêu đề mục tùy biến muốn thêm vào báo cáo (VD: Sự cố đã xử lý trong tháng):", "Mục bổ sung");
  if (!name || !name.trim()) return;
  reportState.cfg.sections.push({ id: "custom_" + Date.now(), title: name.trim(), enabled: true, custom: true, body: "Nhập nội dung chi tiết cho mục này..." });
  renderReportView();
}
function removeReportSection(idx) {
  syncReportFormToCfg();
  reportState.cfg.sections.splice(idx, 1);
  renderReportView();
}
async function generateReportNow() {
  syncReportFormToCfg();
  reportState.loading = true;
  try {
    reportState.data = await api("/api/reports/generate", { method: "POST", body: JSON.stringify(reportState.cfg) });
  } catch (e) {
    alert("Lỗi tạo báo cáo: " + e.message);
  } finally {
    reportState.loading = false;
  }
  renderReportView();
}
async function saveReportTemplate(asNew = false) {
  syncReportFormToCfg();
  let nm = (reportState.templateName || "").trim();
  if (asNew) {
    const p = prompt("Nhập tên mẫu báo cáo mới:", nm ? nm + " (Bản sao)" : "Mẫu báo cáo mới");
    if (!p || !p.trim()) return;
    nm = p.trim();
  }
  if (!nm) { alert("Vui lòng nhập tên mẫu báo cáo."); return; }
  try {
    const res = await api("/api/reports/templates", {
      method: "POST",
      body: JSON.stringify({ id: asNew ? 0 : reportState.activeTemplateId, name: nm, is_default: reportState.isDefault, config: reportState.cfg }),
    });
    const tRes = await api("/api/reports/templates");
    reportState.templates = tRes.templates || [];
    reportState.activeTemplateId = res.id; reportState.templateName = nm;
    renderReportView();
    const m = document.getElementById("rpMsg"); if (m) m.innerHTML = `<div class="msg-ok">${esc(res.message)}</div>`;
  } catch (e) { alert(e.message); }
}
async function deleteReportTemplate() {
  if (!reportState.activeTemplateId) return;
  if (!confirm(`Xóa mẫu báo cáo "${reportState.templateName}"?`)) return;
  try {
    await api("/api/reports/templates/" + reportState.activeTemplateId, { method: "DELETE" });
    const tRes = await api("/api/reports/templates");
    reportState.templates = tRes.templates || [];
    const first = reportState.templates[0];
    if (first) { reportState.activeTemplateId = first.id; reportState.templateName = first.name; reportState.cfg = _ensureV214ReportCfg(first.config); }
    else { reportState.activeTemplateId = 0; reportState.templateName = "Báo cáo mới"; reportState.cfg = _defaultReportCfg(); }
    await generateReportNow();
  } catch (e) { alert(e.message); }
}
function _fmtPeakTimeShort(ts) {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  const p = n => String(n).padStart(2, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())} ${p(d.getDate())}/${p(d.getMonth() + 1)}`;
}
function _buildStaticWanSvgForReport(wanRes) {
  const pts = wanRes?.total_points || [];
  if (pts.length < 2) return `<div style="font-size:12px;color:#64748b;padding:10px 0;">Chưa đủ mẫu dữ liệu WAN để vẽ biểu đồ trong kỳ này.</div>`;
  const W = 860, H = 190, pl = 64, pr = 16, pt = 14, pb = 26, cw = W - pl - pr, ch = H - pt - pb;
  const maxV = niceMaxVal(Math.max(...pts.map(p => Math.max(p.in_avg || 0, p.out_avg || 0)), 1000));
  const t0 = pts[0].ts, t1 = Math.max(t0 + 1, pts[pts.length - 1].ts), dur = Math.max(60, t1 - t0);
  const sx = t => pl + ((t - t0) / (t1 - t0)) * cw;
  const sy = v => pt + ch - (v / maxV) * ch;
  const mkPath = k => pts.map((p, i) => `${i===0?"M":"L"} ${sx(p.ts).toFixed(1)} ${sy(p[k]||0).toFixed(1)}`).join(" ");
  const dIn = mkPath("in_avg"), dOut = mkPath("out_avg");
  const areaIn = `${dIn} L ${sx(t1).toFixed(1)},${(pt+ch).toFixed(1)} L ${sx(t0).toFixed(1)},${(pt+ch).toFixed(1)} Z`;
  let grid = "";
  [maxV, maxV * 0.5, 0].forEach(v => {
    const yy = sy(v).toFixed(1);
    grid += `<line x1="${pl}" y1="${yy}" x2="${W-pr}" y2="${yy}" stroke="#e2e8f0" stroke-dasharray="3 3"/><text x="${pl-6}" y="${Number(yy)+3.5}" text-anchor="end" font-size="9.5" fill="#64748b" font-family="monospace">${esc(formatBps(v))}</text>`;
  });
  for (let i = 0; i <= 4; i++) {
    const tv = t0 + (i / 4) * (t1 - t0);
    grid += `<text x="${sx(tv).toFixed(1)}" y="${H-6}" text-anchor="${i===0?'start':(i===4?'end':'middle')}" font-size="9" fill="#64748b" font-family="monospace">${esc(fmtShortTime(tv, dur))}</text>`;
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;border:1px solid #e2e8f0;border-radius:6px;background:#fff;margin-bottom:10px;">
    <rect width="${W}" height="${H}" fill="#fff"/>${grid}
    <path d="${areaIn}" fill="#16a34a" fill-opacity="0.12"/>
    <path d="${dIn}" fill="none" stroke="#16a34a" stroke-width="1.9"/>
    <path d="${dOut}" fill="none" stroke="#2563eb" stroke-width="1.5"/>
    <text x="${W-pr}" y="12" text-anchor="end" font-size="9.5" fill="#334155">● Xanh: Tổng Download   ● Dương: Tổng Upload</text>
  </svg>`;
}
function _buildStaticTopologySvgForReport(tData, topoMode = "compact", showWan = true) {
  if (!tData || !(tData.nodes || []).length) {
    return `<div style="font-size:12px;color:#64748b;padding:10px 0;">Chưa có dữ liệu sơ đồ mạng để nhúng vào báo cáo.</div>`;
  }
  const prev = { topoData, topoPos, topoShowBw, topoShowMembers, topoShowWan, topoShowAp, topoShowNas, topoCurved };
  try {
    topoData = tData;
    topoShowBw = (topoMode === "full");
    topoShowMembers = (topoMode === "full");
    topoShowWan = (showWan !== false);
    topoShowAp = false;
    topoShowNas = false;
    topoCurved = false;
    computeTopoPositions(false);
    const nodes = topoVisibleNodes();
    const links = topoVisibleLinks();
    const zones = computeTopoZones();
    if (!zones.length) return `<div style="font-size:12px;color:#64748b;">Không có thiết bị hiển thị trong sơ đồ.</div>`;
    const geom = computeLinkGeometry(links, nodes);

    const minX = Math.floor(Math.min(...zones.map(z => z.x)) - 26);
    const minY = Math.floor(Math.min(...zones.map(z => z.y)) - 30);
    const maxX = Math.ceil(Math.max(...zones.map(z => z.x + z.w)) + 26);
    const maxY = Math.ceil(Math.max(...zones.map(z => z.y + z.h)) + 26);
    const w = Math.max(400, maxX - minX), ht = Math.max(240, maxY - minY);

    const zonesHtml = zones.map(z => {
      const fc = z.isWan ? "#f0f9ff" : "#ffffff", sc = z.isWan ? "#7dd3fc" : "#94a3b8";
      const bf = z.isWan ? "#e0f2fe" : "#f1f5f9", bt = z.isWan ? "#0369a1" : "#334155";
      const lbl = z.name.toUpperCase();
      const bw = Math.max(92, lbl.length * 6.4 + 20);
      return `<g><rect x="${z.x}" y="${z.y}" width="${z.w}" height="${z.h}" rx="14" fill="${fc}" fill-opacity="0.78" stroke="${sc}" stroke-width="1.5" stroke-dasharray="8 6"/>
        <rect x="${z.x + 14}" y="${z.y - 11}" width="${bw}" height="22" rx="11" fill="${bf}" stroke="${sc}" stroke-width="1"/>
        <text x="${z.x + 14 + bw / 2}" y="${z.y + 3.5}" text-anchor="middle" font-size="10.2" font-weight="700" fill="${bt}" font-family="-apple-system,Segoe UI,Roboto,sans-serif">${esc(lbl)}</text></g>`;
    }).join("");

    let linksHtml = "", labelsHtml = "";
    links.forEach(l => {
      const g = geom[l.link_key]; if (!g) return;
      const col = topoLinkColor(l), sw = topoLinkWidth(l);
      const dash = l.status === "unknown" ? 'stroke-dasharray="6 5"' : "";
      linksHtml += `<path d="${g.pathD}" fill="none" stroke="${col}" stroke-width="${sw}" stroke-linecap="round" ${dash}/>`;
      const borderCol = l.status === "down" ? "#fca5a5" : (l.status === "degraded" || l.util_pct >= 75 ? "#fcd34d" : (l.status === "up" ? "#86efac" : "#cbd5e1"));
      const lineYs = g.lines.length === 3 ? [-11, 2.5, 16] : (g.lines.length === 2 ? [-5.5, 8.5] : [3.2]);
      const textsSvg = g.lines.map((ln, idx) => {
        const colTxt = ln.kind === "title" ? "#0f172a" : (ln.kind === "members" ? "#475569" : (ln.kind === "down" ? "#b91c1c" : "#15803d"));
        const fsz = ln.kind === "title" ? "9.4" : (ln.kind === "members" ? "8.3" : "8.7");
        return `<text x="${g.lx}" y="${g.ly + lineYs[idx]}" text-anchor="middle" font-size="${fsz}" font-weight="${ln.kind==='title'?'700':'600'}" fill="${colTxt}" font-family="ui-monospace,Consolas,monospace">${esc(ln.text)}</text>`;
      }).join("");
      labelsHtml += `<g filter="url(#cardShadow)"><rect x="${g.lx - g.w / 2}" y="${g.ly - g.h / 2}" width="${g.w}" height="${g.h}" rx="6" fill="#ffffff" fill-opacity="0.97" stroke="${borderCol}" stroke-width="1.15"/>${textsSvg}</g>`;
    });

    const nodesHtml = nodes.map(n => {
      const p = topoPos[n.key]; if (!p) return "";
      const labelW = Math.max(94, Math.max(n.hostname.length * 6.0, (n.ip || "").length * 5.4) + 20);
      const cardH = n.ip ? 36 : 23;
      return `<g transform="translate(${p.x},${p.y})">${topoNodeIconSvg(n)}
        <rect x="${-labelW / 2}" y="22" width="${labelW}" height="${cardH}" rx="7" fill="#ffffff" fill-opacity="0.97" stroke="#cbd5e1" stroke-width="1"/>
        <text x="0" y="36" text-anchor="middle" font-size="10.4" font-weight="700" fill="#0f172a" font-family="Segoe UI,-apple-system,Roboto,sans-serif">${esc(n.hostname)}</text>
        ${n.ip ? `<text x="0" y="49.5" text-anchor="middle" font-size="8.9" fill="#64748b" font-family="ui-monospace,Consolas,monospace">${esc(n.ip)}</text>` : ""}
      </g>`;
    }).join("");

    const rawSvg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${minX} ${minY} ${w} ${ht}" style="width:100%;height:auto;max-height:560px;display:block;background:#f8fafc;">
      ${topoDefsSvg()}
      <rect x="${minX}" y="${minY}" width="${w}" height="${ht}" fill="#f8fafc"/>
      <rect x="${minX}" y="${minY}" width="${w}" height="${ht}" fill="url(#topoDotGrid)"/>
      ${zonesHtml}${linksHtml}${labelsHtml}${nodesHtml}
    </svg>`;
    const safeSvg = rawSvg
      .replace(/id="(topoDotGrid|nodeShadow|cardShadow|fwCardGrad|fwWallGrad|fwTopGrad|fwFlameOut|fwFlameIn|coreTopGrad|coreBodyGrad|distTopGrad|distBodyGrad|accTopGrad|accBodyGrad|apBodyGrad|nasBodyGrad|cloudGrad)"/g, 'id="rpt_$1"')
      .replace(/url\(#(topoDotGrid|nodeShadow|cardShadow|fwCardGrad|fwWallGrad|fwTopGrad|fwFlameOut|fwFlameIn|coreTopGrad|coreBodyGrad|distTopGrad|distBodyGrad|accTopGrad|accBodyGrad|apBodyGrad|nasBodyGrad|cloudGrad)\)/g, 'url(#rpt_$1)');
    const devCnt = nodes.filter(n => n.role !== "wan").length;
    const wanCnt = nodes.filter(n => n.role === "wan").length;
    const lanLinks = links.filter(l => !l.is_wan).length;
    return `<div class="rpt-topo-box">${safeSvg}
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-top:6px;padding:0 4px;font-size:11px;color:#475569;">
        <span><b>${devCnt}</b> thiết bị · <b>${lanLinks}</b> liên kết nội bộ${showWan ? ` · <b>${wanCnt}</b> đường WAN` : ""} (${topoMode === "full" ? "Đầy đủ băng thông & thành viên LAG" : "Chế độ gọn in báo cáo"})</span>
        <span>● <span style="color:#16a34a;font-weight:700;">Xanh</span>: Up &nbsp; ● <span style="color:#d97706;font-weight:700;">Vàng</span>: Tải cao/Suy giảm &nbsp; ● <span style="color:#dc2626;font-weight:700;">Đỏ</span>: Down</span>
      </div></div>`;
  } finally {
    topoData = prev.topoData; topoPos = prev.topoPos; topoShowBw = prev.topoShowBw;
    topoShowMembers = prev.topoShowMembers; topoShowWan = prev.topoShowWan; topoShowAp = prev.topoShowAp; topoShowNas = prev.topoShowNas; topoCurved = prev.topoCurved;
  }
}
function buildReportPaperHtml() {
  const cfg = reportState.cfg || _defaultReportCfg(), d = reportState.data;
  if (!d) return `<div style="padding:24px;text-align:center;color:var(--muted);">Chưa có dữ liệu báo cáo.</div>`;
  const k = d.kpi || {}, fp = d.footprint || {};
  const secHtml = (cfg.sections || []).filter(s => s.enabled).map(s => {
    if (s.custom) return `<div class="rpt-sec"><h3 class="rpt-sec-h">${esc(s.title)}</h3><div class="rpt-note-box">${esc(s.body || "")}</div></div>`;
    if (s.id === "kpi") {
      const bizTxt = (k.wan_biz_down !== null && k.wan_biz_down !== undefined)
        ? `Giờ HC: ↓${formatBps(k.wan_biz_down)} / ↑${formatBps(k.wan_biz_up)}`
        : `↓${formatBytes(k.wan_down_bytes)} · ↑${formatBytes(k.wan_up_bytes)}`;
      return `<div class="rpt-sec"><h3 class="rpt-sec-h">${esc(s.title)}</h3><div class="rpt-kpi-grid">
        <div class="rpt-kpi"><div class="rpt-kpi-l">Thiết bị &amp; Sẵn sàng</div><div class="rpt-kpi-v" style="color:${k.avg_online_pct>=99?'#15803d':'#b45309'};">${k.avg_online_pct}%</div><div class="rpt-kpi-s">${k.gateway_count} FW · ${k.switch_count} SW${k.ap_monitored>0?` · ${k.ap_monitored} AP`:""}${k.nas_monitored>0?` · ${k.nas_monitored} NAS`:""}${k.rebooted_count>0?` · <b style="color:#b45309;">${k.rebooted_count} reboot</b>`:""}</div></div>
        <div class="rpt-kpi"><div class="rpt-kpi-l">Cổng mạng sử dụng</div><div class="rpt-kpi-v">${k.ports_active}/${k.ports_total}</div><div class="rpt-kpi-s">${k.ports_util_pct}% · Trống ${k.ports_unused}${k.switches_over_80>0?` · <b style="color:#b91c1c;">${k.switches_over_80} SW ≥80%</b>`:""}</div></div>
        <div class="rpt-kpi"><div class="rpt-kpi-l">Lưu lượng WAN (${k.wan_count} line)</div><div class="rpt-kpi-v">${esc(formatBytes((k.wan_down_bytes||0)+(k.wan_up_bytes||0)))}</div><div class="rpt-kpi-s">${esc(bizTxt)}</div></div>
        <div class="rpt-kpi"><div class="rpt-kpi-l">Độ ổn định WAN / VPN</div><div class="rpt-kpi-v" style="color:${(k.wan_down_events>0 || (k.vpn_total>0 && k.vpn_up<k.vpn_total))?'#b45309':'#15803d'};">${k.vpn_up || 0}/${k.vpn_total || 0} VPN</div><div class="rpt-kpi-s">WAN rớt: <b>${k.wan_down_events || 0}</b> lần trong kỳ</div></div>
        <div class="rpt-kpi"><div class="rpt-kpi-l">Cảnh báo L1/L2</div><div class="rpt-kpi-v" style="color:${k.diag_issues>0?'#b91c1c':'#15803d'};">${k.diag_issues}</div><div class="rpt-kpi-s">Cổng cần kiểm tra</div></div>
        <div class="rpt-kpi"><div class="rpt-kpi-l">Quang SFP (DOM)</div><div class="rpt-kpi-v">${k.optical_total}</div><div class="rpt-kpi-s">Cảnh báo: ${k.optical_issues} · ${fp.ap_total||0} AP · ${fp.arp_total||0} IP</div></div>
      </div></div>`;
    }
    if (s.id === "topology") {
      return `<div class="rpt-sec"><h3 class="rpt-sec-h">${esc(s.title)}</h3>${_buildStaticTopologySvgForReport(d.topology, cfg.topo_mode || "compact", cfg.topo_show_wan !== false)}</div>`;
    }
    if (s.id === "wan") {
      const ws = d.wan?.wans || [], tex = d.wan?.total_extra || {};
      const bizBanner = (tex.biz_in_avg !== null && tex.biz_in_avg !== undefined)
        ? `<div class="rpt-fp-strip"><span class="rpt-fp-pill"><b>Giờ hành chính (08:00–17:30, T2–T6):</b> ↓ ${esc(formatBps(tex.biz_in_avg))} / ↑ ${esc(formatBps(tex.biz_out_avg))}</span><span class="rpt-fp-pill"><b>Đỉnh tổng Download:</b> ${esc(formatBps(d.wan?.total_summary?.in_max||0))}${tex.in_max_ts ? " (" + esc(_fmtPeakTimeShort(tex.in_max_ts)) + ")" : ""}</span><span class="rpt-fp-pill"><b>Đỉnh tổng Upload:</b> ${esc(formatBps(d.wan?.total_summary?.out_max||0))}${tex.out_max_ts ? " (" + esc(_fmtPeakTimeShort(tex.out_max_ts)) + ")" : ""}</span></div>` : "";
      return `<div class="rpt-sec"><h3 class="rpt-sec-h">${esc(s.title)}</h3>
        ${bizBanner}${_buildStaticWanSvgForReport(d.wan)}
        <table><thead><tr><th>Đường WAN</th><th>IP / Tốc độ</th><th>TB Giờ HC (08h-17h30)</th><th>TB / P95 (24/7)</th><th>Đỉnh (Peak / % bão hòa)</th><th>Tổng Down / Up</th><th>Ổn định (Uptime / Rớt)</th></tr></thead><tbody>
        ${ws.length ? ws.map(w => {
          const ex = w.extra || {};
          const bizCell = (ex.biz_in_avg !== null && ex.biz_in_avg !== undefined) ? `↓${formatBps(ex.biz_in_avg)}<br>↑${formatBps(ex.biz_out_avg)}` : "—";
          const pkUtil = ex.peak_util_pct !== null && ex.peak_util_pct !== undefined ? ` <b style="color:${ex.peak_util_pct>=80?'#b91c1c':(ex.peak_util_pct>=60?'#b45309':'#15803d')};">(${ex.peak_util_pct}%)</b>` : "";
          const pkWhen = ex.peak_ts ? `<div style="font-size:10.5px;color:#64748b;">lúc ${esc(_fmtPeakTimeShort(ex.peak_ts))}</div>` : "";
          const stabCls = ex.down_events > 0 ? "color:#b45309;font-weight:700;" : "color:#15803d;";
          return `<tr><td><b>${esc(w.label)}</b></td>
            <td class="mono" style="font-size:11.5px;">${esc(w.ip_addr||"—")}<div style="color:#64748b;">${w.speed_mbps ? (w.speed_mbps>=1000?(w.speed_mbps/1000)+"G":w.speed_mbps+"M") : "—"}</div></td>
            <td class="mono" style="font-size:11.5px;">${bizCell}</td>
            <td class="mono" style="font-size:11.5px;">↓${esc(formatBps(w.summary.in_avg))} (${esc(formatBps(w.summary.in_p95))})<br>↑${esc(formatBps(w.summary.out_avg))} (${esc(formatBps(w.summary.out_p95))})</td>
            <td class="mono" style="font-size:11.5px;">↓${esc(formatBps(w.summary.in_max))} / ↑${esc(formatBps(w.summary.out_max))}${pkUtil}${pkWhen}</td>
            <td class="mono" style="font-size:11.5px;">↓${esc(formatBytes(w.summary.in_total_bytes))}<br>↑${esc(formatBytes(w.summary.out_total_bytes))}</td>
            <td class="mono" style="font-size:11.5px;${stabCls}">${w.summary.uptime_pct}%<div style="font-weight:400;">${ex.down_events>0?`${ex.down_events} lần (${ex.down_minutes}p)`:"0 lần rớt"}</div></td></tr>`;
        }).join("") : `<tr><td colspan="7" style="text-align:center;color:#64748b;">Chưa có đường WAN nào đang bật.</td></tr>`}
        </tbody></table></div>`;
    }
    if (s.id === "vpn") {
      const vpns = d.vpn || [];
      return `<div class="rpt-sec"><h3 class="rpt-sec-h">${esc(s.title)} (${vpns.length} hầm)</h3>
        ${vpns.length ? `<table><thead><tr><th>Hầm VPN (FortiGate)</th><th>Trạng thái</th><th>Uptime / Lần rớt</th><th>TB / Đỉnh lưu lượng</th><th>Tổng truyền nhận</th><th>Rớt gói / Ghi chú</th></tr></thead><tbody>
        ${vpns.map(v => {
          const stB = v.oper_status === 1 ? '<span class="badge b-active">Up</span>' : '<span class="badge b-err">Down</span>';
          const dropPct = Math.max(v.err_in_pct || 0, v.err_out_pct || 0);
          const pkWhen = v.peak_ts ? ` <span style="font-size:10.5px;color:#64748b;">(${esc(_fmtPeakTimeShort(v.peak_ts))})</span>` : "";
          const errInfo = (v.diag_level !== "ok")
            ? `${diagBadgeHtml(v.diag_level)} ${esc(v.diag_summary)}`
            : (dropPct > 0 ? `<span class="mono" style="color:#475569;">${dropPct}% (ổn định)</span>` : '<span style="color:#15803d;">Ổn định</span>');
          return `<tr><td><b>${esc(v.description || v.name)}</b>${v.description && v.description !== v.name ? ` <span class="mono" style="color:#64748b;font-size:11px;">(${esc(v.name)})</span>` : ""}</td>
            <td>${stB}</td>
            <td class="mono" style="font-size:11.5px;">${v.uptime_pct}%${v.down_events>0?` <span style="color:#b45309;">(${v.down_events} lần / ${v.down_minutes}p)</span>`:""}</td>
            <td class="mono" style="font-size:11.5px;">↓${esc(formatBps(v.in_avg))} / ↑${esc(formatBps(v.out_avg))}<br>Peak: <b>${esc(formatBps(v.peak_bps))}</b>${pkWhen}</td>
            <td class="mono" style="font-size:11.5px;"><b>${esc(formatBytes(v.total_bytes))}</b><div style="color:#64748b;">↓${esc(formatBytes(v.in_total_bytes))} / ↑${esc(formatBytes(v.out_total_bytes))}</div></td>
            <td style="font-size:11.8px;">${errInfo}</td></tr>`;
        }).join("")}</tbody></table>` : `<div style="font-size:12.5px;color:#64748b;">Không có hầm VPN Site-to-Site nào hoạt động trên Firewall.</div>`}</div>`;
    }
    if (s.id === "health") {
      const dh = d.device_health || [];
      return `<div class="rpt-sec"><h3 class="rpt-sec-h">${esc(s.title)}</h3>
        <table><thead><tr><th>Thiết bị</th><th>Vị trí</th><th>CPU Avg/Max</th><th>RAM Avg/Max</th><th>Nhiệt độ / Sess</th><th>Độ ổn định (Online / Offline)</th><th>Uptime</th></tr></thead><tbody>
        ${dh.map(x => `<tr><td><b>${esc(x.hostname)}</b> <span class="mono" style="color:#64748b;font-size:11px;">${esc(x.ip)}</span></td>
          <td>${esc(x.location)}</td>
          <td class="mono">${x.cpu_avg!==null?x.cpu_avg+"%":"—"} / ${x.cpu_max!==null?x.cpu_max+"%":"—"}</td>
          <td class="mono">${x.mem_avg!==null?x.mem_avg+"%":"—"} / ${x.mem_max!==null?x.mem_max+"%":"—"}</td>
          <td class="mono">${x.temp_max!==null?x.temp_max+"°C":"—"}${x.sess_max!==null?" · "+Math.round(x.sess_max).toLocaleString("vi-VN")+" sess":""}</td>
          <td class="mono" style="font-size:11.5px;color:${x.offline_events>0?'#b45309':'#15803d'};">${x.online_pct}%${x.offline_events>0?` (${x.offline_events} lần / ${x.offline_minutes}p)`:""}</td>
          <td style="font-size:11.5px;">${esc(x.uptime)}${x.rebooted ? ' <span class="badge b-recent" title="Uptime ngắn hơn kỳ báo cáo — thiết bị có thể vừa mất điện hoặc khởi động lại">Vừa Reboot</span>' : ""}</td></tr>`).join("")}
        </tbody></table></div>`;
    }
    if (s.id === "top_ports") {
      const up = d.top_uplinks || [], ac = d.top_access || [];
      return `<div class="rpt-sec"><h3 class="rpt-sec-h">${esc(s.title)} (Top ${cfg.top_limit || 10})</h3>
        <div class="rpt-sub-h">A. Đường trục (Uplink / LAG) — Xếp theo % bão hòa đỉnh</div>
        ${up.length ? `<table><thead><tr><th>#</th><th>Thiết bị → Cổng trục</th><th>Mô tả / Thành viên</th><th>Tốc độ</th><th>Peak bps</th><th style="min-width:140px;">% Bão hòa đỉnh</th><th>Tổng GB</th></tr></thead><tbody>
          ${up.map((it, i) => {
            const pCol = it.peak_util_pct >= 75 ? "#dc2626" : (it.peak_util_pct >= 50 ? "#d97706" : "#2563eb");
            const descTxt = [it.description, it.member_ports ? "LAG: " + formatPortListCompact(it.member_ports) : ""].filter(Boolean).join(" · ");
            return `<tr><td class="mono">${i+1}</td><td><b>${esc(it.hostname)}</b> → <span class="mono">${esc(it.port_name)}</span></td>
              <td style="font-size:11.5px;">${esc(descTxt || "—")}</td>
              <td class="mono">${it.speed_mbps ? (it.speed_mbps>=1000?(it.speed_mbps/1000)+"G":it.speed_mbps+"M") : "—"}</td>
              <td class="mono"><b>${esc(formatBps(it.peak_bps))}</b></td>
              <td><div style="display:flex;align-items:center;gap:7px;"><div class="bar-bg" style="max-width:90px;"><div class="bar-fill" style="width:${Math.min(100, it.peak_util_pct)}%;background:${pCol};"></div></div><span class="mono" style="font-weight:700;color:${pCol};">${it.peak_util_pct}%</span></div></td>
              <td class="mono">${esc(formatBytes(it.total_bytes))}</td></tr>`;
          }).join("")}</tbody></table>` : `<div style="font-size:12px;color:#64748b;">Chưa có dữ liệu đường trục trong kỳ này.</div>`}
        <div class="rpt-sub-h" style="margin-top:14px;">B. Cổng đầu cuối (AP Wi-Fi / Server / Người dùng — đã loại trừ WAN &amp; Uplink) — Xếp theo Tổng GB</div>
        ${ac.length ? `<table><thead><tr><th>#</th><th>Thiết bị → Cổng</th><th>Thiết bị kết nối / Mô tả</th><th>VLAN</th><th>Tổng lưu lượng (In / Out)</th><th>Peak bps</th></tr></thead><tbody>
          ${ac.map((it, i) => `<tr><td class="mono">${i+1}</td><td><b>${esc(it.hostname)}</b> → <span class="mono">${esc(it.port_name)}</span></td>
            <td style="font-size:11.5px;">${esc(it.description || it.endpoint_hint || "—")}${it.description && it.endpoint_hint && !it.description.includes(it.endpoint_hint) ? ` <span style="color:#64748b;">(${esc(it.endpoint_hint)})</span>` : ""}</td>
            <td class="mono" style="font-size:11.2px;">${esc(it.vlan || "—")}</td>
            <td class="mono"><b>${esc(formatBytes(it.total_bytes))}</b> <span style="color:#64748b;font-size:11px;">(↓${esc(formatBytes(it.in_bytes))} / ↑${esc(formatBytes(it.out_bytes))})</span></td>
            <td class="mono">${esc(formatBps(it.peak_bps))}</td></tr>`).join("")}
        </tbody></table>` : `<div style="font-size:12px;color:#64748b;">Chưa có dữ liệu cổng đầu cuối trong kỳ này.</div>`}</div>`;
    }
    if (s.id === "capacity") {
      const caps = d.capacity || [], swCaps = d.switch_capacity || [];
      const highSw = swCaps.filter(x => x.util_pct >= 80);
      const fpBar = `<div class="rpt-fp-strip">
        <span class="rpt-fp-pill"><b>IP hoạt động (ARP):</b> ${(fp.arp_total||0).toLocaleString("vi-VN")}</span>
        <span class="rpt-fp-pill"><b>MAC duy nhất:</b> ${(fp.unique_macs||0).toLocaleString("vi-VN")}</span>
        <span class="rpt-fp-pill"><b>AP Wi-Fi:</b> ${fp.ap_total||0}</span>
        <span class="rpt-fp-pill"><b>IP Phone:</b> ${fp.phone_total||0}</span>
        <span class="rpt-fp-pill"><b>Cấp nguồn PoE:</b> ${fp.poe_delivering||0} cổng</span>
        <span class="rpt-fp-pill"><b>Cổng chạy 100M:</b> ${fp.ports_100m||0}</span>
        ${fp.ports_half ? `<span class="rpt-fp-pill" style="border-color:#fca5a5;color:#991b1b;"><b>Half-Duplex:</b> ${fp.ports_half}</span>` : ""}
      </div>`;
      const highHtml = highSw.length
        ? `<div class="rpt-warn-box"><b>⚠ Cảnh báo Switch sắp đầy cổng (≥ 80%):</b> ${highSw.map(x => `<b>${esc(x.hostname)}</b> (${esc(x.location)}: ${x.active}/${x.total} cổng = ${x.util_pct}%, còn trống ${x.unused})`).join(" · ")}</div>`
        : `<div style="font-size:12px;color:#15803d;margin-top:8px;">✓ Chưa có Switch nào vượt ngưỡng 80% công suất cổng.</div>`;
      return `<div class="rpt-sec"><h3 class="rpt-sec-h">${esc(s.title)}</h3>
        ${fpBar}
        <table><thead><tr><th>Tầng / Vị trí</th><th>Thiết bị</th><th>Đang dùng</th><th>Mới ngắt</th><th>Cổng trống</th><th>Tổng cổng</th><th>AP / PoE</th><th>Tỷ lệ sử dụng</th></tr></thead><tbody>
        ${caps.map(c => {
          const pct = c.total ? Math.round(c.active * 100 / c.total) : 0;
          const bCol = pct >= 85 ? "#dc2626" : (pct >= 70 ? "#d97706" : "#2563eb");
          return `<tr><td><b>${esc(c.location)}</b></td><td class="mono">${c.devices}</td><td class="mono" style="color:#15803d;font-weight:700;">${c.active}</td>
            <td class="mono" style="color:#b45309;">${c.recent}</td><td class="mono">${c.unused}</td><td class="mono">${c.total}</td>
            <td class="mono" style="font-size:11.5px;">${c.ap_count} AP · ${c.poe_count} PoE</td>
            <td><div style="display:flex;align-items:center;gap:8px;"><div class="bar-bg" style="max-width:100px;"><div class="bar-fill" style="width:${pct}%;background:${bCol};"></div></div><span class="mono">${pct}%</span></div></td></tr>`;
        }).join("")}
        </tbody></table>${highHtml}</div>`;
    }
    if (s.id === "diagnostics") {
      const errs = (d.diagnostics?.errors || []).filter(e => e.diag_level !== "ok");
      return `<div class="rpt-sec"><h3 class="rpt-sec-h">${esc(s.title)}</h3>
        ${errs.length ? `<table><thead><tr><th>Thiết bị → Cổng</th><th>Thông số lỗi / Tỷ lệ</th><th>Chẩn đoán tự động</th><th>Gợi ý xử lý</th></tr></thead><tbody>
          ${errs.slice(0, 20).map(e => {
            const pctTxt = [e.err_in_pct>0?`In ${e.err_in_pct}%`:"", e.err_out_pct>0?`Out ${e.err_out_pct}%`:"", e.disc_out_pct>0?`OutD ${e.disc_out_pct}%`:""].filter(Boolean).join(" · ");
            return `<tr><td><b>${esc(e.hostname)}</b> → <span class="mono">${esc(e.port_name)}</span></td>
              <td class="mono" style="font-size:11.5px;">In/Out: ${e.in_errors}/${e.out_errors} · FCS: ${e.fcs_errors}${pctTxt?`<div style="color:#b91c1c;">${esc(pctTxt)}</div>`:""}</td>
              <td>${diagBadgeHtml(e.diag_level)} ${esc(e.diag_summary)}</td>
              <td style="font-size:11.8px;">${esc(e.diag_items?.[0]?.suggestion || "—")}</td></tr>`;
          }).join("")}
        </tbody></table>` : `<div style="font-size:12.5px;color:#15803d;padding:6px 0;">✓ Không phát hiện cổng nào có cảnh báo lỗi gói tin hoặc suy giảm tốc độ trong kỳ báo cáo.</div>`}</div>`;
    }
    if (s.id === "optical") {
      const opts = d.diagnostics?.optical || [];
      return `<div class="rpt-sec"><h3 class="rpt-sec-h">${esc(s.title)}</h3>
        ${opts.length ? `<table><thead><tr><th>Thiết bị → Cổng</th><th>Module</th><th>Tx / Rx (dBm)</th><th>Temp / Bias / Volt</th><th>Đánh giá</th></tr></thead><tbody>
          ${opts.map(o => `<tr><td><b>${esc(o.hostname)}</b> → <span class="mono">${esc(o.port_name)}</span></td>
            <td class="mono" style="font-size:11.5px;">${esc(o.dom.model || o.dom.source)}${o.dom.wavelength_nm?" ("+o.dom.wavelength_nm+"nm)":""}</td>
            <td class="mono">${o.dom.tx_dbm!==null?o.dom.tx_dbm.toFixed(2):"—"} / ${o.dom.rx_dbm!==null?o.dom.rx_dbm.toFixed(2):"—"}</td>
            <td class="mono">${o.dom.temp_c!==null?o.dom.temp_c.toFixed(1)+"°C":"—"} · ${o.dom.bias_ma!==null?o.dom.bias_ma.toFixed(1)+"mA":"—"} · ${o.dom.voltage_v!==null?o.dom.voltage_v.toFixed(2)+"V":"—"}</td>
            <td>${diagBadgeHtml(o.dom.status)} ${esc(o.dom.summary || "")}</td></tr>`).join("")}
        </tbody></table>` : `<div style="font-size:12.5px;color:#64748b;">Chưa có dữ liệu Optical DOM trên phạm vi lọc.</div>`}</div>`;
    }
    if (s.id === "inventory") {
      const inv = d.inventory || [];
      return `<div class="rpt-sec"><h3 class="rpt-sec-h">${esc(s.title)} (${inv.length} thiết bị)</h3>
        <table><thead><tr><th>Hostname</th><th>IP quản trị</th><th>Vị trí</th><th>Model</th><th>Serial Number</th><th>Firmware</th><th>Cổng (RJ45+SFP)</th></tr></thead><tbody>
        ${inv.map(x => `<tr><td><b>${esc(x.hostname)}</b></td><td class="mono">${esc(x.ip)}</td><td>${esc(x.location)}</td>
          <td>${esc(x.model)}</td><td class="mono" style="font-size:11.5px;">${esc(x.serial_num)}</td>
          <td class="mono" style="font-size:11.5px;">${esc(x.firmware)}</td><td class="mono">${x.copper_count} + ${x.sfp_count}</td></tr>`).join("")}
        </tbody></table></div>`;
    }
    if (s.id === "notes") return `<div class="rpt-sec"><h3 class="rpt-sec-h">${esc(s.title)}</h3><div class="rpt-note-box">${esc(cfg.notes || "Không có ghi chú bổ sung.")}</div></div>`;
    return "";
  }).join("");

  return `<div class="rpt-hdr-band">
      <div><h1 class="rpt-h1">${esc(cfg.title || "BÁO CÁO TỔNG QUAN HẠ TẦNG MẠNG")}</h1>
        <div class="rpt-meta"><b>Kỳ báo cáo:</b> ${esc(d.period_label)} &nbsp;·&nbsp; <b>Đơn vị:</b> ${esc(cfg.org || "—")} &nbsp;·&nbsp; <b>Phạm vi:</b> ${esc(cfg.location_filter || "Toàn bộ hệ thống")}</div>
      </div>
      <div style="text-align:right;font-size:11.5px;color:#475569;"><div><b>Người lập:</b> ${esc(cfg.author || "—")}</div><div>Xuất lúc: <span class="mono">${esc(d.generated_at)}</span></div></div>
    </div>${secHtml}`;
}
function renderReportPreviewOnly() { const el = document.getElementById("rptPaperPreview"); if (el) el.innerHTML = buildReportPaperHtml(); }
function renderReportView() {
  const cfg = reportState.cfg || _defaultReportCfg(), d = reportState.data;
  const tplOpts = (reportState.templates || []).map(t => `<option value="${t.id}" ${t.id===reportState.activeTemplateId?"selected":""}>${esc(t.name)}${t.is_default?" ★":""}</option>`).join("");
  const locOpts = `<option value="">Tất cả tầng / vị trí</option>` + (d?.locations_available || []).map(l => `<option value="${esc(l)}" ${cfg.location_filter===l?"selected":""}>${esc(l)}</option>`).join("");
  const secRows = (cfg.sections || []).map((s, i) => `<div style="margin-bottom:6px;">
    <div class="rpt-sec-row" style="margin-bottom:0;">
      <input type="checkbox" ${s.enabled?"checked":""} onchange="toggleReportSection(${i},this.checked)">
      <input type="text" value="${esc(s.title)}" oninput="updateReportSectionTitle(${i},this.value)">
      <button class="btn btn-sm" style="padding:2px 6px;" onclick="moveReportSection(${i},-1)" ${i===0?"disabled":""} title="Lên">↑</button>
      <button class="btn btn-sm" style="padding:2px 6px;" onclick="moveReportSection(${i},1)" ${i===cfg.sections.length-1?"disabled":""} title="Xuống">↓</button>
      ${s.custom ? `<button class="btn btn-sm btn-danger" style="padding:2px 6px;" onclick="removeReportSection(${i})" title="Xóa mục">×</button>` : ""}
    </div>
    ${s.custom && s.enabled ? `<textarea rows="2" oninput="updateCustomSectionBody(${i},this.value)" style="width:100%;margin-top:4px;padding:6px;border:1px solid #cbd5e1;border-radius:6px;font-size:12px;">${esc(s.body||"")}</textarea>` : ""}
  </div>`).join("");

  document.getElementById("mainContent").innerHTML = `
    <div class="card no-print" style="padding:10px 14px;">
      <div class="stats-tab-bar" style="margin-bottom:0;">
        <div style="display:flex;align-items:center;gap:8px;"><span style="font-size:15.5px;font-weight:700;">Trình tạo Báo cáo Hạ tầng Mạng</span>${infoBtn("Báo cáo tùy biến", "Tùy chọn &amp; sắp xếp các mục (KPI, Mô hình mạng, WAN giờ hành chính, VPN, Reboot, Top Uplink, Chẩn đoán L1/L2, DOM, Kiểm kê) và in PDF / xuất HTML.")}</div>
        <div style="display:flex;gap:7px;flex-wrap:wrap;">
          <button class="btn btn-primary btn-sm" onclick="generateReportNow()">↻ Cập nhật số liệu</button>
          <button class="btn btn-sm" onclick="window.print()">&#128424; In / Lưu PDF</button>
          <button class="btn btn-sm" onclick="downloadReportHtml()">⬇ Tải HTML Offline</button>
          <button class="btn btn-sm" onclick="downloadReportCsv()">⬇ Xuất CSV</button>
        </div>
      </div>
    </div>
    <div class="rpt-layout">
      <div class="card rpt-builder-col" style="padding:12px 14px;">
        <div class="section-title" style="margin-bottom:8px;"><span>Cài đặt &amp; Mẫu báo cáo</span></div>
        <div style="display:flex;gap:6px;margin-bottom:9px;">
          <button class="btn btn-sm" style="flex:1;" onclick="applyReportPreset('exec')" title="Bố cục gọn + Mô hình gửi Ban Lãnh đạo">Mẫu Lãnh đạo</button>
          <button class="btn btn-sm" style="flex:1;" onclick="applyReportPreset('tech')" title="Đầy đủ thông số kỹ thuật vận hành">Mẫu Kỹ thuật</button>
        </div>
        <div class="field" style="margin-bottom:8px;"><label>Chọn mẫu đã lưu</label>
          <div style="display:flex;gap:6px;"><select onchange="selectReportTemplate(this.value)" style="flex:1;">${tplOpts || '<option value="0">— Chưa có mẫu —</option>'}</select>
            ${reportState.activeTemplateId ? `<button class="btn btn-sm btn-danger" onclick="deleteReportTemplate()" title="Xóa mẫu đang chọn">Xóa</button>` : ""}</div>
        </div>
        <div class="field" style="margin-bottom:8px;"><label>Tên mẫu lưu</label><input id="rpTplName" value="${esc(reportState.templateName || "")}"></div>
        <div class="field" style="margin-bottom:8px;"><label>Tiêu đề báo cáo</label><input id="rpTitle" value="${esc(cfg.title||"")}" oninput="syncReportFormToCfg();renderReportPreviewOnly()"></div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
          <div class="field"><label>Đơn vị / Bộ phận</label><input id="rpOrg" value="${esc(cfg.org||"")}" oninput="syncReportFormToCfg();renderReportPreviewOnly()"></div>
          <div class="field"><label>Người lập</label><input id="rpAuthor" value="${esc(cfg.author||"")}" oninput="syncReportFormToCfg();renderReportPreviewOnly()"></div>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
          <div class="field"><label>Kỳ báo cáo</label>
            <select id="rpRange" onchange="syncReportFormToCfg();if(this.value!=='custom')generateReportNow();else renderReportView()">
              <option value="24h" ${cfg.range==='24h'?'selected':''}>24 giờ gần nhất</option>
              <option value="7d" ${cfg.range==='7d'?'selected':''}>7 ngày gần nhất</option>
              <option value="30d" ${cfg.range==='30d'?'selected':''}>30 ngày gần nhất</option>
              <option value="prev_month" ${cfg.range==='prev_month'?'selected':''}>Tháng trước (trọn tháng)</option>
              <option value="90d" ${cfg.range==='90d'?'selected':''}>90 ngày gần nhất</option>
              <option value="1y" ${cfg.range==='1y'?'selected':''}>1 năm gần nhất</option>
              <option value="custom" ${cfg.range==='custom'?'selected':''}>Tự chọn ngày...</option>
            </select>
          </div>
          <div class="field"><label>Phạm vi tầng</label><select id="rpLoc" onchange="generateReportNow()">${locOpts}</select></div>
        </div>
        ${cfg.range === "custom" ? `<div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
          <div class="field"><label>Từ ngày</label><input id="rpFrom" type="date" value="${esc(cfg.from_date||"")}" onchange="generateReportNow()"></div>
          <div class="field"><label>Đến ngày</label><input id="rpTo" type="date" value="${esc(cfg.to_date||"")}" onchange="generateReportNow()"></div>
        </div>` : ""}
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
          <div class="field"><label>Số lượng Top cổng</label>
            <select id="rpTop" onchange="generateReportNow()"><option value="5" ${(cfg.top_limit||10)==5?'selected':''}>Top 5</option><option value="10" ${(cfg.top_limit||10)==10?'selected':''}>Top 10</option><option value="20" ${(cfg.top_limit||10)==20?'selected':''}>Top 20</option></select>
          </div>
          <div class="field"><label>Hiển thị Mô hình</label>
            <select id="rpTopoMode" onchange="syncReportFormToCfg();renderReportPreviewOnly()"><option value="compact" ${(cfg.topo_mode||'compact')==='compact'?'selected':''}>Gọn (in đẹp)</option><option value="full" ${cfg.topo_mode==='full'?'selected':''}>Đầy đủ (+bps, LAG)</option></select>
          </div>
        </div>
        <div style="margin-bottom:10px;"><label style="display:inline-flex;align-items:center;gap:6px;font-size:12px;cursor:pointer;"><input id="rpTopoWan" type="checkbox" ${cfg.topo_show_wan!==false?'checked':''} onchange="syncReportFormToCfg();renderReportPreviewOnly()">Hiển thị WAN / ISP trên Mô hình mạng</label></div>
        <div class="section-title" style="margin:10px 0 6px;font-size:13px;"><span>Các mục trong báo cáo (bật/tắt &amp; sắp xếp)</span><button class="btn btn-sm" onclick="addCustomReportSection()">+ Mục mới</button></div>
        ${secRows}
        <div class="field" style="margin-top:8px;"><label>Nhận xét &amp; Kế hoạch kỳ tới (mục Ghi chú)</label>
          <textarea id="rpNotes" rows="3" oninput="syncReportFormToCfg();renderReportPreviewOnly()" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:6px;font-size:12px;">${esc(cfg.notes||"")}</textarea>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:10px;">
          <button class="btn btn-primary btn-sm" onclick="saveReportTemplate(false)">Lưu mẫu này</button>
          <button class="btn btn-sm" onclick="saveReportTemplate(true)">Lưu thành mẫu mới</button>
        </div>
        <div id="rpMsg"></div>
      </div>
      <div id="rptPaperPreview" class="rpt-paper">${buildReportPaperHtml()}</div>
    </div>`;
}
function downloadReportHtml() {
  const bodyHtml = buildReportPaperHtml();
  const docHtml = `<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>${esc(reportState.cfg?.title || "Báo cáo mạng")}</title><style>
    body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;color:#0f172a;background:#f8fafc;margin:0;padding:22px;font-size:13px;}
    .wrap{max-width:1040px;margin:0 auto;background:#fff;padding:28px 32px;border:1px solid #cbd5e1;border-radius:10px;}
    .mono{font-family:ui-monospace,Consolas,monospace;} table{width:100%;border-collapse:collapse;font-size:11.8px;margin-top:4px;}
    th,td{padding:6px 8px;border-bottom:1px solid #e2e8f0;text-align:left;vertical-align:top;} th{background:#f1f5f9;font-weight:700;color:#334155;}
    .rpt-hdr-band{border-bottom:2.5px solid #0f172a;padding-bottom:12px;margin-bottom:16px;display:flex;justify-content:space-between;align-items:flex-end;gap:12px;flex-wrap:wrap;}
    .rpt-h1{font-size:19px;font-weight:800;margin:0;} .rpt-meta{font-size:12px;color:#475569;margin-top:5px;}
    .rpt-sec{margin-top:18px;page-break-inside:avoid;} .rpt-sec-h{font-size:14px;font-weight:700;color:#1e3a8a;border-bottom:1px solid #cbd5e1;padding-bottom:4px;margin:0 0 9px;}
    .rpt-sub-h{font-size:12.4px;font-weight:700;color:#334155;margin:12px 0 6px;}
    .rpt-kpi-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:9px;}
    .rpt-kpi{background:#f8fafc;border:1px solid #e2e8f0;border-radius:7px;padding:9px 11px;} .rpt-kpi-l{font-size:10px;text-transform:uppercase;color:#64748b;font-weight:700;}
    .rpt-kpi-v{font-size:16px;font-weight:800;font-family:monospace;margin-top:3px;} .rpt-kpi-s{font-size:11px;color:#475569;margin-top:2px;}
    .rpt-note-box{background:#f8fafc;border-left:3.5px solid #2563eb;padding:10px 13px;border-radius:6px;white-space:pre-wrap;}
    .rpt-topo-box{border:1px solid #cbd5e1;border-radius:8px;background:#f8fafc;padding:8px;overflow:hidden;}
    .rpt-fp-strip{display:flex;flex-wrap:wrap;gap:7px;margin-bottom:10px;} .rpt-fp-pill{background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;padding:5px 9px;font-size:11.5px;color:#334155;}
    .rpt-warn-box{background:#fffbeb;border:1px solid #fcd34d;border-left:3.5px solid #d97706;border-radius:6px;padding:8px 11px;margin-top:10px;font-size:12px;color:#92400e;}
    .badge{display:inline-block;padding:2px 7px;border-radius:99px;font-size:11px;font-weight:600;} .b-active{background:#dcfce7;color:#166534;} .b-recent{background:#fef3c7;color:#92400e;} .b-err{background:#fee2e2;color:#991b1b;}
    .bar-bg{width:95px;height:7px;background:#e2e8f0;border-radius:99px;overflow:hidden;display:inline-block;} .bar-fill{height:100%;background:#2563eb;}
    @media print{body{background:#fff;padding:0;} .wrap{border:none;padding:0;}}
  </style></head><body><div class="wrap">${bodyHtml}</div></body></html>`;
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([docHtml], { type: "text/html;charset=utf-8" }));
  a.download = `bao_cao_mang_${new Date().toISOString().slice(0,10)}.html`;
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}
function downloadReportCsv() {
  const d = reportState.data; if (!d) return;
  const rows = [["Muc","Doi_tuong","Thong_so_1","Thong_so_2","Thong_so_3","Ghi_chu"]];
  (d.wan?.wans || []).forEach(w => rows.push(["WAN", w.label, "BizDown=" + formatBps(w.extra?.biz_in_avg||0), "PeakDown=" + formatBps(w.summary.in_max) + (w.extra?.peak_util_pct!=null?` (${w.extra.peak_util_pct}%)`:""), "TotalDown=" + formatBytes(w.summary.in_total_bytes), `Uptime=${w.summary.uptime_pct}%; Down=${w.extra?.down_events||0} lan`]));
  (d.vpn || []).forEach(v => rows.push(["VPN", v.description || v.name, "Status=" + (v.oper_status===1?"Up":"Down"), "Total=" + formatBytes(v.total_bytes), "Peak=" + formatBps(v.peak_bps), `Uptime=${v.uptime_pct}%; Down=${v.down_events} lan`]));
  (d.device_health || []).forEach(x => rows.push(["Device", x.hostname, "CPU=" + (x.cpu_avg ?? "") + "%", "RAM=" + (x.mem_avg ?? "") + "%", `Online=${x.online_pct}% (Off ${x.offline_events} lan/${x.offline_minutes}p)`, (x.rebooted ? "[REBOOT] " : "") + x.uptime]));
  (d.top_uplinks || []).forEach(u => rows.push(["Top_Uplink", u.hostname + "->" + u.port_name, "Peak=" + formatBps(u.peak_bps), "Util=" + u.peak_util_pct + "%", "Total=" + formatBytes(u.total_bytes), u.description || ""]));
  (d.top_access || []).forEach(a => rows.push(["Top_Access", a.hostname + "->" + a.port_name, "Total=" + formatBytes(a.total_bytes), "Peak=" + formatBps(a.peak_bps), a.vlan || "", a.description || a.endpoint_hint || ""]));
  (d.diagnostics?.optical || []).forEach(o => rows.push(["Optical_DOM", o.hostname + "->" + o.port_name, "Tx=" + o.dom.tx_dbm + "dBm", "Rx=" + o.dom.rx_dbm + "dBm", "Temp=" + o.dom.temp_c + "C", o.dom.summary]));
  (d.diagnostics?.errors || []).filter(e => e.diag_level !== "ok").forEach(e => rows.push(["L1_L2_Diag", e.hostname + "->" + e.port_name, "InErr=" + e.in_errors, "FCS=" + e.fcs_errors, e.diag_summary, e.diag_items?.[0]?.suggestion || ""]));
  (d.inventory || []).forEach(inv => rows.push(["Inventory", inv.hostname, inv.ip, inv.model, inv.serial_num, inv.firmware]));
  const csv = "\ufeff" + rows.map(r => r.map(v => `"${String(v ?? "").replace(/"/g,'""')}"`).join(",")).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  a.download = `bao_cao_mang_${new Date().toISOString().slice(0,10)}.csv`;
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}


