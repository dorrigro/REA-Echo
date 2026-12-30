// Renderizador acústico do anel de 12 LEDs RGB do Echo Dot 3 (ES Module puro, zero dependências).
// Matemática inspirada diretamente em references/echo-dot-assist/web/ring.js:
//   - LED 0 no topo (-PI/2), sentido horário
//   - Difusor gaussiano suave (RING_SIGMA = 0.30 LEDs) com brilho glow em camada "lighter"
//   - Direção do falante padrão RING_TALKER = 10.5 (entre LEDs 10 e 11)
//   - Textura procedural de tecido acústico 100% offline e adaptação sutil por lux (TSL2572)

export const RING_LEDS = 12;
export const RING_R = 0.80;
export const RING_W = 0.105;
export const RING_SIGMA = 0.30;
export const RING_OFF = [34, 41, 50];
export const RING_TALKER = 10.5;

export function ledAngle(i, n = RING_LEDS) {
  return -Math.PI / 2 + (i * 2 * Math.PI) / n;
}

export function isLit(c) {
  return !!(c && (c[0] > 0 || c[1] > 0 || c[2] > 0));
}

export function clampByte(v) {
  const n = Math.round(Number(v) || 0);
  return n < 0 ? 0 : n > 255 ? 255 : n;
}

export function normalizeColor(c) {
  if (!c) return [0, 0, 0];
  if (Array.isArray(c)) {
    return [clampByte(c[0]), clampByte(c[1]), clampByte(c[2])];
  }
  if (typeof c === 'string') {
    const clean = c.replace('#', '').trim();
    if (clean.length === 3) {
      return [
        parseInt(clean[0] + clean[0], 16) || 0,
        parseInt(clean[1] + clean[1], 16) || 0,
        parseInt(clean[2] + clean[2], 16) || 0,
      ];
    }
    if (clean.length >= 6) {
      return [
        parseInt(clean.slice(0, 2), 16) || 0,
        parseInt(clean.slice(2, 4), 16) || 0,
        parseInt(clean.slice(4, 6), 16) || 0,
      ];
    }
  }
  if (typeof c === 'object' && 'r' in c) {
    return [clampByte(c.r), clampByte(c.g), clampByte(c.b)];
  }
  return [0, 0, 0];
}

export function normalizeFrame(raw, n = RING_LEDS) {
  const out = Array.from({ length: n }, () => [0, 0, 0]);
  if (!Array.isArray(raw)) return out;
  for (let i = 0; i < Math.min(n, raw.length); i++) {
    out[i] = normalizeColor(raw[i]);
  }
  return out;
}

export function blackFrame(n = RING_LEDS) {
  return Array.from({ length: n }, () => [0, 0, 0]);
}

function rgbStr(c) {
  return `rgb(${clampByte(c[0])},${clampByte(c[1])},${clampByte(c[2])})`;
}

// Mistura gaussiana circular entre LEDs vizinhos (mesma física do difusor de ring.js)
export function lightAt(px, u) {
  const n = px.length || RING_LEDS;
  const out = [0, 0, 0];
  const inv2s2 = 1 / (2 * RING_SIGMA * RING_SIGMA);
  for (let i = 0; i < n; i++) {
    const c = px[i];
    if (!isLit(c)) continue;
    let d = Math.abs(u - i) % n;
    if (d > n / 2) d = n - d;
    if (d > 1.65) continue;
    const w = Math.exp(-(d * d) * inv2s2);
    out[0] += c[0] * w;
    out[1] += c[1] * w;
    out[2] += c[2] * w;
  }
  return out;
}

// Cache procedural da textura de tecido acústico para não recalcular por frame
let fabricCanvasCache = null;
let fabricSizeCache = 0;

