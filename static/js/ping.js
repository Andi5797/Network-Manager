/* Network Manager v3.2 — Active Ping Monitor (Route: /ping) */
let pingState = { data: null, selectedId: null, series: null, range: "24h", groupFilter: "", search: "", timer: null };

function stopPingAutoTimer() {
  if (pingState.timer) { clearInterval(pingState.timer); pingState.timer = null; }
}

async function loadPingTab(silent = false) {
  const mc = document.getElementById("mainContent");
  if (!silent && !pingState.data) {
    mc.innerHTML = `<div class="card">Đang tải Ping Monitor...</div>`;
  }
  try {
    pingState.data = await api("/api/ping/overview");
    const list = pingState.data.targets || [];
    if (pingState.selectedId && !list.some(t => t.id === pingState.selectedId)) pingState.selectedId = null;
    if (!pingState.selectedId && list.length) pingState.selectedId = list[0].id;
    renderPingView();
    if (pingState.selectedId) await loadPingDetailChart(pingState.selectedId, true);
    stopPingAutoTimer();
    pingState.timer = setInterval(() => { if (activeTab === "ping") loadPingTab(true); else stopPingAutoTimer(); }, 30000);
  } catch (e) {
    if (!silent) mc.innerHTML = `<div class="alert-box">Lỗi tải Ping Monitor: ${esc(e.message)}</div>`;
  }
}

async function loadPingDetailChart(targetId, silent = false) {
  pingState.selectedId = targetId;
  const hostEl = document.getElementById("pingDetailBox");
  if (!hostEl) return;
  if (!silent) hostEl.innerHTML = `<div style="padding:20px;text-align:center;color:var(--muted);">Đang tải chuỗi độ trễ...</div>`;
  try {
    const res = await api(`/api/ping/series/${targetId}?range=${encodeURIComponent(pingState.range)}`);
    pingState.series = res;
    renderPingDetailBox();
  } catch (e) {
    hostEl.innerHTML = `<div class="alert-box">${esc(e.message)}</div>`;
  }
}

function setPingRange(rng) {
  pingState.range = rng;
  if (pingState.selectedId) loadPingDetailChart(pingState.selectedId, false);
}

function _pingStatusBadge(st) {
  if (st === "ok") return '<span class="badge b-active">Online</span>';
  if (st === "warn") return '<span class="badge b-recent">Chậm / Loss</span>';
  if (st === "down") return '<span class="badge b-err">Offline</span>';
  return '<span class="badge b-unused">Chờ đo</span>';
}

function _pingProbeBadge(t) {
  if (t.probe_type === "tcp") return `<span class="b-trunk">TCP:${t.port}</span>`;
  if (t.probe_type === "http") {
    const sslTag = (t.ssl_days_left !== null && t.ssl_days_left >= 0)
      ? ` <span class="badge ${t.ssl_days_left <= 7 ? "b-err" : (t.ssl_days_left <= 30 ? "b-recent" : "b-info")}" title="Chứng chỉ SSL còn ${t.ssl_days_left} ngày">SSL ${t.ssl_days_left}d</span>` : "";
    return `<span class="b-tunnel">HTTP</span>${sslTag}`;
  }
  return '<span class="b-access">ICMP</span>';
}

function _renderHeartbeatStrip(t) {
  const hbs = t.heartbeats || [];
  if (!hbs.length) return `<span style="font-size:11px;color:var(--muted);">Đang chờ mẫu...</span>`;
  const wMs = Number(t.warn_ms || 80), wLoss = Number(t.warn_loss_pct || 20);
  const bars = hbs.map(h => {
    const cls = !h.ok ? "down" : (((h.loss !== null && h.loss >= wLoss) || (h.rtt !== null && h.rtt >= wMs)) ? "warn" : "ok");
    const tip = `${fmtFullTime(h.ts)} · ${h.ok ? `RTT ${h.rtt ?? "—"}ms · Jitter ${h.jit ?? 0}ms · Loss ${h.loss ?? 0}%` : "DOWN / Timeout"}`;
    return `<span class="hb-bar ${cls}" title="${esc(tip)}"></span>`;
  }).join("");
  return `<div class="hb-strip">${bars}</div>`;
}

