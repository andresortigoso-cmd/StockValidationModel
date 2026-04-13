"""
price_target.py — Sistema avanzado de valoración multi-modelo.

Modelos implementados:
  1. Valoración por Múltiplos Ajustados (para cíclicas y growth)
  2. Valoración basada en Score (basada en puntuación fundamental)
  3. Consenso de Analistas (con ajuste de sesgo)

El sistema elige dinámicamente los pesos según las características de la empresa.
"""
import logging
import math
from typing import Dict, Optional

import utils.yfinance_client as yfc
from config import ANALYST_WEIGHT_MAX, ANALYST_COUNT_FULL_WEIGHT

logger = logging.getLogger(__name__)


def _safe(val) -> Optional[float]:
    try:
        v = float(val)
        return None if (math.isnan(v) or math.isinf(v)) else v
    except (TypeError, ValueError):
        return None


# ─── Análisis de características de la empresa ─────────────────────────────────

def analyze_company_characteristics(info: dict, financials: dict) -> dict:
    """
    Extrae características clave para elegir el modelo de valoración adecuado.
    """
    characteristics = {
        "is_cyclical": False,
        "fcf_stability": 0.0,
        "has_fcf": False,
        "business_model": "average",
        "sector": info.get("sector", ""),
        "industry": info.get("industry", ""),
    }

    # Detectar ciclicidad
    sector = info.get("sector", "")
    industry = info.get("industry", "")
    cyclical_sectors = ["Energy", "Basic Materials", "Industrials", "Consumer Cyclical"]
    cyclical_industries = ["Shipping", "Marine", "Airlines", "Steel", "Oil", "Gas", "Mining"]

    if any(s in sector for s in cyclical_sectors) or any(i in industry for i in cyclical_industries):
        characteristics["is_cyclical"] = True
        logger.info(f"Detectada empresa cíclica: {sector} / {industry}")

    # Analizar FCF
    fcf = _safe(info.get("freeCashflow"))
    if fcf and fcf > 0:
        characteristics["has_fcf"] = True

    # Intentar obtener historial de FCF para estabilidad
    try:
        cashflow = financials.get("cashflow")
        if cashflow is not None and not cashflow.empty:
            fcf_row = "Free Cash Flow"
            if fcf_row in cashflow.index:
                fcf_values = [float(v) for v in cashflow.loc[fcf_row].dropna()[:4]]
                if len(fcf_values) >= 3:
                    positive_years = sum(1 for v in fcf_values if v > 0)
                    if positive_years >= len(fcf_values) * 0.75:
                        characteristics["fcf_stability"] = 0.8
                    elif positive_years >= len(fcf_values) * 0.5:
                        characteristics["fcf_stability"] = 0.5
                    else:
                        characteristics["fcf_stability"] = 0.2
    except Exception as e:
        logger.debug(f"No se pudo calcular estabilidad FCF: {e}")

    # Clasificar modelo de negocio
    if characteristics["fcf_stability"] > 0.7 and characteristics["has_fcf"]:
        characteristics["business_model"] = "stable_cashflow"
    elif characteristics["is_cyclical"]:
        characteristics["business_model"] = "cyclical"
    else:
        rev_growth = _safe(info.get("revenueGrowth")) or 0
        if rev_growth > 0.15:
            characteristics["business_model"] = "high_growth"
        else:
            characteristics["business_model"] = "average"

    logger.info(f"Modelo de negocio: {characteristics['business_model']}")
    return characteristics


# ─── Pesos dinámicos ──────────────────────────────────────────────────────────

