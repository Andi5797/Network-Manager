/* Network Manager v3.1 — Traffic Statistics Module (Route: /stats) */
/* ==================== DEDICATED TAB: THỐNG KÊ (WAN EDIT / ZOOM / COMPARE FILTER — v2.12) ==================== */
async function loadStatsTab(refreshPorts = false) {
  const mc = document.getElementById("mainContent");
  mc.innerHTML = `<div class="card" style="text-align:center;color:var(--muted);padding:32px;">Đang tổng hợp thống kê &amp; lịch sử lưu lượng...</div>`;
  try {
    if (refreshPorts) statsState.allPorts = null;
    const r = statsState.range;
    const q = (statsState.fromTs && statsState.toTs)
      ? `from=${statsState.fromTs}&to=${statsState.toTs}`
      : `range=${encodeURIComponent(r)}`;
    const [wanRes, topRes, allPortsRes] = await Promise.all([
      api(`/api/metrics/wan-summary?${q}`),
      api(`/api/metrics/top?kind=${encodeURIComponent(statsState.topKind)}&${q}&limit=10`),
      statsState.allPorts ? Promise.resolve({ ports: statsState.allPorts }) : api("/api/metrics/all-ports"),
    ]);
    statsState.allPorts = allPortsRes.ports || [];
    if (!statsState.compareTargets.length && wanRes.wans.length >= 2) {
      statsState.compareTargets = wanRes.wans.slice(0, 2).map(w => `${w.device_id}:${w.if_index}`);
    }
    const cmpRes = statsState.compareTargets.length
      ? await api(`/api/metrics/compare?targets=${encodeURIComponent(statsState.compareTargets.join(","))}&${q}`)
      : { series: [] };
    renderStatsView(wanRes, topRes, cmpRes);
  } catch (e) {
    mc.innerHTML = `<div class="alert-box">Lỗi tải tab Thống kê: ${esc(e.message)}</div>`;
  }
}
function setStatsRange(r) { statsState.range = r; statsState.fromTs = null; statsState.toTs = null; loadStatsTab(); }
function resetStatsZoom() { statsState.fromTs = null; statsState.toTs = null; loadStatsTab(); }
async function setStatsTopKind(k) {
  statsState.topKind = k;
  const wrap = document.getElementById("statsTopTableWrap");
  if (!wrap) { loadStatsTab(); return; }
  document.querySelectorAll(".stats-top-btn").forEach(b => b.classList.toggle("active", b.dataset.kind === k));
  wrap.innerHTML = `<div style="padding:18px;text-align:center;color:var(--muted);">Đang tải Top 10...</div>`;
  try {
    const q = (statsState.fromTs && statsState.toTs) ? `from=${statsState.fromTs}&to=${statsState.toTs}` : `range=${encodeURIComponent(statsState.range)}`;
    const topRes = await api(`/api/metrics/top?kind=${encodeURIComponent(k)}&${q}&limit=10`);
    wrap.innerHTML = _buildStatsTopTableHtml(topRes);
  } catch (e) { wrap.innerHTML = `<div class="alert-box">${esc(e.message)}</div>`; }
}
function _buildStatsTopTableHtml(topRes) {
  const topItems = topRes.items || [];
  const isDevTop = statsState.topKind === "cpu" || statsState.topKind === "mem";
  const maxBar = isDevTop ? 100 : Math.max(1, ...topItems.map(it => statsState.topKind === "port_gb" ? it.total_bytes : it.peak_bps));
  if (!topItems.length) return `<div style="padding:18px;text-align:center;color:var(--muted);">Chưa có dữ liệu Top N trong khoảng thời gian này.</div>`;
  if (isDevTop) {
    return `<table><thead><tr><th>#</th><th>Thiết bị</th><th>Vị trí</th><th>Trung bình</th><th>Peak</th><th style="width:190px;">Tỷ trọng</th></tr></thead><tbody>` + topItems.map((it, i) => {
      const pct = Math.min(100, Math.round(it.avg / maxBar * 100));
      return `<tr style="cursor:pointer;" onclick="openDeviceMetricsModal(${it.device_id},'${statsState.topKind}')">
        <td class="mono">${i + 1}</td><td><b>${esc(it.hostname)}</b> <span class="mono" style="color:var(--muted);font-size:11.5px;">${esc(it.ip)}</span></td>
        <td>${esc(it.location || "—")}</td><td class="mono"><b>${it.avg}%</b></td><td class="mono">${it.max}%</td>
        <td><div class="bar-bg"><div class="bar-fill" style="width:${pct}%;background:${it.avg>=80?'#dc2626':it.avg>=60?'#d97706':'#2563eb'};"></div></div></td></tr>`;
    }).join("") + `</tbody></table>`;
  }
  return `<table><thead><tr><th>#</th><th>Thiết bị / Cổng</th><th>Mô tả</th><th>Tổng In / Out</th><th>Peak</th><th style="width:190px;">Tỷ trọng</th></tr></thead><tbody>` + topItems.map((it, i) => {
    const val = statsState.topKind === "port_gb" ? it.total_bytes : it.peak_bps;
    const pct = Math.min(100, Math.round(val / maxBar * 100));
    return `<tr style="cursor:pointer;" onclick="openPortMetricsModal(${it.device_id},${it.if_index})">
      <td class="mono">${i + 1}</td><td><b>${esc(it.hostname)}</b> → <span class="mono" style="color:var(--accent);font-weight:700;">${esc(it.port_name)}</span> ${it.is_lag?'<span class="b-trunk">LAG</span>':''}</td>
      <td>${esc(it.description || "—")}</td>
      <td class="mono">${esc(formatBytes(it.total_bytes))} <span style="color:var(--muted);font-size:11px;">(↓${esc(formatBytes(it.in_bytes))} / ↑${esc(formatBytes(it.out_bytes))})</span></td>
      <td class="mono"><b>${esc(formatBps(it.peak_bps))}</b></td>
      <td><div class="bar-bg"><div class="bar-fill" style="width:${pct}%;"></div></div></td></tr>`;
  }).join("") + `</tbody></table>`;
}
function toggleStatsEditWan() { statsState.editWan = !statsState.editWan; loadStatsTab(); }
async function toggleWanSummaryPort(wanKey, hideFlag) {
  const actionTxt = hideFlag ? "Bỏ cổng này khỏi Tổng hợp WAN (và ẩn trên Sơ đồ mạng)?" : "Bật lại cổng này trong Tổng hợp WAN?";
  if (hideFlag && !confirm(actionTxt)) return;
  try {
    await api("/api/metrics/wan-toggle", { method: "POST", body: JSON.stringify({ wan_key: wanKey, hidden: !!hideFlag }) });
    // Remove excluded port from compareTargets if user no longer wants it? Keep compareTargets untouched so they can still compare manually.
    await loadStatsTab();
  } catch (e) { alert(e.message); }
}
async function renameWanSummaryPort(wanKey, curName) {
  const next = prompt("Nhập tên hiển thị mới cho đường WAN (để trống = dùng tên/alias SNMP gốc):", curName || "");
  if (next === null) return;
  try {
    await api("/api/metrics/wan-toggle", { method: "POST", body: JSON.stringify({ wan_key: wanKey, hidden: false, cloud_name: next.trim() }) });
    await loadStatsTab();
  } catch (e) { alert(e.message); }
}
function filterComparePortOptions() {
  const sel = document.getElementById("cmpPortSelect");
  const cntEl = document.getElementById("cmpMatchCount");
  if (!sel) return;
  const all = statsState.allPorts || [];
  const devFilter = statsState.cmpDev || "";
  const q = (statsState.cmpSearch || "").trim().toLowerCase();
  const onlyUp = !!statsState.cmpOnlyUp;
  const chosenSet = new Set(statsState.compareTargets);

  const filtered = all.filter(p => {
    if (devFilter && String(p.device_id) !== devFilter) return false;
    if (onlyUp && Number(p.oper_status) !== 1) return false;
    if (q) {
      const hay = `${p.hostname} ${p.name} ${p.description || ""} ${p.media_type || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  }).sort((a, b) => {
    const au = Number(a.oper_status) === 1 ? 0 : 1, bu = Number(b.oper_status) === 1 ? 0 : 1;
    if (au !== bu) return au - bu;
    const al = Number(a.is_lag) ? 0 : 1, bl = Number(b.is_lag) ? 0 : 1;
    if (al !== bl) return al - bl;
    const hc = String(a.hostname).localeCompare(String(b.hostname), "vi");
    if (hc !== 0) return hc;
    return portSortCmp(a, b);
  });

  if (cntEl) cntEl.textContent = `${filtered.length}/${all.length} cổng`;
  if (!filtered.length) {
    sel.innerHTML = `<option value="">— Không có cổng khớp bộ lọc —</option>`;
    return;
  }
  sel.innerHTML = filtered.slice(0, 250).map(p => {
    const val = `${p.device_id}:${p.if_index}`;
    const already = chosenSet.has(val);
    const tag = Number(p.is_lag) ? "[LAG] " : "";
    const st = Number(p.oper_status) === 1 ? "" : " [Down]";
    const lbl = `${p.hostname} · ${tag}${p.name}${p.description ? " (" + p.description + ")" : ""}${st}${already ? " [đã chọn]" : ""}`;
    return `<option value="${val}" ${already ? "disabled" : ""}>${esc(lbl)}</option>`;
  }).join("") + (filtered.length > 250 ? `<option value="" disabled>… còn ${filtered.length - 250} cổng, gõ tìm kiếm để lọc gọn</option>` : "");
  const firstEnabled = [...sel.options].find(o => o.value && !o.disabled);
  if (firstEnabled) sel.value = firstEnabled.value;
}
function onCmpFilterChange() {
  statsState.cmpDev = document.getElementById("cmpDevFilter")?.value || "";
  statsState.cmpSearch = document.getElementById("cmpPortSearch")?.value || "";
  statsState.cmpOnlyUp = !!document.getElementById("cmpOnlyUp")?.checked;
  filterComparePortOptions();
}
function onCmpSearchKey(ev) {
  if (ev.key === "Enter") { ev.preventDefault(); addCompareTarget(); }
}
function addCompareTarget() {
  const sel = document.getElementById("cmpPortSelect"); if (!sel || !sel.value) return;
  if (statsState.compareTargets.length >= 6) { alert("Tối đa 6 cổng trên cùng 1 biểu đồ so sánh."); return; }
  if (!statsState.compareTargets.includes(sel.value)) {
    statsState.compareTargets.push(sel.value);
    loadStatsTab();
  }
}
function removeCompareTarget(val) { statsState.compareTargets = statsState.compareTargets.filter(x => x !== val); loadStatsTab(); }
function clearCompareTargets() { statsState.compareTargets = []; loadStatsTab(); }

function renderStatsView(wanRes, topRes, cmpRes) {
  const r = statsState.range, ts = wanRes.total_summary;
  const isZoomed = !!(statsState.fromTs && statsState.toTs);
  const exclWans = wanRes.excluded_wans || [];
  const wanRowsHtml = wanRes.wans.length ? wanRes.wans.map((w, i) => `<tr>
    <td><span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${CHART_COLORS[(i + 2) % CHART_COLORS.length]};margin-right:6px;"></span><b>${esc(w.label)}</b>${w.oper_status!==1?' <span class="badge b-err">Down</span>':""}</td>
    <td class="mono">${esc(w.ip_addr || "—")}</td>
    <td class="mono">${esc(formatBps(w.summary.in_avg))} / ${esc(formatBps(w.summary.in_max))}</td>
    <td class="mono">${esc(formatBps(w.summary.out_avg))} / ${esc(formatBps(w.summary.out_max))}</td>
    <td class="mono">${esc(formatBytes(w.summary.in_total_bytes))}</td>
    <td class="mono">${esc(formatBytes(w.summary.out_total_bytes))}</td>
    <td style="white-space:nowrap;">
      <button class="btn btn-sm" onclick="openPortMetricsModal(${w.device_id},${w.if_index})">Biểu đồ</button>
      ${statsState.editWan ? ` <button class="btn btn-sm" onclick="renameWanSummaryPort('${esc(w.wan_key)}','${esc(w.cloud_name)}')">Đổi tên</button> <button class="btn btn-sm btn-danger" onclick="toggleWanSummaryPort('${esc(w.wan_key)}',true)">Bỏ khỏi WAN</button>` : ""}
    </td>
  </tr>`).join("") : `<tr><td colspan="7" style="text-align:center;color:var(--muted);padding:14px;">Chưa có đường WAN nào đang hiển thị. Bấm <b>Sửa danh sách WAN</b> để bật lại.</td></tr>`;

  const exclHtml = (statsState.editWan && exclWans.length) ? `<div class="wan-excl-box">
    <div style="font-weight:700;color:var(--warn-txt);margin-bottom:6px;">Cổng đang bỏ khỏi Tổng hợp WAN (${exclWans.length}) — không tính vào tổng Download/Upload &amp; ẩn trên Sơ đồ mạng:</div>
    <div style="display:flex;gap:8px;flex-wrap:wrap;">${exclWans.map(w => `<span class="bc-pill" style="display:inline-flex;align-items:center;gap:6px;background:#fff;border-color:#fcd34d;">
      <b>${esc(w.label)}</b> <span class="mono" style="color:var(--muted);">${esc(w.ip_addr || "—")}</span>
      <button class="btn btn-sm btn-primary" style="padding:2px 7px;font-size:11px;" onclick="toggleWanSummaryPort('${esc(w.wan_key)}',false)">Bật lại</button>
    </span>`).join("")}</div></div>` : "";

  const topItems = topRes.items || [];
  const isDevTop = statsState.topKind === "cpu" || statsState.topKind === "mem";
  const maxBar = isDevTop ? 100 : Math.max(1, ...topItems.map(it => statsState.topKind === "port_gb" ? it.total_bytes : it.peak_bps));
  const topHtml = topItems.length ? (isDevTop
    ? `<table><thead><tr><th>#</th><th>Thiết bị</th><th>Vị trí</th><th>Trung bình</th><th>Peak</th><th style="width:190px;">Tỷ trọng</th></tr></thead><tbody>${topItems.map((it, i) => {
        const pct = Math.min(100, Math.round(it.avg / maxBar * 100));
        return `<tr style="cursor:pointer;" onclick="openDeviceMetricsModal(${it.device_id},'${statsState.topKind}')">
          <td class="mono">${i + 1}</td><td><b>${esc(it.hostname)}</b> <span class="mono" style="color:var(--muted);font-size:11.5px;">${esc(it.ip)}</span></td>
          <td>${esc(it.location || "—")}</td><td class="mono"><b>${it.avg}%</b></td><td class="mono">${it.max}%</td>
          <td><div class="bar-bg"><div class="bar-fill" style="width:${pct}%;background:${it.avg>=80?'#dc2626':it.avg>=60?'#d97706':'#2563eb'};"></div></div></td></tr>`;
      }).join("")}</tbody></table>`
    : `<table><thead><tr><th>#</th><th>Thiết bị / Cổng</th><th>Mô tả</th><th>Tổng In / Out</th><th>Peak</th><th style="width:190px;">Tỷ trọng</th></tr></thead><tbody>${topItems.map((it, i) => {
        const val = statsState.topKind === "port_gb" ? it.total_bytes : it.peak_bps;
        const pct = Math.min(100, Math.round(val / maxBar * 100));
        return `<tr style="cursor:pointer;" onclick="openPortMetricsModal(${it.device_id},${it.if_index})">
          <td class="mono">${i + 1}</td><td><b>${esc(it.hostname)}</b> → <span class="mono" style="color:var(--accent);font-weight:700;">${esc(it.port_name)}</span> ${it.is_lag?'<span class="b-trunk">LAG</span>':''}</td>
          <td>${esc(it.description || "—")}</td>
          <td class="mono">${esc(formatBytes(it.total_bytes))} <span style="color:var(--muted);font-size:11px;">(↓${esc(formatBytes(it.in_bytes))} / ↑${esc(formatBytes(it.out_bytes))})</span></td>
          <td class="mono"><b>${esc(formatBps(it.peak_bps))}</b></td>
          <td><div class="bar-bg"><div class="bar-fill" style="width:${pct}%;"></div></div></td></tr>`;
      }).join("")}</tbody></table>`
  ) : `<div style="padding:18px;text-align:center;color:var(--muted);">Chưa có dữ liệu Top N trong khoảng thời gian này.</div>`;

  // Unique devices sorted Gateway first then hostname for Compare Device Filter
  const devMap = new Map();
  (statsState.allPorts || []).forEach(p => {
    if (!devMap.has(String(p.device_id))) devMap.set(String(p.device_id), { id: String(p.device_id), hostname: p.hostname, role: p.role || "switch" });
  });
  const devList = [...devMap.values()].sort((a, b) => (a.role === "gateway" ? 0 : 1) - (b.role === "gateway" ? 0 : 1) || a.hostname.localeCompare(b.hostname, "vi"));
  const devOpts = `<option value="">Tất cả thiết bị (${devList.length})</option>` + devList.map(d =>
    `<option value="${d.id}" ${statsState.cmpDev === d.id ? "selected" : ""}>${esc(d.hostname)}${d.role === "gateway" ? " [FW]" : ""}</option>`
  ).join("");

  const cmpChips = statsState.compareTargets.map(t => {
    const [d, fx] = t.split(":").map(Number);
    const pr = (statsState.allPorts || []).find(x => x.device_id === d && x.if_index === fx);
    const lbl = pr ? `${pr.hostname} · ${pr.name}` : t;
    return `<span class="cmp-chip">${esc(lbl)}<button onclick="removeCompareTarget('${t}')">×</button></span>`;
  }).join("");

  const timeDesc = isZoomed
    ? `Đang phóng sâu: <b>${esc(fmtFullTime(statsState.fromTs))}</b> → <b>${esc(fmtFullTime(statsState.toTs))}</b>`
    : `Nguồn dữ liệu: <b>${esc(wanRes.source)}</b> · Tự động lấy mẫu 60s toàn bộ cổng &amp; rotate 1 năm`;

  document.getElementById("mainContent").innerHTML = `
    <div class="card">
      <div class="stats-tab-bar" style="margin-bottom:0;">
        <div style="display:flex;align-items:center;gap:8px;"><span style="font-size:15.5px;font-weight:700;">Thống kê lưu lượng toàn mạng</span><span class="bc-pill mono">${esc(wanRes.source)}</span>${infoBtn("Nguồn dữ liệu thống kê", `${timeDesc}`)}</div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          ${isZoomed ? `<button class="btn btn-sm btn-warn" onclick="resetStatsZoom()">↺ Reset Zoom</button>` : ""}
          ${_rangeButtonsHtml(isZoomed ? "" : r, "setStatsRange", false, false)}
          <button class="btn btn-sm" onclick="loadStatsTab(true)">↻ Làm mới</button>
        </div>
      </div>
    </div>
    <div class="card">
      <div class="section-title">
        <span style="display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;">Tổng hợp WAN / Internet (${wanRes.wans.length} đường)
          ${exclWans.length ? `<span class="topo-stat-pill warn" style="cursor:pointer;font-size:11px;" onclick="statsState.editWan=true;loadStatsTab()">Đã ẩn ${exclWans.length} cổng</span>` : ""}
        </span>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          <button class="btn btn-sm ${statsState.editWan?'btn-primary':''}" onclick="toggleStatsEditWan()">${statsState.editWan?'&#10003; Xong':'&#9998; Sửa danh sách WAN'}</button>
          <button class="btn btn-sm" onclick="exportSvgById('wanSumChart_svg','wan_summary_${r}',false)">SVG</button>
          <button class="btn btn-sm" onclick="exportSvgById('wanSumChart_svg','wan_summary_${r}',true)">PNG</button>
        </div>
      </div>
      ${statsState.editWan ? `<div class="fgt-edit-banner"><span>Bấm <b>Bỏ khỏi WAN</b> để loại các cổng không dùng (ví dụ gán IP test public). Thay đổi tự lưu &amp; đồng bộ sang <b>Sơ đồ mạng (WAN Cloud)</b>.</span></div>` : ""}
      <div class="chart-kpi-row">
        <div class="ckpi"><div class="ckpi-lbl">Tổng Download Avg / P95</div><div class="ckpi-val" style="color:#73BF69;">${esc(formatBps(ts.in_avg))}</div><div class="ckpi-sub">P95: ${esc(formatBps(ts.in_p95))} · Peak: ${esc(formatBps(ts.in_max))}</div></div>
        <div class="ckpi"><div class="ckpi-lbl">Tổng Upload Avg / P95</div><div class="ckpi-val" style="color:#5794F2;">${esc(formatBps(ts.out_avg))}</div><div class="ckpi-sub">P95: ${esc(formatBps(ts.out_p95))} · Peak: ${esc(formatBps(ts.out_max))}</div></div>
        <div class="ckpi"><div class="ckpi-lbl">Tổng GB Download</div><div class="ckpi-val">${esc(formatBytes(ts.in_total_bytes))}</div></div>
        <div class="ckpi"><div class="ckpi-lbl">Tổng GB Upload</div><div class="ckpi-val">${esc(formatBytes(ts.out_total_bytes))}</div></div>
      </div>
      <div id="wanSumChart" class="chart-svg-wrap" style="margin-bottom:10px;"></div>
      <div class="tbl-wrap"><table><thead><tr><th>Đường WAN</th><th>IP</th><th>Download Avg / Peak</th><th>Upload Avg / Peak</th><th>Tổng Down</th><th>Tổng Up</th><th></th></tr></thead><tbody>${wanRowsHtml}</tbody></table></div>
      ${exclHtml}
    </div>
    <div class="card">
      <div class="section-title">
        <span>Top 10 (${isZoomed ? "khung phóng sâu" : (r === "1y" ? "1 năm" : r)})</span>
        <div class="rng-group">
          <button class="rng-btn stats-top-btn ${statsState.topKind==='port_gb'?'active':''}" data-kind="port_gb" onclick="setStatsTopKind('port_gb')">Top GB cổng</button>
          <button class="rng-btn stats-top-btn ${statsState.topKind==='port_peak'?'active':''}" data-kind="port_peak" onclick="setStatsTopKind('port_peak')">Top Peak bps</button>
          <button class="rng-btn stats-top-btn ${statsState.topKind==='cpu'?'active':''}" data-kind="cpu" onclick="setStatsTopKind('cpu')">Top CPU</button>
          <button class="rng-btn stats-top-btn ${statsState.topKind==='mem'?'active':''}" data-kind="mem" onclick="setStatsTopKind('mem')">Top RAM</button>
        </div>
      </div>
      <div id="statsTopTableWrap" class="tbl-wrap">${topHtml}</div>
    </div>
    <div class="card">
      <div class="section-title"><span>So sánh đa cổng (Compare Overlay — tối đa 6 cổng)</span>
        <div style="display:flex;gap:6px;"><button class="btn btn-sm" onclick="exportSvgById('cmpChart_svg','compare_ports_${r}',false)">SVG</button><button class="btn btn-sm" onclick="exportSvgById('cmpChart_svg','compare_ports_${r}',true)">PNG</button></div>
      </div>
      <div class="cmp-chips">${cmpChips || '<span style="font-size:12px;color:var(--muted);">Chưa chọn cổng nào để so sánh.</span>'}
        ${statsState.compareTargets.length > 0 ? `<button class="btn btn-sm btn-danger" style="padding:2px 8px;font-size:11.5px;" onclick="clearCompareTargets()">Xóa hết</button>` : ""}
      </div>
      <div class="cmp-filter-bar">
        <select id="cmpDevFilter" onchange="onCmpFilterChange()" style="min-width:170px;">${devOpts}</select>
        <input id="cmpPortSearch" type="text" value="${esc(statsState.cmpSearch)}" placeholder="Tìm cổng / mô tả (vd: wan, po1, gi1/0/5, ap)..." oninput="onCmpFilterChange()" onkeydown="onCmpSearchKey(event)" style="flex:1;min-width:200px;">
        <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;color:var(--text-2);cursor:pointer;white-space:nowrap;"><input id="cmpOnlyUp" type="checkbox" ${statsState.cmpOnlyUp?"checked":""} onchange="onCmpFilterChange()">Chỉ cổng Up</label>
        <span id="cmpMatchCount" class="bc-pill mono" style="font-size:11px;">0 cổng</span>
        <select id="cmpPortSelect" style="min-width:240px;max-width:340px;"></select>
        <button class="btn btn-primary btn-sm" onclick="addCompareTarget()">+ Thêm cổng</button>
      </div>
      <div id="cmpChart" class="chart-svg-wrap"></div>
    </div>`;

  filterComparePortOptions();

  // Build aligned WAN total + per-WAN Download chart (WITH drag-to-zoom!)
  const tsSet = new Set((wanRes.total_points || []).map(p => p.ts));
  wanRes.wans.forEach(w => w.points.forEach(p => tsSet.add(p.ts)));
  const wanTsSorted = [...tsSet].sort((a, b) => a - b);
  const wanTotMap = {}; (wanRes.total_points || []).forEach(p => wanTotMap[p.ts] = p);
  const wanMaps = wanRes.wans.map(w => { const m = {}; w.points.forEach(p => m[p.ts] = p); return m; });
  const wanPts = wanTsSorted.map(t => {
    const obj = { ts: t, tot_in: wanTotMap[t]?.in_avg ?? null, tot_out: wanTotMap[t]?.out_avg ?? null };
    wanRes.wans.forEach((w, i) => { obj["w" + i] = wanMaps[i][t]?.in_avg ?? null; });
    return obj;
  });
  const wanSeries = [
    { key: "tot_in", label: "Tổng Download", color: "#73BF69", width: 2.0 },
    { key: "tot_out", label: "Tổng Upload", color: "#5794F2", width: 1.6, area: false },
    ...wanRes.wans.map((w, i) => ({ key: "w" + i, label: w.label + " (In)", color: CHART_COLORS[(i + 2) % CHART_COLORS.length], width: 1.4, area: false })),
  ];
  renderInteractiveChart("wanSumChart", {
    points: wanPts, height: 270, series: wanSeries, fmtY: v => formatBps(Math.abs(v)), zoomed: isZoomed,
    onZoom: (ft, tt) => { statsState.fromTs = ft; statsState.toTs = tt; loadStatsTab(); },
    onResetZoom: resetStatsZoom,
  });

  // Build aligned Compare chart (WITH drag-to-zoom!)
  const cTs = new Set(); (cmpRes.series || []).forEach(s => s.points.forEach(p => cTs.add(p.ts)));
  const cTsSorted = [...cTs].sort((a, b) => a - b);
  const cMaps = (cmpRes.series || []).map(s => { const m = {}; s.points.forEach(p => m[p.ts] = p); return m; });
  const cmpPts = cTsSorted.map(t => {
    const obj = { ts: t };
    (cmpRes.series || []).forEach((s, i) => { obj["c" + i] = cMaps[i][t]?.in_avg ?? null; });
    return obj;
  });
  const cmpSeries = (cmpRes.series || []).map((s, i) => ({ key: "c" + i, label: s.label + " (In)", color: CHART_COLORS[i % CHART_COLORS.length], width: 1.8, area: false }));
  renderInteractiveChart("cmpChart", {
    points: cmpPts, height: 260, series: cmpSeries, fmtY: v => formatBps(Math.abs(v)), zoomed: isZoomed,
    onZoom: (ft, tt) => { statsState.fromTs = ft; statsState.toTs = tt; loadStatsTab(); },
    onResetZoom: resetStatsZoom,
  });
}

