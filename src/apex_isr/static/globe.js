/* Globe renderer for the Apex ISR console.
   Orthographic projection on a 2D canvas. Land polygons come from
   window.APEX_LAND (Natural Earth 1:110m, bundled in world.js). */

const DEG = Math.PI / 180;
const REGIME_COLOR = { LEO: '#5cc8ff', MEO: '#ffc857', GEO: '#ff7ab6' };
const DEFAULT_COLOR = '#9db0c7';

function clamp(value, low, high) {
  return Math.min(high, Math.max(low, value));
}

function rgba(hex, alpha) {
  const clean = hex.replace('#', '');
  const value = parseInt(clean.length === 3 ? clean.split('').map((c) => c + c).join('') : clean, 16);
  const red = (value >> 16) & 255;
  const green = (value >> 8) & 255;
  const blue = value & 255;
  return `rgba(${red}, ${green}, ${blue}, ${alpha})`;
}

function sunPosition(date) {
  const jd = date.getTime() / 86400000 + 2440587.5;
  const n = jd - 2451545.0;
  const meanLon = (280.46 + 0.9856474 * n) % 360;
  const meanAnom = (((357.528 + 0.9856003 * n) % 360) * Math.PI) / 180;
  const eclLon = ((meanLon + 1.915 * Math.sin(meanAnom) + 0.02 * Math.sin(2 * meanAnom)) * Math.PI) / 180;
  const obliquity = (23.439 * Math.PI) / 180;
  const dec = Math.asin(Math.sin(obliquity) * Math.sin(eclLon));
  const ra = Math.atan2(Math.cos(obliquity) * Math.sin(eclLon), Math.cos(eclLon)) / DEG;
  const gmstHours = (18.697374558 + 24.06570982441908 * n) % 24;
  const lon = ((ra - gmstHours * 15 + 540) % 360) - 180;
  return { lat: dec / DEG, lon };
}

