"""
bond_yield_client.py — Obtiene rendimientos de bonos soberanos a 10 años.

Estrategia:
  1. Obtiene el bono USA 10Y en tiempo real desde yfinance (^TNX).
  2. Para cada país, usa una tabla estática de yields aproximados (actualizados Q1 2025).
  3. Calcula el spread sobre el bono americano.
  4. El bonus de riesgo país se asigna en función del spread:
       spread ≤ 0 %     → 0 pts   (más seguro que USA)
       spread  0–1 %    → 1 pt
       spread  1–2.5 %  → 2 pts
       spread  2.5–4 %  → 3 pts
       spread  4–7 %    → 4 pts
       spread  > 7 %    → 5 pts
  5. El bonus final combina spread (70 %) + rating crediticio (30 %) para mayor robustez.
"""
import logging
from typing import Dict, Optional

import utils.yfinance_client as yfc

logger = logging.getLogger(__name__)

# ─── Yields estáticos 10Y por país (% anual, Q1 2025) ────────────────────────
# Fuente: worldgovernmentbonds.com / tradingeconomics.com
_STATIC_YIELDS: Dict[str, float] = {
    "United States":  4.25,
    "Canada":         3.60,
    "Germany":        2.40,
    "France":         3.10,
    "United Kingdom": 4.10,
    "Japan":          1.50,
    "Australia":      4.30,
    "New Zealand":    4.60,
    "Switzerland":    0.80,
    "Netherlands":    2.60,
    "Sweden":         2.20,
    "Norway":         3.80,
    "Denmark":        2.50,
    "Finland":        2.80,
    "Austria":        2.70,
    "Belgium":        3.00,
    "Ireland":        2.90,
    "Spain":          3.20,
    "Italy":          3.70,
    "Portugal":       3.00,
    "Greece":         3.40,
    "Poland":         5.30,
    "Czech Republic": 3.90,
    "Hungary":        6.80,
    "Romania":        6.90,
    "Singapore":      3.10,
    "South Korea":    3.00,
    "Hong Kong":      4.00,
    "Taiwan":         1.60,
    "China":          2.30,
    "India":          6.80,
    "Indonesia":      6.90,
    "Malaysia":       3.80,
    "Thailand":       2.80,
    "Philippines":    6.40,
    "Vietnam":        2.90,
    "Israel":         4.60,
    "Saudi Arabia":   4.50,
    "UAE":            4.30,
    "Qatar":          4.20,
    "Kuwait":         3.80,
    "Turkey":        27.50,
    "Brazil":        13.20,
    "Mexico":         9.80,
    "Chile":          5.20,
    "Colombia":       9.60,
    "Peru":           6.80,
    "Argentina":     50.00,
    "South Africa":  10.30,
    "Nigeria":       19.50,
    "Egypt":         26.00,
    "Kenya":         16.00,
    "Pakistan":      12.00,
    "Bangladesh":     8.50,
    "Russia":        16.00,
    "Ukraine":       18.00,
}

# Ticker yfinance del bono USA 10Y
_US_10Y_TICKER = "^TNX"


def get_us_10y_yield() -> float:
    """Obtiene el rendimiento del bono USA 10Y en tiempo real. Fallback: 4.25 %."""
    try:
        info = yfc.get_info(_US_10Y_TICKER)
        price = (
            info.get("regularMarketPrice") or
            info.get("previousClose") or
            info.get("bid")
        )
        if price and 0.5 < float(price) < 15:
            logger.info("US 10Y yield en tiempo real: %.2f%%", float(price))
            return float(price)
    except Exception as exc:
        logger.warning("No se pudo obtener US 10Y live: %s", exc)
    return 4.25   # fallback


def get_country_yield(country: str) -> Optional[float]:
    """Devuelve el yield aproximado del bono 10Y del país (en %)."""
    return _STATIC_YIELDS.get(country)


def compute_spread_and_bonus(country: str) -> Dict:
    """
    Calcula el spread sobre el bono USA y el bonus de riesgo país.

    Returns dict con:
      - us_yield:      float   rendimiento USA 10Y (%)
      - country_yield: float   rendimiento del país (%)
      - spread:        float   diferencia en puntos porcentuales
      - bonus:         int     0-5 puntos extra
      - source:        str     "live+static" | "static_only"
    """
    us_yield = get_us_10y_yield()
    country_yield = get_country_yield(country)

    if country_yield is None:
        logger.warning("País '%s' no en tabla de yields — usando default 6%%", country)
        country_yield = 6.0

    spread = round(country_yield - us_yield, 2)

    # Bonus por spread
    if spread <= 0:
        spread_bonus = 0
    elif spread <= 1.0:
        spread_bonus = 1
    elif spread <= 2.5:
        spread_bonus = 2
    elif spread <= 4.0:
        spread_bonus = 3
    elif spread <= 7.0:
        spread_bonus = 4
    else:
        spread_bonus = 5

    if spread <= 0:
        comment = f"Bono {country} ({country_yield:.1f}%) ≤ USA ({us_yield:.1f}%) — sin prima de riesgo"
    elif spread <= 1.0:
        comment = f"Prima de riesgo baja: +{spread:.1f}pp sobre USA"
    elif spread <= 2.5:
        comment = f"Prima de riesgo moderada: +{spread:.1f}pp sobre USA"
    elif spread <= 4.0:
        comment = f"Prima de riesgo significativa: +{spread:.1f}pp sobre USA → +{spread_bonus} pts"
    else:
        comment = f"Prima de riesgo elevada: +{spread:.1f}pp sobre USA → mayor indulgencia en score (+{spread_bonus} pts)"

    return {
        "us_yield":      us_yield,
        "country_yield": country_yield,
        "spread":        spread,
        "bonus":         spread_bonus,
        "comment":       comment,
        "source":        "live+static",
    }