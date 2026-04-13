/**
 * renderer.js — Construye el HTML de resultados a partir del JSON del backend.
 */

/* ── Helpers ──────────────────────────────────────────────────── */

function fmt(val, fallback = 'N/D') {
  return (val !== null && val !== undefined) ? val : fallback;
}

function fmtCap(cap) {
  if (!cap) return 'N/D';
  if (cap >= 1e12) return `$${(cap / 1e12).toFixed(2)}T`;
  if (cap >= 1e9)  return `$${(cap / 1e9).toFixed(2)}B`;
  if (cap >= 1e6)  return `$${(cap / 1e6).toFixed(2)}M`;
  return `$${cap.toFixed(0)}`;
}

function scoreColor(score, maxScore) {
  const pct = score / maxScore;
  if (pct >= 0.70) return 'var(--green)';
  if (pct >= 0.45) return 'var(--amber)';
  return 'var(--red)';
}

function buildPips(score, maxScore = 5) {
  const filled = Math.round((score / maxScore) * 5);
  let html = '<div class="pips">';
  for (let i = 0; i < 5; i++) {
    let cls = 'pip';
    if (i < filled) {
      if (filled >= 4)      cls += ' filled-high';
      else if (filled >= 3) cls += ' filled-mid';
      else                  cls += ' filled-low';
    }
    html += `<div class="${cls}"></div>`;
  }
  html += '</div>';
  return html;
}

function categoryBadge(cat) {
  const map = {
    value:         'Valoración',
    profitability: 'Rentabilidad',
    growth:        'Crecimiento',
    health:        'Salud Fin.',
  };
  return `<span class="td-category cat-${cat}">${map[cat] || cat}</span>`;
}

/* ── Company Header ───────────────────────────────────────────── */

function renderCompanyHeader(data) {
  const priceStr = data.current_price
    ? `${data.current_price.toFixed(2)} <span class="ch-currency">${data.currency}</span>`
    : 'N/D';

  // Badge del nivel de benchmark: industry es más preciso que sector
  const levelColor = {
    industry: 'var(--green)',
    sector:   'var(--amber)',
    default:  'var(--text-dim)',
  }[data.etf_level] || 'var(--text-dim)';

  const levelLabel = {
    industry: '📐 Benchmark por industria',
    sector:   '📊 Benchmark por sector',
    default:  '📈 Benchmark mercado general',
  }[data.etf_level] || '';

  const industryTag = data.industry
    ? `<span class="ch-tag">${data.industry}</span>`
    : '';

  return `
    <div class="ch-left">
      <div class="ch-ticker">${data.ticker}</div>
      <div class="ch-name">${data.company_name}</div>
      <div class="ch-meta">
        <span class="ch-tag">${data.sector || 'Sector N/D'}</span>
        ${industryTag}
        <span class="ch-tag">${data.country || 'País N/D'}</span>
        <span class="ch-tag">${data.exchange || ''}</span>
        <span class="ch-tag" style="border-color:${levelColor};color:${levelColor}">
          ${levelLabel}: ${data.etf_ticker}
        </span>
      </div>
      ${data.description ? `<div class="ch-desc">${data.description}</div>` : ''}
    </div>
    <div class="ch-right">
      <div class="ch-price">${priceStr}</div>
      <div class="ch-cap">Cap. bursátil: ${fmtCap(data.market_cap)}</div>
    </div>
  `;
}

/* ── Score Dial ───────────────────────────────────────────────── */

