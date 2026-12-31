/* Network Manager v3.2 — Alerts & Telegram (Vertical Submenu + Accordion Sub-rules + Custom Templates) */
let alertsState = {
  subtab: "overview", data: null, msg: "", msgOk: true,
  previewKind: "crit", draftAlertTpl: null, draftResTpl: null,
  draftSubrules: null, expandedGroups: { device: true },
};

const _TG_VARS = [
  ["{icon}", "Icon 🔴/🟡/🟢"], ["{tag}", "Nhãn mức độ"], ["{prefix}", "Tiền tố hệ thống"],
  ["{category}", "Hạng mục"], ["{title}", "Tiêu đề sự cố"], ["{detail}", "Chi tiết sự cố"],
  ["{time}", "Thời gian"], ["{link_line}", "Link mở Web UI"], ["{web_url}", "URL thuần"], ["{level}", "CRITICAL/WARN"],
];

async function loadAlertsTab(silent = false) {
  const mc = document.getElementById("mainContent");
  if (!silent && !alertsState.data) {
    mc.innerHTML = `<div class="card">Đang tải Trung tâm Cảnh báo &amp; Telegram...</div>`;
  }
  try {
    alertsState.data = await api("/api/alerts");
    const cfg = alertsState.data.config || {};
    if (alertsState.draftAlertTpl === null) alertsState.draftAlertTpl = cfg.tg_tpl_alert || cfg.default_tpl_alert || "";
    if (alertsState.draftResTpl === null) alertsState.draftResTpl = cfg.tg_tpl_resolved || cfg.default_tpl_resolved || "";
    alertsState.draftSubrules = JSON.parse(JSON.stringify(cfg.subrules || {}));
    _syncAlertSidebarBadge(alertsState.data.summary?.active_total || 0);
    renderAlertsView();
  } catch (e) {
    mc.innerHTML = `<div class="alert-box">Lỗi tải trang Cảnh báo: ${esc(e.message)}</div>`;
  }
}

function _syncAlertSidebarBadge(cnt) {
  const el = document.getElementById("sbAlertCount");
  if (!el) return;
  if (cnt > 0) { el.textContent = String(cnt); el.style.display = "inline-block"; }
  else { el.style.display = "none"; }
}

function setAlertsSubtab(st) {
  alertsState.subtab = st;
  alertsState.msg = "";
  renderAlertsView();
}

function _alertJumpTarget(a) {
  if (a.role === "ping") { selectTab("ping"); return; }
  if (a.device_id > 0) {
    if (a.if_index > 0) jumpToDiagPort(a.device_id, a.role || "switch", a.if_index);
    else if (a.role === "gateway") selectTab("gw_" + a.device_id);
    else if (a.role === "ap") selectTab("ap_" + a.device_id);
    else if (a.role === "nas") selectTab("nas_" + a.device_id);
    else selectTab(a.device_id);
  }
}

