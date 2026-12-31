/* Network Manager v3.1 — Core Runtime, Router, Lazy Loader, Chart Engine & Shared Helpers */

let overview = { switches: [], gateways: [], aps: [], nas: [], poll_state: {}, yellow_days: 7, poll_interval_min: 5, has_snmpwalk: true };
let activeTab = null, currentSwitchData = null, currentGatewayData = null, currentApData = null, currentNasData = null;
let selectedIfIndex = null, flashTargetIfIndex = null, showPortArpDetails = false;
let fgtExpandedIds = new Set(), fgtExpandedForGwId = null, fgtTreeFilter = "", fgtEditLayout = false;
let topoData = null, topoEditMode = false, topoShowBw = true, topoShowMembers = true, topoShowWan = true, topoShowAp = false, topoShowNas = false, topoAnimate = true, topoCurved = false;
let devMenuExpanded = { switch: false, ap: false, gateway: false, nas: false };
let settingsRoleFilter = "all";
let topoSelected = null, topoHoverNode = null, topoZoom = 1, topoPanX = 0, topoPanY = 0;
let topoPos = {}, topoZones = [], topoDrag = null, topoPanning = null, topoToastTimer = null, topoSkipClick = false;
let settingsCache = null, editingDeviceId = null, showDeviceForm = false, lastDiscovered = null;
let pollTimer = null, searchDebounce = null, selectedDeviceIds = new Set();
let devMenuPinned = false, devMenuHoverTimer = null, lastOverviewFetch = 0;
let sparklineCache = {}, livePollTimer = null, liveBuf = [], liveLastRaw = null;
let metricsModalCtx = null, metricsModalState = { range: "24h", fromTs: null, toTs: null, mirror: false, pct: false, showPeak: true, live: false, metricTab: "cpu", hiddenKeys: new Set() };
let statsState = { range: "24h", fromTs: null, toTs: null, topKind: "port_gb", compareTargets: [], allPorts: null, editWan: false, cmpDev: "", cmpSearch: "", cmpOnlyUp: false };
const CHART_COLORS = ["#73BF69", "#5794F2", "#FF9830", "#B877D9", "#2DD4BF", "#F2495C", "#FADE2A", "#8AB8FF"];
let diagState = { onlyIssues: true, search: "", data: null };
let reportState = { templates: [], activeTemplateId: 0, templateName: "Báo cáo Kỹ thuật Tổng quan (Đầy đủ)", isDefault: true, cfg: null, data: null, loading: false };

function esc(s) { return String(s ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;"); }
function stateLabel(st) { return st === "active" ? "Đang sử dụng" : (st === "recent" ? "Mới ngắt gần đây" : "Chưa sử dụng"); }
function speedLabel(mbps, oper) { return (oper !== 1 || !mbps) ? "—" : (mbps >= 1000 ? ((mbps/1000) + "G") : (mbps + "M")); }
function formatBps(bps) {
  const v = Number(bps || 0); if (v <= 0) return "0 bps";
  if (v >= 1e9) return (v/1e9).toFixed(2) + " Gbps";
  if (v >= 1e6) return (v/1e6).toFixed(2) + " Mbps";
  if (v >= 1e3) return (v/1e3).toFixed(1) + " Kbps";
  return v + " bps";
}
function formatBytes(bytes) {
  const b = Number(bytes || 0); if (b <= 0) return "0 B";
  const u = ["B","KB","MB","GB","TB"]; let i = 0, v = b;
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
  return (v >= 100 ? v.toFixed(0) : v.toFixed(1)) + " " + u[i];
}
function pctLevel(p) { return p >= 85 ? "crit" : (p >= 60 ? "warn" : "ok"); }
function envBadge(st) { return !st ? "—" : (st === "OK" ? `<span class="badge b-active">OK</span>` : (st === "Warning" ? `<span class="badge b-recent">Warning</span>` : `<span class="badge b-err">${esc(st)}</span>`)); }
function portSortTuple(name) {
  const nums = (String(name || "").match(/\d+/g) || []).map(x => parseInt(x, 10));
  return nums.length ? nums : [999999];
}
function portSortCmp(a, b) {
  const ta = portSortTuple(a.name), tb = portSortTuple(b.name), len = Math.max(ta.length, tb.length);
  for (let i = 0; i < len; i++) {
    const va = ta[i] ?? -1, vb = tb[i] ?? -1;
    if (va !== vb) return va - vb;
  }
  return String(a.name || "").localeCompare(String(b.name || ""), "vi");
}
function trailingNum(name) { const m = String(name || "").match(/(\d+)\s*$/); return m ? parseInt(m[1], 10) : 9999; }
function shortPortName(name) {
  let s = String(name || "").trim().replace(/\s*\([^()]*\)\s*$/, "");
  s = s.replace(/^TwentyFiveGig(?:abitEthernet|E)/i, "Twe")
       .replace(/^FortyGiga(?:bit)?[-_]?Ethernet/i, "Fo")
       .replace(/^Ten[-_]?Giga(?:bit)?[-_]?Ethernet/i, "Te")
       .replace(/^TGigaEthernet/i, "Te").replace(/^XGigaEthernet/i, "Te").replace(/^10G[-_]?Ethernet/i, "Te")
       .replace(/^Giga(?:bit)?[-_]?Ethernet/i, "Gi")
       .replace(/^Fast[-_]?Ethernet/i, "Fa")
       .replace(/^Port[-_]?(?:channel|aggregator)/i, "Po")
       .replace(/^Ethernet/i, "Eth")
       .replace(/^gi(?=\d)/i, "Gi").replace(/^te(?=\d)/i, "Te").replace(/^fa(?=\d)/i, "Fa")
       .replace(/^fo(?=\d)/i, "Fo").replace(/^twe(?=\d)/i, "Twe").replace(/^po(?=\d)/i, "Po").replace(/^eth(?=\d)/i, "Eth");
  return s;
}
function formatPortListCompact(val) {
  const rawArr = Array.isArray(val) ? val : String(val || "").split(",");
  const sorted = [...new Set(rawArr.map(x => shortPortName(x)).filter(Boolean))].sort((a, b) => portSortCmp({ name: a }, { name: b }));
  if (sorted.length <= 1) return sorted[0] || "";
  const groups = {}, order = [], singles = [];
  sorted.forEach(nm => {
    const m = nm.match(/^(.*?)(\d+)$/);
    if (m) {
      const pfx = m[1], num = parseInt(m[2], 10);
      if (!groups[pfx]) { groups[pfx] = []; order.push(pfx); }
      groups[pfx].push(num);
    } else singles.push(nm);
  });
  const out = [];
  order.forEach(pfx => {
    const nums = [...new Set(groups[pfx])].sort((a, b) => a - b);
    const parts = [];
    let s = nums[0], e = nums[0];
    for (let i = 1; i < nums.length; i++) {
      if (nums[i] === e + 1) e = nums[i];
      else { parts.push(e > s ? `${s}-${e}` : String(s)); s = e = nums[i]; }
    }
    parts.push(e > s ? `${s}-${e}` : String(s));
    out.push(pfx + parts.join(","));
  });
  return [...out, ...singles].join(", ");
}
function shortPortLbl(name) {
  const s = String(name || "");
  if (/^(wan|dmz|mgmt|ha|a|b|x\d+|s\d+)/i.test(s)) return s;
  if (/^port(\d+)$/i.test(s)) return "P" + s.match(/\d+/)[0];
  const m = s.match(/(\d+)\s*$/);
  return !m ? s : (/^(te|tg|ten|10g|xe|xge|fo|fg|xg)/i.test(s) ? ("T" + m[1]) : m[1]);
}
function isFiberMedia(p) { const mt = String(p.media_type || "").toUpperCase(); return mt === "SFP" || mt === "SFP+" || mt === "QSFP+" || /^(?:te|ten[-_]?gigabit|tg|10g|xe|xge|fo|fg|twe|25g|xg|sfp|qsfp|x\d+|s\d+)/i.test(String(p.name || "")); }
function mediaBadgeHtml(p) {
  const mt = p.media_type || (isFiberMedia(p) ? "SFP" : (p.is_lag ? "LAG" : "RJ45"));
  if (mt === "Tunnel") return `<span class="b-tunnel">Tunnel</span>`;
  if (mt === "WiFi") return `<span class="b-wifi">Wi-Fi</span>`;
  if (mt === "SFP" || mt === "SFP+" || mt === "QSFP+") return `<span class="b-fiber">${esc(mt)}</span>`;
  return `<span class="b-media">${esc(mt)}</span>`;
}
function mediaLongLabel(p) { return ({ RJ45:"Đồng (RJ45)", SFP:"Quang (SFP 1G)", "SFP+":"Quang (SFP+ 10G)", "QSFP+":"Quang (QSFP+ 40G)", LAG:"Cổng gộp (LAG / Aggregate)", VLAN:"VLAN Sub-interface", Tunnel:"VPN / IPsec Tunnel" })[p.media_type || "RJ45"] || p.media_type; }
function vlanCellHtml(p) {
  const vl = String(p.vlan || "").trim(), md = String(p.mode || "").toLowerCase();
  if (!vl && !md) return "—";
  if (md === "trunk" || /^trunk/i.test(vl)) { const r = vl.replace(/^trunk\s*/i, "").trim(); return `<span class="b-trunk">Trunk</span>${r ? ` <span class="mono" style="font-size:11.5px;">${esc(r)}</span>` : ""}`; }
  if (md === "lag") return `<span class="b-trunk">LAG</span>`;
  if (md === "tunnel") return `<span class="b-tunnel">Tunnel</span>`;
  if (md === "vlan") return `<span class="badge b-info">VLAN</span>`;
  if (md === "physical") return `<span class="b-access">Physical</span>`;
  return `<span class="b-access">Access</span> <span class="mono" style="font-size:11.5px;">${esc(vl.replace(/^vlan\s*/i, "VLAN ").trim() || "—")}</span>`;
}

/* Inline SVG Icons matching FortiGate GUI Tree */
function fgtIconSvg(p) {
  const col = p.state === "active" ? "#16a34a" : (p.state === "recent" ? "#d97706" : "#64748b");
  const mode = String(p.mode || "").toLowerCase();
  if (mode === "tunnel") {
    return `<svg width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="${col}" stroke-width="1.8" stroke-linecap="round">
      <path d="M3 14a7 7 0 0 1 14 0"/><path d="M6.2 14a3.8 3.8 0 0 1 7.6 0"/><circle cx="10" cy="14" r="1.4" fill="${col}" stroke="none"/><line x1="6" y1="17" x2="14" y2="17"/></svg>`;
  }
  if (mode === "lag") {
    return `<svg width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="${col}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
      <circle cx="10" cy="4.5" r="2" fill="${col}"/><circle cx="4.5" cy="15" r="2" fill="${col}"/><circle cx="15.5" cy="15" r="2" fill="${col}"/>
      <path d="M10 6.5v3.5M4.5 13v-2a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1v2"/></svg>`;
  }
  if (mode === "vlan") {
    return `<svg width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="${col}" stroke-width="1.6" stroke-linejoin="round">
      <rect x="3" y="3" width="4.5" height="4.5" rx="0.8" fill="${col}"/><rect x="3" y="12.5" width="4.5" height="4.5" rx="0.8"/>
      <rect x="12.5" y="12.5" width="4.5" height="4.5" rx="0.8"/><path d="M5.2 7.5v5M5.2 10h9.5v2.5"/></svg>`;
  }
  if (isFiberMedia(p)) {
    return `<svg width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="${col}" stroke-width="1.7">
      <rect x="2" y="5" width="16" height="10" rx="1.8"/><rect x="4.5" y="8" width="4" height="4" fill="${col}"/><rect x="11.5" y="8" width="4" height="4" fill="${col}"/></svg>`;
  }
  return `<svg width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="${col}" stroke-width="1.6" stroke-linejoin="round">
    <rect x="2.5" y="3.5" width="15" height="13" rx="1.8" fill="${col}" fill-opacity="0.14"/>
    <path d="M5.5 7v3.5M8.5 7v3.5M11.5 7v3.5M14.5 7v3.5M7 13.5h6"/></svg>`;
}

function formatFgtDisplayHtml(p) {
  const name = String(p.name || "").trim();
  const alias = String(p.description || "").trim();
  if (alias && alias.toLowerCase() !== name.toLowerCase()) {
    return `<span class="fgt-name-wrap"><span class="fgt-name-main">${esc(alias)}</span><span class="fgt-name-sub">(${esc(name)})</span></span>`;
  }
  return `<span class="fgt-name-wrap"><span class="fgt-name-main">${esc(name)}</span></span>`;
}

function togglePw(id, btn) { const el = document.getElementById(id); if (!el) return; el.type = el.type === "password" ? "text" : "password"; btn.textContent = el.type === "password" ? "Hiện" : "Ẩn"; }
async function api(url, opts = {}) {
  const res = await fetch(url, { headers: { "Content-Type": "application/json" }, ...opts });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || data.message || ("HTTP " + res.status));
  return data;
}
async function refreshOverviewSilent(force = false) {
  if (!force && Date.now() - lastOverviewFetch < 30000) return;
  lastOverviewFetch = Date.now();
  try { overview = await api("/api/overview"); updatePollBadge(); renderNavState(); } catch (_) {}
}

/* ========== DROPDOWN MENU ========== */
function onDevMenuEnter() { clearTimeout(devMenuHoverTimer); document.getElementById("devDropdownWrap").classList.add("open"); renderDevDropdownList(); refreshOverviewSilent(false); }
function onDevMenuLeave() { if (devMenuPinned) return; devMenuHoverTimer = setTimeout(() => { if (!devMenuPinned) document.getElementById("devDropdownWrap").classList.remove("open"); }, 200); }
function toggleDevMenu(ev) {
  ev.stopPropagation();
  const w = document.getElementById("devDropdownWrap");
  if (devMenuPinned && w.classList.contains("open")) { devMenuPinned = false; w.classList.remove("open"); }
  else { devMenuPinned = true; w.classList.add("open"); renderDevDropdownList(); refreshOverviewSilent(true); setTimeout(() => document.getElementById("devFilterInput")?.focus(), 40); }
}
function closeDevMenu() { devMenuPinned = false; document.getElementById("devDropdownWrap")?.classList.remove("open"); }
document.addEventListener("click", (e) => { if (!e.target.closest("#devDropdownWrap")) closeDevMenu(); if (!e.target.closest("#themeDropdownWrap")) closeThemeMenu(); if (!e.target.closest(".search-wrap")) document.getElementById("searchDD").style.display = "none"; if (!e.target.closest("#infoPopover") && !e.target.closest(".info-i-btn") && !e.target.closest(".status-chip") && !e.target.closest("#pollBadge")) closeInfoPopover(); });
document.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); const inp = document.getElementById("globalSearch"); if (inp) { inp.focus(); inp.select(); } return; } if (e.key === "Escape") { closeDevMenu(); closeThemeMenu(); closeInfoPopover(); closeMobileSidebar(); document.getElementById("searchDD").style.display = "none"; if (typeof closeTopoModal === 'function') closeTopoModal(); closeMetricsModal(); if (typeof closeDashModal === 'function') closeDashModal(); } });

