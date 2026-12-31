/* Network Manager v3.1 — Modern Dark/Light Topology Map Engine (Pure SVG, Offline) */
let topoLabelMode = "smart"; // "smart" (Backbone/WAN/Lỗi + hover) | "all" | "hover"
let topoHoverLink = null;

function topoToast(msg) {
  const el = document.getElementById("topoToast");
  if (!el) return;
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(topoToastTimer);
  topoToastTimer = setTimeout(() => el.classList.remove("show"), 2100);
}

function topoVisibleNodes() {
  if (!topoData) return [];
  return (topoData.nodes || []).filter(n => !n.hidden && (topoShowWan || n.role !== "wan") && (topoShowAp || n.role !== "ap") && (topoShowNas || n.role !== "nas"));
}
function topoVisibleLinks() {
  if (!topoData) return [];
  const visKeys = new Set(topoVisibleNodes().map(n => n.key));
  return (topoData.links || []).filter(l => !l.hidden && visKeys.has(l.src_key) && visKeys.has(l.dst_key));
}
function topoNodeZone(n) {
  if (n.role === "wan") return "WAN / ISP";
  return (n.zone_override || n.location || "Chưa phân tầng").trim() || "Chưa phân tầng";
}
function topoTierRank(t) {
  return ({ firewall: 0, core: 1, dist: 2, access: 3, nas: 3, ap: 4, wan: 5 })[t] ?? 3;
}
function topoLinkColor(l) {
  if (l.status === "down") return "#F2495C";
  if (l.status === "degraded") return "#FF9830";
  if (l.status === "up") return l.util_pct >= 75 ? "#FF9830" : "#73BF69";
  return "#64748b";
}
function topoLinkWidth(l) {
  if (l.speed_mbps >= 10000) return 3.0;
  if (l.speed_mbps >= 4000) return 2.5;
  if (l.speed_mbps >= 1000) return 1.9;
  return 1.6;
}
function topoSpeedShort(mbps) {
  if (!mbps || mbps <= 0) return "";
  return mbps >= 1000 ? `${(mbps / 1000).toFixed(mbps % 1000 === 0 ? 0 : 1)}G` : `${mbps}M`;
}
function topoFmtBpsShort(bps) {
  const v = Number(bps || 0);
  if (v <= 0) return "0 bps";
  if (v >= 1e9) return (v / 1e9).toFixed(2) + " Gbps";
  if (v >= 1e6) return (v / 1e6).toFixed(2) + " Mbps";
  if (v >= 1e3) return (v / 1e3).toFixed(1) + " Kbps";
  return v + " bps";
}
function topoRoleAccent(n) {
  if (n.tier === "firewall") return "#F2495C";
  if (n.tier === "core") return "#38BDF8";
  if (n.tier === "dist") return "#5794F2";
  if (n.tier === "ap") return "#73BF69";
  if (n.tier === "nas") return "#B877D9";
  if (n.tier === "wan") return "#38BDF8";
  return "#94A3B8";
}

function cycleTopoLabelMode() {
  const order = ["smart", "all", "hover"];
  topoLabelMode = order[(order.indexOf(topoLabelMode) + 1) % order.length];
  renderTopologyShell();
  renderTopoGraphLayers();
}
function topoLabelModeText() {
  return topoLabelMode === "smart" ? "Nhãn: Gọn" : (topoLabelMode === "all" ? "Nhãn: Đủ" : "Nhãn: Hover");
}

function computeTopoPositions(forceReset = false) {
  const nodes = topoVisibleNodes();
  const links = topoVisibleLinks();
  const adj = {};
  nodes.forEach(n => adj[n.key] = []);
  links.forEach(l => {
    if (adj[l.src_key] && adj[l.dst_key]) {
      adj[l.src_key].push(l.dst_key);
      adj[l.dst_key].push(l.src_key);
    }
  });

  const saved = {};
  if (!forceReset) {
    nodes.forEach(n => {
      if (n.has_pos && Number.isFinite(Number(n.x)) && Number.isFinite(Number(n.y))) {
        saved[n.key] = { x: Number(n.x), y: Number(n.y) };
      }
    });
  }
  const pos = { ...saved };

  const lanNodes = nodes.filter(n => n.role !== "wan");
  const wanNodes = nodes.filter(n => n.role === "wan");
  const missingLan = lanNodes.filter(n => !pos[n.key]);
  const missingWan = wanNodes.filter(n => !pos[n.key]);

  if (missingLan.length) {
    const byZone = {};
    lanNodes.forEach(n => {
      const z = topoNodeZone(n);
      (byZone[z] = byZone[z] || []).push(n);
    });
    const zoneNames = Object.keys(byZone).sort((a, b) => {
      const ra = Math.min(...byZone[a].map(x => topoTierRank(x.tier)));
      const rb = Math.min(...byZone[b].map(x => topoTierRank(x.tier)));
      if (ra !== rb) return ra - rb;
      return b.localeCompare(a, "vi");
    });

    let cursorY = 120;
    const X_STEP = 235, Y_STEP = 185, ZONE_GAP = 145, MAX_PER_ROW = 6;

    zoneNames.forEach(zn => {
      const zNodes = byZone[zn];
      const zSaved = zNodes.filter(n => pos[n.key]);
      const zNew = zNodes.filter(n => !pos[n.key]);
      if (!zNew.length) {
        const maxY = Math.max(...zSaved.map(n => pos[n.key].y));
        cursorY = Math.max(cursorY, maxY + ZONE_GAP + 130);
        return;
      }

      if (zSaved.length) {
        const minX = Math.min(...zSaved.map(n => pos[n.key].x));
        const maxY = Math.max(...zSaved.map(n => pos[n.key].y));
        zNew.sort((a, b) => topoTierRank(a.tier) - topoTierRank(b.tier) || a.hostname.localeCompare(b.hostname, "vi"));
        zNew.forEach((n, idx) => {
          const r = Math.floor(idx / MAX_PER_ROW), c = idx % MAX_PER_ROW;
          pos[n.key] = { x: Math.round(minX + c * X_STEP), y: Math.round(maxY + Y_STEP * (r + 1)) };
        });
        const newMaxY = Math.max(...zNodes.map(n => pos[n.key].y));
        cursorY = Math.max(cursorY, newMaxY + ZONE_GAP + 130);
        return;
      }

      const rows = { 0: [], 1: [], 2: [], 3: [], 4: [] };
      zNew.forEach(n => { rows[Math.min(4, topoTierRank(n.tier))].push(n); });
      const activeRanks = [0, 1, 2, 3, 4].filter(r => rows[r].length > 0);
      let rowY = cursorY;

      activeRanks.forEach(rk => {
        const rowArr = rows[rk];
        rowArr.sort((a, b) => {
          const ax = (adj[a.key] || []).filter(k => pos[k]).map(k => pos[k].x);
          const bx = (adj[b.key] || []).filter(k => pos[k]).map(k => pos[k].x);
          const av = ax.length ? ax.reduce((s, v) => s + v, 0) / ax.length : null;
          const bv = bx.length ? bx.reduce((s, v) => s + v, 0) / bx.length : null;
          if (av !== null && bv !== null && Math.abs(av - bv) > 1) return av - bv;
          if (av !== null && bv === null) return -1;
          if (bv !== null && av === null) return 1;
          return a.hostname.localeCompare(b.hostname, "vi");
        });

        let centerX = 640;
        const parentXs = [];
        rowArr.forEach(n => {
          (adj[n.key] || []).forEach(pk => {
            if (pos[pk] && pos[pk].y < rowY) parentXs.push(pos[pk].x);
          });
        });
        if (parentXs.length) centerX = parentXs.reduce((s, v) => s + v, 0) / parentXs.length;

        const stepX = rk <= 2 ? 290 : X_STEP;
        const chunks = [];
        for (let i = 0; i < rowArr.length; i += MAX_PER_ROW) chunks.push(rowArr.slice(i, i + MAX_PER_ROW));
        chunks.forEach((chunk, ci) => {
          const totalW = (chunk.length - 1) * stepX;
          chunk.forEach((n, i) => {
            pos[n.key] = {
              x: Math.round(centerX - totalW / 2 + i * stepX),
              y: Math.round(rowY + ci * 150),
            };
          });
        });
        rowY += (chunks.length - 1) * 150 + Y_STEP;
      });
      cursorY = rowY - Y_STEP + ZONE_GAP + 140;
    });

    const allLanX = lanNodes.filter(n => pos[n.key]).map(n => pos[n.key].x);
    if (allLanX.length) {
      const minX = Math.min(...allLanX);
      if (minX < 180) {
        const shift = 180 - minX;
        lanNodes.forEach(n => { if (pos[n.key] && !saved[n.key]) pos[n.key].x += shift; });
      }
    }
  }

  if (missingWan.length) {
    const lanMaxX = lanNodes.length ? Math.max(...lanNodes.filter(n => pos[n.key]).map(n => pos[n.key].x)) : 640;
    const wanX = lanMaxX + 360;
    const fw = lanNodes.find(n => n.role === "gateway" && pos[n.key]);
    const centerY = fw ? pos[fw.key].y + 80 : 240;
    const wanStep = 132;
    missingWan.sort((a, b) => (a.port_alias || a.port_name || a.hostname).localeCompare(b.port_alias || b.port_name || b.hostname, "vi"));
    const totalH = (missingWan.length - 1) * wanStep;
    missingWan.forEach((wn, i) => {
      pos[wn.key] = { x: Math.round(wanX), y: Math.round(Math.max(105, centerY - totalH / 2 + i * wanStep)) };
    });
  }

  topoPos = pos;
}