def compute_dynamic_weights(company_data: dict) -> dict:
    """
    Determina qué modelos son más apropiados según características de la empresa.
    Retorna pesos para: multiples, score_based, analysts
    """
    weights = {
        "multiples": 0.0,
        "score_based": 0.0,
        "analysts": 0.0,
    }

    business_model = company_data.get("business_model", "average")
    is_cyclical = company_data.get("is_cyclical", False)
    analyst_coverage = company_data.get("n_analysts", 0)

    # Pesos base según modelo de negocio
    if business_model == "stable_cashflow":
        weights["multiples"] = 0.50
        weights["score_based"] = 0.30
    elif business_model == "cyclical":
        weights["multiples"] = 0.45
        weights["score_based"] = 0.25
    elif business_model == "high_growth":
        weights["multiples"] = 0.40
        weights["score_based"] = 0.35
    else:  # average
        weights["multiples"] = 0.45
        weights["score_based"] = 0.35

    # Peso de analistas según cobertura
    if analyst_coverage >= 10:
        weights["analysts"] = 0.35
    elif analyst_coverage >= 5:
        weights["analysts"] = 0.30
    elif analyst_coverage >= 2:
        weights["analysts"] = 0.20
    else:
        weights["analysts"] = 0.10

    # Ajuste para cíclicas: dar MÁS peso a analistas (conocen el ciclo)
    if is_cyclical and analyst_coverage >= 3:
        weights["analysts"] = min(weights["analysts"] * 1.3, 0.45)
        logger.info(f"Empresa cíclica → aumentando peso analistas a {weights['analysts']:.0%}")

    # Normalizar para que sume 1.0
    total = sum(weights.values())
    if total > 0:
        weights = {k: round(v / total, 3) for k, v in weights.items()}

    logger.info(f"Pesos dinámicos: {weights}")
    return weights


# ─── Modelo 1: Múltiplos ajustados ───────────────────────────────────────────

def calculate_fair_multiple(base_multiple: float, adjustments: dict) -> float:
    """
    Ajusta un múltiplo base (P/E) según factores específicos.
    """
    # Normalización del benchmark si está muy alto (>25x)
    if base_multiple > 25.0:
        normalized_pe = 20.0 + (base_multiple - 20.0) * 0.25
        logger.info(f"PER del sector muy alto ({base_multiple:.1f}x) → normalizado a {normalized_pe:.1f}x")
        base_multiple = normalized_pe

    fair_multiple = base_multiple

    # Ajuste por crecimiento
    growth = adjustments.get("growth", 0)
    if growth > 0:
        growth_adj = min(growth * 100 * 1.2, 1.5)
        fair_multiple *= (1 + growth_adj)
        logger.debug(f"Ajuste crecimiento +{growth_adj:.0%} → {fair_multiple:.1f}x")

    # Ajuste por rentabilidad (ROE)
    roe = adjustments.get("roe")
    if roe:
        roe_premium = max(0, (roe - 0.12) / 0.10 * 0.15)
        fair_multiple *= (1 + roe_premium)
        logger.debug(f"Ajuste ROE +{roe_premium:.0%} → {fair_multiple:.1f}x")

    # Penalización por deuda alta
    debt_ebitda = adjustments.get("debt_ebitda", 0)
    if debt_ebitda and debt_ebitda > 3:
        penalty = min((debt_ebitda - 3) * 0.08, 0.35)
        fair_multiple *= (1 - penalty)
        logger.debug(f"Penalización deuda -{penalty:.0%} → {fair_multiple:.1f}x")

    # Penalización por ciclicidad
    if adjustments.get("is_cyclical", False):
        fair_multiple *= 0.70
        logger.debug(f"Penalización cíclica -30% → {fair_multiple:.1f}x")

    # Bonus por moat fuerte
    moat_score = adjustments.get("moat_score", 5) / 20  # 0-1
    moat_bonus = moat_score * 0.25
    fair_multiple *= (1 + moat_bonus)
    logger.debug(f"Bonus moat +{moat_bonus:.0%} → {fair_multiple:.1f}x")

    # Límites razonables
    if adjustments.get("is_cyclical", False):
        fair_multiple = max(3.0, min(15.0, fair_multiple))
    else:
        fair_multiple = max(5.0, min(40.0, fair_multiple))

    return round(fair_multiple, 2)


def _calculate_debt_ebitda(info: dict) -> Optional[float]:
    """Calcula ratio Deuda Neta / EBITDA"""
    total_debt = _safe(info.get("totalDebt")) or 0
    cash = _safe(info.get("totalCash")) or 0
    ebitda = _safe(info.get("ebitda"))

    if ebitda and ebitda > 0:
        net_debt = total_debt - cash
        return round(net_debt / ebitda, 2)
    return None


