/* Network Manager v3.1 — Firewall / Gateway Module (Route: /devices/gw/:id) */
/* ==================== FORTIGATE TREE HIERARCHY VIEW ==================== */
function toggleFgtNode(ev, ifIndex) {
  ev.stopPropagation();
  if (fgtExpandedIds.has(ifIndex)) {
    fgtExpandedIds.delete(ifIndex);
  } else {
    const ports = currentGatewayData?.ports || [];
    const cur = ports.find(p => p.if_index === ifIndex);
    const pid = cur ? (cur.parent_if_index || 0) : 0;
    ports.forEach(p => {
      if ((p.parent_if_index || 0) === pid && p.if_index !== ifIndex) fgtExpandedIds.delete(p.if_index);
    });
    fgtExpandedIds.add(ifIndex);
  }
  renderFgtTreeRows();
}
function toggleFgtEditLayout() {
  fgtEditLayout = !fgtEditLayout;
  renderGatewayView();
}
function fgtExpandAll() {
  const ports = currentGatewayData?.ports || [];
  ports.forEach(p => { if (ports.some(c => c.parent_if_index === p.if_index)) fgtExpandedIds.add(p.if_index); });
  renderFgtTreeRows();
}
function fgtCollapseAll() { fgtExpandedIds.clear(); renderFgtTreeRows(); }

async function setFgtParent(gwId, ifIndex, val) {
  try {
    await api(`/api/gateways/${gwId}/set-parent`, {
      method: "POST",
      body: JSON.stringify({ if_index: ifIndex, parent_if_index: val === "auto" ? "auto" : parseInt(val, 10) }),
    });
    if (val !== "auto" && parseInt(val, 10) > 0) fgtExpandedIds.add(parseInt(val, 10));
    await loadGateway(gwId, true);
  } catch (e) { alert(e.message); }
}

async function setFgtType(gwId, ifIndex, val) {
  try {
    await api(`/api/gateways/${gwId}/set-type`, {
      method: "POST",
      body: JSON.stringify({ if_index: ifIndex, mode: val }),
    });
    await loadGateway(gwId, true);
  } catch (e) { alert(e.message); }
}

function fgtTypeSelectHtml(gwId, p, idAttr = "") {
  const curVal = p.is_mode_override ? String(p.mode || "vlan") : "auto";
  const autoLbl = p.auto_mode === "tunnel" ? "Tunnel" : (p.auto_mode === "vlan" ? "VLAN" : (p.auto_mode || "SNMP"));
  return `<select ${idAttr ? `id="${idAttr}"` : ""} class="fgt-inline-sel" onclick="event.stopPropagation()" onchange="setFgtType(${gwId}, ${p.if_index}, this.value)">
    <option value="auto" ${curVal==="auto"?"selected":""}>Tự động (${esc(autoLbl)})</option>
    <option value="vlan" ${curVal==="vlan"?"selected":""}>VLAN</option>
    <option value="tunnel" ${curVal==="tunnel"?"selected":""}>Tunnel</option>
  </select>`;
}

function fgtRootOrder(p) {
  const m = String(p.mode || "").toLowerCase();
  if (m === "lag") return [0, 0, p.name.toLowerCase()];
  if (m === "physical") {
    const k = fgtPortSortKey(p.name);
    return [1, k[0] * 1000 + k[1], k[2]];
  }
  if (m === "vlan") return [2, 0, p.name.toLowerCase()];
  return [3, 0, p.name.toLowerCase()];
}
function cmpFgt(a, b) {
  const ka = fgtRootOrder(a), kb = fgtRootOrder(b);
  if (ka[0] !== kb[0]) return ka[0] - kb[0];
  if (ka[1] !== kb[1]) return ka[1] - kb[1];
  return ka[2].localeCompare(kb[2], "vi");
}

function fgtDescendantIds(ifIndex, childrenMap) {
  const out = new Set();
  const stack = [ifIndex];
  while (stack.length) {
    const cur = stack.pop();
    (childrenMap[cur] || []).forEach(k => {
      if (!out.has(k.if_index)) { out.add(k.if_index); stack.push(k.if_index); }
    });
  }
  return out;
}