function computeTopoZones() {
  const nodes = topoVisibleNodes();
  const byZone = {};
  nodes.forEach(n => {
    const p = topoPos[n.key];
    if (!p) return;
    const z = topoNodeZone(n);
    (byZone[z] = byZone[z] || []).push({ n, p });
  });
  const zones = [];
  Object.keys(byZone).forEach(zn => {
    const items = byZone[zn];
    const isWan = zn === "WAN / ISP";
    const padX = isWan ? 105 : 120;
    const padTop = 88, padBot = 82;
    const minX = Math.min(...items.map(i => i.p.x)) - padX;
    const maxX = Math.max(...items.map(i => i.p.x)) + padX;
    const minY = Math.min(...items.map(i => i.p.y)) - padTop;
    const maxY = Math.max(...items.map(i => i.p.y)) + padBot;
    zones.push({ name: zn, isWan, count: items.length, x: minX, y: minY, w: Math.max(210, maxX - minX), h: Math.max(150, maxY - minY) });
  });
  return zones;
}

function topoClip(s, maxLen = 44) {
  const txt = String(s || "");
  return txt.length > maxLen ? (txt.slice(0, maxLen - 1) + "…") : txt;
}

function buildLinkCardLines(l) {
  const line1 = topoClip(l.label + (l.speed_mbps ? ` · ${topoSpeedShort(l.speed_mbps)}` : ""), 42);
  const lines = [{ text: line1, kind: "title" }];

  if (topoShowMembers && l.is_lag && !l.is_wan) {
    const ms = String(l.member_compact_src || "").trim();
    const md = String(l.member_compact_dst || "").trim();
    let memLine = "";
    if (ms && md) memLine = `${ms} ↔ ${md}`;
    else if (ms) memLine = `${l.src_port}: ${ms}`;
    else if (md) memLine = `${l.dst_port}: ${md}`;
    if (memLine) lines.push({ text: topoClip(memLine, 44), kind: "members" });
  }

  if (topoShowBw && l.status === "up") {
    lines.push({ text: `↓${topoFmtBpsShort(l.in_bps)}  ↑${topoFmtBpsShort(l.out_bps)}`, kind: "bw" });
  } else if (l.status === "down") {
    lines.push({ text: "LINK DOWN", kind: "down" });
  }
  return lines;
}

function _isLeafLink(l, nodesMap) {
  const a = nodesMap[l.src_key], b = nodesMap[l.dst_key];
  if (!a || !b) return false;
  return a.role === "ap" || b.role === "ap" || a.role === "nas" || b.role === "nas";
}

function computeLinkGeometry(links, nodes = [], visibleLabelKeys = null) {
  const geom = {};
  const labelItems = [];
  const outBySrc = {};
  links.forEach(l => { (outBySrc[l.src_key] = outBySrc[l.src_key] || []).push(l); });

  const nodeObstacles = nodes.filter(n => topoPos[n.key]).map(n => {
    const p = topoPos[n.key];
    const nw = Math.max(94, Math.max(n.hostname.length * 6.0, (n.ip || "").length * 5.4) + 20);
    return { x: p.x, y: p.y + 8, w: nw + 10, h: 104 };
  });

  links.forEach(l => {
    const a = topoPos[l.src_key], b = topoPos[l.dst_key];
    if (!a || !b) return;
    const dx = b.x - a.x, dy = b.y - a.y;
    const dist = Math.hypot(dx, dy) || 1;
    let cx = (a.x + b.x) / 2, cy = (a.y + b.y) / 2;
    let pathD;
    if (topoCurved) {
      const nx = -dy / dist, ny = dx / dist;
      const curveAmt = Math.min(34, dist * 0.09);
      cx = (a.x + b.x) / 2 + nx * curveAmt;
      cy = (a.y + b.y) / 2 + ny * curveAmt;
      pathD = `M ${a.x} ${a.y} Q ${cx.toFixed(1)} ${cy.toFixed(1)} ${b.x} ${b.y}`;
    } else {
      pathD = `M ${a.x} ${a.y} L ${b.x} ${b.y}`;
    }

    let t = 0.5;
    if (!l.is_wan) {
      const sibs = outBySrc[l.src_key] || [];
      if (sibs.length >= 3) {
        const idx = sibs.indexOf(l);
        t = dy > 100 ? (0.56 + (idx % 2 === 0 ? -0.05 : 0.06)) : (0.48 + (idx % 2 === 0 ? -0.05 : 0.05));
      } else if (dy > 140) {
        t = 0.54;
      }
    }
    const lx = topoCurved ? ((1 - t) * (1 - t) * a.x + 2 * (1 - t) * t * cx + t * t * b.x) : (a.x + dx * t);
    const ly = topoCurved ? ((1 - t) * (1 - t) * a.y + 2 * (1 - t) * t * cy + t * t * b.y) : (a.y + dy * t);

    const lines = buildLinkCardLines(l);
    const maxChars = Math.max(...lines.map(x => x.text.length), 10);
    const w = Math.max(114, Math.min(310, Math.ceil(maxChars * 5.85 + 22)));
    const h = lines.length === 3 ? 44 : (lines.length === 2 ? 32 : 20);
    geom[l.link_key] = { pathD, a, b, lx, ly, w, h, lines };
    if (!visibleLabelKeys || visibleLabelKeys.has(l.link_key)) {
      labelItems.push({ key: l.link_key, x: lx, y: ly, w, h });
    }
  });

  for (let iter = 0; iter < 22; iter++) {
    let moved = false;
    for (let i = 0; i < labelItems.length; i++) {
      const A = labelItems[i];
      for (let j = i + 1; j < labelItems.length; j++) {
        const B = labelItems[j];
        const ox = (A.w / 2 + B.w / 2 + 8) - Math.abs(A.x - B.x);
        const oy = (A.h / 2 + B.h / 2 + 7) - Math.abs(A.y - B.y);
        if (ox > 0 && oy > 0) {
          moved = true;
          if (oy <= ox) {
            const s = A.y <= B.y ? -1 : 1;
            A.y += s * (oy / 2 + 0.6); B.y -= s * (oy / 2 + 0.6);
          } else {
            const s = A.x <= B.x ? -1 : 1;
            A.x += s * (ox / 2 + 0.6); B.x -= s * (ox / 2 + 0.6);
          }
        }
      }
      for (let k = 0; k < nodeObstacles.length; k++) {
        const N = nodeObstacles[k];
        const ox = (A.w / 2 + N.w / 2 + 6) - Math.abs(A.x - N.x);
        const oy = (A.h / 2 + N.h / 2 + 6) - Math.abs(A.y - N.y);
        if (ox > 0 && oy > 0) {
          moved = true;
          const s = A.y >= N.y ? 1 : -1;
          if (oy <= ox * 1.4) A.y += s * (oy + 1.0);
          else A.x += (A.x >= N.x ? 1 : -1) * (ox + 1.0);
        }
      }
    }
    if (!moved) break;
  }
  labelItems.forEach(it => { geom[it.key].lx = it.x; geom[it.key].ly = it.y; });
  return geom;
}

