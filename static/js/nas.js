/* Network Manager v3.1 — Synology NAS Module (Route: /devices/nas/:id) */
/* ==================== SYNOLOGY NAS / STORAGE VIEW (v2.16) ==================== */
async function loadNas(nasId, preserveSelection = true) {
  try {
    currentNasData = await api("/api/nas/" + nasId);
    const ports = currentNasData.ports || [];
    if (!preserveSelection) {
      const first = ports.find(p => p.is_lag) || ports.find(p => p.is_physical && p.oper_status === 1) || ports[0];
      selectedIfIndex = first ? first.if_index : null;
    }
    renderNasView();
    refreshSparklinesAsync("nas");
  } catch (e) {
    document.getElementById("mainContent").innerHTML = `<div class="alert-box">Không tải được thông tin NAS: ${esc(e.message)}</div>`;
  }
}

function renderNasView() {
  if (!currentNasData) return;
  const nas = currentNasData.nas, info = currentNasData.nas_info || {}, ports = currentNasData.ports || [], upSws = currentNasData.uplink_switches || [];
  const disks = info.disks || [], raids = info.raids || [], volumes = info.volumes || [], loadAvg = info.load_avg || [];
  const sp = sparklineCache[String(nas.id)] || {};

  const hasCpu = nas.cpu_pct !== undefined && nas.cpu_pct >= 0;
  const hasMem = nas.mem_pct !== undefined && nas.mem_pct >= 0 && nas.mem_total_bytes > 0;
  const hasTemp = nas.temp_c !== undefined && nas.temp_c >= 0;
  const sysOk = (info.system_status || "OK") === "OK";
  const maxVolPct = info.max_vol_pct ?? 0;

  const uplinkHtml = upSws.length ? upSws.map(u => `<div class="ap-uplink-bar">
    <div>&#128279; <b>Cắm tại Switch:</b> <b>${esc(u.hostname)}</b> (${esc(u.location || "—")}) → <span class="mono" style="font-weight:700;">${esc(u.port_name)}</span> · ${esc(speedLabel(u.speed_mbps, u.oper_status))}${u.vlan ? ` · ${esc(u.vlan)}` : ""} <span style="font-size:11px;color:var(--muted);">(${esc(u.via)})</span></div>
    <button class="btn btn-sm btn-primary" onclick="jumpToDiagPort(${u.device_id},'switch',${u.if_index})">Mở cổng Switch →</button>
  </div>`).join("") : "";

  const errChip = (nas.last_poll_status === "error" && nas.last_poll_error)
    ? statusChipInfo("Lỗi SNMP", "Lỗi quét SNMP — Synology NAS", `<div><b>Thời điểm:</b> <span class="mono">${esc(nas.last_poll_at)}</span></div><div style="margin-top:4px;"><b>Chi tiết:</b> ${esc(nas.last_poll_error)}</div><div style="margin-top:6px;color:var(--muted);">Kiểm tra SNMP trên DSM (Control Panel → Terminal &amp; SNMP → SNMP).</div>`, "err") : "";
  const activeDiskAlerts = disks.filter(dk => dk.severity !== "ok").map(dk => `<li><b>${esc(dk.name)}</b>: ${esc((dk.alert_reasons || []).join("; ") || dk.status)}</li>`);
  const raidWarnChip = (info.raid_issues > 0 || info.disk_crit > 0 || info.disk_warn > 0)
    ? statusChipInfo((info.raid_issues > 0 || info.disk_crit > 0) ? "Cảnh báo lưu trữ" : `${info.disk_warn} ổ cần chú ý`, "Cảnh báo lưu trữ NAS", `${info.raid_issues ? `<div><b>${info.raid_issues}</b> RAID/Volume bất thường.</div>` : ""}${activeDiskAlerts.length ? `<ul>${activeDiskAlerts.join("")}</ul>` : ""}`, (info.raid_issues > 0 || info.disk_crit > 0) ? "err" : "warn") : "";

  const volCardsHtml = raids.length ? `<div class="nas-vol-grid">${raids.map(r => {
    const isVol = r.kind === "volume";
    const stCls = r.status_code === 1 ? "b-active" : (r.status_code === 11 || r.status_code === 12 ? "b-err" : "b-recent");
    const barCol = r.severity === "crit" ? "crit" : (r.severity === "warn" ? "warn" : "ok");
    return `<div class="nas-vol-card">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;">
        <div><b>${esc(r.name)}</b> <span class="bc-pill">${isVol ? "Volume" : "Storage Pool"}</span></div>
        <span class="badge ${stCls}">${esc(r.status)}</span>
      </div>
      <div class="detail-grid" style="grid-template-columns:repeat(3,1fr);gap:6px;margin-bottom:8px;">
        <div class="ti-cell"><div class="ti-lbl">${isVol ? "Đã dùng" : "Đã cấp"}</div><div class="ti-val">${esc(formatBytes(r.used_bytes))}</div></div>
        <div class="ti-cell"><div class="ti-lbl">${isVol ? "Còn trống" : "Chưa cấp"}</div><div class="ti-val">${esc(formatBytes(r.free_bytes))}</div></div>
        <div class="ti-cell"><div class="ti-lbl">Tổng dung lượng</div><div class="ti-val">${esc(formatBytes(r.total_bytes))}</div></div>
      </div>
      <div class="hp-bar" style="margin-top:0;"><div class="hp-fill ${barCol}" style="width:${Math.min(100, r.used_pct)}%"></div></div>
      <div class="hp-sub" style="margin-top:5px;display:flex;justify-content:space-between;">
        <span>${isVol ? "Tỷ lệ sử dụng" : "Tỷ lệ phân bổ"}: <b>${r.used_pct}%</b></span>
        <span>Hot Spare: <b>${r.hotspare_cnt || 0}</b></span>
      </div>
    </div>`;
  }).join("")}</div>` : `<div style="color:var(--muted);font-size:12.5px;padding:8px 0;">Chưa có dữ liệu Storage Pool / Volume từ SYNOLOGY-RAID-MIB.</div>`;

  const safeDays = info.safe_window_days || 7;
  const diskEvents = info.disk_events || [];
  const bayStripHtml = disks.length ? `<div class="nas-bay-strip">${disks.map(dk => {
    const extraTip = (dk.alert_reasons && dk.alert_reasons.length) ? dk.alert_reasons.join("; ") : ((dk.history_notes && dk.history_notes.length) ? dk.history_notes.join("; ") : "Hoạt động ổn định");
    const titleTip = `${dk.name} (${dk.model}) · ${dk.status} / ${dk.health} · ${dk.temp_c!==null?dk.temp_c+"°C":"—"} · Reconnect: ${dk.retry_count} · Bad sector: ${dk.bad_sectors} — ${extraTip}`;
    const subTag = dk.severity !== "ok" && dk.retry_recent_delta > 0 ? ` · +${dk.retry_recent_delta}` : "";
    return `<div class="nas-bay ${dk.severity}" title="${esc(titleTip)}">
      <div style="font-size:10.5px;font-weight:700;display:flex;align-items:center;justify-content:center;"><span class="nas-bay-led"></span>${esc(dk.name.replace(/^Drive\s*/i, "Bay "))}</div>
      <div class="mono" style="font-size:12px;font-weight:700;margin-top:4px;color:${dk.temp_c>=50?'#fbbf24':'#f8fafc'};">${dk.temp_c !== null ? dk.temp_c + "°C" : "—"}</div>
      <div style="font-size:9.5px;color:#94a3b8;margin-top:2px;">${esc(dk.type || "DISK")}${subTag}</div>
    </div>`;
  }).join("")}</div>` : "";

  const diskRows = disks.length ? disks.map(dk => {
    const stCls = dk.status_code === 1 ? "b-active" : (dk.status_code >= 4 ? "b-err" : "b-recent");
    const hlCls = dk.health_code === 1 || (!dk.health_code && dk.status_code === 1) ? "b-active" : (dk.health_code >= 3 ? "b-err" : "b-recent");
    const tempCls = dk.temp_c !== null ? (dk.temp_c >= 58 ? "color:var(--danger-txt);font-weight:700;" : (dk.temp_c >= 50 ? "color:var(--warn-txt);font-weight:700;" : "")) : "";
    const rState = dk.retry_state || "ok";
    const rStyle = rState === "crit" ? "color:var(--danger-txt);font-weight:700;" : (rState === "warn" ? "color:var(--warn-txt);font-weight:700;" : "color:var(--muted);");
    const rCell = dk.retry_count > 0
      ? `<span style="${rStyle}">${dk.retry_count}</span>${dk.retry_recent_delta > 0 ? ` <span class="badge ${rState==='ok'||rState==='history'?'b-unused':(rState==='crit'?'b-err':'b-recent')}" style="font-size:10px;padding:1px 5px;">+${dk.retry_recent_delta}</span>` : (rState === "history" ? ' <span style="font-size:10.5px;color:#94a3b8;">(cũ)</span>' : "")}`
      : "0";
    const noteCell = (dk.alert_reasons && dk.alert_reasons.length)
      ? `<span class="badge ${dk.severity==='crit'?'b-err':'b-recent'}">${esc(dk.alert_reasons[0])}</span>`
      : ((dk.history_notes && dk.history_notes.length)
        ? `<span style="font-size:11.5px;color:var(--muted);" title="Không bật cảnh báo vì nằm trong ngưỡng an toàn / không tăng mới">${esc(dk.history_notes[0])}</span>`
        : `<span style="font-size:11.5px;color:#16a34a;">Ổn định</span>`);
    return `<tr>
      <td><b>${esc(dk.name)}</b> <span class="mono" style="color:var(--muted);font-size:11px;">(${esc(dk.id)})</span></td>
      <td class="mono" style="font-size:11.8px;">${esc(dk.model || "—")}</td>
      <td><span class="b-media">${esc(dk.type || "—")}</span></td>
      <td>${esc(dk.role || "—")}</td>
      <td class="mono" style="${tempCls}">${dk.temp_c !== null ? dk.temp_c + "°C" : "—"}</td>
      <td><span class="badge ${hlCls}">${esc(dk.health)}</span></td>
      <td><span class="badge ${stCls}">${esc(dk.status)}</span></td>
      <td class="mono" title="Drive Reconnection Count — bộ đếm cộng dồn số lần ổ kết nối lại khe SATA trên Synology DSM">${rCell}</td>
      <td class="mono" style="${dk.bad_sectors>0?'color:var(--danger-txt);font-weight:700;':''}">${dk.bad_sectors}</td>
      <td class="mono" style="${dk.identify_fail>0?'color:var(--danger-txt);font-weight:700;':''}">${dk.identify_fail}</td>
      <td class="mono">${dk.remain_life !== null ? dk.remain_life + "%" : "—"}</td>
      <td>${noteCell}</td>
    </tr>`;
  }).join("") : `<tr><td colspan="12" style="text-align:center;color:var(--muted);padding:14px;">Chưa có dữ liệu ổ cứng từ SYNOLOGY-DISK-MIB.</td></tr>`;

  const diskHistHtml = `<details class="adv-details" style="margin-top:10px;" ${diskEvents.some(e => e.kind === "increase" && e.level !== "info") ? "open" : ""}>
    <summary>Lịch sử biến động &amp; ghi nhận ổ đĩa (${diskEvents.length} sự kiện)</summary>
    ${diskEvents.length ? `<div class="tbl-wrap"><table><thead><tr><th>Thời điểm</th><th>Ổ đĩa</th><th>Chỉ số</th><th>Giá trị</th><th>Mức độ</th><th>Chi tiết</th></tr></thead><tbody>
      ${diskEvents.slice(0, 30).map(ev => {
        const bCls = ev.level === "crit" ? "b-err" : (ev.level === "warn" ? "b-recent" : "b-unused");
        const bLbl = ev.level === "crit" ? "Nghiêm trọng" : (ev.level === "warn" ? "Cảnh báo" : "Lịch sử");
        const valTxt = ev.old !== null && ev.old !== undefined ? `${ev.old} → ${ev.new} (${ev.delta >= 0 ? "+" : ""}${ev.delta})` : `Mốc đầu: ${ev.new}`;
        return `<tr><td class="mono" style="font-size:11.5px;">${esc(ev.time)}</td><td><b>${esc(ev.disk)}</b></td><td>${esc(ev.metric)}</td><td class="mono">${esc(valTxt)}</td><td><span class="badge ${bCls}">${bLbl}</span></td><td style="font-size:12px;">${esc(ev.note)}</td></tr>`;
      }).join("")}
    </tbody></table></div>` : `<div style="font-size:12px;color:var(--muted);padding:6px 0;">Chưa ghi nhận biến động lỗi nào trên các khay ổ đĩa.</div>`}
  </details>`;

  const selPort = ports.find(p => p.if_index === selectedIfIndex) || ports.find(p => p.oper_status === 1) || ports[0];
  const portRows = ports.length ? ports.map(p => `<tr id="row-${p.if_index}" class="port-row-tr ${p.if_index===selPort?.if_index?'selected':''}" onclick="selectedIfIndex=${p.if_index};renderNasView()">
    <td class="mono"><b>${esc(p.name)}</b></td>
    <td>${mediaBadgeHtml(p)}</td>
    <td><span class="badge b-${p.state}">${stateLabel(p.state)}</span></td>
    <td class="mono" style="font-size:11.8px;">${esc(p.ip_addr || "—")}</td>
    <td class="mono">${esc(speedLabel(p.speed_mbps, p.oper_status))}${p.duplex ? " · " + esc(p.duplex) : ""}</td>
    <td class="mono" style="font-size:11.5px;">${p.oper_status===1 ? `↓ ${formatBps(p.in_bps)} / ↑ ${formatBps(p.out_bps)}` : "—"}</td>
    <td class="mono" style="font-size:11.5px;">↓ ${esc(formatBytes(p.in_octets))} / ↑ ${esc(formatBytes(p.out_octets))}</td>
    <td><button class="btn btn-sm" onclick="event.stopPropagation();openPortMetricsModal(${nas.id},${p.if_index})">&#128200; Biểu đồ</button></td>
  </tr>`).join("") : `<tr><td colspan="8" style="text-align:center;color:var(--muted);padding:14px;">Chưa có dữ liệu cổng mạng.</td></tr>`;

  document.getElementById("mainContent").innerHTML = `
    <div class="card">
      <div class="sw-header">
        <div>
          <div style="font-size:17px;font-weight:700;">${esc(nas.hostname)} <span class="mono" style="font-weight:500;color:var(--muted);font-size:13px;">${esc(nas.ip)}</span> <span class="b-nas" style="margin-left:4px;">NAS / Storage</span> ${sysOk ? '<span class="badge b-active">System OK</span>' : '<span class="badge b-err">System Alert</span>'}</div>
          <div class="sw-meta">
            <span><b>Model:</b> ${esc(nas.model || info.model_raw || "—")}</span>
            <span><b>Serial:</b> <span class="mono">${esc(nas.serial_num || info.serial_raw || "—")}</span></span>
            <span><b>DSM:</b> <span class="mono">${esc(info.version || nas.firmware || "—")}</span>${info.upgrade_code === 1 ? ' <span class="badge b-info" style="font-size:10.5px;">Có bản cập nhật</span>' : ""}</span>
            <span><b>Vị trí:</b> ${esc(nas.location || "—")}</span>
            <span><b>Uptime:</b> ${esc(nas.sys_uptime || "—")}</span>
            <span><b>Quét cuối:</b> ${esc(nas.last_poll_at || "Chưa quét")}</span>
          </div>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-sm" onclick="openDeviceMetricsModal(${nas.id},'cpu')">&#128200; Lịch sử CPU/RAM</button>
          <button class="btn btn-sm" onclick="triggerPoll(${nas.id})">Quét con này</button>
        </div>
      </div>
      <div class="health-grid">
        <div class="hp-card" style="cursor:pointer;" onclick="openDeviceMetricsModal(${nas.id},'cpu')" title="Xem lịch sử CPU">
          <div class="hp-top"><span class="hp-lbl">CPU</span><span class="hp-val">${hasCpu ? nas.cpu_pct + "%" : "—"}</span></div>
          <div class="hp-bar"><div class="hp-fill ${hasCpu ? pctLevel(nas.cpu_pct) : "ok"}" style="width:${hasCpu ? Math.min(100, nas.cpu_pct) : 0}%"></div></div>
          <div class="hp-sub">${loadAvg.length ? "Load: " + loadAvg.join(" / ") : "Tức thời"}</div>
          <div class="spark-slot" data-spark-dev="${nas.id}" data-spark-key="cpu" data-spark-col="#2563eb" data-spark-title="Lịch sử CPU">${renderSparklineHtml(sp.cpu, "#2563eb", nas.id, "cpu", "Lịch sử CPU")}</div>
        </div>
        <div class="hp-card" style="cursor:pointer;" onclick="openDeviceMetricsModal(${nas.id},'mem')" title="Xem lịch sử RAM">
          <div class="hp-top"><span class="hp-lbl">RAM</span><span class="hp-val">${hasMem ? nas.mem_pct + "%" : "—"}</span></div>
          <div class="hp-bar"><div class="hp-fill ${hasMem ? pctLevel(nas.mem_pct) : "ok"}" style="width:${hasMem ? Math.min(100, nas.mem_pct) : 0}%"></div></div>
          <div class="hp-sub">${hasMem ? `${formatBytes(nas.mem_used_bytes)} / ${formatBytes(nas.mem_total_bytes)}` : "Chưa hỗ trợ OID"}</div>
          <div class="spark-slot" data-spark-dev="${nas.id}" data-spark-key="mem" data-spark-col="#16a34a" data-spark-title="Lịch sử RAM">${renderSparklineHtml(sp.mem, "#16a34a", nas.id, "mem", "Lịch sử RAM")}</div>
        </div>
        <div class="hp-card" style="cursor:pointer;" onclick="openDeviceMetricsModal(${nas.id},'temp')" title="Xem lịch sử nhiệt độ hệ thống">
          <div class="hp-top"><span class="hp-lbl">Nhiệt độ NAS</span><span class="hp-val">${hasTemp ? nas.temp_c + "°C" : "—"}</span></div>
          <div class="hp-sub" style="margin-top:6px;">${hasTemp ? envBadge(nas.temp_state || "OK") : "—"}${info.max_disk_temp !== null && info.max_disk_temp !== undefined ? ` · Ổ nóng nhất: <b>${info.max_disk_temp}°C</b>` : ""}</div>
        </div>
        <div class="hp-card">
          <div class="hp-lbl">Quạt &amp; Nguồn (Hardware)</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px;font-size:11.8px;">
            <span>SysFan: ${envBadge(info.sys_fan_status)}</span>
            <span>CPUFan: ${envBadge(info.cpu_fan_status)}</span>
            <span>PSU: ${envBadge(info.power_status)}</span>
          </div>
        </div>
        <div class="hp-card">
          <div class="hp-top"><span class="hp-lbl">Dung lượng Volume</span><span class="hp-val">${volumes.length ? maxVolPct + "%" : "—"}</span></div>
          <div class="hp-bar"><div class="hp-fill ${maxVolPct>=90?'crit':(maxVolPct>=80?'warn':'ok')}" style="width:${Math.min(100, maxVolPct)}%"></div></div>
          <div class="hp-sub">${info.total_vol_bytes ? `${formatBytes(info.used_vol_bytes)} / ${formatBytes(info.total_vol_bytes)}` : `${disks.length} ổ đĩa`}</div>
        </div>
      </div>
      ${uplinkHtml}
    </div>
    <div class="card">
      <div class="section-title"><span class="sec-title-l">Storage Pool &amp; Volume (${raids.length}) ${infoBtn("Ngưỡng cảnh báo Volume / RAID", "Tự động báo <b>vàng</b> khi dung lượng Volume &ge; 80%, báo <b>đỏ</b> khi &ge; 90% hoặc khi RAID Degraded / Crashed.")}</span></div>
      ${volCardsHtml}
    </div>
    <div class="card">
      <div class="section-title"><span class="sec-title-l">Danh sách Ổ cứng vật lý (${disks.length} khay) ${infoBtn("Cơ chế chống cảnh báo giả", `<b>Reconnect</b> là bộ đếm cộng dồn trên Synology DSM. Giá trị cũ nhỏ (&le;9) đứng yên quá <b>${safeDays} ngày</b> hoặc phát sinh đơn lẻ (&le;2) chỉ ghi nhận vào lịch sử; chỉ bật cảnh báo khi DSM bất thường, nhiệt độ &ge;50°C, Reconnect &ge;10 hoặc tăng mới liên tiếp.`)}</span><span style="font-size:11.5px;color:var(--muted);font-weight:400;">Bình thường: <b style="color:#16a34a;">${info.disk_ok||0}</b> · Cảnh báo: <b style="color:${info.disk_warn?'#b45309':'inherit'};">${info.disk_warn||0}</b> · Lỗi: <b style="color:${info.disk_crit?'#dc2626':'inherit'};">${info.disk_crit||0}</b>${info.disk_history_notes?` · Lịch sử theo dõi: <b>${info.disk_history_notes}</b>`:""}</span></div>
      ${bayStripHtml}
      <div class="tbl-wrap"><table><thead><tr>
        <th>Khay ổ</th><th>Model</th><th>Loại</th><th>Vai trò</th><th>Nhiệt độ</th><th>Sức khỏe</th><th>Trạng thái</th><th title="Drive Reconnection Count (bộ đếm cộng dồn trên Synology DSM)">Reconnect</th><th>Bad Sector</th><th>ID Fail</th><th>Tuổi thọ SSD</th><th>Đánh giá / Ghi chú</th>
      </tr></thead><tbody>${diskRows}</tbody></table></div>
      
      ${diskHistHtml}
    </div>
    <div class="card">
      <div class="section-title"><span>Cổng mạng &amp; Bond LACP (${ports.length})</span></div>
      <div class="tbl-wrap"><table><thead><tr>
        <th>Interface</th><th>Loại</th><th>Trạng thái</th><th>Địa chỉ IP</th><th>Tốc độ / Duplex</th><th>Lưu lượng (In/Out)</th><th>Tổng Bytes</th><th></th>
      </tr></thead><tbody>${portRows}</tbody></table></div>
      ${selPort ? renderPortDiagAndDomHtml(selPort) : ""}
    </div>`;
}

