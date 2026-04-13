"""
strategy_classifier.py — Clasifica el resultado en Growth, Value o Deep Value.

Lógica:
  - Calcula sub-scores normalizados (0-100) por categoría: value, growth, profitability, health.
  - Aplica reglas de decisión sobre esos sub-scores.

Reglas:
  Deep Value:  sub_value >= 65  Y  sub_growth <= 40
  Value:       sub_value >= 55  (sin filtro growth)
  Growth:      sub_growth >= 60 Y sub_value < 55
  Blend:       resto de casos
"""
import logging
from typing import Dict, Tuple

from config import (
    DEEP_VALUE_VALUE_THRESHOLD, DEEP_VALUE_GROWTH_THRESHOLD,
    VALUE_VALUE_THRESHOLD, GROWTH_GROWTH_THRESHOLD,
)

logger = logging.getLogger(__name__)

STRATEGY_META = {
    "Deep Value": {
        "color": "#F59E0B",   # ámbar
        "icon":  "💎",
        "description": (
            "La empresa cotiza con un descuento significativo respecto a su sector. "
            "Baja valoración y crecimiento moderado. Potencial de revalorización a largo plazo."
        ),
    },
    "Value": {
        "color": "#10B981",   # verde
        "icon":  "📊",
        "description": (
            "Empresa bien valorada con sólidos fundamentales. "
            "Equilibrio entre precio atractivo y salud financiera."
        ),
    },
    "Growth": {
        "color": "#6366F1",   # índigo
        "icon":  "🚀",
        "description": (
            "Empresa con alto crecimiento de ingresos y beneficios. "
            "La valoración es más exigente, pero justificada por la expansión del negocio."
        ),
    },
    "Blend": {
        "color": "#64748B",   # slate
        "icon":  "⚖️",
        "description": (
            "Empresa con características mixtas. No encaja claramente en una única categoría. "
            "Analiza las métricas individuales para formar tu propia tesis de inversión."
        ),
    },
}


def classify(category_scores: Dict[str, float]) -> Tuple[str, dict]:
    """
    Clasifica la empresa en una estrategia de inversión.

    Args:
        category_scores: dict con claves 'value', 'growth', 'profitability', 'health'
                         cada una normalizada a 0-100.

    Returns:
        (strategy_name, strategy_meta_dict)
    """
    sv = category_scores.get("value", 50)
    sg = category_scores.get("growth", 50)

    logger.debug("Clasificando: value=%.1f, growth=%.1f", sv, sg)

    if sv >= DEEP_VALUE_VALUE_THRESHOLD and sg <= DEEP_VALUE_GROWTH_THRESHOLD:
        strategy = "Deep Value"
    elif sv >= VALUE_VALUE_THRESHOLD:
        strategy = "Value"
    elif sg >= GROWTH_GROWTH_THRESHOLD and sv < VALUE_VALUE_THRESHOLD:
        strategy = "Growth"
    else:
        strategy = "Blend"

    return strategy, STRATEGY_META[strategy]


def compute_category_scores(metrics_detail: list) -> Dict[str, float]:
    """
    Calcula el sub-score por categoría normalizado a 0-100.

    Args:
        metrics_detail: lista de dicts con {category, score (0-5), weight}

    Returns:
        dict {category: normalized_score_0_100}
    """
    totals: Dict[str, Dict] = {}

    for m in metrics_detail:
        cat    = m.get("category", "other")
        score  = m.get("score", 0)
        weight = m.get("weight", 1)

        if cat not in totals:
            totals[cat] = {"earned": 0.0, "max": 0.0}
        totals[cat]["earned"] += score * weight
        totals[cat]["max"]    += 5.0 * weight

    result = {}
    for cat, vals in totals.items():
        if vals["max"] > 0:
            result[cat] = round(vals["earned"] / vals["max"] * 100, 1)
        else:
            result[cat] = 0.0

    return result