/* ==================== MODERN FLAT VECTOR HARDWARE ICONS (1.38x) ==================== */
function topoNodeIconSvg(n) {
  const stDot = n.status === "ok" ? "#22c55e" : (n.status === "error" ? "#ef4444" : "#64748b");
  let inner = "";
  if (n.tier === "firewall") {
    inner = `<g filter="url(#nodeShadow)" transform="translate(-30,-27)">
      <rect x="3" y="8" width="54" height="36" rx="8" fill="url(#fwCardGrad)" stroke="#ef4444" stroke-opacity="0.72" stroke-width="1.2"/>
      <path d="M30 14l11 4.2v7.6c0 6.8-4.7 12.2-11 14.2-6.3-2-11-7.4-11-14.2v-7.6L30 14z" fill="rgba(239,68,68,0.18)" stroke="#fca5a5" stroke-width="1.35" stroke-linejoin="round"/>
      <path d="M30 20c-1.8 3.2-4.8 4.4-4.8 7.8 0 2.7 2.1 4.7 4.8 4.7s4.8-2 4.8-4.7c0-2.4-1.6-3.9-2.3-5.2-.6 1.5-1.5 2-2.1 1.1.5-1.2.4-2.4-.4-3.7z" fill="url(#fwFlameOut)"/>
      <circle cx="51" cy="14" r="3.4" fill="${stDot}" stroke="#141820" stroke-width="1.1"/>
    </g>`;
  } else if (n.tier === "ap") {
    inner = `<g filter="url(#nodeShadow)" transform="translate(-24,-24)">
      <circle cx="24" cy="24" r="20" fill="url(#apBodyGrad)" stroke="#334155" stroke-width="1.3"/>
      <circle cx="24" cy="24" r="14.5" fill="none" stroke="#10b981" stroke-opacity="0.30" stroke-width="3.2"/>
      <circle cx="24" cy="24" r="11.2" fill="none" stroke="#34d399" stroke-width="1.5"/>
      <circle cx="24" cy="24" r="3.3" fill="#34d399"/>
      <circle cx="38" cy="11" r="3.4" fill="${stDot}" stroke="#141820" stroke-width="1.1"/>
    </g>`;
  } else if (n.tier === "nas") {
    inner = `<g filter="url(#nodeShadow)" transform="translate(-27,-24)">
      <rect x="3" y="4" width="48" height="36" rx="7" fill="url(#nasBodyGrad)" stroke="#8b5cf6" stroke-opacity="0.68" stroke-width="1.2"/>
      <rect x="9" y="10" width="7" height="24" rx="1.5" fill="#1e1b4b" stroke="#6366f1" stroke-width="0.9"/>
      <rect x="18" y="10" width="7" height="24" rx="1.5" fill="#1e1b4b" stroke="#6366f1" stroke-width="0.9"/>
      <rect x="27" y="10" width="7" height="24" rx="1.5" fill="#1e1b4b" stroke="#6366f1" stroke-width="0.9"/>
      <rect x="36" y="10" width="7" height="24" rx="1.5" fill="#1e1b4b" stroke="#6366f1" stroke-width="0.9"/>
      <circle cx="12.5" cy="14" r="1.2" fill="#4ade80"/><circle cx="21.5" cy="14" r="1.2" fill="#4ade80"/>
      <circle cx="30.5" cy="14" r="1.2" fill="#4ade80"/><circle cx="39.5" cy="14" r="1.2" fill="#4ade80"/>
      <circle cx="45" cy="9" r="3.4" fill="${stDot}" stroke="#141820" stroke-width="1.1"/>
    </g>`;
  } else if (n.tier === "wan") {
    inner = `<g filter="url(#nodeShadow)" transform="translate(-34,-22)">
      <path d="M16 36h36c6.6 0 11.5-4.6 11.5-10.4 0-5.3-4.1-9.7-9.5-10.2C52.4 8.2 46.1 3.5 38.6 3.5c-7.3 0-13.6 4.8-15.5 11.5C17.2 15.5 12.8 20.2 12.8 26c0 5.6 3.2 10 3.2 10z" fill="url(#cloudGrad)" stroke="#38bdf8" stroke-width="1.5"/>
      <path d="M22 28c1.2-4.2 5.2-6.6 9.5-5.8" stroke="#7dd3fc" stroke-width="1.7" stroke-linecap="round" opacity="0.65" fill="none"/>
      <circle cx="56" cy="31" r="3.4" fill="${stDot}" stroke="#141820" stroke-width="1.1"/>
    </g>`;
  } else {
    const bodyGrad = n.tier === "core" ? "url(#coreBodyGrad)" : (n.tier === "dist" ? "url(#distBodyGrad)" : "url(#accBodyGrad)");
    const rimCol = n.tier === "core" ? "#38bdf8" : (n.tier === "dist" ? "#60a5fa" : "#64748b");
    const ledCol = n.tier === "core" ? "#38bdf8" : (n.tier === "dist" ? "#60a5fa" : "#4ade80");
    inner = `<g filter="url(#nodeShadow)" transform="translate(-33,-20)">
      <rect x="3" y="4" width="60" height="30" rx="6" fill="${bodyGrad}" stroke="${rimCol}" stroke-opacity="0.72" stroke-width="1.2"/>
      <rect x="4" y="5" width="58" height="3.2" rx="1.6" fill="${rimCol}" opacity="0.65"/>
      <rect x="9" y="13" width="38" height="14" rx="2.5" fill="#0b0f17" stroke="rgba(255,255,255,0.08)" stroke-width="0.8"/>
      <g fill="${ledCol}" opacity="0.92">
        <rect x="12" y="16.5" width="4" height="7" rx="0.8"/><rect x="18" y="16.5" width="4" height="7" rx="0.8"/>
        <rect x="24" y="16.5" width="4" height="7" rx="0.8"/><rect x="30" y="16.5" width="4" height="7" rx="0.8"/>
        <rect x="36" y="16.5" width="4" height="7" rx="0.8"/><rect x="42" y="16.5" width="2.8" height="7" rx="0.8" fill="#fbbf24"/>
      </g>
      <circle cx="55" cy="20" r="3.4" fill="${stDot}" stroke="#0b0f17" stroke-width="1.1"/>
    </g>`;
  }
  return `<g transform="translate(0,-10) scale(1.38)">${inner}</g>`;
}

function topoDefsSvg() {
  return `<defs>
    <pattern id="topoDotGrid" width="24" height="24" patternUnits="userSpaceOnUse">
      <circle cx="1.5" cy="1.5" r="1.05" fill="var(--topo-dot)"/>
    </pattern>
    <filter id="nodeShadow" x="-25%" y="-25%" width="150%" height="160%">
      <feDropShadow dx="0" dy="4" stdDeviation="4" flood-color="#000000" flood-opacity="0.32"/>
    </filter>
    <filter id="cardShadow" x="-15%" y="-20%" width="130%" height="150%">
      <feDropShadow dx="0" dy="2" stdDeviation="2.4" flood-color="#000000" flood-opacity="0.22"/>
    </filter>
    <linearGradient id="fwCardGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#3b161e"/><stop offset="100%" stop-color="#1f0d12"/>
    </linearGradient>
    <linearGradient id="fwFlameOut" x1="0" y1="1" x2="0" y2="0">
      <stop offset="0%" stop-color="#ef4444"/><stop offset="55%" stop-color="#f97316"/><stop offset="100%" stop-color="#fde047"/>
    </linearGradient>
    <linearGradient id="coreBodyGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#16293d"/><stop offset="100%" stop-color="#0d1724"/>
    </linearGradient>
    <linearGradient id="distBodyGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#1e355e"/><stop offset="100%" stop-color="#132240"/>
    </linearGradient>
    <linearGradient id="accBodyGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#2c3545"/><stop offset="100%" stop-color="#1b222e"/>
    </linearGradient>
    <linearGradient id="apBodyGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#273142"/><stop offset="100%" stop-color="#161c27"/>
    </linearGradient>
    <linearGradient id="nasBodyGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#2e2654"/><stop offset="100%" stop-color="#1b1636"/>
    </linearGradient>
    <linearGradient id="cloudGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#143a54"/><stop offset="100%" stop-color="#0b2234"/>
    </linearGradient>
  </defs>`;
}

