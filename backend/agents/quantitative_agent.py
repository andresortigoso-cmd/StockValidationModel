"""
quantitative_agent.py — Agente cuantitativo con pesos dinámicos por estrategia.

Flujo:
  1. Extraer métricas brutas de la empresa.
  2. Clasificación PRELIMINAR (sin puntuar) usando PER relativo y crecimiento.
  3. Ajustar pesos de métricas según estrategia preliminar (Growth/Value/DeepValue/Blend).
  4. Puntuar cada métrica (0-5) vs benchmark sectorial/industrial.
  5. Calcular score final ponderado (0-80).
"""
import json
import logging
import math
import os
from typing import Any, Dict, List, Optional

import utils.yfinance_client as yfc
from utils.etf_comparator    import get_sector_benchmarks
from utils.etf_comparator    import get_etf_for_industry_sector
from utils.scoring_functions import (
    score_metric, score_to_weighted,
    deviation_to_comment, format_metric_value,
)
from utils.dynamic_weights   import classify_preliminary, get_adjusted_weights

logger = logging.getLogger(__name__)

_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")

def _load_json(f):
    with open(os.path.join(_DATA_DIR, f), "r", encoding="utf-8") as fh:
        return json.load(fh)

_metrics_config = _load_json("metric_weights.json")["metrics"]


def _safe(val: Any) -> Optional[float]:
    try:
        v = float(val)
        return None if (math.isnan(v) or math.isinf(v)) else v
    except (TypeError, ValueError):
        return None


# ─── Cálculo de métricas ──────────────────────────────────────────────────────

def _compute_ev_ebitda(info: dict) -> Optional[float]:
    market_cap = _safe(info.get("marketCap"))
    total_debt = _safe(info.get("totalDebt")) or 0.0
    total_cash = _safe(info.get("totalCash")) or 0.0
    ebitda     = _safe(info.get("ebitda"))

    if market_cap is None or ebitda is None:
        direct = _safe(info.get("enterpriseToEbitda"))
        return direct if (direct is not None and 0 < direct < 500) else None

    if ebitda <= 0:
        return None

    ev = market_cap + total_debt - total_cash
    if ev <= 0:
        return None

    result = ev / ebitda
    return round(result, 2) if 0 < result < 500 else None


def _compute_revenue_growth(info: dict, financials: dict) -> Optional[float]:
    direct = _safe(info.get("revenueGrowth"))
    if direct is not None and -1.0 < direct < 5.0:
        return direct
    try:
        income = financials.get("income")
        if income is not None and not income.empty and income.shape[1] >= 2:
            rev_keys = ["Total Revenue", "Revenue", "Net Revenue", "Sales"]
            rev_row = next((k for k in rev_keys if k in income.index), None)
            if rev_row is None:
                rev_row = next((r for r in income.index if "REVENUE" in str(r).upper()), None)
            if rev_row:
                r0 = float(income.loc[rev_row].iloc[0])
                r1 = float(income.loc[rev_row].iloc[1])
                if r1 and r1 > 0:
                    return round((r0 - r1) / abs(r1), 4)
    except Exception:
        pass
    return None


def _compute_eps_growth(info: dict, financials: dict) -> Optional[float]:
    direct = _safe(info.get("earningsGrowth"))
    if direct is not None and -2.0 < direct < 10.0:
        return direct
    try:
        income = financials.get("income")
        if income is not None and not income.empty and income.shape[1] >= 2:
            eps_keys = ["Basic EPS", "Diluted EPS", "EPS"]
            eps_row = next((k for k in eps_keys if k in income.index), None)
            if eps_row is None:
                eps_row = next((r for r in income.index if "EPS" in str(r).upper()), None)
            if eps_row:
                e0 = float(income.loc[eps_row].iloc[0])
                e1 = float(income.loc[eps_row].iloc[1])
                if e1 and e1 > 0:
                    return round((e0 - e1) / abs(e1), 4)
    except Exception:
        pass
    return None


def _compute_debt_ebitda(info: dict) -> Optional[float]:
    total_debt = _safe(info.get("totalDebt")) or 0.0
    total_cash = _safe(info.get("totalCash")) or 0.0
    ebitda     = _safe(info.get("ebitda"))
    if ebitda and ebitda > 0:
        result = (total_debt - total_cash) / ebitda
        return round(result, 2) if -2 < result < 50 else None
    return None