function toggleDevCategory(ev, cat) {
  ev.stopPropagation();
  devMenuExpanded[cat] = !devMenuExpanded[cat];
  const totDevs = (overview.switches?.length || 0) + (overview.aps?.length || 0) + (overview.gateways?.length || 0) + (overview.nas?.length || 0);
  const cntEl = document.getElementById("sbDevCount"); if (cntEl) cntEl.textContent = String(totDevs);
  renderDevDropdownList();
}

function renderDevDropdownList() {
  const q = (document.getElementById("devFilterInput")?.value || "").trim().toLowerCase();
  const allSw = overview.switches || [], allAp = overview.aps || [], allGw = overview.gateways || [], allNas = overview.nas || [];
  const sws = allSw.filter(sw => !q || `${sw.hostname} ${sw.ip} ${sw.location} ${sw.model} switch`.toLowerCase().includes(q));
  const aps = allAp.filter(ap => !q || `${ap.hostname} ${ap.ip} ${ap.location} ${ap.model} ${(ap.ap_summary?.ssids||[]).join(" ")} wifi ap unifi`.toLowerCase().includes(q));
  const gws = allGw.filter(gw => !q || `${gw.hostname} ${gw.ip} ${gw.location} ${gw.model} firewall gateway arp`.toLowerCase().includes(q));
  const nass = allNas.filter(nd => !q || `${nd.hostname} ${nd.ip} ${nd.location} ${nd.model} ${nd.serial_num||""} nas storage synology`.toLowerCase().includes(q));
  document.getElementById("devMenuSummary").textContent = `${allSw.length} SW · ${allAp.length} AP · ${allGw.length} FW` + (allNas.length ? ` · ${allNas.length} NAS` : "");
  const el = document.getElementById("devMenuList");
  if (q && !sws.length && !aps.length && !gws.length && !nass.length) {
    el.innerHTML = `<div style="padding:18px;text-align:center;color:var(--muted);font-size:12.5px;">Không tìm thấy thiết bị phù hợp.</div>`;
    return;
  }

  function renderGroupedRows(list, rowFn) {
    const groups = {};
    list.forEach(item => { const loc = item.location || "Chưa phân tầng"; (groups[loc] = groups[loc] || []).push(item); });
    return Object.keys(groups).sort((a, b) => a.localeCompare(b, "vi")).map(loc =>
      `<div class="dev-group-hdr">${esc(loc)} (${groups[loc].length})</div>` + groups[loc].map(rowFn).join("")
    ).join("");
  }

  let html = "";

  // 1. Mục Switch (mở rộng ra list các switch)
  const swOpen = q ? sws.length > 0 : !!devMenuExpanded.switch;
  const swOk = sws.filter(x => x.last_poll_status === "ok").length;
  html += `<div class="dev-cat-hdr ${swOpen ? "open" : ""}" onclick="toggleDevCategory(event,'switch')">
    <div class="dev-cat-left"><span class="dev-cat-chev">${swOpen ? "&#9660;" : "&#9654;"}</span><span>Switch</span><span class="dev-cat-cnt">${sws.length}</span></div>
    <span class="dev-cat-sub">${swOk}/${sws.length} OK</span>
  </div>`;
  if (swOpen) {
    html += `<div class="dev-cat-body">${sws.length ? renderGroupedRows(sws, sw => {
      const dot = sw.last_poll_status === "ok" ? "ds-ok" : (sw.last_poll_status === "error" ? "ds-err" : "ds-pending");
      const pct = sw.counts.total ? Math.min(100, Math.round((sw.counts.active / sw.counts.total) * 100)) : 0;
      const cpuTxt = (sw.cpu_pct !== undefined && sw.cpu_pct >= 0) ? ` · CPU ${sw.cpu_pct}%` : "";
      return `<div class="dev-menu-item indented ${activeTab===sw.id?"selected":""}" onclick="closeDevMenu();selectTab(${sw.id})">
        <div class="dev-mi-left"><span class="dev-status-dot ${dot}" title="${esc(sw.last_poll_error || sw.last_poll_status)}"></span>
          <div style="min-width:0;"><div class="dev-mi-name">${esc(sw.hostname)}</div><div class="dev-mi-sub">${esc(sw.ip)}${sw.model?" · "+esc(sw.model):""}${cpuTxt}</div></div></div>
        <div class="dev-mi-right"><div class="dev-mi-ratio">${sw.counts.active}/${sw.counts.total}</div><div class="mini-bar"><div class="mini-bar-fill" style="width:${pct}%"></div></div></div>
      </div>`;
    }) : `<div style="padding:10px 24px;color:var(--muted);font-size:12px;">Chưa có Switch nào.</div>`}</div>`;
  }

  // 2. Mục Wi-Fi AP (UniFi) — mở rộng ra list các AP
  const apOpen = q ? aps.length > 0 : !!devMenuExpanded.ap;
  const apClientsTot = aps.reduce((acc, a) => acc + Math.max(0, a.clients_count || 0), 0);
  html += `<div class="dev-cat-hdr ${apOpen ? "open" : ""}" onclick="toggleDevCategory(event,'ap')">
    <div class="dev-cat-left"><span class="dev-cat-chev">${apOpen ? "&#9660;" : "&#9654;"}</span><span>Wi-Fi AP</span><span class="dev-cat-cnt">${aps.length}</span></div>
    <span class="dev-cat-sub">${aps.length ? `${apClientsTot} clients` : "UniFi SNMP"}</span>
  </div>`;
  if (apOpen) {
    html += `<div class="dev-cat-body">${aps.length ? renderGroupedRows(aps, ap => {
      const apTab = "ap_" + ap.id;
      const dot = ap.last_poll_status === "ok" ? "ds-ok" : (ap.last_poll_status === "error" ? "ds-err" : "ds-pending");
      const cl = ap.clients_count >= 0 ? ap.clients_count : 0;
      const cu = ap.ap_summary?.max_cu_pct;
      const cuTxt = cu !== undefined && cu > 0 ? ` · CU ${cu}%` : "";
      return `<div class="dev-menu-item indented ${activeTab===apTab?"selected":""}" onclick="closeDevMenu();selectTab('${apTab}')">
        <div class="dev-mi-left"><span class="dev-status-dot ${dot}" title="${esc(ap.last_poll_error || ap.last_poll_status)}"></span>
          <div style="min-width:0;"><div class="dev-mi-name">${esc(ap.hostname)}</div><div class="dev-mi-sub">${esc(ap.ip)}${ap.model?" · "+esc(ap.model):""}${cuTxt}</div></div></div>
        <div class="dev-mi-right"><span class="b-ap">${cl} clients</span></div>
      </div>`;
    }) : `<div style="padding:10px 24px;color:var(--muted);font-size:12px;">Chưa có Wi-Fi AP nào. <a style="color:var(--accent);font-weight:600;cursor:pointer;" onclick="openAddFromMenu('ap')">+ Thêm AP UniFi</a></div>`}</div>`;
  }

  // 3. Mục Firewall / Gateway — mở rộng ra list các Firewall
  if (gws.length || !q) {
    const gwOpen = q ? gws.length > 0 : !!devMenuExpanded.gateway;
    html += `<div class="dev-cat-hdr ${gwOpen ? "open" : ""}" onclick="toggleDevCategory(event,'gateway')">
      <div class="dev-cat-left"><span class="dev-cat-chev">${gwOpen ? "&#9660;" : "&#9654;"}</span><span>Firewall / Gateway</span><span class="dev-cat-cnt">${gws.length}</span></div>
      <span class="dev-cat-sub">${gws.length ? `${gws.reduce((s,g)=>s+(g.arp_count||0),0)} ARP` : ""}</span>
    </div>`;
    if (gwOpen) {
      html += `<div class="dev-cat-body">${gws.length ? gws.map(gw => {
        const gwTab = "gw_" + gw.id, dot = gw.last_poll_status === "ok" ? "ds-ok" : (gw.last_poll_status === "error" ? "ds-err" : "ds-pending");
        const c = gw.counts || { active: 0, total: 0 };
        const cpuTxt = (gw.cpu_pct !== undefined && gw.cpu_pct >= 0) ? ` · CPU ${gw.cpu_pct}%` : "";
        return `<div class="dev-menu-item indented ${activeTab===gwTab?"selected":""}" onclick="closeDevMenu();selectTab('${gwTab}')">
          <div class="dev-mi-left"><span class="dev-status-dot ${dot}"></span>
            <div style="min-width:0;"><div class="dev-mi-name">${esc(gw.hostname)}</div><div class="dev-mi-sub">${esc(gw.ip)}${gw.model?" · "+esc(gw.model):""}${cpuTxt}</div></div></div>
          <div class="dev-mi-right"><div class="dev-mi-ratio">${c.total?(c.active+"/"+c.total):""}</div><span class="badge b-info">${gw.arp_count || 0} ARP</span></div>
        </div>`;
      }).join("") : `<div style="padding:10px 24px;color:var(--muted);font-size:12px;">Chưa có Firewall / Gateway nào.</div>`}</div>`;
    }
  }

  // 4. Mục NAS / Storage (Synology)
  const nasOpen = q ? nass.length > 0 : !!devMenuExpanded.nas;
  const nasDisksTot = nass.reduce((s, nd) => s + (nd.nas_summary?.disk_total || 0), 0);
  html += `<div class="dev-cat-hdr ${nasOpen ? "open" : ""}" onclick="toggleDevCategory(event,'nas')">
    <div class="dev-cat-left"><span class="dev-cat-chev">${nasOpen ? "&#9660;" : "&#9654;"}</span><span>NAS / Storage</span><span class="dev-cat-cnt">${nass.length}</span></div>
    <span class="dev-cat-sub">${nass.length ? `${nasDisksTot} ổ cứng` : "Synology SNMP"}</span>
  </div>`;
  if (nasOpen) {
    html += `<div class="dev-cat-body">${nass.length ? nass.map(nd => {
      const nTab = "nas_" + nd.id;
      const dot = nd.last_poll_status === "ok" ? "ds-ok" : (nd.last_poll_status === "error" ? "ds-err" : "ds-pending");
      const ns = nd.nas_summary || {};
      const warnTag = (ns.disk_crit || ns.raid_issues) ? '<span class="badge b-err" style="font-size:10px;">Lỗi</span>' : (ns.disk_warn ? `<span class="badge b-recent" style="font-size:10px;">${ns.disk_warn} cảnh báo</span>` : `<span class="b-nas">${ns.max_vol_pct ?? 0}%</span>`);
      return `<div class="dev-menu-item indented ${activeTab===nTab?"selected":""}" onclick="closeDevMenu();selectTab('${nTab}')">
        <div class="dev-mi-left"><span class="dev-status-dot ${dot}" title="${esc(nd.last_poll_error || nd.last_poll_status)}"></span>
          <div style="min-width:0;"><div class="dev-mi-name">${esc(nd.hostname)}</div><div class="dev-mi-sub">${esc(nd.ip)}${nd.model?" · "+esc(nd.model):""}${ns.disk_total?` · ${ns.disk_total} ổ`:""}</div></div></div>
        <div class="dev-mi-right">${warnTag}</div>
      </div>`;
    }).join("") : `<div style="padding:10px 24px;color:var(--muted);font-size:12px;">Chưa có NAS nào. <a style="color:var(--accent);font-weight:600;cursor:pointer;" onclick="openAddFromMenu('nas')">+ Thêm NAS Synology</a></div>`}</div>`;
  }

  el.innerHTML = html;
}
async function openAddFromMenu(defaultRole = "switch") {
  closeDevMenu(); await selectTab("settings"); if (typeof openAddDevice === "function") openAddDevice(defaultRole);
}

function renderNavState() {
  document.getElementById("btnDashMenu")?.classList.toggle("active", activeTab === "dashboard");
  document.getElementById("btnDevMenu").classList.toggle("active", !["dashboard", "settings", "topo", "stats", "diag", "report"].includes(activeTab));
  document.getElementById("btnTopoMenu")?.classList.toggle("active", activeTab === "topo");
  document.getElementById("btnStatsMenu")?.classList.toggle("active", activeTab === "stats");
  document.getElementById("btnDiagMenu")?.classList.toggle("active", activeTab === "diag");
  document.getElementById("btnReportMenu")?.classList.toggle("active", activeTab === "report");
  document.getElementById("btnSettingsMenu").classList.toggle("active", activeTab === "settings");
  document.getElementById("mainContent")?.classList.toggle("topo-mode", activeTab === "topo");
  const bc = document.getElementById("navBreadcrumb");
  if (activeTab === "dashboard") bc.innerHTML = `<span class="bc-name">Dashboard</span><span class="bc-pill">${esc((window.dashState && dashState.activeLayoutName) || "Mặc định")}</span>`;
  else if (activeTab === "settings") bc.innerHTML = `<span class="bc-name">Cài đặt hệ thống</span>`;
  else if (activeTab === "topo") bc.innerHTML = `<span class="bc-name">Sơ đồ mạng</span>`;
  else if (activeTab === "stats") bc.innerHTML = `<span class="bc-name">Thống kê lưu lượng</span>`;
  else if (activeTab === "diag") bc.innerHTML = `<span class="bc-name">Chẩn đoán L1/L2 &amp; Quang DOM</span>`;
  else if (activeTab === "report") bc.innerHTML = `<span class="bc-name">Báo cáo Hạ tầng</span>`;
  else if (String(activeTab).startsWith("gw_")) {
    const gw = (overview.gateways || []).find(x => x.id === parseInt(String(activeTab).slice(3), 10));
    if (gw) {
      const dot = gw.last_poll_status === "ok" ? "ds-ok" : (gw.last_poll_status === "error" ? "ds-err" : "ds-pending");
      bc.innerHTML = `<span class="dev-status-dot ${dot}"></span><span class="bc-name">${esc(gw.hostname)}</span><span class="bc-pill">Firewall / Gateway</span><span class="mono" style="font-size:12px;">${esc(gw.ip)}</span><span class="bc-pill mono">${gw.counts?.active||0}/${gw.counts?.total||0} cổng · ${gw.arp_count||0} ARP</span>`;
    } else bc.textContent = "Firewall";
  } else if (String(activeTab).startsWith("ap_")) {
    const ap = (overview.aps || []).find(x => x.id === parseInt(String(activeTab).slice(3), 10));
    if (ap) {
      const dot = ap.last_poll_status === "ok" ? "ds-ok" : (ap.last_poll_status === "error" ? "ds-err" : "ds-pending");
      bc.innerHTML = `<span class="dev-status-dot ${dot}"></span><span class="bc-name">${esc(ap.hostname)}</span><span class="b-ap">Wi-Fi AP</span><span class="bc-pill">${esc(ap.location || "Chưa phân tầng")}</span><span class="mono" style="font-size:12px;">${esc(ap.ip)}</span><span class="bc-pill mono">${Math.max(0, ap.clients_count||0)} clients</span>`;
    } else bc.textContent = "Wi-Fi AP";
  } else if (String(activeTab).startsWith("nas_")) {
    const nd = (overview.nas || []).find(x => x.id === parseInt(String(activeTab).slice(4), 10));
    if (nd) {
      const dot = nd.last_poll_status === "ok" ? "ds-ok" : (nd.last_poll_status === "error" ? "ds-err" : "ds-pending");
      const ns = nd.nas_summary || {};
      bc.innerHTML = `<span class="dev-status-dot ${dot}"></span><span class="bc-name">${esc(nd.hostname)}</span><span class="b-nas">NAS / Storage</span><span class="bc-pill">${esc(nd.location || "Server Room")}</span><span class="mono" style="font-size:12px;">${esc(nd.ip)}</span><span class="bc-pill mono">${ns.disk_total||0} ổ · Vol ${ns.max_vol_pct??0}%</span>`;
    } else bc.textContent = "NAS / Storage";
  } else {
    const sw = (overview.switches || []).find(x => x.id === activeTab);
    if (sw) {
      const dot = sw.last_poll_status === "ok" ? "ds-ok" : (sw.last_poll_status === "error" ? "ds-err" : "ds-pending");
      bc.innerHTML = `<span class="dev-status-dot ${dot}"></span><span class="bc-name">${esc(sw.hostname)}</span><span class="bc-pill">${esc(sw.location || "Chưa phân tầng")}</span><span class="mono" style="font-size:12px;">${esc(sw.ip)}</span><span class="bc-pill mono">${sw.counts.active}/${sw.counts.total} cổng</span>`;
    } else bc.textContent = "Chưa có thiết bị nào.";
  }
  renderDevDropdownList();
}