function renderTopoGraphLayers() {
  const vp = document.getElementById("topoViewport");
  if (!vp || !topoData) return;
  const nodes = topoVisibleNodes();
  const links = topoVisibleLinks();
  const nodesMap = {};
  nodes.forEach(n => nodesMap[n.key] = n);
  topoZones = computeTopoZones();

  const focusKey = topoHoverNode || (topoSelected?.type === "node" ? topoSelected.key : null);
  const connectedNodes = new Set(), connectedLinks = new Set();
  if (focusKey) {
    connectedNodes.add(focusKey);
    links.forEach(l => {
      if (l.src_key === focusKey || l.dst_key === focusKey) {
        connectedLinks.add(l.link_key);
        connectedNodes.add(l.src_key);
        connectedNodes.add(l.dst_key);
      }
    });
  }
  const selLinkKey = topoSelected?.type === "link" ? topoSelected.key : null;
  const focusLinkKey = topoHoverLink || selLinkKey;

  const visibleLabelKeys = new Set();
  links.forEach(l => {
    const isImportant = !(_isLeafLink(l, nodesMap)) || l.status === "down" || l.status === "degraded" || l.util_pct >= 75;
    const isFocused = (l.link_key === focusLinkKey) || (focusKey && connectedLinks.has(l.link_key));
    if (topoLabelMode === "all" || isFocused || (topoLabelMode === "smart" && isImportant)) {
      visibleLabelKeys.add(l.link_key);
    }
  });

  const geom = computeLinkGeometry(links, nodes, visibleLabelKeys);

  /* Layer 1: Zone Containers (clean name only) */
  const zonesHtml = topoZones.map(z => {
    const fc = z.isWan ? "var(--topo-zone-wan)" : "var(--topo-zone)";
    const sc = z.isWan ? "var(--topo-zone-wan-bd)" : "var(--topo-zone-bd)";
    const badgeFill = z.isWan ? "var(--topo-zone-pill-wan)" : "var(--topo-zone-pill)";
    const badgeTxt = z.isWan ? "var(--info-txt)" : "var(--text-2)";
    const lbl = z.name.toUpperCase();
    const bw = Math.max(76, lbl.length * 6.6 + 22);
    return `<g>
      <rect x="${z.x}" y="${z.y}" width="${z.w}" height="${z.h}" rx="14" fill="${fc}" stroke="${sc}" stroke-width="1.3" stroke-dasharray="6 5"/>
      <rect x="${z.x + 14}" y="${z.y - 11}" width="${bw}" height="22" rx="11" fill="${badgeFill}" stroke="${sc}" stroke-width="1"/>
      <text x="${z.x + 14 + bw / 2}" y="${z.y + 3.5}" text-anchor="middle" font-size="10.2" font-weight="700" fill="${badgeTxt}" font-family="Segoe UI,-apple-system,Roboto,sans-serif" letter-spacing="0.45">${esc(lbl)}</text>
    </g>`;
  }).join("");

  /* Layer 2: Links & Layer 3: Floating Traffic Labels */
  let linksHtml = "", labelsHtml = "";
  links.forEach(l => {
    const g = geom[l.link_key];
    if (!g) return;
    const col = topoLinkColor(l);
    const sw = topoLinkWidth(l);
    const isSel = selLinkKey === l.link_key;
    const isHov = topoHoverLink === l.link_key;
    const dim = (focusKey && !connectedLinks.has(l.link_key)) || (selLinkKey && !isSel);
    const dash = l.status === "unknown" ? 'stroke-dasharray="5 5"' : "";
    const flowCls = (topoAnimate && l.status === "up") ? ((l.in_bps + l.out_bps > 20e6) ? "topo-flow-anim" : "topo-flow-slow") : "";
    const flowOverlay = (topoAnimate && l.status === "up")
      ? `<path d="${g.pathD}" fill="none" stroke="#ffffff" stroke-opacity="0.55" stroke-width="${Math.max(1.1, sw - 1.0)}" stroke-dasharray="3 18" stroke-linecap="round" class="${flowCls}" pointer-events="none"/>`
      : "";
    const selRing = (isSel || isHov) ? `<path d="${g.pathD}" fill="none" stroke="${col}" stroke-opacity="0.28" stroke-width="${sw + 6}" stroke-linecap="round" pointer-events="none"/>` : "";
    const lineOp = (isSel || isHov || (focusKey && connectedLinks.has(l.link_key))) ? "1" : (_isLeafLink(l, nodesMap) ? "0.62" : "0.86");

    linksHtml += `<g class="topo-link-group ${dim ? "topo-dimmed" : ""}" data-link="${esc(l.link_key)}"
      onmouseenter="onTopoLinkHover('${esc(l.link_key)}')" onmouseleave="onTopoLinkHover(null)"
      onclick="onTopoLinkClick(event, '${esc(l.link_key)}')">
      ${selRing}
      <path d="${g.pathD}" fill="none" stroke="transparent" stroke-width="14"/>
      <path d="${g.pathD}" fill="none" stroke="${col}" stroke-opacity="${lineOp}" stroke-width="${(isSel || isHov) ? sw + 1.1 : sw}" stroke-linecap="round" ${dash}/>
      ${flowOverlay}
    </g>`;

    if (visibleLabelKeys.has(l.link_key)) {
      const borderCol = (isSel || isHov) ? "var(--accent)" : (l.status === "down" ? "#F2495C" : (l.status === "degraded" || l.util_pct >= 75 ? "#FF9830" : "var(--topo-link-bd)"));
      const bwColor = l.status === "down" ? "#F2495C" : "#73BF69";
      const manualTag = l.source === "manual" ? `<circle cx="${g.lx + g.w / 2 - 6}" cy="${g.ly - g.h / 2 + 6}" r="2.6" fill="var(--accent)"/>` : "";
      const lineYs = g.lines.length === 3 ? [-10.5, 2.2, 15] : (g.lines.length === 2 ? [-5, 8.2] : [3.2]);
      const textsSvg = g.lines.map((ln, idx) => {
        const colTxt = ln.kind === "title" ? "var(--topo-text)" : (ln.kind === "members" ? "var(--topo-sub)" : (ln.kind === "down" ? "#F2495C" : bwColor));
        const fsz = ln.kind === "title" ? "9.2" : (ln.kind === "members" ? "8.2" : "8.6");
        return `<text x="${g.lx}" y="${g.ly + lineYs[idx]}" text-anchor="middle" font-size="${fsz}" font-weight="600" fill="${colTxt}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace">${esc(ln.text)}</text>`;
      }).join("");
      labelsHtml += `<g class="topo-link-group ${dim ? "topo-dimmed" : ""}" data-link="${esc(l.link_key)}"
        onmouseenter="onTopoLinkHover('${esc(l.link_key)}')" onmouseleave="onTopoLinkHover(null)"
        onclick="onTopoLinkClick(event, '${esc(l.link_key)}')" filter="url(#cardShadow)">
        <rect x="${g.lx - g.w / 2}" y="${g.ly - g.h / 2}" width="${g.w}" height="${g.h}" rx="5" fill="var(--topo-link-pill)" fill-opacity="0.96" stroke="${borderCol}" stroke-width="${(isSel || isHov) ? 1.5 : 1}"/>
        ${textsSvg}
        ${manualTag}
      </g>`;
    }
  });

  /* Layer 4: Compact Device & WAN Nodes (Name + IP) */
  const nodesHtml = nodes.map(n => {
    const p = topoPos[n.key];
    if (!p) return "";
    const isSel = topoSelected?.type === "node" && topoSelected.key === n.key;
    const isHov = topoHoverNode === n.key;
    const dim = (focusKey && !connectedNodes.has(n.key)) || (selLinkKey && !links.some(l => l.link_key === selLinkKey && (l.src_key === n.key || l.dst_key === n.key)));
    const accent = n.status === "error" ? "#F2495C" : topoRoleAccent(n);
    const labelW = Math.max(94, Math.max(n.hostname.length * 6.0, (n.ip || "").length * 5.4) + 20);
    const cardH = n.ip ? 36 : 23;
    const cardStroke = (isSel || isHov) ? "var(--accent)" : (n.status === "error" ? "#F2495C" : "var(--topo-card-bd)");
    const unlinkedPill = (n.role === "switch" && n.degree === 0)
      ? `<g transform="translate(0,-46)"><rect x="-36" y="-8" width="72" height="15" rx="7.5" fill="var(--warn-bg)" stroke="var(--warn-bd)" stroke-width="0.9"/><text x="0" y="2.5" text-anchor="middle" font-size="7.8" font-weight="700" fill="var(--warn-txt)" font-family="Segoe UI,-apple-system,sans-serif">Chưa có link</text></g>`
      : "";
    const selGlow = (isSel || isHov) ? `<rect x="${-labelW / 2 - 4}" y="18" width="${labelW + 8}" height="${cardH + 8}" rx="10" fill="none" stroke="var(--accent)" stroke-opacity="0.45" stroke-width="1.8"/>` : "";

    return `<g class="topo-node ${dim ? "topo-dimmed" : ""}" data-node="${esc(n.key)}" transform="translate(${p.x},${p.y})"
      onpointerdown="onTopoNodeDown(event, '${esc(n.key)}')"
      onmouseenter="onTopoNodeHover('${esc(n.key)}')"
      onmouseleave="onTopoNodeHover(null)"
      onclick="onTopoNodeClick(event, '${esc(n.key)}')"
      ondblclick="onTopoNodeDblClick(event, '${esc(n.key)}')">
      ${selGlow}
      ${topoNodeIconSvg(n)}
      ${unlinkedPill}
      <g filter="url(#cardShadow)">
        <rect x="${-labelW / 2}" y="22" width="${labelW}" height="${cardH}" rx="7" fill="var(--topo-card)" stroke="${cardStroke}" stroke-width="${(isSel || isHov) ? 1.5 : 1}"/>
        <rect x="${-labelW / 2 + 1}" y="22.5" width="${labelW - 2}" height="2.2" rx="1.1" fill="${accent}" opacity="0.88"/>
        <text x="0" y="36.2" text-anchor="middle" font-size="10.4" font-weight="700" fill="var(--topo-text)" font-family="Segoe UI,-apple-system,Roboto,sans-serif">${esc(n.hostname)}</text>
        ${n.ip ? `<text x="0" y="49.5" text-anchor="middle" font-size="8.9" fill="var(--topo-sub)" font-family="ui-monospace,SFMono-Regular,Consolas,monospace">${esc(n.ip)}</text>` : ""}
      </g>
    </g>`;
  }).join("");

  vp.setAttribute("transform", `translate(${topoPanX},${topoPanY}) scale(${topoZoom})`);
  vp.innerHTML = `${zonesHtml}${linksHtml}${labelsHtml}${nodesHtml}`;
  const zl = document.getElementById("topoZoomLbl");
  if (zl) zl.textContent = Math.round(topoZoom * 100) + "%";
}

function topoFitView() {
  const svg = document.getElementById("topoSvg");
  if (!svg || !topoData) return;
  const zones = computeTopoZones();
  if (!zones.length) return;
  const minX = Math.min(...zones.map(z => z.x)) - 28;
  const minY = Math.min(...zones.map(z => z.y)) - 34;
  const maxX = Math.max(...zones.map(z => z.x + z.w)) + 28;
  const maxY = Math.max(...zones.map(z => z.y + z.h)) + 52;
  const cw = maxX - minX, ch = maxY - minY;
  const rect = svg.getBoundingClientRect();
  const sw = rect.width || 1200, sh = rect.height || 660;
  topoZoom = Math.max(0.35, Math.min(1.25, Math.min(sw / cw, sh / ch)));
  topoPanX = Math.round((sw - cw * topoZoom) / 2 - minX * topoZoom);
  topoPanY = Math.round((sh - ch * topoZoom) / 2 - minY * topoZoom);
  renderTopoGraphLayers();
}

function topoZoomBy(factor, cx = null, cy = null) {
  const svg = document.getElementById("topoSvg");
  if (!svg) return;
  const r = svg.getBoundingClientRect();
  const px = cx !== null ? cx : r.width / 2;
  const py = cy !== null ? cy : r.height / 2;
  const oldZ = topoZoom;
  const newZ = Math.max(0.3, Math.min(2.5, oldZ * factor));
  topoPanX = px - (px - topoPanX) * (newZ / oldZ);
  topoPanY = py - (py - topoPanY) * (newZ / oldZ);
  topoZoom = newZ;
  renderTopoGraphLayers();
}

function svgClientToWorld(ev) {
  const svg = document.getElementById("topoSvg");
  const r = svg.getBoundingClientRect();
  return { x: (ev.clientX - r.left - topoPanX) / topoZoom, y: (ev.clientY - r.top - topoPanY) / topoZoom };
}

