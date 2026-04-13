# 📊 Stock Analyzer

Analizador fundamental de acciones con puntuación objetiva sobre 100, comparación dinámica contra ETFs sectoriales y factor de riesgo país basado en spreads de bonos soberanos.

---

## Características

- **Puntuación 0–100** sobre 11 métricas cuantitativas + análisis cualitativo (moat y equipo directivo)
- **Benchmark granular**: compara por industria (ej. `Marine Shipping → SEA`) antes que por sector genérico (ej. `Industrials → XLI`)
- **Riesgo país**: combina spread del bono soberano 10Y (70 %) + rating S&P (30 %)
- **Detección de ETFs**: avisa si introduces un ETF en lugar de una acción
- **Soporte de tickers complejos**: `BRK.B → BRK-B → BRKB` automáticamente
- **Caché en disco**: cada ticker se consulta a Yahoo Finance una vez al día
- **Datos 100 % gratuitos**: yfinance sin API key

---

## Estructura

```
stock-analyzer/
├── backend/
│   ├── app.py                  # Flask API (POST /api/analyze)
│   ├── config.py               # Parámetros globales
│   ├── agents/
│   │   ├── quantitative_agent.py   # 80 pts: métricas fundamentales
│   │   ├── qualitative_agent.py    # 20 pts: moat + management
│   │   └── scoring_engine.py       # Orquestador principal
│   ├── utils/
│   │   ├── yfinance_client.py      # Wrapper con caché y reintentos
│   │   ├── ticker_resolver.py      # Variantes + detección ETF/acción
│   │   ├── etf_comparator.py       # Benchmark industria > sector > default
│   │   ├── scoring_functions.py    # Función lineal de puntuación
│   │   ├── bond_yield_client.py    # Yields soberanos 10Y
│   │   └── strategy_classifier.py  # Growth / Value / Deep Value
│   └── data/
│       ├── sector_etf_map.json     # Mapa industria → ETF (2 niveles)
│       ├── metric_weights.json     # Pesos + benchmarks estáticos
│       └── country_risk.json       # Ratings crediticios por país
├── frontend/
│   ├── index.html
│   ├── css/styles.css
│   └── js/
│       ├── main.js             # Fetch, loader, tabs
│       └── renderer.js         # Renderizado de resultados
├── requirements.txt
├── start.bat                   # Arranque Windows (doble clic)
└── .env.example
```

---

## Instalación

### 1. Clonar / descargar el proyecto

```bash
cd C:\ruta\donde\quieras
# (coloca aquí la carpeta stock-analyzer)
```

### 2. Crear el entorno virtual

```powershell
cd stock-analyzer
python -m venv venv
```

### 3. Activar el entorno

```powershell
# PowerShell
venv\Scripts\Activate.ps1

# CMD
venv\Scripts\activate.bat
```

Si PowerShell da error de permisos:
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

### 4. Instalar dependencias

```powershell
pip install --upgrade pip
pip install -r requirements.txt
```

### 5. Arrancar

```powershell
cd backend
python app.py
```

O simplemente **doble clic en `start.bat`** desde el explorador de Windows.

Abre el navegador en → **http://localhost:5000**

---

## Uso

Introduce un ticker en la barra de búsqueda y pulsa **Analizar** o **Enter**.

**Ejemplos válidos:**
| Ticker | Empresa |
|--------|---------|
| `AAPL` | Apple |
| `GSL` | Global Ship Lease |
| `BRK.B` | Berkshire Hathaway B |
| `BBAS3.SA` | Banco do Brasil |
| `7203.T` | Toyota (Japón) |
| `VOD.L` | Vodafone (Londres) |

---

## Sistema de puntuación

| Componente | Puntos | Descripción |
|---|---|---|
| Cuantitativo | 0–80 | 11 métricas vs ETF de industria/sector |
| Cualitativo | 0–20 | Moat (10) + Equipo directivo (10) |
| Riesgo país | 0–5 | Bonus por operar en mercados emergentes |
| **Total** | **0–100** | |

### Métricas cuantitativas

**Valoración** — PER, EV/EBITDA, P/Book, P/Sales  
**Rentabilidad** — ROE, Margen Neto  
**Crecimiento** — Crecimiento de Ingresos YoY, Crecimiento BPA  
**Salud Financiera** — D/E, Current Ratio, Deuda Neta/EBITDA

### Jerarquía de benchmark

```
Marine Shipping → SEA  ✅  (nivel industria, más preciso)
Industrials     → XLI  ⚠️  (nivel sector, fallback)
Sin sector      → SPY  ℹ️  (mercado general, último recurso)
```

### Estrategias de inversión

| Estrategia | Criterio |
|---|---|
| 💎 Deep Value | Score valoración ≥ 65 % y crecimiento ≤ 40 % |
| 📊 Value | Score valoración ≥ 55 % |
| 🚀 Growth | Score crecimiento ≥ 60 % |
| ⚖️ Blend | Resto de casos |

---

## Caché y rate limiting

Los datos de Yahoo Finance se guardan en `backend/.cache/` durante **24 horas** por defecto.  
Si recibes errores 429, espera unos minutos — el sistema reintenta automáticamente hasta 3 veces con backoff exponencial.

Para ajustar el TTL de caché edita `.env`:
```
CACHE_TTL=86400   # 24 horas (recomendado para desarrollo)
CACHE_TTL=3600    # 1 hora
```

---

## Aviso legal

Este proyecto es únicamente con fines educativos. No constituye asesoramiento financiero ni recomendación de inversión. Los datos provienen de Yahoo Finance vía yfinance y pueden contener inexactitudes.