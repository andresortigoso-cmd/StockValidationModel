"""
config.py — Configuración global del proyecto Stock Analyzer.
"""
import os

# ─── Flask ────────────────────────────────────────────────────────────────────
DEBUG = os.getenv("FLASK_DEBUG", "true").lower() == "true"
PORT  = int(os.getenv("PORT", 5000))
HOST  = os.getenv("HOST", "0.0.0.0")

# ─── Caché yfinance ───────────────────────────────────────────────────────────
CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL", 3600))   # 1 hora

# ─── Scoring ──────────────────────────────────────────────────────────────────
# Umbral de desviación respecto al ETF para 5/5 y 0/5
EXCELLENT_THRESHOLD = 0.40   # ±40 % respecto a la media del ETF
POOR_THRESHOLD      = 0.40   # simétrico

MAX_QUANT_SCORE  = 80
MAX_QUAL_SCORE   = 20
MAX_TOTAL_SCORE  = 100
MAX_COUNTRY_BONUS = 5        # puntos extra máximos por riesgo país

# ─── Agente Cualitativo ───────────────────────────────────────────────────────
MOAT_MAX_POINTS        = 10
MANAGEMENT_MAX_POINTS  = 10

# Moat sub-pesos (suman 10)
MOAT_ROE_WEIGHT         = 3.5
MOAT_MARGIN_WEIGHT      = 3.5
MOAT_INTANGIBLES_WEIGHT = 3.0

# Management sub-pesos (suman 10)
MGMT_TENURE_WEIGHT  = 3.5
MGMT_PERF_WEIGHT    = 3.5
MGMT_INSIDER_WEIGHT = 3.0

# Thresholds management
INSIDER_HIGH_PCT  = 0.15   # >15 % → 5/5 en insider ownership
INSIDER_MED_PCT   = 0.05   # >5 %  → 2.5/5
CEO_TENURE_GREAT  = 7      # >7 años → 5/5
CEO_TENURE_OK     = 3      # >3 años → 2.5/5

# ─── Clasificador de Estrategia ───────────────────────────────────────────────
# Umbrales sobre sub-puntuaciones normalizadas (0–100)
DEEP_VALUE_VALUE_THRESHOLD  = 65   # sub-score "value" ≥ 65 %
DEEP_VALUE_GROWTH_THRESHOLD = 40   # sub-score "growth" ≤ 40 %

VALUE_VALUE_THRESHOLD       = 55
GROWTH_GROWTH_THRESHOLD     = 60
# ─── MOAT Detallado (nuevos pesos) ────────────────────────────────────────────
# Pesos que suman 10 puntos totales para MOAT
MOAT_ROE_WEIGHT = 2.5
MOAT_MARGIN_WEIGHT = 2.0
MOAT_GROSS_MARGIN_WEIGHT = 1.5
MOAT_INTANGIBLES_WEIGHT = 2.0
MOAT_CONSISTENCY_WEIGHT = 2.0

# Nombres alternativos que también busca el código (por retrocompatibilidad)
MOAT_MARGIN_STABILITY_WEIGHT = MOAT_MARGIN_WEIGHT
MOAT_ROE_DURABILITY_WEIGHT = MOAT_ROE_WEIGHT
MOAT_DEBT_DISCIPLINE_WEIGHT = 0.15
MOAT_CASHFLOW_PREDICTABILITY_WEIGHT = 0.20

# ─── Thresholds para MOAT detallado ───────────────────────────────────────────
MOAT_ROE_GREAT = 0.20        # ROE > 20% → excelente
MOAT_ROE_GOOD = 0.15         # ROE > 15% → bueno
MOAT_MARGIN_GREAT = 0.20     # Margen > 20% → excelente
MOAT_MARGIN_GOOD = 0.10      # Margen > 10% → bueno
MOAT_DEBT_SAFE = 0.5         # Deuda/Patrimonio < 0.5 → seguro
MOAT_DEBT_MODERATE = 1.0     # Deuda/Patrimonio < 1.0 → moderado

# ─── Price Target ─────────────────────────────────────────────────────────────
# Pesos para el cálculo del precio objetivo
ANALYST_WEIGHT_MAX = 0.30          # Peso máximo para precio objetivo de analistas
DCF_WEIGHT_MAX = 0.25              # Peso máximo para DCF
MULTIPLE_WEIGHT_MAX = 0.25         # Peso máximo para valoración por múltiplos
GRAHAM_WEIGHT_MAX = 0.20           # Peso máximo para fórmula de Graham

# Thresholds para price target
PRICE_TARGET_VARIANCE_MAX = 0.30   # Varianza máxima aceptable entre métodos (30%)
PRICE_TARGET_DISCOUNT_RATE = 0.10  # Tasa de descuento para DCF (10%)
PRICE_TARGET_GROWTH_TERMINAL = 0.03 # Crecimiento terminal para DCF (3%)

# ─── Price Target Configuration ───────────────────────────────────────────────
ANALYST_WEIGHT_MAX = 0.30
DCF_WEIGHT_MAX = 0.25
MULTIPLE_WEIGHT_MAX = 0.25
GRAHAM_WEIGHT_MAX = 0.20
PRICE_TARGET_VARIANCE_MAX = 0.30
PRICE_TARGET_DISCOUNT_RATE = 0.10
PRICE_TARGET_GROWTH_TERMINAL = 0.03
PRICE_TARGET_PE_MIN = 8.0
PRICE_TARGET_PE_MAX = 30.0
PRICE_TARGET_MARGIN_SAFETY = 0.20  # 20% de margen de seguridad

# ─── Price Target - Consenso de Analistas ─────────────────────────────────────
ANALYST_WEIGHT_MAX = 0.70              # Peso máximo del consenso (70%)
ANALYST_COUNT_FULL_WEIGHT = 30         # Número de analistas para peso completo