function renderScoreSection(data) {
  const total   = data.score_breakdown.total;
  const maxScore = data.score_breakdown.max;
  const quant   = data.score_breakdown.quantitative;
  const qual    = data.score_breakdown.qualitative;
  const bonus   = data.score_breakdown.country_bonus;

  const circumference = 2 * Math.PI * 46; // r=46
  const offset = circumference * (1 - total / maxScore);

  const color = scoreColor(total, maxScore);

  const bars = [
    { label: 'Cuantitativo',       pts: quant,   max: 80,  cls: '' },
    { label: 'Cualitativo',        pts: qual,     max: 20,  cls: 'blue' },
    { label: 'Bonus Riesgo País',  pts: bonus,    max: 5,   cls: 'green' },
  ];

  const barsHtml = bars.map(b => `
    <div class="score-bar-row">
      <span class="score-bar-label">${b.label}</span>
      <div class="score-bar-track">
        <div class="score-bar-fill ${b.cls}" style="width:${(b.pts/b.max*100).toFixed(1)}%"></div>
      </div>
      <span class="score-bar-pts">${b.pts.toFixed(1)} / ${b.max}</span>
    </div>
  `).join('');

  const smeta = data.strategy_meta;

  return `
    <div class="score-dial">
      <svg viewBox="0 0 100 100">
        <circle class="score-dial-track" cx="50" cy="50" r="46"/>
        <circle class="score-dial-fill"
          cx="50" cy="50" r="46"
          stroke="${color}"
          stroke-dasharray="${circumference}"
          stroke-dashoffset="${offset}"
          id="dialFill"
        />
      </svg>
      <div class="score-dial-center">
        <span class="score-number" style="color:${color}">${total.toFixed(0)}</span>
        <span class="score-max">/ ${maxScore}</span>
      </div>
    </div>

    <div class="score-bars">${barsHtml}</div>

    <div class="score-strategy">
      <div class="strategy-icon">${smeta.icon}</div>
      <div class="strategy-name" style="color:${smeta.color}">${data.strategy}</div>
      <div class="strategy-desc">${smeta.description}</div>
    </div>
  `;
}

/* ── Metrics Table ────────────────────────────────────────────── */

function renderMetricsTable(metrics) {
  const categories = ['value', 'profitability', 'growth', 'health'];
  const catLabels  = {
    value: 'Valoración', profitability: 'Rentabilidad',
    growth: 'Crecimiento', health: 'Salud Financiera'
  };

  let html = `
    <div class="metrics-table-wrap">
    <table class="metrics-table">
      <thead>
        <tr>
          <th>Categoría</th>
          <th>Métrica</th>
          <th>Empresa</th>
          <th>Benchmark</th>
          <th>Peso</th>
          <th>Puntuación</th>
          <th>Interpretación</th>
        </tr>
      </thead>
      <tbody>
  `;

  for (const cat of categories) {
    const group = metrics.filter(m => m.category === cat);
    if (!group.length) continue;

    html += `
      <tr class="category-group-header">
        <td colspan="7">${catLabels[cat]}</td>
      </tr>
    `;

    for (const m of group) {
      const compVal = m.has_data
        ? `<span class="td-value">${m.company_fmt}</span>`
        : `<span class="td-nodata">N/D</span>`;

      const pips = buildPips(m.score, 5);

      // Mostrar peso ajustado con indicador visual si cambió
      const weightDelta = m.weight_note ? true : false;
      const weightHtml = weightDelta
        ? `<span class="td-value" style="color:var(--amber)" title="${m.weight_note}">${m.weight.toFixed(1)} ${m.weight > m.base_weight ? '↑' : '↓'}</span>`
        : `<span class="td-benchmark">${m.weight.toFixed(1)}</span>`;

      const scoreHtml = `
        <div class="score-pip">
          ${pips}
          <span class="score-num">${m.score.toFixed(1)}/5</span>
        </div>
      `;

      html += `
        <tr>
          <td>${categoryBadge(cat)}</td>
          <td class="td-value">${m.label}</td>
          <td>${compVal}</td>
          <td class="td-benchmark">${m.benchmark_fmt}</td>
          <td>${weightHtml}</td>
          <td>${scoreHtml}</td>
          <td class="td-comment">${m.comment}</td>
        </tr>
      `;
    }
  }

  html += '</tbody></table></div>';
  return html;
}

/* ── Qualitative Panel ────────────────────────────────────────── */