function isValidTab(tab) {
  if (["dashboard", "settings", "topo", "stats", "diag", "report"].includes(tab)) return true;
  if (String(tab).startsWith("gw_")) return (overview.gateways || []).some(g => g.id === parseInt(String(tab).slice(3), 10));
  if (String(tab).startsWith("ap_")) return (overview.aps || []).some(a => a.id === parseInt(String(tab).slice(3), 10));
  if (String(tab).startsWith("nas_")) return (overview.nas || []).some(n => n.id === parseInt(String(tab).slice(4), 10));
  return (overview.switches || []).some(s => s.id === tab);
}


/* ==================== LAZY MODULE LOADER & URL PATH ROUTER (v3.0) ==================== */
const _LOADED_MODULES = {};
const _ASSET_VER = "3.1";

function ensureModule(name) {
  if (_LOADED_MODULES[name]) return _LOADED_MODULES[name];
  _LOADED_MODULES[name] = new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = `/static/js/${name}.js?v=${_ASSET_VER}`;
    s.onload = () => resolve();
    s.onerror = () => { delete _LOADED_MODULES[name]; reject(new Error("Không tải được module " + name + ".js")); };
    document.head.appendChild(s);
  });
  return _LOADED_MODULES[name];
}

function tabToPath(tab) {
  if (tab === "dashboard" || !tab) return "/";
  if (tab === "topo") return "/topology";
  if (tab === "stats") return "/stats";
  if (tab === "diag") return "/diagnostics";
  if (tab === "report") return "/reports";
  if (tab === "settings") return "/settings";
  const s = String(tab);
  if (s.startsWith("gw_")) return "/devices/gw/" + s.slice(3);
  if (s.startsWith("ap_")) return "/devices/ap/" + s.slice(3);
  if (s.startsWith("nas_")) return "/devices/nas/" + s.slice(4);
  return "/devices/sw/" + s;
}

function pathToTab(pathname) {
  const p = String(pathname || "/").replace(/\/+$/, "") || "/";
  if (p === "/" || p === "/index.html" || p === "/dashboard") return "dashboard";
  if (p === "/topology") return "topo";
  if (p === "/stats") return "stats";
  if (p === "/diagnostics") return "diag";
  if (p === "/reports") return "report";
  if (p === "/settings") return "settings";
  const m = p.match(/^\/devices\/(sw|gw|ap|nas)\/(\d+)$/);
  if (m) {
    const id = parseInt(m[2], 10);
    return m[1] === "sw" ? id : `${m[1]}_${id}`;
  }
  return "dashboard";
}

async function _dispatchTab(tab, preserveSelection = false) {
  if (tab === "dashboard") { await ensureModule("dashboard"); await loadDashboardTab(false); }
  else if (tab === "settings") { await ensureModule("settings"); await loadSettings(); }
  else if (tab === "stats") { await ensureModule("stats"); await loadStatsTab(); }
  else if (tab === "diag") { await ensureModule("diagnostics"); await loadDiagnosticsTab(); }
  else if (tab === "report") { await Promise.all([ensureModule("reports"), ensureModule("topology")]); await loadReportTab(); }
  else if (tab === "topo") { await ensureModule("topology"); await loadTopology(preserveSelection); }
  else if (String(tab).startsWith("gw_")) { await ensureModule("gateway"); await loadGateway(parseInt(String(tab).slice(3), 10), preserveSelection); }
  else if (String(tab).startsWith("ap_")) { await ensureModule("ap"); await loadAp(parseInt(String(tab).slice(3), 10), preserveSelection); }
  else if (String(tab).startsWith("nas_")) { await ensureModule("nas"); await loadNas(parseInt(String(tab).slice(4), 10), preserveSelection); }
  else { await ensureModule("switch"); await loadSwitch(tab, preserveSelection); }
}

async function loadOverview(keepTab = true) {
  try {
    lastOverviewFetch = Date.now();
    overview = await api("/api/overview");
    updatePollBadge();
    if (!keepTab || activeTab === null) {
      const fromUrl = pathToTab(window.location.pathname);
      activeTab = isValidTab(fromUrl) ? fromUrl : "dashboard";
    } else if (!isValidTab(activeTab)) {
      activeTab = "dashboard";
    }
    const targetUrl = tabToPath(activeTab);
    if (window.location.pathname !== targetUrl) {
      try { window.history.replaceState({ tab: activeTab }, "", targetUrl); } catch (_) {}
    }
    renderNavState();
    await _dispatchTab(activeTab, false);
  } catch (e) {
    document.getElementById("mainContent").innerHTML = `<div class="alert-box">Lỗi tải dữ liệu: ${esc(e.message)}</div>`;
  }
}

function updatePollBadge() {
  const ps = overview.poll_state || {};
  const txtEl = document.getElementById("pollBadgeTxt"), dotEl = document.getElementById("pollDot");
  const btn = document.getElementById("btnPollAll"), btnLbl = btn ? btn.querySelector("span") : null;
  if (ps.running) {
    if (txtEl) txtEl.textContent = "Đang quét...";
    if (dotEl) dotEl.className = "poll-dot running";
    if (btn) btn.disabled = true; if (btnLbl) btnLbl.textContent = "Đang quét...";
    if (!pollTimer) pollTimer = setInterval(checkPollProgress, 1800);
  } else {
    const sum = ps.last_summary || "", hasErr = /Lỗi\s+[1-9]/.test(sum);
    const mOk = sum.match(/Thành công\s+(\d+)/), mErr = sum.match(/Lỗi\s+(\d+)/);
    const compact = (mOk && mErr) ? `${mOk[1]} OK · ${mErr[1]} lỗi` : (mOk ? `${mOk[1]} OK` : (mErr ? `Lỗi ${mErr[1]}` : "Sẵn sàng"));
    if (txtEl) txtEl.textContent = compact;
    if (dotEl) dotEl.className = "poll-dot" + (hasErr ? " err" : "");
    if (btn) btn.disabled = false; if (btnLbl) btnLbl.textContent = "Quét ngay";
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
  }
}
function showPollStatusPopover(ev) {
  ev.stopPropagation();
  const ps = overview.poll_state || {}, fs = overview.fast_state || {};
  _openRawInfoPopover(ev.currentTarget, "Trạng thái thu thập SNMP",
    `<div><b>Trạng thái:</b> ${ps.running ? "Đang quét SNMP..." : "Sẵn sàng"}</div>` +
    (ps.current ? `<div><b>Đang xử lý:</b> ${esc(ps.current)}</div>` : "") +
    `<div><b>Quét gần nhất:</b> <span class="mono">${esc(ps.finished_at || "Chưa có")}</span></div>` +
    `<div><b>Kết quả:</b> ${esc(ps.last_summary || "Chưa chạy lượt quét nào")}</div>` +
    (fs.last_run_at ? `<div style="margin-top:6px;padding-top:6px;border-top:1px solid var(--border);"><b>Fast Poll (60s):</b> <span class="mono">${esc(fs.last_run_at)}</span><br><span style="color:var(--muted);">${esc(fs.last_summary || "")}</span></div>` : ""));
}

async function checkPollProgress() {
  try {
    lastOverviewFetch = Date.now();
    const ov = await api("/api/overview"), was = overview.poll_state?.running;
    overview = ov; updatePollBadge(); renderNavState();
    if (was && !ov.poll_state?.running) {
      if (activeTab === "dashboard" && typeof loadDashboardDataOnly === "function") await loadDashboardDataOnly(true);
      else await _dispatchTab(activeTab, true);
    }
  } catch (_) {}
}

async function triggerPoll(deviceId) {
  try {
    await api("/api/poll", { method: "POST", body: JSON.stringify(deviceId ? { device_id: deviceId } : {}) });
    overview.poll_state.running = true; overview.poll_state.current = "Đang khởi tạo...";
    updatePollBadge(); setTimeout(checkPollProgress, 700);
  } catch (e) { alert(e.message); }
}

async function selectTab(tab, pushUrl = true) {
  closeMobileSidebar(); closeInfoPopover(); closeThemeMenu();
  stopLiveTimer();
  if (tab !== "dashboard") {
    if (typeof stopDashAutoTimer === "function") stopDashAutoTimer();
    if (typeof closeDashModal === "function") closeDashModal();
  }
  activeTab = tab; selectedIfIndex = null; flashTargetIfIndex = null; showPortArpDetails = false; fgtTreeFilter = ""; fgtEditLayout = false;
  if (tab !== "topo") {
    topoSelected = null; topoHoverNode = null;
    if (typeof closeTopoModal === "function") closeTopoModal();
  }
  if (pushUrl) {
    const newPath = tabToPath(tab);
    if (window.location.pathname !== newPath) {
      try { window.history.pushState({ tab }, "", newPath); } catch (_) {}
    }
  }
  renderNavState();
  try {
    await _dispatchTab(tab, false);
  } catch (e) {
    document.getElementById("mainContent").innerHTML = `<div class="alert-box">Lỗi tải trang: ${esc(e.message)}</div>`;
  }
}

window.addEventListener("popstate", () => {
  const t = pathToTab(window.location.pathname);
  if (isValidTab(t)) selectTab(t, false);
});

/* ==================== SHARED FACEPLATE HELPERS ==================== */
function renderPortSocket(p, rowPos, isSfp) {
  const cls = `sock-${p.state} ${p.if_index !== null && p.if_index === selectedIfIndex ? "selected-sock" : ""} ${p.if_index !== null && p.if_index === flashTargetIfIndex ? "flash-sock" : ""}`;
  const evs = p.if_index !== null ? `onclick="pickPort(${p.if_index})" onmouseenter="showTip(event, ${p.if_index})" onmousemove="moveTip(event)" onmouseleave="hideTip()"` : "";
  const ddot = (p.diag_level === "crit" || p.diag_level === "warn") ? `<span class="diag-dot ${p.diag_level}" title="${esc(p.diag_summary || "")}"></span>` : "";
  if (isSfp) return `<div class="sfp-slot"><div class="port-lbl">${esc(shortPortLbl(p.name))}</div><div class="sfp ${cls}" ${evs}>${ddot}<div class="sfp-led"></div></div></div>`;
  return `<div class="rj45-slot">${rowPos==="up"?`<div class="port-lbl">${esc(shortPortLbl(p.name))}</div>`:""}<div class="rj45 ${rowPos} ${cls}" ${evs}>${ddot}<div class="tri-led"></div><div class="pins"></div></div>${rowPos==="down"?`<div class="port-lbl">${esc(shortPortLbl(p.name))}</div>`:""}</div>`;
}

function renderGroupGrid(slots, isSfp, blockSize) {
  let html = "";
  for (let i = 0; i < slots.length; i += blockSize) {
    const odd = [], even = [];
    slots.slice(i, i + blockSize).forEach((p, idx) => (idx % 2 === 0 ? odd : even).push(p));
    html += `<div class="port-group"><div class="port-row">${odd.map(p => renderPortSocket(p, "up", isSfp)).join("")}</div><div class="port-row">${even.map(p => renderPortSocket(p, "down", isSfp)).join("")}</div></div>`;
  }
  return html;
}

function buildSwitchFaceplateSlots(sw, ports) {
  const phys = ports.filter(p => p.is_physical);
  if (phys.length > 0) return { copperSlots: phys.filter(p => !isFiberMedia(p)).sort(portSortCmp), sfpSlots: phys.filter(p => isFiberMedia(p)).sort(portSortCmp) };
  return { copperSlots: Array.from({length: sw.copper_count}, (_,i)=>({if_index:null,name:"Port "+(i+1),state:"unused",media_type:"RJ45"})),
           sfpSlots: Array.from({length: sw.sfp_count}, (_,i)=>({if_index:null,name:"SFP "+(i+1),state:"unused",media_type:"SFP"})) };
}

function fgtPortSortKey(name) {
  const n = String(name || "").toLowerCase();
  if (n.startsWith("mgmt")) return [0, trailingNum(n), n];
  if (n.startsWith("ha")) return [1, trailingNum(n), n];
  if (n.startsWith("wan")) return [2, trailingNum(n), n];
  if (n.startsWith("dmz")) return [3, trailingNum(n), n];
  if (n.startsWith("port") || n.startsWith("internal")) return [4, trailingNum(n), n];
  if (n === "a" || n === "b") return [5, n.charCodeAt(0), n];
  return [6, trailingNum(n), n];
}