function onTopoBgDown(ev) {
  if (ev.button !== 0) return;
  if (ev.target.closest(".topo-node") || ev.target.closest(".topo-link-group")) return;
  topoPanning = { sx: ev.clientX, sy: ev.clientY, px: topoPanX, py: topoPanY, moved: false };
  document.getElementById("topoSvg")?.classList.add("panning");
}

function onTopoNodeDown(ev, nodeKey) {
  if (ev.button !== 0 || !topoEditMode) return;
  ev.stopPropagation();
  const w = svgClientToWorld(ev);
  const cur = topoPos[nodeKey] || { x: w.x, y: w.y };
  topoDrag = { key: nodeKey, ox: cur.x - w.x, oy: cur.y - w.y, moved: false };
  ev.currentTarget.classList.add("dragging");
}

function onTopoPointerMove(ev) {
  if (topoDrag) {
    const w = svgClientToWorld(ev);
    const nx = Math.round(w.x + topoDrag.ox), ny = Math.round(w.y + topoDrag.oy);
    if (Math.hypot(nx - (topoPos[topoDrag.key]?.x || 0), ny - (topoPos[topoDrag.key]?.y || 0)) > 2) topoDrag.moved = true;
    topoPos[topoDrag.key] = { x: nx, y: ny };
    renderTopoGraphLayers();
  } else if (topoPanning) {
    const dx = ev.clientX - topoPanning.sx, dy = ev.clientY - topoPanning.sy;
    if (Math.hypot(dx, dy) > 3) topoPanning.moved = true;
    topoPanX = topoPanning.px + dx;
    topoPanY = topoPanning.py + dy;
    const vp = document.getElementById("topoViewport");
    if (vp) vp.setAttribute("transform", `translate(${topoPanX},${topoPanY}) scale(${topoZoom})`);
  }
}

async function onTopoPointerUp(ev) {
  if (topoDrag) {
    const dragged = topoDrag;
    topoDrag = null;
    if (dragged.moved && topoPos[dragged.key]) {
      topoSkipClick = true;
      setTimeout(() => { topoSkipClick = false; }, 120);
      const p = topoPos[dragged.key];
      const n = (topoData?.nodes || []).find(x => x.key === dragged.key);
      if (n) { n.x = p.x; n.y = p.y; n.has_pos = true; }
      renderTopoGraphLayers();
      try {
        await api("/api/topology/layout", { method: "POST", body: JSON.stringify({ positions: [{ node_key: dragged.key, x: p.x, y: p.y }] }) });
        topoToast("Đã lưu vị trí");
      } catch (e) { topoToast("Lỗi lưu vị trí: " + e.message); }
    } else {
      renderTopoGraphLayers();
    }
  }
  if (topoPanning) {
    if (!topoPanning.moved && topoSelected && !ev.target.closest(".topo-node") && !ev.target.closest(".topo-link-group")) {
      topoSelected = null;
      renderTopoInspector();
      renderTopoGraphLayers();
    }
    topoPanning = null;
    document.getElementById("topoSvg")?.classList.remove("panning");
  }
}

function onTopoWheel(ev) {
  ev.preventDefault();
  const r = ev.currentTarget.getBoundingClientRect();
  topoZoomBy(ev.deltaY < 0 ? 1.12 : 0.89, ev.clientX - r.left, ev.clientY - r.top);
}

function onTopoNodeHover(nodeKey) {
  if (topoDrag || topoPanning) return;
  if (topoHoverNode === nodeKey) return;
  topoHoverNode = nodeKey;
  renderTopoGraphLayers();
}

function onTopoLinkHover(linkKey) {
  if (topoDrag || topoPanning) return;
  if (topoHoverLink === linkKey) return;
  topoHoverLink = linkKey;
  renderTopoGraphLayers();
}

function onTopoNodeClick(ev, nodeKey) {
  ev.stopPropagation();
  if (topoSkipClick) { topoSkipClick = false; return; }
  topoSelected = { type: "node", key: nodeKey };
  renderTopoGraphLayers();
  renderTopoInspector();
}

function onTopoNodeDblClick(ev, nodeKey) {
  ev.stopPropagation();
  if (topoEditMode || !topoData) return;
  const n = (topoData.nodes || []).find(x => x.key === nodeKey);
  if (!n || n.role === "wan") return;
  selectTab(n.role === "gateway" ? `gw_${n.device_id}` : (n.role === "ap" ? `ap_${n.device_id}` : (n.role === "nas" ? `nas_${n.device_id}` : n.device_id)));
}

function onTopoLinkClick(ev, linkKey) {
  ev.stopPropagation();
  topoSelected = { type: "link", key: linkKey };
  renderTopoGraphLayers();
  renderTopoInspector();
}