function _sanitizeTgPreviewHtml(raw) {
  let s = esc(raw || "");
  s = s.replace(/&lt;(\/?)(b|strong|i|em|u|s|code|pre)&gt;/gi, "<$1$2>");
  s = s.replace(/&lt;a\s+href=(?:&quot;|&#39;)(https?:\/\/[^&"'<>]+)(?:&quot;|&#39;)&gt;([\s\S]*?)&lt;\/a&gt;/gi,
    (_, url, txt) => `<a href="${url}" target="_blank" rel="noopener">${txt}</a>`);
  return s.replace(/\n/g, "<br>");
}

function _buildTgPreviewHtml(kind) {
  const cfg = alertsState.data?.config || {};
  const prefix = (document.getElementById("alPrefix")?.value || cfg.tg_site_prefix || "[Network Manager]").trim();
  const webUrl = (document.getElementById("alWebUrl")?.value || cfg.tg_web_url || "http://192.168.1.10:8091").trim();
  const isRes = kind === "resolved";
  const tpl = isRes ? (alertsState.draftResTpl ?? cfg.tg_tpl_resolved ?? "") : (alertsState.draftAlertTpl ?? cfg.tg_tpl_alert ?? "");
  const samples = {
    crit: { icon: "🔴", tag: "NGHIÊM TRỌNG", level: "CRITICAL", category: "Quang DOM", title: "SW-DIST-F7 → Te1/0/2 (Quang DOM)", detail: "Suy hao quang thu nghiêm trọng · Rx = -17.2 dBm (ngưỡng ≤ -17.0 dBm)" },
    warn: { icon: "🟡", tag: "CẢNH BÁO", level: "WARNING", category: "L1/L2 Port", title: "SW-ACC-F5-02 → Gi0/18", detail: "Tụt tốc độ cổng từ 1G xuống 100M — kiểm tra cáp đồng / đầu RJ45" },
    resolved: { icon: "🟢", tag: "ĐÃ KHÔI PHỤC", level: "RESOLVED", category: "WAN / Internet", title: "Đường WAN ISP-1 (wan1) trên FW-EDGE-01", detail: "Sự cố đã tự phục hồi — đường truyền hoạt động bình thường." },
  };
  const sp = samples[kind] || samples.crit;
  const nowS = new Date().toISOString().slice(0, 19).replace("T", " ");
  const vals = { ...sp, prefix, time: nowS, web_url: webUrl, link_line: webUrl ? `• <a href="${webUrl}">Mở Network Manager →</a>` : "" };
  const filled = String(tpl || "").replace(/\{([a-z_]+)\}/g, (m, k) => (k in vals ? vals[k] : m)).replace(/\n{3,}/g, "\n\n").trim();
  return _sanitizeTgPreviewHtml(filled);
}

function updateTgLivePreview() {
  const isRes = alertsState.previewKind === "resolved";
  const ta = document.getElementById("tgTplInput");
  if (ta) { if (isRes) alertsState.draftResTpl = ta.value; else alertsState.draftAlertTpl = ta.value; }
  const el = document.getElementById("tgPreviewBubbleContent");
  if (el) el.innerHTML = _buildTgPreviewHtml(alertsState.previewKind);
}
function setTgPreviewKind(kind) { alertsState.previewKind = kind; renderAlertsView(); }
function insertTgVar(tok) {
  const ta = document.getElementById("tgTplInput"); if (!ta) return;
  const s = ta.selectionStart ?? ta.value.length, e = ta.selectionEnd ?? ta.value.length;
  ta.value = ta.value.slice(0, s) + tok + ta.value.slice(e);
  ta.focus(); ta.selectionStart = ta.selectionEnd = s + tok.length;
  updateTgLivePreview();
}
function resetTgTplDefault() {
  const cfg = alertsState.data?.config || {};
  if (alertsState.previewKind === "resolved") alertsState.draftResTpl = cfg.default_tpl_resolved || "";
  else alertsState.draftAlertTpl = cfg.default_tpl_alert || "";
  renderAlertsView();
}

function toggleAlertGroupExpand(gid) {
  const willOpen = !alertsState.expandedGroups[gid];
  alertsState.expandedGroups = willOpen ? { [gid]: true } : {};
  renderAlertsView();
}
function expandAllAlertGroups(open) {
  const cat = alertsState.data?.config?.rule_catalog || [];
  cat.forEach(g => { alertsState.expandedGroups[g.group_id] = !!open; });
  renderAlertsView();
}
function toggleAlertGroupMaster(ev, gid, checked) {
  ev.stopPropagation();
  const cat = alertsState.data?.config?.rule_catalog || [];
  const grp = cat.find(g => g.group_id === gid);
  if (!grp) return;
  const sr = alertsState.draftSubrules || {};
  grp.items.forEach(it => {
    sr[it.id] = sr[it.id] || { enabled: it.def_enabled, level: it.def_level };
    sr[it.id].enabled = !!checked;
  });
  alertsState.draftSubrules = sr;
  renderAlertsView();
}
function onSubruleToggle(rid, checked) {
  const sr = alertsState.draftSubrules || {};
  if (!sr[rid]) sr[rid] = { enabled: !!checked, level: "warn" };
  else sr[rid].enabled = !!checked;
  renderAlertsView();
}
function onSubruleLevelChange(rid, val) {
  const sr = alertsState.draftSubrules || {};
  if (!sr[rid]) sr[rid] = { enabled: true, level: val };
  else sr[rid].level = val;
  renderAlertsView();
}
function onSubruleThresholdChange(rid, val) {
  const sr = alertsState.draftSubrules || {};
  if (!sr[rid]) sr[rid] = { enabled: true, level: "warn" };
  sr[rid].threshold = parseInt(val || "0", 10);
}

function _sevBadgeMini(lvl) {
  if (lvl === "crit") return '<span class="badge b-err">Critical</span>';
  if (lvl === "auto") return '<span class="badge b-info">Auto (W/C)</span>';
  return '<span class="badge b-recent">Warning</span>';
}

function renderAlertsView() {
  const d = alertsState.data;
  if (!d) return;
  const cfg = d.config || {}, s = d.summary || {};
  const tab = alertsState.subtab || "overview";

  const muteBanner = cfg.alert_mute_remaining_min > 0
    ? `<div class="warn-banner" style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px;">
        <span><b>Chế độ Bảo trì đang bật:</b> Tạm dừng gửi cảnh báo Telegram còn <b>${cfg.alert_mute_remaining_min} phút</b>.</span>
        <button class="btn btn-sm" onclick="setGlobalAlertMute(0)">Bật lại cảnh báo ngay</button>
      </div>` : "";

  const msgBox = alertsState.msg
    ? `<div id="alertsMsgBox" class="${alertsState.msgOk ? "msg-ok" : "msg-err"}" style="margin-bottom:12px;margin-top:0;scroll-margin-top:72px;">${esc(alertsState.msg)}</div>` : "";

  const tgSetupHelp = `
    <ol style="margin:4px 0 0 16px;padding:0;">
      <li>Mở Telegram, nhắn <b>@BotFather</b> → gõ <span class="mono">/newbot</span> để lấy <b>Bot Token</b>.</li>
      <li>Thêm Bot vào nhóm IT (hoặc nhắn <span class="mono">/start</span> trực tiếp cho Bot).</li>
      <li>Lấy <b>Chat ID / Group ID</b> (nhóm supergroup bắt đầu bằng <span class="mono">-100...</span>).</li>
      <li>Nếu nhóm bật <b>Forum Topics</b>, điền thêm <b>Topic / Thread ID</b>.</li>
    </ol>`;

  const menuItems = [
    ["overview", "Sự cố & Nhật ký", s.active_total ? `<span class="badge b-err">${s.active_total}</span>` : ""],
    ["telegram", "Cài đặt Telegram Bot", cfg.tg_enabled && cfg.has_bot_token ? `<span class="dev-status-dot ds-ok"></span>` : `<span class="dev-status-dot ds-pending"></span>`],
    ["template", "Mẫu & Preview tin nhắn", ""],
    ["rules", "Luật & Ngưỡng cảnh báo", ""],
  ];

  const leftNavHtml = `
    <div class="card alerts-side-card">
      <div class="alerts-side-hdr">Quản lý Cảnh báo</div>
      <div class="alerts-nav">
        ${menuItems.map(([k, lbl, extra]) => `<button class="alerts-nav-btn ${tab === k ? "active" : ""}" onclick="setAlertsSubtab('${k}')">
          <span class="alerts-nav-l">${esc(lbl)}</span>${extra}
        </button>`).join("")}
      </div>
      <div class="alerts-side-stat">
        <div class="alerts-side-row"><span>Đang mở</span><b class="mono" style="color:${s.active_crit > 0 ? "var(--danger-txt)" : (s.active_warn > 0 ? "var(--warn-txt)" : "var(--active-txt)")};">${s.active_total || 0}</b></div>
        <div class="alerts-side-row"><span>Telegram</span><b style="color:${cfg.tg_enabled && cfg.has_bot_token ? "var(--active-txt)" : "var(--muted)"};">${cfg.tg_enabled ? (cfg.has_bot_token ? "Đang bật" : "Thiếu Token") : "Đang tắt"}</b></div>
        <div class="alerts-side-row"><span>Đã gửi 24h</span><b class="mono">${s.sent_24h || 0}</b></div>
        <div class="alerts-side-row"><span>Chế độ</span><b>${cfg.alert_mute_remaining_min > 0 ? "Bảo trì" : (s.in_quiet_hours ? "Yên lặng" : "24/7")}</b></div>
      </div>
    </div>`;

  let rightHtml = "";

  if (tab === "overview") {
    const actRows = (d.active_alerts || []).map((a, idx) => {
      const lvlBadge = a.level === "crit" ? '<span class="badge b-err">Critical</span>' : '<span class="badge b-recent">Warning</span>';
      const stBadge = a.active ? (a.is_muted ? `<span class="badge b-unused">Tắt tiếng (${a.mute_remaining_min}p)</span>` : '<span class="badge b-active">Đang báo</span>')
        : `<span class="badge b-info">Đếm lỗi ${a.fail_count}/${cfg.alert_fail_threshold}</span>`;
      const muteBtn = a.is_muted
        ? `<button class="btn btn-sm" onclick="event.stopPropagation();muteSingleAlertItem('${esc(a.alert_key)}',0)">Mở tiếng</button>`
        : `<button class="btn btn-sm" onclick="event.stopPropagation();muteSingleAlertItem('${esc(a.alert_key)}',240)" title="Tắt tiếng sự cố này trong 4 giờ">Tắt tiếng 4h</button>`;
      return `<tr style="cursor:pointer;" onclick="_alertJumpTarget(alertsState.data.active_alerts[${idx}])">
        <td>${lvlBadge}</td>
        <td><span class="bc-pill">${esc(a.category)}</span></td>
        <td><b>${esc(a.title)}</b><div style="font-size:11.3px;color:var(--muted);margin-top:2px;">${esc(a.detail)}</div></td>
        <td>${stBadge}</td>
        <td class="mono" style="font-size:11.2px;color:var(--muted);">${a.last_sent_ts ? esc(fmtFullTime(a.last_sent_ts)) : "Chưa gửi"}</td>
        <td style="white-space:nowrap;">${muteBtn}</td>
      </tr>`;
    }).join("");

    const histRows = (d.history || []).map(h => {
      const evB = h.event_type === "resolved" ? '<span class="badge b-active">KHÔI PHỤC</span>'
        : (h.event_type === "test" ? '<span class="badge b-info">TEST</span>'
        : (h.level === "crit" ? '<span class="badge b-err">CRIT</span>' : '<span class="badge b-recent">WARN</span>'));
      const tgB = h.tg_status === "sent" ? '<span class="badge b-active">Đã gửi</span>'
        : (h.tg_status === "error" ? `<span class="badge b-err" title="${esc(h.tg_response)}">Lỗi gửi</span>` : `<span class="badge b-unused">${esc(h.tg_status)}</span>`);
      return `<tr>
        <td class="mono" style="font-size:11.2px;white-space:nowrap;">${esc(h.time_str)}</td>
        <td>${evB}</td>
        <td><span class="bc-pill">${esc(h.category)}</span></td>
        <td><b>${esc(h.title)}</b>${h.detail ? `<div style="font-size:11.2px;color:var(--muted);">${esc(h.detail)}</div>` : ""}</td>
        <td>${tgB}${h.tg_status === "error" ? `<div style="font-size:10.8px;color:var(--danger-txt);margin-top:2px;">${esc(h.tg_response)}</div>` : ""}</td>
      </tr>`;
    }).join("");

    rightHtml = `
      <div class="card">
        <div class="section-title">
          <span class="sec-title-l">Sự cố đang ghi nhận (${(d.active_alerts || []).length})</span>
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
            <span style="font-size:11.5px;color:var(--muted);">Bảo trì (Mute):</span>
            <button class="btn btn-sm" onclick="setGlobalAlertMute(30)">30p</button>
            <button class="btn btn-sm" onclick="setGlobalAlertMute(60)">1h</button>
            <button class="btn btn-sm" onclick="setGlobalAlertMute(240)">4h</button>
            <button class="btn btn-primary btn-sm" onclick="runAlertEvalNow()">Kiểm tra ngay</button>
          </div>
        </div>
        <div class="tbl-wrap">${actRows ? `<table><thead><tr><th>Mức độ</th><th>Hạng mục</th><th>Nội dung sự cố</th><th>Trạng thái</th><th>Gửi gần nhất</th><th></th></tr></thead><tbody>${actRows}</tbody></table>`
          : `<div class="dash-empty-box"><b style="color:var(--active-txt);">Hệ thống ổn định — không có cảnh báo nào đang mở.</b></div>`}</div>
      </div>

      <div class="card">
        <div class="section-title">
          <span>Nhật ký gửi thông báo &amp; sự kiện (${(d.history || []).length})</span>
          <button class="btn btn-sm btn-danger" onclick="clearAlertsHistoryNow()">Xóa nhật ký</button>
        </div>
        <div class="tbl-wrap">${histRows ? `<table><thead><tr><th>Thời gian</th><th>Loại</th><th>Hạng mục</th><th>Nội dung</th><th>Telegram</th></tr></thead><tbody>${histRows}</tbody></table>`
          : `<div class="dash-empty-box">Chưa có lịch sử gửi cảnh báo nào.</div>`}</div>
      </div>`;
  } else if (tab === "telegram") {
    rightHtml = `
      <div class="card">
        <div class="section-title">
          <span class="sec-title-l">Cài đặt Telegram Bot &amp; Nhóm nhận tin ${infoBtn("Hướng dẫn lấy Bot Token & Chat ID", tgSetupHelp)}</span>
          <label class="dash-chk-lbl" style="margin:0;">
            <input id="alTgEnabled" type="checkbox" ${cfg.tg_enabled ? "checked" : ""}>
            <b>Bật gửi cảnh báo qua Telegram</b>
          </label>
        </div>

        <div class="form-grid">
          <div class="field">
            <label>Telegram Bot Token *</label>
            <div class="pw-wrap">
              <input id="alBotToken" type="password" autocomplete="new-password" placeholder="${cfg.has_bot_token ? "Đã lưu (" + esc(cfg.tg_bot_token_masked) + ") — để trống giữ nguyên" : "123456789:AAHxxxxxxxxxxxxxxxxxxxx"}">
              <button type="button" class="pw-toggle" onclick="togglePw('alBotToken',this)">Hiện</button>
            </div>
            <div class="field-hint">Tạo qua @BotFather trên Telegram.</div>
          </div>
          <div class="field">
            <label>Chat ID / Group ID *</label>
            <input id="alChatId" value="${esc(cfg.tg_chat_id || "")}" placeholder="-1001234567890 (nhiều ID cách nhau dấu phẩy)">
            <div class="field-hint">Hỗ trợ nhiều nhóm/user cùng lúc, ngăn cách bằng dấu phẩy.</div>
          </div>
          <div class="field">
            <label>Topic / Thread ID (Tùy chọn)</label>
            <input id="alThreadId" value="${esc(cfg.tg_thread_id || "")}" placeholder="Để trống nếu gửi nhóm thường">
            <div class="field-hint">Dùng khi Group bật Forum Topics (message_thread_id).</div>
          </div>
          <div class="field">
            <label>Tiền tố tiêu đề tin nhắn (Prefix)</label>
            <input id="alPrefix" value="${esc(cfg.tg_site_prefix || "[Network Manager]")}" placeholder="[NOC-HN]">
            <div class="field-hint">Biến <span class="mono">{prefix}</span> dùng trong mẫu tin nhắn.</div>
          </div>
          <div class="field">
            <label>Đường dẫn Web UI (Gắn link mở nhanh)</label>
            <input id="alWebUrl" value="${esc(cfg.tg_web_url || "")}" placeholder="http://192.168.x.x:8091">
            <div class="field-hint">Biến <span class="mono">{link_line}</span> / <span class="mono">{web_url}</span> trong tin nhắn.</div>
          </div>
          <div class="field">
            <label>Âm báo Telegram</label>
            <label class="dash-chk-lbl" style="margin-top:2px;">
              <input id="alSilentWarn" type="checkbox" ${cfg.tg_silent_warn ? "checked" : ""}>
              <span>Gửi im lặng (không chuông) với mức Warning &amp; Khôi phục</span>
            </label>
          </div>
        </div>

        <div class="apply-bar">
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn btn-primary" onclick="saveTelegramSettings()">Lưu cài đặt</button>
            <button class="btn" onclick="checkTelegramBotNow()">Kiểm tra Bot (getMe)</button>
            <button class="btn btn-warn" onclick="sendTelegramTestNow()">Gửi tin nhắn thử</button>
          </div>
          ${cfg.has_bot_token ? `<button class="btn btn-sm btn-danger" onclick="clearTelegramToken()">Xóa Token</button>` : ""}
        </div>
        <div id="tgTestResult" style="margin-top:8px;"></div>
      </div>`;
  } else if (tab === "template") {
    const pk = alertsState.previewKind || "crit";
    const isRes = pk === "resolved";
    const curVal = isRes ? (alertsState.draftResTpl ?? cfg.tg_tpl_resolved ?? "") : (alertsState.draftAlertTpl ?? cfg.tg_tpl_alert ?? "");
    const hhmm = new Date().toTimeString().slice(0, 5);
    rightHtml = `
      <div class="card">
        <div class="section-title">
          <span class="sec-title-l">Tùy chỉnh Mẫu tin nhắn &amp; Xem trước trên Telegram ${infoBtn("Định dạng HTML Telegram", "Hỗ trợ các thẻ HTML chuẩn của Telegram: <b>&lt;b&gt;in đậm&lt;/b&gt;</b>, <i>&lt;i&gt;in nghiêng&lt;/i&gt;</i>, <code>&lt;code&gt;mã&lt;/code&gt;</code>, <code>&lt;a href=\"...\"&gt;link&lt;/a&gt;</code>.<br><br>Bấm vào các nút biến bên dưới để chèn nhanh vào vị trí con trỏ.")}</span>
          <div class="rng-group">
            <button class="rng-btn ${pk === "crit" ? "active" : ""}" onclick="setTgPreviewKind('crit')">Mẫu Critical</button>
            <button class="rng-btn ${pk === "warn" ? "active" : ""}" onclick="setTgPreviewKind('warn')">Mẫu Warning</button>
            <button class="rng-btn ${pk === "resolved" ? "active" : ""}" onclick="setTgPreviewKind('resolved')">Mẫu Khôi phục</button>
          </div>
        </div>

        <div class="tg-tpl-grid">
          <div>
            <div style="font-size:12px;font-weight:600;color:var(--text-2);margin-bottom:4px;">
              ${isRes ? "Nội dung mẫu khi sự cố ĐÃ KHÔI PHỤC (Resolved)" : "Nội dung mẫu khi phát sinh CẢNH BÁO (Critical & Warning)"}
            </div>
            <div class="tg-var-bar">
              ${_TG_VARS.map(([tok, tip]) => `<button type="button" class="tg-var-chip" onclick="insertTgVar('${tok}')" title="Chèn ${esc(tip)}">${esc(tok)}</button>`).join("")}
            </div>
            <textarea id="tgTplInput" class="tg-tpl-area" oninput="updateTgLivePreview()">${esc(curVal)}</textarea>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;align-items:center;">
              <button class="btn btn-primary" onclick="saveTelegramTemplates()">Lưu cài đặt</button>
              <button class="btn btn-warn" onclick="sendTelegramTemplateTest()">Gửi thử mẫu này lên Telegram</button>
              <button class="btn btn-sm" style="margin-left:auto;" onclick="resetTgTplDefault()">↺ Khôi phục mặc định</button>
            </div>
            <div id="tgTplTestOut" style="margin-top:8px;"></div>
          </div>

          <div>
            <div style="font-size:12px;font-weight:600;color:var(--text-2);margin-bottom:6px;">Xem trước hiển thị trên Telegram (Live Preview)</div>
            <div class="tg-phone-frame">
              <div class="tg-chat-hdr">
                <div style="display:flex;align-items:center;gap:9px;">
                  <span class="tg-bot-av">NM</span>
                  <div>
                    <div style="font-weight:700;font-size:13px;">Network Manager Bot</div>
                    <div style="font-size:11px;color:#6c7f93;">bot · ${esc(cfg.tg_chat_id ? "Chat " + cfg.tg_chat_id.split(",")[0].trim() : "Nhóm IT Ops")}</div>
                  </div>
                </div>
                <span class="badge ${isRes ? "b-active" : (pk === "crit" ? "b-err" : "b-recent")}">${isRes ? "Resolved" : (pk === "crit" ? "Critical" : "Warning")}</span>
              </div>
              <div class="tg-chat-body">
                <div class="tg-bubble">
                  <div id="tgPreviewBubbleContent">${_buildTgPreviewHtml(pk)}</div>
                  <div class="tg-bubble-meta">${esc(hhmm)} ✓✓</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>`;
  } else if (tab === "rules") {
    const catalog = cfg.rule_catalog || [];
    const sr = alertsState.draftSubrules || cfg.subrules || {};

    const groupsHtml = catalog.map(grp => {
      const isOpen = !!alertsState.expandedGroups[grp.group_id];
      const items = grp.items || [];
      const enItems = items.filter(it => (sr[it.id] || {}).enabled);
      const anyOn = enItems.length > 0;
      const critCnt = enItems.filter(it => (sr[it.id] || {}).level === "crit").length;
      const warnCnt = enItems.filter(it => (sr[it.id] || {}).level === "warn").length;
      const autoCnt = enItems.filter(it => (sr[it.id] || {}).level === "auto").length;

      const summaryPills = [
        critCnt ? `<span class="badge b-err">${critCnt} Critical</span>` : "",
        warnCnt ? `<span class="badge b-recent">${warnCnt} Warning</span>` : "",
        autoCnt ? `<span class="badge b-info">${autoCnt} Auto</span>` : "",
        !anyOn ? `<span class="badge b-unused">Đang tắt</span>` : "",
      ].filter(Boolean).join(" ");

      const subRowsHtml = isOpen ? `<div class="rg-body">${items.map(it => {
        const cur = sr[it.id] || { enabled: it.def_enabled, level: it.def_level, threshold: it.th_def };
        const lvOpts = [
          `<option value="crit" ${cur.level === "crit" ? "selected" : ""}>Critical (Đỏ)</option>`,
          `<option value="warn" ${cur.level === "warn" ? "selected" : ""}>Warning (Vàng)</option>`,
          it.allow_auto ? `<option value="auto" ${cur.level === "auto" ? "selected" : ""}>Auto (Warn / Crit)</option>` : "",
        ].join("");
        const thHtml = it.th_key
          ? `<div class="sr-th-wrap"><span>${esc(it.th_label || "Ngưỡng")}</span><input type="number" min="${it.th_min}" max="${it.th_max}" value="${cur.threshold ?? it.th_def}" oninput="onSubruleThresholdChange('${it.id}', this.value)"><span>${esc(it.th_unit || "")}</span></div>`
          : "";
        return `<div class="sr-row ${cur.enabled ? "" : "off"}">
          <label class="sr-main">
            <input type="checkbox" ${cur.enabled ? "checked" : ""} onchange="onSubruleToggle('${it.id}', this.checked)">
            <div>
              <div class="sr-name">${esc(it.name)} ${_sevBadgeMini(cur.level)}</div>
              <div class="sr-desc">${esc(it.desc)}</div>
            </div>
          </label>
          <div class="sr-ctrls">
            ${thHtml}
            <select class="sr-lvl-sel" onchange="onSubruleLevelChange('${it.id}', this.value)" title="Phân loại mức độ cảnh báo">${lvOpts}</select>
          </div>
        </div>`;
      }).join("")}</div>` : "";

      return `<div class="rg-card ${isOpen ? "open" : ""}">
        <div class="rg-hdr" onclick="toggleAlertGroupExpand('${grp.group_id}')">
          <div class="rg-hdr-l">
            <span class="rg-chev">${isOpen ? "▾" : "▸"}</span>
            <div>
              <div class="rg-title">${esc(grp.group_name)} <span class="bc-pill mono" style="margin-left:4px;">${enItems.length}/${items.length} bật</span></div>
              <div class="rg-desc">${esc(grp.group_desc)}</div>
            </div>
          </div>
          <div class="rg-hdr-r">
            <div class="rg-pills">${summaryPills}</div>
            <label class="tgl-sw" onclick="event.stopPropagation()" title="Bật / tắt cả nhóm">
              <input type="checkbox" ${anyOn ? "checked" : ""} onchange="toggleAlertGroupMaster(event,'${grp.group_id}',this.checked)">
              <span class="tgl-sl"></span>
            </label>
          </div>
        </div>
        ${subRowsHtml}
      </div>`;
    }).join("");

    rightHtml = `
      <div class="card">
        <div class="section-title">
          <span class="sec-title-l">Tùy chỉnh chống Spam, Khôi phục &amp; Giờ yên lặng ${infoBtn("Cơ chế phân loại & chống Spam", "<ul><li><b>Critical (Đỏ):</b> Sự cố khẩn cấp (mất thiết bị, rớt WAN/VPN, LOS quang, RAID lỗi...). Có thể xuyên qua Giờ yên lặng.</li><li><b>Warning (Vàng):</b> Cảnh báo cần theo dõi (tụt 100M, tải kênh RF cao, Volume sắp đầy...).</li><li><b>Auto (W/C):</b> Tự nâng từ Warning lên Critical khi vượt ngưỡng nặng (CPU/RAM ≥95%, NAS Volume ≥93%, SSL ≤7 ngày).</li></ul>")}</span>
        </div>
        <div class="form-grid">
          <div class="field">
            <label>Mức độ tối thiểu gửi Telegram</label>
            <select id="alMinLevel">
              <option value="warn" ${cfg.alert_min_level === "warn" ? "selected" : ""}>Warning + Critical (Gửi cả 2 mức)</option>
              <option value="crit" ${cfg.alert_min_level === "crit" ? "selected" : ""}>Chỉ gửi mức Critical (Nghiêm trọng)</option>
            </select>
          </div>
          <div class="field">
            <label>Số chu kỳ lỗi liên tiếp trước khi báo</label>
            <input id="alFailTh" type="number" min="1" max="10" value="${cfg.alert_fail_threshold}">
            <div class="field-hint">Khuyên dùng 2 để lọc nhiễu / nháy gói tạm thời.</div>
          </div>
          <div class="field">
            <label>Thời gian lặp lại (Cooldown — phút)</label>
            <input id="alCooldown" type="number" min="0" max="1440" value="${cfg.alert_cooldown_min}">
            <div class="field-hint">0 = chỉ báo 1 lần duy nhất cho đến khi khôi phục.</div>
          </div>
          <div class="field">
            <label>Thông báo phục hồi (Resolved)</label>
            <label class="dash-chk-lbl" style="margin-top:2px;">
              <input id="alSendRes" type="checkbox" ${cfg.alert_send_resolved ? "checked" : ""}>
              <span>Tự động báo xanh khi sự cố hết</span>
            </label>
          </div>
        </div>

        <div class="auto-box" style="margin-top:12px;">
          <div class="auto-box-title">
            <label style="display:inline-flex;align-items:center;gap:6px;cursor:pointer;">
              <input id="alQuietEn" type="checkbox" ${cfg.alert_quiet_enabled ? "checked" : ""}>
              <b>Khung giờ yên lặng (Quiet Hours)</b>
            </label>
          </div>
          <div class="form-grid">
            <div class="field"><label>Bắt đầu (HH:MM)</label><input id="alQuietStart" type="time" value="${esc(cfg.alert_quiet_start || "22:00")}"></div>
            <div class="field"><label>Kết thúc (HH:MM)</label><input id="alQuietEnd" type="time" value="${esc(cfg.alert_quiet_end || "07:00")}"></div>
            <div class="field">
              <label>Ngoại lệ khẩn cấp</label>
              <label class="dash-chk-lbl" style="margin-top:2px;">
                <input id="alQuietCrit" type="checkbox" ${cfg.alert_quiet_allow_crit ? "checked" : ""}>
                <span>Vẫn gửi Critical trong giờ yên lặng</span>
              </label>
            </div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="section-title">
          <span class="sec-title-l">Danh mục Luật cảnh báo chi tiết (Bấm nhóm để mở rộng phân loại &amp; tùy chỉnh)</span>
          <div style="display:flex;gap:6px;">
            <button class="btn btn-sm" onclick="expandAllAlertGroups(true)">Mở tất cả</button>
            <button class="btn btn-sm" onclick="expandAllAlertGroups(false)">Thu gọn</button>
          </div>
        </div>
        <div class="rg-list">${groupsHtml}</div>
        <div class="apply-bar" style="margin-top:14px;">
          <span style="font-size:12px;color:var(--muted);">Áp dụng đồng thời cấu hình chống spam, giờ yên lặng, phân loại mức độ và ngưỡng của toàn bộ 7 nhóm cảnh báo.</span>
          <button class="btn btn-primary" onclick="saveAlertRulesSettings()">Lưu cài đặt</button>
        </div>
      </div>`;
  }

  document.getElementById("mainContent").innerHTML = `
    <div class="alerts-shell">
      ${leftNavHtml}
      <div style="min-width:0;">
        ${muteBanner}${msgBox}
        ${rightHtml}
      </div>
    </div>`;
}

function _scrollToAlertMsg() {
  requestAnimationFrame(() => {
    const el = document.getElementById("alertsMsgBox");
    if (el) el.scrollIntoView({ behavior: "smooth", block: "center" });
    else window.scrollTo({ top: 0, behavior: "smooth" });
  });
}

async function saveTelegramSettings() {
  const payload = {
    tg_enabled: document.getElementById("alTgEnabled")?.checked,
    tg_bot_token: document.getElementById("alBotToken")?.value.trim(),
    tg_chat_id: document.getElementById("alChatId")?.value.trim(),
    tg_thread_id: document.getElementById("alThreadId")?.value.trim(),
    tg_site_prefix: document.getElementById("alPrefix")?.value.trim(),
    tg_web_url: document.getElementById("alWebUrl")?.value.trim(),
    tg_silent_warn: document.getElementById("alSilentWarn")?.checked,
  };
  try {
    const r = await api("/api/alerts/config", { method: "POST", body: JSON.stringify(payload) });
    alertsState.msg = r.message || "Đã lưu cài đặt Telegram."; alertsState.msgOk = true;
    await loadAlertsTab(true); _scrollToAlertMsg();
  } catch (e) { alertsState.msg = e.message; alertsState.msgOk = false; renderAlertsView(); _scrollToAlertMsg(); }
}

async function saveTelegramTemplates() {
  updateTgLivePreview();
  try {
    await api("/api/alerts/config", { method: "POST", body: JSON.stringify({ tg_tpl_alert: alertsState.draftAlertTpl, tg_tpl_resolved: alertsState.draftResTpl }) });
    alertsState.msg = "Đã lưu mẫu tin nhắn Telegram tùy chỉnh."; alertsState.msgOk = true;
    await loadAlertsTab(true); _scrollToAlertMsg();
  } catch (e) { alertsState.msg = e.message; alertsState.msgOk = false; renderAlertsView(); _scrollToAlertMsg(); }
}

async function sendTelegramTemplateTest() {
  updateTgLivePreview();
  const box = document.getElementById("tgTplTestOut");
  if (box) box.innerHTML = `<div class="note-strip">Đang gửi tin nhắn theo mẫu hiện tại lên Telegram...</div>`;
  const pk = alertsState.previewKind || "crit";
  const tpl = pk === "resolved" ? alertsState.draftResTpl : alertsState.draftAlertTpl;
  try {
    const r = await api("/api/alerts/test", { method: "POST", body: JSON.stringify({ custom_template: tpl, sample_kind: pk }) });
    if (box) box.innerHTML = r.ok ? `<div class="msg-ok">${esc(r.message)}</div>` : `<div class="msg-err">${esc(r.message || r.error)}</div>`;
  } catch (e) { if (box) box.innerHTML = `<div class="msg-err">${esc(e.message)}</div>`; }
}

async function clearTelegramToken() {
  if (!confirm("Xóa Bot Token đã lưu khỏi hệ thống?")) return;
  try {
    await api("/api/alerts/config", { method: "POST", body: JSON.stringify({ clear_bot_token: true, tg_enabled: false }) });
    alertsState.msg = "Đã xóa Bot Token."; alertsState.msgOk = true;
    await loadAlertsTab(true); _scrollToAlertMsg();
  } catch (e) { alertsState.msg = e.message; alertsState.msgOk = false; renderAlertsView(); _scrollToAlertMsg(); }
}

async function checkTelegramBotNow() {
  const box = document.getElementById("tgTestResult");
  if (box) box.innerHTML = `<div class="note-strip">Đang kết nối api.telegram.org/getMe...</div>`;
  try {
    const tok = document.getElementById("alBotToken")?.value.trim() || "";
    const r = await api("/api/alerts/check-bot", { method: "POST", body: JSON.stringify({ tg_bot_token: tok }) });
    if (box) box.innerHTML = r.ok ? `<div class="msg-ok">${esc(r.message)}</div>` : `<div class="msg-err">${esc(r.error || "Không kết nối được Bot.")}</div>`;
  } catch (e) { if (box) box.innerHTML = `<div class="msg-err">${esc(e.message)}</div>`; }
}

async function sendTelegramTestNow() {
  const box = document.getElementById("tgTestResult");
  if (box) box.innerHTML = `<div class="note-strip">Đang gửi tin nhắn thử tới Telegram...</div>`;
  try {
    const r = await api("/api/alerts/test", {
      method: "POST",
      body: JSON.stringify({
        tg_bot_token: document.getElementById("alBotToken")?.value.trim() || "",
        tg_chat_id: document.getElementById("alChatId")?.value.trim() || "",
        tg_thread_id: document.getElementById("alThreadId")?.value.trim() || "",
        tg_site_prefix: document.getElementById("alPrefix")?.value.trim() || "",
        tg_web_url: document.getElementById("alWebUrl")?.value.trim() || "",
      }),
    });
    if (box) box.innerHTML = r.ok ? `<div class="msg-ok">${esc(r.message)}</div>` : `<div class="msg-err">${esc(r.message || r.error)}</div>`;
  } catch (e) { if (box) box.innerHTML = `<div class="msg-err">${esc(e.message)}</div>`; }
}

async function saveAlertRulesSettings() {
  const payload = {
    alert_min_level: document.getElementById("alMinLevel")?.value || "warn",
    alert_fail_threshold: parseInt(document.getElementById("alFailTh")?.value || "2", 10),
    alert_cooldown_min: parseInt(document.getElementById("alCooldown")?.value || "60", 10),
    alert_send_resolved: !!document.getElementById("alSendRes")?.checked,
    alert_quiet_enabled: !!document.getElementById("alQuietEn")?.checked,
    alert_quiet_start: document.getElementById("alQuietStart")?.value || "22:00",
    alert_quiet_end: document.getElementById("alQuietEnd")?.value || "07:00",
    alert_quiet_allow_crit: !!document.getElementById("alQuietCrit")?.checked,
    subrules: alertsState.draftSubrules || {},
  };
  try {
    const r = await api("/api/alerts/config", { method: "POST", body: JSON.stringify(payload) });
    alertsState.msg = r.message || "Đã lưu cài đặt cảnh báo."; alertsState.msgOk = true;
    await loadAlertsTab(true); _scrollToAlertMsg();
  } catch (e) { alertsState.msg = e.message; alertsState.msgOk = false; renderAlertsView(); _scrollToAlertMsg(); }
}

async function setGlobalAlertMute(minutes) {
  try {
    await api("/api/alerts/mute-global", { method: "POST", body: JSON.stringify({ minutes }) });
    alertsState.msg = minutes > 0 ? `Đã bật chế độ Bảo trì (tạm dừng cảnh báo ${minutes} phút).` : "Đã tắt chế độ Bảo trì — cảnh báo hoạt động trở lại.";
    alertsState.msgOk = true;
    await loadAlertsTab(true); _scrollToAlertMsg();
  } catch (e) { alert(e.message); }
}

async function muteSingleAlertItem(key, minutes) {
  try {
    await api("/api/alerts/mute-item", { method: "POST", body: JSON.stringify({ alert_key: key, minutes }) });
    await loadAlertsTab(true);
  } catch (e) { alert(e.message); }
}

async function runAlertEvalNow() {
  try {
    const r = await api("/api/alerts/evaluate", { method: "POST", body: JSON.stringify({}) });
    alertsState.msg = `Đã đánh giá xong: ${r.active_conditions} điều kiện lỗi, gửi ${r.sent} thông báo Telegram.`;
    alertsState.msgOk = true;
    await loadAlertsTab(true); _scrollToAlertMsg();
  } catch (e) { alertsState.msg = e.message; alertsState.msgOk = false; renderAlertsView(); _scrollToAlertMsg(); }
}

async function clearAlertsHistoryNow() {
  if (!confirm("Xóa toàn bộ lịch sử nhật ký cảnh báo?")) return;
  try {
    await api("/api/alerts/clear-history", { method: "POST", body: JSON.stringify({}) });
    await loadAlertsTab(true);
  } catch (e) { alert(e.message); }
}