function buildGatewayFaceplateHtml(gw, ports) {
  const phys = ports.filter(p => p.is_physical);
  const sysCopper = phys.filter(p => !isFiberMedia(p) && /^(mgmt|ha|wan|dmz)/i.test(p.name)).sort((a,b)=>fgtPortSortKey(a.name)[0]-fgtPortSortKey(b.name)[0] || trailingNum(a.name)-trailingNum(b.name));
  const lanCopper = phys.filter(p => !isFiberMedia(p) && !/^(mgmt|ha|wan|dmz)/i.test(p.name)).sort((a,b)=>fgtPortSortKey(a.name)[0]-fgtPortSortKey(b.name)[0] || trailingNum(a.name)-trailingNum(b.name));
  const fiber = phys.filter(p => isFiberMedia(p)).sort((a,b)=>trailingNum(a.name)-trailingNum(b.name) || a.name.localeCompare(b.name));
  const blocks = [];
  if (sysCopper.length) blocks.push(`<div class="port-bank-wrap"><div class="port-bank">${renderGroupGrid(sysCopper, false, 6)}</div><div class="bank-cap">MGMT / HA / WAN / DMZ (${sysCopper.length})</div></div>`);
  if (lanCopper.length) blocks.push(`<div class="port-bank-wrap"><div class="port-bank">${renderGroupGrid(lanCopper, false, 12)}</div><div class="bank-cap">Đồng RJ45 (${lanCopper.length})</div></div>`);
  if (fiber.length) blocks.push(`<div class="port-bank-wrap"><div class="port-bank">${renderGroupGrid(fiber, true, 6)}</div><div class="bank-cap">Quang SFP / SFP+ (${fiber.length})</div></div>`);
  if (!blocks.length) return `<div style="color:var(--muted);padding:10px 0;">Chưa đọc được cổng vật lý từ FortiGate — bấm <b>Quét con này</b>.</div>`;
  const ledCls = !gw.has_secret ? "off" : (gw.last_poll_status === "error" ? "err" : "");
  return `<div class="rack-scroll"><div class="chassis">
    <div class="rack-ear"><div class="ear-hole"></div><div class="ear-hole"></div></div>
    <div class="chassis-panel">
      <div><div class="brand-mark">FIREWALL</div><div class="chassis-model">${esc(gw.model || gw.hostname)}</div></div>
      <div class="sys-leds"><div class="sys-led-row"><span class="sys-led ${ledCls}"></span>PWR / STAT</div><div class="sys-led-row"><span class="sys-led ${gw.last_poll_status==='ok'?'':'off'}"></span>SNMP</div></div>
    </div>
    <div class="ports-area">${blocks.join('<div class="sfp-divider"></div>')}</div>
    <div class="rack-ear right"><div class="ear-hole"></div><div class="ear-hole"></div></div>
  </div></div>`;
}

function renderHealthStrip(dev, c, yDays, extraCards = "") {
  const hasCpu = dev.cpu_pct !== undefined && dev.cpu_pct >= 0;
  const cpuSub = (dev.cpu_1m >= 0 || dev.cpu_5m >= 0) ? `1m: ${dev.cpu_1m>=0?dev.cpu_1m+"%":"—"} · 5m: ${dev.cpu_5m>=0?dev.cpu_5m+"%":"—"}` : (hasCpu ? "Tức thời" : "Chưa hỗ trợ OID");
  const hasMem = dev.mem_pct !== undefined && dev.mem_pct >= 0 && dev.mem_total_bytes > 0;
  const memSub = hasMem ? `${formatBytes(dev.mem_used_bytes)} / ${formatBytes(dev.mem_total_bytes)}` : "Chưa hỗ trợ OID";
  const hasTemp = dev.temp_c !== undefined && dev.temp_c >= 0;
  const tempLbl = dev.temp_state || (hasTemp ? (dev.temp_c >= 75 ? "Critical" : (dev.temp_c >= 60 ? "Warning" : "OK")) : "");
  const portTotal = c.total || 0, portPct = portTotal ? Math.round((c.active / portTotal) * 100) : 0;
  const hwHtml = (dev.fan_state || dev.psu_state)
    ? `<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:4px;font-size:12px;"><span>Fan: ${envBadge(dev.fan_state)}</span><span>PSU: ${envBadge(dev.psu_state)}</span></div>`
    : `<div class="hp-val" style="font-size:14px;color:var(--muted);">—</div><div class="hp-sub">Chưa hỗ trợ OID</div>`;
  const sp = sparklineCache[String(dev.id)] || {};
  const spCpu = renderSparklineHtml(sp.cpu, "#2563eb", dev.id, "cpu", "Xem lịch sử CPU");
  const spMem = renderSparklineHtml(sp.mem, "#16a34a", dev.id, "mem", "Xem lịch sử RAM");
  return `<div class="health-grid">
    <div class="hp-card" style="cursor:pointer;" onclick="openDeviceMetricsModal(${dev.id},'cpu')" title="Bấm xem biểu đồ lịch sử CPU"><div class="hp-top"><span class="hp-lbl">CPU</span><span class="hp-val">${hasCpu?(dev.cpu_pct+"%"):"—"}</span></div><div class="hp-bar"><div class="hp-fill ${hasCpu?pctLevel(dev.cpu_pct):"ok"}" style="width:${hasCpu?Math.min(100,dev.cpu_pct):0}%"></div></div><div class="hp-sub">${cpuSub}</div><div class="spark-slot" data-spark-dev="${dev.id}" data-spark-key="cpu" data-spark-col="#2563eb" data-spark-title="Xem lịch sử CPU">${spCpu}</div></div>
    <div class="hp-card" style="cursor:pointer;" onclick="openDeviceMetricsModal(${dev.id},'mem')" title="Bấm xem biểu đồ lịch sử RAM"><div class="hp-top"><span class="hp-lbl">RAM</span><span class="hp-val">${hasMem?(dev.mem_pct+"%"):"—"}</span></div><div class="hp-bar"><div class="hp-fill ${hasMem?pctLevel(dev.mem_pct):"ok"}" style="width:${hasMem?Math.min(100,dev.mem_pct):0}%"></div></div><div class="hp-sub">${memSub}</div><div class="spark-slot" data-spark-dev="${dev.id}" data-spark-key="mem" data-spark-col="#16a34a" data-spark-title="Xem lịch sử RAM">${spMem}</div></div>
    ${extraCards || `<div class="hp-card"><div class="hp-top"><span class="hp-lbl">Nhiệt độ</span><span class="hp-val">${hasTemp?(dev.temp_c+"°C"):"—"}</span></div><div class="hp-sub" style="margin-top:6px;">${hasTemp?envBadge(tempLbl):"Chưa hỗ trợ OID"}</div></div><div class="hp-card"><div class="hp-lbl">Quạt / Nguồn</div>${hwHtml}</div>`}
    <div class="hp-card"><div class="hp-top"><span class="hp-lbl">Cổng hoạt động</span><span class="hp-val">${c.active}/${portTotal}</span></div><div class="hp-bar"><div class="hp-fill ok" style="width:${portPct}%"></div></div><div class="hp-sub">Mới ngắt &le;${yDays}d: <b>${c.recent}</b> · Trống: <b>${c.unused}</b></div></div>
  </div>`;
}

function togglePortArpDrawer() {
  showPortArpDetails = !showPortArpDetails;
  if (String(activeTab).startsWith("gw_")) renderGatewayView();
  else renderSwitchView();
}

function pickPort(ifIndex, focusParent = false, shouldScroll = true) {
  if (selectedIfIndex !== ifIndex) showPortArpDetails = false;
  selectedIfIndex = ifIndex; flashTargetIfIndex = null;
  if (String(activeTab).startsWith("gw_")) {
    const ports = currentGatewayData?.ports || [];
    const pmap = {}; ports.forEach(p => pmap[p.if_index] = p);
    let cur = pmap[ifIndex];
    if (ports.some(x => x.parent_if_index === ifIndex)) fgtExpandedIds.add(ifIndex);
    while (cur && cur.parent_if_index && pmap[cur.parent_if_index]) {
      fgtExpandedIds.add(cur.parent_if_index);
      cur = pmap[cur.parent_if_index];
    }
    renderGatewayView();
    if (focusParent) setTimeout(() => document.getElementById("fgtParentSelect")?.focus(), 80);
  } else renderSwitchView();
  if (shouldScroll) {
    setTimeout(() => {
      const rowEl = document.getElementById("row-" + ifIndex);
      if (rowEl) {
        rowEl.scrollIntoView({ behavior: "smooth", block: "center" });
        rowEl.classList.remove("flash-row");
        void rowEl.offsetWidth;
        rowEl.classList.add("flash-row");
      }
    }, 60);
  }
}


function showTip(ev, ifIndex) {
  const src = String(activeTab).startsWith("gw_") ? currentGatewayData : currentSwitchData;
  const p = src?.ports?.find(x => x.if_index === ifIndex); if (!p) return;
  const tip = document.getElementById("tooltip"), sp = speedLabel(p.speed_mbps, p.oper_status);
  const domLine = p.dom ? `<br><span style="color:#7dd3fc;">Quang: Tx ${p.dom.tx_dbm!==null?p.dom.tx_dbm+" dBm":"—"} · Rx ${p.dom.rx_dbm!==null?p.dom.rx_dbm+" dBm":"—"}${p.dom.temp_c!==null?" · "+p.dom.temp_c+"°C":""}</span>` : "";
  const dgLine = p.diag_summary ? `<br><span style="color:${p.diag_level==='crit'?'#fca5a5':(p.diag_level==='warn'?'#fcd34d':'#cbd5e1')};">${esc(p.diag_summary)}</span>` : "";
  tip.innerHTML = `<b>${esc(p.name)}</b> — ${stateLabel(p.state)}<br><span style="color:#cbd5e1">${esc([p.media_type||"RJ45", sp!=="—"?sp:"", p.ip_addr||p.vlan||"", p.description||""].filter(Boolean).join(" · ") || "—")}</span>${domLine}${dgLine}`;
  tip.style.display = "block"; moveTip(ev);
}
function moveTip(ev) { const t = document.getElementById("tooltip"); t.style.left = Math.min(window.innerWidth-315, ev.clientX+14)+"px"; t.style.top = (ev.clientY+14)+"px"; }
function hideTip() { document.getElementById("tooltip").style.display = "none"; }


/* ==================== SMART GLOBAL SEARCH ==================== */
const sInput = document.getElementById("globalSearch"), sClear = document.getElementById("clearSearch"), sDD = document.getElementById("searchDD");
async function runGlobalSearch(showAll = false) {
  const q = sInput.value.trim(); if (q.length < 2) { sDD.style.display = "none"; return; }
  try {
    const data = await api(`/api/search?q=${encodeURIComponent(q)}${showAll ? "&all=1" : ""}`);
    if (!data.results.length) sDD.innerHTML = `<div class="search-item" style="color:var(--muted);cursor:default;">Không tìm thấy kết quả phù hợp.</div>`;
    else {
      let html = data.results.map(r => `<div class="search-item" onclick="jumpToResult(${r.device_id},${r.if_index},'${esc(r.role||"switch")}')">
        <div><b>${esc(r.hostname)}</b> → <span class="mono" style="color:var(--accent);font-weight:700;">${esc(r.port)}</span>
          ${r.is_uplink ? ' <span class="badge b-info">Uplink</span>' : (r.edge_label ? ` <span class="b-ap">${esc(r.edge_label)}</span>` : '')}
          <div style="font-size:12px;color:var(--muted);margin-top:2px;">${esc(r.reasons.join(" · "))}</div></div>
        <span class="badge b-${r.state}">${stateLabel(r.state)}</span></div>`).join("");
      if (data.hidden_uplink_count > 0) html += `<div class="search-foot"><span>Đã ẩn <b>${data.hidden_uplink_count}</b> cổng Uplink trung chuyển</span><a onclick="event.stopPropagation();runGlobalSearch(true)">Hiện tất cả</a></div>`;
      else if (showAll) html += `<div class="search-foot"><span>Đang hiển thị cả cổng Uplink trung chuyển</span><a onclick="event.stopPropagation();runGlobalSearch(false)">Chỉ hiện cổng đích</a></div>`;
      sDD.innerHTML = html;
    }
    sDD.style.display = "block";
  } catch (_) {}
}
sInput.addEventListener("input", () => { sClear.style.display = sInput.value.trim() ? "block" : "none"; clearTimeout(searchDebounce); searchDebounce = setTimeout(() => runGlobalSearch(false), 220); });
sClear.onclick = () => { sInput.value = ""; sClear.style.display = "none"; sDD.style.display = "none"; };
async function jumpToResult(devId, ifIndex, role = "switch") {
  sDD.style.display = "none";
  if (role === "ap") { await selectTab("ap_" + devId); return; }
  if (role === "nas") { await selectTab("nas_" + devId); return; }
  await selectTab(devId);
  selectedIfIndex = ifIndex; flashTargetIfIndex = ifIndex; showPortArpDetails = true;
  if (typeof renderSwitchView === "function") renderSwitchView();
  setTimeout(() => { const el = document.getElementById("row-" + ifIndex); if (el) { el.scrollIntoView({ behavior: "smooth", block: "center" }); el.classList.add("flash-row"); } }, 120);
}