function renderTopoInspector() {
  const box = document.getElementById("topoInspector");
  if (!box || !topoData) return;
  if (!topoSelected) { box.style.display = "none"; return; }

  const nodesMap = {};
  (topoData.nodes || []).forEach(n => nodesMap[n.key] = n);

  if (topoSelected.type === "node") {
    const n = nodesMap[topoSelected.key];
    if (!n) { box.style.display = "none"; return; }
    if (n.role === "wan") {
      const link = (topoData.links || []).find(l => l.dst_key === n.key && l.is_wan);
      box.innerHTML = `
        <div class="ti-hdr">
          <div><div class="ti-title">${esc(n.hostname)}</div><div class="ti-sub">${esc(n.ip)} · Port ${esc(n.port_name)}</div></div>
          <button class="ti-close" onclick="topoSelected=null;renderTopoInspector();renderTopoGraphLayers()">×</button>
        </div>
        <div class="ti-grid">
          <div class="ti-cell"><div class="ti-lbl">Trạng thái</div><div class="ti-val">${n.oper_status===1?'<span class="badge b-active">Up</span>':'<span class="badge b-err">Down</span>'}</div></div>
          <div class="ti-cell"><div class="ti-lbl">Tốc độ</div><div class="ti-val">${esc(topoSpeedShort(link?.speed_mbps)||"—")}</div></div>
          <div class="ti-cell"><div class="ti-lbl">Download (In)</div><div class="ti-val" style="color:#73BF69;">${esc(topoFmtBpsShort(link?.in_bps||0))}</div></div>
          <div class="ti-cell"><div class="ti-lbl">Upload (Out)</div><div class="ti-val" style="color:#5794F2;">${esc(topoFmtBpsShort(link?.out_bps||0))}</div></div>
        </div>
        ${topoEditMode ? `
        <div class="ti-form" style="border-top:1px solid var(--border);padding-top:8px;">
          <label>Tên hiển thị WAN Cloud</label><input id="wanNameIn" value="${esc(n.hostname)}">
          <label>Gateway / IP hiển thị</label><input id="wanIpIn" value="${esc(n.ip)}" placeholder="183.91.0.x">
          <div style="display:flex;gap:6px;margin-top:10px;flex-wrap:wrap;">
            <button class="btn btn-primary btn-sm" onclick="saveWanMeta('${esc(n.key)}', false)">Lưu Cloud</button>
            <button class="btn btn-danger btn-sm" onclick="saveWanMeta('${esc(n.key)}', true)">Ẩn Cloud</button>
          </div>
        </div>` : ""}
        <div style="margin-top:10px;display:flex;gap:6px;flex-wrap:wrap;">
          <button class="btn btn-sm" onclick="jumpToTopoPort('dev_${n.device_id}', ${n.if_index})">Xem cổng trên Firewall →</button>
        </div>`;
      box.style.display = "block";
      return;
    }

    const relLinks = topoVisibleLinks().filter(l => l.src_key === n.key || l.dst_key === n.key);
    const tierLabel = ({ firewall: "Firewall / Gateway", core: "Core Switch", dist: "Distribution Switch", access: "Access Switch", ap: "UniFi Wi-Fi AP", nas: "Synology NAS" })[n.tier] || n.role;
    box.innerHTML = `
      <div class="ti-hdr">
        <div><div class="ti-title">${esc(n.hostname)}</div><div class="ti-sub">${esc(n.ip)} · ${esc(tierLabel)}</div></div>
        <button class="ti-close" onclick="topoSelected=null;renderTopoInspector();renderTopoGraphLayers()">×</button>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:9px;">
        <span class="badge ${n.status==='ok'?'b-active':(n.status==='error'?'b-err':'b-unused')}">${n.status==='ok'?'Online / OK':(n.status==='error'?'Lỗi SNMP':'Chờ quét')}</span>
        <span class="bc-pill">${esc(n.location)}</span>
        ${n.ap_count ? `<span class="b-ap">${n.ap_count} AP Wi-Fi</span>` : ""}
      </div>
      <div class="ti-grid">
        <div class="ti-cell"><div class="ti-lbl">CPU</div><div class="ti-val">${n.cpu_pct>=0?n.cpu_pct+"%":"—"}</div></div>
        <div class="ti-cell"><div class="ti-lbl">RAM</div><div class="ti-val">${n.mem_pct>=0?n.mem_pct+"%":"—"}</div></div>
        <div class="ti-cell"><div class="ti-lbl">Cổng Up / Tổng</div><div class="ti-val">${n.counts.active} / ${n.counts.total}</div></div>
        <div class="ti-cell"><div class="ti-lbl">${n.role==='gateway'?'Sessions / ARP':'Uptime'}</div><div class="ti-val" style="font-size:10.8px;">${n.role==='gateway' ? `${n.session_count>=0?n.session_count:"—"} / ${n.arp_count}` : esc((n.sys_uptime||"—").slice(0,22))}</div></div>
      </div>
      <div style="font-size:11.6px;color:var(--muted);margin-bottom:8px;"><b>Model:</b> ${esc(n.model||"—")}${n.firmware?` · <b>FW:</b> ${esc(n.firmware)}`:""}</div>
      <div style="font-size:11.5px;font-weight:700;color:var(--text-2);margin:8px 0 5px;">Liên kết đang vẽ (${relLinks.length})</div>
      <div>${relLinks.length ? relLinks.map(l => {
        const peer = nodesMap[l.src_key === n.key ? l.dst_key : l.src_key];
        const col = topoLinkColor(l);
        return `<div class="ti-link-item" onclick="topoSelected={type:'link',key:'${esc(l.link_key)}'};renderTopoGraphLayers();renderTopoInspector()">
          <div style="min-width:0;"><span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:${col};margin-right:5px;"></span><b>${esc(peer?.hostname||l.dst_key)}</b><div class="mono" style="font-size:10.5px;color:var(--muted);">${esc(l.label)}</div></div>
          <span class="mono" style="font-size:10.5px;color:#73BF69;flex-shrink:0;">${l.status==='up'?topoFmtBpsShort(l.in_bps):l.status.toUpperCase()}</span>
        </div>`;
      }).join("") : '<div style="font-size:12px;color:var(--muted);">Chưa phát hiện liên kết LLDP/CDP. Hãy bật LLDP trên thiết bị hoặc bấm <b>+ Thêm link</b> trong chế độ Sửa sơ đồ.</div>'}</div>
      <div style="margin-top:10px;display:flex;gap:6px;flex-wrap:wrap;">
        <button class="btn btn-primary btn-sm" onclick="selectTab(${n.role==='gateway'?`'gw_${n.device_id}'`:(n.role==='ap'?`'ap_${n.device_id}'`:(n.role==='nas'?`'nas_${n.device_id}'`:n.device_id))})">Mở chi tiết thiết bị →</button>
        ${topoEditMode ? `<button class="btn btn-sm" onclick="openAddLinkModal('${esc(n.key)}')">+ Thêm link</button>` : ""}
      </div>`;
    box.style.display = "block";
    return;
  }

  const l = (topoData.links || []).find(x => x.link_key === topoSelected.key);
  if (!l) { box.style.display = "none"; return; }
  const na = nodesMap[l.src_key], nb = nodesMap[l.dst_key];
  const srcBadge = l.source === "manual" ? '<span class="badge b-info">Thủ công</span>' : (l.source === "wan" ? '<span class="b-tunnel">WAN / ISP</span>' : `<span class="badge b-info">${esc((l.protocols||[l.source]).join(" / "))}</span>`);
  const stBadge = l.status === "up" ? '<span class="badge b-active">Up</span>' : (l.status === "down" ? '<span class="badge b-err">Down</span>' : (l.status === "degraded" ? '<span class="badge b-recent">Degraded</span>' : '<span class="badge b-unused">Unknown</span>'));
  box.innerHTML = `
    <div class="ti-hdr">
      <div><div class="ti-title">${esc(na?.hostname||l.src_key)} &#8596; ${esc(nb?.hostname||l.dst_key)}</div><div class="ti-sub">${esc(l.label)}</div></div>
      <button class="ti-close" onclick="topoSelected=null;renderTopoInspector();renderTopoGraphLayers()">×</button>
    </div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:9px;">${stBadge}${srcBadge}${l.is_lag?'<span class="b-trunk">LAG</span>':""}</div>
    <div class="ti-grid">
      <div class="ti-cell"><div class="ti-lbl">Tốc độ</div><div class="ti-val">${esc(topoSpeedShort(l.speed_mbps)||"—")}</div></div>
      <div class="ti-cell"><div class="ti-lbl">Mức sử dụng</div><div class="ti-val" style="color:${l.util_pct>=75?'#FF9830':'var(--text)'};">${l.util_pct>0?l.util_pct+"%":"—"}</div></div>
      <div class="ti-cell"><div class="ti-lbl">In (Tải xuống)</div><div class="ti-val" style="color:#73BF69;">${esc(topoFmtBpsShort(l.in_bps))}</div></div>
      <div class="ti-cell"><div class="ti-lbl">Out (Tải lên)</div><div class="ti-val" style="color:#5794F2;">${esc(topoFmtBpsShort(l.out_bps))}</div></div>
    </div>
    ${l.measured_on ? `<div style="font-size:11.2px;color:var(--muted);margin-bottom:8px;">Lưu lượng đo tại: <b>${esc(l.measured_on)}</b> (${esc(formatBytes(l.in_octets))} / ${esc(formatBytes(l.out_octets))})</div>` : ""}
    ${l.member_ports_src ? `<div style="font-size:11.4px;margin-bottom:5px;"><b>Thành viên phía ${esc(na?.hostname||"A")}${l.src_is_lag?" ("+esc(l.src_port)+")":""}:</b><br><span class="mono" style="color:var(--text-2);">${esc(l.member_ports_src)}</span></div>` : ""}
    ${l.member_ports_dst ? `<div style="font-size:11.4px;margin-bottom:5px;"><b>Thành viên phía ${esc(nb?.hostname||"B")}${l.dst_is_lag?" ("+esc(l.dst_port)+")":""}:</b><br><span class="mono" style="color:var(--text-2);">${esc(l.member_ports_dst)}</span></div>` : ""}
    ${l.members && l.members.length ? `<div style="font-size:11.3px;margin-bottom:8px;"><b>Chi tiết cặp cổng:</b><br><span class="mono">${l.members.map(m=>esc(m)).join("<br>")}</span></div>` : ""}
    <div id="tiMiniChartBox" class="ti-mini-chart" style="display:none;"></div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px;">
      ${(na && na.role!=='wan' && l.src_if_index) ? `<button class="btn btn-primary btn-sm" onclick="openPortMetricsModal(${na.device_id}, ${l.src_if_index}, false)">Biểu đồ 24h</button><button class="btn btn-danger btn-sm" onclick="openPortMetricsModal(${na.device_id}, ${l.src_if_index}, true)">Live 5s</button>` : (nb && nb.role!=='wan' && l.dst_if_index ? `<button class="btn btn-primary btn-sm" onclick="openPortMetricsModal(${nb.device_id}, ${l.dst_if_index}, false)">Biểu đồ 24h</button><button class="btn btn-danger btn-sm" onclick="openPortMetricsModal(${nb.device_id}, ${l.dst_if_index}, true)">Live 5s</button>` : "")}
      ${na && na.role!=='wan' && l.src_if_index ? `<button class="btn btn-sm" onclick="jumpToTopoPort('${esc(na.key)}', ${l.src_if_index})">Xem ${esc(l.src_port)}</button>` : ""}
      ${nb && nb.role!=='wan' && l.dst_if_index ? `<button class="btn btn-sm" onclick="jumpToTopoPort('${esc(nb.key)}', ${l.dst_if_index})">Xem ${esc(l.dst_port)}</button>` : ""}
      ${topoEditMode ? (l.source === "manual"
        ? `<button class="btn btn-danger btn-sm" onclick="deleteTopoManualLink(${l.manual_id})">Xóa link</button>`
        : `<button class="btn btn-danger btn-sm" onclick="hideTopoLink('${esc(l.link_key)}', true)">Ẩn link</button>`) : ""}
    </div>`;
  box.style.display = "block";
  const mDev = (na && na.role !== 'wan' && l.src_if_index) ? na.device_id : (nb && nb.role !== 'wan' && l.dst_if_index ? nb.device_id : 0);
  const mIf = (na && na.role !== 'wan' && l.src_if_index) ? l.src_if_index : (nb && nb.role !== 'wan' && l.dst_if_index ? l.dst_if_index : 0);
  if (mDev && mIf) loadTopoInspectorMiniChart(mDev, mIf, l.link_key);
}

async function jumpToTopoPort(nodeKey, ifIndex) {
  if (!nodeKey.startsWith("dev_")) return;
  const did = parseInt(nodeKey.slice(4), 10);
  const dev = (topoData?.nodes || []).find(x => x.key === nodeKey);
  if (!dev) return;
  topoSelected = null;
  await jumpToDiagPort(did, dev.role, ifIndex);
}

async function loadTopology(preserveView = true) {
  if (!topoData) document.getElementById("mainContent").innerHTML = `<div class="card">Đang dựng sơ đồ mạng từ dữ liệu LLDP/CDP...</div>`;
  try {
    topoData = await api("/api/topology");
    computeTopoPositions(false);
    renderTopologyShell();
    if (!preserveView) setTimeout(topoFitView, 30);
    else renderTopoGraphLayers();
  } catch (e) {
    document.getElementById("mainContent").innerHTML = `<div class="alert-box">Lỗi tải sơ đồ mạng: ${esc(e.message)}</div>`;
  }
}

