// EchoOS Dot 3 — Frontend Principal (ES Module puro, ZERO build step, ZERO innerHTML inseguro)
import {
  drawEchoRing,
  drawMicBeamforming,
  drawKalmanChart,
  synthRingPattern,
  playChime,
  normalizeFrame,
  RING_TALKER,
} from './ring_renderer.js';

// ---------------- Helpers DOM seguros (XSS-safe) ----------------
const $ = (id) => document.getElementById(id);

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  if (attrs && typeof attrs === 'object') {
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === 'className') node.className = String(v);
      else if (k === 'text') node.textContent = String(v);
      else if (k.startsWith('on') && typeof v === 'function') {
        node.addEventListener(k.slice(2).toLowerCase(), v);
      } else if (k === 'dataset' && typeof v === 'object') {
        for (const [dk, dv] of Object.entries(v)) node.dataset[dk] = String(dv);
      } else if (v === true) {
        node.setAttribute(k, '');
      } else {
        node.setAttribute(k, String(v));
      }
    }
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    if (typeof child === 'string' || typeof child === 'number') {
      node.appendChild(document.createTextNode(String(child)));
    } else {
      node.appendChild(child);
    }
  }
  return node;
}

function clearAndAppend(container, ...nodes) {
  if (!container) return;
  container.replaceChildren(...nodes.flat(Infinity).filter((n) => n !== null && n !== undefined && n !== false));
}

function toast(message, kind = 'info', ttl = 3600) {
  const box = $('toastContainer');
  if (!box) return;
  const item = el('div', { className: `toast ${kind}`, text: message });
  box.appendChild(item);
  setTimeout(() => {
    item.remove();
  }, ttl);
}

function fmtTime(ts) {
  try {
    const d = ts ? new Date(ts) : new Date();
    return d.toLocaleTimeString('pt-BR', { hour12: false });
  } catch {
    return '--:--:--';
  }
}

function fmtCountdown(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  if (h > 0) return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
  return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
}

function prettyJson(obj) {
  try {
    return JSON.stringify(obj, null, 2);
  } catch {
    return String(obj);
  }
}

// ---------------- Estado da Aplicação ----------------
const RING_PATTERNS = [
  { id: 'idle', label: 'Idle', swatch: '#0e3f5e' },
  { id: 'listen', label: 'Ouvindo', swatch: '#00d2ff' },
  { id: 'think', label: 'Pensando', swatch: '#a855f7' },
  { id: 'talk', label: 'Falando', swatch: '#38bdf8' },
  { id: 'muted', label: 'Mutado', swatch: '#ef4444' },
  { id: 'volume', label: 'Volume', swatch: '#e2f1ff' },
  { id: 'timer', label: 'Timer', swatch: '#00e5ff' },
  { id: 'dnd', label: 'DND', swatch: '#9333ea' },
  { id: 'bt_pairing', label: 'Pareando BT', swatch: '#3b82f6' },
  { id: 'ota', label: 'OTA', swatch: '#f59e0b' },
  { id: 'error', label: 'Erro / Boot', swatch: '#f97316' },
  { id: 'identify', label: 'Identificar', swatch: '#22c55e' },
];

const TAB_TITLES = {
  console: 'Console Echo',
  voice: 'Voz & Assistente',
  protocols: 'Protocolos & Multiroom',
  ota: 'OTA Dinâmico',
  rea: 'Inspetor REA & Compatibilidade',
  doctor: 'Rotinas & Doctor',
};

const state = {
  activeTab: 'console',
  backendOnline: false,
  sseConnected: false,
  chimeEnabled: true,
  profileId: 'sim_desktop',
  profileMeta: '',
  paired: false,
  muted: false,
  volume: 50,
  brightness: 85,
  dnd: false,
  eqClarity: false,
  tasBoost: false,
  ducking: true,
  lux: 120,
  nightMode: false,
  tempC: 44,
  pattern: 'idle',
  beamIndex: 10,
  talker: RING_TALKER,
  backendFrame: null, // 12 RGB vindos do backend quando presentes
  backendFrameTs: 0,
  lastButton: '—',
  micLevels: [0.18, 0.22, 0.16, 0.2],
  wakeState: 'idle',
  messages: [],
  pendingGuard: null,
  timers: [],
  alarms: [],
  protocols: [],
  kalmanHistory: [],
  kalmanLast: { offset_ms: null, drift_ppm: null, rtt_ms: null },
  otaHistory: [],
  otaFsm: 'IDLE',
  routines: [],
  logs: [],
  reaLoaded: false,
  sseSource: null,
  sseRetryMs: 1200,
  sseRetryTimer: null,
  ringRaf: 0,
};

// ---------------- Cliente HTTP ----------------
async function api(path, opts = {}) {
  const method = opts.method || 'GET';
  const headers = Object.assign({}, opts.headers || {});
  let body = opts.body;
  if (body !== undefined && typeof body === 'object' && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(body);
  }
  const resp = await fetch(path, { method, headers, body });
  const contentType = resp.headers.get('content-type') || '';
  let data = null;
  if (resp.status !== 204 && resp.status !== 304) {
    if (contentType.includes('application/json')) {
      try {
        data = await resp.json();
      } catch {
        data = null;
      }
    } else {
      data = await resp.text();
    }
  }
  if (!resp.ok && resp.status !== 304) {
    const msg = (data && typeof data === 'object' && (data.error || data.detail || data.message)) || `HTTP ${resp.status}`;
    const err = new Error(String(msg));
    err.status = resp.status;
    err.data = data;
    throw err;
  }
  return { status: resp.status, headers: resp.headers, data };
}

// ---------------- Navegação por Abas ----------------
function switchTab(tabId) {
  if (!TAB_TITLES[tabId]) return;
  state.activeTab = tabId;
  document.querySelectorAll('.nav-item').forEach((btn) => {
    const active = btn.dataset.tab === tabId;
    btn.classList.toggle('active', active);
    btn.setAttribute('aria-selected', String(active));
  });
  document.querySelectorAll('.tab-panel').forEach((panel) => {
    panel.classList.toggle('active', panel.id === `tab-${tabId}`);
  });
  $('pageTitle').textContent = TAB_TITLES[tabId];

  // Carregamentos sob demanda para manter interface rápida
  if (tabId === 'protocols') loadProtocols().catch(() => {});
  if (tabId === 'ota') loadOtaStatus().catch(() => {});
  if (tabId === 'rea' && !state.reaLoaded) loadReaMatrix().catch(() => {});
  if (tabId === 'doctor') {
    loadRoutines().catch(() => {});
    loadLogs().catch(() => {});
  }
  if (tabId === 'voice') {
    loadTimers().catch(() => {});
    loadAlarms().catch(() => {});
  }
}