/* ==================== PURE SVG METRICS & CHART ENGINE (v2.11 — 100% Offline) ==================== */
function fmtShortTime(ts, durSec = 86400) {
  const d = new Date(ts * 1000);
  const p = n => String(n).padStart(2, "0");
  if (durSec <= 2 * 86400) return `${p(d.getHours())}:${p(d.getMinutes())}`;
  if (durSec <= 35 * 86400) return `${p(d.getDate())}/${p(d.getMonth() + 1)} ${p(d.getHours())}h`;
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}`;
}
function fmtFullTime(ts) {
  const d = new Date(ts * 1000);
  const p = n => String(n).padStart(2, "0");
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}
function niceMaxVal(v) {
  if (!v || v <= 0) return 10;
  const exp = Math.pow(10, Math.floor(Math.log10(v)));
  const f = v / exp;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * exp;
}
function renderSparklineHtml(arr, col, devId, tab, title) {
  const clean = (arr || []).filter(x => x !== null && x !== undefined);
  if (clean.length < 2) return `<div class="spark-empty">Chờ dữ liệu 24h (60s/mẫu)</div>`;
  const w = 150, ht = 24, pad = 2;
  const minV = 0, maxV = Math.max(1, ...clean);
  const pts = arr.map((v, i) => {
    if (v === null || v === undefined) return null;
    const x = pad + (i / Math.max(1, arr.length - 1)) * (w - pad * 2);
    const y = ht - pad - ((v - minV) / (maxV - minV)) * (ht - pad * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).filter(Boolean);
  const pathD = "M " + pts.join(" L ");
  const lastX = pts[pts.length - 1].split(",")[0], firstX = pts[0].split(",")[0];
  const areaD = `${pathD} L ${lastX},${ht - pad} L ${firstX},${ht - pad} Z`;
  return `<div class="spark-wrap" title="${esc(title)}"><svg width="100%" height="${ht}" viewBox="0 0 ${w} ${ht}" preserveAspectRatio="none">
    <path d="${areaD}" fill="${col}" fill-opacity="0.13"/><path d="${pathD}" fill="none" stroke="${col}" stroke-width="1.6" stroke-linejoin="round"/></svg></div>`;
}
let _sparkFetchedAt = {};
async function refreshSparklinesAsync(kind, deviceId = null) {
  const did = deviceId || (kind === "gw" ? currentGatewayData?.gateway?.id : (kind === "ap" ? currentApData?.ap?.id : (kind === "nas" ? currentNasData?.nas?.id : currentSwitchData?.switch?.id)));
  if (!did) return;
  const key = String(did);
  if (_sparkFetchedAt[key] && (Date.now() - _sparkFetchedAt[key] < 30000) && sparklineCache[key]) {
    _patchSparklineSlots(key);
    return;
  }
  try {
    const res = await api(`/api/metrics/sparklines?hours=24&device_id=${did}`);
    Object.assign(sparklineCache, res.sparklines || {});
    _sparkFetchedAt[key] = Date.now();
    _patchSparklineSlots(key);
  } catch (_) {}
}
function _patchSparklineSlots(devKey) {
  const sp = sparklineCache[String(devKey)] || {};
  document.querySelectorAll(`.spark-slot[data-spark-dev="${devKey}"]`).forEach(el => {
    const k = el.getAttribute("data-spark-key");
    const col = el.getAttribute("data-spark-col") || "#2563eb";
    const ttl = el.getAttribute("data-spark-title") || "";
    el.innerHTML = renderSparklineHtml(sp[k], col, Number(devKey), k, ttl);
  });
}
async function loadTopoInspectorMiniChart(devId, ifIndex, expectedLinkKey) {
  const box = document.getElementById("tiMiniChartBox");
  if (!box) return;
  try {
    const data = await api(`/api/metrics/port/${devId}/${ifIndex}?range=6h`);
    if (!topoSelected || topoSelected.type !== "link" || topoSelected.key !== expectedLinkKey) return;
    const el = document.getElementById("tiMiniChartBox");
    if (!el) return;
    const pts = data.points || [];
    if (pts.length < 2) {
      el.innerHTML = `<div style="font-size:11px;color:var(--muted);text-align:center;padding:6px;">Chưa đủ dữ liệu 6h (chờ Fast Poll 60s)</div>`;
      el.style.display = "block";
      return;
    }
    const w = 285, ht = 74, pl = 38, pr = 6, pt = 6, pb = 15, cw = w - pl - pr, ch = ht - pt - pb;
    const maxV = niceMaxVal(Math.max(...pts.map(p => Math.max(p.in_avg || 0, p.out_avg || 0)), 1000));
    const t0 = pts[0].ts, t1 = Math.max(t0 + 1, pts[pts.length - 1].ts);
    const sx = ts => pl + ((ts - t0) / (t1 - t0)) * cw;
    const sy = v => pt + ch - (v / maxV) * ch;
    const buildPath = key => {
      let d = "", pen = false;
      pts.forEach(p => {
        const v = p[key];
        if (v === null || v === undefined) { pen = false; return; }
        d += (pen ? "L " : "M ") + `${sx(p.ts).toFixed(1)} ${sy(v).toFixed(1)} `;
        pen = true;
      });
      return d;
    };
    el.innerHTML = `<div style="display:flex;justify-content:space-between;font-size:10.4px;color:var(--muted);margin-bottom:2px;"><b>6 giờ gần nhất</b><span class="mono">Peak ↓${topoFmtBpsShort(data.summary.in_max)} ↑${topoFmtBpsShort(data.summary.out_max)}</span></div>
      <svg width="100%" viewBox="0 0 ${w} ${ht}" style="display:block;">
        <line x1="${pl}" y1="${pt}" x2="${w - pr}" y2="${pt}" stroke="var(--chart-grid)"/>
        <line x1="${pl}" y1="${pt + ch}" x2="${w - pr}" y2="${pt + ch}" stroke="var(--chart-zero)"/>
        <text x="${pl - 3}" y="${pt + 7}" text-anchor="end" font-size="7.5" fill="var(--chart-axis)" font-family="ui-monospace,monospace">${esc(topoFmtBpsShort(maxV).replace(" bps","b").replace(" Kbps","K").replace(" Mbps","M").replace(" Gbps","G"))}</text>
        <text x="${pl - 3}" y="${pt + ch}" text-anchor="end" font-size="7.5" fill="var(--chart-axis)" font-family="ui-monospace,monospace">0</text>
        <text x="${pl}" y="${ht - 2}" font-size="7.5" fill="var(--chart-axis)">${esc(fmtShortTime(t0, 21600))}</text>
        <text x="${w - pr}" y="${ht - 2}" text-anchor="end" font-size="7.5" fill="var(--chart-axis)">${esc(fmtShortTime(t1, 21600))}</text>
        <path d="${buildPath('in_avg')}" fill="none" stroke="#73BF69" stroke-width="1.6"/>
        <path d="${buildPath('out_avg')}" fill="none" stroke="#5794F2" stroke-width="1.6"/>
      </svg>`;
    el.style.display = "block";
  } catch (_) {}
}

/* Interactive Pure SVG Chart Renderer (supports line, area, mirror, peak band, status strip, crosshair, drag-zoom!) */
const _chartRegistry = {};
function hideChartTip() { const el = document.getElementById("chartTip"); if (el) el.style.display = "none"; }
function renderInteractiveChart(containerId, cfg) {
  const host = document.getElementById(containerId);
  if (!host) return;
  const svgId = containerId + "_svg";
  const allPts = cfg.points || [];
  if (!allPts.length) {
    host.innerHTML = `<div style="padding:38px 16px;text-align:center;color:var(--muted);font-size:13px;">Chưa có dữ liệu lịch sử trong khoảng thời gian này.<br><span style="font-size:11.8px;">Fast Poller đang tự động thu thập mỗi 60 giây sau khi khởi động dịch vụ.</span></div>`;
    return;
  }
  const W = 980, H = cfg.height || 300;
  const pl = 70, pr = 16, pt = 14, statusH = cfg.statusStrip ? 14 : 0, pb = 28 + statusH;
  const cw = W - pl - pr, ch = H - pt - pb;
  const tMin = allPts[0].ts, tMax = Math.max(tMin + 1, allPts[allPts.length - 1].ts), dur = Math.max(60, tMax - tMin);
  const mirror = !!cfg.mirror;
  const visSeries = (cfg.series || []).filter(s => !s.hidden);

  let yTop = 0, yBot = 0;
  if (cfg.yFixedMax !== undefined && !mirror) {
    yTop = cfg.yFixedMax;
  } else {
    let maxPos = 0, maxNeg = 0;
    visSeries.forEach(s => {
      allPts.forEach(p => {
        const va = p[s.key], vm = (cfg.showPeak && s.peakKey) ? p[s.peakKey] : va;
        const val = Math.max(va ?? 0, vm ?? 0);
        if (s.neg) maxNeg = Math.max(maxNeg, val); else maxPos = Math.max(maxPos, val);
      });
    });
    if (cfg.ceiling && !cfg.hideCeiling) {
      const cVal = cfg.ceiling;
      if (mirror) { if (maxPos > cVal * 0.4) maxPos = Math.max(maxPos, cVal * 1.05); if (maxNeg > cVal * 0.4) maxNeg = Math.max(maxNeg, cVal * 1.05); }
      else if (maxPos > cVal * 0.4) maxPos = Math.max(maxPos, cVal * 1.05);
    }
    if (mirror) {
      const m = niceMaxVal(Math.max(maxPos, maxNeg, cfg.minScale || 1000));
      yTop = m; yBot = -m;
    } else {
      yTop = niceMaxVal(Math.max(maxPos, cfg.minScale || 1000)); yBot = 0;
    }
  }
  const yRange = Math.max(1e-6, yTop - yBot);
  const sx = ts => pl + ((ts - tMin) / (tMax - tMin)) * cw;
  const sy = v => pt + ch - ((v - yBot) / yRange) * ch;
  const yZero = sy(0);
  const fmtY = cfg.fmtY || (v => formatBps(Math.abs(v)));

  let gridSvg = "";
  const ticks = mirror ? [yTop, yTop / 2, 0, -yTop / 2, yBot] : [yTop, yTop * 0.75, yTop * 0.5, yTop * 0.25, 0];
  ticks.forEach(tv => {
    const yy = sy(tv).toFixed(1);
    const isZ = Math.abs(tv) < 1e-6;
    gridSvg += `<line x1="${pl}" y1="${yy}" x2="${W - pr}" y2="${yy}" stroke="${isZ ? "var(--chart-zero)" : "var(--chart-grid)"}" stroke-width="1"/>`;
    gridSvg += `<text x="${pl - 8}" y="${(Number(yy) + 3.5).toFixed(1)}" text-anchor="end" font-size="10" fill="var(--chart-axis)" font-family="ui-monospace,monospace">${esc(fmtY(tv))}</text>`;
  });

  for (let i = 0; i <= 5; i++) {
    const tv = tMin + (i / 5) * (tMax - tMin);
    const xx = sx(tv).toFixed(1);
    gridSvg += `<line x1="${xx}" y1="${pt}" x2="${xx}" y2="${pt + ch}" stroke="var(--chart-grid-v)" stroke-width="1"/>`;
    gridSvg += `<text x="${xx}" y="${pt + ch + 15}" text-anchor="${i === 0 ? "start" : (i === 5 ? "end" : "middle")}" font-size="9.8" fill="var(--chart-axis)" font-family="ui-monospace,monospace">${esc(fmtShortTime(tv, dur))}</text>`;
  }

  if (cfg.ceiling && cfg.ceiling <= yTop) {
    const cy = sy(cfg.ceiling).toFixed(1);
    gridSvg += `<line x1="${pl}" y1="${cy}" x2="${W - pr}" y2="${cy}" stroke="#F2495C" stroke-width="1" stroke-dasharray="5 4" opacity="0.65"/>`;
    gridSvg += `<text x="${W - pr - 4}" y="${(Number(cy) - 3).toFixed(1)}" text-anchor="end" font-size="9.2" fill="#F2495C" font-weight="700">${esc(cfg.ceilingLabel || fmtY(cfg.ceiling))}</text>`;
  }
  if (mirror && cfg.ceiling && cfg.ceiling <= Math.abs(yBot)) {
    const cy2 = sy(-cfg.ceiling).toFixed(1);
    gridSvg += `<line x1="${pl}" y1="${cy2}" x2="${W - pr}" y2="${cy2}" stroke="#F2495C" stroke-width="1" stroke-dasharray="5 4" opacity="0.5"/>`;
  }

  let defsSvg = "", pathsSvg = "";
  visSeries.forEach((s, si) => {
    const sign = s.neg ? -1 : 1;
    let dLine = "", dArea = "", dPeak = "", segPts = [];
    const flushArea = () => {
      if (segPts.length >= 2 && s.area !== false) {
        const fx = segPts[0][0].toFixed(1), lx = segPts[segPts.length - 1][0].toFixed(1);
        dArea += `M ${segPts.map(q => q[0].toFixed(1) + "," + q[1].toFixed(1)).join(" L ")} L ${lx},${yZero.toFixed(1)} L ${fx},${yZero.toFixed(1)} Z `;
      }
      segPts = [];
    };
    let penL = false, penP = false;
    allPts.forEach(p => {
      const v = p[s.key];
      const xx = sx(p.ts);
      if (v === null || v === undefined) { penL = false; flushArea(); }
      else {
        const yy = sy(v * sign);
        dLine += (penL ? "L " : "M ") + `${xx.toFixed(1)} ${yy.toFixed(1)} `;
        segPts.push([xx, yy]);
        penL = true;
      }
      if (cfg.showPeak && s.peakKey) {
        const vp = p[s.peakKey];
        if (vp === null || vp === undefined) { penP = false; }
        else {
          dPeak += (penP ? "L " : "M ") + `${xx.toFixed(1)} ${sy(vp * sign).toFixed(1)} `;
          penP = true;
        }
      }
    });
    flushArea();
    if (dArea) {
      const gid = `${containerId}_g_${si}`;
      const topOp = cfg.stacked ? "0.32" : "0.24";
      defsSvg += s.neg
        ? `<linearGradient id="${gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="${s.color}" stop-opacity="0.01"/><stop offset="100%" stop-color="${s.color}" stop-opacity="${topOp}"/></linearGradient>`
        : `<linearGradient id="${gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="${s.color}" stop-opacity="${topOp}"/><stop offset="100%" stop-color="${s.color}" stop-opacity="0.01"/></linearGradient>`;
      pathsSvg += `<path d="${dArea}" fill="url(#${gid})"/>`;
    }
    if (dPeak && cfg.showPeak && s.peakKey && cfg.hasRollupPeak) pathsSvg += `<path d="${dPeak}" fill="none" stroke="${s.color}" stroke-width="1" stroke-dasharray="3 2" opacity="0.52"/>`;
    if (dLine) pathsSvg += `<path d="${dLine}" fill="none" stroke="${s.color}" stroke-width="${s.width || 1.6}" stroke-linejoin="round" stroke-linecap="round"/>`;
  });

  let statusSvg = "";
  if (cfg.statusStrip) {
    const syBar = pt + ch + 21;
    const bw = Math.max(1.2, cw / Math.max(1, allPts.length));
    statusSvg += `<rect x="${pl}" y="${syBar}" width="${cw}" height="6" rx="2" fill="var(--chart-empty-bar)"/>`;
    allPts.forEach(p => {
      const xx = sx(p.ts) - bw / 2;
      const col = p.oper === 1 ? ((p.up_ratio !== undefined && p.up_ratio < 0.99 && p.up_ratio > 0) ? "#FF9830" : "#73BF69") : (p.oper === 2 ? "#F2495C" : "#64748b");
      statusSvg += `<rect x="${Math.max(pl, xx).toFixed(1)}" y="${syBar}" width="${Math.min(bw + 0.4, pl + cw - Math.max(pl, xx)).toFixed(1)}" height="6" fill="${col}"/>`;
    });
    statusSvg += `<text x="${pl - 8}" y="${syBar + 5.8}" text-anchor="end" font-size="8.6" fill="var(--chart-axis)">Up/Dn</text>`;
  }

  _chartRegistry[containerId] = { cfg, W, H, pl, pr, pt, ch, cw, tMin, tMax, yTop, yBot, yRange, sx, sy, svgId };

  const rightHint = cfg.onZoom
    ? (cfg.zoomed
      ? `<button class="btn btn-sm" style="margin-left:auto;" onclick="onChartResetZoom('${containerId}')">↺ Reset Zoom</button>`
      : `<span style="margin-left:auto;font-size:11px;color:var(--muted);">Kéo chuột để zoom</span>`)
    : (cfg.hintText ? `<span style="margin-left:auto;font-size:11px;color:var(--muted);">${esc(cfg.hintText)}</span>` : "");

  const legHtml = (cfg.series || []).length ? `<div class="chart-legend">${(cfg.series || []).map((s, idx) => {
    let sMax = null;
    allPts.forEach(p => { const v = p[s.key]; if (v !== null && v !== undefined && (sMax === null || v > sMax)) sMax = v; });
    const statTxt = (sMax !== null && (cfg.series || []).length <= 8) ? `<span class="cleg-stat">${esc(fmtY(sMax))}</span>` : "";
    return `<span class="cleg-item ${s.hidden ? "off" : ""}" onclick="toggleChartSeries('${containerId}', ${idx})" title="Bấm ẩn/hiện đường · Đỉnh: ${sMax !== null ? esc(fmtY(sMax)) : "—"}"><span class="cleg-sw" style="background:${s.color};"></span><span>${esc(s.label)}</span>${statTxt}${cfg.showPeak && cfg.hasRollupPeak && s.peakKey ? ' <span style="font-size:10px;color:var(--muted);">(đứt = Max)</span>' : ""}</span>`;
  }).join("")}${rightHint}</div>` : "";

  host.innerHTML = `<svg id="${svgId}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;cursor:${cfg.onZoom ? "crosshair" : "default"};"
      onmousemove="onChartHover(event, '${containerId}')" onmouseleave="onChartLeave('${containerId}')"
      onmousedown="onChartDragStart(event, '${containerId}')">
    <defs>${defsSvg}</defs>
    <rect x="0" y="0" width="${W}" height="${H}" fill="var(--chart-bg)"/>
    ${gridSvg}${pathsSvg}${statusSvg}
    <rect id="${containerId}_sel" x="0" y="${pt}" width="0" height="${ch}" fill="var(--accent)" fill-opacity="0.18" stroke="var(--accent)" stroke-width="0.9" visibility="hidden"/>
    <line id="${containerId}_xhair" x1="0" y1="${pt}" x2="0" y2="${pt + ch}" stroke="var(--chart-xhair)" stroke-width="1" visibility="hidden"/>
    <g id="${containerId}_dots"></g>
  </svg>${legHtml}`;
}