function renderPingView() {
  const d = pingState.data;
  if (!d) return;
  const s = d.summary || {}, ps = d.ping_state || {};
  const q = (pingState.search || "").trim().toLowerCase();
  const gf = pingState.groupFilter || "";
  const list = (d.targets || []).filter(t => {
    if (gf && (t.group_name || "") !== gf) return false;
    if (q && !`${t.name} ${t.host} ${t.group_name} ${t.probe_type}`.toLowerCase().includes(q)) return false;
    return true;
  });

  const grpOpts = `<option value="">Tất cả nhóm (${(d.targets || []).length})</option>` +
    (d.groups || []).map(g => `<option value="${esc(g)}" ${gf === g ? "selected" : ""}>${esc(g)}</option>`).join("");

  const rowsHtml = list.length ? list.map(t => {
    const sel = t.id === pingState.selectedId ? "selected" : "";
    const rttTxt = t.last_rtt_ms !== null && t.last_rtt_ms !== undefined ? `${t.last_rtt_ms} ms` : "—";
    const jitTxt = t.last_jitter_ms !== null && t.last_jitter_ms !== undefined ? `${t.last_jitter_ms} ms` : "—";
    const lossTxt = t.last_loss_pct !== null && t.last_loss_pct !== undefined ? `${t.last_loss_pct}%` : "—";
    const up24 = t.uptime_24h !== null && t.uptime_24h !== undefined ? `${t.uptime_24h}%` : "—";
    const upCol = (t.uptime_24h !== null && t.uptime_24h < 98) ? "color:var(--danger-txt);font-weight:700;" : (t.uptime_24h !== null && t.uptime_24h < 99.5 ? "color:var(--warn-txt);font-weight:700;" : "color:var(--active-txt);font-weight:700;");
    return `<tr class="ping-row ${sel}" onclick="selectPingTarget(${t.id})">
      <td>${_pingStatusBadge(t.last_status)}</td>
      <td>
        <div><b>${esc(t.name)}</b> ${!t.enabled ? '<span class="badge b-unused">Tạm dừng</span>' : ""}</div>
        <div class="mono" style="font-size:11.2px;color:var(--muted);">${esc(t.host)} · ${esc(t.group_name)}</div>
      </td>
      <td>${_pingProbeBadge(t)}</td>
      <td>${_renderHeartbeatStrip(t)}</td>
      <td class="mono" style="${upCol}">${up24}</td>
      <td class="mono"><b>${rttTxt}</b><div style="font-size:10.5px;color:var(--muted);">Jit ${jitTxt} · Loss ${lossTxt}</div></td>
      <td style="white-space:nowrap;" onclick="event.stopPropagation()">
        <button class="btn btn-sm" onclick="triggerPingNow(${t.id})" title="Đo ngay">↻</button>
        <button class="btn btn-sm" onclick="openPingTargetModal(${t.id})">Sửa</button>
        <button class="btn btn-sm btn-danger" onclick="deletePingTargetNow(${t.id},'${esc(t.name)}')">Xóa</button>
      </td>
    </tr>`;
  }).join("") : `<tr><td colspan="7" style="text-align:center;color:var(--muted);padding:20px;">Chưa có đích Ping nào phù hợp. Bấm <b>+ Thêm đích</b> hoặc <b>Nhập từ thiết bị</b>.</td></tr>`;

  document.getElementById("mainContent").innerHTML = `
    <div class="card">
      <div class="stats-tab-bar" style="margin-bottom:10px;">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span style="font-size:15.5px;font-weight:700;">Ping Monitor &amp; Giám sát Độ trễ</span>
          ${infoBtn("Cơ chế đo Ping Monitor", "Hỗ trợ đo chủ động 3 giao thức: <b>ICMP</b> (4 gói đo Min/Avg/Max/Jitter/Loss kiểu SmokePing), <b>TCP Port</b> (đo bắt tay dịch vụ) và <b>HTTP/HTTPS</b> (kiểm tra mã HTTP 200 &amp; tự đếm ngày hết hạn chứng chỉ SSL). Tự động liên kết cảnh báo Telegram.")}
          <span class="bc-pill mono">${esc(ps.last_summary || "Sẵn sàng")}</span>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          <button class="btn btn-sm" onclick="openImportDevicesModal()">+ Nhập từ thiết bị</button>
          <button class="btn btn-primary btn-sm" onclick="openPingTargetModal(null)">+ Thêm đích</button>
          <button class="btn btn-sm" onclick="triggerPingNow(null)">↻ Đo tất cả</button>
        </div>
      </div>

      <div class="metrics-stat-grid" style="margin-bottom:0;">
        <div class="ms-box"><div class="ms-lbl">Tổng đích theo dõi</div><div class="ms-val">${s.enabled || 0} / ${s.total || 0}</div></div>
        <div class="ms-box"><div class="ms-lbl">Online / Tốt</div><div class="ms-val" style="color:var(--active-txt);">${s.ok || 0}</div></div>
        <div class="ms-box"><div class="ms-lbl">Chậm / Mất gói</div><div class="ms-val" style="color:var(--warn-txt);">${s.warn || 0}</div></div>
        <div class="ms-box"><div class="ms-lbl">Offline / Down</div><div class="ms-val" style="color:${(s.down || 0) > 0 ? "var(--danger-txt)" : "var(--text)"};">${s.down || 0}</div></div>
        <div class="ms-box"><div class="ms-lbl">Độ trễ TB hiện tại</div><div class="ms-val">${s.avg_rtt_ms !== null && s.avg_rtt_ms !== undefined ? s.avg_rtt_ms + " ms" : "—"}</div></div>
      </div>
    </div>

    <div class="card" id="pingDetailBox"></div>

    <div class="card">
      <div class="section-title">
        <span>Danh sách đích giám sát (${list.length})</span>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          <select onchange="pingState.groupFilter=this.value;renderPingView()" style="padding:4px 8px;border-radius:6px;font-size:12px;">${grpOpts}</select>
          <input type="text" value="${esc(pingState.search)}" placeholder="Lọc tên, IP, nhóm..." oninput="pingState.search=this.value;renderPingView()" style="padding:4px 9px;border-radius:6px;font-size:12px;min-width:180px;">
        </div>
      </div>
      <div class="tbl-wrap">
        <table>
          <thead><tr><th>Trạng thái</th><th>Đích / Nhóm</th><th>Giao thức</th><th>Heartbeat (36 lượt gần nhất)</th><th>Uptime 24h</th><th>RTT / Jitter / Loss</th><th></th></tr></thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    </div>`;
  renderPingDetailBox();
}