def extract_company_metrics(info: dict, financials: dict) -> Dict[str, Optional[float]]:
    m: Dict[str, Optional[float]] = {}

    # Valoración
    per = _safe(info.get("trailingPE"))
    if per is None or per < 0 or per > 1000:
        per = _safe(info.get("forwardPE"))
    m["per"] = per if (per is None or 0 < per < 1000) else None

    m["pb"]  = _safe(info.get("priceToBook"))
    if m["pb"] is not None and m["pb"] < 0: m["pb"] = None

    m["ps"]  = _safe(info.get("priceToSalesTrailingTwelveMonths"))
    if m["ps"] is not None and m["ps"] < 0: m["ps"] = None

    m["ev_ebitda"] = _compute_ev_ebitda(info)

    # Rentabilidad
    roe = _safe(info.get("returnOnEquity"))
    m["roe"] = roe if (roe is None or -2.0 < roe < 3.0) else None

    margin = _safe(info.get("profitMargins"))
    m["net_margin"] = margin if (margin is None or -5.0 < margin < 1.0) else None

    # Crecimiento
    m["revenue_growth"] = _compute_revenue_growth(info, financials)
    m["eps_growth"]     = _compute_eps_growth(info, financials)

    # Salud financiera — yfinance da D/E SIEMPRE en porcentaje → /100
    de_raw = _safe(info.get("debtToEquity"))
    if de_raw is not None:
        de = round(de_raw / 100, 4)
        m["de_ratio"] = de if de < 30 else None
    else:
        m["de_ratio"] = None

    cr = _safe(info.get("currentRatio"))
    m["current_ratio"] = cr if (cr is not None and 0 < cr < 50) else None
    m["debt_ebitda"]   = _compute_debt_ebitda(info)

    missing = [k for k, v in m.items() if v is None]
    if missing:
        logger.info("Métricas sin datos: %s", missing)

    return m


# ─── Agente principal ─────────────────────────────────────────────────────────

def run(info: dict, sector: str, financials: dict, industry: str = "", strategy: str = "") -> Dict:
    """
    Ejecuta el agente cuantitativo con pesos dinámicos según estrategia.
    Si strategy se pasa explícitamente (segunda pasada del engine), se usa directamente.
    """
    etf_ticker, etf_level = get_etf_for_industry_sector(industry=industry, sector=sector)
    benchmarks = get_sector_benchmarks(sector, industry=industry)
    company_m  = extract_company_metrics(info, financials)

    # Clasificación: usar la que viene del engine o calcularla aquí
    prelim_strategy = strategy if strategy else classify_preliminary(
        company_per    = company_m.get("per"),
        benchmark_per  = benchmarks.get("per"),
        rev_growth     = company_m.get("revenue_growth"),
        eps_growth     = company_m.get("eps_growth"),
    )
    logger.info("Estrategia aplicada para pesos: %s", prelim_strategy)

    # ── Pesos ajustados ───────────────────────────────────────────────────────
    base_weights = {k: cfg["weight"] for k, cfg in _metrics_config.items()}
    categories   = {k: cfg["category"] for k, cfg in _metrics_config.items()}
    adj_weights  = get_adjusted_weights(base_weights, categories, prelim_strategy)

    # ── Puntuación ────────────────────────────────────────────────────────────
    metrics_detail: List[Dict] = []
    total_weighted = 0.0

    for key, cfg in _metrics_config.items():
        direction = cfg["direction"]
        label     = cfg["label"]
        category  = cfg["category"]
        base_w    = cfg["weight"]
        adj_w     = adj_weights.get(key, base_w)

        company_val   = company_m.get(key)
        benchmark_val = benchmarks.get(key)

        if company_val is not None and benchmark_val is not None:
            score, deviation = score_metric(company_val, benchmark_val, direction)
            has_data = True
        else:
            score, deviation = 2.5, 0.0
            has_data = False

        weighted_pts = score_to_weighted(score, adj_w)
        total_weighted += weighted_pts

        comment = (
            deviation_to_comment(deviation, direction, label)
            if has_data
            else "Dato no disponible en yfinance para este ticker"
        )

        # Nota de ajuste de peso para la UI
        weight_delta = round(adj_w - base_w, 2)
        weight_note  = None
        if abs(weight_delta) >= 0.1:
            if weight_delta > 0:
                weight_note = f"↑ peso aumentado ({prelim_strategy})"
            else:
                weight_note = f"↓ peso reducido ({prelim_strategy})"

        metrics_detail.append({
            "key":             key,
            "label":           label,
            "category":        category,
            "direction":       direction,
            "company_value":   company_val,
            "benchmark_value": benchmark_val,
            "company_fmt":     format_metric_value(company_val, key),
            "benchmark_fmt":   format_metric_value(benchmark_val, key),
            "score":           score,
            "weight":          adj_w,
            "base_weight":     base_w,
            "weight_note":     weight_note,
            "weighted_pts":    weighted_pts,
            "max_pts":         round(adj_w * 5, 2),
            "deviation":       deviation,
            "comment":         comment,
            "has_data":        has_data,
        })

    return {
        "metrics_detail":     metrics_detail,
        "total_score":        round(min(total_weighted, 80.0), 2),
        "etf_ticker":         etf_ticker,
        "etf_level":          etf_level,
        "sector":             sector,
        "industry":           industry,
        "prelim_strategy":    prelim_strategy,
        "benchmarks":         benchmarks,   # expuesto para price_target
    }


def detect_strategy_heuristic(info: dict) -> str:
    """
    Detección rápida de estrategia desde datos brutos (sin scoring completo).
    Exportada para uso del scoring_engine antes de la primera pasada.
    """
    per        = _safe(info.get("trailingPE") or info.get("forwardPE"))
    rev_growth = _safe(info.get("revenueGrowth"))
    eps_growth = _safe(info.get("earningsGrowth"))
    return classify_preliminary(per, None, rev_growth, eps_growth)