let _chartDrag = null;
window.addEventListener("mousemove", (ev) => {
  if (!_chartDrag) return;
  const reg = _chartRegistry[_chartDrag.cid]; if (!reg) { _chartDrag = null; return; }
  const svgX = Math.max(reg.pl, Math.min(reg.pl + reg.cw, _clientToSvgX(ev, reg)));
  const sel = document.getElementById(_chartDrag.cid + "_sel");
  if (sel) {
    const x1 = Math.min(_chartDrag.x0, svgX), w = Math.abs(svgX - _chartDrag.x0);
    sel.setAttribute("x", x1.toFixed(1)); sel.setAttribute("width", w.toFixed(1)); sel.setAttribute("visibility", w > 4 ? "visible" : "hidden");
  }
});
window.addEventListener("mouseup", (ev) => {
  if (!_chartDrag) return;
  onChartDragEnd(ev, _chartDrag.cid);
});
function onChartResetZoom(cid) {
  const reg = _chartRegistry[cid];
  if (reg?.cfg?.onResetZoom) reg.cfg.onResetZoom();
  else resetMetricsZoom();
}
function _clientToSvgX(ev, reg) {
  const svg = document.getElementById(reg.svgId); if (!svg) return 0;
  const r = svg.getBoundingClientRect();
  if (!r.width) return 0;
  return ((ev.clientX - r.left) / r.width) * reg.W;
}
function onChartHover(ev, cid) {
  const reg = _chartRegistry[cid]; if (!reg) return;
  const svgX = Math.max(reg.pl, Math.min(reg.pl + reg.cw, _clientToSvgX(ev, reg)));
  if (_chartDrag && _chartDrag.cid === cid) {
    const sel = document.getElementById(cid + "_sel");
    if (sel) {
      const x1 = Math.min(_chartDrag.x0, svgX), w = Math.abs(svgX - _chartDrag.x0);
      sel.setAttribute("x", x1.toFixed(1)); sel.setAttribute("width", w.toFixed(1)); sel.setAttribute("visibility", w > 4 ? "visible" : "hidden");
    }
    return;
  }
  const pts = reg.cfg.points;
  const tHover = reg.tMin + ((svgX - reg.pl) / reg.cw) * (reg.tMax - reg.tMin);
  let lo = 0, hi = pts.length - 1;
  while (lo < hi) { const mid = (lo + hi) >> 1; if (pts[mid].ts < tHover) lo = mid + 1; else hi = mid; }
  const idx = (lo > 0 && Math.abs(pts[lo - 1].ts - tHover) < Math.abs(pts[lo].ts - tHover)) ? lo - 1 : lo;
  const p = pts[idx]; if (!p) return;
  const px = reg.sx(p.ts);
  const xh = document.getElementById(cid + "_xhair");
  if (xh) { xh.setAttribute("x1", px.toFixed(1)); xh.setAttribute("x2", px.toFixed(1)); xh.setAttribute("visibility", "visible"); }
  const dots = document.getElementById(cid + "_dots");
  let dHtml = "", rowsHtml = "";
  const fmtY = reg.cfg.fmtY || (v => formatBps(Math.abs(v)));
  (reg.cfg.series || []).forEach(s => {
    if (s.hidden) return;
    const v = p[s.key];
    if (v !== null && v !== undefined) {
      const yy = reg.sy(s.neg ? -v : v);
      dHtml += `<circle cx="${px.toFixed(1)}" cy="${yy.toFixed(1)}" r="3.6" fill="${s.color}" stroke="var(--chart-bg)" stroke-width="1.6"/>`;
      const mx = (reg.cfg.hasRollupPeak && s.peakKey && p[s.peakKey] !== null && p[s.peakKey] !== undefined) ? ` <span style="color:#cbd5e1;">(max ${esc(fmtY(p[s.peakKey]))})</span>` : "";
      rowsHtml += `<div class="ctip-row"><span class="ctip-lbl"><span class="ctip-bar" style="background:${s.color};"></span>${esc(s.label)}</span><span class="ctip-val">${esc(fmtY(v))}${mx}</span></div>`;
    } else {
      rowsHtml += `<div class="ctip-row"><span class="ctip-lbl"><span class="ctip-bar" style="background:#64748b;"></span>${esc(s.label)}</span><span class="ctip-val" style="color:var(--muted);font-weight:400;">—</span></div>`;
    }
  });
  if (dots) dots.innerHTML = dHtml;
  const stTxt = reg.cfg.statusStrip ? `<div style="margin-top:3px;font-size:10.5px;color:${p.oper===1?'#86efac':'#fca5a5'};">Trạng thái: ${p.oper===1?"Up":"Down"}${p.speed?` · ${p.speed>=1000?(p.speed/1000)+"G":p.speed+"M"}`:""}</div>` : "";
  const tip = document.getElementById("chartTip");
  tip.innerHTML = `<div class="ctip-hdr">${esc(fmtFullTime(p.ts))}</div>${rowsHtml}${stTxt}`;
  tip.style.display = "block";
  tip.style.left = Math.min(window.innerWidth - 245, ev.clientX + 14) + "px";
  tip.style.top = Math.min(window.innerHeight - 160, ev.clientY + 14) + "px";
}
function onChartLeave(cid) {
  const xh = document.getElementById(cid + "_xhair"); if (xh) xh.setAttribute("visibility", "hidden");
  const dots = document.getElementById(cid + "_dots"); if (dots) dots.innerHTML = "";
  const sel = document.getElementById(cid + "_sel"); if (sel && (!_chartDrag || _chartDrag.cid !== cid)) sel.setAttribute("visibility", "hidden");
  hideChartTip();
}
function onChartDragStart(ev, cid) {
  if (ev.button !== 0) return;
  const reg = _chartRegistry[cid]; if (!reg || !reg.cfg.onZoom) return;
  ev.preventDefault();
  hideChartTip();
  const x0 = Math.max(reg.pl, Math.min(reg.pl + reg.cw, _clientToSvgX(ev, reg)));
  _chartDrag = { cid, x0 };
}
function onChartDragEnd(ev, cid) {
  if (!_chartDrag || _chartDrag.cid !== cid) return;
  const reg = _chartRegistry[cid]; const x0 = _chartDrag.x0; _chartDrag = null;
  const sel = document.getElementById(cid + "_sel"); if (sel) sel.setAttribute("visibility", "hidden");
  if (!reg || !reg.cfg.onZoom) return;
  const x1 = Math.max(reg.pl, Math.min(reg.pl + reg.cw, _clientToSvgX(ev, reg)));
  if (Math.abs(x1 - x0) < 8) return;
  const fTs = Math.floor(reg.tMin + ((Math.min(x0, x1) - reg.pl) / reg.cw) * (reg.tMax - reg.tMin));
  const tTs = Math.ceil(reg.tMin + ((Math.max(x0, x1) - reg.pl) / reg.cw) * (reg.tMax - reg.tMin));
  if (tTs > fTs + 60) reg.cfg.onZoom(fTs, tTs);
}
function toggleChartSeries(cid, idx) {
  const reg = _chartRegistry[cid]; if (!reg) return;
  const s = reg.cfg.series[idx]; if (!s) return;
  s.hidden = !s.hidden;
  if (reg.cfg.onToggleSeries) reg.cfg.onToggleSeries(s.id || s.key, s.hidden);
  renderInteractiveChart(cid, reg.cfg);
}
function exportSvgById(svgId, filename, asPng = false) {
  const svg = document.getElementById(svgId); if (!svg) return;
  const clone = svg.cloneNode(true);
  clone.querySelectorAll('[id$="_xhair"],[id$="_sel"]').forEach(e => e.remove());
  const _cs = getComputedStyle(document.documentElement);
  const str = new XMLSerializer().serializeToString(clone).replace(/var\((--[a-z0-9-]+)\)/gi, (_, k) => (_cs.getPropertyValue(k).trim() || "#14171c"));
  if (!asPng) {
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([str], { type: "image/svg+xml;charset=utf-8" }));
    a.download = filename + ".svg"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1500); return;
  }
  const vb = (svg.getAttribute("viewBox") || "0 0 980 300").split(" ").map(Number);
  const img = new Image(), url = URL.createObjectURL(new Blob([str], { type: "image/svg+xml;charset=utf-8" }));
  img.onload = () => {
    const canvas = document.createElement("canvas"); canvas.width = Math.round((vb[2] || 980) * 2); canvas.height = Math.round((vb[3] || 300) * 2);
    const ctx = canvas.getContext("2d"); ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--chart-bg").trim() || "#14171c"; ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height); URL.revokeObjectURL(url);
    canvas.toBlob(b => { if (!b) return; const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = filename + ".png"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1500); }, "image/png");
  };
  img.src = url;
}