function renderQualCards(items, maxPer) {
  return items.map(item => {
    const pct = (item.score / item.max * 100).toFixed(1);
    return `
      <div class="qual-card">
        <div>
          <div class="qual-label">${item.label}</div>
          <div class="qual-raw">${item.raw}</div>
          <div class="qual-comment">${item.comment}</div>
        </div>
        <div class="qual-score-wrap">
          <div class="qual-score">${item.score.toFixed(1)}</div>
          <div class="qual-max">/ ${item.max.toFixed(1)}</div>
          <div class="qual-bar-track">
            <div class="qual-bar-fill" style="width:${pct}%"></div>
          </div>
        </div>
      </div>
    `;
  }).join('');
}

function renderMoat(data) {
  const cards = renderQualCards(data.moat_detail, 10);
  return `
    <div class="qual-section-title">Foso Competitivo (Moat)</div>
    <div class="qual-grid">${cards}</div>
    <div class="qual-total-row">
      <span class="qual-total-label">Puntuación Ventaja Competitiva</span>
      <span class="qual-total-score">${data.moat_score.toFixed(1)} / 10</span>
    </div>
  `;
}

function renderManagement(data) {
  const cards = renderQualCards(data.management_detail, 10);
  return `
    <div class="qual-section-title">Calidad del Equipo Directivo</div>
    <div class="qual-grid">${cards}</div>
    <div class="qual-total-row">
      <span class="qual-total-label">Puntuación Equipo Directivo</span>
      <span class="qual-total-score">${data.management_score.toFixed(1)} / 10</span>
    </div>
  `;
}

/* ── Country Risk ─────────────────────────────────────────────── */

function renderCountryRow(cr) {
  const spreadColor = cr.spread <= 0 ? 'var(--green)' : cr.spread > 4 ? 'var(--red)' : 'var(--amber)';
  return `
    <span class="country-label">País:</span>
    <span class="country-value">${cr.country}</span>
    <span class="country-rating">S&P ${cr.rating}</span>
    <span style="color:var(--text-dim);font-size:0.75rem">
      Bono 10Y: <span style="color:${spreadColor}">${cr.country_yield?.toFixed(2) ?? '?'}%</span>
      vs USA <span style="color:var(--text)">${cr.us_yield?.toFixed(2) ?? '?'}%</span>
      · Spread: <span style="color:${spreadColor}">${cr.spread >= 0 ? '+' : ''}${cr.spread?.toFixed(2) ?? '?'}pp</span>
    </span>
    <span class="country-bonus">+${cr.bonus} pts bonus</span>
    <span class="country-comment">${cr.comment}</span>
  `;
}

/* ── Main render ──────────────────────────────────────────────── */

function renderResults(data) {
  document.getElementById('companyHeader').innerHTML = renderCompanyHeader(data);
  document.getElementById('scoreSection').innerHTML  = renderScoreSection(data);

  // Métricas + Price Target debajo
  const metricsHtml = renderMetricsTable(data.metrics_detail);
  const priceTargetHtml = data.price_target ? renderPriceTarget(data.price_target) : '';
  document.getElementById('tab-quantitative').innerHTML = metricsHtml + priceTargetHtml;

  document.getElementById('tab-moat').innerHTML         = renderMoat(data);
  document.getElementById('tab-management').innerHTML   = renderManagement(data);
  document.getElementById('countryRow').innerHTML       = renderCountryRow(data.country_risk);
}

/* ── Price Target ─────────────────────────────────────────────── */