export function createGlobe(canvas, { onSelect, onOverlay, onCursor, onMeasure } = {}) {
  const ctx = canvas.getContext('2d');
  const view = { lon0: 20, lat0: 16, zoom: 1 };
  let objects = [];
  let positions = new Map();
  let tracks = new Map();
  let selectedId = null;
  let hoverId = null;
  let overlays = [];
  let selectedOverlayKey = null;
  let hoverOverlayKey = null;
  let options = { tracks: true, night: true, labels: false, rotate: false };
  let timeMs = Date.now();
  let width = 640;
  let height = 640;
  let cx = 320;
  let cy = 320;
  let baseR = 240;
  let r = 240;
  let dragging = false;
  let lastX = 0;
  let lastY = 0;
  let moved = 0;
  let rotationHandle = 0;
  let measureMode = false;
  let measurePoints = [];
  let measureDown = null;
  const reducedMotion = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };

  function resize() {
    const rect = canvas.getBoundingClientRect();
    const cssWidth = Math.max(240, rect.width || canvas.clientWidth || 640);
    width = cssWidth;
    height = cssWidth;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    cx = width / 2;
    cy = height / 2;
    baseR = width * 0.38;
    r = baseR * view.zoom;
  }

  function project(latDeg, lonDeg) {
    const lat = latDeg * DEG;
    const lat0 = view.lat0 * DEG;
    const dlon = (lonDeg - view.lon0) * DEG;
    const cosLat = Math.cos(lat);
    const sinLat = Math.sin(lat);
    const cosD = Math.cos(dlon);
    const sinD = Math.sin(dlon);
    const cosC = Math.sin(lat0) * sinLat + Math.cos(lat0) * cosLat * cosD;
    const x = cosLat * sinD;
    const y = Math.cos(lat0) * sinLat - Math.sin(lat0) * cosLat * cosD;
    return { x: cx + x * r, y: cy - y * r, visible: cosC > 0 };
  }

  // Inverse orthographic projection: canvas pixel to geodetic latitude/longitude.
  function unproject(x, y) {
    const nx = (x - cx) / r;
    const ny = (cy - y) / r;
    const rho = Math.hypot(nx, ny);
    if (rho > 1) return null;
    const lat0 = view.lat0 * DEG;
    if (rho < 1e-9) return { lat: view.lat0, lon: view.lon0 };
    const c = Math.asin(rho);
    const sinC = Math.sin(c);
    const cosC = Math.cos(c);
    const lat = Math.asin(cosC * Math.sin(lat0) + (ny * sinC * Math.cos(lat0)) / rho);
    const lon =
      view.lon0 * DEG +
      Math.atan2(nx * sinC, rho * cosC * Math.cos(lat0) - ny * sinC * Math.sin(lat0));
    let lonDeg = lon / DEG;
    lonDeg = ((lonDeg + 540) % 360) - 180;
    return { lat: lat / DEG, lon: lonDeg };
  }

  function clampToLimb(x, y) {
    const dx = x - cx;
    const dy = y - cy;
    const length = Math.hypot(dx, dy) || 1;
    return { x: cx + (dx / length) * r, y: cy + (dy / length) * r };
  }

  function strokeCurve(points, color, lineWidth) {
    ctx.beginPath();
    let started = false;
    for (const [lat, lon] of points) {
      const p = project(lat, lon);
      if (!p.visible) {
        started = false;
        continue;
      }
      if (!started) {
        ctx.moveTo(p.x, p.y);
        started = true;
      } else {
        ctx.lineTo(p.x, p.y);
      }
    }
    ctx.strokeStyle = color;
    ctx.lineWidth = lineWidth;
    ctx.stroke();
  }

  function drawGraticule() {
    for (let lat = -60; lat <= 60; lat += 30) {
      const pts = [];
      for (let lon = -180; lon <= 180; lon += 3) pts.push([lat, lon]);
      strokeCurve(pts, lat === 0 ? 'rgba(150, 200, 240, 0.22)' : 'rgba(150, 200, 240, 0.11)', 0.7);
    }
    for (let lon = -180; lon < 180; lon += 30) {
      const pts = [];
      for (let lat = -90; lat <= 90; lat += 3) pts.push([lat, lon]);
      strokeCurve(pts, 'rgba(150, 200, 240, 0.11)', 0.7);
    }
  }

  function drawLand() {
    const rings = window.APEX_LAND || [];
    for (const ring of rings) {
      ctx.beginPath();
      let first = true;
      for (const [lon, lat] of ring) {
        const p = project(lat, lon);
        let x = p.x;
        let y = p.y;
        if (!p.visible) {
          const q = clampToLimb(x, y);
          x = q.x;
          y = q.y;
        }
        if (first) {
          ctx.moveTo(x, y);
          first = false;
        } else {
          ctx.lineTo(x, y);
        }
      }
      ctx.closePath();
      ctx.fillStyle = '#1f3d4d';
      ctx.fill();
      ctx.strokeStyle = 'rgba(132, 196, 222, 0.32)';
      ctx.lineWidth = 0.7;
      ctx.stroke();
    }
  }

  function drawNight() {
    const sun = sunPosition(new Date(timeMs));
    const sd = sun.lat * DEG;
    const sl = sun.lon * DEG;
    const s = [Math.cos(sd) * Math.cos(sl), Math.cos(sd) * Math.sin(sl), Math.sin(sd)];
    const u = [-Math.sin(sl), Math.cos(sl), 0];
    const v = [s[1] * u[2] - s[2] * u[1], s[2] * u[0] - s[0] * u[2], s[0] * u[1] - s[1] * u[0]];
    const steps = 96;
    ctx.beginPath();
    for (let i = 0; i <= steps; i += 1) {
      const theta = (i / steps) * Math.PI * 2;
      const px = Math.cos(theta) * u[0] + Math.sin(theta) * v[0];
      const py = Math.cos(theta) * u[1] + Math.sin(theta) * v[1];
      const pz = Math.cos(theta) * u[2] + Math.sin(theta) * v[2];
      const lat = Math.asin(clamp(pz, -1, 1)) / DEG;
      const lon = Math.atan2(py, px) / DEG;
      const p = project(lat, lon);
      let x = p.x;
      let y = p.y;
      if (!p.visible) {
        const q = clampToLimb(x, y);
        x = q.x;
        y = q.y;
      }
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.closePath();
    ctx.fillStyle = 'rgba(2, 6, 14, 0.52)';
    ctx.fill();
  }

  function drawTracks() {
    if (!options.tracks && !selectedId) return;
    for (const [id, points] of tracks) {
      const obj = objects.find((item) => item.id === id);
      const selected = id === selectedId;
      if (!options.tracks && !selected) continue;
      if (!obj || !points || points.length < 2) continue;
      const color = REGIME_COLOR[obj.regime] || DEFAULT_COLOR;
      ctx.beginPath();
      let started = false;
      for (const point of points) {
        const p = project(point.lat, point.lon);
        if (!p.visible) {
          started = false;
          continue;
        }
        if (!started) {
          ctx.moveTo(p.x, p.y);
          started = true;
        } else {
          ctx.lineTo(p.x, p.y);
        }
      }
      ctx.strokeStyle = rgba(color, selected ? 0.9 : 0.28);
      ctx.lineWidth = selected ? 1.8 : 1;
      ctx.stroke();
    }
  }

  function drawLabel(text, x, y, color, strong) {
    ctx.font = `${strong ? 700 : 600} 11.5px ui-sans-serif, -apple-system, "Segoe UI", Roboto, sans-serif`;
    const metrics = ctx.measureText(text);
    const padX = 6;
    const boxW = metrics.width + padX * 2;
    const boxH = 19;
    let bx = x + 8;
    let by = y - 24;
    if (bx + boxW > width - 4) bx = x - boxW - 8;
    if (by < 4) by = y + 12;
    if (bx < 4) bx = 4;
    ctx.fillStyle = 'rgba(5, 10, 18, 0.86)';
    ctx.strokeStyle = rgba(color, strong ? 0.75 : 0.4);
    ctx.lineWidth = 1;
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(bx, by, boxW, boxH, 6);
    else ctx.rect(bx, by, boxW, boxH);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = '#e8eef7';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, bx + padX, by + boxH / 2 + 0.5);
    ctx.textBaseline = 'alphabetic';
  }

  function drawOverlays() {
    for (const overlay of overlays) {
      const lat = Number(overlay.lat);
      const lon = Number(overlay.lon);
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) continue;
      const p = project(lat, lon);
      if (!p.visible) continue;
      const color = overlay.color || DEFAULT_COLOR;
      const selected = overlay.key === selectedOverlayKey;
      const hovered = overlay.key === hoverOverlayKey;
      if (overlay.kind === 'aircraft') {
        ctx.save();
        ctx.translate(p.x, p.y);
        ctx.rotate((Number(overlay.track) || 0) * DEG);
        ctx.beginPath();
        ctx.moveTo(0, -5.4);
        ctx.lineTo(3.7, 4.4);
        ctx.lineTo(0, 2.1);
        ctx.lineTo(-3.7, 4.4);
        ctx.closePath();
        ctx.fillStyle = color;
        ctx.fill();
        ctx.strokeStyle = 'rgba(6, 12, 22, 0.9)';
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.restore();
        if (selected || hovered) {
          ctx.beginPath();
          ctx.arc(p.x, p.y, 8.2, 0, Math.PI * 2);
          ctx.strokeStyle = rgba(color, 0.95);
          ctx.lineWidth = 1.3;
          ctx.stroke();
        }
      } else if (overlay.kind === 'conflict') {
        const half = selected || hovered ? 5.7 : 4.4;
        ctx.beginPath();
        ctx.moveTo(p.x, p.y - half);
        ctx.lineTo(p.x + half, p.y);
        ctx.lineTo(p.x, p.y + half);
        ctx.lineTo(p.x - half, p.y);
        ctx.closePath();
        ctx.fillStyle = rgba(color, overlay.ring ? 0.9 : 0.56);
        ctx.fill();
        ctx.strokeStyle = color;
        ctx.lineWidth = 1.1;
        ctx.stroke();
        if (overlay.ring) {
          ctx.beginPath();
          ctx.arc(p.x, p.y, half + 3.4, 0, Math.PI * 2);
          ctx.strokeStyle = rgba(color, 0.45);
          ctx.lineWidth = 1;
          ctx.stroke();
        }
      } else {
        const radius = Number(overlay.size) || (selected || hovered ? 5 : 3.4);
        const glowRadius = selected ? 12.5 : hovered ? 9.5 : 6.4;
        const glow = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, glowRadius);
        glow.addColorStop(0, rgba(color, selected ? 0.46 : 0.28));
        glow.addColorStop(1, rgba(color, 0));
        ctx.fillStyle = glow;
        ctx.beginPath();
        ctx.arc(p.x, p.y, glowRadius, 0, Math.PI * 2);
        ctx.fill();
        ctx.beginPath();
        ctx.arc(p.x, p.y, radius, 0, Math.PI * 2);
        ctx.fillStyle = color;
        ctx.fill();
        ctx.lineWidth = 1;
        ctx.strokeStyle = 'rgba(6, 12, 22, 0.9)';
        ctx.stroke();
        if (selected || hovered) {
          ctx.beginPath();
          ctx.arc(p.x, p.y, radius + 4.4, 0, Math.PI * 2);
          ctx.strokeStyle = rgba(color, 0.9);
          ctx.lineWidth = 1.2;
          ctx.stroke();
        }
      }
      if (selected || hovered) {
        drawLabel(String(overlay.label || overlay.title || 'Feature'), p.x, p.y, color, selected || hovered);
      }
    }
  }

  function drawMarkers() {
    for (const obj of objects) {
      const pos = positions.get(obj.id);
      if (!pos) continue;
      const p = project(pos.lat, pos.lon);
      if (!p.visible) continue;
      const selected = obj.id === selectedId;
      const hovered = obj.id === hoverId;
      const color = REGIME_COLOR[obj.regime] || DEFAULT_COLOR;
      const glowRadius = selected ? 15 : hovered ? 11 : 7;
      const glow = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, glowRadius);
      glow.addColorStop(0, rgba(color, selected ? 0.55 : 0.38));
      glow.addColorStop(1, rgba(color, 0));
      ctx.fillStyle = glow;
      ctx.beginPath();
      ctx.arc(p.x, p.y, glowRadius, 0, Math.PI * 2);
      ctx.fill();

      ctx.beginPath();
      ctx.arc(p.x, p.y, selected ? 4.6 : hovered ? 3.8 : 3.1, 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.fill();
      ctx.lineWidth = 1.2;
      ctx.strokeStyle = 'rgba(6, 12, 22, 0.9)';
      ctx.stroke();

      if (selected) {
        ctx.beginPath();
        ctx.arc(p.x, p.y, 9.5, 0, Math.PI * 2);
        ctx.strokeStyle = rgba(color, 0.9);
        ctx.lineWidth = 1.4;
        ctx.stroke();
      }
      if (options.labels || selected || hovered) {
        drawLabel(obj.name, p.x, p.y, color, selected || hovered);
      }
    }
  }

  function drawMeasure() {
    if (!measurePoints.length) return;
    const color = '#5cc8ff';
    ctx.save();
    if (measurePoints.length === 2) {
      const first = measurePoints[0];
      const second = measurePoints[1];
      const lat1 = first.lat * DEG;
      const lon1 = first.lon * DEG;
      const lat2 = second.lat * DEG;
      const lon2 = second.lon * DEG;
      const x1 = Math.cos(lat1) * Math.cos(lon1);
      const y1 = Math.cos(lat1) * Math.sin(lon1);
      const z1 = Math.sin(lat1);
      const x2 = Math.cos(lat2) * Math.cos(lon2);
      const y2 = Math.cos(lat2) * Math.sin(lon2);
      const z2 = Math.sin(lat2);
      const omega = Math.acos(clamp(x1 * x2 + y1 * y2 + z1 * z2, -1, 1));
      if (omega > 1e-8) {
        const steps = 72;
        ctx.beginPath();
        let started = false;
        for (let i = 0; i <= steps; i += 1) {
          const t = i / steps;
          const s1 = Math.sin((1 - t) * omega) / Math.sin(omega);
          const s2 = Math.sin(t * omega) / Math.sin(omega);
          const x = s1 * x1 + s2 * x2;
          const y = s1 * y1 + s2 * y2;
          const z = s1 * z1 + s2 * z2;
          const lat = Math.atan2(z, Math.hypot(x, y)) / DEG;
          const lon = Math.atan2(y, x) / DEG;
          const p = project(lat, lon);
          if (!p.visible) {
            started = false;
            continue;
          }
          if (!started) {
            ctx.moveTo(p.x, p.y);
            started = true;
          } else {
            ctx.lineTo(p.x, p.y);
          }
        }
        ctx.strokeStyle = 'rgba(92, 200, 255, 0.95)';
        ctx.lineWidth = 1.8;
        ctx.setLineDash([5, 4]);
        ctx.stroke();
      }
    }
    ctx.setLineDash([]);
    measurePoints.forEach((point, index) => {
      const p = project(point.lat, point.lon);
      if (!p.visible) return;
      ctx.beginPath();
      ctx.arc(p.x, p.y, 5.2, 0, Math.PI * 2);
      ctx.fillStyle = 'rgba(5, 10, 18, 0.92)';
      ctx.fill();
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.8;
      ctx.stroke();
      ctx.fillStyle = '#e8eef7';
      ctx.font = '700 9px ui-monospace, SFMono-Regular, Menlo, monospace';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(index === 0 ? 'A' : 'B', p.x, p.y + 0.5);
    });
    ctx.restore();
  }

  function draw() {
    r = baseR * view.zoom;
    ctx.clearRect(0, 0, width, height);

    const glow = ctx.createRadialGradient(cx, cy, r * 0.94, cx, cy, r * 1.18);
    glow.addColorStop(0, 'rgba(92, 200, 255, 0.20)');
    glow.addColorStop(1, 'rgba(92, 200, 255, 0)');
    ctx.fillStyle = glow;
    ctx.beginPath();
    ctx.arc(cx, cy, r * 1.2, 0, Math.PI * 2);
    ctx.fill();

    const ocean = ctx.createRadialGradient(cx - r * 0.35, cy - r * 0.4, r * 0.08, cx, cy, r * 1.03);
    ocean.addColorStop(0, '#173a5b');
    ocean.addColorStop(0.55, '#0c2137');
    ocean.addColorStop(1, '#050d17');
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fillStyle = ocean;
    ctx.fill();

    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.clip();
    drawGraticule();
    drawLand();
    if (options.night) drawNight();
    const rimShade = ctx.createRadialGradient(cx, cy, r * 0.74, cx, cy, r);
    rimShade.addColorStop(0, 'rgba(0, 0, 0, 0)');
    rimShade.addColorStop(1, 'rgba(0, 0, 0, 0.42)');
    ctx.fillStyle = rimShade;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.strokeStyle = 'rgba(92, 200, 255, 0.45)';
    ctx.lineWidth = 1.2;
    ctx.stroke();

    drawTracks();
    drawOverlays();
    drawMarkers();
    drawMeasure();

    let visible = 0;
    for (const obj of objects) {
      const pos = positions.get(obj.id);
      if (pos && project(pos.lat, pos.lon).visible) visible += 1;
    }
    let visibleFeatures = 0;
    for (const overlay of overlays) {
      const lat = Number(overlay.lat);
      const lon = Number(overlay.lon);
      if (Number.isFinite(lat) && Number.isFinite(lon) && project(lat, lon).visible) visibleFeatures += 1;
    }
    const selected = objects.find((item) => item.id === selectedId);
    canvas.setAttribute(
      'aria-label',
      `Orthographic globe: ${visible} of ${objects.length} objects on the visible hemisphere` +
        (visibleFeatures ? `; ${visibleFeatures} live features on the visible hemisphere` : '') +
        (selected ? `; selected ${selected.name}` : '')
    );
  }

  function pickOverlay(x, y) {
    let best = null;
    let bestDistance = 13;
    for (const overlay of overlays) {
      const lat = Number(overlay.lat);
      const lon = Number(overlay.lon);
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) continue;
      const p = project(lat, lon);
      if (!p.visible) continue;
      const distance = Math.hypot(p.x - x, p.y - y);
      const limit = overlay.kind === 'aircraft' ? 9.5 : 13;
      if (distance < limit && distance < bestDistance) {
        bestDistance = distance;
        best = overlay;
      }
    }
    return best;
  }

  function pickObject(x, y) {
    let best = null;
    let bestDistance = 16;
    for (const obj of objects) {
      const pos = positions.get(obj.id);
      if (!pos) continue;
      const p = project(pos.lat, pos.lon);
      if (!p.visible) continue;
      const distance = Math.hypot(p.x - x, p.y - y);
      if (distance < bestDistance) {
        bestDistance = distance;
        best = obj.id;
      }
    }
    return best;
  }

  // pointer coordinates are client px; the canvas may be CSS-scaled.
  function pointForEvent(event) {
    const rect = canvas.getBoundingClientRect();
    const sx = width / rect.width;
    return { x: (event.clientX - rect.left) * sx, y: (event.clientY - rect.top) * sx };
  }

  function tick() {
    rotationHandle = 0;
    if (!options.rotate || reducedMotion.matches || dragging || document.hidden) return;
    view.lon0 = (view.lon0 + 0.08) % 360;
    draw();
    rotationHandle = requestAnimationFrame(tick);
  }

  function syncRotation() {
    if (options.rotate && !rotationHandle && !reducedMotion.matches) {
      rotationHandle = requestAnimationFrame(tick);
    }
  }

  function pointerDown(event) {
    if (event.button !== undefined && event.button !== 0 && event.pointerType === 'mouse') return;
    if (measureMode) {
      const point = pointForEvent(event);
      measureDown = { x: point.x, y: point.y };
      try {
        canvas.setPointerCapture(event.pointerId);
      } catch {
        /* pointer capture is best-effort */
      }
      return;
    }
    dragging = true;
    moved = 0;
    if (typeof onCursor === 'function') onCursor(null);
    lastX = event.clientX;
    lastY = event.clientY;
    canvas.classList.add('dragging');
    try {
      canvas.setPointerCapture(event.pointerId);
    } catch {
      /* pointer capture is best-effort */
    }
  }

  function pointerMove(event) {
    const point = pointForEvent(event);
    if (dragging) {
      const dx = event.clientX - lastX;
      const dy = event.clientY - lastY;
      lastX = event.clientX;
      lastY = event.clientY;
      moved += Math.abs(dx) + Math.abs(dy);
      view.lon0 -= dx * 0.33;
      view.lat0 = clamp(view.lat0 + dy * 0.33, -75, 75);
      if (typeof onCursor === 'function') onCursor(null);
      draw();
      return;
    }
    if (typeof onCursor === 'function') onCursor(unproject(point.x, point.y));
    if (measureMode) {
      if (hoverId || hoverOverlayKey) {
        hoverId = null;
        hoverOverlayKey = null;
        draw();
      }
      return;
    }
    const overlayHit = pickOverlay(point.x, point.y);
    const hit = overlayHit ? null : pickObject(point.x, point.y);
    const nextKey = overlayHit ? `feature:${overlayHit.key}` : hit;
    const previousKey = hoverOverlayKey ? `feature:${hoverOverlayKey}` : hoverId;
    if (nextKey !== previousKey) {
      hoverId = hit;
      hoverOverlayKey = overlayHit ? overlayHit.key : null;
      canvas.style.cursor = nextKey ? 'pointer' : 'grab';
      draw();
    }
  }

  function pointerUp(event) {
    if (measureMode) {
      if (!measureDown) return;
      const start = measureDown;
      measureDown = null;
      const point = pointForEvent(event);
      if (Math.hypot(point.x - start.x, point.y - start.y) < 6) {
        const geo = unproject(point.x, point.y);
        if (geo) {
          if (measurePoints.length >= 2) measurePoints = [];
          measurePoints.push(geo);
          if (typeof onMeasure === 'function') onMeasure(measurePoints.map((p) => ({ ...p })));
          draw();
        }
      }
      return;
    }
    if (!dragging) return;
    dragging = false;
    canvas.classList.remove('dragging');
    if (moved < 5) {
      const point = pointForEvent(event);
      const overlay = pickOverlay(point.x, point.y);
      if (overlay) {
        selectedOverlayKey = overlay.key;
        selectedId = null;
        draw();
        if (typeof onOverlay === 'function') onOverlay(overlay.key);
        return;
      }
      if (typeof onSelect === 'function') onSelect(pickObject(point.x, point.y));
    }
  }

  function pointerCancel() {
    dragging = false;
    measureDown = null;
    canvas.classList.remove('dragging');
  }

  function keyDown(event) {
    const key = event.key;
    let handled = true;
    if (key === 'ArrowLeft') view.lon0 -= 5;
    else if (key === 'ArrowRight') view.lon0 += 5;
    else if (key === 'ArrowUp') view.lat0 = clamp(view.lat0 + 3, -75, 75);
    else if (key === 'ArrowDown') view.lat0 = clamp(view.lat0 - 3, -75, 75);
    else if (key === '+' || key === '=') view.zoom = clamp(view.zoom * 1.08, 0.8, 1.32);
    else if (key === '-' || key === '_') view.zoom = clamp(view.zoom * 0.92, 0.8, 1.32);
    else if (key === 'r' || key === 'R' || key === '0') {
      view.lon0 = 20;
      view.lat0 = 16;
      view.zoom = 1;
    } else if ((key === 'Enter' || key === ' ') && (hoverOverlayKey || hoverId)) {
      if (hoverOverlayKey) {
        selectedOverlayKey = hoverOverlayKey;
        selectedId = null;
        draw();
        if (typeof onOverlay === 'function') onOverlay(hoverOverlayKey);
      } else if (typeof onSelect === 'function') onSelect(hoverId);
    } else handled = false;
    if (handled) {
      event.preventDefault();
      draw();
    }
  }

  function wheel(event) {
    event.preventDefault();
    view.zoom = clamp(view.zoom * (event.deltaY < 0 ? 1.08 : 0.92), 0.8, 1.32);
    draw();
  }

  canvas.addEventListener('pointerdown', pointerDown);
  canvas.addEventListener('pointermove', pointerMove);
  canvas.addEventListener('pointerup', pointerUp);
  canvas.addEventListener('pointercancel', pointerCancel);
  canvas.addEventListener('pointerleave', () => {
    if (typeof onCursor === 'function') onCursor(null);
    if (hoverId || hoverOverlayKey) {
      hoverId = null;
      hoverOverlayKey = null;
      canvas.style.cursor = 'grab';
      draw();
    }
  });
  canvas.addEventListener('keydown', keyDown);
  canvas.addEventListener('wheel', wheel, { passive: false });
  canvas.addEventListener('dblclick', () => {
    if (measureMode) return;
    view.lon0 = 20;
    view.lat0 = 16;
    view.zoom = 1;
    draw();
  });

  if (window.ResizeObserver) {
    const observer = new ResizeObserver(() => {
      resize();
      draw();
    });
    observer.observe(canvas);
  } else {
    window.addEventListener('resize', () => {
      resize();
      draw();
    });
  }
  window.addEventListener('load', () => {
    resize();
    draw();
  });

  resize();
  draw();

  return {
    setData(nextObjects, nextPositions, nextTracks, nextTimeMs) {
      objects = nextObjects || [];
      positions = nextPositions || new Map();
      tracks = nextTracks || new Map();
      if (nextTimeMs !== undefined) timeMs = nextTimeMs;
      draw();
    },
    setSelected(id) {
      selectedId = id;
      if (selectedOverlayKey && id != null) selectedOverlayKey = null;
      draw();
    },
    setOverlays(nextOverlays) {
      overlays = Array.isArray(nextOverlays) ? nextOverlays : [];
      if (selectedOverlayKey && !overlays.some((item) => item.key === selectedOverlayKey)) selectedOverlayKey = null;
      if (hoverOverlayKey && !overlays.some((item) => item.key === hoverOverlayKey)) hoverOverlayKey = null;
      draw();
    },
    setOverlaySelected(key) {
      selectedOverlayKey = key || null;
      if (selectedOverlayKey) selectedId = null;
      draw();
    },
    clearOverlaySelection() {
      selectedOverlayKey = null;
      hoverOverlayKey = null;
      draw();
    },
    focusOnOverlay(key) {
      const overlay = overlays.find((item) => item.key === key);
      if (overlay) {
        const lat = Number(overlay.lat);
        const lon = Number(overlay.lon);
        if (Number.isFinite(lat) && Number.isFinite(lon)) {
          view.lon0 = lon;
          view.lat0 = clamp(lat * 0.6, -60, 60);
        }
      }
      draw();
    },
    focusOn(id) {
      selectedId = id;
      const pos = positions.get(id);
      if (pos) {
        view.lon0 = pos.lon;
        view.lat0 = clamp(pos.lat * 0.6, -60, 60);
      }
      draw();
    },
    setOptions(patch) {
      options = { ...options, ...patch };
      syncRotation();
      draw();
    },
    zoomBy(factor) {
      view.zoom = clamp(view.zoom * factor, 0.8, 1.32);
      draw();
    },
    reset() {
      view.lon0 = 20;
      view.lat0 = 16;
      view.zoom = 1;
      draw();
    },
    focusRegion(lat, lon, zoom = 1) {
      view.lon0 = lon;
      view.lat0 = clamp(lat, -75, 75);
      view.zoom = clamp(zoom, 0.8, 1.32);
      draw();
    },
    setMeasureMode(enabled) {
      measureMode = Boolean(enabled);
      measurePoints = [];
      measureDown = null;
      dragging = false;
      moved = 0;
      hoverId = null;
      hoverOverlayKey = null;
      canvas.classList.remove('dragging');
      canvas.classList.toggle('measuring', measureMode);
      canvas.style.cursor = '';
      if (typeof onMeasure === 'function') onMeasure([]);
      draw();
    },
    getView() {
      return { ...view };
    },
  };
}