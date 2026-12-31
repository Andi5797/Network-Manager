/* Network Manager v3.1 — Settings Module (Route: /settings) */
/* ==================== SETTINGS TAB ==================== */
async function loadSettings() {
  try { settingsCache = await api("/api/settings"); const valid = new Set(settingsCache.devices.map(d => d.id)); selectedDeviceIds = new Set([...selectedDeviceIds].filter(id => valid.has(id))); renderSettingsView(); }
  catch (e) { document.getElementById("mainContent").innerHTML = `<div class="alert-box">Lỗi tải cài đặt: ${esc(e.message)}</div>`; }
}
function toggleSelectAll(ck) { selectedDeviceIds = ck && settingsCache ? new Set(settingsCache.devices.map(d => d.id)) : new Set(); renderSettingsView(); }
function toggleDeviceCheck(id, ck) { ck ? selectedDeviceIds.add(id) : selectedDeviceIds.delete(id); updateSelectionUI(); }
function updateSelectionUI() {
  const n = selectedDeviceIds.size, b1 = document.getElementById("btnApplySelected"), b2 = document.getElementById("btnTestSelected"), ca = document.getElementById("chkAllDevices");
  if (b1) { b1.textContent = `Áp dụng cho đã chọn (${n})`; b1.disabled = n === 0; }
  if (b2) { b2.textContent = `Test SNMP đã chọn (${n})`; b2.disabled = n === 0; }
  if (ca && settingsCache) { ca.checked = settingsCache.devices.length > 0 && n === settingsCache.devices.length; ca.indeterminate = n > 0 && n < settingsCache.devices.length; }
  document.querySelectorAll("tr[data-dev-id]").forEach(tr => tr.classList.toggle("dev-checked", selectedDeviceIds.has(parseInt(tr.getAttribute("data-dev-id"), 10))));
}
function renderAutoInfoHtml(info, ed) {
  const src = info || ed;
  if (!src || (!src.model && !src.sys_uptime && (!src.hostname || src.hostname === src.ip))) return `<div style="color:var(--muted);font-size:12.5px;">Chưa dò SNMP. Nhấn <b>Dò &amp; Tự điền (SNMP)</b> hoặc bấm <b>Lưu thiết bị</b>.</div>`;
  const lat = info && info.latency_ms !== undefined ? `<span class="badge b-active">Phản hồi ${info.latency_ms}ms</span>` : `<span class="badge b-info">${ed?.auto_override?"Đang ghi đè thủ công":"Tự cập nhật từ SNMP"}</span>`;
  return `<div class="auto-box-title"><span>Thông tin tự nhận diện từ SNMP</span>${lat}</div><div class="detail-grid" style="font-size:12.5px;">
    <div class="dt-box"><div class="dt-label">Hostname</div><div class="dt-val mono">${esc(src.hostname||"—")}</div></div>
    <div class="dt-box"><div class="dt-label">Model</div><div class="dt-val">${esc(src.model||"—")}</div></div>
    <div class="dt-box"><div class="dt-label">Serial</div><div class="dt-val mono">${esc(src.serial_num||"—")}</div></div>
    <div class="dt-box"><div class="dt-label">Vai trò</div><div class="dt-val">${src.role==="gateway"?"Firewall / Gateway":(src.role==="ap"?"Wi-Fi AP (UniFi)":(src.role==="nas"?"NAS / Storage (Synology)":"Switch"))}</div></div>
    <div class="dt-box"><div class="dt-label">Số cổng</div><div class="dt-val mono">${src.copper_count} RJ45 + ${src.sfp_count} SFP</div></div>
    <div class="dt-box"><div class="dt-label">Uptime</div><div class="dt-val">${esc(src.sys_uptime||"—")}</div></div></div>`;
}
function renderSettingsView() {
  const { settings, devices, logs, arp_count, has_snmpwalk } = settingsCache;
  const ed = editingDeviceId ? devices.find(d => d.id === editingDeviceId) : null;
  const n = selectedDeviceIds.size, allCk = devices.length > 0 && n === devices.length;
  const formHtml = showDeviceForm ? `<div class="card" id="devFormCard" style="border-color:var(--accent-bd);">
    <div class="section-title"><span class="sec-title-l">${ed?"Sửa thiết bị: "+esc(ed.hostname):"Thêm thiết bị mới"} ${infoBtn("Tự nhận diện SNMP", "Chỉ cần nhập IP, Vị trí và SNMP (trống = dùng mặc định) — tự nhận diện Switch, FortiGate, UniFi AP hoặc Synology NAS.")}</span><button class="btn btn-sm" onclick="closeDeviceForm()">Đóng</button></div>
    <div class="form-grid">
      <div class="field"><label>Địa chỉ IP *</label><input id="fIp" value="${esc(ed?.ip||"")}" placeholder="192.168.1.x"></div>
      <div class="field"><label>Tầng / Vị trí</label><input id="fLoc" value="${esc(ed?.location||"")}" placeholder="Tầng 7, Tầng 5, Server Room..."></div>
      <div class="field"><label>SNMP Version</label><select id="fVer" onchange="toggleSnmpVer()"><option value="2c" ${(ed?.snmp_version||"2c")==="2c"?"selected":""}>SNMPv2c</option><option value="3" ${ed?.snmp_version==="3"?"selected":""}>SNMPv3</option></select></div>
      <div class="field" id="grpV2"><label>SNMP Community (v2c)</label><div class="pw-wrap"><input id="fComm" type="password" autocomplete="new-password" placeholder="${ed?.has_secret?'•••• (để trống giữ nguyên)':'Trống = dùng mặc định'}"><button type="button" class="pw-toggle" onclick="togglePw('fComm',this)">Hiện</button></div></div>
      <div class="field" id="grpV3User" style="display:none;"><label>SNMPv3 Username</label><input id="fV3User" value="${esc(ed?.snmp_v3_user||"")}"></div>
      <div class="field" id="grpV3Lvl" style="display:none;"><label>Security Level</label><select id="fV3Lvl"><option value="authPriv" ${(ed?.snmp_v3_level||"authPriv")==="authPriv"?"selected":""}>authPriv</option><option value="authNoPriv" ${ed?.snmp_v3_level==="authNoPriv"?"selected":""}>authNoPriv</option><option value="noAuthNoPriv" ${ed?.snmp_v3_level==="noAuthNoPriv"?"selected":""}>noAuthNoPriv</option></select></div>
      <div class="field" id="grpV3AP" style="display:none;"><label>Auth Protocol</label><select id="fV3AP"><option value="SHA" ${(ed?.snmp_v3_auth_proto||"SHA")==="SHA"?"selected":""}>SHA</option><option value="SHA-256" ${ed?.snmp_v3_auth_proto==="SHA-256"?"selected":""}>SHA-256</option><option value="MD5" ${ed?.snmp_v3_auth_proto==="MD5"?"selected":""}>MD5</option></select></div>
      <div class="field" id="grpV3APass" style="display:none;"><label>Auth Password</label><input id="fV3APass" type="password" placeholder="${ed?.has_secret?'Để trống giữ nguyên':''}"></div>
      <div class="field" id="grpV3PP" style="display:none;"><label>Priv Protocol</label><select id="fV3PP"><option value="AES" ${(ed?.snmp_v3_priv_proto||"AES")==="AES"?"selected":""}>AES</option><option value="AES-256" ${ed?.snmp_v3_priv_proto==="AES-256"?"selected":""}>AES-256</option><option value="DES" ${ed?.snmp_v3_priv_proto==="DES"?"selected":""}>DES</option></select></div>
      <div class="field" id="grpV3PPass" style="display:none;"><label>Priv Password</label><input id="fV3PPass" type="password" placeholder="${ed?.has_secret?'Để trống giữ nguyên':''}"></div>
    </div>
    <div id="autoInfoBox" class="auto-box">${renderAutoInfoHtml(lastDiscovered, ed)}</div>
    <details id="advDetails" class="adv-details" ${ed?.auto_override?"open":""}>
      <summary>Tùy chỉnh thủ công &amp; sắp xếp thứ tự</summary>
      <div style="margin-bottom:10px;"><label style="display:inline-flex;align-items:center;gap:6px;cursor:pointer;font-size:12.5px;"><input id="fAutoOverride" type="checkbox" ${ed?.auto_override?"checked":""}>Ghi đè thủ công</label></div>
      <div class="form-grid">
        <div class="field"><label>Hostname ghi đè</label><input id="fHost" value="${esc(ed?.hostname||"")}"></div>
        <div class="field"><label>Vai trò</label><select id="fRole"><option value="switch" ${(ed?.role||window._addDefaultRole||"switch")==="switch"?"selected":""}>Switch</option><option value="ap" ${(ed?.role||window._addDefaultRole)==="ap"?"selected":""}>Wi-Fi AP (UniFi)</option><option value="nas" ${(ed?.role||window._addDefaultRole)==="nas"?"selected":""}>NAS / Storage (Synology)</option><option value="gateway" ${(ed?.role||window._addDefaultRole)==="gateway"?"selected":""}>Firewall / Gateway</option></select></div>
        <div class="field"><label>Model</label><input id="fModel" value="${esc(ed?.model||"")}"></div>
        <div class="field"><label>Loại đọc SNMP</label><select id="fSnmpType"><option value="qbridge" ${(ed?.snmp_type||"qbridge")==="qbridge"?"selected":""}>Q-BRIDGE-MIB</option><option value="cisco_ios" ${ed?.snmp_type==="cisco_ios"?"selected":""}>Cisco IOS (community@vlan)</option><option value="unifi" ${ed?.snmp_type==="unifi"?"selected":""}>UniFi AP (UBNT-UniFi-MIB)</option><option value="synology" ${ed?.snmp_type==="synology"?"selected":""}>Synology NAS (SYNOLOGY-MIB)</option></select></div>
        <div class="field"><label>Số cổng RJ45</label><input id="fCopper" type="number" min="0" max="96" value="${ed?ed.copper_count:24}"></div>
        <div class="field"><label>Số cổng SFP</label><input id="fSfp" type="number" min="0" max="48" value="${ed?ed.sfp_count:4}"></div>
        <div class="field"><label>VLAN quét MAC (IOS)</label><input id="fVlans" value="${esc(ed?.ios_vlans||"")}" placeholder="Tự dò qua VTP"></div>
        <div class="field"><label>Thứ tự</label><input id="fOrder" type="number" value="${ed?ed.sort_order:100}"></div>
        <div class="field"><label>Trạng thái quét</label><select id="fEnabled"><option value="1" ${!ed||ed.enabled?"selected":""}>Bật tự động quét</option><option value="0" ${ed&&!ed.enabled?"selected":""}>Tạm tắt</option></select></div>
      </div>
    </details>
    <div style="margin-top:14px;display:flex;gap:8px;flex-wrap:wrap;"><button class="btn btn-primary" onclick="saveDevice()">Lưu thiết bị</button><button class="btn" onclick="discoverDeviceForm()">Dò &amp; Tự điền (SNMP)</button><button class="btn" onclick="closeDeviceForm()">Hủy</button></div><div id="devFormMsg"></div></div>` : "";

  const filteredDevs = devices.filter(d => settingsRoleFilter === "all" || d.role === settingsRoleFilter);
  const devRows = filteredDevs.map(d => `<tr data-dev-id="${d.id}" class="${selectedDeviceIds.has(d.id)?'dev-checked':''}">
    <td style="width:34px;text-align:center;"><input type="checkbox" ${selectedDeviceIds.has(d.id)?"checked":""} onchange="toggleDeviceCheck(${d.id},this.checked)"></td>
    <td><b>${esc(d.hostname)}</b>${!d.enabled?' <span class="badge b-unused">Tắt</span>':""}</td><td class="mono">${esc(d.ip)}</td>
    <td>${d.role==="gateway"?'<span class="badge b-info">Firewall</span>':(d.role==="ap"?'<span class="b-ap">Wi-Fi AP</span>':(d.role==="nas"?'<span class="b-nas">NAS</span>':"Switch"))}</td>
    <td>${esc(d.location||"—")}</td><td>${esc(d.model||"—")}</td>
    <td class="mono">${d.role==="gateway"?"FGT/ARP":(d.role==="ap"?"UniFi":(d.role==="nas"?"Synology":(d.snmp_type==="cisco_ios"?"IOS":"Q-BRIDGE")))}</td>
    <td class="mono">${d.role==="ap"?`${Math.max(0,d.clients_count||0)} cl`:(d.role==="nas"?`${d.nas_summary?.disk_total||0} ổ · ${d.nas_summary?.max_vol_pct??0}%`:`${d.copper_count}+${d.sfp_count}`)}</td>
    <td>${d.has_secret?`<span class="badge b-active">v${esc(d.snmp_version)} OK</span>`:'<span class="badge b-recent">Chưa điền</span>'}</td>
    <td>${d.last_poll_status==="ok"?'<span class="badge b-active">OK</span>':(d.last_poll_status==="error"?`<span class="badge b-err" title="${esc(d.last_poll_error)}">Lỗi</span>`:'<span class="badge b-unused">Chờ</span>')}<div style="font-size:11px;color:var(--muted);">${esc(d.last_poll_at||"")}</div></td>
    <td style="white-space:nowrap;"><button class="btn btn-sm" onclick="testSavedDevice(${d.id})">Test</button> <button class="btn btn-sm" onclick="triggerPoll(${d.id})">Quét</button> <button class="btn btn-sm" onclick="openEditDevice(${d.id})">Sửa</button> <button class="btn btn-sm btn-danger" onclick="deleteDevice(${d.id},'${esc(d.hostname)}')">Xóa</button></td></tr>`).join("");

  const logRows = logs.length ? logs.map(l => `<tr><td class="mono">${esc(l.started_at)}</td><td class="mono">${esc(l.finished_at)}</td><td><span class="badge ${l.status==='ok'?'b-active':(l.status==='partial'?'b-recent':'b-err')}">${esc(l.status)}</span></td><td>${esc(l.summary)}</td></tr>`).join("") : `<tr><td colspan="4" style="color:var(--muted);text-align:center;">Chưa có lịch sử quét.</td></tr>`;
  document.getElementById("mainContent").innerHTML = `
    ${!has_snmpwalk?'<div class="warn-banner">Chưa cài <b>snmpwalk</b> trên Ubuntu. Chạy: <span class="mono">sudo apt install -y snmp</span></div>':""}
    <div class="card">
      <div class="section-title"><span>Cấu hình chung &amp; SNMP Community mặc định</span><span style="font-size:12px;color:var(--muted);font-weight:400;">ARP đã thu thập: <b>${arp_count}</b> bản ghi</span></div>
      <div class="form-grid">
        <div class="field"><label>Chu kỳ quét (phút)</label><input id="gInterval" type="number" min="1" max="1440" value="${settings.poll_interval_min}"></div>
        <div class="field"><label>Ngưỡng màu Vàng (ngày)</label><input id="gYellow" type="number" min="0" max="365" value="${settings.yellow_days}"></div>
        <div class="field"><label>SNMP Timeout (giây)</label><input id="gTimeout" type="number" min="1" max="15" value="${settings.snmp_timeout}"></div>
        <div class="field"><label>SNMP Retries</label><input id="gRetries" type="number" min="0" max="5" value="${settings.snmp_retries}"></div>
        <div class="field"><label>SNMP Community mặc định (v2c)</label><div class="pw-wrap"><input id="gDefComm" type="password" autocomplete="new-password" placeholder="${settings.has_default_community?'•••• (đang lưu — nhập mới để đổi)':'Nhập SNMP community'}"><button type="button" class="pw-toggle" onclick="togglePw('gDefComm',this)">Hiện</button></div><div class="field-hint">Nhập xong bấm nút áp dụng bên dưới — hệ thống tự lưu và ghi đè ngay.</div></div>
      </div>
      <div class="apply-bar"><button class="btn btn-primary" onclick="saveGlobalSettings()">Lưu cấu hình chung</button>
        <div style="display:flex;gap:8px;flex-wrap:wrap;"><button id="btnApplySelected" class="btn" ${n===0?"disabled":""} onclick="applyCommunity('selected')">Áp dụng cho đã chọn (${n})</button><button class="btn" onclick="applyCommunity('empty_only')">Chỉ thiết bị chưa có SNMP</button><button class="btn btn-warn" onclick="applyCommunity('all')">Ghi đè tất cả thiết bị</button></div></div><div id="globalMsg"></div>
    </div>${formHtml}
    <div class="card"><div class="section-title">
        <span style="display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;">Danh sách thiết bị (${filteredDevs.length}/${devices.length})
          <div class="rng-group">
            <button class="rng-btn ${settingsRoleFilter==='all'?'active':''}" onclick="settingsRoleFilter='all';renderSettingsView()">Tất cả (${devices.length})</button>
            <button class="rng-btn ${settingsRoleFilter==='switch'?'active':''}" onclick="settingsRoleFilter='switch';renderSettingsView()">Switch (${devices.filter(x=>x.role==='switch').length})</button>
            <button class="rng-btn ${settingsRoleFilter==='ap'?'active':''}" onclick="settingsRoleFilter='ap';renderSettingsView()">Wi-Fi AP (${devices.filter(x=>x.role==='ap').length})</button>
            <button class="rng-btn ${settingsRoleFilter==='nas'?'active':''}" onclick="settingsRoleFilter='nas';renderSettingsView()">NAS (${devices.filter(x=>x.role==='nas').length})</button>
            <button class="rng-btn ${settingsRoleFilter==='gateway'?'active':''}" onclick="settingsRoleFilter='gateway';renderSettingsView()">Firewall (${devices.filter(x=>x.role==='gateway').length})</button>
          </div>
        </span>
        <div style="display:flex;gap:8px;flex-wrap:wrap;"><button id="btnTestSelected" class="btn btn-sm" ${n===0?"disabled":""} onclick="testSelectedDevices()">Test SNMP đã chọn (${n})</button><button class="btn btn-sm" onclick="openAddDevice('nas')">+ Thêm NAS</button><button class="btn btn-sm" onclick="openAddDevice('ap')">+ Thêm Wi-Fi AP</button><button class="btn btn-primary btn-sm" onclick="openAddDevice('switch')">+ Thêm thiết bị mới</button></div>
      </div>
      <div id="tableTestMsg"></div><div class="tbl-wrap" style="margin-top:8px;"><table><thead><tr>
        <th style="width:34px;text-align:center;"><input id="chkAllDevices" type="checkbox" ${allCk?"checked":""} onchange="toggleSelectAll(this.checked)"></th>
        <th>Hostname</th><th>IP</th><th>Vai trò</th><th>Vị trí</th><th>Model</th><th>SNMP Type</th><th>Cổng</th><th>SNMP</th><th>Quét cuối</th><th>Thao tác</th></tr></thead><tbody>${devRows}</tbody></table></div></div>
    ${renderMetricsSettingsCard(settingsCache.metrics_status)}
    <div class="card"><div class="section-title"><span>Nhật ký quét gần nhất</span></div><div class="tbl-wrap"><table><thead><tr><th>Bắt đầu</th><th>Kết thúc</th><th>Trạng thái</th><th>Tóm tắt</th></tr></thead><tbody>${logRows}</tbody></table></div></div>`;
  updateSelectionUI(); if (showDeviceForm) toggleSnmpVer();
}
function toggleSnmpVer() {
  const v = document.getElementById("fVer"); if (!v) return; const is3 = v.value === "3";
  document.getElementById("grpV2").style.display = is3 ? "none" : "block";
  ["grpV3User","grpV3Lvl","grpV3AP","grpV3APass","grpV3PP","grpV3PPass"].forEach(id => document.getElementById(id).style.display = is3 ? "block" : "none");
}
function openAddDevice(defRole = "switch") { editingDeviceId = null; lastDiscovered = null; window._addDefaultRole = defRole; showDeviceForm = true; renderSettingsView(); document.getElementById("devFormCard")?.scrollIntoView({ behavior: "smooth" }); }
function openEditDevice(id) { editingDeviceId = id; lastDiscovered = null; showDeviceForm = true; renderSettingsView(); document.getElementById("devFormCard")?.scrollIntoView({ behavior: "smooth" }); }
function closeDeviceForm() { editingDeviceId = null; lastDiscovered = null; showDeviceForm = false; renderSettingsView(); }
function readDeviceForm() {
  return {
    ip: document.getElementById("fIp").value.trim(), location: document.getElementById("fLoc").value.trim(),
    snmp_version: document.getElementById("fVer").value, snmp_community: document.getElementById("fComm").value.trim(),
    snmp_v3_user: document.getElementById("fV3User").value.trim(), snmp_v3_level: document.getElementById("fV3Lvl").value,
    snmp_v3_auth_proto: document.getElementById("fV3AP").value, snmp_v3_auth_pass: document.getElementById("fV3APass").value,
    snmp_v3_priv_proto: document.getElementById("fV3PP").value, snmp_v3_priv_pass: document.getElementById("fV3PPass").value,
    auto_override: document.getElementById("fAutoOverride").checked, hostname: document.getElementById("fHost").value.trim(),
    role: document.getElementById("fRole").value, model: document.getElementById("fModel").value.trim(),
    snmp_type: document.getElementById("fSnmpType").value, copper_count: parseInt(document.getElementById("fCopper").value || "0", 10),
    sfp_count: parseInt(document.getElementById("fSfp").value || "0", 10), ios_vlans: document.getElementById("fVlans").value.trim(),
    sort_order: parseInt(document.getElementById("fOrder").value || "100", 10), enabled: document.getElementById("fEnabled").value === "1",
  };
}
async function discoverDeviceForm() {
  const msg = document.getElementById("devFormMsg"); msg.innerHTML = `<div style="margin-top:8px;color:var(--muted);">Đang dò SNMP...</div>`;
  try {
    const p = readDeviceForm(); if (editingDeviceId) p.device_id = editingDeviceId;
    const d = (await api("/api/settings/discover-snmp", { method: "POST", body: JSON.stringify(p) })).discovered;
    lastDiscovered = d; document.getElementById("autoInfoBox").innerHTML = renderAutoInfoHtml(d, null);
    document.getElementById("fHost").value = d.hostname || ""; document.getElementById("fRole").value = d.role || "switch";
    document.getElementById("fModel").value = d.model || ""; document.getElementById("fSnmpType").value = d.snmp_type || "qbridge";
    document.getElementById("fCopper").value = d.copper_count ?? 0; document.getElementById("fSfp").value = d.sfp_count ?? 0;
    document.getElementById("fVlans").value = d.ios_vlans || "";
    if (!document.getElementById("fLoc").value.trim() && d.sys_location) document.getElementById("fLoc").value = d.sys_location;
    msg.innerHTML = `<div class="msg-ok">Đã nhận diện: <b>${esc(d.hostname)}</b> — ${esc(d.model||d.role)} (${d.latency_ms}ms).</div>`;
  } catch (e) { msg.innerHTML = `<div class="msg-err">Thất bại: ${esc(e.message)}</div>`; }
}
async function saveGlobalSettings() {
  try {
    const res = await api("/api/settings/global", { method: "POST", body: JSON.stringify({
      poll_interval_min: parseInt(document.getElementById("gInterval").value || "5", 10),
      yellow_days: parseInt(document.getElementById("gYellow").value || "7", 10),
      snmp_timeout: parseInt(document.getElementById("gTimeout").value || "3", 10),
      snmp_retries: parseInt(document.getElementById("gRetries").value || "1", 10),
      default_snmp_community: document.getElementById("gDefComm").value.trim(),
    })});
    settingsCache = await api("/api/settings"); await refreshOverviewSilent(true); renderSettingsView();
    document.getElementById("globalMsg").innerHTML = `<div class="msg-ok">${esc(res.message)}</div>`;
  } catch (e) { document.getElementById("globalMsg").innerHTML = `<div class="msg-err">${esc(e.message)}</div>`; }
}
async function applyCommunity(mode) {
  const el = document.getElementById("globalMsg"), comm = (document.getElementById("gDefComm")?.value || "").trim(), ids = [...selectedDeviceIds];
  if (mode === "selected" && !ids.length) { el.innerHTML = `<div class="msg-err">Hãy tích chọn ít nhất 1 thiết bị.</div>`; return; }
  if (mode === "all" && !confirm(comm ? "Lưu Community mới và ghi đè TẤT CẢ thiết bị?" : "Ghi đè Community mặc định sang TẤT CẢ thiết bị?")) return;
  if (mode === "selected" && !confirm(`Ghi đè SNMPv2c cho ${ids.length} thiết bị đã chọn?`)) return;
  try {
    const res = await api("/api/settings/apply-default-snmp", { method: "POST", body: JSON.stringify({ mode, community: comm, device_ids: ids }) });
    settingsCache = await api("/api/settings"); await refreshOverviewSilent(true); renderSettingsView();
    document.getElementById("globalMsg").innerHTML = `<div class="msg-ok">${esc(res.message)}</div>`;
  } catch (e) { el.innerHTML = `<div class="msg-err">${esc(e.message)}</div>`; }
}
async function testSelectedDevices() {
  const ids = [...selectedDeviceIds]; if (!ids.length) return;
  document.getElementById("tableTestMsg").innerHTML = `<div style="color:var(--muted);font-size:12.5px;">Đang test SNMP cho ${ids.length} thiết bị...</div>`;
  const lines = []; let ok = 0;
  for (const id of ids) {
    const d = settingsCache.devices.find(x => x.id === id), lbl = d ? `${d.hostname} (${d.ip})` : `ID ${id}`;
    try { const info = (await api("/api/settings/discover-snmp", { method: "POST", body: JSON.stringify({ device_id: id }) })).discovered; ok++; lines.push(`<span style="color:var(--active-txt);">&#10003; ${esc(lbl)}: ${esc(info.hostname)} · ${esc(info.model||info.role)} (${info.latency_ms}ms)</span>`); }
    catch (e) { lines.push(`<span style="color:var(--danger-txt);">&#10007; ${esc(lbl)}: ${esc(e.message)}</span>`); }
  }
  await loadSettings(); await refreshOverviewSilent(true);
  document.getElementById("tableTestMsg").innerHTML = `<div class="${ok===ids.length?'msg-ok':'msg-err'}" style="margin-top:0;margin-bottom:8px;"><b>Kết quả Test (${ok}/${ids.length}):</b><br>${lines.join("<br>")}</div>`;
}
async function saveDevice() {
  const msg = document.getElementById("devFormMsg"); msg.innerHTML = `<div style="margin-top:8px;color:var(--muted);">Đang lưu &amp; dò SNMP...</div>`;
  try {
    const p = readDeviceForm();
    const res = editingDeviceId ? await api("/api/devices/" + editingDeviceId, { method: "PUT", body: JSON.stringify(p) }) : await api("/api/devices", { method: "POST", body: JSON.stringify(p) });
    showDeviceForm = false; editingDeviceId = null; lastDiscovered = null;
    const fEl = document.getElementById("devFilterInput"); if (fEl) fEl.value = "";
    await loadSettings(); await refreshOverviewSilent(true);
    if (res.message) document.getElementById("tableTestMsg").innerHTML = `<div class="${res.warning?'msg-err':'msg-ok'}" style="margin-top:0;margin-bottom:8px;">${esc(res.message)}</div>`;
  } catch (e) { msg.innerHTML = `<div class="msg-err">${esc(e.message)}</div>`; }
}
async function testSavedDevice(id) {
  document.getElementById("tableTestMsg").innerHTML = `<div style="color:var(--muted);font-size:12.5px;">Đang test SNMP...</div>`;
  try {
    const d = (await api("/api/settings/discover-snmp", { method: "POST", body: JSON.stringify({ device_id: id }) })).discovered;
    await loadSettings(); await refreshOverviewSilent(true);
    document.getElementById("tableTestMsg").innerHTML = `<div class="msg-ok" style="margin-top:0;margin-bottom:8px;">Test OK (${d.latency_ms}ms): <b>${esc(d.hostname)}</b> | ${esc(d.model||d.role)} | ${d.copper_count}+${d.sfp_count} cổng</div>`;
  } catch (e) { document.getElementById("tableTestMsg").innerHTML = `<div class="msg-err" style="margin-top:0;margin-bottom:8px;">Test lỗi: ${esc(e.message)}</div>`; }
}
async function deleteDevice(id, name) {
  if (!confirm(`Xóa thiết bị "${name}" cùng toàn bộ lịch sử cổng?`)) return;
  try { await api("/api/devices/" + id, { method: "DELETE" }); selectedDeviceIds.delete(id); await loadSettings(); await refreshOverviewSilent(true); }
  catch (e) { alert(e.message); }
}