function getFabricTexture(size) {
  const target = Math.min(640, Math.max(240, Math.round(size)));
  if (fabricCanvasCache && fabricSizeCache === target) return fabricCanvasCache;

  const cv = document.createElement('canvas');
  cv.width = cv.height = target;
  const ctx = cv.getContext('2d');

  // Base grafite escura inspirada no tecido acústico Echo Dot 3 (Carvão)
  ctx.fillStyle = '#181e25';
  ctx.fillRect(0, 0, target, target);

  const step = Math.max(4, Math.round(target / 64));
  for (let y = 0; y < target; y += step) {
    for (let x = 0; x < target; x += step) {
      const parity = ((Math.floor(x / step) + Math.floor(y / step)) & 1) === 0;
      const hash = Math.sin(x * 12.9898 + y * 78.233) * 43758.5453;
      const jitter = (hash - Math.floor(hash)) * 10 - 5;
      const base = parity ? 33 + jitter : 21 + jitter;
      ctx.fillStyle = `rgb(${clampByte(base)},${clampByte(base + 4)},${clampByte(base + 9)})`;
      ctx.fillRect(x, y, step - 1, step - 1);
      ctx.fillStyle = parity ? 'rgba(255,255,255,0.035)' : 'rgba(0,0,0,0.22)';
      ctx.fillRect(x, y, step - 1, 1);
    }
  }

  fabricCanvasCache = cv;
  fabricSizeCache = target;
  return cv;
}

const supportsFilter = (() => {
  try {
    const test = document.createElement('canvas').getContext('2d');
    return test && 'filter' in test;
  } catch {
    return false;
  }
})();

/**
 * Desenha o anel físico completo do Echo Dot 3 em um `<canvas>`.
 * @param {HTMLCanvasElement} canvas
 * @param {Array<[number,number,number]>} rawPx - 12 cores RGB [0..255]
 * @param {Object} opts
 * @param {number|null} [opts.talker=null] - índice de direção (0..11 ou 10.5)
 * @param {number} [opts.lux=120] - luminosidade ambiente TSL2572 (adapta contraste)
 * @param {boolean} [opts.nightMode=false] - modo noturno ativo
 * @param {boolean} [opts.muted=false] - microfones mutados (latch físico)
 * @param {boolean} [opts.showLabels=true] - mostra numeração discreta dos LEDs 0..11
 * @param {number} [opts.brightness=1.0] - ganho de brilho [0.05..1.0]
 * @param {string} [opts.patternName='idle'] - rótulo sutil no centro
 */
