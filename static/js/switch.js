/* Network Manager v3.1 — Switch View Module (Route: /devices/sw/:id) */
/* ==================== SWITCH VIEW ==================== */
async function loadSwitch(swId, preserveSelection = true) {
  try {
    const data = await api("/api/switches/" + swId); currentSwitchData = data;
    if (!preserveSelection) { const first = data.ports.find(p => p.is_physical && p.state === "active") || data.ports[0]; selectedIfIndex = first ? first.if_index : null; showPortArpDetails = false; }
    renderSwitchView();
    refreshSparklinesAsync("sw");
  } catch (e) { document.getElementById("mainContent").innerHTML = `<div class="alert-box">Không tải được switch: ${esc(e.message)}</div>`; }
}

function renderSwitchView() {
  if (!currentSwitchData) return;
  const sw = currentSwitchData.switch, ports = currentSwitchData.ports, yDays = currentSwitchData.yellow_days;
  const ovSw = (overview.switches || []).find(x => x.id === sw.id), c = ovSw ? ovSw.counts : { active: 0, recent: 0, unused: 0, total: 0 };
  const { copperSlots, sfpSlots } = buildSwitchFaceplateSlots(sw, ports), lagPorts = ports.filter(p => p.is_lag).sort(portSortCmp);
  const ledClass = !sw.has_secret ? "off" : (sw.last_poll_status === "error" ? "err" : "");
  const warnSnmp = !overview.has_snmpwalk ? statusChipInfo("Thiếu snmpwalk", "Thiếu net-snmp", "Chạy <span class=\"mono\">sudo apt install -y snmp</span> trên server.", "warn") : "";
  const errChip = (sw.last_poll_status === "error" && sw.last_poll_error) ? statusChipInfo("Lỗi SNMP", "Lỗi quét SNMP — Switch", `<div><b>Thời điểm:</b> <span class="mono">${esc(sw.last_poll_at)}</span></div><div style="margin-top:4px;">${esc(sw.last_poll_error)}</div>`, "err") : "";
  const copperHtml = copperSlots.length ? `<div class="port-bank-wrap"><div class="port-bank">${renderGroupGrid(copperSlots, false, 12)}</div><div class="bank-cap">Đồng RJ45 (${copperSlots.length})</div></div>` : "";
  const sfpHtml = sfpSlots.length ? `${copperSlots.length?'<div class="sfp-divider"></div>':""}<div class="port-bank-wrap"><div class="port-bank">${renderGroupGrid(sfpSlots, true, sfpSlots.length>=12?12:4)}</div><div class="bank-cap">${sfpSlots.some(p=>String(p.media_type).includes("+"))?"Quang SFP+":"Quang SFP"} (${sfpSlots.length})</div></div>` : "";
  const lagHtml = lagPorts.length ? `<div class="lag-row"><span>Cổng gộp (LAG / Port-Channel):</span>${lagPorts.map(p => { const mc = p.member_ports ? formatPortListCompact(p.member_ports) : ""; return `<button class="lag-chip ${p.if_index===selectedIfIndex?"selected":""}" onclick="pickPort(${p.if_index})" title="${p.member_ports?"Thành viên: "+esc(p.member_ports):""}"><span class="dot dot-${p.state}"></span><b>${esc(p.name)}</b><span>${esc(speedLabel(p.speed_mbps, p.oper_status))}</span>${mc?`<span class="member-pill" style="margin-left:2px;">${esc(mc)}</span>`:""}</button>`; }).join("")}</div>` : "";

  const sel = ports.find(p => p.if_index === selectedIfIndex);
  let detailHtml = `<div style="color:var(--muted)">Chọn một cổng trên hình mặt trước switch hoặc trong bảng bên dưới để xem thông số chi tiết.</div>`;
  if (sel) {
    const adminUp = Number(sel.admin_status) === 1, dup = (sel.oper_status === 1 && sel.duplex) ? sel.duplex : "";
    const macList = sel.macs || [], nbList = sel.neighbors || [], recentList = sel.last_devices || [];
    const totalCount = sel.state === "active" ? (sel.current_mac_count || macList.length) : recentList.length;
    let drawerHtml = "";
    if (showPortArpDetails) {
      if (sel.state === "active" && (macList.length || nbList.length)) {
        const nbSum = nbList.map(n => `[${n.protocol}] ${n.remote_name || n.remote_ip || n.remote_mac}${n.remote_port ? " (port " + n.remote_port + ")" : ""}`).join(" · ");
        drawerHtml = `<div class="arp-drawer">${nbSum?`<div style="font-size:12px;margin-bottom:8px;color:var(--text-2);"><b>Hàng xóm LLDP/CDP:</b> ${esc(nbSum)}</div>`:""}${macList.length?`<div class="tbl-wrap"><table><thead><tr><th>Địa chỉ IP (từ ARP Firewall)</th><th>Địa chỉ MAC</th><th>VLAN</th></tr></thead><tbody>${macList.map(m=>`<tr><td class="mono">${m.ip?`<b>${esc(m.ip)}</b>`:'<span style="color:var(--muted);">Chưa có trong ARP</span>'}</td><td class="mono">${esc(m.mac)}</td><td class="mono">${m.vlan?("VLAN "+m.vlan):"—"}</td></tr>`).join("")}</tbody></table></div>`:`<div style="font-size:12.5px;color:var(--muted);">Không có bản ghi MAC nào trên cổng này.</div>`}</div>`;
      } else if (sel.state === "recent" && recentList.length) {
        drawerHtml = `<div class="arp-drawer"><div style="font-size:12px;font-weight:600;color:var(--warn-txt);margin-bottom:6px;">Thiết bị cắm gần nhất (${esc(sel.last_seen_up)}):</div><div style="display:flex;gap:6px;flex-wrap:wrap;">${recentList.map(x=>`<span class="bc-pill mono">${esc(x)}</span>`).join("")}</div></div>`;
      } else drawerHtml = `<div class="arp-drawer" style="font-size:12.5px;color:var(--muted);">Chưa ghi nhận dữ liệu ARP / MAC trên cổng này.</div>`;
    }
    detailHtml = `
      <div class="detail-section-hdr">
        <div class="detail-port-title"><span class="mono">${esc(sel.name)}</span>${mediaBadgeHtml(sel)}<span class="badge b-${sel.state}">${stateLabel(sel.state)}</span>${!adminUp?'<span class="badge b-err">Admin Shutdown</span>':""}</div>
        <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
          <span style="font-size:12px;color:var(--muted);">ifIndex: <b class="mono">${sel.if_index}</b>${sel.description ? " · " + esc(sel.description) : ""}</span>
          <button class="btn btn-sm" onclick="openPortMetricsModal(${sw.id}, ${sel.if_index})">&#128200; Biểu đồ</button>
          <button class="btn btn-sm ${showPortArpDetails?'btn-primary':''}" onclick="togglePortArpDrawer()">${showPortArpDetails?"Ẩn chi tiết ARP / MAC":`Chi tiết ARP / MAC (${totalCount})`}</button>
        </div>
      </div>
      <div class="detail-grid">
        <div class="dt-box"><div class="dt-label">Loại kết nối</div><div class="dt-val">${esc(mediaLongLabel(sel))}</div>${sel.member_ports?`<div class="dt-sub mono" style="color:var(--text-2);font-weight:600;">Thành viên: ${esc(sel.member_ports)}</div>`:`<div class="dt-sub">${sel.is_uplink?"Vai trò: Uplink / Trunk":"Vai trò: Cổng người dùng / AP / Access"}</div>`}</div>
        <div class="dt-box"><div class="dt-label">VLAN / Mode</div><div class="dt-val">${vlanCellHtml(sel)}</div><div class="dt-sub">${sel.voice_vlan ? "Voice VLAN: " + esc(sel.voice_vlan) : "—"}</div></div>
        <div class="dt-box"><div class="dt-label">Tốc độ &amp; Duplex</div><div class="dt-val mono">${esc(speedLabel(sel.speed_mbps, sel.oper_status))}${dup ? ` · <span class="${dup==="Half"?"warn-num":""}">${esc(dup)}</span>` : ""}</div><div class="dt-sub">Admin: ${adminUp?"Enabled (Up)":"Disabled (Shutdown)"}</div></div>
        <div class="dt-box"><div class="dt-label">Lưu lượng (In / Out)</div><div class="dt-val mono" style="font-size:12.2px;">↓ ${esc(formatBps(sel.in_bps))} / ↑ ${esc(formatBps(sel.out_bps))}</div><div class="dt-sub mono">Tổng: ↓ ${esc(formatBytes(sel.in_octets))} / ↑ ${esc(formatBytes(sel.out_octets))}</div></div>
        <div class="dt-box"><div class="dt-label">MTU &amp; Hoạt động cuối</div><div class="dt-val mono">MTU ${sel.mtu || "—"}</div><div class="dt-sub">${esc(sel.last_seen_up || "Chưa ghi nhận")}</div></div>
        ${sel.poe_status?`<div class="dt-box"><div class="dt-label">Cấp nguồn PoE</div><div class="dt-val">${sel.poe_status==="Delivering"?'<span class="badge b-active">Delivering</span>':esc(sel.poe_status)}</div></div>`:""}
        <div class="dt-box"><div class="dt-label">Description (ifAlias)</div><div class="dt-val" style="font-size:12.5px;">${esc(sel.description || "Chưa đặt mô tả")}</div></div>
      </div>${renderPortDiagAndDomHtml(sel)}${drawerHtml}`;
  }

  const ordered = [
    ...ports.filter(p => p.is_physical && !isFiberMedia(p)).sort(portSortCmp),
    ...ports.filter(p => p.is_physical && isFiberMedia(p)).sort(portSortCmp),
    ...lagPorts,
  ];
  const rowsHtml = ordered.length ? ordered.map(p => `<tr id="row-${p.if_index}" class="port-row-tr ${p.if_index===selectedIfIndex?"selected":""}" onclick="pickPort(${p.if_index}, false, false)">
    <td class="mono"><b>${esc(p.name)}</b>${p.member_ports?` <span class="member-pill" style="margin-left:4px;" title="Thành viên: ${esc(p.member_ports)}">${esc(formatPortListCompact(p.member_ports))}</span>`:""}</td><td>${mediaBadgeHtml(p)}</td>
    <td><span class="badge b-${p.state}">${stateLabel(p.state)}</span>${Number(p.admin_status)!==1?' <span class="badge b-err">Shut</span>':""}</td>
    <td class="mono">${esc(speedLabel(p.speed_mbps, p.oper_status))}${(p.oper_status===1&&p.duplex)?" · "+esc(p.duplex):""}</td>
    <td>${vlanCellHtml(p)}</td><td>${esc(p.description || "—")}</td>
    <td class="mono" style="font-size:11.5px;">${p.oper_status===1?`↓ ${formatBps(p.in_bps)} / ↑ ${formatBps(p.out_bps)}`:"—"}</td>
    <td class="mono" style="font-size:11.5px;">${esc(p.last_seen_up || "—")}</td></tr>`).join("") : `<tr><td colspan="8" style="color:var(--muted);text-align:center;padding:18px;">Chưa có dữ liệu SNMP.</td></tr>`;

  document.getElementById("mainContent").innerHTML = `
    ${warnSnmp}
    <div class="card">
      <div class="sw-header">
        <div>
          <div style="font-size:17px;font-weight:700;">${esc(sw.hostname)} <span class="mono" style="font-weight:500;color:var(--muted);font-size:13px;">${esc(sw.ip)}</span></div>
          <div class="sw-meta">
            <span><b>Model:</b> ${esc(sw.model || "—")}</span><span><b>Serial:</b> <span class="mono">${esc(sw.serial_num || "—")}</span></span>
            <span><b>Vị trí:</b> ${esc(sw.location || "—")}</span><span><b>Firmware:</b> ${esc(sw.firmware || "—")}</span>
            <span><b>Uptime:</b> ${esc(sw.sys_uptime || "—")}</span><span><b>Quét cuối:</b> ${esc(sw.last_poll_at || "Chưa quét")}</span>
          </div>
        </div>
        <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
          <div class="legend"><span><i class="dot dot-active"></i>Đang dùng</span><span><i class="dot dot-recent"></i>Mới ngắt</span><span><i class="dot dot-unused"></i>Chưa dùng</span></div>
          <button class="btn btn-sm" onclick="triggerPoll(${sw.id})">Quét con này</button>
        </div>
      </div>
      ${renderHealthStrip(sw, c, yDays)}
    </div>
    <div class="card"><div class="rack-scroll"><div class="chassis">
      <div class="rack-ear"><div class="ear-hole"></div><div class="ear-hole"></div></div>
      <div class="chassis-panel"><div><div class="brand-mark">SWITCH</div><div class="chassis-model">${esc(sw.model || sw.hostname)}</div></div>
        <div class="sys-leds"><div class="sys-led-row"><span class="sys-led ${ledClass}"></span>SYST</div><div class="sys-led-row"><span class="sys-led ${ledClass}"></span>STAT</div><div class="sys-led-row"><span class="sys-led ${sw.last_poll_status==='ok'?'':'off'}"></span>SNMP</div></div></div>
      <div class="ports-area">${copperHtml}${sfpHtml}</div>
      <div class="rack-ear right"><div class="ear-hole"></div><div class="ear-hole"></div></div>
    </div></div>${lagHtml}</div>
    <div class="card">${detailHtml}</div>
    <div class="card"><div class="section-title"><span>Danh sách cổng (${ordered.length})</span></div>
      <div class="tbl-wrap"><table><thead><tr><th>Port</th><th>Loại</th><th>Trạng thái</th><th>Tốc độ / Duplex</th><th>VLAN / Mode</th><th>Description</th><th>Lưu lượng (In/Out)</th><th>Hoạt động gần nhất</th></tr></thead><tbody>${rowsHtml}</tbody></table></div></div>`;
  if (flashTargetIfIndex !== null) setTimeout(() => { flashTargetIfIndex = null; }, 2200);
}