/* ==================== METRICS MODAL (PORT BANDWIDTH / DEVICE HEALTH / LIVE 5s) ==================== */
function stopLiveTimer() {
  if (livePollTimer) { clearInterval(livePollTimer); livePollTimer = null; }
  liveLastRaw = null;
}
function closeMetricsModal() {
  stopLiveTimer();
  metricsModalCtx = null;
  document.getElementById("metricsModal")?.remove();
  hideChartTip();
}
function _ensureMetricsModalEl() {
  let m = document.getElementById("metricsModal");
  if (!m) {
    m = document.createElement("div"); m.id = "metricsModal"; m.className = "modal-backdrop";
    m.onclick = (e) => { if (e.target === m) closeMetricsModal(); };
    m.innerHTML = `<div class="chart-modal-box" id="metricsModalBody"></div>`;
    document.body.appendChild(m);
  }
  return document.getElementById("metricsModalBody");
}
function _rangeButtonsHtml(cur, fnName, allowLive = false, isLive = false) {
  const btns = ["1h", "6h", "24h", "7d", "30d", "90d", "1y"].map(r =>
    `<button class="rng-btn ${(!isLive && cur === r) ? "active" : ""}" onclick="${fnName}('${r}')">${r === "1y" ? "1 năm" : r}</button>`
  ).join("");
  return `<div class="rng-group">${btns}</div>${allowLive ? `<button class="live-btn ${isLive ? "on" : ""}" onclick="toggleLivePortMode()"><span class="live-dot"></span>Live (5s)</button>` : ""}`;
}
function openPortMetricsModal(devId, ifIndex, startLive = false) {
  stopLiveTimer();
  metricsModalCtx = { type: "port", devId, ifIndex };
  metricsModalState.fromTs = null; metricsModalState.toTs = null; metricsModalState.live = !!startLive;
  liveBuf = []; liveLastRaw = null;
  _ensureMetricsModalEl().innerHTML = `<div style="padding:30px;text-align:center;color:var(--muted);">Đang tải biểu đồ lưu lượng...</div>`;
  if (startLive) startLivePortLoop();
  else loadPortMetricsModal();
}
function setPortModalRange(r) {
  stopLiveTimer(); metricsModalState.live = false; metricsModalState.range = r; metricsModalState.fromTs = null; metricsModalState.toTs = null;
  loadPortMetricsModal();
}
function resetMetricsZoom() {
  metricsModalState.fromTs = null; metricsModalState.toTs = null;
  if (metricsModalCtx?.type === "port") loadPortMetricsModal();
  else if (metricsModalCtx?.type === "device") loadDeviceMetricsModal();
}
function toggleLivePortMode() {
  if (!metricsModalCtx || metricsModalCtx.type !== "port") return;
  if (metricsModalState.live) {
    stopLiveTimer(); metricsModalState.live = false; loadPortMetricsModal();
  } else {
    metricsModalState.live = true; liveBuf = []; liveLastRaw = null; startLivePortLoop();
  }
}
async function startLivePortLoop() {
  renderLivePortModalShell();
  await pollLivePortOnce();
  livePollTimer = setInterval(pollLivePortOnce, 5000);
}
async function pollLivePortOnce() {
  if (!metricsModalCtx || metricsModalCtx.type !== "port" || !metricsModalState.live) { stopLiveTimer(); return; }
  const { devId, ifIndex } = metricsModalCtx;
  try {
    const res = await api(`/api/live/port/${devId}/${ifIndex}`);
    if (liveLastRaw && res.ts > liveLastRaw.ts && res.oper_status === 1 && liveLastRaw.oper_status === 1 && res.in_octets >= liveLastRaw.in_octets && res.out_octets >= liveLastRaw.out_octets) {
      const dt = res.ts - liveLastRaw.ts;
      const inBps = Math.round(((res.in_octets - liveLastRaw.in_octets) * 8) / dt);
      const outBps = Math.round(((res.out_octets - liveLastRaw.out_octets) * 8) / dt);
      liveBuf.push({ ts: Math.round(res.ts), in_avg: inBps, out_avg: outBps, oper: res.oper_status, speed: res.speed_mbps || 0 });
      if (liveBuf.length > 60) liveBuf.shift();
    }
    liveLastRaw = res;
    const st = document.getElementById("liveStatusText");
    if (st) st.textContent = liveBuf.length ? `Cập nhật ${fmtFullTime(Math.round(res.ts))} · ${liveBuf.length} mẫu (không ghi DB)` : "Đang chờ mẫu kế tiếp (5 giây) để tính tốc độ...";
    const lastIn = liveBuf.length ? liveBuf[liveBuf.length - 1].in_avg : 0;
    const lastOut = liveBuf.length ? liveBuf[liveBuf.length - 1].out_avg : 0;
    const maxIn = liveBuf.length ? Math.max(...liveBuf.map(x => x.in_avg)) : 0;
    const maxOut = liveBuf.length ? Math.max(...liveBuf.map(x => x.out_avg)) : 0;
    const ki = document.getElementById("liveKpiRow");
    if (ki) ki.innerHTML = `
      <div class="ckpi"><div class="ckpi-lbl">Download (Hiện tại)</div><div class="ckpi-val" style="color:#73BF69;">${esc(formatBps(lastIn))}</div></div>
      <div class="ckpi"><div class="ckpi-lbl">Upload (Hiện tại)</div><div class="ckpi-val" style="color:#5794F2;">${esc(formatBps(lastOut))}</div></div>
      <div class="ckpi"><div class="ckpi-lbl">Peak In (5p)</div><div class="ckpi-val">${esc(formatBps(maxIn))}</div></div>
      <div class="ckpi"><div class="ckpi-lbl">Peak Out (5p)</div><div class="ckpi-val">${esc(formatBps(maxOut))}</div></div>
      <div class="ckpi"><div class="ckpi-lbl">Trạng thái</div><div class="ckpi-val">${res.oper_status===1?'<span class="badge b-active">Up</span>':'<span class="badge b-err">Down</span>'}</div></div>`;
    renderInteractiveChart("metricsChartArea", {
      points: liveBuf, height: 300, mirror: metricsModalState.mirror, statusStrip: true,
      hintText: "Chế độ Live (5s/mẫu · không lưu DB)",
      ceiling: res.speed_mbps ? res.speed_mbps * 1e6 : 0, fmtY: v => formatBps(Math.abs(v)),
      series: [
        { key: "in_avg", label: "Download (In)", color: "#73BF69" },
        { key: "out_avg", label: "Upload (Out)", color: "#5794F2", neg: metricsModalState.mirror },
      ],
    });
  } catch (e) {
    const st = document.getElementById("liveStatusText");
    if (st) st.textContent = "Lỗi đọc SNMP Live: " + e.message;
  }
}
function renderLivePortModalShell() {
  const { devId, ifIndex } = metricsModalCtx;
  _ensureMetricsModalEl().innerHTML = `
    <div class="chart-hdr">
      <div>
        <div style="font-size:15.5px;font-weight:700;">&#128308; Giám sát Live 5 giây — Thiết bị #${devId} / ifIndex ${ifIndex}</div>
        <div id="liveStatusText" style="font-size:12px;color:var(--muted);margin-top:2px;">Đang lấy mẫu SNMP trực tiếp (không ghi vào metrics.db)...</div>
      </div>
      <button class="ti-close" onclick="closeMetricsModal()">×</button>
    </div>
    <div class="chart-toolbar">
      ${_rangeButtonsHtml(metricsModalState.range, "setPortModalRange", true, true)}
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <button class="topo-toggle ${metricsModalState.mirror?'on':''}" onclick="metricsModalState.mirror=!metricsModalState.mirror;renderLivePortModalShell();pollLivePortOnce()">Mirror</button>
        <button class="btn btn-sm" onclick="exportSvgById('metricsChartArea_svg','live_port_${devId}_${ifIndex}',false)">SVG</button>
        <button class="btn btn-sm" onclick="exportSvgById('metricsChartArea_svg','live_port_${devId}_${ifIndex}',true)">PNG</button>
      </div>
    </div>
    <div id="liveKpiRow" class="chart-kpi-row"></div>
    <div id="metricsChartArea" class="chart-svg-wrap"></div>`;
}
async function loadPortMetricsModal() {
  if (!metricsModalCtx || metricsModalCtx.type !== "port") return;
  const { devId, ifIndex } = metricsModalCtx;
  const st = metricsModalState;
  const q = st.fromTs && st.toTs ? `from=${st.fromTs}&to=${st.toTs}` : `range=${encodeURIComponent(st.range)}`;
  try {
    const data = await api(`/api/metrics/port/${devId}/${ifIndex}?${q}`);
    const s = data.summary, d = data.device, p = data.port;
    const spdBps = (s.speed_mbps || p.speed_mbps || 0) * 1e6;
    const csvUrl = `/api/metrics/export?type=port&id=${devId}&if_index=${ifIndex}&${q}`;
    const hasRollup = String(data.source || "").includes("5m") || String(data.source || "").includes("1h") || String(data.source || "").includes("1d");
    const pts = st.pct && spdBps > 0 ? data.points.map(x => ({
      ...x,
      in_avg: x.in_avg !== null ? +(x.in_avg / spdBps * 100).toFixed(2) : null,
      in_max: x.in_max !== null ? +(x.in_max / spdBps * 100).toFixed(2) : null,
      out_avg: x.out_avg !== null ? +(x.out_avg / spdBps * 100).toFixed(2) : null,
      out_max: x.out_max !== null ? +(x.out_max / spdBps * 100).toFixed(2) : null,
    })) : data.points;
    _ensureMetricsModalEl().innerHTML = `
      <div class="chart-hdr">
        <div>
          <div style="font-size:15.5px;font-weight:700;">&#128200; ${esc(d.hostname)} — <span class="mono">${esc(p.name)}</span> ${p.description ? `<span style="color:var(--muted);font-weight:500;">(${esc(p.description)})</span>` : ""}</div>
          <div style="font-size:11.8px;color:var(--muted);margin-top:2px;">Nguồn dữ liệu: <b>${esc(data.source)}</b> (${s.samples} điểm) · ${p.member_ports ? "Thành viên: " + esc(formatPortListCompact(p.member_ports)) + " · " : ""}Tốc độ link: <b>${s.speed_mbps || p.speed_mbps || "—"} Mbps</b></div>
        </div>
        <button class="ti-close" onclick="closeMetricsModal()">×</button>
      </div>
      <div class="chart-toolbar">
        ${_rangeButtonsHtml(st.range, "setPortModalRange", true, false)}
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          <button class="topo-toggle ${st.mirror?'on':''}" onclick="metricsModalState.mirror=!metricsModalState.mirror;loadPortMetricsModal()">Mirror</button>
          <button class="topo-toggle ${st.pct?'on':''}" ${spdBps>0?'':'disabled'} onclick="metricsModalState.pct=!metricsModalState.pct;loadPortMetricsModal()">% Util</button>
          ${hasRollup ? `<button class="topo-toggle ${st.showPeak?'on':''}" onclick="metricsModalState.showPeak=!metricsModalState.showPeak;loadPortMetricsModal()">Đường Peak</button>` : ""}
          <a class="btn btn-sm" style="text-decoration:none;" href="${csvUrl}">CSV</a>
          <button class="btn btn-sm" onclick="exportSvgById('metricsChartArea_svg','port_${devId}_${ifIndex}_${st.range}',false)">SVG</button>
          <button class="btn btn-sm" onclick="exportSvgById('metricsChartArea_svg','port_${devId}_${ifIndex}_${st.range}',true)">PNG</button>
        </div>
      </div>
      <div class="chart-kpi-row">
        <div class="ckpi"><div class="ckpi-lbl">Download Avg / P95</div><div class="ckpi-val" style="color:#73BF69;">${esc(formatBps(s.in_avg))}</div><div class="ckpi-sub">P95: ${esc(formatBps(s.in_p95))} · Peak: ${esc(formatBps(s.in_max))}</div></div>
        <div class="ckpi"><div class="ckpi-lbl">Upload Avg / P95</div><div class="ckpi-val" style="color:#5794F2;">${esc(formatBps(s.out_avg))}</div><div class="ckpi-sub">P95: ${esc(formatBps(s.out_p95))} · Peak: ${esc(formatBps(s.out_max))}</div></div>
        <div class="ckpi"><div class="ckpi-lbl">Tổng Download</div><div class="ckpi-val">${esc(formatBytes(s.in_total_bytes))}</div><div class="ckpi-sub">Trong khung đang xem</div></div>
        <div class="ckpi"><div class="ckpi-lbl">Tổng Upload</div><div class="ckpi-val">${esc(formatBytes(s.out_total_bytes))}</div><div class="ckpi-sub">Trong khung đang xem</div></div>
        <div class="ckpi"><div class="ckpi-lbl">Uptime cổng</div><div class="ckpi-val">${s.uptime_pct}%</div><div class="ckpi-sub">${s.samples} mẫu</div></div>
      </div>
      <div id="metricsChartArea" class="chart-svg-wrap"></div>`;
    renderInteractiveChart("metricsChartArea", {
      points: pts, height: 320, mirror: st.mirror, statusStrip: true,
      hasRollupPeak: hasRollup, showPeak: st.showPeak, zoomed: !!(st.fromTs && st.toTs),
      minScale: st.pct ? 5 : 1000,
      ceiling: st.pct ? 100 : (spdBps > 0 ? spdBps : 0),
      ceilingLabel: st.pct ? "100% link" : ((s.speed_mbps || p.speed_mbps) + " Mbps"),
      fmtY: v => st.pct ? (Math.abs(v).toFixed(1) + "%") : formatBps(Math.abs(v)),
      onZoom: (ft, tt) => { metricsModalState.fromTs = ft; metricsModalState.toTs = tt; loadPortMetricsModal(); },
      onResetZoom: resetMetricsZoom,
      series: [
        { key: "in_avg", peakKey: "in_max", label: "Download (In)", color: "#73BF69" },
        { key: "out_avg", peakKey: "out_max", label: "Upload (Out)", color: "#5794F2", neg: st.mirror },
      ],
    });
  } catch (e) { _ensureMetricsModalEl().innerHTML = `<div class="alert-box">Lỗi tải biểu đồ cổng: ${esc(e.message)}</div>`; }
}

function openDeviceMetricsModal(devId, metricTab = "cpu") {
  stopLiveTimer();
  metricsModalCtx = { type: "device", devId };
  metricsModalState.metricTab = metricTab; metricsModalState.fromTs = null; metricsModalState.toTs = null; metricsModalState.live = false;
  _ensureMetricsModalEl().innerHTML = `<div style="padding:30px;text-align:center;color:var(--muted);">Đang tải lịch sử sức khỏe thiết bị...</div>`;
  loadDeviceMetricsModal();
}
function setDevModalRange(r) { metricsModalState.range = r; metricsModalState.fromTs = null; metricsModalState.toTs = null; loadDeviceMetricsModal(); }
async function loadDeviceMetricsModal() {
  if (!metricsModalCtx || metricsModalCtx.type !== "device") return;
  const { devId } = metricsModalCtx; const st = metricsModalState;
  const q = st.fromTs && st.toTs ? `from=${st.fromTs}&to=${st.toTs}` : `range=${encodeURIComponent(st.range)}`;
  try {
    const data = await api(`/api/metrics/device/${devId}?${q}`);
    const d = data.device, sm = data.summary, csvUrl = `/api/metrics/export?type=device&id=${devId}&${q}`;
    const hasRollup = String(data.source || "").includes("5m") || String(data.source || "").includes("1h") || String(data.source || "").includes("1d");
    const isGw = d.role === "gateway", isAp = d.role === "ap";
    const mt = st.metricTab;
    const sessLbl = isAp ? "Wi-Fi Clients" : "Active Sessions";
    const cfgMap = {
      cpu: { label: "CPU (%)", color: "#5794F2", k: "cpu_avg", pk: "cpu_max", fmt: v => v.toFixed(1) + "%", maxFix: 100 },
      mem: { label: "RAM (%)", color: "#73BF69", k: "mem_avg", pk: "mem_max", fmt: v => v.toFixed(1) + "%", maxFix: 100 },
      temp: { label: "Nhiệt độ (°C)", color: "#F2495C", k: "temp_max", pk: null, fmt: v => v.toFixed(1) + "°C", minS: 60 },
      sess: { label: sessLbl, color: isAp ? "#2DD4BF" : "#FF9830", k: "sess_avg", pk: "sess_max", fmt: v => Math.round(v).toLocaleString("vi-VN"), minS: isAp ? 10 : 100 },
    };
    const c = cfgMap[mt] || cfgMap.cpu;
    _ensureMetricsModalEl().innerHTML = `
      <div class="chart-hdr">
        <div>
          <div style="font-size:15.5px;font-weight:700;">&#128200; ${esc(d.hostname)} (${esc(d.ip)}) — Lịch sử tài nguyên</div>
          <div style="font-size:11.8px;color:var(--muted);margin-top:2px;">Nguồn dữ liệu: <b>${esc(data.source)}</b> (${sm.samples} điểm)</div>
        </div>
        <button class="ti-close" onclick="closeMetricsModal()">×</button>
      </div>
      <div class="chart-toolbar">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          ${_rangeButtonsHtml(st.range, "setDevModalRange", false, false)}
          <div class="rng-group">
            <button class="rng-btn ${mt==='cpu'?'active':''}" onclick="metricsModalState.metricTab='cpu';loadDeviceMetricsModal()">CPU</button>
            <button class="rng-btn ${mt==='mem'?'active':''}" onclick="metricsModalState.metricTab='mem';loadDeviceMetricsModal()">RAM</button>
            <button class="rng-btn ${mt==='temp'?'active':''}" onclick="metricsModalState.metricTab='temp';loadDeviceMetricsModal()">Nhiệt độ</button>
            ${(isGw || isAp) ? `<button class="rng-btn ${mt==='sess'?'active':''}" onclick="metricsModalState.metricTab='sess';loadDeviceMetricsModal()">${isAp?'Clients':'Sessions'}</button>` : ""}
          </div>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          ${hasRollup ? `<button class="topo-toggle ${st.showPeak?'on':''}" onclick="metricsModalState.showPeak=!metricsModalState.showPeak;loadDeviceMetricsModal()">Đường Peak</button>` : ""}
          <a class="btn btn-sm" style="text-decoration:none;" href="${csvUrl}">CSV</a>
          <button class="btn btn-sm" onclick="exportSvgById('devMetricsArea_svg','device_${devId}_${mt}_${st.range}',false)">SVG</button>
          <button class="btn btn-sm" onclick="exportSvgById('devMetricsArea_svg','device_${devId}_${mt}_${st.range}',true)">PNG</button>
        </div>
      </div>
      <div class="chart-kpi-row">
        <div class="ckpi"><div class="ckpi-lbl">CPU Avg / Max</div><div class="ckpi-val">${sm.cpu.avg!==null?sm.cpu.avg+"%":"—"}</div><div class="ckpi-sub">Max: ${sm.cpu.max!==null?sm.cpu.max+"%":"—"}</div></div>
        <div class="ckpi"><div class="ckpi-lbl">RAM Avg / Max</div><div class="ckpi-val">${sm.mem.avg!==null?sm.mem.avg+"%":"—"}</div><div class="ckpi-sub">Max: ${sm.mem.max!==null?sm.mem.max+"%":"—"}</div></div>
        ${(isGw || isAp) ? `<div class="ckpi"><div class="ckpi-lbl">${isAp?'Clients':'Sessions'} Avg / Max</div><div class="ckpi-val">${sm.sess.avg!==null?Math.round(sm.sess.avg).toLocaleString("vi-VN"):"—"}</div><div class="ckpi-sub">Max: ${sm.sess.max!==null?Math.round(sm.sess.max).toLocaleString("vi-VN"):"—"}</div></div>` : ""}
      </div>
      <div id="devMetricsArea" class="chart-svg-wrap"></div>`;
    renderInteractiveChart("devMetricsArea", {
      points: data.points, height: 300, hasRollupPeak: hasRollup, showPeak: st.showPeak, zoomed: !!(st.fromTs && st.toTs),
      yFixedMax: c.maxFix, minScale: c.minS || 10, fmtY: c.fmt,
      onZoom: (ft, tt) => { metricsModalState.fromTs = ft; metricsModalState.toTs = tt; loadDeviceMetricsModal(); },
      onResetZoom: resetMetricsZoom,
      series: [{ key: c.k, peakKey: c.pk, label: c.label, color: c.color }],
    });
  } catch (e) { _ensureMetricsModalEl().innerHTML = `<div class="alert-box">Lỗi tải lịch sử thiết bị: ${esc(e.message)}</div>`; }
}