def calculate_multiples_target(info: dict, scores: dict, characteristics: dict) -> Dict:
    """
    Valoración por múltiplos ajustados.
    """
    eps = _safe(info.get("trailingEps"))
    if not eps or eps <= 0:
        eps = _safe(info.get("forwardEps"))

    if not eps or eps <= 0:
        return {"value": None, "rationale": "EPS no disponible"}

    # PER base del sector
    benchmarks = scores.get("benchmarks", {})
    base_pe = _safe(benchmarks.get("per")) or 15.0

    # Ajustes
    adjustments = {
        "growth": _safe(info.get("revenueGrowth")) or 0,
        "roe": _safe(info.get("returnOnEquity")),
        "debt_ebitda": _calculate_debt_ebitda(info),
        "is_cyclical": characteristics.get("is_cyclical", False),
        "moat_score": scores.get("moat_score", 10),
    }

    fair_pe = calculate_fair_multiple(base_pe, adjustments)
    target = round(eps * fair_pe, 2)

    current_price = _safe(info.get("regularMarketPrice") or info.get("currentPrice"))
    current_pe = current_price / eps if current_price and eps else None

    rationale = f"PER base sector {base_pe:.1f}x → ajustado a {fair_pe:.1f}x × BPA {eps:.2f}"
    if current_pe:
        rationale += f" (PER actual: {current_pe:.1f}x)"

    return {
        "value": target,
        "rationale": rationale,
        "fair_pe": fair_pe,
        "base_pe": base_pe,
    }


# ─── Modelo 2: Basado en Score ───────────────────────────────────────────────

def calculate_score_based_target(info: dict, scores: dict, characteristics: dict) -> Dict:
    """
    Precio objetivo basado EXCLUSIVAMENTE en el score fundamental.
    """
    current_price = _safe(info.get("regularMarketPrice") or info.get("currentPrice") or info.get("previousClose"))

    if not current_price or current_price <= 0:
        return {"value": None, "rationale": "Precio actual no disponible"}

    total_score = scores.get("total_score", 50)
    qual_score = scores.get("qual_score", 10)
    strategy = scores.get("strategy", "Blend")

    # Factor base: score 50 → 1.0, score 80 → 1.6, score 30 → 0.7
    score_factor = 1.0 + (total_score - 50) / 50

    # Ajuste por estrategia
    strategy_mult = {
        "Growth": 1.25,
        "Deep Value": 1.20,
        "Value": 1.10,
        "Blend": 1.0,
    }.get(strategy, 1.0)

    # Ajuste por calidad (moat)
    qual_factor = 1.0 + (qual_score / 20) * 0.20

    # Factor final
    final_factor = score_factor * strategy_mult * qual_factor

    # Límites según modelo de negocio
    business_model = characteristics.get("business_model", "average")
    limits = {
        "stable_cashflow": (0.6, 2.0),
        "cyclical": (0.4, 2.5),
        "high_growth": (0.5, 3.0),
        "average": (0.5, 2.2),
    }
    min_mult, max_mult = limits.get(business_model, (0.5, 2.2))
    final_factor = max(min_mult, min(max_mult, final_factor))

    target = round(current_price * final_factor, 2)

    rationale = f"Score {total_score:.0f}/100 → factor {final_factor:.2f}x"
    if strategy != "Blend":
        rationale += f" (estrategia {strategy})"

    return {
        "value": target,
        "rationale": rationale,
        "factor": final_factor,
        "score_factor": score_factor,
    }


# ─── Modelo 3: Consenso de analistas ─────────────────────────────────────────

def _analyst_weight(n_analysts: int, is_cyclical: bool = False) -> float:
    """
    Calcula el peso del consenso de analistas.
    """
    if n_analysts <= 0:
        return 0.0

    weight = math.log(1 + n_analysts) / math.log(1 + ANALYST_COUNT_FULL_WEIGHT) * ANALYST_WEIGHT_MAX
    weight = min(weight, ANALYST_WEIGHT_MAX)

    if is_cyclical:
        weight = min(weight * 1.2, 0.75)

    return round(weight, 3)