export function drawEchoRing(canvas, rawPx, opts = {}) {
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  const s = canvas.width;
  const c = s / 2;
  const r = c * RING_R;
  const w = c * RING_W;
  const px = normalizeFrame(rawPx, RING_LEDS);

  const lux = Number.isFinite(opts.lux) ? opts.lux : 120;
  const nightMode = !!opts.nightMode;
  const ambientFactor = Math.max(0, Math.min(1, lux / 200));
  const brightness = Math.max(0.08, Math.min(1, Number.isFinite(opts.brightness) ? opts.brightness : 1));
  const talker = opts.talker === undefined ? RING_TALKER : opts.talker;
  const showLabels = opts.showLabels !== false;

  ctx.clearRect(0, 0, s, s);

  // Halo externo ambiente suave (mais visível em quarto escuro)
  const scaled = px.map((col) => [
    clampByte(col[0] * brightness),
    clampByte(col[1] * brightness),
    clampByte(col[2] * brightness),
  ]);
  let avgR = 0, avgG = 0, avgB = 0;
  for (const col of scaled) {
    avgR += col[0]; avgG += col[1]; avgB += col[2];
  }
  avgR /= RING_LEDS; avgG /= RING_LEDS; avgB /= RING_LEDS;
  const avgLum = avgR + avgG + avgB;

  if (avgLum > 4) {
    const haloAlpha = (nightMode ? 0.32 : 0.22) * Math.min(1, avgLum / 380);
    const halo = ctx.createRadialGradient(c, c, r * 0.75, c, c, c);
    halo.addColorStop(0, `rgba(${clampByte(avgR)},${clampByte(avgG)},${clampByte(avgB)},${haloAlpha.toFixed(3)})`);
    halo.addColorStop(0.65, `rgba(${clampByte(avgR)},${clampByte(avgG)},${clampByte(avgB)},${(haloAlpha * 0.35).toFixed(3)})`);
    halo.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = halo;
    ctx.fillRect(0, 0, s, s);
  }

  // Corpo externo com textura de tecido acústico (aro lateral)
  const bodyR = c * 0.90;
  ctx.save();
  ctx.beginPath();
  ctx.arc(c, c, bodyR, 0, Math.PI * 2);
  ctx.clip();
  ctx.drawImage(getFabricTexture(s), 0, 0, s, s);

  // Iluminação de topo sobre o tecido (reage levemente ao sensor TSL2572 lux)
  const topLight = ctx.createRadialGradient(c * 0.92, c * 0.78, c * 0.08, c, c, bodyR);
  const sheen = 0.06 + ambientFactor * 0.09;
  topLight.addColorStop(0, `rgba(255,255,255,${sheen.toFixed(3)})`);
  topLight.addColorStop(0.55, 'rgba(18,22,28,0.35)');
  topLight.addColorStop(1, nightMode ? 'rgba(0,0,0,0.72)' : 'rgba(0,0,0,0.52)');
  ctx.fillStyle = topLight;
  ctx.fillRect(0, 0, s, s);
  ctx.restore();

  // Tampo central fosco do Echo Dot 3 (superfície onde ficam os 4 botões e 4 furos de mic)
  const deckR = c * 0.84;
  const deckGrad = ctx.createRadialGradient(c, c * 0.88, c * 0.05, c, c, deckR);
  const d0 = Math.round(35 + ambientFactor * 14);
  const d1 = Math.round(23 + ambientFactor * 8);
  const d2 = Math.round(16 + ambientFactor * 5);
  deckGrad.addColorStop(0, `rgb(${d0},${d0 + 5},${d0 + 11})`);
  deckGrad.addColorStop(0.75, `rgb(${d1},${d1 + 4},${d1 + 8})`);
  deckGrad.addColorStop(1, `rgb(${d2},${d2 + 3},${d2 + 6})`);
  ctx.beginPath();
  ctx.arc(c, c, deckR, 0, Math.PI * 2);
  ctx.fillStyle = deckGrad;
  ctx.fill();

  // Chanfro sutil de acabamento
  ctx.beginPath();
  ctx.arc(c, c, bodyR, 0, Math.PI * 2);
  ctx.lineWidth = Math.max(1.5, c * 0.012);
  ctx.strokeStyle = `rgba(255,255,255,${(0.06 + ambientFactor * 0.06).toFixed(3)})`;
  ctx.stroke();

  // Canal/sulco do anel difusor
  ctx.beginPath();
  ctx.arc(c, c, r, 0, Math.PI * 2);
  ctx.lineWidth = w * 1.48;
  ctx.strokeStyle = '#090c10';
  ctx.stroke();

  // Difusor apagado (base translúcida)
  ctx.beginPath();
  ctx.arc(c, c, r, 0, Math.PI * 2);
  ctx.lineWidth = w;
  ctx.strokeStyle = rgbStr(RING_OFF);
  ctx.stroke();

  // Camada luminosa com difusão gaussiana circular
  const slices = Math.max(96, Math.min(240, Math.round(s * 0.9)));
  const cols = Array.from({ length: slices }, (_, k) => lightAt(scaled, (k * RING_LEDS) / slices));
  const anyLit = cols.some((col) => col[0] + col[1] + col[2] >= 3);

  if (anyLit) {
    const lightCv = document.createElement('canvas');
    lightCv.width = lightCv.height = s;
    const lctx = lightCv.getContext('2d');
    lctx.lineWidth = w;
    lctx.lineCap = 'butt';

    if (typeof lctx.createConicGradient === 'function') {
      const conic = lctx.createConicGradient(-Math.PI / 2, c, c);
      for (let k = 0; k < slices; k++) {
        conic.addColorStop(k / slices, rgbStr(cols[k]));
      }
      conic.addColorStop(1, rgbStr(cols[0]));
      lctx.beginPath();
      lctx.arc(c, c, r, 0, Math.PI * 2);
      lctx.strokeStyle = conic;
      lctx.stroke();
    } else {
      for (let k = 0; k < slices; k++) {
        if (cols[k][0] + cols[k][1] + cols[k][2] < 3) continue;
        const a0 = -Math.PI / 2 + ((k - 0.5) * 2 * Math.PI) / slices;
        lctx.beginPath();
        lctx.arc(c, c, r, a0, a0 + (2 * Math.PI) / slices + 0.015);
        lctx.strokeStyle = rgbStr(cols[k]);
        lctx.stroke();
      }
    }

    // Passo 1: glow difuso
    if (supportsFilter) {
      ctx.save();
      ctx.filter = `blur(${Math.max(2, c * 0.068).toFixed(1)}px)`;
      ctx.globalCompositeOperation = 'lighter';
      ctx.globalAlpha = nightMode ? 0.95 : 0.82;
      ctx.drawImage(lightCv, 0, 0);
      ctx.restore();
    }

    // Passo 2: anel principal nítido
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.drawImage(lightCv, 0, 0);
    ctx.restore();

    // Passo 3: leve brilho especular interno no difusor
    ctx.save();
    ctx.beginPath();
    ctx.arc(c, c, r - w * 0.2, 0, Math.PI * 2);
    ctx.lineWidth = Math.max(1, w * 0.14);
    ctx.strokeStyle = 'rgba(255,255,255,0.22)';
    ctx.stroke();
    ctx.restore();
  }

  // Pontos de microfone (array de 4 cápsulas físicas no tampo)
  const micRadius = c * 0.54;
  for (let m = 0; m < 4; m++) {
    const ma = -Math.PI / 4 + (m * Math.PI) / 2;
    const mx = c + Math.cos(ma) * micRadius;
    const my = c + Math.sin(ma) * micRadius;
    ctx.beginPath();
    ctx.arc(mx, my, Math.max(2, c * 0.018), 0, Math.PI * 2);
    ctx.fillStyle = opts.muted ? 'rgba(239,68,68,0.65)' : '#090c10';
    ctx.fill();
    ctx.lineWidth = Math.max(1, c * 0.004);
    ctx.strokeStyle = opts.muted ? 'rgba(239,68,68,0.35)' : 'rgba(255,255,255,0.1)';
    ctx.stroke();
  }

  // Anel decorativo interno discreto
  ctx.beginPath();
  ctx.arc(c, c, c * 0.67, 0, Math.PI * 2);
  ctx.lineWidth = Math.max(1, c * 0.004);
  ctx.strokeStyle = 'rgba(255,255,255,0.045)';
  ctx.stroke();

  // Marcas numéricas dos 12 LEDs (0 no topo, sentido horário)
  if (showLabels) {
    ctx.save();
    ctx.font = `600 ${Math.max(9, Math.round(c * 0.055))}px ui-monospace, Consolas, monospace`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    const labelR = c * 0.66;
    for (let i = 0; i < RING_LEDS; i++) {
      const a = ledAngle(i, RING_LEDS);
      const lx = c + Math.cos(a) * labelR;
      const ly = c + Math.sin(a) * labelR;
      const litLed = isLit(scaled[i]);
      ctx.fillStyle = litLed ? 'rgba(255,255,255,0.72)' : 'rgba(159,176,196,0.28)';
      ctx.fillText(String(i), lx, ly);
    }
    ctx.restore();
  }

  // Indicador de direção do falante (talker / beam_index)
  if (talker !== null && Number.isFinite(talker)) {
    const a = ledAngle(talker, RING_LEDS);
    const arrowR = c * 0.945;
    ctx.save();
    ctx.translate(c + Math.cos(a) * arrowR, c + Math.sin(a) * arrowR);
    ctx.rotate(a + Math.PI / 2);
    ctx.beginPath();
    ctx.moveTo(0, c * 0.048);
    ctx.lineTo(-c * 0.048, -c * 0.042);
    ctx.lineTo(c * 0.048, -c * 0.042);
    ctx.closePath();
    ctx.fillStyle = '#f2c94c';
    ctx.fill();
    ctx.lineWidth = Math.max(1, c * 0.006);
    ctx.strokeStyle = 'rgba(0,0,0,0.65)';
    ctx.stroke();
    ctx.restore();
  }

  // Rótulo de status minimalista no centro do hardware
  if (opts.patternName) {
    ctx.save();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.font = `700 ${Math.max(10, Math.round(c * 0.068))}px system-ui, -apple-system, sans-serif`;
    ctx.fillStyle = opts.muted ? '#fca5a5' : 'rgba(238,242,247,0.86)';
    ctx.fillText(opts.patternName.toUpperCase(), c, c - c * 0.03);
    if (opts.subtitle) {
      ctx.font = `500 ${Math.max(9, Math.round(c * 0.048))}px ui-monospace, Consolas, monospace`;
      ctx.fillStyle = 'rgba(159,176,196,0.72)';
      ctx.fillText(opts.subtitle, c, c + c * 0.065);
    }
    ctx.restore();
  }
}

