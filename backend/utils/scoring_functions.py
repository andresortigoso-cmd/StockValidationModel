"""
scoring_functions.py — Funciones de puntuación dinámica y relativa al sector.

Lógica principal:
  - Se calcula la desviación porcentual de la empresa respecto al benchmark.
  - Para métricas "lower_better" (PER, D/E...):
      desviación = (empresa - benchmark) / |benchmark|
      score = clip(2.5 - deviation * 6.25, 0, 5)
      → empresa 40% por debajo del benchmark → score = 5
      → empresa a la par                     → score = 2.5
      → empresa 40% por encima               → score = 0
  - Para métricas "higher_better" (ROE, margen, crecimiento...):
      desviación = (empresa - benchmark) / |benchmark|
      score = clip(2.5 + deviation * 6.25, 0, 5)
      → empresa 40% por encima del benchmark → score = 5
      → empresa a la par                     → score = 2.5
      → empresa 40% por debajo               → score = 0
  - Pendiente: 2.5 / 0.40 = 6.25
"""
import math
import logging
from typing import Optional, Tuple

logger = logging.getLogger(__name__)

# Pendiente de la función lineal: 2.5 puntos en 40% de desviación
_SLOPE = 6.25   # = 2.5 / 0.40


def _safe(value) -> Optional[float]:
    """Convierte a float o devuelve None si es inválido."""
    try:
        v = float(value)
        return None if (math.isnan(v) or math.isinf(v)) else v
    except (TypeError, ValueError):
        return None


def score_metric(
    company_value: float,
    benchmark_value: float,
    direction: str,          # "lower_better" | "higher_better"
) -> Tuple[float, float]:
    """
    Calcula la puntuación (0–5) de una métrica respecto al benchmark.

    Returns:
        (score 0-5, deviation_pct como fracción)
    """
    cv = _safe(company_value)
    bv = _safe(benchmark_value)

    if cv is None or bv is None or bv == 0:
        # Sin datos → puntuación neutra 2.5
        return 2.5, 0.0

    deviation = (cv - bv) / abs(bv)

    if direction == "lower_better":
        raw = 2.5 - deviation * _SLOPE
    elif direction == "higher_better":
        raw = 2.5 + deviation * _SLOPE
    else:
        raise ValueError(f"direction desconocido: {direction}")

    score = max(0.0, min(5.0, raw))
    return round(score, 2), round(deviation, 4)


def score_to_weighted(score: float, weight: float) -> float:
    """Convierte puntuación 0-5 a puntos ponderados (máx = weight * 5)."""
    return round(score * weight, 2)


def deviation_to_comment(
    deviation: float,
    direction: str,
    metric_label: str,
) -> str:
    """Genera un comentario interpretativo basado en la desviación."""
    pct = abs(deviation) * 100
    pct_str = f"{pct:.1f}%"

    if direction == "lower_better":
        if deviation <= -0.30:
            return f"Muy infravalorada vs sector (–{pct_str})"
        elif deviation <= -0.10:
            return f"Infravalorada vs sector (–{pct_str})"
        elif deviation <= 0.10:
            return f"En línea con el sector"
        elif deviation <= 0.30:
            return f"Sobrevalorada vs sector (+{pct_str})"
        else:
            return f"Muy sobrevalorada vs sector (+{pct_str})"

    else:  # higher_better
        if deviation >= 0.30:
            return f"Muy superior al sector (+{pct_str})"
        elif deviation >= 0.10:
            return f"Superior al sector (+{pct_str})"
        elif deviation >= -0.10:
            return f"En línea con el sector"
        elif deviation >= -0.30:
            return f"Por debajo del sector (–{pct_str})"
        else:
            return f"Muy por debajo del sector (–{pct_str})"


def format_metric_value(value: Optional[float], metric_key: str) -> str:
    """Formatea el valor de una métrica para su visualización."""
    if value is None:
        return "N/D"

    percentage_metrics = {"roe", "net_margin", "revenue_growth", "eps_growth"}
    ratio_metrics      = {"per", "ev_ebitda", "pb", "ps", "de_ratio", "current_ratio", "debt_ebitda"}

    if metric_key in percentage_metrics:
        return f"{value * 100:.1f}%"
    elif metric_key in ratio_metrics:
        return f"{value:.2f}x"
    else:
        return f"{value:.2f}"
