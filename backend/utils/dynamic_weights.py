"""
dynamic_weights.py — Clasificación preliminar y ajuste dinámico de pesos.

La clasificación PRELIMINAR se basa únicamente en:
  - PER relativo al benchmark
  - Crecimiento de ingresos y EPS

Esto permite ajustar los pesos ANTES de puntuar todas las métricas,
evitando que empresas growth sean penalizadas por PER alto.
"""

import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)


# ─── Clasificación preliminar ─────────────────────────────────────────────────

def classify_preliminary(
        company_per: Optional[float] = None,
        benchmark_per: Optional[float] = None,
        rev_growth: Optional[float] = None,
        eps_growth: Optional[float] = None
) -> str:
    """
    Clasifica la empresa en una estrategia preliminar basada en datos básicos.

    Retorna uno de: "growth", "value", "deep_value", "blend"

    Reglas:
      - Deep Value: PER < 8 o PER relativo < 0.5 (muy infravalorado)
      - Value: PER < 15 o PER relativo < 0.8
      - Growth: crecimiento ingresos > 15% O crecimiento EPS > 15%
      - Blend: caso por defecto
    """
    # Calcular PER relativo si tenemos ambos valores
    per_ratio = None
    if company_per is not None and benchmark_per is not None and benchmark_per > 0:
        per_ratio = company_per / benchmark_per

    # Detección de crecimiento
    is_high_growth = False
    if rev_growth is not None and rev_growth > 0.15:
        is_high_growth = True
    if eps_growth is not None and eps_growth > 0.15:
        is_high_growth = True

    # Deep Value: PER muy bajo
    if company_per is not None and company_per < 8:
        logger.debug("Clasificación preliminar: deep_value (PER < 8)")
        return "deep_value"

    if per_ratio is not None and per_ratio < 0.5:
        logger.debug("Clasificación preliminar: deep_value (PER relativo < 0.5)")
        return "deep_value"

    # Value: PER bajo o razonable
    if company_per is not None and company_per < 15:
        if is_high_growth:
            logger.debug("Clasificación preliminar: blend (PER bajo + crecimiento)")
            return "blend"
        logger.debug("Clasificación preliminar: value (PER < 15)")
        return "value"

    if per_ratio is not None and per_ratio < 0.8:
        if is_high_growth:
            logger.debug("Clasificación preliminar: blend (PER relativo bajo + crecimiento)")
            return "blend"
        logger.debug("Clasificación preliminar: value (PER relativo < 0.8)")
        return "value"

    # Growth: alto crecimiento
    if is_high_growth:
        logger.debug("Clasificación preliminar: growth (alto crecimiento)")
        return "growth"

    # Default: blend
    logger.debug("Clasificación preliminar: blend (default)")
    return "blend"


# ─── Ajuste de pesos por estrategia ───────────────────────────────────────────

def get_adjusted_weights(
        base_weights: Dict[str, float],
        categories: Dict[str, str],
        strategy: str
) -> Dict[str, float]:
    """
    Ajusta los pesos de las métricas según la estrategia detectada.

    Estrategias y sus ajustes:
      - growth: +30% a métricas de crecimiento, -20% a valoración
      - value: +25% a valoración (PER, PB, PS), -10% a crecimiento
      - deep_value: +40% a valoración, +20% a salud financiera
      - blend: sin ajustes
    """
    adjusted = base_weights.copy()

    if strategy == "growth":
        for key, category in categories.items():
            if category == "Crecimiento":
                adjusted[key] = round(base_weights[key] * 1.3, 2)
            elif category == "Valoración":
                adjusted[key] = round(base_weights[key] * 0.8, 2)
        logger.info("Pesos ajustados para estrategia GROWTH")

    elif strategy == "value":
        for key, category in categories.items():
            if category == "Valoración":
                adjusted[key] = round(base_weights[key] * 1.25, 2)
            elif category == "Crecimiento":
                adjusted[key] = round(base_weights[key] * 0.9, 2)
        logger.info("Pesos ajustados para estrategia VALUE")

    elif strategy == "deep_value":
        for key, category in categories.items():
            if category == "Valoración":
                adjusted[key] = round(base_weights[key] * 1.4, 2)
            elif category == "Salud Financiera":
                adjusted[key] = round(base_weights[key] * 1.2, 2)
        logger.info("Pesos ajustados para estrategia DEEP VALUE")

    else:  # blend
        logger.info("Pesos sin ajustar (estrategia BLEND)")

    # Normalizar para que la suma no exceda el total original
    total_original = sum(base_weights.values())
    total_adjusted = sum(adjusted.values())

    if total_adjusted != total_original and total_adjusted > 0:
        scale_factor = total_original / total_adjusted
        for key in adjusted:
            adjusted[key] = round(adjusted[key] * scale_factor, 2)

    return adjusted