// ---------------- Sincronização de Estado do Backend ----------------
function applyBackendState(raw) {
  if (!raw || typeof raw !== 'object') return;
  const s = raw.state && typeof raw.state === 'object' ? raw.state : raw;
  const hal = s.hal || s;
  const ring = s.ring || hal.ring || {};
  const audio = s.audio || hal.audio || {};
  const sensors = s.sensors || hal.sensors || {};
  const voice = s.voice || {};

  // Perfil
  const pid = s.profile_id || (s.profile && s.profile.profile_id) || s.active_profile;
  if (pid && typeof pid === 'string') {
    state.profileId = pid;
    const sel = $('profileSelect');
    if (sel && sel.value !== pid) sel.value = pid;
  }
  if (s.profile && typeof s.profile === 'object') {
    state.profileMeta = s.profile.hardware_target || s.profile.display_name || s.profile.verification_status || '';
  }

  // Pareamento
  if (typeof s.paired === 'boolean') state.paired = s.paired;
  else if (s.pairing && typeof s.pairing.paired === 'boolean') state.paired = s.pairing.paired;

  // Áudio
  if (Number.isFinite(audio.volume)) state.volume = Math.max(0, Math.min(100, Number(audio.volume)));
  else if (Number.isFinite(s.volume)) state.volume = Math.max(0, Math.min(100, Number(s.volume)));
  if (typeof audio.muted === 'boolean') state.muted = audio.muted;
  else if (typeof hal.muted === 'boolean') state.muted = hal.muted;
  else if (typeof s.muted === 'boolean') state.muted = s.muted;
  if (typeof audio.dnd === 'boolean') state.dnd = audio.dnd;
  else if (typeof s.dnd === 'boolean') state.dnd = s.dnd;
  if (typeof audio.eq_clarity === 'boolean') state.eqClarity = audio.eq_clarity;
  if (typeof audio.tas2770_boost === 'boolean') state.tasBoost = audio.tas2770_boost;
  else if (typeof audio.speaker_gain_boost === 'boolean') state.tasBoost = audio.speaker_gain_boost;
  if (typeof audio.ducking === 'boolean') state.ducking = audio.ducking;
  else if (typeof sensors.ducking === 'boolean') state.ducking = sensors.ducking;

  // Sensores
  if (Number.isFinite(sensors.lux)) state.lux = Number(sensors.lux);
  else if (Number.isFinite(s.lux)) state.lux = Number(s.lux);
  if (typeof sensors.night_mode === 'boolean') state.nightMode = sensors.night_mode;
  else if (typeof s.night_mode === 'boolean') state.nightMode = s.night_mode;
  if (Number.isFinite(sensors.temp_c)) state.tempC = Number(sensors.temp_c);
  else if (Number.isFinite(sensors.temperature_c)) state.tempC = Number(sensors.temperature_c);
  else if (Number.isFinite(sensors.cpu_temp_c)) state.tempC = Number(sensors.cpu_temp_c);

  // Anel
  if (Number.isFinite(ring.brightness)) {
    state.brightness = ring.brightness <= 1 ? Math.round(ring.brightness * 100) : Math.round(ring.brightness);
  }
  if (typeof ring.pattern === 'string' && ring.pattern) state.pattern = ring.pattern;
  else if (typeof ring.state === 'string' && ring.state) state.pattern = ring.state;
  if (Number.isFinite(ring.beam_index)) {
    state.beamIndex = Math.max(0, Math.min(11, Math.round(ring.beam_index)));
    state.talker = state.beamIndex;
  }
  const frameCandidate = ring.frame || ring.leds || ring.px || ring.pixels;
  if (Array.isArray(frameCandidate) && frameCandidate.length === 12) {
    state.backendFrame = normalizeFrame(frameCandidate);
    state.backendFrameTs = performance.now();
  }

  // Microfones
  if (Array.isArray(hal.mic_levels) && hal.mic_levels.length === 4) {
    state.micLevels = hal.mic_levels.map((v) => Math.max(0, Math.min(1, Number(v) || 0)));
  } else if (Array.isArray(sensors.mic_levels) && sensors.mic_levels.length === 4) {
    state.micLevels = sensors.mic_levels.map((v) => Math.max(0, Math.min(1, Number(v) || 0)));
  }

  // Voz / ActionGuard
  if (typeof voice.state === 'string') state.wakeState = voice.state;
  if (voice.pending_confirmation) {
    state.pendingGuard = voice.pending_confirmation;
  } else if (s.pending_confirmation !== undefined) {
    state.pendingGuard = s.pending_confirmation || null;
  }
  if (Array.isArray(voice.history) && voice.history.length && state.messages.length === 0) {
    state.messages = voice.history.slice(-40);
    renderMessages();
  }

  // Timers / Alarmes se vierem embutidos
  if (Array.isArray(s.timers)) {
    state.timers = s.timers;
    renderTimers();
  }
  if (Array.isArray(s.alarms)) {
    state.alarms = s.alarms;
    renderAlarms();
  }

  // OTA se vier embutido
  if (s.ota && typeof s.ota === 'object' && s.ota.state) {
    setOtaFsm(String(s.ota.state));
  }

  syncConsoleUI();
  renderActionGuard();
}

function syncConsoleUI() {
  const isCrumpet = state.profileId.includes('crumpet');
  $('crumpetBanner').hidden = !isCrumpet;
  $('activeProfileBadge').textContent = `Perfil: ${state.profileId}`;
  $('kpiProfileName').textContent = state.profileId;
  $('kpiProfileMeta').textContent = isCrumpet
    ? 'NÃO SUPORTADO — apenas documental'
    : state.profileMeta || (state.profileId === 'donut_d9n29t' ? 'D9N29T (referência estrutural)' : 'Simulador desktop seguro');

  const pairBadge = $('pairStatusBadge');
  pairBadge.textContent = state.paired ? 'Pareado' : 'Não pareado';
  pairBadge.className = `badge ${state.paired ? 'ok' : ''}`;

  const vol = Math.round(state.volume);
  $('volumeSlider').value = String(vol);
  $('volumeLabel').textContent = `${vol}%`;
  $('volumeValueBadge').textContent = `${vol}%`;

  $('brightnessSlider').value = String(state.brightness);
  $('brightnessLabel').textContent = `${state.brightness}%`;

  $('dndToggle').checked = !!state.dnd;
  $('eqClarityToggle').checked = !!state.eqClarity;
  $('tasBoostToggle').checked = !!state.tasBoost;
  $('tasBoostToggle').disabled = isCrumpet;
  $('duckingToggle').checked = !!state.ducking;

  $('luxSlider').value = String(Math.round(state.lux));
  $('luxLabel').textContent = `${Math.round(state.lux)} lx`;
  $('hwNightBadge').textContent = state.nightMode ? 'Modo Noite' : 'Modo Dia';
  $('hwNightBadge').className = `badge ${state.nightMode ? 'purple' : 'ok'}`;
  $('kpiNightMode').textContent = state.nightMode ? 'NOITE' : 'DIA';

  const t = Math.round(state.tempC);
  $('tempSlider').value = String(t);
  $('tempLabel').textContent = `${t} °C`;
  $('thermalBadge').textContent = `${t} °C`;
  $('thermalBadge').className = `badge mono ${t >= 75 ? 'bad' : t >= 62 ? 'warn' : 'ok'}`;

  $('hwMuteBtn').classList.toggle('active-mute', !!state.muted);
  $('kpiMuteState').textContent = state.muted ? 'MUTADO' : 'ABERTO';
  $('kpiMuteState').style.color = state.muted ? '#fca5a5' : '#86efac';
  $('micArrayBadge').textContent = state.muted ? 'Privacidade ON' : 'Ativo';
  $('micArrayBadge').className = `badge ${state.muted ? 'bad' : 'ok'}`;

  $('beamSlider').value = String(state.beamIndex);
  $('beamLabel').textContent = String(state.beamIndex);
  $('lastButtonText').textContent = state.lastButton;

  document.querySelectorAll('.pattern-chip').forEach((chip) => {
    chip.classList.toggle('active', chip.dataset.pattern === state.pattern);
  });

  const wakeBadge = $('wakeStateBadge');
  const wakeLabelMap = {
    idle: 'Aguardando Wake Word',
    listening: 'Ouvindo...',
    listen: 'Ouvindo...',
    thinking: 'Processando...',
    think: 'Processando...',
    speaking: 'Falando...',
    talk: 'Falando...',
    muted: 'Microfone Mutado',
  };
  wakeBadge.textContent = wakeLabelMap[state.wakeState] || state.wakeState;
  wakeBadge.className = `badge ${state.wakeState === 'muted' ? 'bad' : state.wakeState === 'idle' ? 'info' : 'ok'}`;

  updateMicBars();
}

function updateMicBars() {
  const rows = $('micBars')?.querySelectorAll('.mic-bar-row');
  if (!rows) return;
  rows.forEach((row, i) => {
    const pct = state.muted ? 0 : Math.round((state.micLevels[i] || 0) * 100);
    const fill = row.querySelector('.bar-fill');
    const val = row.querySelector('.val');
    if (fill) {
      fill.style.width = `${pct}%`;
      fill.style.background = state.muted ? '#ef4444' : '';
    }
    if (val) val.textContent = `${pct}%`;
  });
}