def get_analyst_data(info: dict, is_cyclical: bool = False) -> Dict:
    """Extrae el consenso de analistas de yfinance."""
    n = int(_safe(info.get("numberOfAnalystOpinions")) or 0)
    mean_pt = _safe(info.get("targetMeanPrice"))
    median_pt = _safe(info.get("targetMedianPrice"))
    low_pt = _safe(info.get("targetLowPrice"))
    high_pt = _safe(info.get("targetHighPrice"))
    rec_mean = _safe(info.get("recommendationMean"))

    rec_labels = {1: "Compra Fuerte", 2: "Compra", 3: "Neutral", 4: "Venta", 5: "Venta Fuerte"}
    rec_str = rec_labels.get(round(rec_mean) if rec_mean else 3, "Neutral")

    weight = _analyst_weight(n, is_cyclical)

    return {
        "n_analysts": n,
        "mean_price": mean_pt,
        "median_price": median_pt,
        "low_price": low_pt,
        "high_price": high_pt,
        "recommendation": rec_str,
        "rec_mean": rec_mean,
        "weight": weight,
        "weight_pct": round(weight * 100, 1),
        "has_data": mean_pt is not None and n > 0,
    }


def calculate_analyst_target(info: dict, characteristics: dict) -> Dict:
    """Valoración por consenso de analistas."""
    analyst = get_analyst_data(info, characteristics.get("is_cyclical", False))

    if not analyst["has_data"]:
        return {"value": None, "rationale": "Sin cobertura de analistas", "analyst_data": analyst}

    return {
        "value": analyst["mean_price"],
        "rationale": f"Consenso de {analyst['n_analysts']} analistas",
        "analyst_data": analyst,
    }


# ─── Función principal ───────────────────────────────────────────────────────