function renderPriceTarget(pt) {
  if (!pt.available) {
    return `
      <div class="price-target-wrap">
        <div class="qual-section-title">🎯 Precio Objetivo</div>
        <div class="qual-card">
          <div class="qual-label">No disponible</div>
          <div class="qual-comment">${pt.reason || 'Datos insuficientes'}</div>
        </div>
      </div>
    `;
  }

  const upsideColor = pt.upside_blended >= 0 ? 'var(--green)' : 'var(--red)';
  const confidenceColor = {
    'Alta': 'var(--green)',
    'Media': 'var(--amber)',
    'Baja': 'var(--text-dim)'
  }[pt.confidence] || 'var(--text-dim)';

  // Métodos de valoración
  const methodsHtml = pt.methods.map(m => `
    <div class="qual-card">
      <div>
        <div class="qual-label">${m.name}</div>
        <div class="qual-raw">${m.value_fmt}</div>
        <div class="qual-comment">${m.note}</div>
      </div>
      <div class="qual-score-wrap">
        <div class="qual-score">${m.available ? m.upside + '%' : 'N/D'}</div>
        <div class="qual-max">upside</div>
      </div>
    </div>
  `).join('');

  // Consenso analistas
  const ad = pt.analyst_data;
  const analystHtml = ad.has_data ? `
    <div class="qual-card" style="border-color:var(--amber-dim)">
      <div>
        <div class="qual-label">📊 Consenso Analistas (${ad.n_analysts} analistas)</div>
        <div class="qual-raw">Objetivo: $${ad.mean_price?.toFixed(2) || 'N/D'}</div>
        <div class="qual-comment">
          Recomendación: ${ad.recommendation || 'N/D'} ·
          Rango: $${ad.low_price?.toFixed(2) || '?'} - $${ad.high_price?.toFixed(2) || '?'}
        </div>
      </div>
      <div class="qual-score-wrap">
        <div class="qual-score" style="color:var(--amber)">${ad.weight_pct}%</div>
        <div class="qual-max">peso</div>
      </div>
    </div>
  ` : `
    <div class="qual-card">
      <div class="qual-label">📊 Consenso Analistas</div>
      <div class="qual-comment">No hay datos de analistas disponibles para este ticker</div>
    </div>
  `;

  return `
    <div class="price-target-wrap" style="margin-top:1.5rem">
      <div class="qual-section-title">🎯 Precio Objetivo</div>

      <div class="qual-total-row" style="margin-bottom:1rem">
        <span class="qual-total-label">
          Precio Actual: <strong style="color:var(--text)">$${pt.current_price.toFixed(2)}</strong>
        </span>
        <span class="qual-total-label">
          Nuestro Objetivo: <strong style="color:var(--amber)">$${pt.our_target.toFixed(2)}</strong>
          <span style="color:${upsideColor};margin-left:0.5rem">(${pt.upside_our > 0 ? '+' : ''}${pt.upside_our}%)</span>
        </span>
        <span class="qual-total-score" style="font-size:1.2rem">
          Objetivo Final: $${pt.blended_target.toFixed(2)}
          <span style="color:${upsideColor};font-size:0.9rem;margin-left:0.5rem">
            (${pt.upside_blended > 0 ? '+' : ''}${pt.upside_blended}%)
          </span>
        </span>
      </div>

      <div style="display:flex;align-items:center;gap:1rem;margin-bottom:1rem">
        <span class="country-label">Confianza:</span>
        <span style="color:${confidenceColor};font-weight:600">${pt.confidence}</span>
        <span class="country-label">Métodos usados: ${pt.n_methods_used}/3</span>
      </div>

      <div class="qual-grid">
        ${methodsHtml}
        ${analystHtml}
      </div>
    </div>
  `;
}
/* ── Price Target ─────────────────────────────────────────────── */