// ---------------- Loop de Renderização do Anel e Radar ----------------
function startAnimationLoop() {
  const ringCv = $('echoRingCanvas');
  const radarCv = $('micRadarCanvas');
  const reduced = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  let lastDraw = 0;

  const tick = (now) => {
    state.ringRaf = requestAnimationFrame(tick);
    if (state.activeTab !== 'console') return;
    if (now - lastDraw < 34) return;
    lastDraw = now;

    const tSec = reduced ? 0.4 : now / 1000;
    const effectivePattern = state.muted && state.pattern === 'idle' ? 'muted' : state.pattern;
    const usingBackend = state.backendFrame && (now - state.backendFrameTs < 2500);
    const px = usingBackend
      ? state.backendFrame
      : synthRingPattern(effectivePattern, tSec, {
          beamIndex: state.beamIndex,
          volume: state.volume,
        });

    $('ringSourceText').textContent = usingBackend ? 'backend frame' : 'local/sync';

    drawEchoRing(ringCv, px, {
      talker: effectivePattern === 'listen' || effectivePattern === 'listening' ? state.beamIndex : null,
      lux: state.lux,
      nightMode: state.nightMode,
      muted: state.muted,
      brightness: state.brightness / 100,
      patternName: effectivePattern,
      subtitle: state.muted ? 'GPIO PRIVACY' : `${Math.round(state.volume)}% • ${state.beamIndex * 30}°`,
    });

    // Leve oscilação acústica realista quando não mutado e backend não enviar RMS instantâneo
    const liveLevels = state.muted
      ? [0, 0, 0, 0]
      : state.micLevels.map((base, idx) => {
          const bias = Math.max(0.15, Math.cos(((idx * 3 - state.beamIndex) / 12) * Math.PI * 2) * 0.35 + 0.65);
          const wave = reduced ? 1 : 0.78 + 0.22 * Math.sin(tSec * (3.2 + idx * 0.7) + idx);
          return Math.min(1, base * 0.6 + bias * 0.35 * wave);
        });

    drawMicBeamforming(radarCv, {
      beamIndex: state.beamIndex,
      muted: state.muted,
      active: effectivePattern === 'listen' || effectivePattern === 'listening',
      micLevels: liveLevels,
    });
  };
  state.ringRaf = requestAnimationFrame(tick);
}

// ---------------- SSE em Tempo Real ----------------
function setSseStatus(status, text) {
  const dot = $('sseDot');
  const lbl = $('sseStatusText');
  if (dot) dot.className = `dot ${status}`;
  if (lbl) lbl.textContent = text;
}

function connectSSE() {
  if (state.sseSource) {
    try { state.sseSource.close(); } catch {}
    state.sseSource = null;
  }
  if (state.sseRetryTimer) {
    clearTimeout(state.sseRetryTimer);
    state.sseRetryTimer = null;
  }

  let es;
  try {
    es = new EventSource('/api/events');
  } catch {
    setSseStatus('bad', 'SSE indisponível');
    return;
  }
  state.sseSource = es;

  es.onopen = () => {
    state.sseConnected = true;
    state.sseRetryMs = 1200;
    setSseStatus('live', 'SSE ao vivo');
  };

  const handleEventPayload = (ev) => {
    let payload = null;
    try {
      payload = JSON.parse(ev.data);
    } catch {
      payload = { message: ev.data };
    }
    if (!payload) return;

    const evType = payload.type || ev.type || 'event';
    if (evType === 'state' || payload.state) {
      applyBackendState(payload);
    } else if (evType === 'ring' || payload.frame) {
      if (Array.isArray(payload.frame) && payload.frame.length === 12) {
        state.backendFrame = normalizeFrame(payload.frame);
        state.backendFrameTs = performance.now();
      }
      if (payload.pattern) state.pattern = payload.pattern;
      if (Number.isFinite(payload.beam_index)) state.beamIndex = payload.beam_index;
      syncConsoleUI();
    } else if (evType === 'log') {
      appendLogLine(payload);
    } else if (evType === 'ota' && payload.state) {
      setOtaFsm(payload.state);
    } else if (evType === 'timer' || evType === 'timers') {
      loadTimers().catch(() => {});
    } else if (evType === 'alarm' || evType === 'alarms') {
      loadAlarms().catch(() => {});
    } else {
      appendLogLine({
        timestamp: payload.timestamp || new Date().toISOString(),
        level: payload.level || 'INFO',
        message: `[${evType}] ${payload.message || prettyJson(payload)}`,
      });
    }
  };

  es.onmessage = handleEventPayload;
  ['state', 'ring', 'log', 'ota', 'timer', 'alarm', 'voice', 'button'].forEach((name) => {
    es.addEventListener(name, handleEventPayload);
  });

  es.onerror = () => {
    state.sseConnected = false;
    setSseStatus('warn', 'Reconectando SSE...');
    try { es.close(); } catch {}
    state.sseSource = null;
    state.sseRetryTimer = setTimeout(() => {
      state.sseRetryMs = Math.min(12000, state.sseRetryMs * 1.5);
      connectSSE();
    }, state.sseRetryMs);
  };
}

// ---------------- Ações de Health / State / Perfil / Pareamento ----------------
async function loadHealthAndState() {
  const badge = $('backendStateBadge');
  try {
    const h = await api('/api/health');
    state.backendOnline = true;
    badge.textContent = (h.data && (h.data.status || 'Online')) || 'Online';
    badge.className = 'badge ok';
  } catch {
    state.backendOnline = false;
    badge.textContent = 'Backend offline';
    badge.className = 'badge bad';
    return;
  }

  try {
    const st = await api('/api/state');
    applyBackendState(st.data);
  } catch (err) {
    toast(`Falha ao ler /api/state: ${err.message}`, 'warn');
  }
}

async function switchProfile(profileId) {
  try {
    const res = await api('/api/profile/switch', {
      method: 'POST',
      body: { profile_id: profileId, profile: profileId },
    });
    state.profileId = profileId;
    applyBackendState(res.data);
    syncConsoleUI();
    if (profileId.includes('crumpet')) {
      toast('Perfil C78MP8 (crumpet) selecionado: NÃO SUPORTADO / somente análise documental.', 'bad', 5200);
      playChime('error', state.chimeEnabled);
    } else {
      toast(`Perfil alterado para ${profileId}`, 'ok');
    }
    state.reaLoaded = false;
  } catch (err) {
    // Ainda exibe o banner de aviso se usuário tentou selecionar crumpet
    if (profileId.includes('crumpet')) {
      state.profileId = profileId;
      syncConsoleUI();
    }
    toast(`Erro ao trocar perfil: ${err.message}`, 'bad');
  }
}

async function triggerPhysicalPair() {
  try {
    const res = await api('/api/pair/physical', {
      method: 'POST',
      body: { button: 'action', duration_s: 3 },
    });
    state.paired = true;
    state.pattern = 'bt_pairing';
    playChime('pair', state.chimeEnabled);
    applyBackendState(res.data);
    syncConsoleUI();
    toast('Pareamento físico confirmado (Action 3s).', 'ok');
  } catch (err) {
    toast(`Falha no pareamento: ${err.message}`, 'bad');
  }
}

// ---------------- Controles HAL ----------------
async function pressHwButton(button) {
  const gesture = $('btnGestureSelect').value || 'click';
  state.lastButton = `${button} (${gesture})`;
  $('lastButtonText').textContent = state.lastButton;
  try {
    const res = await api('/api/hal/button', {
      method: 'POST',
      body: { button, gesture, action: gesture },
    });
    if (button === 'mute') {
      playChime(state.muted ? 'unmute' : 'mute', state.chimeEnabled);
    } else if (button === 'vol_up' || button === 'vol_down') {
      playChime('volume', state.chimeEnabled);
    } else if (button === 'action') {
      playChime('wake', state.chimeEnabled);
    }
    applyBackendState(res.data);
    // Caso backend não tenha devolvido novo estado explícito para simulação
    if (!res.data || (typeof res.data.muted !== 'boolean' && !res.data.state)) {
      await loadHealthAndState();
    }
  } catch (err) {
    toast(`Botão ${button} falhou: ${err.message}`, 'bad');
  }
}

