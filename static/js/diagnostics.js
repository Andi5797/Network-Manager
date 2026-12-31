/* Network Manager v3.1 — Diagnostics Module (Route: /diagnostics) */
/* ==================== TAB: CHẨN ĐOÁN L1/L2 & CÔNG SUẤT QUANG ==================== */
async function loadDiagnosticsTab() {
  const mc = document.getElementById("mainContent");
  mc.innerHTML = `<div class="card" style="text-align:center;color:var(--muted);padding:30px;">Đang tổng hợp chẩn đoán lỗi gói tin &amp; công suất quang (DOM)...</div>`;
  try {
    diagState.data = await api("/api/diagnostics");
    renderDiagnosticsView();
  } catch (e) {
    mc.innerHTML = `<div class="alert-box">Lỗi tải tab Chẩn đoán: ${esc(e.message)}</div>`;
  }
}
function renderDiagnosticsView() {
  const d = diagState.data; if (!d) return;
  const sm = d.summary || {};
  const q = (diagState.search || "").trim().toLowerCase();

  const optRows = (d.optical || []).filter(o => !q || `${o.hostname} ${o.port_name} ${o.description} ${o.dom?.model||""} ${o.dom?.summary||""}`.toLowerCase().includes(q));
  const optHtml = optRows.length ? `<table><thead><tr>
    <th>Thiết bị → Cổng</th><th>Module / Bước sóng</th><th>Tx (dBm)</th><th>Rx (dBm)</th><th>Temp</th><th>Bias</th><th>Volt</th><th>Đánh giá &amp; Gợi ý</th>
  </tr></thead><tbody>${optRows.map(o => {
    const dm = o.dom || {}, th = dm.thresholds || {};
    const rxCls = _domValCls(dm.rx_dbm, th.rx_lo_warn ?? -13, th.rx_lo_alarm ?? -17, th.rx_hi_warn ?? -0.5, th.rx_hi_alarm ?? 0.5);
    const txCls = _domValCls(dm.tx_dbm, th.tx_lo_warn ?? -8.5, th.tx_lo_alarm ?? -10.5, th.tx_hi_warn ?? 1.0, th.tx_hi_alarm ?? 2.0);
    const tpCls = _domValCls(dm.temp_c, null, null, th.temp_hi_warn ?? 58, th.temp_hi_alarm ?? 70);
    const modTxt = [dm.model || dm.source, dm.wavelength_nm ? dm.wavelength_nm + "nm" : "", dm.distance_m ? (dm.distance_m/1000) + "km" : ""].filter(Boolean).join(" · ");
    const sug = (dm.issues && dm.issues.length) ? `<div class="diag-sug">${esc(dm.issues[0].suggestion)}</div>` : "";
    return `<tr style="cursor:pointer;" onclick="jumpToDiagPort(${o.device_id},'${o.role}',${o.if_index})">
      <td><b>${esc(o.hostname)}</b> → <span class="mono" style="color:var(--accent);font-weight:700;">${esc(o.port_name)}</span>${o.description?`<div style="font-size:11px;color:var(--muted);">${esc(o.description)}</div>`:""}</td>
      <td class="mono" style="font-size:11.5px;">${esc(modTxt || "—")}</td>
      <td class="mono ${txCls}" style="font-weight:700;">${dm.tx_dbm!==null&&dm.tx_dbm!==undefined?dm.tx_dbm.toFixed(2):"—"}</td>
      <td class="mono ${rxCls}" style="font-weight:700;">${dm.rx_dbm!==null&&dm.rx_dbm!==undefined?dm.rx_dbm.toFixed(2):"—"}</td>
      <td class="mono ${tpCls}">${dm.temp_c!==null&&dm.temp_c!==undefined?dm.temp_c.toFixed(1)+"°C":"—"}</td>
      <td class="mono">${dm.bias_ma!==null&&dm.bias_ma!==undefined?dm.bias_ma.toFixed(1)+"mA":"—"}</td>
      <td class="mono">${dm.voltage_v!==null&&dm.voltage_v!==undefined?dm.voltage_v.toFixed(2)+"V":"—"}</td>
      <td>${diagBadgeHtml(dm.status)} <span style="font-size:12px;">${esc(dm.summary || "")}</span>${sug}</td>
    </tr>`;
  }).join("")}</tbody></table>` : `<div style="padding:18px;text-align:center;color:var(--muted);">Chưa có dữ liệu Optical DOM. Bấm <b>Quét ngay</b> trên thanh đầu trang để đọc module quang từ PLANET / Cisco C1300 / Cisco IOS.</div>`;

  const errRows = (d.errors || []).filter(e => {
    if (diagState.onlyIssues && e.diag_level === "ok") return false;
    if (q && !`${e.hostname} ${e.port_name} ${e.description} ${e.diag_summary}`.toLowerCase().includes(q)) return false;
    return true;
  });
  const errHtml = errRows.length ? `<table><thead><tr>
    <th>Thiết bị → Cổng</th><th>Tốc độ / Duplex</th><th>In / Out Err</th><th>FCS / CRC</th><th>In / Out Disc</th><th>Tốc độ tăng</th><th>Phân tích &amp; Gợi ý kiểm tra</th>
  </tr></thead><tbody>${errRows.map(e => {
    const rt = [
      e.fcs_rate > 0 ? `FCS +${e.fcs_rate}/p` : "",
      e.err_in_rate > 0 ? `In +${e.err_in_rate}/p${e.err_in_pct > 0 ? ` (${e.err_in_pct}%)` : ""}` : "",
      e.err_out_rate > 0 ? `Out +${e.err_out_rate}/p${e.err_out_pct > 0 ? ` (${e.err_out_pct}%)` : ""}` : "",
      e.disc_out_rate > 0 ? `OutD +${e.disc_out_rate}/p${e.disc_out_pct > 0 ? ` (${e.disc_out_pct}%)` : ""}` : "",
      e.disc_in_rate > 0 ? `InD +${e.disc_in_rate}/p${e.disc_in_pct > 0 ? ` (${e.disc_in_pct}%)` : ""}` : "",
    ].filter(Boolean).join(" · ");
    const sug = (e.diag_items && e.diag_items.length) ? `<div class="diag-sug">&#128295; ${esc(e.diag_items[0].suggestion)}</div>` : "";
    return `<tr style="cursor:pointer;" onclick="jumpToDiagPort(${e.device_id},'${e.role}',${e.if_index})">
      <td><b>${esc(e.hostname)}</b> → <span class="mono" style="color:var(--accent);font-weight:700;">${esc(e.port_name)}</span>${e.description?`<div style="font-size:11px;color:var(--muted);">${esc(e.description)}</div>`:""}</td>
      <td class="mono">${esc(speedLabel(e.speed_mbps, e.oper_status))}${e.duplex?` · <span class="${e.duplex==='Half'?'warn-num':''}">${esc(e.duplex)}</span>`:""}</td>
      <td class="mono">${e.in_errors.toLocaleString("vi-VN")} / ${e.out_errors.toLocaleString("vi-VN")}</td>
      <td class="mono ${e.fcs_errors>0?'warn-num':''}">${e.fcs_errors.toLocaleString("vi-VN")}</td>
      <td class="mono">${e.in_discards.toLocaleString("vi-VN")} / ${e.out_discards.toLocaleString("vi-VN")}</td>
      <td class="mono" style="color:${rt?'#b91c1c':'var(--muted)'};font-weight:${rt?'700':'400'};">${esc(rt || "Đứng yên")}</td>
      <td>${diagBadgeHtml(e.diag_level)} <b>${esc(e.diag_summary || "Bộ đếm cũ đứng yên")}</b>${sug}</td>
    </tr>`;
  }).join("")}</tbody></table>` : `<div style="padding:18px;text-align:center;color:var(--muted);">${diagState.onlyIssues ? "Không có cổng nào đang phát sinh cảnh báo lỗi L1/L2. Bỏ tích 'Chỉ hiện cổng có cảnh báo' để xem cả các bộ đếm lỗi cũ." : "Chưa có cổng nào ghi nhận lỗi gói tin."}</div>`;

  document.getElementById("mainContent").innerHTML = `
    <div class="card">
      <div class="stats-tab-bar" style="margin-bottom:10px;">
        <div style="display:flex;align-items:center;gap:8px;"><span style="font-size:15.5px;font-weight:700;">Chẩn đoán L1/L2 &amp; Công suất quang</span>${infoBtn("Chẩn đoán L1/L2 & Optical DOM", `Tự động phân tích FCS/CRC, Discards, Half-Duplex, tụt 1G→100M và ngưỡng quang SFP+. Cập nhật: <span class="mono">${esc(d.updated_at)}</span>`)}</div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <input type="text" value="${esc(diagState.search)}" placeholder="Tìm thiết bị, cổng, lỗi..." oninput="diagState.search=this.value;renderDiagnosticsView()" style="padding:5px 9px;border:1px solid #cbd5e1;border-radius:6px;font-size:12.5px;min-width:210px;">
          <button class="btn btn-sm" onclick="loadDiagnosticsTab()">↻ Tải lại</button>
          <button class="btn btn-primary btn-sm" onclick="triggerPoll(null)">Quét SNMP ngay</button>
        </div>
      </div>
      <div class="chart-kpi-row" style="margin-bottom:0;">
        <div class="ckpi"><div class="ckpi-lbl">Cổng lỗi nghiêm trọng</div><div class="ckpi-val" style="color:${sm.diag_crit>0?'#dc2626':'#16a34a'};">${sm.diag_crit || 0}</div></div>
        <div class="ckpi"><div class="ckpi-lbl">Cổng cảnh báo L1/L2</div><div class="ckpi-val" style="color:${sm.diag_warn>0?'#d97706':'#16a34a'};">${sm.diag_warn || 0}</div></div>
        <div class="ckpi"><div class="ckpi-lbl">Cổng tụt tốc độ 100M</div><div class="ckpi-val" style="color:${sm.speed_drop>0?'#d97706':'#0f172a'};">${sm.speed_drop || 0}</div></div>
        <div class="ckpi"><div class="ckpi-lbl">Module quang DOM</div><div class="ckpi-val">${sm.optical_total || 0}</div><div class="ckpi-sub">Cảnh báo: ${(sm.optical_warn||0)+(sm.optical_crit||0)}</div></div>
        <div class="ckpi"><div class="ckpi-lbl">Cổng có bộ đếm lỗi cũ</div><div class="ckpi-val">${sm.ports_with_counters || 0}</div></div>
      </div>
    </div>
    <div class="card">
      <div class="section-title"><span class="sec-title-l">Giám sát Công suất quang SFP / SFP+ (${optRows.length}) ${infoBtn("Ngưỡng chuẩn Optical DOM", "Rx: -3 đến -12 dBm · Tx: -1 đến -8 dBm · Nhiệt độ &lt; 58°C (ưu tiên ngưỡng EEPROM từng module).")}</span></div>
      <div class="tbl-wrap">${optHtml}</div>
    </div>
    <div class="card">
      <div class="section-title">
        <span>&#9888; Phân tích Lỗi gói tin &amp; Tầng vật lý (${errRows.length})</span>
        <label style="display:inline-flex;align-items:center;gap:6px;font-size:12.2px;font-weight:500;cursor:pointer;"><input type="checkbox" ${diagState.onlyIssues?"checked":""} onchange="diagState.onlyIssues=this.checked;renderDiagnosticsView()">Chỉ hiện cổng có cảnh báo</label>
      </div>
      <div class="tbl-wrap">${errHtml}</div>
    </div>`;
}

