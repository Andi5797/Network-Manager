/* Network Manager v3.2 — NetOps Toolbox (Route: /toolbox) */
let tbxState = { tool: "ping", presets: null, busy: false, lastOut: {} };

const TBX_TOOLS = [
  { id: "ping", name: "Ping Tức thì", desc: "Đo độ trễ RTT & mất gói tức thời từ server" },
  { id: "traceroute", name: "Traceroute", desc: "Truy vết đường đi gói tin qua từng Hop + PTR" },
  { id: "dns", name: "DNS Lookup", desc: "Tra cứu A / AAAA / PTR / MX / NS / TXT với DNS tùy chọn" },
  { id: "portscan", name: "Port Scanner", desc: "Kiểm tra cổng TCP mở, banner dịch vụ & TLS" },
  { id: "subnet", name: "Subnet Calculator", desc: "Tính CIDR, Wildcard, dải Host & chia Subnet con" },
  { id: "mac", name: "MAC OUI & SNMP", desc: "Tra hãng sản xuất MAC, tìm cổng Switch & test OID SNMP" },
];

async function loadToolboxTab() {
  if (!tbxState.presets) {
    try { tbxState.presets = await api("/api/toolbox/presets"); } catch (_) { tbxState.presets = { devices: [], arp_hosts: [] }; }
  }
  renderToolboxView();
}

function selectTbxTool(id) {
  tbxState.tool = id;
  renderToolboxView();
}

function _tbxDevQuickSelect(targetInputId) {
  const devs = (tbxState.presets?.devices || []).slice(0, 30);
  if (!devs.length) return "";
  return `<select onchange="if(this.value){document.getElementById('${targetInputId}').value=this.value;}" style="padding:6px 8px;border-radius:6px;font-size:12px;max-width:220px;">
    <option value="">— Chọn nhanh thiết bị —</option>
    ${devs.map(d => `<option value="${esc(d.ip)}">${esc(d.hostname)} (${esc(d.ip)})</option>`).join("")}
  </select>`;
}