async function pushSensors(partial = {}) {
  const body = Object.assign(
    {
      lux: Number($('luxSlider').value),
      temp_c: Number($('tempSlider').value),
      ducking: $('duckingToggle').checked,
    },
    partial
  );
  try {
    const res = await api('/api/hal/sensors', { method: 'POST', body });
    applyBackendState(res.data);
  } catch (err) {
    toast(`Erro em /api/hal/sensors: ${err.message}`, 'warn');
  }
}

async function pushRing(partial = {}) {
  const body = Object.assign(
    {
      pattern: state.pattern,
      beam_index: state.beamIndex,
      brightness: state.brightness,
      night_mode: state.nightMode,
    },
    partial
  );
  try {
    const res = await api('/api/hal/ring', { method: 'POST', body });
    applyBackendState(res.data);
  } catch (err) {
    toast(`Erro em /api/hal/ring: ${err.message}`, 'warn');
  }
}

async function pushAudio(partial = {}) {
  const body = Object.assign(
    {
      volume: Number($('volumeSlider').value),
      dnd: $('dndToggle').checked,
      eq_clarity: $('eqClarityToggle').checked,
      tas2770_boost: $('tasBoostToggle').checked,
      ducking: $('duckingToggle').checked,
    },
    partial
  );
  try {
    const res = await api('/api/hal/audio', { method: 'POST', body });
    applyBackendState(res.data);
  } catch (err) {
    toast(`Erro em /api/hal/audio: ${err.message}`, 'warn');
  }
}

// ---------------- Voz, Wake Word, ActionGuard, Timers & Alarmes ----------------
function renderMessages() {
  const feed = $('chatFeed');
  if (!feed) return;
  if (!state.messages.length) {
    clearAndAppend(feed, el('div', { className: 'empty-state', text: 'Nenhuma interação registrada ainda. Acorde o dispositivo ou envie um comando abaixo.' }));
    return;
  }

  const nodes = state.messages.map((m) => {
    const isUser = m.role === 'user';
    const layer = m.layer || m.tier || '';
    const layerCls = layer.includes('L0') ? 'ok' : layer.includes('L1') ? 'info' : layer.includes('L2') ? 'warn' : '';
    const metaChildren = [
      el('span', { text: isUser ? 'Você' : 'EchoOS' }),
      m.timestamp ? el('span', { text: fmtTime(m.timestamp) }) : null,
      layer ? el('span', { className: `badge ${layerCls}`, text: layer }) : null,
      Number.isFinite(m.latency_ms) ? el('span', { className: 'badge mono', text: `${Math.round(m.latency_ms)} ms` }) : null,
      m.asr_id ? el('span', { className: 'badge mono', text: `ASR ${m.asr_id}` }) : null,
      m.provider ? el('span', { className: 'badge purple', text: m.provider }) : null,
    ];
    return el(
      'div',
      { className: `chat-msg ${isUser ? 'user' : 'assistant'}` },
      el('div', { text: m.text || m.content || m.reply || '' }),
      el('div', { className: 'chat-meta' }, ...metaChildren)
    );
  });
  clearAndAppend(feed, nodes);
  feed.scrollTop = feed.scrollHeight;
}

function renderActionGuard() {
  const card = $('actionGuardCard');
  if (!card) return;
  const g = state.pendingGuard;
  if (!g) {
    card.hidden = true;
    return;
  }
  card.hidden = false;
  $('guardActionId').textContent = `ID: ${g.action_id || g.id || 'pendente'}`;
  $('guardDescription').textContent =
    g.description || g.prompt || g.reason || g.command || 'Confirma executar esta ação sensível?';
}

async function triggerWakeWord() {
  const engine = $('wakeEngineSelect').value;
  const keyword = $('wakeWordSelect').value;
  try {
    state.wakeState = 'listening';
    state.pattern = 'listen';
    playChime('wake', state.chimeEnabled);
    syncConsoleUI();
    const res = await api('/api/voice/wake', {
      method: 'POST',
      body: { engine, keyword, wake_word: keyword, beam_index: state.beamIndex },
    });
    applyBackendState(res.data);
    toast(`Wake Word "${keyword}" detectada (${engine}).`, 'ok');
  } catch (err) {
    toast(`Falha ao acionar Wake Word: ${err.message}`, 'bad');
  }
}

async function sendUtterance(text) {
  const trimmed = String(text || '').trim();
  if (!trimmed) return;
  state.messages.push({
    role: 'user',
    text: trimmed,
    timestamp: new Date().toISOString(),
  });
  renderMessages();

  try {
    state.wakeState = 'thinking';
    state.pattern = 'think';
    syncConsoleUI();
    const t0 = performance.now();
    const res = await api('/api/voice/utterance', {
      method: 'POST',
      body: { text: trimmed, utterance: trimmed, beam_index: state.beamIndex },
    });
    const elapsed = Math.round(performance.now() - t0);
    const d = res.data || {};

    if (d.pending_confirmation || d.requires_confirmation) {
      state.pendingGuard = d.pending_confirmation || {
        action_id: d.action_id || d.id || 'guard-pending',
        description: d.confirmation_prompt || d.reply || trimmed,
      };
    } else {
      state.pendingGuard = null;
    }

    state.messages.push({
      role: 'assistant',
      text: d.reply || d.response || d.text || d.message || prettyJson(d),
      layer: d.layer || d.tier || null,
      latency_ms: Number.isFinite(d.latency_ms) ? d.latency_ms : elapsed,
      asr_id: d.asr_id || d.asr_masked_id || null,
      provider: d.provider || null,
      timestamp: new Date().toISOString(),
    });
    state.wakeState = 'idle';
    if (d.state) applyBackendState(d);
    playChime(d.requires_confirmation ? 'timer' : 'end', state.chimeEnabled);
    renderMessages();
    renderActionGuard();
    loadTimers().catch(() => {});
    loadAlarms().catch(() => {});
  } catch (err) {
    state.wakeState = 'idle';
    playChime('error', state.chimeEnabled);
    state.messages.push({
      role: 'assistant',
      text: `Erro ao enviar comando: ${err.message}`,
      layer: 'ERRO',
      timestamp: new Date().toISOString(),
    });
    renderMessages();
    syncConsoleUI();
  }
}

async function resolveActionGuard(approved) {
  const g = state.pendingGuard;
  const actionId = g ? g.action_id || g.id : null;
  try {
    const res = await api('/api/voice/confirm', {
      method: 'POST',
      body: { action_id: actionId, id: actionId, approved, confirm: approved },
    });
    state.pendingGuard = null;
    renderActionGuard();
    const d = res.data || {};
    state.messages.push({
      role: 'assistant',
      text: d.reply || d.message || (approved ? 'Ação confirmada e executada.' : 'Ação cancelada pelo usuário.'),
      layer: d.layer || 'L0 Offline',
      timestamp: new Date().toISOString(),
    });
    renderMessages();
    toast(approved ? 'ActionGuard: ação aprovada.' : 'ActionGuard: ação recusada.', approved ? 'ok' : 'warn');
  } catch (err) {
    toast(`Falha no ActionGuard: ${err.message}`, 'bad');
  }
}

// Timers
async function loadTimers() {
  const res = await api('/api/timers');
  const d = res.data;
  state.timers = Array.isArray(d) ? d : (d && (d.timers || d.items)) || [];
  renderTimers();
}