function selectPingTarget(id) {
  pingState.selectedId = id;
  document.querySelectorAll("tr.ping-row").forEach(tr => tr.classList.remove("selected"));
  loadPingDetailChart(id, false);
  renderPingView();
}

function renderPingDetailBox() {
  const box = document.getElementById("pingDetailBox");
  if (!box) return;
  const res = pingState.series;
  if (!res || !res.target) {
    box.innerHTML = `<div class="dash-empty-box">Chọn một đích trong bảng bên dưới để xem biểu đồ Độ trễ (Latency), Jitter &amp; Mất gói.</div>`;
    return;
  }
  const t = res.target, sm = res.summary || {};
  const rngs = ["1h", "6h", "24h", "7d"];
  const rngHtml = `<div class="rng-group">${rngs.map(r => `<button class="rng-btn ${pingState.range === r ? "active" : ""}" onclick="setPingRange('${r}')">${r}</button>`).join("")}</div>`;

  box.innerHTML = `
    <div class="section-title" style="margin-bottom:8px;">
      <span class="sec-title-l">${_pingStatusBadge(t.last_status)} <b>${esc(t.name)}</b> <span class="mono" style="font-size:12px;color:var(--muted);">${esc(t.host)}</span> ${_pingProbeBadge(t)}</span>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
        ${rngHtml}
        <button class="btn btn-sm" onclick="triggerPingNow(${t.id})">↻ Đo ngay</button>
      </div>
    </div>
    <div class="chart-kpi-row">
      <div class="ckpi"><div class="ckpi-lbl">Uptime (${esc(pingState.range)})</div><div class="ckpi-val" style="color:${sm.uptime_pct < 98 ? "var(--danger-txt)" : "var(--active-txt)"};">${sm.uptime_pct ?? 0}%</div><div class="ckpi-sub">${sm.samples || 0} mẫu</div></div>
      <div class="ckpi"><div class="ckpi-lbl">RTT Trung bình</div><div class="ckpi-val" style="color:#73BF69;">${sm.rtt_avg !== null && sm.rtt_avg !== undefined ? sm.rtt_avg + " ms" : "—"}</div><div class="ckpi-sub">Min ${sm.rtt_min ?? "—"} / Max ${sm.rtt_max ?? "—"} ms</div></div>
      <div class="ckpi"><div class="ckpi-lbl">Jitter TB (Độ rung)</div><div class="ckpi-val" style="color:#5794F2;">${sm.jitter_avg !== null && sm.jitter_avg !== undefined ? sm.jitter_avg + " ms" : "—"}</div></div>
      <div class="ckpi"><div class="ckpi-lbl">Packet Loss TB</div><div class="ckpi-val" style="color:${(sm.loss_avg || 0) > 0 ? "var(--warn-txt)" : "var(--text)"};">${sm.loss_avg ?? 0}%</div><div class="ckpi-sub">Ngưỡng: ≥${t.warn_loss_pct}%</div></div>
    </div>
    <div id="pingMainChart" class="chart-svg-wrap"></div>`;

  renderInteractiveChart("pingMainChart", {
    points: res.points || [],
    height: 240,
    statusStrip: true,
    minScale: 20,
    ceiling: t.crit_ms || 0,
    ceilingLabel: `Ngưỡng chậm ${t.crit_ms}ms`,
    fmtY: v => (v >= 100 ? Math.round(v) + " ms" : v.toFixed(1) + " ms"),
    hintText: `${res.source} · ${pingState.range}`,
    series: [
      { key: "rtt_avg", label: "RTT Avg (ms)", color: "#73BF69", width: 2.0 },
      { key: "rtt_max", label: "RTT Max (ms)", color: "#FF9830", width: 1.3, area: false },
      { key: "jitter", label: "Jitter (ms)", color: "#5794F2", width: 1.3, area: false },
    ],
  });
}