function renderToolboxView() {
  const cur = TBX_TOOLS.find(t => t.id === tbxState.tool) || TBX_TOOLS[0];
  const navHtml = TBX_TOOLS.map(t => `<button class="tbx-nav-btn ${t.id === cur.id ? "active" : ""}" onclick="selectTbxTool('${t.id}')">${esc(t.name)}</button>`).join("");

  let panelHtml = "";
  if (cur.id === "ping") {
    panelHtml = `
      <div class="tbx-form-row">
        <div class="field" style="flex:1;min-width:200px;"><label>Host / IP *</label><input id="tbxPingHost" placeholder="1.1.1.1 hoặc 192.168.1.1" onkeydown="if(event.key==='Enter')runTbxPing()"></div>
        <div class="field" style="width:90px;"><label>Số gói</label><select id="tbxPingCnt"><option value="4" selected>4</option><option value="10">10</option><option value="20">20</option></select></div>
        <div class="field" style="width:105px;"><label>Kích thước</label><input id="tbxPingSize" type="number" value="56" min="16" max="1472"></div>
        ${_tbxDevQuickSelect("tbxPingHost")}
        <button class="btn btn-primary" onclick="runTbxPing()">Chạy Ping</button>
      </div>
      <div id="tbxResultArea">${tbxState.lastOut.ping || `<div class="dash-empty-box">Nhập IP hoặc Hostname rồi bấm <b>Chạy Ping</b>.</div>`}</div>`;
  } else if (cur.id === "traceroute") {
    panelHtml = `
      <div class="tbx-form-row">
        <div class="field" style="flex:1;min-width:220px;"><label>Host / IP đích *</label><input id="tbxTrHost" placeholder="8.8.8.8 hoặc vnexpress.net" onkeydown="if(event.key==='Enter')runTbxTrace()"></div>
        <div class="field" style="width:110px;"><label>Max Hops</label><input id="tbxTrHops" type="number" value="20" min="3" max="30"></div>
        ${_tbxDevQuickSelect("tbxTrHost")}
        <button class="btn btn-primary" onclick="runTbxTrace()">Chạy Traceroute</button>
      </div>
      <div id="tbxResultArea">${tbxState.lastOut.traceroute || `<div class="dash-empty-box">Truy vết từng chặng mạng (Hop) kèm phân giải PTR &amp; độ trễ.</div>`}</div>`;
  } else if (cur.id === "dns") {
    panelHtml = `
      <div class="tbx-form-row">
        <div class="field" style="flex:1;min-width:200px;"><label>Tên miền / IP (cho PTR) *</label><input id="tbxDnsQ" placeholder="google.com hoặc 8.8.8.8" onkeydown="if(event.key==='Enter')runTbxDns()"></div>
        <div class="field" style="width:100px;"><label>Loại bản ghi</label>
          <select id="tbxDnsType"><option>A</option><option>AAAA</option><option>PTR</option><option>MX</option><option>NS</option><option>TXT</option><option>CNAME</option><option>SOA</option></select>
        </div>
        <div class="field" style="width:165px;"><label>DNS Server (tùy chọn)</label><input id="tbxDnsSrv" placeholder="Mặc định / 8.8.8.8"></div>
        <button class="btn btn-primary" onclick="runTbxDns()">Tra cứu DNS</button>
      </div>
      <div class="tbx-preset-bar">
        <span style="font-size:11.5px;color:var(--muted);">DNS nhanh:</span>
        <button class="btn btn-sm" onclick="document.getElementById('tbxDnsSrv').value=''">Mặc định OS</button>
        <button class="btn btn-sm" onclick="document.getElementById('tbxDnsSrv').value='8.8.8.8'">Google (8.8.8.8)</button>
        <button class="btn btn-sm" onclick="document.getElementById('tbxDnsSrv').value='1.1.1.1'">Cloudflare (1.1.1.1)</button>
      </div>
      <div id="tbxResultArea">${tbxState.lastOut.dns || `<div class="dash-empty-box">Nhập tên miền hoặc IP (chọn loại PTR để tra ngược).</div>`}</div>`;
  } else if (cur.id === "portscan") {
    panelHtml = `
      <div class="tbx-form-row">
        <div class="field" style="flex:1;min-width:190px;"><label>Host / IP *</label><input id="tbxPsHost" placeholder="192.168.1.10" onkeydown="if(event.key==='Enter')runTbxPortScan()"></div>
        <div class="field" style="flex:1.4;min-width:220px;"><label>Danh sách cổng (tối đa 128 cổng)</label><input id="tbxPsPorts" value="22,80,443,445,3389,5000,5001,8006,8091"></div>
        ${_tbxDevQuickSelect("tbxPsHost")}
        <button class="btn btn-primary" onclick="runTbxPortScan()">Quét cổng TCP</button>
      </div>
      <div class="tbx-preset-bar">
        <span style="font-size:11.5px;color:var(--muted);">Profile cổng:</span>
        <button class="btn btn-sm" onclick="document.getElementById('tbxPsPorts').value='80,443,8080,8443,8091'">Web / Proxy</button>
        <button class="btn btn-sm" onclick="document.getElementById('tbxPsPorts').value='53,88,135,139,389,445,636,3389,5985'">Windows / AD</button>
        <button class="btn btn-sm" onclick="document.getElementById('tbxPsPorts').value='22,23,80,443,161,830,8443'">Thiết bị mạng</button>
        <button class="btn btn-sm" onclick="document.getElementById('tbxPsPorts').value='22,3306,5432,6379,5000,5001,8006,10050'">Linux / NAS / DB</button>
      </div>
      <div id="tbxResultArea">${tbxState.lastOut.portscan || `<div class="dash-empty-box">Chọn profile hoặc nhập danh sách cổng (vd: <span class="mono">22,80,443</span> hoặc <span class="mono">8000-8095</span>).</div>`}</div>`;
  } else if (cur.id === "subnet") {
    panelHtml = `
      <div class="tbx-form-row">
        <div class="field" style="flex:1;min-width:220px;"><label>Địa chỉ IP / CIDR *</label><input id="tbxSubCidr" value="192.168.10.0/22" placeholder="192.168.10.0/22" onkeydown="if(event.key==='Enter')runTbxSubnet()"></div>
        <div class="field" style="width:165px;"><label>Chia thành Subnet con</label>
          <select id="tbxSubSplit">
            <option value="">— Không chia —</option>
            <option value="24">/24 (254 host)</option><option value="25">/25 (126 host)</option>
            <option value="26">/26 (62 host)</option><option value="27">/27 (30 host)</option>
            <option value="28">/28 (14 host)</option><option value="29">/29 (6 host)</option><option value="30">/30 (2 host)</option>
          </select>
        </div>
        <button class="btn btn-primary" onclick="runTbxSubnet()">Tính Subnet</button>
      </div>
      <div id="tbxResultArea">${tbxState.lastOut.subnet || `<div class="dash-empty-box">Nhập dải mạng CIDR (vd <span class="mono">10.10.0.0/22</span>) để tính dải IP và chia VLAN con.</div>`}</div>`;
  } else if (cur.id === "mac") {
    panelHtml = `
      <div class="section-title" style="font-size:13px;"><span>1. Tra cứu hãng sản xuất MAC (Offline OUI) &amp; Vị trí Switch</span></div>
      <div class="tbx-form-row">
        <div class="field" style="flex:1;min-width:240px;"><label>Địa chỉ MAC *</label><input id="tbxMacIn" placeholder="00:11:32:aa:bb:cc hoặc 0011.32aa.bbcc" onkeydown="if(event.key==='Enter')runTbxMac()"></div>
        <button class="btn btn-primary" onclick="runTbxMac()">Tra cứu MAC</button>
      </div>
      <div id="tbxResultArea" style="margin-bottom:16px;">${tbxState.lastOut.mac || ""}</div>

      <div style="border-top:1px solid var(--border);padding-top:14px;">
        <div class="section-title" style="font-size:13px;"><span>2. Kiểm tra nhanh OID SNMP (SNMPv2c Quick Get / Walk)</span></div>
        <div class="tbx-form-row">
          <div class="field" style="width:165px;"><label>IP thiết bị *</label><input id="tbxSnmpIp" placeholder="192.168.1.1"></div>
          <div class="field" style="width:155px;"><label>Community *</label><input id="tbxSnmpComm" type="password" placeholder="public"></div>
          <div class="field" style="flex:1;min-width:210px;"><label>OID số *</label><input id="tbxSnmpOid" value=".1.3.6.1.2.1.1.1.0"></div>
          <div class="field" style="width:95px;"><label>Chế độ</label><select id="tbxSnmpMode"><option value="get">GET</option><option value="walk">WALK</option></select></div>
          <button class="btn btn-primary" onclick="runTbxSnmp()">Truy vấn</button>
        </div>
        <div class="tbx-preset-bar">
          <span style="font-size:11.5px;color:var(--muted);">OID hay dùng:</span>
          <button class="btn btn-sm" onclick="document.getElementById('tbxSnmpOid').value='.1.3.6.1.2.1.1.1.0';document.getElementById('tbxSnmpMode').value='get'">sysDescr</button>
          <button class="btn btn-sm" onclick="document.getElementById('tbxSnmpOid').value='.1.3.6.1.2.1.1.5.0';document.getElementById('tbxSnmpMode').value='get'">sysName</button>
          <button class="btn btn-sm" onclick="document.getElementById('tbxSnmpOid').value='.1.3.6.1.2.1.1.3.0';document.getElementById('tbxSnmpMode').value='get'">sysUpTime</button>
          <button class="btn btn-sm" onclick="document.getElementById('tbxSnmpOid').value='.1.3.6.1.2.1.31.1.1.1.1';document.getElementById('tbxSnmpMode').value='walk'">ifName (walk)</button>
        </div>
        <div id="tbxSnmpOut">${tbxState.lastOut.snmp || ""}</div>
      </div>`;
  }

  document.getElementById("mainContent").innerHTML = `
    <div class="tbx-shell">
      <div class="card" style="padding:10px;">
        <div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.5px;color:var(--muted);padding:4px 8px 8px;">Công cụ NetOps</div>
        <div class="tbx-menu">${navHtml}</div>
      </div>
      <div class="card">
        <div class="section-title">
          <span class="sec-title-l">${esc(cur.name)} ${infoBtn(cur.name, esc(cur.desc) + "<br><br>Mọi công cụ thực thi trực tiếp từ máy chủ Network Manager với cơ chế kiểm tra đầu vào an toàn.")}</span>
        </div>
        ${panelHtml}
      </div>
    </div>`;
}