/* ==================== SETTINGS: METRICS & FAST POLLER CARD ==================== */
function renderMetricsSettingsCard(ms) {
  if (!ms) return "";
  const st = ms.settings || {}, fs = ms.fast_state || {}, c = ms.counts || {};
  return `<div class="card">
    <div class="section-title">
      <span class="sec-title-l">Lịch sử Metrics &amp; Fast Poller ${infoBtn("Rotate lịch sử 1 năm", "Thu thập mỗi 60s vào metrics.db, tự gộp rollup 5m → 1h → 1d và tự dọn bản ghi quá hạn.")}</span>
      <span style="display:inline-flex;gap:6px;align-items:center;flex-wrap:wrap;">
        <span class="badge ${ms.has_snmpbulkwalk ? 'b-active' : 'b-recent'}">${ms.has_snmpbulkwalk ? 'snmpbulkwalk OK' : 'Fallback snmpwalk'}</span>
        <span class="bc-pill mono">metrics.db: ${esc(formatBytes(ms.total_bytes || 0))}</span>
      </span>
    </div>
    <div class="metrics-stat-grid">
      <div class="ms-box"><div class="ms-lbl">Lượt Fast Poll cuối</div><div class="ms-val" style="font-size:12px;">${esc(fs.last_run_at || "Chưa chạy")}</div><div class="field-hint">${esc(fs.last_summary || "Tự động chạy sau 10s khởi động")}</div></div>
      <div class="ms-box"><div class="ms-lbl">Dòng dữ liệu Raw (60s)</div><div class="ms-val">${((c.device_raw||0)+(c.port_raw||0)).toLocaleString("vi-VN")}</div><div class="field-hint">Thiết bị: ${(c.device_raw||0).toLocaleString("vi-VN")} · Cổng: ${(c.port_raw||0).toLocaleString("vi-VN")}</div></div>
      <div class="ms-box"><div class="ms-lbl">Dòng Rollup (5m/1h/1d)</div><div class="ms-val">${((c.device_rollup||0)+(c.port_rollup||0)).toLocaleString("vi-VN")}</div><div class="field-hint">Thiết bị: ${(c.device_rollup||0).toLocaleString("vi-VN")} · Cổng: ${(c.port_rollup||0).toLocaleString("vi-VN")}</div></div>
      <div class="ms-box"><div class="ms-lbl">Rollup / Dọn gần nhất</div><div class="ms-val" style="font-size:12px;">${esc(fs.last_rollup_at || "Chưa chạy")}</div><div class="field-hint">${esc(fs.last_prune_summary || "Tự chạy mỗi giờ 1 lần")}</div></div>
    </div>
    <div class="form-grid">
      <div class="field"><label>Fast Metrics Poller</label><select id="mEnabled"><option value="1" ${st.metrics_enabled?"selected":""}>Bật (đọc 60s độc lập)</option><option value="0" ${!st.metrics_enabled?"selected":""}>Tạm tắt</option></select></div>
      <div class="field"><label>Chu kỳ lấy mẫu nhanh (giây)</label><input id="mInterval" type="number" min="30" max="900" value="${st.metrics_interval_sec ?? 60}"></div>
      <div class="field"><label>Giữ Raw 60s (ngày)</label><input id="mRawDays" type="number" min="1" max="90" value="${st.metrics_raw_days ?? 7}"></div>
      <div class="field"><label>Giữ Rollup 5 phút (ngày)</label><input id="m5mDays" type="number" min="7" max="365" value="${st.metrics_5m_days ?? 30}"></div>
      <div class="field"><label>Giữ Rollup 1 giờ (ngày)</label><input id="m1hDays" type="number" min="30" max="1095" value="${st.metrics_1h_days ?? 365}"></div>
      <div class="field"><label>Giữ Rollup 1 ngày (ngày)</label><input id="m1dDays" type="number" min="30" max="1825" value="${st.metrics_1d_days ?? 365}"></div>
    </div>
    <div class="apply-bar">
      <button class="btn btn-primary" onclick="saveMetricsSettings()">Lưu cấu hình Metrics</button>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button class="btn" onclick="triggerFastPollNow()">Quét nhanh 1 lượt</button>
        <button class="btn" onclick="runMetricsMaintNow()">Chạy Rollup &amp; Dọn ngay</button>
      </div>
    </div>
    <div id="metricsMsg"></div>
  </div>`;
}
async function saveMetricsSettings() {
  const el = document.getElementById("metricsMsg");
  try {
    const res = await api("/api/metrics/settings", { method: "POST", body: JSON.stringify({
      metrics_enabled: document.getElementById("mEnabled").value === "1",
      metrics_interval_sec: parseInt(document.getElementById("mInterval").value || "60", 10),
      metrics_raw_days: parseInt(document.getElementById("mRawDays").value || "7", 10),
      metrics_5m_days: parseInt(document.getElementById("m5mDays").value || "30", 10),
      metrics_1h_days: parseInt(document.getElementById("m1hDays").value || "365", 10),
      metrics_1d_days: parseInt(document.getElementById("m1dDays").value || "365", 10),
    }) });
    settingsCache.metrics_status = res.metrics_status; renderSettingsView();
    document.getElementById("metricsMsg").innerHTML = `<div class="msg-ok">${esc(res.message)}</div>`;
  } catch (e) { if (el) el.innerHTML = `<div class="msg-err">${esc(e.message)}</div>`; }
}
async function triggerFastPollNow() {
  const el = document.getElementById("metricsMsg");
  try {
    const res = await api("/api/metrics/poll-now", { method: "POST", body: JSON.stringify({}) });
    if (el) el.innerHTML = `<div class="msg-ok">${esc(res.message)} (tự tải lại sau 3s...)</div>`;
    setTimeout(loadSettings, 3200);
  } catch (e) { if (el) el.innerHTML = `<div class="msg-err">${esc(e.message)}</div>`; }
}
async function runMetricsMaintNow() {
  const el = document.getElementById("metricsMsg");
  if (el) el.innerHTML = `<div style="margin-top:8px;color:var(--muted);">Đang chạy rollup &amp; dọn dữ liệu quá hạn...</div>`;
  try {
    const res = await api("/api/metrics/maintenance", { method: "POST", body: JSON.stringify({ force: false }) });
    settingsCache.metrics_status = res.metrics_status; renderSettingsView();
    document.getElementById("metricsMsg").innerHTML = `<div class="msg-ok">${esc(res.message)}</div>`;
  } catch (e) { if (el) el.innerHTML = `<div class="msg-err">${esc(e.message)}</div>`; }
}