function fgtParentSelectHtml(gwId, p, ports, childrenMap, idAttr = "") {
  const blocked = fgtDescendantIds(p.if_index, childrenMap);
  blocked.add(p.if_index);
  const parentChoices = ports.filter(x => !blocked.has(x.if_index) && (x.mode === "lag" || x.mode === "physical" || x.mode === "vlan")).sort(cmpFgt);
  const curSelVal = p.is_parent_override ? String(p.parent_if_index || 0) : "auto";
  const autoName = p.auto_parent_if_index ? ((ports.find(x => x.if_index === p.auto_parent_if_index) || {}).name || "") : "";
  return `<select ${idAttr ? `id="${idAttr}"` : ""} class="fgt-inline-sel" onclick="event.stopPropagation()" onchange="setFgtParent(${gwId}, ${p.if_index}, this.value)">
    <option value="auto" ${curSelVal==="auto"?"selected":""}>Tự động${autoName ? " → " + esc(autoName) : " (SNMP)"}</option>
    <option value="0" ${curSelVal==="0"?"selected":""}>— Cấp gốc —</option>
    ${parentChoices.map(pc => `<option value="${pc.if_index}" ${curSelVal===String(pc.if_index)?"selected":""}>${esc(pc.description && pc.description.toLowerCase()!==pc.name.toLowerCase() ? `${pc.description} (${pc.name})` : pc.name)} [${esc(pc.media_type)}]</option>`).join("")}
  </select>`;
}

function buildFgtTreeHtml(ports, filterText, gwId) {
  const pmap = {}, childrenMap = {};
  ports.forEach(p => { pmap[p.if_index] = p; childrenMap[p.if_index] = []; });
  const roots = [], orphanLogics = [];
  ports.forEach(p => {
    const pid = Number(p.parent_if_index || 0);
    if (pid > 0 && pmap[pid]) childrenMap[pid].push(p);
    else if (p.mode === "vlan" || p.mode === "tunnel") orphanLogics.push(p);
    else roots.push(p);
  });
  Object.values(childrenMap).forEach(arr => arr.sort(cmpFgt));
  roots.sort(cmpFgt);
  orphanLogics.sort(cmpFgt);

  const q = String(filterText || "").trim().toLowerCase();
  const visibleSet = new Set();
  if (q) {
    ports.forEach(p => {
      const hay = `${p.name} ${p.description} ${p.ip_addr} ${p.mode} ${p.media_type} ${p.parent_if_name}`.toLowerCase();
      if (hay.includes(q)) {
        let cur = p;
        while (cur && !visibleSet.has(cur.if_index)) {
          visibleSet.add(cur.if_index);
          cur = cur.parent_if_index ? pmap[cur.parent_if_index] : null;
        }
      }
    });
  }

  const colSpan = fgtEditLayout ? 9 : 7;
  let html = "";
  function renderNode(p, level, guides, isLast) {
    if (q && !visibleSet.has(p.if_index)) return;
    const kids = (childrenMap[p.if_index] || []).filter(k => !q || visibleSet.has(k.if_index));
    const hasKids = kids.length > 0;
    const isExp = q ? hasKids : fgtExpandedIds.has(p.if_index);
    const childTypeCls = level > 0 ? `fgt-child-row ${p.mode === "tunnel" ? "fgt-child-tunnel" : ""}` : "fgt-parent-row";
    const rowCls = `port-row-tr ${childTypeCls} ${p.if_index === selectedIfIndex ? "selected" : ""}`;

    let prefix = "";
    guides.forEach(g => {
      prefix += g === "line" ? `<span class="tree-guide vline"></span>` : `<span class="tree-guide"></span>`;
    });
    if (level > 0) {
      prefix += `<span class="tree-guide branch ${isLast ? "last" : ""} ${hasKids ? "to-toggle" : ""}">${hasKids ? "" : '<span class="tree-dot"></span>'}</span>`;
    }
    const tog = hasKids
      ? `<span class="tree-tog-wrap ${isExp ? "expanded" : ""}"><button class="tree-toggle" onclick="toggleFgtNode(event, ${p.if_index})" title="${isExp ? 'Thu gọn' : 'Mở rộng'}">${isExp ? "−" : "+"}</button></span>`
      : (level === 0 ? `<span class="tree-spacer"></span>` : "");

    const kidCnt = (hasKids && !isExp) ? `<span class="member-pill">${kids.length} mục con</span>` : "";
    const memTxt = p.member_ports ? `<span class="member-pill" title="Thành viên: ${esc(p.member_ports)}">${esc(formatPortListCompact(p.member_ports))}</span>` : "";
    const editCell = fgtEditLayout
      ? `<td onclick="event.stopPropagation()">${(p.mode === "vlan" || p.mode === "tunnel") ? fgtTypeSelectHtml(gwId, p) : '<span style="color:var(--muted);font-size:11.5px;">—</span>'}</td><td onclick="event.stopPropagation()">${(p.mode === "vlan" || p.mode === "tunnel") ? fgtParentSelectHtml(gwId, p, ports, childrenMap) : '<span style="color:var(--muted);font-size:11.5px;">—</span>'}</td>`
      : "";

    html += `<tr id="row-${p.if_index}" class="${rowCls}" onclick="pickPort(${p.if_index}, false, false)">
      <td class="fgt-tree-td"><div class="fgt-tree-cell">${prefix}${tog}<span class="fgt-ico">${fgtIconSvg(p)}</span>${formatFgtDisplayHtml(p)}${kidCnt}${memTxt}</div></td>
      <td>${mediaBadgeHtml(p)}</td>
      <td><span class="badge b-${p.state}">${stateLabel(p.state)}</span>${Number(p.admin_status)!==1?' <span class="badge b-err">Down</span>':""}</td>
      <td class="mono" style="font-size:11.8px;">${esc(p.ip_addr || "—")}</td>
      <td class="mono">${esc(speedLabel(p.speed_mbps, p.oper_status))}</td>
      <td class="mono" style="font-size:11.5px;">${p.oper_status===1 ? `↓ ${formatBps(p.in_bps)} / ↑ ${formatBps(p.out_bps)}` : "—"}</td>
      <td class="mono">${p.current_mac_count || 0}</td>
      ${editCell}
    </tr>`;

    if (hasKids && isExp) {
      const nextGuides = level === 0 ? [] : [...guides, isLast ? "empty" : "line"];
      kids.forEach((kid, idx) => renderNode(kid, level + 1, nextGuides, idx === kids.length - 1));
    }
  }

  roots.forEach((r, idx) => renderNode(r, 0, [], idx === roots.length - 1));
  if (orphanLogics.length) {
    const shownOrphans = orphanLogics.filter(p => !q || visibleSet.has(p.if_index));
    if (shownOrphans.length) {
      const sepTxt = fgtEditLayout
        ? `VLAN / Tunnel chưa gắn interface cha (${shownOrphans.length})`
        : `VLAN / Tunnel khác (${shownOrphans.length})`;
      html += `<tr class="fgt-group-sep"><td colspan="${colSpan}">${sepTxt}</td></tr>`;
      shownOrphans.forEach((o, idx) => renderNode(o, 0, [], idx === shownOrphans.length - 1));
    }
  }
  return html || `<tr><td colspan="${colSpan}" style="text-align:center;color:var(--muted);padding:16px;">Không tìm thấy interface phù hợp.</td></tr>`;
}