function renderTimers() {
  const box = $('timersList');
  if (!box) return;
  if (!state.timers.length) {
    clearAndAppend(box, el('div', { className: 'empty-state', text: 'Nenhum timer ativo.' }));
    return;
  }
  const nodes = state.timers.map((t) => {
    const id = t.id || t.timer_id;
    const rem = Number.isFinite(t.remaining_s)
      ? t.remaining_s
      : Number.isFinite(t.remaining_seconds)
      ? t.remaining_seconds
      : Number.isFinite(t.duration_s)
      ? t.duration_s
      : 0;
    return el(
      'div',
      { className: 'item-row' },
      el(
        'div',
        { className: 'item-row-main' },
        el('strong', { text: t.label || 'Timer' }),
        el('span', { className: 'mono', text: `${fmtCountdown(rem)} • ${t.status || 'ativo'}` })
      ),
      el(
        'button',
        {
          type: 'button',
          className: 'btn btn-danger btn-sm',
          text: 'Cancelar',
          onClick: async () => {
            try {
              await api(`/api/timers/${encodeURIComponent(id)}`, { method: 'DELETE' });
              loadTimers().catch(() => {});
            } catch (err) {
              toast(`Erro ao cancelar timer: ${err.message}`, 'bad');
            }
          },
        }
      )
    );
  });
  clearAndAppend(box, nodes);
}

// Alarmes
async function loadAlarms() {
  const res = await api('/api/alarms');
  const d = res.data;
  state.alarms = Array.isArray(d) ? d : (d && (d.alarms || d.items)) || [];
  renderAlarms();
}

function renderAlarms() {
  const box = $('alarmsList');
  if (!box) return;
  if (!state.alarms.length) {
    clearAndAppend(box, el('div', { className: 'empty-state', text: 'Nenhum alarme cadastrado.' }));
    return;
  }
  const nodes = state.alarms.map((a) => {
    const id = a.id || a.alarm_id;
    const enabled = a.enabled !== false;
    return el(
      'div',
      { className: 'item-row' },
      el(
        'div',
        { className: 'item-row-main' },
        el('strong', { className: 'mono', text: `${a.time || '--:--'} — ${a.label || 'Alarme'}` }),
        el('span', { text: enabled ? 'Ativo' : 'Desativado' })
      ),
      el(
        'div',
        { className: 'inline-row' },
        el('button', {
          type: 'button',
          className: `btn btn-sm ${enabled ? 'btn-ok' : ''}`,
          text: enabled ? 'ON' : 'OFF',
          onClick: async () => {
            try {
              await api(`/api/alarms/${encodeURIComponent(id)}`, {
                method: 'PATCH',
                body: { enabled: !enabled },
              });
              loadAlarms().catch(() => {});
            } catch (err) {
              toast(`Erro ao atualizar alarme: ${err.message}`, 'bad');
            }
          },
        }),
        el('button', {
          type: 'button',
          className: 'btn btn-danger btn-sm',
          text: 'Excluir',
          onClick: async () => {
            try {
              await api(`/api/alarms/${encodeURIComponent(id)}`, { method: 'DELETE' });
              loadAlarms().catch(() => {});
            } catch (err) {
              toast(`Erro ao excluir alarme: ${err.message}`, 'bad');
            }
          },
        })
      )
    );
  });
  clearAndAppend(box, nodes);
}

// ---------------- Protocolos, Kalman Sendspin & Arbitragem ----------------
async function loadProtocols() {
  const wrap = $('protocolCards');
  try {
    const res = await api('/api/protocols');
    const d = res.data || {};
    const list = Array.isArray(d)
      ? d
      : Array.isArray(d.protocols)
      ? d.protocols
      : Object.entries(d).map(([name, info]) => Object.assign({ name }, typeof info === 'object' ? info : { enabled: !!info }));
    state.protocols = list;

    if (!list.length) {
      clearAndAppend(wrap, el('div', { className: 'empty-state', text: 'Nenhum protocolo reportado pelo backend.' }));
      return;
    }

    const cards = list.map((p) => {
      const name = p.id || p.name || 'protocol';
      const enabled = p.enabled !== false && p.status !== 'disabled';
      const port = p.port ? `Porta ${p.port}` : 'Local';
      const desc = p.description || p.detail || p.mode || '';
      return el(
        'div',
        { className: 'card' },
        el(
          'div',
          { className: 'card-header', style: 'margin-bottom:8px;' },
          el('div', {}, el('h3', { className: 'card-title', text: p.display_name || name.toUpperCase() }), el('p', { className: 'card-sub mono', text: port })),
          el('span', { className: `badge ${enabled ? 'ok' : 'warn'}`, text: enabled ? 'Ativo' : 'Pausado' })
        ),
        desc ? el('p', { className: 'muted-text', text: desc, style: 'margin:0 0 12px;' }) : null,
        el('button', {
          type: 'button',
          className: `btn btn-sm ${enabled ? 'btn-warn' : 'btn-primary'}`,
          text: enabled ? 'Desativar' : 'Ativar',
          onClick: async () => {
            try {
              await api('/api/protocols/toggle', {
                method: 'POST',
                body: { protocol: name, name, enabled: !enabled },
              });
              toast(`Protocolo ${name}: ${!enabled ? 'ativado' : 'desativado'}.`, 'ok');
              loadProtocols().catch(() => {});
            } catch (err) {
              toast(`Falha ao alternar ${name}: ${err.message}`, 'bad');
            }
          },
        })
      );
    });
    clearAndAppend(wrap, cards);
    drawKalmanChart($('kalmanCanvas'), state.kalmanHistory);
  } catch (err) {
    clearAndAppend(wrap, el('div', { className: 'empty-state', text: `Erro ao carregar /api/protocols: ${err.message}` }));
  }
}

async function runSendspinSync() {
  try {
    const res = await api('/api/protocols/sendspin/sync', { method: 'POST', body: {} });
    const d = res.data || {};
    const offset = Number.isFinite(d.offset_ms) ? d.offset_ms : Number.isFinite(d.estimated_offset_ms) ? d.estimated_offset_ms : 0;
    const drift = Number.isFinite(d.drift_ppm) ? d.drift_ppm : null;
    const rtt = Number.isFinite(d.rtt_ms) ? d.rtt_ms : null;

    state.kalmanHistory.push(offset);
    if (state.kalmanHistory.length > 24) state.kalmanHistory.shift();

    $('kalmanOffset').textContent = `${offset.toFixed(2)} ms`;
    $('kalmanDrift').textContent = drift !== null ? `${drift.toFixed(2)} ppm` : '—';
    $('kalmanRtt').textContent = rtt !== null ? `${rtt.toFixed(1)} ms` : '—';
    drawKalmanChart($('kalmanCanvas'), state.kalmanHistory);
    toast('Sincronização Kalman (Sendspin) concluída.', 'ok');
  } catch (err) {
    toast(`Falha no sync Sendspin: ${err.message}`, 'bad');
  }
}

async function runArbitrate() {
  const candidates = [
    { device_id: 'echo-sala', rms_db: Number($('arbSala').value) },
    { device_id: 'echo-cozinha', rms_db: Number($('arbCozinha').value) },
    { device_id: 'echo-quarto', rms_db: Number($('arbQuarto').value) },
  ];
  const box = $('arbitrateResult');
  try {
    const res = await api('/api/protocols/arbitrate', {
      method: 'POST',
      body: { candidates, devices: candidates, port: 28930 },
    });
    const d = res.data || {};
    const winner = d.winner || (d.elected && d.elected.device_id) || '—';
    clearAndAppend(
      box,
      el(
        'div',
        { className: 'stack', style: 'gap:8px; text-align:left;' },
        el('div', { className: 'inline-row' }, el('span', { className: 'badge ok', text: `VENCEDOR: ${winner}` }), el('span', { className: 'muted-text mono', text: 'UDP 28930' })),
        el('pre', { className: 'code-box', text: prettyJson(d) })
      )
    );
    toast(`Arbitragem concluída: ${winner} venceu.`, 'ok');
  } catch (err) {
    clearAndAppend(box, el('div', { className: 'empty-state', text: `Erro em /api/protocols/arbitrate: ${err.message}` }));
  }
}