async function triggerPingNow(targetId) {
  try {
    await api("/api/ping/run", { method: "POST", body: JSON.stringify(targetId ? { target_id: targetId } : {}) });
    setTimeout(() => loadPingTab(true), 2200);
  } catch (e) { alert(e.message); }
}

function closePingModal() { document.getElementById("pingModal")?.remove(); }

function openPingTargetModal(editId) {
  closePingModal();
  const ed = editId ? (pingState.data?.targets || []).find(t => t.id === editId) : null;
  const pt = ed?.probe_type || "icmp";
  const wrap = document.createElement("div");
  wrap.id = "pingModal"; wrap.className = "modal-backdrop";
  wrap.onclick = e => { if (e.target === wrap) closePingModal(); };
  wrap.innerHTML = `<div class="modal-box" style="width:540px;">
    <div class="ti-hdr">
      <div class="ti-title">${ed ? "Sửa đích Ping Monitor" : "Thêm đích Ping Monitor mới"}</div>
      <button class="ti-close" onclick="closePingModal()">×</button>
    </div>
    <div class="form-grid">
      <div class="field"><label>Tên hiển thị *</label><input id="pmName" value="${esc(ed?.name || "")}" placeholder="vd: Gateway Chi nhánh HCM"></div>
      <div class="field"><label>Nhóm</label><input id="pmGroup" value="${esc(ed?.group_name || "Internet / DNS")}" placeholder="Internet / DNS, VPN, Server..."></div>
      <div class="field">
        <label>Loại kiểm tra</label>
        <select id="pmType" onchange="onPingTypeChange()">
          <option value="icmp" ${pt === "icmp" ? "selected" : ""}>ICMP Ping (Đo RTT + Jitter + Loss)</option>
          <option value="tcp" ${pt === "tcp" ? "selected" : ""}>TCP Port (Kiểm tra cổng dịch vụ)</option>
          <option value="http" ${pt === "http" ? "selected" : ""}>HTTP / HTTPS (+ Kiểm tra hạn SSL)</option>
        </select>
      </div>
      <div class="field" id="pmPortGrp" style="display:${pt === "tcp" ? "block" : "none"};">
        <label>Cổng TCP</label><input id="pmPort" type="number" min="1" max="65535" value="${ed?.port || 443}">
      </div>
      <div class="field" style="grid-column:1/-1;">
        <label>Địa chỉ IP / Hostname / URL *</label>
        <input id="pmHost" value="${esc(ed?.host || "")}" placeholder="${pt === "http" ? "https://portal.company.com" : "1.1.1.1 hoặc 192.168.1.1"}">
      </div>
      <div class="field"><label>Chu kỳ đo (giây)</label><input id="pmInterval" type="number" min="15" max="3600" value="${ed?.interval_sec || 60}"></div>
      <div class="field"><label>Cảnh báo RTT (ms)</label><input id="pmWarnMs" type="number" min="1" max="10000" value="${ed?.warn_ms || 80}"></div>
      <div class="field"><label>Trần RTT chậm (ms)</label><input id="pmCritMs" type="number" min="5" max="20000" value="${ed?.crit_ms || 200}"></div>
      <div class="field"><label>Cảnh báo Loss (%)</label><input id="pmWarnLoss" type="number" min="1" max="100" value="${ed?.warn_loss_pct || 20}"></div>
    </div>
    <div style="margin-top:10px;">
      <label style="display:inline-flex;align-items:center;gap:6px;cursor:pointer;font-size:12.5px;">
        <input id="pmEnabled" type="checkbox" ${!ed || ed.enabled ? "checked" : ""}> Bật tự động đo định kỳ
      </label>
    </div>
    <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:14px;">
      <button class="btn" onclick="closePingModal()">Hủy</button>
      <button class="btn btn-primary" onclick="submitPingTarget(${editId || "null"})">${ed ? "Cập nhật" : "Thêm & Đo ngay"}</button>
    </div>
  </div>`;
  document.body.appendChild(wrap);
}