function renderFgtTreeRows() {
  const tb = document.getElementById("fgtTreeBody");
  if (!tb || !currentGatewayData) return;
  tb.innerHTML = buildFgtTreeHtml(currentGatewayData.ports || [], fgtTreeFilter, currentGatewayData.gateway.id);
}

async function loadGateway(gwId, preserveSelection = true) {
  try {
    currentGatewayData = await api("/api/gateways/" + gwId);
    const ports = currentGatewayData.ports || [];
    if (fgtExpandedForGwId !== gwId) {
      fgtExpandedIds = new Set();
      ports.forEach(p => { if (ports.some(c => c.parent_if_index === p.if_index)) fgtExpandedIds.add(p.if_index); });
      fgtExpandedForGwId = gwId;
    }
    if (!preserveSelection) {
      const first = ports.find(p => p.is_lag) || ports.find(p => p.is_physical && p.state === "active") || ports[0];
      selectedIfIndex = first ? first.if_index : null;
      showPortArpDetails = false;
    }
    renderGatewayView();
    refreshSparklinesAsync("gw");
  } catch (e) { document.getElementById("mainContent").innerHTML = `<div class="alert-box">Không tải được thông tin Firewall/Gateway: ${esc(e.message)}</div>`; }
}

function renderGatewayView() {
  if (!currentGatewayData) return;
  const gw = currentGatewayData.gateway, ports = currentGatewayData.ports || [], arp = currentGatewayData.arp || [], yDays = currentGatewayData.yellow_days || 7;
  const ovGw = (overview.gateways || []).find(x => x.id === gw.id);
  const c = ovGw?.counts || { active: 0, recent: 0, unused: 0, total: 0 };
  const mappedCount = arp.filter(r => r.switch_port).length;
  const hasSess = gw.session_count !== undefined && gw.session_count >= 0;
  const hasGwTemp = gw.temp_c !== undefined && gw.temp_c >= 0;
  const gwHwCard = (hasGwTemp || gw.fan_state || gw.psu_state) ? `<div class="hp-card"><div class="hp-top"><span class="hp-lbl">Nhiệt độ / Phần cứng</span><span class="hp-val">${hasGwTemp?(gw.temp_c+"°C"):"—"}</span></div><div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px;font-size:11.5px;">${hasGwTemp?envBadge(gw.temp_state||"OK"):""}<span>Fan: ${envBadge(gw.fan_state)}</span><span>PSU: ${envBadge(gw.psu_state)}</span></div></div>` : "";
  const extraCards = `
    <div class="hp-card" style="cursor:pointer;" onclick="openDeviceMetricsModal(${gw.id},'sess')" title="Bấm xem biểu đồ Active Sessions"><div class="hp-top"><span class="hp-lbl">Active Sessions</span><span class="hp-val">${hasSess ? gw.session_count.toLocaleString("vi-VN") : "—"}</span></div><div class="hp-sub" style="margin-top:4px;">${hasSess?"Phiên đang mở":"Chưa hỗ trợ OID"}</div><div class="spark-slot" data-spark-dev="${gw.id}" data-spark-key="sess" data-spark-col="#d97706" data-spark-title="Xem lịch sử Sessions">${renderSparklineHtml((sparklineCache[String(gw.id)]||{}).sess, "#d97706", gw.id, "sess", "Xem lịch sử Sessions")}</div></div>
    ${gwHwCard}
    <div class="hp-card"><div class="hp-top"><span class="hp-lbl">Bảng ARP</span><span class="hp-val">${arp.length}</span></div><div class="hp-sub" style="margin-top:6px;">Khớp Switch: <b>${mappedCount}</b> / ${arp.length}</div></div>`;
  const errChip = (gw.last_poll_status === "error" && gw.last_poll_error) ? statusChipInfo("Lỗi SNMP", "Lỗi quét SNMP — Firewall", `<div><b>Thời điểm:</b> <span class="mono">${esc(gw.last_poll_at)}</span></div><div style="margin-top:4px;">${esc(gw.last_poll_error)}</div>`, "err") : "";

  const sel = ports.find(p => p.if_index === selectedIfIndex);
  let detailHtml = `<div style="color:var(--muted)">Chọn một interface trên mặt trước hoặc trong cây bên dưới để xem chi tiết.</div>`;
  if (sel) {
    const adminUp = Number(sel.admin_status) === 1, dup = (sel.oper_status === 1 && sel.duplex) ? sel.duplex : "";
    const ifArp = arp.filter(r => r.if_index === sel.if_index);
    const childrenTmp = {};
    ports.forEach(p => { childrenTmp[p.if_index] = []; });
    ports.forEach(p => { if (p.parent_if_index && childrenTmp[p.parent_if_index]) childrenTmp[p.parent_if_index].push(p); });
    const parentCtrl = (fgtEditLayout && (sel.mode === "vlan" || sel.mode === "tunnel")) ? `
      <div class="dt-box">
        <div class="dt-label">Loại hiển thị (Icon)</div>
        ${fgtTypeSelectHtml(gw.id, sel, "fgtTypeSelect")}
      </div>
      <div class="dt-box">
        <div class="dt-label">Interface cha (Cây)</div>
        ${fgtParentSelectHtml(gw.id, sel, ports, childrenTmp, "fgtParentSelect")}
      </div>` : "";

    let drawerHtml = "";
    if (showPortArpDetails) {
      drawerHtml = `<div class="arp-drawer">${ifArp.length
        ? `<div class="tbl-wrap"><table><thead><tr><th>Địa chỉ IP</th><th>Địa chỉ MAC</th><th>Vị trí Switch / Port</th><th>VLAN</th></tr></thead><tbody>${ifArp.slice(0,150).map(r=>`<tr><td class="mono"><b>${esc(r.ip)}</b></td><td class="mono">${esc(r.mac)}</td><td class="mono">${esc(r.switch_port||"—")}</td><td class="mono">${r.vlan?("VLAN "+r.vlan):"—"}</td></tr>`).join("")}</tbody></table></div>`
        : `<div style="font-size:12.5px;color:var(--muted);">Interface này không có bản ghi ARP trực tiếp (IP/MAC nằm ở các VLAN con bên trong hoặc bảng ARP bên dưới).</div>`}</div>`;
    }
    detailHtml = `
      <div class="detail-section-hdr">
        <div class="detail-port-title"><span class="fgt-ico" style="margin-right:0;">${fgtIconSvg(sel)}</span>${formatFgtDisplayHtml(sel)}${mediaBadgeHtml(sel)}<span class="badge b-${sel.state}">${stateLabel(sel.state)}</span>${!adminUp?'<span class="badge b-err">Admin Down</span>':""}</div>
        <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
          <span style="font-size:12px;color:var(--muted);">ifIndex: <b class="mono">${sel.if_index}</b></span>
          <button class="btn btn-sm" onclick="openPortMetricsModal(${gw.id}, ${sel.if_index})">&#128200; Biểu đồ</button>
          <button class="btn btn-sm ${showPortArpDetails?'btn-primary':''}" onclick="togglePortArpDrawer()">${showPortArpDetails?"Ẩn thiết bị ARP":`Thiết bị trên Interface (${ifArp.length})`}</button>
        </div>
      </div>
      <div class="detail-grid">
        <div class="dt-box"><div class="dt-label">Loại kết nối</div><div class="dt-val">${esc(mediaLongLabel(sel))}</div>${sel.member_ports?`<div class="dt-sub mono">Thành viên: ${esc(sel.member_ports)}</div>`:`<div class="dt-sub">Tên SNMP: ${esc(sel.name)}</div>`}</div>
        <div class="dt-box"><div class="dt-label">Địa chỉ IP / Subnet</div><div class="dt-val mono" style="font-size:12.2px;">${esc(sel.ip_addr || "—")}</div><div class="dt-sub">MTU: ${sel.mtu || "—"}</div></div>
        <div class="dt-box"><div class="dt-label">Tốc độ &amp; Duplex</div><div class="dt-val mono">${esc(speedLabel(sel.speed_mbps, sel.oper_status))}${dup?` · <span class="${dup==="Half"?"warn-num":""}">${esc(dup)}</span>`:""}</div><div class="dt-sub">Admin: ${adminUp?"Enabled (Up)":"Disabled (Down)"}</div></div>
        <div class="dt-box"><div class="dt-label">Lưu lượng (In / Out)</div><div class="dt-val mono" style="font-size:12.2px;">↓ ${esc(formatBps(sel.in_bps))} / ↑ ${esc(formatBps(sel.out_bps))}</div><div class="dt-sub mono">Tổng: ↓ ${esc(formatBytes(sel.in_octets))} / ↑ ${esc(formatBytes(sel.out_octets))}</div></div>
        <div class="dt-box"><div class="dt-label">Hoạt động cuối</div><div class="dt-val mono" style="font-size:12px;">${esc(sel.last_seen_up || "Chưa ghi nhận")}</div></div>
        ${parentCtrl}
      </div>${renderPortDiagAndDomHtml(sel)}${drawerHtml}`;
  }

  document.getElementById("mainContent").innerHTML = `
    <div class="card">
      <div class="sw-header">
        <div>
          <div style="font-size:17px;font-weight:700;">${esc(gw.hostname)} <span class="mono" style="font-weight:500;color:var(--muted);font-size:13px;">${esc(gw.ip)}</span> <span class="badge b-info" style="margin-left:4px;">Firewall / Gateway</span></div>
          <div class="sw-meta">
            <span><b>Model:</b> ${esc(gw.model || "—")}</span><span><b>Serial:</b> <span class="mono">${esc(gw.serial_num || "—")}</span></span>
            <span><b>Vị trí:</b> ${esc(gw.location || "—")}</span><span><b>Firmware:</b> ${esc(gw.firmware || "—")}</span>
            <span><b>Uptime:</b> ${esc(gw.sys_uptime || "—")}</span><span><b>Quét cuối:</b> ${esc(gw.last_poll_at || "Chưa quét")}</span>
          </div>
        </div>
        <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
          <div class="legend"><span><i class="dot dot-active"></i>Đang dùng</span><span><i class="dot dot-recent"></i>Mới ngắt</span><span><i class="dot dot-unused"></i>Chưa dùng</span></div>
          <button class="btn btn-sm" onclick="triggerPoll(${gw.id})">Quét con này</button>
        </div>
      </div>
      ${renderHealthStrip(gw, c, yDays, extraCards)}
      
    </div>
    <div class="card">${buildGatewayFaceplateHtml(gw, ports)}</div>
    <div class="card">${detailHtml}</div>
    <div class="card">
      <div class="section-title">
        <span>Cấu trúc Interface &amp; VLAN / Tunnel (${ports.length})</span>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          <input id="fgtTreeSearch" type="text" value="${esc(fgtTreeFilter)}" placeholder="Lọc nhanh tên, alias, IP, vlan, tunnel..." oninput="fgtTreeFilter=this.value;renderFgtTreeRows()" style="padding:5px 9px;border:1px solid #cbd5e1;border-radius:6px;min-width:220px;font-size:12.5px;">
          <button class="btn btn-sm" onclick="fgtExpandAll()">Mở hết</button>
          <button class="btn btn-sm" onclick="fgtCollapseAll()">Thu gọn</button>
          <button class="btn btn-sm ${fgtEditLayout?'btn-primary':''}" onclick="toggleFgtEditLayout()">${fgtEditLayout?'&#10003; Xong':'&#9998; Sửa layout'}</button>
        </div>
      </div>
      ${fgtEditLayout ? `<div class="fgt-edit-banner"><span>Đang ở chế độ <b>Sửa layout</b> — chỉnh loại (VLAN / Tunnel) và interface cha ở 2 cột ngoài cùng (tự lưu vào SQLite).</span><button class="btn btn-sm" onclick="toggleFgtEditLayout()">Đóng</button></div>` : ""}
      <div class="tbl-wrap">
        <table class="fgt-tree-tbl">
          <thead><tr>
            <th style="min-width:340px;">Interface</th><th>Loại</th><th>Trạng thái</th>
            <th>IP / Subnet</th><th>Tốc độ</th><th>Lưu lượng (In/Out)</th><th>ARP</th>
            ${fgtEditLayout ? '<th style="min-width:140px;">Sửa loại</th><th style="min-width:190px;">Interface cha</th>' : ""}
          </tr></thead>
          <tbody id="fgtTreeBody"></tbody>
        </table>
      </div>
    </div>
    <div class="card">
      <div class="section-title">
        <span>Bảng ARP trên ${esc(gw.hostname)} (<span id="arpShownCount">${arp.length}</span>/${arp.length})</span>
        <input id="arpFilterInput" type="text" placeholder="Lọc nhanh IP, MAC, Interface, Switch..." oninput="filterGatewayArp()" style="padding:5px 9px;border:1px solid #cbd5e1;border-radius:6px;min-width:250px;font-size:12.5px;">
      </div>
      <div class="tbl-wrap"><table><thead><tr><th>Địa chỉ IP</th><th>Địa chỉ MAC</th><th>Interface FortiGate</th><th>Vị trí Switch / Port</th><th>VLAN</th><th>Cập nhật</th></tr></thead><tbody id="gwArpBody"></tbody></table></div>
    </div>`;
  renderFgtTreeRows();
  filterGatewayArp();
}