function _setTbxLoading(areaId, text) {
  const el = document.getElementById(areaId);
  if (el) el.innerHTML = `<div class="note-strip">${esc(text)}</div>`;
}

async function runTbxPing() {
  const host = document.getElementById("tbxPingHost")?.value.trim();
  if (!host) { alert("Vui lòng nhập Host hoặc IP."); return; }
  _setTbxLoading("tbxResultArea", `Đang ping ${host}...`);
  try {
    const r = await api("/api/toolbox/ping", {
      method: "POST",
      body: JSON.stringify({ host, count: document.getElementById("tbxPingCnt")?.value || 4, size: document.getElementById("tbxPingSize")?.value || 56 }),
    });
    const s = r.stats || {};
    const html = `
      <div class="chart-kpi-row">
        <div class="ckpi"><div class="ckpi-lbl">Phản hồi</div><div class="ckpi-val" style="color:${s.loss_pct > 0 ? "var(--warn-txt)" : "var(--active-txt)"};">${s.received}/${s.transmitted}</div><div class="ckpi-sub">Loss: ${s.loss_pct}%</div></div>
        <div class="ckpi"><div class="ckpi-lbl">RTT Min</div><div class="ckpi-val">${s.min_ms !== null ? s.min_ms + " ms" : "—"}</div></div>
        <div class="ckpi"><div class="ckpi-lbl">RTT Trung bình</div><div class="ckpi-val" style="color:#73BF69;">${s.avg_ms !== null ? s.avg_ms + " ms" : "—"}</div></div>
        <div class="ckpi"><div class="ckpi-lbl">RTT Max / Mdev</div><div class="ckpi-val">${s.max_ms !== null ? s.max_ms + " ms" : "—"}</div><div class="ckpi-sub">Jitter: ${s.mdev_ms !== null ? s.mdev_ms + " ms" : "—"}</div></div>
      </div>
      <div class="tbx-term">${esc(r.raw)}</div>`;
    tbxState.lastOut.ping = html;
    document.getElementById("tbxResultArea").innerHTML = html;
  } catch (e) { document.getElementById("tbxResultArea").innerHTML = `<div class="alert-box">${esc(e.message)}</div>`; }
}