function onPingTypeChange() {
  const tp = document.getElementById("pmType")?.value || "icmp";
  const pg = document.getElementById("pmPortGrp");
  if (pg) pg.style.display = tp === "tcp" ? "block" : "none";
  const h = document.getElementById("pmHost");
  if (h) h.placeholder = tp === "http" ? "https://portal.company.com" : "1.1.1.1 hoặc 192.168.1.1";
}

async function submitPingTarget(editId) {
  const payload = {
    name: document.getElementById("pmName")?.value.trim(),
    group_name: document.getElementById("pmGroup")?.value.trim(),
    probe_type: document.getElementById("pmType")?.value || "icmp",
    port: parseInt(document.getElementById("pmPort")?.value || "0", 10),
    host: document.getElementById("pmHost")?.value.trim(),
    interval_sec: parseInt(document.getElementById("pmInterval")?.value || "60", 10),
    warn_ms: parseFloat(document.getElementById("pmWarnMs")?.value || "80"),
    crit_ms: parseFloat(document.getElementById("pmCritMs")?.value || "200"),
    warn_loss_pct: parseFloat(document.getElementById("pmWarnLoss")?.value || "20"),
    enabled: !!document.getElementById("pmEnabled")?.checked,
  };
  try {
    const r = await api(editId ? `/api/ping/targets/${editId}` : "/api/ping/targets", { method: editId ? "PUT" : "POST", body: JSON.stringify(payload) });
    closePingModal();
    if (r.id) pingState.selectedId = r.id;
    await loadPingTab(true);
    setTimeout(() => loadPingTab(true), 2200);
  } catch (e) { alert(e.message); }
}