function filterGatewayArp() {
  if (!currentGatewayData) return;
  const q = (document.getElementById("arpFilterInput")?.value || "").trim().toLowerCase(), qMac = q.replace(/[^0-9a-f]/g, "");
  const rows = (currentGatewayData.arp || []).filter(r => !q || r.ip.includes(q) || r.mac.includes(q) || (qMac.length >= 2 && r.mac.replace(/:/g,"").includes(qMac)) || (r.if_name||"").toLowerCase().includes(q) || (r.switch_port||"").toLowerCase().includes(q) || String(r.vlan||"").includes(q));
  const ce = document.getElementById("arpShownCount"); if (ce) ce.textContent = rows.length;
  const tb = document.getElementById("gwArpBody"); if (!tb) return;
  tb.innerHTML = rows.length ? rows.slice(0, 500).map(r => `<tr>
    <td class="mono"><b>${esc(r.ip)}</b></td><td class="mono">${esc(r.mac)}</td>
    <td class="mono">${esc(r.if_name || "—")}</td>
    <td>${r.switch_port?`<span class="mono" style="color:var(--accent);font-weight:600;">${esc(r.switch_port)}</span>`:'<span style="color:var(--muted);">—</span>'}</td>
    <td class="mono">${r.vlan?("VLAN "+r.vlan):"—"}</td>
    <td class="mono" style="font-size:11.5px;color:var(--muted);">${esc(r.updated_at||"—")}</td></tr>`).join("") : `<tr><td colspan="6" style="text-align:center;color:var(--muted);padding:16px;">Không có bản ghi ARP phù hợp.</td></tr>`;
}