async function runTbxTrace() {
  const host = document.getElementById("tbxTrHost")?.value.trim();
  if (!host) { alert("Vui lòng nhập Host hoặc IP đích."); return; }
  _setTbxLoading("tbxResultArea", `Đang chạy traceroute tới ${host} (có thể mất 5–20 giây)...`);
  try {
    const r = await api("/api/toolbox/traceroute", { method: "POST", body: JSON.stringify({ host, max_hops: document.getElementById("tbxTrHops")?.value || 20 }) });
    const maxMs = Math.max(1, ...(r.hops || []).map(h => h.avg_ms || 0));
    const rows = (r.hops || []).map(h => {
      const pct = h.avg_ms !== null ? Math.min(100, Math.round((h.avg_ms / maxMs) * 100)) : 0;
      const barCol = h.avg_ms >= 150 ? "#F2495C" : (h.avg_ms >= 60 ? "#FF9830" : "#73BF69");
      return `<tr>
        <td class="mono" style="width:42px;"><b>${h.hop}</b></td>
        <td class="mono">${esc(h.ip)}</td>
        <td style="font-size:11.6px;color:var(--muted);">${esc(h.hostname || "—")}</td>
        <td class="mono">${h.avg_ms !== null ? h.avg_ms + " ms" : "*"}</td>
        <td style="min-width:130px;"><div class="bar-bg"><div class="bar-fill" style="width:${pct}%;background:${barCol};"></div></div></td>
      </tr>`;
    }).join("");
    const html = `
      <div class="tbl-wrap">${rows ? `<table><thead><tr><th>Hop</th><th>Địa chỉ IP</th><th>Hostname (PTR)</th><th>RTT TB</th><th>Biểu đồ độ trễ</th></tr></thead><tbody>${rows}</tbody></table>` : ""}</div>
      <details class="adv-details" style="margin-top:10px;"><summary>Xem kết quả thô (${esc(r.tool)})</summary><div class="tbx-term" style="margin-top:6px;">${esc(r.raw)}</div></details>`;
    tbxState.lastOut.traceroute = html;
    document.getElementById("tbxResultArea").innerHTML = html;
  } catch (e) { document.getElementById("tbxResultArea").innerHTML = `<div class="alert-box">${esc(e.message)}</div>`; }
}