// ---------------- OTA Dinâmico (ETag / 304 + FSM) ----------------
const FSM_ORDER = ['STAGED', 'VERIFYING_SIG', 'AWAITING_HEALTH', 'COMMITTED', 'ROLLBACK'];

function setOtaFsm(current) {
  const up = String(current || 'IDLE').toUpperCase();
  state.otaFsm = up;
  const badge = $('otaFsmBadge');
  badge.textContent = up;
  badge.className = `badge mono ${up === 'COMMITTED' ? 'ok' : up === 'ROLLBACK' || up === 'FAILED' ? 'bad' : 'info'}`;

  document.querySelectorAll('#otaFsmTrack .fsm-step').forEach((node) => {
    const step = node.dataset.fsm;
    node.classList.remove('active', 'ok', 'bad');
    if (step === up) {
      if (up === 'COMMITTED') node.classList.add('ok');
      else if (up === 'ROLLBACK') node.classList.add('bad');
      else node.classList.add('active');
    } else if (up === 'COMMITTED' && FSM_ORDER.indexOf(step) < 3) {
      node.classList.add('ok');
    }
  });
}

function addOtaHistoryRow(action, status, etag, note) {
  state.otaHistory.unshift({
    ts: fmtTime(),
    action,
    status,
    etag: etag || '—',
    note: note || '',
  });
  if (state.otaHistory.length > 20) state.otaHistory.pop();
  const tbody = $('otaHistoryBody');
  if (!tbody) return;
  const rows = state.otaHistory.map((h) => {
    const cls = h.status === 200 || h.status === 'OK' || h.status === 'COMMITTED'
      ? 'ok'
      : h.status === 304
      ? 'info'
      : 'bad';
    return el(
      'tr',
      {},
      el('td', { className: 'mono', text: h.ts }),
      el('td', { className: 'mono', text: h.action }),
      el('td', {}, el('span', { className: `badge ${cls} mono`, text: String(h.status) })),
      el('td', { className: 'mono', text: h.etag }),
      el('td', { text: h.note })
    );
  });
  clearAndAppend(tbody, rows);
}

async function fetchOtaPackage() {
  const profile = $('otaProfileSelect').value;
  const channel = $('otaChannelSelect').value;
  const payloadType = $('otaPayloadSelect').value;
  const inm = $('otaIfNoneMatch').value.trim();

  const headers = {};
  if (inm) headers['If-None-Match'] = inm;

  const qs = new URLSearchParams({ profile, channel, payloadType });
  try {
    const res = await api(`/ota/package?${qs.toString()}`, { headers });
    const etag = res.headers.get('etag') || (res.data && res.data.etag) || '';
    const badge = $('otaHttpBadge');
    badge.textContent = `HTTP ${res.status}`;
    badge.className = `badge mono ${res.status === 304 ? 'info' : 'ok'}`;

    if (res.status === 304) {
      $('otaResponseBox').textContent = `HTTP 304 Not Modified\n\nO manifesto não mudou para ETag: ${inm || etag || '(mesmo)'}.\nZero bytes de payload reenviados (economia de banda CloudFront-style).`;
      addOtaHistoryRow('GET /ota/package', 304, inm || etag, 'Cache válido — não modificado');
      toast('OTA retornou 304 Not Modified (ETag intacto).', 'ok');
    } else {
      if (etag) $('otaIfNoneMatch').value = etag;
      $('otaResponseBox').textContent = prettyJson(res.data);
      addOtaHistoryRow('GET /ota/package', res.status, etag, `${profile}/${channel} (${payloadType})`);
      toast(`Pacote OTA obtido (HTTP ${res.status}). ETag preenchido para testar 304.`, 'ok');
    }
  } catch (err) {
    $('otaHttpBadge').textContent = `HTTP ${err.status || 'ERR'}`;
    $('otaHttpBadge').className = 'badge mono bad';
    $('otaResponseBox').textContent = `Erro: ${err.message}`;
    addOtaHistoryRow('GET /ota/package', err.status || 'ERR', inm, err.message);
  }
}

async function loadOtaStatus() {
  try {
    const res = await api('/api/ota/status');
    $('otaStatusBox').textContent = prettyJson(res.data);
    if (res.data && res.data.state) setOtaFsm(res.data.state);
  } catch (err) {
    $('otaStatusBox').textContent = `Erro em /api/ota/status: ${err.message}`;
  }
}

async function checkOta() {
  try {
    const res = await api('/api/ota/check', {
      method: 'POST',
      body: {
        profile: $('otaProfileSelect').value,
        channel: $('otaChannelSelect').value,
      },
    });
    $('otaResponseBox').textContent = prettyJson(res.data);
    const etag = (res.data && res.data.etag) || '';
    if (etag) $('otaIfNoneMatch').value = etag;
    addOtaHistoryRow('POST /api/ota/check', res.status, etag, 'Verificação solicitada');
    loadOtaStatus().catch(() => {});
  } catch (err) {
    toast(`Erro em /api/ota/check: ${err.message}`, 'bad');
  }
}

async function simulateOta() {
  const tamper = $('otaTamperToggle').checked;
  const seq = tamper
    ? ['STAGED', 'VERIFYING_SIG', 'ROLLBACK']
    : ['STAGED', 'VERIFYING_SIG', 'AWAITING_HEALTH', 'COMMITTED'];

  // Mostra progressão visual clara da máquina de estados enquanto executa
  setOtaFsm(seq[0]);
  try {
    const res = await api('/api/ota/simulate', {
      method: 'POST',
      body: {
        profile: $('otaProfileSelect').value,
        channel: $('otaChannelSelect').value,
        tamper_signature: tamper,
        tampered: tamper,
      },
    });
    const finalState = (res.data && (res.data.final_state || res.data.state)) || seq[seq.length - 1];
    $('otaStatusBox').textContent = prettyJson(res.data);
    let idx = 1;
    const stepTimer = setInterval(() => {
      if (idx < seq.length - 1) {
        setOtaFsm(seq[idx]);
        idx += 1;
      } else {
        clearInterval(stepTimer);
        setOtaFsm(finalState);
      }
    }, 320);
    addOtaHistoryRow('POST /api/ota/simulate', String(finalState).toUpperCase(), (res.data && res.data.etag) || '', tamper ? 'Assinatura adulterada (teste HMAC)' : 'Validação HMAC-SHA256 OK');
    toast(tamper ? 'Simulação concluiu em ROLLBACK (HMAC inválido).' : 'Simulação concluiu em COMMITTED.', tamper ? 'warn' : 'ok');
  } catch (err) {
    setOtaFsm('ROLLBACK');
    toast(`Erro na simulação OTA: ${err.message}`, 'bad');
  }
}