function renderTopologyShell() {
  if (!topoData) return;
  const visLinks = topoVisibleLinks();
  const devCount = (topoData.nodes || []).filter(n => n.role !== "wan").length;
  const wanCount = (topoData.nodes || []).filter(n => n.role === "wan" && !n.hidden).length;
  const lanLinkCnt = visLinks.filter(l => !l.is_wan).length;
  const unlinked = topoData.unlinked_count || 0;
  const hiddenCnt = topoData.hidden_count || 0;
  const filtCnt = (topoData.filtered_links || []).length;
  const infoHtml = `
    <div><b>Cập nhật:</b> <span class="mono">${esc(topoData.updated_at || "—")}</span></div>
    ${hiddenCnt > 0 ? `<div style="margin-top:4px;"><b>Đang ẩn:</b> ${hiddenCnt} liên kết / WAN</div>` : ""}
    <ul style="margin-top:6px;">
      <li><b>Di chuột</b> lên thiết bị hoặc dây nối để làm nổi bật và xem nhãn cổng/lưu lượng</li>
      <li><b>Bấm chọn</b> thiết bị hoặc liên kết để mở bảng thông số chi tiết bên phải</li>
      <li><b>Nháy đúp</b> thiết bị để mở trang quản lý · <b>Kéo nền</b> để di chuyển · <b>Cuộn chuột</b> để zoom</li>
    </ul>`;

  document.getElementById("mainContent").innerHTML = `
    <div class="topo-shell">
      <div class="topo-toolbar">
        <div class="topo-stats">
          <span class="topo-stat-pill ok"><span class="dev-status-dot ds-ok" style="width:6px;height:6px;"></span>${devCount} thiết bị</span>
          <span class="topo-stat-pill">${lanLinkCnt} link · ${wanCount} WAN</span>
          ${unlinked > 0 ? `<span class="topo-stat-pill warn">${unlinked} chưa có link</span>` : ""}
          ${filtCnt > 0 ? `<span class="topo-stat-pill warn" style="cursor:pointer;" onclick="showFilteredCdpInfo()">Lọc ${filtCnt} CDP xuyên</span>` : ""}
          ${typeof infoBtn === "function" ? infoBtn("Thông tin & hướng dẫn Sơ đồ mạng", infoHtml) : ""}
        </div>
        <div class="topo-ctrls">
          <button class="topo-toggle ${topoLabelMode!=='hover'?'on':''}" onclick="cycleTopoLabelMode()" title="Đổi chế độ hiển thị nhãn liên kết: Gọn (chỉ trục/WAN) / Đủ / Chỉ khi Hover">${topoLabelModeText()}</button>
          <button class="topo-toggle ${topoShowBw?'on':''}" onclick="topoShowBw=!topoShowBw;renderTopologyShell();renderTopoGraphLayers()">Băng thông</button>
          <button class="topo-toggle ${topoShowMembers?'on':''}" onclick="topoShowMembers=!topoShowMembers;renderTopologyShell();renderTopoGraphLayers()">Po</button>
          <button class="topo-toggle ${topoShowWan?'on':''}" onclick="topoShowWan=!topoShowWan;computeTopoPositions(false);renderTopologyShell();topoFitView()">WAN</button>
          ${(topoData.nodes||[]).some(n=>n.role==='ap') ? `<button class="topo-toggle ${topoShowAp?'on':''}" onclick="topoShowAp=!topoShowAp;computeTopoPositions(false);renderTopologyShell();topoFitView()">AP</button>` : ""}
          ${(topoData.nodes||[]).some(n=>n.role==='nas') ? `<button class="topo-toggle ${topoShowNas?'on':''}" onclick="topoShowNas=!topoShowNas;computeTopoPositions(false);renderTopologyShell();topoFitView()">NAS</button>` : ""}
          <button class="topo-toggle ${topoAnimate?'on':''}" onclick="topoAnimate=!topoAnimate;renderTopologyShell();renderTopoGraphLayers()">Động</button>
          <button class="topo-toggle ${topoCurved?'on':''}" onclick="topoCurved=!topoCurved;renderTopologyShell();renderTopoGraphLayers()">${topoCurved?'Cong':'Thẳng'}</button>
          <div class="topo-sep"></div>
          <button class="btn btn-sm" onclick="topoZoomBy(0.85)" title="Thu nhỏ">−</button>
          <span id="topoZoomLbl" class="topo-zoom-lbl">${Math.round(topoZoom*100)}%</span>
          <button class="btn btn-sm" onclick="topoZoomBy(1.18)" title="Phóng to">+</button>
          <button class="btn btn-sm" onclick="topoFitView()">Vừa khung</button>
          <div class="topo-sep"></div>
          <button class="btn btn-sm" onclick="topoAutoArrange()" title="Xếp lại tự động theo tầng và cấp độ">↺ Tự xếp</button>
          <button class="btn btn-sm" onclick="exportTopoSvg()">SVG</button>
          <button class="btn btn-sm" onclick="exportTopoPng()">PNG</button>
          <button class="btn btn-sm ${topoEditMode?'btn-primary':''}" onclick="toggleTopoEditMode()">${topoEditMode?'✓ Xong':'Sửa sơ đồ'}</button>
        </div>
      </div>
      ${topoEditMode ? `<div class="topo-edit-bar">
        <span>Chế độ <b>Sửa sơ đồ</b> — kéo thả thiết bị để đổi vị trí (tự lưu); chọn link hoặc WAN Cloud để ẩn/xóa/đổi tên.</span>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          <button class="btn btn-primary btn-sm" onclick="openAddLinkModal('')">+ Thêm link</button>
          ${hiddenCnt > 0 ? `<button class="btn btn-sm" onclick="unhideAllTopoLinks()">Hiện mục ẩn (${hiddenCnt})</button>` : ""}
          <button class="btn btn-sm" onclick="topoResetPositions()">↺ Reset vị trí</button>
          <button class="btn btn-sm" onclick="toggleTopoEditMode()">Đóng</button>
        </div>
      </div>` : ""}
      <div class="topo-stage" id="topoStage">
        <div id="topoToast" class="topo-toast"></div>
        <svg id="topoSvg" class="${topoEditMode?'edit-mode':''}" xmlns="http://www.w3.org/2000/svg"
          onpointerdown="onTopoBgDown(event)" onpointermove="onTopoPointerMove(event)" onpointerup="onTopoPointerUp(event)" onpointercancel="onTopoPointerUp(event)" onwheel="onTopoWheel(event)">
          ${topoDefsSvg()}
          <rect x="-4000" y="-4000" width="12000" height="12000" fill="url(#topoDotGrid)"/>
          <g id="topoViewport"></g>
        </svg>
        <div class="topo-legend">
          <span class="topo-lg-item"><span class="topo-lg-line" style="background:#73BF69;"></span>Up (&lt;75%)</span>
          <span class="topo-lg-item"><span class="topo-lg-line" style="background:#FF9830;"></span>Tải cao / Suy giảm</span>
          <span class="topo-lg-item"><span class="topo-lg-line" style="background:#F2495C;"></span>Down</span>
          <span class="topo-lg-item"><span class="topo-lg-line" style="background:#64748b;"></span>Chưa rõ</span>
        </div>
        <div id="topoInspector" class="topo-inspector" style="display:none;"></div>
      </div>
    </div>`;
  renderTopoGraphLayers();
  renderTopoInspector();
}

function toggleTopoEditMode() {
  topoEditMode = !topoEditMode;
  renderTopologyShell();
}

async function topoAutoArrange() {
  computeTopoPositions(true);
  renderTopoGraphLayers();
  topoFitView();
  if (topoEditMode) {
    const items = Object.entries(topoPos).map(([k, p]) => ({ node_key: k, x: p.x, y: p.y }));
    try { await api("/api/topology/layout", { method: "POST", body: JSON.stringify({ positions: items }) }); topoToast("Đã xếp & lưu bố cục mới"); } catch (_) {}
  } else {
    topoToast("Đã xếp lại tạm thời (bật Sửa sơ đồ để lưu cố định)");
  }
}

async function topoResetPositions() {
  if (!confirm("Xóa toàn bộ tọa độ đã kéo thả và xếp lại tự động từ đầu?")) return;
  try {
    await api("/api/topology/reset-layout", { method: "POST", body: JSON.stringify({}) });
    await loadTopology(false);
    topoToast("Đã đặt lại bố cục tự động");
  } catch (e) { alert(e.message); }
}

async function hideTopoLink(linkKey, hid) {
  try {
    await api("/api/topology/hide-link", { method: "POST", body: JSON.stringify({ link_key: linkKey, hidden: hid }) });
    topoSelected = null;
    await loadTopology(true);
    topoToast("Đã ẩn liên kết");
  } catch (e) { alert(e.message); }
}

async function unhideAllTopoLinks() {
  try {
    await api("/api/topology/unhide-all", { method: "POST", body: JSON.stringify({}) });
    await loadTopology(true);
    topoToast("Đã hiện lại toàn bộ mục ẩn");
  } catch (e) { alert(e.message); }
}

async function deleteTopoManualLink(id) {
  if (!confirm("Xóa liên kết thủ công này?")) return;
  try {
    await api("/api/topology/links/" + id, { method: "DELETE" });
    topoSelected = null;
    await loadTopology(true);
    topoToast("Đã xóa liên kết");
  } catch (e) { alert(e.message); }
}

async function saveWanMeta(wanKey, hidden) {
  const cname = document.getElementById("wanNameIn")?.value.trim() || "";
  const gip = document.getElementById("wanIpIn")?.value.trim() || "";
  try {
    await api("/api/topology/wan-meta", { method: "POST", body: JSON.stringify({ wan_key: wanKey, cloud_name: cname, gateway_ip: gip, hidden }) });
    if (hidden) topoSelected = null;
    await loadTopology(true);
    topoToast(hidden ? "Đã ẩn WAN Cloud" : "Đã cập nhật WAN Cloud");
  } catch (e) { alert(e.message); }
}