async function runTbxDns() {
  const query = document.getElementById("tbxDnsQ")?.value.trim();
  if (!query) { alert("Vui lòng nhập tên miền hoặc IP."); return; }
  _setTbxLoading("tbxResultArea", `Đang truy vấn DNS cho ${query}...`);
  try {
    const r = await api("/api/toolbox/dns", {
      method: "POST",
      body: JSON.stringify({ query, qtype: document.getElementById("tbxDnsType")?.value || "A", server: document.getElementById("tbxDnsSrv")?.value.trim() || "" }),
    });
    const rows = (r.records || []).map(rec => `<tr><td class="mono">${esc(rec.name)}</td><td class="mono">${esc(rec.ttl)}</td><td><span class="badge b-info">${esc(rec.type)}</span></td><td class="mono"><b>${esc(rec.value)}</b></td></tr>`).join("");
    const html = `
      <div style="font-size:12px;color:var(--muted);margin-bottom:8px;">DNS Server: <b class="mono">${esc(r.server)}</b> · Thời gian: <b class="mono">${r.elapsed_ms} ms</b> · Tìm thấy: <b>${(r.records || []).length}</b> bản ghi</div>
      <div class="tbl-wrap">${rows ? `<table><thead><tr><th>Tên</th><th>TTL</th><th>Loại</th><th>Giá trị</th></tr></thead><tbody>${rows}</tbody></table>` : `<div class="note-strip">Không có bản ghi ${esc(r.qtype)} nào cho ${esc(r.query)}.</div>`}</div>
      <div class="tbx-term">${esc(r.raw)}</div>`;
    tbxState.lastOut.dns = html;
    document.getElementById("tbxResultArea").innerHTML = html;
  } catch (e) { document.getElementById("tbxResultArea").innerHTML = `<div class="alert-box">${esc(e.message)}</div>`; }
}