/**
 * Gera localmente um frame de 12 LEDs RGB caso o backend ainda não esteja transmitindo frames contínuos.
 */
export function synthRingPattern(pattern, tSec, options = {}) {
  const beam = Number.isFinite(options.beamIndex) ? options.beamIndex : 0;
  const volLevel = Number.isFinite(options.volume) ? options.volume : 50;
  const px = blackFrame(RING_LEDS);

  const set = (i, r, g, b) => {
    const idx = ((Math.round(i) % RING_LEDS) + RING_LEDS) % RING_LEDS;
    px[idx] = [clampByte(r), clampByte(g), clampByte(b)];
  };

  switch (pattern) {
    case 'idle': {
      // Sutil respiro ciano/azul quase apagado (ou apagado em repouso)
      const pulse = 0.04 + 0.03 * Math.sin(tSec * 1.1);
      for (let i = 0; i < RING_LEDS; i++) set(i, 0, 120 * pulse, 200 * pulse);
      break;
    }
    case 'listen':
    case 'listening': {
      // Azul profundo com foco ciano brilhante apontando para beam_index (como stock RING_TALKER)
      const breath = 0.85 + 0.15 * Math.sin(tSec * 4.5);
      for (let i = 0; i < RING_LEDS; i++) {
        let d = Math.abs(i - beam);
        if (d > RING_LEDS / 2) d = RING_LEDS - d;
        if (d <= 0.7) {
          set(i, 0, 235 * breath, 255 * breath);
        } else if (d <= 1.5) {
          set(i, 0, 175 * breath, 255 * breath);
        } else {
          set(i, 0, 48 * breath, 185 * breath);
        }
      }
      break;
    }
    case 'end': {
      const fade = Math.max(0, 1 - (tSec % 1.2) / 1.0);
      for (let i = 0; i < RING_LEDS; i++) set(i, 0, 140 * fade, 255 * fade);
      break;
    }
    case 'think':
    case 'thinking': {
      // Rotação dupla ciano/roxo suave estilo processamento IA
      const pos = (tSec * 10) % RING_LEDS;
      for (let i = 0; i < RING_LEDS; i++) {
        const w1 = Math.sin(((i - pos) / RING_LEDS) * Math.PI * 2);
        const k = Math.max(0, w1);
        set(i, 10 + 95 * (1 - k), 110 + 135 * k, 220 + 35 * k);
      }
      break;
    }
    case 'talk':
    case 'speaking': {
      // Modulação suave tipo onda de fala
      const wave = 0.45 + 0.55 * (0.5 + 0.5 * Math.sin(tSec * 9) * Math.cos(tSec * 3.7));
      for (let i = 0; i < RING_LEDS; i++) {
        const alt = 0.7 + 0.3 * Math.sin(tSec * 6 + i * 1.1);
        const v = wave * alt;
        set(i, 0, 180 * v + 40, 255 * v);
      }
      break;
    }
    case 'muted':
    case 'mute': {
      // Vermelho fixo de privacidade física (gpio-privacy latch)
      for (let i = 0; i < RING_LEDS; i++) set(i, 235, 22, 22);
      break;
    }
    case 'unmute': {
      const k = 0.55 + 0.45 * Math.sin(tSec * 5);
      for (let i = 0; i < RING_LEDS; i++) set(i, 0, 210 * k, 130 * k);
      break;
    }
    case 'volume': {
      const litCount = Math.round((volLevel / 100) * RING_LEDS);
      for (let i = 0; i < RING_LEDS; i++) {
        if (i < litCount) set(i, 225, 245, 255);
        else set(i, 14, 24, 34);
      }
      break;
    }
    case 'timer':
    case 'alarm': {
      const pulse = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(tSec * 7.5));
      for (let i = 0; i < RING_LEDS; i++) {
        const seg = i % 2 === 0 ? pulse : pulse * 0.45;
        set(i, 0, 230 * seg, 255 * seg);
      }
      break;
    }
    case 'dnd': {
      const pulse = 0.3 + 0.7 * (0.5 + 0.5 * Math.sin(tSec * 2.2));
      for (let i = 0; i < RING_LEDS; i++) set(i, 155 * pulse, 55 * pulse, 255 * pulse);
      break;
    }
    case 'bt_pairing':
    case 'pairing': {
      const head = (tSec * 8) % RING_LEDS;
      for (let i = 0; i < RING_LEDS; i++) {
        let d = (i - head + RING_LEDS) % RING_LEDS;
        if (d > RING_LEDS / 2) d = RING_LEDS - d;
        const k = Math.max(0, 1 - d / 2.2);
        set(i, 24 * k, 95 * k + 18, 255 * k + 40);
      }
      break;
    }
    case 'setup':
    case 'ota': {
      // Âmbar girando (modo setup / atualização OTA)
      const head = (tSec * 6.5) % RING_LEDS;
      for (let i = 0; i < RING_LEDS; i++) {
        const dist = (head - i + RING_LEDS) % RING_LEDS;
        const tail = Math.max(0, 1 - dist / 4.5);
        set(i, 255 * tail + 25, 145 * tail + 8, 12 * tail);
      }
      break;
    }
    case 'error':
    case 'boot': {
      const blink = Math.sin(tSec * 10) > 0 ? 1 : 0.25;
      for (let i = 0; i < RING_LEDS; i++) set(i, 255 * blink, 42 * blink, 24 * blink);
      break;
    }
    case 'identify':
    case 'rainbow': {
      for (let i = 0; i < RING_LEDS; i++) {
        const h = ((i / RING_LEDS + tSec * 0.45) % 1) * 6;
        const f = h - Math.floor(h);
        const map = [
          [1, f, 0],
          [1 - f, 1, 0],
          [0, 1, f],
          [0, 1 - f, 1],
          [f, 0, 1],
          [1, 0, 1 - f],
        ][Math.floor(h) % 6];
        set(i, map[0] * 245, map[1] * 245, map[2] * 245);
      }
      break;
    }
    case 'reset': {
      const progress = (tSec * 0.6) % 1;
      const lit = Math.ceil(progress * RING_LEDS);
      for (let i = 0; i < lit; i++) set(i, 255, 120, 0);
      break;
    }
    default: {
      const pulse = 0.08 + 0.06 * Math.sin(tSec * 1.4);
      for (let i = 0; i < RING_LEDS; i++) set(i, 0, 180 * pulse, 255 * pulse);
    }
  }
  return px;
}