async function deletePingTargetNow(id, name) {
  if (!confirm(`Xóa đích "${name}" và toàn bộ lịch sử Ping của nó?`)) return;
  try {
    await api(`/api/ping/targets/${id}`, { method: "DELETE" });
    if (pingState.selectedId === id) pingState.selectedId = null;
    await loadPingTab(true);
  } catch (e) { alert(e.message); }
}

function openImportDevicesModal() {
  closePingModal();
  const devs = pingState.data?.monitored_devices || [];
  const exist = new Set((pingState.data?.targets || []).filter(t => t.probe_type === "icmp").map(t => t.host));
  const avail = devs.filter(d => !exist.has(d.ip));
  const wrap = document.createElement("div");
  wrap.id = "pingModal"; wrap.className = "modal-backdrop";
  wrap.onclick = e => { if (e.target === wrap) closePingModal(); };
  wrap.innerHTML = `<div class="modal-box" style="width:520px;">
    <div class="ti-hdr">
      <div class="ti-title">Nhập nhanh thiết bị vào Ping Monitor</div>
      <button class="ti-close" onclick="closePingModal()">×</button>
    </div>
    ${avail.length ? `
      <div style="max-height:52vh;overflow-y:auto;display:flex;flex-direction:column;gap:5px;margin-bottom:12px;">
        ${avail.map(d => `<label class="dash-chk-lbl" style="justify-content:space-between;">
          <span style="display:inline-flex;align-items:center;gap:7px;"><input type="checkbox" name="pmImpDev" value="${d.id}" checked><b>${esc(d.hostname)}</b> <span class="mono" style="color:var(--muted);">${esc(d.ip)}</span></span>
          <span class="bc-pill">${esc(d.role)} · ${esc(d.location || "—")}</span>
        </label>`).join("")}
      </div>
      <div style="display:flex;justify-content:flex-end;gap:8px;">
        <button class="btn" onclick="closePingModal()">Hủy</button>
        <button class="btn btn-primary" onclick="submitImportDevicesPing()">Nhập các thiết bị đã chọn</button>
      </div>` : `<div class="dash-empty-box">Tất cả thiết bị đang giám sát đều đã có trong Ping Monitor.</div>
      <div style="display:flex;justify-content:flex-end;"><button class="btn btn-sm" onclick="closePingModal()">Đóng</button></div>`}
  </div>`;
  document.body.appendChild(wrap);
}

async function submitImportDevicesPing() {
  const ids = [...document.querySelectorAll('input[name="pmImpDev"]:checked')].map(el => parseInt(el.value, 10));
  if (!ids.length) { alert("Vui lòng chọn ít nhất 1 thiết bị."); return; }
  try {
    await api("/api/ping/import-devices", { method: "POST", body: JSON.stringify({ device_ids: ids }) });
    closePingModal();
    await loadPingTab(true);
    setTimeout(() => loadPingTab(true), 2500);
  } catch (e) { alert(e.message); }
}