async function runTbxPortScan() {
  const host = document.getElementById("tbxPsHost")?.value.trim();
  const ports = document.getElementById("tbxPsPorts")?.value.trim();
  if (!host || !ports) { alert("Vui lòng nhập Host và danh sách cổng."); return; }
  _setTbxLoading("tbxResultArea", `Đang quét cổng TCP trên ${host}...`);
  try {
    const r = await api("/api/toolbox/portscan", { method: "POST", body: JSON.stringify({ host, ports }) });
    const rows = (r.results || []).map(x => `<tr>
      <td class="mono"><b>${x.port}</b></td>
      <td>${x.open ? '<span class="badge b-active">OPEN</span>' : '<span class="badge b-unused">CLOSED</span>'}</td>
      <td>${esc(x.service)}</td>
      <td class="mono">${x.rtt_ms !== null ? x.rtt_ms + " ms" : "—"}</td>
      <td class="mono" style="font-size:11.3px;color:var(--muted);">${esc(x.banner || "—")}</td>
    </tr>`).join("");
    const html = `
      <div style="font-size:12px;color:var(--muted);margin-bottom:8px;">Đích: <b class="mono">${esc(r.target)}</b> (${esc(r.resolved_ip)}) · Mở: <b style="color:var(--active-txt);">${r.open_count}</b>/${r.scanned} cổng · Thời gian: <b class="mono">${r.elapsed_ms} ms</b></div>
      <div class="tbl-wrap"><table><thead><tr><th>Port</th><th>Trạng thái</th><th>Dịch vụ</th><th>RTT</th><th>Banner / TLS</th></tr></thead><tbody>${rows}</tbody></table></div>`;
    tbxState.lastOut.portscan = html;
    document.getElementById("tbxResultArea").innerHTML = html;
  } catch (e) { document.getElementById("tbxResultArea").innerHTML = `<div class="alert-box">${esc(e.message)}</div>`; }
}

async function runTbxSubnet() {
  const cidr = document.getElementById("tbxSubCidr")?.value.trim();
  if (!cidr) { alert("Vui lòng nhập địa chỉ CIDR."); return; }
  const split = document.getElementById("tbxSubSplit")?.value || "";
  try {
    const r = await api("/api/toolbox/subnet", { method: "POST", body: JSON.stringify({ cidr, split_prefix: split ? parseInt(split, 10) : null }) });
    const spHtml = (r.splits || []).length ? `
      <div class="section-title" style="margin-top:14px;font-size:13px;"><span>Danh sách Subnet con (${r.splits.length} dải)</span></div>
      <div class="tbl-wrap"><table><thead><tr><th>#</th><th>Subnet CIDR</th><th>Dải IP khả dụng</th><th>Broadcast</th><th>Số Host</th></tr></thead><tbody>
        ${r.splits.map((s, i) => `<tr><td class="mono">${i + 1}</td><td class="mono"><b>${esc(s.cidr)}</b></td><td class="mono">${esc(s.range)}</td><td class="mono">${esc(s.broadcast)}</td><td class="mono">${s.usable}</td></tr>`).join("")}
      </tbody></table></div>` : "";
    const html = `
      <div class="detail-grid">
        <div class="dt-box"><div class="dt-label">Network CIDR</div><div class="dt-val mono">${esc(r.cidr)}</div><div class="dt-sub">Class ${esc(r.ip_class)} · ${r.is_private ? "Private RFC1918" : "Public"}</div></div>
        <div class="dt-box"><div class="dt-label">Dải IP khả dụng</div><div class="dt-val mono" style="color:var(--active-txt);">${esc(r.first_usable)} – ${esc(r.last_usable)}</div><div class="dt-sub">${r.usable_hosts.toLocaleString("vi-VN")} host / ${r.total_addresses.toLocaleString("vi-VN")} IP</div></div>
        <div class="dt-box"><div class="dt-label">Subnet Mask</div><div class="dt-val mono">${esc(r.netmask)}</div><div class="dt-sub">Wildcard: ${esc(r.wildcard)}</div></div>
        <div class="dt-box"><div class="dt-label">Broadcast</div><div class="dt-val mono">${esc(r.broadcast)}</div><div class="dt-sub">IP nhập: ${esc(r.ip)}</div></div>
      </div>
      <div class="note-strip mono" style="font-size:11.3px;">IP Binary: &nbsp;&nbsp;${esc(r.binary_ip)}<br>Mask Binary: ${esc(r.binary_mask)}</div>
      ${spHtml}`;
    tbxState.lastOut.subnet = html;
    document.getElementById("tbxResultArea").innerHTML = html;
  } catch (e) { document.getElementById("tbxResultArea").innerHTML = `<div class="alert-box">${esc(e.message)}</div>`; }
}