/**
 * Desenha o radar polar de beamforming dos 4 microfones (array TLV320AIC3101).
 */
export function drawMicBeamforming(canvas, options = {}) {
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  const w = canvas.width;
  const h = canvas.height;
  const cx = w / 2;
  const cy = h / 2;
  const R = Math.min(w, h) * 0.40;
  const beamIndex = Number.isFinite(options.beamIndex) ? options.beamIndex : 0;
  const muted = !!options.muted;
  const active = !!options.active;
  const levels = Array.isArray(options.micLevels) && options.micLevels.length === 4
    ? options.micLevels
    : [0.2, 0.2, 0.2, 0.2];

  ctx.clearRect(0, 0, w, h);

  // Grades polares
  ctx.strokeStyle = 'rgba(159,176,196,0.16)';
  ctx.lineWidth = 1;
  [0.35, 0.68, 1].forEach((f) => {
    ctx.beginPath();
    ctx.arc(cx, cy, R * f, 0, Math.PI * 2);
    ctx.stroke();
  });

  // Linhas cruzadas
  ctx.beginPath();
  ctx.moveTo(cx - R, cy); ctx.lineTo(cx + R, cy);
  ctx.moveTo(cx, cy - R); ctx.lineTo(cx, cy + R);
  ctx.stroke();

  // Lóbulo de beamforming direcionado ao beamIndex
  const angle = ledAngle(beamIndex, RING_LEDS);
  ctx.beginPath();
  const lobePts = 64;
  for (let i = 0; i <= lobePts; i++) {
    const theta = (i / lobePts) * Math.PI * 2;
    let diff = Math.abs(theta - angle);
    if (diff > Math.PI) diff = Math.PI * 2 - diff;
    const gain = muted ? 0.14 : Math.max(0.18, Math.pow(Math.max(0, Math.cos(diff * 0.72)), 3.2)) * (active ? 0.98 : 0.76);
    const rr = R * gain;
    const x = cx + Math.cos(theta) * rr;
    const y = cy + Math.sin(theta) * rr;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.closePath();
  ctx.fillStyle = muted ? 'rgba(239,68,68,0.16)' : 'rgba(0,210,255,0.22)';
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = muted ? 'rgba(239,68,68,0.75)' : 'rgba(0,210,255,0.88)';
  ctx.stroke();

  // Vetor direcional principal
  ctx.beginPath();
  ctx.moveTo(cx, cy);
  ctx.lineTo(cx + Math.cos(angle) * R, cy + Math.sin(angle) * R);
  ctx.strokeStyle = muted ? 'rgba(239,68,68,0.5)' : '#f2c94c';
  ctx.lineWidth = 2;
  ctx.setLineDash([4, 4]);
  ctx.stroke();
  ctx.setLineDash([]);

  // 4 cápsulas físicas de microfone
  for (let m = 0; m < 4; m++) {
    const ma = -Math.PI / 4 + (m * Math.PI) / 2;
    const mx = cx + Math.cos(ma) * (R * 0.56);
    const my = cy + Math.sin(ma) * (R * 0.56);
    const lvl = muted ? 0 : Math.max(0, Math.min(1, levels[m]));
    const mr = 5 + lvl * 8;
    ctx.beginPath();
    ctx.arc(mx, my, mr, 0, Math.PI * 2);
    ctx.fillStyle = muted ? 'rgba(239,68,68,0.35)' : `rgba(0,210,255,${(0.28 + lvl * 0.55).toFixed(2)})`;
    ctx.fill();
    ctx.beginPath();
    ctx.arc(mx, my, 3.5, 0, Math.PI * 2);
    ctx.fillStyle = muted ? '#ef4444' : '#e0f7ff';
    ctx.fill();
  }
}

/**
 * Desenha o gráfico de drift/offset do filtro de Kalman para Sendspin (multiroom).
 */
export function drawKalmanChart(canvas, samples = []) {
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  // Fundo sutil
  ctx.fillStyle = 'rgba(7,11,16,0.6)';
  ctx.fillRect(0, 0, w, h);

  // Eixo central (0 ms drift)
  const midY = h / 2;
  ctx.strokeStyle = 'rgba(159,176,196,0.25)';
  ctx.lineWidth = 1;
  ctx.setLineDash([4, 4]);
  ctx.beginPath();
  ctx.moveTo(0, midY);
  ctx.lineTo(w, midY);
  ctx.stroke();
  ctx.setLineDash([]);

  if (!samples.length) {
    ctx.fillStyle = 'rgba(159,176,196,0.55)';
    ctx.font = '12px system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('Aguardando amostras de sincronização Kalman...', w / 2, midY);
    return;
  }

  const maxAbs = Math.max(5, ...samples.map((v) => Math.abs(Number(v) || 0)));
  const padX = 16;
  const padY = 18;
  const usableW = w - padX * 2;
  const usableH = h - padY * 2;

  ctx.beginPath();
  samples.forEach((val, idx) => {
    const x = samples.length === 1 ? w / 2 : padX + (idx / (samples.length - 1)) * usableW;
    const y = midY - ((Number(val) || 0) / maxAbs) * (usableH / 2);
    if (idx === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.strokeStyle = '#00d2ff';
  ctx.lineWidth = 2.2;
  ctx.stroke();

  // Pontos
  samples.forEach((val, idx) => {
    const x = samples.length === 1 ? w / 2 : padX + (idx / (samples.length - 1)) * usableW;
    const y = midY - ((Number(val) || 0) / maxAbs) * (usableH / 2);
    ctx.beginPath();
    ctx.arc(x, y, 3, 0, Math.PI * 2);
    ctx.fillStyle = '#00d2ff';
    ctx.fill();
  });

  // Legendas de escala
  ctx.fillStyle = 'rgba(159,176,196,0.65)';
  ctx.font = '11px ui-monospace, Consolas, monospace';
  ctx.textAlign = 'left';
  ctx.fillText(`+${maxAbs.toFixed(1)} ms`, 8, 12);
  ctx.fillText(`-${maxAbs.toFixed(1)} ms`, 8, h - 6);
}

// ---------------- Web Audio API Chimes (100% offline) ----------------
let audioCtx = null;

function ensureAudioCtx() {
  if (typeof window === 'undefined') return null;
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null;
  if (!audioCtx) audioCtx = new Ctx();
  if (audioCtx.state === 'suspended') {
    audioCtx.resume().catch(() => {});
  }
  return audioCtx;
}

function playTone(ctx, freq, startOffset, duration, gainPeak = 0.08, type = 'sine') {
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, ctx.currentTime + startOffset);
  gain.gain.setValueAtTime(0.0001, ctx.currentTime + startOffset);
  gain.gain.exponentialRampToValueAtTime(gainPeak, ctx.currentTime + startOffset + 0.015);
  gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + startOffset + duration);
  osc.connect(gain);
  gain.connect(ctx.destination);
  osc.start(ctx.currentTime + startOffset);
  osc.stop(ctx.currentTime + startOffset + duration + 0.02);
}

export function playChime(kind = 'wake', enabled = true) {
  if (!enabled) return;
  const ctx = ensureAudioCtx();
  if (!ctx) return;
  try {
    switch (kind) {
      case 'wake':
        playTone(ctx, 587.33, 0, 0.14, 0.08, 'sine');
        playTone(ctx, 880.0, 0.08, 0.22, 0.07, 'sine');
        break;
      case 'end':
        playTone(ctx, 783.99, 0, 0.12, 0.06, 'sine');
        playTone(ctx, 523.25, 0.07, 0.18, 0.05, 'sine');
        break;
      case 'mute':
        playTone(ctx, 440.0, 0, 0.11, 0.07, 'triangle');
        playTone(ctx, 329.63, 0.08, 0.16, 0.06, 'triangle');
        break;
      case 'unmute':
        playTone(ctx, 392.0, 0, 0.1, 0.06, 'sine');
        playTone(ctx, 587.33, 0.07, 0.16, 0.07, 'sine');
        break;
      case 'volume':
        playTone(ctx, 660.0, 0, 0.06, 0.04, 'sine');
        break;
      case 'timer':
        playTone(ctx, 880.0, 0, 0.14, 0.08, 'sine');
        playTone(ctx, 1174.66, 0.16, 0.16, 0.08, 'sine');
        playTone(ctx, 880.0, 0.34, 0.16, 0.08, 'sine');
        break;
      case 'pair':
        playTone(ctx, 523.25, 0, 0.12, 0.07, 'sine');
        playTone(ctx, 659.25, 0.1, 0.12, 0.07, 'sine');
        playTone(ctx, 1046.5, 0.2, 0.24, 0.08, 'sine');
        break;
      case 'error':
        playTone(ctx, 261.63, 0, 0.16, 0.08, 'triangle');
        playTone(ctx, 207.65, 0.12, 0.22, 0.07, 'triangle');
        break;
      default:
        playTone(ctx, 698.46, 0, 0.12, 0.06, 'sine');
    }
  } catch {
    // Ignora bloqueio de autoplay se navegador impedir áudio
  }
}