function showFilteredCdpInfo() {
  const fl = topoData?.filtered_links || [];
  if (!fl.length) return;
  closeTopoModal();
  const wrap = document.createElement("div");
  wrap.id = "topoModal";
  wrap.className = "modal-backdrop";
  wrap.onclick = (e) => { if (e.target === wrap) closeTopoModal(); };
  wrap.innerHTML = `<div class="modal-box" style="width:560px;">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
      <div style="font-size:15px;font-weight:700;">Liên kết CDP đi xuyên đã tự lọc (${fl.length})</div>
      <button class="ti-close" onclick="closeTopoModal()">×</button>
    </div>
    <div style="font-size:12.2px;color:var(--muted);margin-bottom:10px;">Switch non-Cisco (như PLANET) không chặn gói multicast CDP của Cisco nên 2 switch Cisco hai đầu nhìn thấy nhau giả trên cùng cổng uplink. Hệ thống đã tự lọc để tránh vẽ sai sơ đồ:</div>
    <div class="tbl-wrap"><table><thead><tr><th>Cặp thiết bị</th><th>Cổng</th><th>Lý do</th></tr></thead><tbody>
      ${fl.map(x => `<tr><td><b>${esc(x.src_name)}</b> ↔ <b>${esc(x.dst_name)}</b></td><td class="mono">${esc(x.label)}</td><td style="font-size:11.8px;">${esc(x.reason)}</td></tr>`).join("")}
    </tbody></table></div>
    <div style="display:flex;justify-content:flex-end;margin-top:12px;"><button class="btn btn-primary btn-sm" onclick="closeTopoModal()">Đã hiểu</button></div>
  </div>`;
  document.body.appendChild(wrap);
}

function closeTopoModal() {
  document.getElementById("topoModal")?.remove();
}

function fillTopoPortSelect(selId, nodeKey) {
  const el = document.getElementById(selId);
  if (!el || !topoData) return;
  const opts = (topoData.port_options || {})[nodeKey] || [];
  el.innerHTML = `<option value="0">— Không gắn cổng cụ thể —</option>` + opts.map(p => {
    const tag = p.is_lag ? "[LAG] " : (p.media_type ? `[${p.media_type}] ` : "");
    const st = p.oper_status === 1 ? "Up" : "Down";
    const mc = p.member_ports ? ` [${formatPortListCompact(p.member_ports)}]` : ""; const al = p.description ? ` — ${p.description}` : "";
    return `<option value="${p.if_index}">${esc(tag + p.name + mc + al)} (${st})</option>`;
  }).join("");
}

function openAddLinkModal(defaultSrcKey = "") {
  closeTopoModal();
  const devNodes = (topoData?.nodes || []).filter(n => n.role !== "wan");
  if (devNodes.length < 2) { alert("Cần ít nhất 2 thiết bị để tạo liên kết."); return; }
  const srcDef = defaultSrcKey && devNodes.some(n => n.key === defaultSrcKey) ? defaultSrcKey : devNodes[0].key;
  const dstDef = (devNodes.find(n => n.key !== srcDef) || devNodes[0]).key;
  const devOpts = devNodes.map(n => `<option value="${esc(n.key)}">${esc(n.hostname)} (${esc(n.ip)})</option>`).join("");

  const wrap = document.createElement("div");
  wrap.id = "topoModal";
  wrap.className = "modal-backdrop";
  wrap.onclick = (e) => { if (e.target === wrap) closeTopoModal(); };
  wrap.innerHTML = `<div class="modal-box">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
      <div style="font-size:15px;font-weight:700;">Thêm liên kết thủ công (Live SNMP bps)</div>
      <button class="ti-close" onclick="closeTopoModal()">×</button>
    </div>
    <div class="ti-form">
      <label>Thiết bị A (nên chọn phía Upstream / Firewall / Core)</label>
      <select id="mlSrcDev" onchange="fillTopoPortSelect('mlSrcPort',this.value)">${devOpts}</select>
      <label>Cổng A (đo lưu lượng In/Out tại cổng này)</label>
      <select id="mlSrcPort"></select>
      <label>Thiết bị B</label>
      <select id="mlDstDev" onchange="fillTopoPortSelect('mlDstPort',this.value)">${devOpts}</select>
      <label>Cổng B</label>
      <select id="mlDstPort"></select>
      <label>Nhãn tùy chọn (để trống = tự ghép tên 2 cổng)</label>
      <input id="mlLabel" placeholder="Ví dụ: SRV_LACP ↔ Po1">
      <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:14px;">
        <button class="btn" onclick="closeTopoModal()">Hủy</button>
        <button class="btn btn-primary" onclick="submitAddManualLink()">Lưu liên kết</button>
      </div>
    </div>
  </div>`;
  document.body.appendChild(wrap);
  document.getElementById("mlSrcDev").value = srcDef;
  document.getElementById("mlDstDev").value = dstDef;
  fillTopoPortSelect("mlSrcPort", srcDef);
  fillTopoPortSelect("mlDstPort", dstDef);
}

async function submitAddManualLink() {
  const sk = document.getElementById("mlSrcDev").value;
  const dk = document.getElementById("mlDstDev").value;
  const sif = parseInt(document.getElementById("mlSrcPort").value || "0", 10);
  const dif = parseInt(document.getElementById("mlDstPort").value || "0", 10);
  const lbl = document.getElementById("mlLabel").value.trim();
  if (sk === dk) { alert("Vui lòng chọn 2 thiết bị khác nhau."); return; }
  try {
    await api("/api/topology/links", { method: "POST", body: JSON.stringify({ src_key: sk, src_if_index: sif, dst_key: dk, dst_if_index: dif, label: lbl }) });
    closeTopoModal();
    await loadTopology(true);
    topoToast("Đã thêm liên kết thủ công");
  } catch (e) { alert(e.message); }
}

function buildCleanExportSvg() {
  const svg = document.getElementById("topoSvg");
  if (!svg) return null;
  const zones = computeTopoZones();
  if (!zones.length) return null;
  const minX = Math.floor(Math.min(...zones.map(z => z.x)) - 32);
  const minY = Math.floor(Math.min(...zones.map(z => z.y)) - 36);
  const maxX = Math.ceil(Math.max(...zones.map(z => z.x + z.w)) + 32);
  const maxY = Math.ceil(Math.max(...zones.map(z => z.y + z.h)) + 36);
  const w = maxX - minX, h = maxY - minY;
  const cs = getComputedStyle(document.documentElement);
  const bgCol = cs.getPropertyValue("--topo-canvas").trim() || "#11141a";
  const clone = svg.cloneNode(true);
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  clone.setAttribute("width", String(w));
  clone.setAttribute("height", String(h));
  clone.setAttribute("viewBox", `${minX} ${minY} ${w} ${h}`);
  clone.removeAttribute("class");
  clone.querySelectorAll(".topo-dimmed").forEach(el => el.classList.remove("topo-dimmed"));
  clone.querySelectorAll(".topo-flow-anim,.topo-flow-slow").forEach(el => el.remove());
  const vp = clone.querySelector("#topoViewport");
  if (vp) vp.setAttribute("transform", "translate(0,0) scale(1)");
  const bg = clone.querySelector('rect[fill="url(#topoDotGrid)"]');
  if (bg) { bg.setAttribute("x", String(minX)); bg.setAttribute("y", String(minY)); bg.setAttribute("width", String(w)); bg.setAttribute("height", String(h)); bg.setAttribute("fill", bgCol); }
  const dotBg = document.createElementNS("http://www.w3.org/2000/svg", "rect");
  dotBg.setAttribute("x", String(minX)); dotBg.setAttribute("y", String(minY)); dotBg.setAttribute("width", String(w)); dotBg.setAttribute("height", String(h)); dotBg.setAttribute("fill", "url(#topoDotGrid)");
  if (bg && bg.nextSibling) clone.insertBefore(dotBg, bg.nextSibling);
  const rawStr = new XMLSerializer().serializeToString(clone);
  const svgStr = rawStr.replace(/var\((--[a-z0-9-]+)\)/gi, (_, k) => (cs.getPropertyValue(k).trim() || bgCol));
  return { svgStr, w, h, bgCol };
}

function exportTopoSvg() {
  const res = buildCleanExportSvg();
  if (!res) return;
  const blob = new Blob([res.svgStr], { type: "image/svg+xml;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `network_topology_${new Date().toISOString().slice(0,10)}.svg`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}

function exportTopoPng() {
  const res = buildCleanExportSvg();
  if (!res) return;
  const scale = 2;
  const img = new Image();
  const url = URL.createObjectURL(new Blob([res.svgStr], { type: "image/svg+xml;charset=utf-8" }));
  img.onload = () => {
    const canvas = document.createElement("canvas");
    canvas.width = Math.min(4800, res.w * scale);
    canvas.height = Math.min(3600, res.h * scale);
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = res.bgCol;
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    URL.revokeObjectURL(url);
    canvas.toBlob(b => {
      if (!b) return;
      const a = document.createElement("a");
      a.href = URL.createObjectURL(b);
      a.download = `network_topology_${new Date().toISOString().slice(0,10)}.png`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    }, "image/png");
  };
  img.src = url;
}