async function runTbxMac() {
  const mac = document.getElementById("tbxMacIn")?.value.trim();
  if (!mac) { alert("Vui lòng nhập địa chỉ MAC."); return; }
  try {
    const r = await api("/api/toolbox/mac", { method: "POST", body: JSON.stringify({ mac }) });
    const locs = (r.switch_locations || []).map(l => `<tr style="cursor:pointer;" onclick="jumpToDiagPort(${l.id},'switch',${l.if_index})">
      <td><b>${esc(l.hostname)}</b> (${esc(l.location || "—")})</td>
      <td class="mono" style="color:var(--accent);font-weight:700;">${esc(l.port_name)} ${l.is_uplink ? '<span class="badge b-info">Uplink</span>' : ""}</td>
      <td class="mono">VLAN ${l.vlan}</td>
      <td class="mono">${esc(l.ip || "—")}</td>
    </tr>`).join("");
    const html = `
      <div class="detail-grid" style="margin-bottom:10px;">
        <div class="dt-box"><div class="dt-label">MAC chuẩn hóa</div><div class="dt-val mono">${esc(r.mac)}</div><div class="dt-sub">OUI: ${esc(r.oui)}</div></div>
        <div class="dt-box"><div class="dt-label">Hãng sản xuất (OUI Offline)</div><div class="dt-val" style="color:var(--active-txt);">${esc(r.vendor)}</div></div>
        <div class="dt-box"><div class="dt-label">IP trong bảng ARP</div><div class="dt-val mono">${(r.arp_entries || []).map(a => esc(a.ip)).join(", ") || "Không thấy trong ARP"}</div></div>
      </div>
      ${locs ? `<div class="tbl-wrap"><table><thead><tr><th>Switch</th><th>Cổng</th><th>VLAN</th><th>IP</th></tr></thead><tbody>${locs}</tbody></table></div>` : `<div style="font-size:12px;color:var(--muted);">Chưa thấy MAC này trong bảng MAC của các Switch đang giám sát.</div>`}`;
    tbxState.lastOut.mac = html;
    document.getElementById("tbxResultArea").innerHTML = html;
  } catch (e) { document.getElementById("tbxResultArea").innerHTML = `<div class="alert-box">${esc(e.message)}</div>`; }
}

async function runTbxSnmp() {
  const ip = document.getElementById("tbxSnmpIp")?.value.trim();
  const community = document.getElementById("tbxSnmpComm")?.value.trim();
  const oid = document.getElementById("tbxSnmpOid")?.value.trim();
  const mode = document.getElementById("tbxSnmpMode")?.value || "get";
  if (!ip || !community) { alert("Vui lòng nhập IP và SNMP Community."); return; }
  _setTbxLoading("tbxSnmpOut", `Đang chạy SNMP ${mode.toUpperCase()} tới ${ip}...`);
  try {
    const r = await api("/api/toolbox/snmp", { method: "POST", body: JSON.stringify({ ip, community, oid, mode }) });
    const rows = (r.rows || []).map(x => `<tr><td class="mono" style="font-size:11.3px;">${esc(x.oid)}</td><td><span class="bc-pill">${esc(x.type || "—")}</span></td><td class="mono" style="font-size:11.5px;">${esc(x.value)}</td></tr>`).join("");
    const html = `<div style="font-size:11.8px;color:var(--muted);margin-bottom:6px;">Phản hồi ${r.count} dòng trong <b class="mono">${r.elapsed_ms} ms</b></div>
      <div class="tbl-wrap" style="max-height:300px;overflow:auto;"><table><thead><tr><th>OID</th><th>Kiểu</th><th>Giá trị</th></tr></thead><tbody>${rows || '<tr><td colspan="3">Không có dữ liệu.</td></tr>'}</tbody></table></div>`;
    tbxState.lastOut.snmp = html;
    document.getElementById("tbxSnmpOut").innerHTML = html;
  } catch (e) { document.getElementById("tbxSnmpOut").innerHTML = `<div class="alert-box">${esc(e.message)}</div>`; }
}