function renderPriceTarget(pt) {
  if (!pt || !pt.available) {
    return `
      <div class="price-target-wrap">
        <div class="qual-section-title">🎯 Precio Objetivo</div>
        <div class="qual-card">
          <div class="qual-label">No disponible</div>
          <div class="qual-comment">${pt?.reason || 'Datos insuficientes para calcular precio objetivo'}</div>
        </div>
      </div>
    `;
  }

  const upsideColor = pt.upside_blended >= 0 ? 'var(--green)' : 'var(--red)';
  const ourUpsideColor = pt.upside_our >= 0 ? 'var(--green)' : 'var(--red)';
  const confidenceColor = {
    'Alta': 'var(--green)',
    'Media': 'var(--amber)',
    'Baja': 'var(--text-dim)'
  }[pt.confidence] || 'var(--text-dim)';

  // Métodos de valoración
  const methodsHtml = pt.methods ? pt.methods.map(m => {
    const upsideColor = m.upside >= 0 ? 'var(--green)' : 'var(--red)';
    return `
      <div class="qual-card">
        <div>
          <div class="qual-label">${m.name}</div>
          <div class="qual-raw">${m.value_fmt || 'N/D'}</div>
          <div class="qual-comment">${m.note || ''}</div>
        </div>
        <div class="qual-score-wrap">
          <div class="qual-score" style="color:${m.available ? upsideColor : 'var(--text-dim)'}">
            ${m.available ? (m.upside > 0 ? '+' : '') + m.upside + '%' : 'N/D'}
          </div>
          <div class="qual-max">upside</div>
        </div>
      </div>
    `;
  }).join('') : '';

  // Consenso analistas
  const ad = pt.analyst_data || {};
  const analystHtml = ad.has_data ? `
    <div class="qual-card" style="border-color:var(--amber-dim)">
      <div>
        <div class="qual-label">📊 Consenso Analistas</div>
        <div class="qual-raw">
          ${ad.n_analysts || 0} analistas · Objetivo: $${ad.mean_price?.toFixed(2) || 'N/D'}
        </div>
        <div class="qual-comment">
          Recomendación: ${ad.recommendation || 'N/D'}<br>
          Rango: $${ad.low_price?.toFixed(2) || '?'} - $${ad.high_price?.toFixed(2) || '?'}
        </div>
      </div>
      <div class="qual-score-wrap">
        <div class="qual-score" style="color:var(--amber)">${ad.weight_pct || 0}%</div>
        <div class="qual-max">peso</div>
      </div>
    </div>
  ` : `
    <div class="qual-card">
      <div>
        <div class="qual-label">📊 Consenso Analistas</div>
        <div class="qual-comment">No hay datos de analistas disponibles</div>
      </div>
    </div>
  `;

  return `
    <div class="price-target-wrap">
      <div class="qual-section-title">🎯 Precio Objetivo</div>

      <div class="price-target-summary">
        <div class="price-row">
          <span class="price-label">Precio Actual:</span>
          <span class="price-value">$${pt.current_price?.toFixed(2) || 'N/D'}</span>
        </div>

        <div class="price-row">
          <span class="price-label">Nuestro Objetivo:</span>
          <span class="price-value" style="color:var(--amber)">
            $${pt.our_target?.toFixed(2) || 'N/D'}
            <span style="color:${ourUpsideColor};font-size:0.85rem;margin-left:0.75rem">
              (${pt.upside_our > 0 ? '+' : ''}${pt.upside_our || 0}%)
            </span>
          </span>
        </div>

        <div class="price-row" style="border-top:1px solid var(--border-dim);padding-top:0.75rem;margin-top:0.5rem">
          <span class="price-label">🎯 Objetivo Final:</span>
          <span class="price-value" style="color:var(--amber);font-size:1.4rem">
            $${pt.blended_target?.toFixed(2) || 'N/D'}
            <span style="color:${upsideColor};font-size:1rem;margin-left:0.75rem">
              (${pt.upside_blended > 0 ? '+' : ''}${pt.upside_blended || 0}%)
            </span>
          </span>
        </div>
      </div>

      <div style="display:flex;align-items:center;gap:1.5rem;margin:1rem 0">
        <span>
          <span class="country-label">Confianza:</span>
          <span style="color:${confidenceColor};font-weight:600;margin-left:0.5rem">${pt.confidence || 'N/D'}</span>
        </span>
        <span>
          <span class="country-label">Métodos:</span>
          <span style="color:var(--text);margin-left:0.5rem">${pt.n_methods_used || 0}/3</span>
        </span>
      </div>

      <div class="qual-grid">
        ${methodsHtml}
        ${analystHtml}
      </div>
    </div>
  `;
}