/* ==================== v2.13: PORT DIAGNOSTICS & OPTICAL DOM HELPERS ==================== */
function _domValCls(val, loWarn, loCrit, hiWarn, hiCrit) {
  if (val === null || val === undefined) return "";
  if ((loCrit !== null && val <= loCrit) || (hiCrit !== null && val >= hiCrit)) return "dom-crit";
  if ((loWarn !== null && val <= loWarn) || (hiWarn !== null && val >= hiWarn)) return "dom-warn";
  return "dom-ok";
}
function diagBadgeHtml(lvl) {
  if (lvl === "crit") return `<span class="badge b-err">Nghiêm trọng</span>`;
  if (lvl === "warn") return `<span class="badge b-recent">Cảnh báo</span>`;
  return `<span class="badge b-active">Bình thường</span>`;
}
function renderPortDiagAndDomHtml(p) {
  if (!p) return "";
  let html = "";
  const dom = p.dom;
  if (dom) {
    const th = dom.thresholds || {};
    const rxCls = _domValCls(dom.rx_dbm, th.rx_lo_warn ?? -13, th.rx_lo_alarm ?? -17, th.rx_hi_warn ?? -0.5, th.rx_hi_alarm ?? 0.5);
    const txCls = _domValCls(dom.tx_dbm, th.tx_lo_warn ?? -8.5, th.tx_lo_alarm ?? -10.5, th.tx_hi_warn ?? 1.0, th.tx_hi_alarm ?? 2.0);
    const tpCls = _domValCls(dom.temp_c, null, null, th.temp_hi_warn ?? 58, th.temp_hi_alarm ?? 70);
    const biCls = _domValCls(dom.bias_ma, null, null, th.bias_hi_warn ?? 60, th.bias_hi_alarm ?? 80);
    const meta = [dom.vendor, dom.model, dom.wavelength_nm ? dom.wavelength_nm + "nm" : "", dom.distance_m ? (dom.distance_m >= 1000 ? (dom.distance_m/1000) + "km" : dom.distance_m + "m") : "", dom.serial ? "S/N: " + dom.serial : ""].filter(Boolean).join(" · ");
    html += `<div class="diag-panel ${dom.status === 'crit' ? 'crit' : (dom.status === 'warn' ? 'warn' : '')}">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
        <b>&#128225; Công suất quang SFP / Optical DOM ${meta ? `<span class="mono" style="font-weight:500;color:var(--muted);font-size:11.5px;">(${esc(meta)})</span>` : ""}</b>
        ${diagBadgeHtml(dom.status)}
      </div>
      <div class="dom-grid">
        <div class="dom-cell"><div class="dom-lbl">Rx Power (Thu)</div><div class="dom-val ${rxCls}">${dom.rx_dbm !== null && dom.rx_dbm !== undefined ? dom.rx_dbm.toFixed(2) + " dBm" : "—"}</div></div>
        <div class="dom-cell"><div class="dom-lbl">Tx Power (Phát)</div><div class="dom-val ${txCls}">${dom.tx_dbm !== null && dom.tx_dbm !== undefined ? dom.tx_dbm.toFixed(2) + " dBm" : "—"}</div></div>
        <div class="dom-cell"><div class="dom-lbl">Nhiệt độ Module</div><div class="dom-val ${tpCls}">${dom.temp_c !== null && dom.temp_c !== undefined ? dom.temp_c.toFixed(1) + " °C" : "—"}</div></div>
        <div class="dom-cell"><div class="dom-lbl">Dòng Bias Laser</div><div class="dom-val ${biCls}">${dom.bias_ma !== null && dom.bias_ma !== undefined ? dom.bias_ma.toFixed(2) + " mA" : "—"}</div></div>
        <div class="dom-cell"><div class="dom-lbl">Điện áp cấp</div><div class="dom-val">${dom.voltage_v !== null && dom.voltage_v !== undefined ? dom.voltage_v.toFixed(3) + " V" : "—"}</div></div>
      </div>
    </div>`;
  }

  const totCnt = (p.in_errors || 0) + (p.out_errors || 0) + (p.fcs_errors || 0) + (p.in_discards || 0) + (p.out_discards || 0) + (p.late_collisions || 0) + (p.frame_too_longs || 0);
  const dItems = p.diag_items || [];
  if (dItems.length || totCnt > 0 || p.diag_level === "warn" || p.diag_level === "crit") {
    const rateTxt = [
      p.fcs_rate > 0 ? `FCS +${p.fcs_rate}/p` : "",
      p.err_in_rate > 0 ? `InErr +${p.err_in_rate}/p${p.err_in_pct > 0 ? ` (${p.err_in_pct}%)` : ""}` : "",
      p.err_out_rate > 0 ? `OutErr +${p.err_out_rate}/p${p.err_out_pct > 0 ? ` (${p.err_out_pct}%)` : ""}` : "",
      p.disc_out_rate > 0 ? `OutDisc +${p.disc_out_rate}/p${p.disc_out_pct > 0 ? ` (${p.disc_out_pct}%)` : ""}` : "",
      p.disc_in_rate > 0 ? `InDisc +${p.disc_in_rate}/p${p.disc_in_pct > 0 ? ` (${p.disc_in_pct}%)` : ""}` : "",
    ].filter(Boolean).join(" · ");
    html += `<div class="diag-panel ${p.diag_level === 'crit' ? 'crit' : (p.diag_level === 'warn' ? 'warn' : '')}">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
        <b>&#128300; Chẩn đoán Lỗi gói tin &amp; Tầng vật lý (Layer 1/2)</b>
        <span style="display:inline-flex;gap:6px;align-items:center;">${rateTxt ? `<span class="bc-pill mono" style="color:var(--danger-txt);">${esc(rateTxt)}</span>` : ""}${diagBadgeHtml(p.diag_level)}</span>
      </div>
      <div class="dom-grid">
        <div class="dom-cell"><div class="dom-lbl">In / Out Errors</div><div class="dom-val ${(p.in_errors||0)+(p.out_errors||0)>0?'dom-warn':''}">${(p.in_errors||0).toLocaleString("vi-VN")} / ${(p.out_errors||0).toLocaleString("vi-VN")}</div></div>
        <div class="dom-cell"><div class="dom-lbl">FCS / CRC Errors</div><div class="dom-val ${(p.fcs_errors||0)>0?'dom-warn':''}">${(p.fcs_errors||0).toLocaleString("vi-VN")}</div></div>
        <div class="dom-cell"><div class="dom-lbl">In / Out Discards</div><div class="dom-val">${(p.in_discards||0).toLocaleString("vi-VN")} / ${(p.out_discards||0).toLocaleString("vi-VN")}</div></div>
        <div class="dom-cell"><div class="dom-lbl">Late Coll / Giants</div><div class="dom-val">${(p.late_collisions||0).toLocaleString("vi-VN")} / ${(p.frame_too_longs||0).toLocaleString("vi-VN")}</div></div>
      </div>
      ${dItems.length ? dItems.map(it => `<div class="diag-iss ${it.level}">
        <div><b>${esc(it.title)}</b> — <span class="mono" style="color:var(--muted);">${esc(it.detail)}</span></div>
        <div class="diag-sug">&#128295; <b>Gợi ý kiểm tra:</b> ${esc(it.suggestion)}</div>
      </div>`).join("") : `<div style="font-size:12px;color:var(--muted);margin-top:7px;">${esc(p.diag_summary || "Các bộ đếm lỗi cũ đang đứng yên, không ghi nhận lỗi mới phát sinh.")}</div>`}
    </div>`;
  }
  return html;
}


async function jumpToDiagPort(devId, role, ifIndex) {
  const tab = role === "gateway" ? ("gw_" + devId) : (role === "ap" ? ("ap_" + devId) : (role === "nas" ? ("nas_" + devId) : devId));
  await selectTab(tab);
  if (ifIndex > 0) {
    selectedIfIndex = ifIndex; flashTargetIfIndex = ifIndex; showPortArpDetails = false;
    if (role === "gateway" && typeof renderGatewayView === "function") renderGatewayView();
    else if (role === "ap" && typeof renderApView === "function") renderApView();
    else if (role === "nas" && typeof renderNasView === "function") renderNasView();
    else if (typeof renderSwitchView === "function") renderSwitchView();
    setTimeout(() => { const el = document.getElementById("row-" + ifIndex); if (el) { el.scrollIntoView({ behavior: "smooth", block: "center" }); el.classList.add("flash-row"); } }, 120);
  }
}


/* ==================== THEME, SIDEBAR & INFO POPOVER (i) ==================== */
const _INFO_STORE = {}; let _infoSeq = 0; let _infoActiveTrigger = null;
function infoBtn(title, bodyHtml, variant = "") {
  const id = "inf_" + (++_infoSeq); _INFO_STORE[id] = { title: title || "Thông tin", html: bodyHtml || "" };
  return `<button type="button" class="info-i-btn ${variant}" data-info-id="${id}" onclick="openInfoPopover(event,'${id}')" title="${esc(title || "Xem chú thích")}">i</button>`;
}
function statusChipInfo(label, title, bodyHtml, variant = "warn") {
  const id = "inf_" + (++_infoSeq); _INFO_STORE[id] = { title: title || label, html: bodyHtml || "" };
  return `<button type="button" class="status-chip ${variant}" data-info-id="${id}" onclick="openInfoPopover(event,'${id}')" title="Bấm xem chi tiết">${esc(label)} <span class="info-i-btn ${variant}" style="width:15px;height:15px;font-size:10px;pointer-events:none;">i</span></button>`;
}
function openInfoPopover(ev, id) { ev.stopPropagation(); const e = _INFO_STORE[id]; if (e) _openRawInfoPopover(ev.currentTarget, e.title, e.html); }
function _openRawInfoPopover(triggerEl, title, bodyHtml) {
  const pop = document.getElementById("infoPopover"); if (!pop) return;
  if (pop.classList.contains("open") && _infoActiveTrigger === triggerEl) { closeInfoPopover(); return; }
  if (_infoActiveTrigger) _infoActiveTrigger.classList.remove("open");
  _infoActiveTrigger = triggerEl; triggerEl?.classList?.add("open");
  pop.innerHTML = `<div class="info-pop-hdr"><span class="info-pop-title">${esc(title)}</span><button type="button" class="info-pop-close" onclick="closeInfoPopover()">×</button></div><div class="info-pop-body">${bodyHtml}</div>`;
  pop.classList.add("open"); pop.setAttribute("aria-hidden", "false");
  const r = triggerEl.getBoundingClientRect(), pw = pop.offsetWidth || 340, ph = pop.offsetHeight || 120;
  let left = Math.max(12, Math.min(window.innerWidth - pw - 12, r.left + r.width / 2 - pw / 2));
  let top = r.bottom + 8; if (top + ph > window.innerHeight - 12 && r.top - ph - 8 > 12) top = r.top - ph - 8;
  pop.style.left = Math.round(left) + "px"; pop.style.top = Math.round(top) + "px";
}
function closeInfoPopover() {
  const pop = document.getElementById("infoPopover");
  if (pop) { pop.classList.remove("open"); pop.setAttribute("aria-hidden", "true"); }
  if (_infoActiveTrigger) { _infoActiveTrigger.classList.remove("open"); _infoActiveTrigger = null; }
}
function _renderQuickThemeIcon(th) {
  const btn = document.getElementById("btnQuickTheme"), isL = th === "light";
  const sun = `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><line x1="12" y1="2" x2="12" y2="4"/><line x1="12" y1="20" x2="12" y2="22"/><line x1="4.93" y1="4.93" x2="6.34" y2="6.34"/><line x1="17.66" y1="17.66" x2="19.07" y2="19.07"/><line x1="2" y1="12" x2="4" y2="12"/><line x1="20" y1="12" x2="22" y2="12"/><line x1="4.93" y1="19.07" x2="6.34" y2="17.66"/><line x1="17.66" y1="6.34" x2="19.07" y2="4.93"/></svg>`;
  const moon = `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>`;
  if (btn) { btn.innerHTML = isL ? moon : sun; btn.title = isL ? "Chuyển sang nền tối" : "Chuyển sang nền sáng"; }
}
function toggleThemeMenu(ev) {
  ev.stopPropagation();
  closeDevMenu();
  closeInfoPopover();
  document.getElementById("themeDropdownWrap")?.classList.toggle("open");
}
function closeThemeMenu() {
  document.getElementById("themeDropdownWrap")?.classList.remove("open");
}
function setAppTheme(theme) {
  const th = theme === "light" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", th);
  try { localStorage.setItem("nm_theme", th); } catch (_) {}
  document.querySelectorAll(".theme-opt").forEach(b => b.classList.toggle("active", b.dataset.th === th));
  _renderQuickThemeIcon(th);
}
function toggleLightDarkQuick() {
  const cur = document.documentElement.getAttribute("data-theme") || "dark";
  setAppTheme(cur === "light" ? "dark" : "light");
}
function setAppAccent(accent) {
  const ac = ["blue","cyan","emerald","amber","violet"].includes(accent) ? accent : "blue";
  document.documentElement.setAttribute("data-accent", ac);
  try { localStorage.setItem("nm_accent", ac); } catch (_) {}
  document.querySelectorAll(".acc-dot").forEach(b => b.classList.toggle("active", b.dataset.ac === ac));
}
function toggleSidebar() {
  const sb = document.getElementById("sideBar"), sh = document.getElementById("appShell"); if (!sb || !sh) return;
  const col = !sb.classList.contains("collapsed"); sb.classList.toggle("collapsed", col); sh.classList.toggle("sb-collapsed", col);
  try { localStorage.setItem("nm_sb_collapsed", col ? "1" : "0"); } catch (_) {}
}
function openMobileSidebar() { document.getElementById("sideBar")?.classList.add("mobile-open"); document.getElementById("sbOverlay")?.classList.add("show"); }
function closeMobileSidebar() { document.getElementById("sideBar")?.classList.remove("mobile-open"); document.getElementById("sbOverlay")?.classList.remove("show"); }
(function initAppearanceUI() {
  let th = "dark", ac = "blue", col = false;
  try { th = localStorage.getItem("nm_theme") === "light" ? "light" : "dark"; ac = localStorage.getItem("nm_accent") || "blue"; col = localStorage.getItem("nm_sb_collapsed") === "1"; } catch (_) {}
  setAppTheme(th); setAppAccent(ac);
  if (col && window.innerWidth > 900) { document.getElementById("sideBar")?.classList.add("collapsed"); document.getElementById("appShell")?.classList.add("sb-collapsed"); }
})();

loadOverview(false);