// ---------------- Inspetor REA & Compatibilidade ----------------
async function loadReaMatrix() {
  const tbody = $('reaMatrixBody');
  const reposGrid = $('reaReposGrid');
  try {
    const res = await api('/api/rea/matrix');
    state.reaLoaded = true;
    const d = res.data || {};
    const models = Array.isArray(d) ? d : d.models || d.matrix || d.devices || [];
    if (!models.length) {
      clearAndAppend(tbody, el('tr', {}, el('td', { colSpan: 5, className: 'muted-text', text: 'Matriz vazia retornada pelo backend.' })));
    } else {
      const rows = models.map((m) => {
        const status = String(m.status || m.verification_status || 'unknown').toLowerCase();
        const cls = status.includes('verified') || status.includes('supported') ? 'ok' : status.includes('reference') ? 'info' : 'bad';
        return el(
          'tr',
          {},
          el('td', { className: 'mono', text: m.model || m.model_number || m.id || '—' }),
          el('td', { className: 'mono', text: m.codename || '—' }),
          el('td', { text: m.soc || '—' }),
          el('td', {}, el('span', { className: `badge ${cls}`, text: m.status || m.verification_status || '—' })),
          el('td', { text: m.notes || m.note || m.evidence || '—' })
        );
      });
      clearAndAppend(tbody, rows);
    }

    const repos = d.repositories || d.repos || d.reused_modules || [];
    if (Array.isArray(repos) && repos.length) {
      const cards = repos.map((r) => {
        const status = String(r.status || r.role || '').toLowerCase();
        const cls = status.includes('exclu') || status.includes('unverified') ? 'warn' : 'info';
        return el(
          'div',
          { className: 'card', style: 'padding:14px;' },
          el('div', { className: 'card-header', style: 'margin-bottom:6px;' }, el('strong', { className: 'mono', text: r.name || r.repo || 'repo' }), r.status ? el('span', { className: `badge ${cls}`, text: r.status }) : null),
          el('p', { className: 'muted-text', text: r.summary || r.reused || r.purpose || '', style: 'margin:0;' })
        );
      });
      clearAndAppend(reposGrid, cards);
    } else {
      clearAndAppend(reposGrid, el('div', { className: 'empty-state', text: 'O backend não incluiu lista de repositórios em /api/rea/matrix.' }));
    }
  } catch (err) {
    clearAndAppend(tbody, el('tr', {}, el('td', { colSpan: 5, className: 'muted-text', text: `Erro ao ler /api/rea/matrix: ${err.message}` })));
  }
}

async function runAuditDomains() {
  const box = $('auditDomainsResult');
  try {
    const res = await api('/api/rea/audit_domains', { method: 'POST', body: { profile: state.profileId } });
    clearAndAppend(box, el('pre', { className: 'code-box', text: prettyJson(res.data) }));
  } catch (err) {
    clearAndAppend(box, el('div', { className: 'empty-state', text: `Erro em /api/rea/audit_domains: ${err.message}` }));
  }
}

async function runProbe() {
  const box = $('probeResult');
  try {
    const res = await api('/api/rea/probe', { method: 'POST', body: { profile: state.profileId } });
    clearAndAppend(box, el('pre', { className: 'code-box', text: prettyJson(res.data) }));
  } catch (err) {
    clearAndAppend(box, el('div', { className: 'empty-state', text: `Erro em /api/rea/probe: ${err.message}` }));
  }
}

// ---------------- Rotinas, Doctor & Logs ----------------
async function loadRoutines() {
  const box = $('routinesList');
  try {
    const res = await api('/api/routines');
    const d = res.data;
    state.routines = Array.isArray(d) ? d : (d && (d.routines || d.items)) || [];
    if (!state.routines.length) {
      clearAndAppend(box, el('div', { className: 'empty-state', text: 'Nenhuma rotina cadastrada.' }));
      return;
    }
    const rows = state.routines.map((r) => {
      const id = r.id || r.routine_id;
      return el(
        'div',
        { className: 'item-row' },
        el(
          'div',
          { className: 'item-row-main' },
          el('strong', { text: r.name || 'Rotina' }),
          el('span', { className: 'mono', text: typeof r.action === 'string' ? r.action : prettyJson(r.actions || r.action || '') })
        ),
        el(
          'div',
          { className: 'inline-row' },
          el('button', {
            type: 'button',
            className: 'btn btn-primary btn-sm',
            text: 'Executar',
            onClick: async () => {
              try {
                await api(`/api/routines/${encodeURIComponent(id)}/run`, { method: 'POST', body: {} });
                toast(`Rotina "${r.name}" executada.`, 'ok');
              } catch (err) {
                toast(`Erro ao executar rotina: ${err.message}`, 'bad');
              }
            },
          }),
          el('button', {
            type: 'button',
            className: 'btn btn-danger btn-sm',
            text: 'Excluir',
            onClick: async () => {
              try {
                await api(`/api/routines/${encodeURIComponent(id)}`, { method: 'DELETE' });
                loadRoutines().catch(() => {});
              } catch (err) {
                toast(`Erro ao excluir rotina: ${err.message}`, 'bad');
              }
            },
          })
        )
      );
    });
    clearAndAppend(box, rows);
  } catch (err) {
    clearAndAppend(box, el('div', { className: 'empty-state', text: `Erro em /api/routines: ${err.message}` }));
  }
}

async function runDoctor() {
  const box = $('doctorChecksList');
  try {
    const res = await api('/api/doctor?format=json');
    const d = res.data || {};
    const checks = Array.isArray(d) ? d : d.checks || d.results || d.items || [];
    if (!checks.length) {
      clearAndAppend(box, el('pre', { className: 'code-box', text: prettyJson(d) }));
      return;
    }
    const rows = checks.map((c) => {
      const st = String(c.status || c.level || 'OK').toUpperCase();
      const cls = st === 'OK' || st === 'PASS' ? 'ok' : st === 'WARN' ? 'warn' : st === 'UNVERIFIED' ? 'purple' : 'bad';
      return el(
        'div',
        { className: 'item-row' },
        el(
          'div',
          { className: 'item-row-main' },
          el('strong', { text: c.name || c.check || c.id || 'Check' }),
          el('span', { text: c.message || c.detail || c.summary || '' })
        ),
        el('span', { className: `badge ${cls} mono`, text: st })
      );
    });
    clearAndAppend(box, rows);
    toast('Relatório echoos-doctor atualizado.', 'ok');
  } catch (err) {
    clearAndAppend(box, el('div', { className: 'empty-state', text: `Erro em /api/doctor: ${err.message}` }));
  }
}

function appendLogLine(entry) {
  const feed = $('logFeed');
  if (!feed) return;
  const empty = feed.querySelector('.empty-state');
  if (empty) empty.remove();

  const level = String(entry.level || 'INFO').toUpperCase();
  const row = el(
    'div',
    { className: 'log-line' },
    el('span', { className: 'ts', text: fmtTime(entry.timestamp || entry.ts) }),
    el('span', { className: `lvl-${level}`, text: level }),
    el('span', { text: entry.message || entry.msg || prettyJson(entry) })
  );
  feed.appendChild(row);
  while (feed.children.length > 250) {
    feed.firstElementChild.remove();
  }
  feed.scrollTop = feed.scrollHeight;
}

async function loadLogs() {
  const feed = $('logFeed');
  try {
    const res = await api('/api/logs');
    const d = res.data;
    const items = Array.isArray(d) ? d : (d && (d.logs || d.entries || d.items)) || [];
    if (!items.length) {
      clearAndAppend(feed, el('div', { className: 'empty-state', text: 'Nenhum log retornado por /api/logs ainda.' }));
      return;
    }
    clearAndAppend(feed);
    items.slice(-150).forEach((entry) => appendLogLine(entry));
  } catch (err) {
    clearAndAppend(feed, el('div', { className: 'empty-state', text: `Erro ao ler /api/logs: ${err.message}` }));
  }
}

// ---------------- Web Speech API opcional ----------------
function initWebSpeech() {
  const btn = $('webSpeechBtn');
  const hint = $('speechSupportHint');
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) {
    btn.disabled = true;
    hint.textContent = 'Web Speech API não suportada neste navegador — use o campo de texto acima.';
    return;
  }
  hint.textContent = 'Web Speech API disponível (pt-BR). Clique no microfone para ditar um comando.';
  let rec = null;
  let active = false;

  btn.addEventListener('click', () => {
    if (active && rec) {
      rec.stop();
      return;
    }
    rec = new SpeechRec();
    rec.lang = 'pt-BR';
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    active = true;
    btn.classList.add('btn-danger');

    rec.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript || '';
      if (transcript) {
        $('voiceInput').value = transcript;
        sendUtterance(transcript);
      }
    };
    rec.onerror = (ev) => {
      toast(`Reconhecimento de voz: ${ev.error || 'erro'}`, 'warn');
    };
    rec.onend = () => {
      active = false;
      btn.classList.remove('btn-danger');
    };
    rec.start();
  });
}

