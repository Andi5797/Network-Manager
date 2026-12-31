/* Network Manager v3.1 — UniFi Wi-Fi AP Module (Route: /devices/ap/:id) */
/* ==================== UNIFI WI-FI AP VIEW (v2.15) ==================== */
async function loadAp(apId, preserveSelection = true) {
  try {
    currentApData = await api("/api/aps/" + apId);
    const ports = currentApData.ports || [];
    if (!preserveSelection) {
      const first = ports.find(p => p.is_physical) || ports[0];
      selectedIfIndex = first ? first.if_index : null;
    }
    renderApView();
    refreshSparklinesAsync("ap");
  } catch (e) {
    document.getElementById("mainContent").innerHTML = `<div class="alert-box">Không tải được thông tin Wi-Fi AP: ${esc(e.message)}</div>`;
  }
}

function renderApView() {
  if (!currentApData) return;
  const ap = currentApData.ap, info = currentApData.ap_info || {}, ports = currentApData.ports || [], upSw = currentApData.uplink_switch;
  const radios = info.radios || [], vaps = info.vaps || [], loadAvg = info.load_avg || [];
  const totCl = info.total_clients ?? Math.max(0, ap.clients_count || 0);
  const c24 = info.clients_24 || 0, c5 = info.clients_5 || 0, c6 = info.clients_6 || 0;
  const maxCu = info.max_cu_pct || 0;
  const sp = sparklineCache[String(ap.id)] || {};

  const hasCpu = ap.cpu_pct !== undefined && ap.cpu_pct >= 0;
  const hasMem = ap.mem_pct !== undefined && ap.mem_pct >= 0 && ap.mem_total_bytes > 0;
  const eth0 = ports.find(p => /^eth0$/i.test(p.name)) || ports.find(p => p.is_physical);
  const ethSpd = eth0 ? speedLabel(eth0.speed_mbps, eth0.oper_status) : "—";
  const ethSpdWarn = eth0 && eth0.oper_status === 1 && eth0.speed_mbps === 100;

  const cpuCardHtml = hasCpu
    ? `<div class="hp-card" style="cursor:pointer;" onclick="openDeviceMetricsModal(${ap.id},'cpu')" title="Xem lịch sử CPU"><div class="hp-top"><span class="hp-lbl">CPU</span><span class="hp-val">${ap.cpu_pct}%</span></div><div class="hp-bar"><div class="hp-fill ${pctLevel(ap.cpu_pct)}" style="width:${Math.min(100,ap.cpu_pct)}%"></div></div><div class="hp-sub">${loadAvg.length?`Load: ${loadAvg.join(" / ")}`:"Tức thời"}</div><div class="spark-slot" data-spark-dev="${ap.id}" data-spark-key="cpu" data-spark-col="#2563eb" data-spark-title="Lịch sử CPU">${renderSparklineHtml(sp.cpu, "#2563eb", ap.id, "cpu", "Lịch sử CPU")}</div></div>`
    : `<div class="hp-card"><div class="hp-top"><span class="hp-lbl">Load Avg (1m/5m/15m)</span><span class="hp-val" style="font-size:14.5px;">${loadAvg.length?esc(loadAvg[0]):"—"}</span></div><div class="hp-sub" style="margin-top:6px;">${loadAvg.length?`1m: <b>${loadAvg[0]}</b> · 5m: <b>${loadAvg[1]??"—"}</b> · 15m: <b>${loadAvg[2]??"—"}</b>`:"Firmware không cung cấp CPU% OID"}</div></div>`;

  const uplinkBar = upSw
    ? `<div class="ap-uplink-bar">
        <div>&#128279; <b>Cắm tại Switch:</b> <b>${esc(upSw.hostname)}</b> (${esc(upSw.location || "—")}) → <span class="mono" style="font-weight:700;">${esc(upSw.port_name)}</span> · ${esc(speedLabel(upSw.speed_mbps, upSw.oper_status))}${upSw.poe_status?` · PoE: <b>${esc(upSw.poe_status)}</b>`:""}${upSw.vlan?` · ${esc(upSw.vlan)}`:""} <span style="font-size:11px;color:var(--muted);">(${esc(upSw.via)})</span></div>
        <button class="btn btn-sm btn-primary" onclick="jumpToDiagPort(${upSw.device_id},'switch',${upSw.if_index})">Mở cổng Switch →</button>
      </div>` : "";

  const errChip = (ap.last_poll_status === "error" && ap.last_poll_error)
    ? statusChipInfo("Lỗi SNMP", "Lỗi quét SNMP — UniFi AP", `<div><b>Thời điểm:</b> <span class="mono">${esc(ap.last_poll_at)}</span></div><div style="margin-top:4px;"><b>Chi tiết:</b> ${esc(ap.last_poll_error)}</div><div style="margin-top:6px;color:var(--muted);">Kiểm tra SNMP trên UniFi Controller (Settings → System → Advanced → SNMP).</div>`, "err") : "";
  const isoChip = info.isolated ? statusChipInfo("Isolated", "Cảnh báo AP bị Isolated", "AP mất kết nối về gateway/controller và đang tự cô lập phát sóng.", "err") : "";

  const radioHtml = radios.length ? `<div class="ap-radio-grid">${radios.map(r => {
    const cuCol = r.cu_total >= 65 ? "crit" : (r.cu_total >= 40 ? "warn" : "ok");
    const cuTxt = r.cu_total >= 65 ? '<span class="badge b-err">Kênh nghẽn / Nhiễu cao</span>' : (r.cu_total >= 40 ? '<span class="badge b-recent">Kênh khá đông</span>' : '<span class="badge b-active">Thông thoáng</span>');
    return `<div class="ap-radio-card">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;">
        <div><b>${esc(r.band)}</b> <span class="mono" style="font-size:11.5px;color:var(--muted);">(${esc(r.name)})</span></div>
        ${cuTxt}
      </div>
      <div class="detail-grid" style="grid-template-columns:repeat(3,1fr);gap:6px;margin-bottom:8px;">
        <div class="ti-cell"><div class="ti-lbl">Kênh</div><div class="ti-val">Ch ${r.channel || "—"}</div></div>
        <div class="ti-cell"><div class="ti-lbl">Tx Power</div><div class="ti-val">${r.tx_power ? r.tx_power + " dBm" : "—"}</div></div>
        <div class="ti-cell"><div class="ti-lbl">Tải kênh</div><div class="ti-val">${r.cu_total}%</div></div>
      </div>
      <div class="hp-bar" style="margin-top:0;"><div class="hp-fill ${cuCol}" style="width:${Math.min(100, r.cu_total)}%"></div></div>
      <div class="hp-sub" style="margin-top:5px;">Self Tx: <b>${r.cu_self_tx}%</b> · Self Rx: <b>${r.cu_self_rx}%</b> · Nhiễu ngoài (Other BSS): <b>${r.cu_other_bss}%</b></div>
    </div>`;
  }).join("")}</div>` : `<div style="color:var(--muted);font-size:12.5px;padding:8px 0;">Chưa đọc được bảng Radio (unifiRadioTable) — kiểm tra lại firmware hoặc bật SNMPv2c/v3 trên UniFi Controller rồi bấm <b>Quét con này</b>.</div>`;

  function renderVapBandBlock(bandTitle, bandCls, list) {
    if (!list.length) return "";
    const bClients = list.reduce((s, x) => s + (x.clients || 0), 0);
    const chSet = [...new Set(list.map(x => x.channel).filter(Boolean))];
    const chTxt = chSet.length ? ("Ch " + chSet.join(", ")) : "—";
    const rows = list.map(v => {
      const isElem = /^element-[0-9a-f]{8,}$/i.test(String(v.essid || "").trim());
      const usgClean = (v.usage && v.usage !== "user" && !/^\d+$/.test(String(v.usage).trim())) ? v.usage : "";
      const hasRet = v.tx_retry_pct !== null && v.tx_retry_pct !== undefined && !info.tx_retries_bogus;
      const retCls = hasRet ? (v.tx_retry_pct >= 25 ? "color:var(--danger-txt);font-weight:700;" : (v.tx_retry_pct >= 15 ? "color:var(--warn-txt);font-weight:700;" : "")) : "color:var(--muted);";
      const retCell = hasRet
        ? `${v.tx_retry_pct}% <span style="color:var(--muted);font-weight:400;">(${(v.tx_retry_delta !== undefined ? ("+" + v.tx_retry_delta.toLocaleString("vi-VN")) : (v.tx_retries||0).toLocaleString("vi-VN"))})</span>`
        : `<span title="${info.tx_retries_bogus ? 'Firmware dòng AP này (MediaTek) trả lỗi bộ nhớ ở OID unifiVapTxRetries (.20) — xem trên UniFi Controller' : 'Chưa có lưu lượng gửi'}">—</span>`;
      return `<tr>
        <td><b>${esc(v.essid || "(Ẩn / Mesh)")}</b>${isElem ? ' <span class="bc-pill" title="SSID ẩn hệ thống do UniFi tự tạo (New WiFi Device Auto-Link / Element Adoption)">Hệ thống UniFi</span>' : ""}${usgClean ? ` <span class="bc-pill">${esc(usgClean)}</span>` : ""}</td>
        <td class="mono" style="font-size:11.5px;">${esc(v.bssid || "—")}</td>
        <td class="mono">${esc(v.name)}</td>
        <td class="mono" style="font-size:12px;">${v.channel ? "Ch " + v.channel : "—"}</td>
        <td class="mono"><span class="badge ${v.clients>0?'b-active':'b-unused'}">${v.clients}</span></td>
        <td class="mono" style="font-size:11.5px;">↓ ${esc(formatBytes(v.rx_bytes))} / ↑ ${esc(formatBytes(v.tx_bytes))}</td>
        <td class="mono" style="font-size:11.5px;${retCls}">${retCell}</td>
        <td class="mono" style="font-size:11.5px;">Err ${v.rx_errors}/${v.tx_errors} · Drop ${v.rx_dropped}/${v.tx_dropped}</td>
        <td class="mono">${v.ccq_pct ? v.ccq_pct + "%" : "—"}</td>
      </tr>`;
    }).join("");
    return `<div class="ap-band-block">
      <div class="ap-band-hdr">
        <div class="ap-band-title"><span class="${bandCls}">${esc(bandTitle)}</span><span>Băng tần ${esc(bandTitle)} (${list.length} VAP)</span></div>
        <div style="font-size:12px;color:var(--muted);display:flex;gap:10px;align-items:center;">
          <span>Kênh: <b class="mono" style="color:var(--text);">${esc(chTxt)}</b></span>
          <span>Clients: <span class="badge ${bClients>0?'b-active':'b-unused'}">${bClients}</span></span>
        </div>
      </div>
      <div class="tbl-wrap"><table><thead><tr>
        <th>SSID (ESSID)</th><th>BSSID</th><th>Interface</th><th>Kênh</th><th>Clients</th><th>Tổng lưu lượng</th><th>Tx Retries</th><th>Lỗi / Drop</th><th>CCQ</th>
      </tr></thead><tbody>${rows}</tbody></table></div>
    </div>`;
  }
  const vaps5 = vaps.filter(v => v.band === "5 GHz");
  const vaps24 = vaps.filter(v => v.band === "2.4 GHz");
  const vaps6 = vaps.filter(v => v.band === "6 GHz");
  const vapsOther = vaps.filter(v => !["5 GHz", "2.4 GHz", "6 GHz"].includes(v.band));
  const vapSectionsHtml = vaps.length
    ? (renderVapBandBlock("5 GHz", "b-wifi-5g", vaps5)
      + renderVapBandBlock("2.4 GHz", "b-wifi-24g", vaps24)
      + renderVapBandBlock("6 GHz", "b-wifi-6g", vaps6)
      + renderVapBandBlock("Khác", "b-media", vapsOther))
    : `<div style="text-align:center;color:var(--muted);padding:14px;">Chưa có dữ liệu SSID / VAP từ UBNT-UniFi-MIB.</div>`;

  const selPort = ports.find(p => p.if_index === selectedIfIndex) || eth0;
  const portRows = ports.length ? ports.map(p => `<tr id="row-${p.if_index}" class="port-row-tr ${p.if_index===selPort?.if_index?'selected':''}" onclick="selectedIfIndex=${p.if_index};renderApView()">
    <td class="mono"><b>${esc(p.name)}</b></td>
    <td>${mediaBadgeHtml(p)}</td>
    <td><span class="badge b-${p.state}">${stateLabel(p.state)}</span></td>
    <td class="mono ${p.is_physical && p.oper_status===1 && p.speed_mbps===100?'warn-num':''}">${esc(speedLabel(p.speed_mbps, p.oper_status))}${p.duplex?' · '+esc(p.duplex):""}</td>
    <td>${esc(p.description || "—")}</td>
    <td class="mono" style="font-size:11.5px;">${p.oper_status===1?`↓ ${formatBps(p.in_bps)} / ↑ ${formatBps(p.out_bps)}`:"—"}</td>
    <td class="mono" style="font-size:11.5px;">↓ ${esc(formatBytes(p.in_octets))} / ↑ ${esc(formatBytes(p.out_octets))}</td>
    <td><button class="btn btn-sm" onclick="event.stopPropagation();openPortMetricsModal(${ap.id},${p.if_index})">&#128200; Biểu đồ</button></td>
  </tr>`).join("") : `<tr><td colspan="8" style="text-align:center;color:var(--muted);padding:14px;">Chưa có dữ liệu Interface.</td></tr>`;

  document.getElementById("mainContent").innerHTML = `
    <div class="card">
      <div class="sw-header">
        <div>
          <div style="font-size:17px;font-weight:700;">${esc(ap.hostname)} <span class="mono" style="font-weight:500;color:var(--muted);font-size:13px;">${esc(ap.ip)}</span> <span class="b-ap" style="margin-left:4px;">Wi-Fi AP (UniFi)</span>${info.uplink==="wireless"?' <span class="badge b-recent">Mesh Uplink</span>':""}</div>
          <div class="sw-meta">
            <span><b>Model:</b> ${esc(ap.model || info.model_raw || "—")}</span>
            <span><b>Vị trí:</b> ${esc(ap.location || "—")}</span>
            <span><b>Firmware:</b> <span class="mono">${esc(info.version || ap.firmware || "—")}</span></span>
            <span><b>Uplink:</b> ${info.uplink==="wireless"?"Wireless (Mesh)":"Wired (Ethernet)"}</span>
            <span><b>Uptime:</b> ${esc(ap.sys_uptime || "—")}</span>
            <span><b>Quét cuối:</b> ${esc(ap.last_poll_at || "Chưa quét")}</span>
          </div>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-sm" onclick="openDeviceMetricsModal(${ap.id},'sess')">&#128200; Lịch sử Clients</button>
          <button class="btn btn-sm" onclick="triggerPoll(${ap.id})">Quét con này</button>
        </div>
      </div>
      <div class="health-grid">
        <div class="hp-card" style="cursor:pointer;" onclick="openDeviceMetricsModal(${ap.id},'sess')" title="Bấm xem biểu đồ số Client theo thời gian">
          <div class="hp-top"><span class="hp-lbl">Clients đang kết nối</span><span class="hp-val" style="color:var(--active-txt);">${totCl}</span></div>
          <div class="hp-sub">2.4G: <b>${c24}</b> · 5G: <b>${c5}</b>${c6?` · 6G: <b>${c6}</b>`:""}</div>
          <div class="spark-slot" data-spark-dev="${ap.id}" data-spark-key="sess" data-spark-col="#059669" data-spark-title="Lịch sử số Clients">${renderSparklineHtml(sp.sess, "#059669", ap.id, "sess", "Lịch sử số Clients")}</div>
        </div>
        ${cpuCardHtml}
        <div class="hp-card" style="cursor:pointer;" onclick="openDeviceMetricsModal(${ap.id},'mem')" title="Bấm xem biểu đồ lịch sử RAM">
          <div class="hp-top"><span class="hp-lbl">RAM</span><span class="hp-val">${hasMem?(ap.mem_pct+"%"):"—"}</span></div>
          <div class="hp-bar"><div class="hp-fill ${hasMem?pctLevel(ap.mem_pct):"ok"}" style="width:${hasMem?Math.min(100,ap.mem_pct):0}%"></div></div>
          <div class="hp-sub">${hasMem?`${formatBytes(ap.mem_used_bytes)} / ${formatBytes(ap.mem_total_bytes)}`:"Chưa hỗ trợ OID"}</div>
          <div class="spark-slot" data-spark-dev="${ap.id}" data-spark-key="mem" data-spark-col="#16a34a" data-spark-title="Lịch sử RAM">${renderSparklineHtml(sp.mem, "#16a34a", ap.id, "mem", "Lịch sử RAM")}</div>
        </div>
        <div class="hp-card" ${eth0?`style="cursor:pointer;" onclick="openPortMetricsModal(${ap.id},${eth0.if_index})"` : ""}>
          <div class="hp-top"><span class="hp-lbl">Uplink Ethernet (${esc(eth0?.name||"eth0")})</span><span class="hp-val ${ethSpdWarn?'warn-num':''}">${esc(ethSpd)}</span></div>
          <div class="hp-sub" style="margin-top:6px;">${eth0 && eth0.oper_status===1 ? `↓ ${formatBps(eth0.in_bps)} / ↑ ${formatBps(eth0.out_bps)}` : "—"}</div>
          ${ethSpdWarn?'<div style="font-size:11px;color:var(--warn-txt);font-weight:600;margin-top:3px;">⚠ Đang chạy 100M — kiểm tra dây cáp!</div>':""}
        </div>
        <div class="hp-card">
          <div class="hp-top"><span class="hp-lbl">Tải kênh RF (Max CU)</span><span class="hp-val">${radios.length?(maxCu+"%"):"—"}</span></div>
          <div class="hp-bar"><div class="hp-fill ${maxCu>=65?'crit':(maxCu>=40?'warn':'ok')}" style="width:${Math.min(100,maxCu)}%"></div></div>
          <div class="hp-sub">${radios.length?radios.map(r=>`${r.band}: ${r.cu_total}%`).join(" · "):"Chưa có dữ liệu Radio"}</div>
        </div>
      </div>
      ${uplinkBar}
    </div>
    <div class="card">
      <div class="section-title"><span class="sec-title-l">Trạng thái sóng Radio &amp; Nhiễu kênh (RF Health) ${infoBtn("Ngưỡng tải kênh CU%", "<ul><li><b>&lt; 40%</b>: Kênh thoáng, tốt</li><li><b>40 – 65%</b>: Đông thiết bị</li><li><b>&ge; 65%</b>: Nghẽn / nhiễu đồng kênh</li></ul>")}</span></div>
      ${radioHtml}
    </div>
    <div class="card">
      <div class="section-title"><span>&#128246; Danh sách SSID / VAP đang phát (${vaps.length})</span><span style="font-size:11.5px;color:var(--muted);font-weight:400;">Tổng ${(info.ssids||[]).length} SSID · 5 GHz: <b>${c5}</b> · 2.4 GHz: <b>${c24}</b>${c6?` · 6 GHz: <b>${c6}</b>`:""} · Tổng <b>${totCl}</b> clients</span></div>
      ${vapSectionsHtml}
      
    </div>
    <div class="card">
      <div class="section-title"><span>Giao diện mạng (Ethernet &amp; Wireless) (${ports.length})</span></div>
      <div class="tbl-wrap"><table><thead><tr>
        <th>Interface</th><th>Loại</th><th>Trạng thái</th><th>Tốc độ</th><th>Mô tả</th><th>Lưu lượng (In/Out)</th><th>Tổng Bytes</th><th></th>
      </tr></thead><tbody>${portRows}</tbody></table></div>
      ${selPort ? renderPortDiagAndDomHtml(selPort) : ""}
    </div>`;
}