def compute_price_target(
        info: dict,
        benchmarks: dict = None,
        qual_score: float = 10.0,
        current_price: float = None,
        strategy: str = "Blend",
        score_breakdown: dict = None,
) -> Dict:
    """
    Sistema avanzado de valoración multi-modelo.
    Retorna our_target (solo nuestros modelos) y blended_target (con analistas).
    """
    # Obtener precio actual
    if current_price is None or current_price <= 0:
        current_price = _safe(
            info.get("regularMarketPrice") or
            info.get("currentPrice") or
            info.get("previousClose")
        )

    if current_price is None or current_price <= 0:
        return {"available": False, "reason": "Precio actual no disponible"}

    # Obtener financials
    ticker = info.get("symbol", "")
    financials = yfc.get_financials(ticker) if ticker else {}

    # Analizar características
    characteristics = analyze_company_characteristics(info, financials)

    # Preparar scores
    total_score = 50
    quant_score = 40
    qual_score = qual_score

    if score_breakdown:
        total_score = score_breakdown.get("total", 50)
        quant_score = score_breakdown.get("quantitative", 40)
        qual_score = score_breakdown.get("qualitative", qual_score)

    scores_package = {
        "total_score": total_score,
        "quant_score": quant_score,
        "qual_score": qual_score,
        "moat_score": qual_score,
        "strategy": strategy,
        "benchmarks": benchmarks or {},
    }

    # Calcular pesos dinámicos
    company_data = {
        "business_model": characteristics["business_model"],
        "is_cyclical": characteristics["is_cyclical"],
        "has_fcf": characteristics["has_fcf"],
        "fcf_stability": characteristics["fcf_stability"],
        "n_analysts": int(_safe(info.get("numberOfAnalystOpinions")) or 0),
    }

    weights = compute_dynamic_weights(company_data)

    # Calcular cada modelo
    targets = {}
    details = {}

    # Múltiplos
    multiples_result = calculate_multiples_target(info, scores_package, characteristics)
    if multiples_result["value"]:
        targets["multiples"] = multiples_result["value"]
        details["multiples"] = multiples_result

    # Score-based
    score_result = calculate_score_based_target(info, scores_package, characteristics)
    if score_result["value"]:
        targets["score_based"] = score_result["value"]
        details["score_based"] = score_result

    # Analistas
    analyst_result = calculate_analyst_target(info, characteristics)
    analyst_data = analyst_result.get("analyst_data") or get_analyst_data(info)
    if analyst_result["value"]:
        targets["analysts"] = analyst_result["value"]
        details["analysts"] = analyst_result

    # ─── Calcular NUESTRO target (solo nuestros modelos, SIN analistas) ───────
    our_target = 0
    total_our_weight = 0

    for model in ["multiples", "score_based"]:
        if model in targets and targets[model]:
            weight = weights.get(model, 0)
            our_target += targets[model] * weight
            total_our_weight += weight

    if total_our_weight > 0:
        our_target = round(our_target / total_our_weight, 2)
    else:
        our_target = current_price

    # ─── Calcular BLENDED target (nuestro + analistas) ────────────────────────
    analyst_weight = weights.get("analysts", 0)

    if "analysts" in targets and targets["analysts"] and analyst_weight > 0:
        analyst_value = targets["analysts"]

        # Re-normalizar pesos entre nuestros modelos y analistas
        total_blend_weight = total_our_weight + analyst_weight
        our_blend_weight = total_our_weight / total_blend_weight
        analyst_blend_weight = analyst_weight / total_blend_weight

        blended_target = round(our_target * our_blend_weight + analyst_value * analyst_blend_weight, 2)

        logger.info(f"Nuestro target: ${our_target} (peso {our_blend_weight:.0%}) + "
                    f"Analistas: ${analyst_value} (peso {analyst_blend_weight:.0%}) = ${blended_target}")
    else:
        blended_target = our_target

    # Upsides
    upside_our = round((our_target / current_price - 1) * 100, 1)
    upside_blended = round((blended_target / current_price - 1) * 100, 1)

    # Métodos para UI
    methods_out = []

    if "multiples" in details:
        methods_out.append({
            "name": "Múltiplos Ajustados",
            "value": details["multiples"]["value"],
            "value_fmt": f"${details['multiples']['value']:.2f}",
            "note": details["multiples"]["rationale"],
            "available": True,
            "upside": round((details["multiples"]["value"] / current_price - 1) * 100, 1),
            "weight": weights.get("multiples", 0),
        })

    if "score_based" in details:
        methods_out.append({
            "name": "Basado en Score",
            "value": details["score_based"]["value"],
            "value_fmt": f"${details['score_based']['value']:.2f}",
            "note": details["score_based"]["rationale"],
            "available": True,
            "upside": round((details["score_based"]["value"] / current_price - 1) * 100, 1),
            "weight": weights.get("score_based", 0),
        })

    if analyst_data["has_data"]:
        methods_out.append({
            "name": f"Consenso Analistas ({analyst_data['n_analysts']})",
            "value": analyst_data["mean_price"],
            "value_fmt": f"${analyst_data['mean_price']:.2f}",
            "note": f"Recomendación: {analyst_data['recommendation']}",
            "available": True,
            "upside": round((analyst_data["mean_price"] / current_price - 1) * 100, 1),
            "weight": weights.get("analysts", 0),
        })

    # Confianza
    n_methods = len([m for m in methods_out if m["available"]])
    if n_methods >= 3 and 40 <= total_score <= 80:
        confidence = "Alta"
    elif n_methods >= 2:
        confidence = "Media"
    else:
        confidence = "Baja"

    return {
        "available": True,
        "current_price": current_price,
        "our_target": our_target,           # ← Solo nuestros modelos
        "blended_target": blended_target,   # ← Con analistas (diferente)
        "upside_our": upside_our,
        "upside_blended": upside_blended,
        "methods": methods_out,
        "analyst_data": analyst_data,
        "confidence": confidence,
        "n_methods_used": n_methods,
        "weights_used": weights,
        "characteristics": characteristics,
    }