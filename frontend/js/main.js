/**
 * main.js — Lógica principal del frontend.
 * Gestiona: búsqueda, petición al backend, loader, tabs, estado UI.
 */

const API_BASE = '';   // mismo origen; en prod cambiar a la URL del backend

/* ── Referencias DOM ─────────────────────────────────────────── */
const tickerInput    = document.getElementById('tickerInput');
const analyzeBtn     = document.getElementById('analyzeBtn');
const loaderWrap     = document.getElementById('loaderWrap');
const loaderMsg      = document.getElementById('loaderMsg');
const errorWrap      = document.getElementById('errorWrap');
const errorMsg       = document.getElementById('errorMsg');
const resultsSection = document.getElementById('resultsSection');
const statusDot      = document.getElementById('statusDot');
const tabNav         = document.getElementById('tabNav');

/* ── Mensajes del loader ─────────────────────────────────────── */
const LOADER_MSGS = [
  'Conectando con yfinance…',
  'Obteniendo datos fundamentales…',
  'Descargando métricas del ETF sectorial…',
  'Calculando puntuaciones…',
  'Evaluando ventaja competitiva…',
  'Aplicando factor riesgo país…',
  'Ensamblando el análisis…',
];

let _loaderInterval = null;

function startLoader() {
  let idx = 0;
  loaderMsg.textContent = LOADER_MSGS[0];
  _loaderInterval = setInterval(() => {
    idx = (idx + 1) % LOADER_MSGS.length;
    loaderMsg.textContent = LOADER_MSGS[idx];
  }, 1800);
}

function stopLoader() {
  clearInterval(_loaderInterval);
  _loaderInterval = null;
}

/* ── Estado UI ───────────────────────────────────────────────── */
function showLoader() {
  hideAll();
  loaderWrap.classList.remove('hidden');
  startLoader();
}

function showError(msg) {
  stopLoader();
  hideAll();
  errorMsg.textContent = msg;
  errorWrap.classList.remove('hidden');
}

function showResults(data) {
  stopLoader();
  hideAll();
  renderResults(data);          // definido en renderer.js
  resultsSection.classList.remove('hidden');
  // Scroll suave a los resultados
  setTimeout(() => {
    resultsSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, 100);
}

function hideAll() {
  loaderWrap.classList.add('hidden');
  errorWrap.classList.add('hidden');
  resultsSection.classList.add('hidden');
}

/* ── Llamada al backend ──────────────────────────────────────── */
async function analyze(rawTicker) {
  const ticker = rawTicker.trim().toUpperCase();
  if (!ticker) {
    showError('Introduce un ticker válido (ej. AAPL, GSL, BRK.B).');
    return;
  }

  showLoader();
  analyzeBtn.disabled = true;

  try {
    const res = await fetch(`${API_BASE}/api/analyze`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ ticker }),
    });

    const data = await res.json();

    if (!res.ok) {
      throw new Error(data.error || `Error ${res.status}`);
    }

    showResults(data);
    // Resetear tabs al primer panel
    activateTab('quantitative');

  } catch (err) {
    if (err.name === 'TypeError') {
      showError('No se pudo conectar con el servidor. ¿Está el backend en marcha?');
    } else {
      showError(err.message || 'Error desconocido. Inténtalo de nuevo.');
    }
  } finally {
    analyzeBtn.disabled = false;
  }
}

/* ── Eventos ─────────────────────────────────────────────────── */
analyzeBtn.addEventListener('click', () => {
  analyze(tickerInput.value);
});

tickerInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') analyze(tickerInput.value);
});

// Auto-mayúsculas mientras se escribe
tickerInput.addEventListener('input', () => {
  const pos = tickerInput.selectionStart;
  tickerInput.value = tickerInput.value.toUpperCase();
  tickerInput.setSelectionRange(pos, pos);
});

/* ── Tabs ────────────────────────────────────────────────────── */
function activateTab(tabId) {
  // Botones
  tabNav.querySelectorAll('.tab-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.tab === tabId);
  });
  // Paneles
  ['quantitative', 'moat', 'management'].forEach(id => {
    const panel = document.getElementById(`tab-${id}`);
    if (panel) panel.classList.toggle('hidden', id !== tabId);
  });
}

tabNav.addEventListener('click', (e) => {
  const btn = e.target.closest('.tab-btn');
  if (!btn) return;
  activateTab(btn.dataset.tab);
});

/* ── Health check ────────────────────────────────────────────── */
async function checkHealth() {
  try {
    const res = await fetch(`${API_BASE}/api/health`);
    if (res.ok) {
      statusDot.classList.add('online');
      statusDot.classList.remove('offline');
      statusDot.title = 'Backend online';
    } else {
      throw new Error();
    }
  } catch {
    statusDot.classList.add('offline');
    statusDot.classList.remove('online');
    statusDot.title = 'Backend offline';
  }
}

// Comprueba el estado del backend al cargar y cada 30 s
checkHealth();
setInterval(checkHealth, 30_000);

/* ── Atajo de teclado global: / para enfocar el input ────────── */
document.addEventListener('keydown', (e) => {
  if (e.key === '/' && document.activeElement !== tickerInput) {
    e.preventDefault();
    tickerInput.focus();
    tickerInput.select();
  }
});