// ---------------- Construção da Grade de Padrões do Anel ----------------
function buildPatternGrid() {
  const grid = $('patternGrid');
  if (!grid) return;
  const chips = RING_PATTERNS.map((p) =>
    el(
      'button',
      {
        type: 'button',
        className: 'pattern-chip',
        dataset: { pattern: p.id },
        onClick: () => {
          state.pattern = p.id;
          syncConsoleUI();
          pushRing({ pattern: p.id });
        },
      },
      el('span', { className: 'swatch', style: `background:${p.swatch}; box-shadow:0 0 8px ${p.swatch};` }),
      el('span', { text: p.label })
    )
  );
  clearAndAppend(grid, chips);
}

// ---------------- Wiring de Eventos ----------------
function bindEvents() {
  // Navegação
  document.querySelectorAll('.nav-item').forEach((btn) => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });

  // Topbar
  $('profileSelect').addEventListener('change', (e) => switchProfile(e.target.value));
  $('pairPhysicalBtn').addEventListener('click', triggerPhysicalPair);
  $('toggleChimeBtn').addEventListener('click', () => {
    state.chimeEnabled = !state.chimeEnabled;
    $('toggleChimeBtn').textContent = `Sons: ${state.chimeEnabled ? 'ON' : 'OFF'}`;
  });
  $('testChimeBtn').addEventListener('click', () => playChime('wake', true));

  // Botões físicos
  document.querySelectorAll('[data-hw-btn]').forEach((btn) => {
    btn.addEventListener('click', () => pressHwButton(btn.dataset.hwBtn));
  });

  // Sliders e switches HAL
  $('volumeSlider').addEventListener('input', (e) => {
    state.volume = Number(e.target.value);
    $('volumeLabel').textContent = `${state.volume}%`;
    $('volumeValueBadge').textContent = `${state.volume}%`;
  });
  $('volumeSlider').addEventListener('change', () => pushAudio());

  $('brightnessSlider').addEventListener('input', (e) => {
    state.brightness = Number(e.target.value);
    $('brightnessLabel').textContent = `${state.brightness}%`;
  });
  $('brightnessSlider').addEventListener('change', () => pushRing());

  $('luxSlider').addEventListener('input', (e) => {
    const val = Number(e.target.value);
    state.lux = val;
    $('luxLabel').textContent = `${val} lx`;
    // Histerese visual imediata: entra <15, sai >30
    if (val < 15) state.nightMode = true;
    else if (val > 30) state.nightMode = false;
    $('hwNightBadge').textContent = state.nightMode ? 'Modo Noite' : 'Modo Dia';
    $('hwNightBadge').className = `badge ${state.nightMode ? 'purple' : 'ok'}`;
    $('kpiNightMode').textContent = state.nightMode ? 'NOITE' : 'DIA';
  });
  $('luxSlider').addEventListener('change', () => pushSensors());

  $('tempSlider').addEventListener('input', (e) => {
    state.tempC = Number(e.target.value);
    $('tempLabel').textContent = `${state.tempC} °C`;
  });
  $('tempSlider').addEventListener('change', () => pushSensors());

  $('dndToggle').addEventListener('change', () => pushAudio());
  $('eqClarityToggle').addEventListener('change', () => pushAudio());
  $('tasBoostToggle').addEventListener('change', () => pushAudio());
  $('duckingToggle').addEventListener('change', () => {
    pushSensors();
    pushAudio();
  });

  $('beamSlider').addEventListener('input', (e) => {
    state.beamIndex = Number(e.target.value);
    $('beamLabel').textContent = String(state.beamIndex);
  });
  $('beamSlider').addEventListener('change', () => pushRing());

  // Voz
  $('wakeTriggerBtn').addEventListener('click', triggerWakeWord);
  $('voiceForm').addEventListener('submit', (e) => {
    e.preventDefault();
    const input = $('voiceInput');
    const txt = input.value;
    input.value = '';
    sendUtterance(txt);
  });
  $('guardApproveBtn').addEventListener('click', () => resolveActionGuard(true));
  $('guardDenyBtn').addEventListener('click', () => resolveActionGuard(false));

  // Timers
  $('timerForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const label = $('timerLabel').value.trim() || 'Timer';
    const duration_s = Math.max(5, Number($('timerSeconds').value) || 60);
    try {
      await api('/api/timers', { method: 'POST', body: { label, duration_s, seconds: duration_s } });
      playChime('timer', state.chimeEnabled);
      toast(`Timer "${label}" iniciado (${duration_s}s).`, 'ok');
      loadTimers().catch(() => {});
    } catch (err) {
      toast(`Erro ao criar timer: ${err.message}`, 'bad');
    }
  });

  // Alarmes
  $('alarmForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const time = $('alarmTime').value;
    const label = $('alarmLabel').value.trim() || 'Alarme';
    try {
      await api('/api/alarms', { method: 'POST', body: { time, label, enabled: true } });
      toast(`Alarme "${label}" criado para ${time}.`, 'ok');
      loadAlarms().catch(() => {});
    } catch (err) {
      toast(`Erro ao criar alarme: ${err.message}`, 'bad');
    }
  });

  // Protocolos
  $('sendspinSyncBtn').addEventListener('click', runSendspinSync);
  $('runArbitrateBtn').addEventListener('click', runArbitrate);

  // OTA
  $('otaFetchPkgBtn').addEventListener('click', fetchOtaPackage);
  $('otaCheckBtn').addEventListener('click', checkOta);
  $('otaClearEtagBtn').addEventListener('click', () => { $('otaIfNoneMatch').value = ''; });
  $('otaSimulateBtn').addEventListener('click', simulateOta);
  $('otaRefreshStatusBtn').addEventListener('click', loadOtaStatus);

  // REA
  $('reaReloadBtn').addEventListener('click', loadReaMatrix);
  $('auditDomainsBtn').addEventListener('click', runAuditDomains);
  $('runProbeBtn').addEventListener('click', runProbe);

  // Rotinas, Doctor & Logs
  $('routineForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = $('routineName').value.trim();
    const action = $('routineAction').value.trim();
    if (!name || !action) return;
    try {
      await api('/api/routines', { method: 'POST', body: { name, action } });
      $('routineName').value = '';
      $('routineAction').value = '';
      toast(`Rotina "${name}" criada.`, 'ok');
      loadRoutines().catch(() => {});
    } catch (err) {
      toast(`Erro ao criar rotina: ${err.message}`, 'bad');
    }
  });
  $('runDoctorBtn').addEventListener('click', runDoctor);
  $('refreshLogsBtn').addEventListener('click', loadLogs);
  $('clearLogsUiBtn').addEventListener('click', () => {
    clearAndAppend($('logFeed'), el('div', { className: 'empty-state', text: 'Visualização limpa. Novos eventos aparecerão automaticamente.' }));
  });
}

// Tick local para contagem regressiva suave dos timers ativos
function startTimerTicker() {
  setInterval(() => {
    if (!state.timers.length) return;
    let changed = false;
    for (const t of state.timers) {
      if (Number.isFinite(t.remaining_s) && t.remaining_s > 0) {
        t.remaining_s = Math.max(0, t.remaining_s - 1);
        changed = true;
      } else if (Number.isFinite(t.remaining_seconds) && t.remaining_seconds > 0) {
        t.remaining_seconds = Math.max(0, t.remaining_seconds - 1);
        changed = true;
      }
    }
    if (changed && state.activeTab === 'voice') renderTimers();
  }, 1000);
}

// ---------------- Inicialização ----------------
function init() {
  buildPatternGrid();
  bindEvents();
  initWebSpeech();
  syncConsoleUI();
  startAnimationLoop();
  startTimerTicker();

  loadHealthAndState().catch(() => {});
  loadTimers().catch(() => {});
  loadAlarms().catch(() => {});
  connectSSE();

  // Polling leve de fallback caso SSE esteja indisponível
  setInterval(() => {
    if (!state.sseConnected) {
      loadHealthAndState().catch(() => {});
    }
  }, 6000);
}

init();
