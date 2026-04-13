"""
scoring_engine.py — Orquestador principal.

Flujo:
  1. Resolver ticker
  2. Obtener info + financials
  3. Detectar sector, industria, país
  4. Agente cuantitativo (80 pts, pesos por estrategia)
  5. Agente cualitativo  (20 pts, moat ampliado + Wikipedia CEO)
  6. Riesgo país (spread bono soberano + rating crediticio)
  7. Precio objetivo (múltiplos relativos + consenso analistas)
  8. Estrategia final + clasificación
"""
import json
import logging
import os
from typing import Dict

import utils.yfinance_client    as yfc
from utils.ticker_resolver      import resolve_ticker, get_country, get_sector, get_industry
from agents.quantitative_agent  import run as run_quant, detect_strategy_heuristic
from agents.qualitative_agent   import run as run_qual
from utils.strategy_classifier  import classify, compute_category_scores
from utils.bond_yield_client    import compute_spread_and_bonus
from utils.price_target         import compute_price_target
from config                     import MAX_TOTAL_SCORE, MAX_COUNTRY_BONUS

logger = logging.getLogger(__name__)

_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")

def _load_json(f):
    with open(os.path.join(_DATA_DIR, f), "r", encoding="utf-8") as fh:
        return json.load(fh)

_cr_data  = _load_json("country_risk.json")
_countries = _cr_data["countries"]


def _get_rating_bonus(country: str):
    entry = _countries.get(country) or _countries.get("default")
    return entry["rating"], min(entry["bonus"], MAX_COUNTRY_BONUS)


def _get_country_risk(country: str) -> Dict:
    bond_data    = compute_spread_and_bonus(country)
    spread_bonus = bond_data["bonus"]
    rating, rating_bonus = _get_rating_bonus(country)
    combined    = (spread_bonus * 0.70) + (rating_bonus * 0.30)
    final_bonus = min(round(combined), MAX_COUNTRY_BONUS)
    return {
        "country":       country,
        "rating":        rating,
        "bonus":         final_bonus,
        "us_yield":      bond_data["us_yield"],
        "country_yield": bond_data["country_yield"],
        "spread":        bond_data["spread"],
        "spread_bonus":  spread_bonus,
        "rating_bonus":  rating_bonus,
        "comment":       bond_data["comment"],
    }


# ─── API pública ──────────────────────────────────────────────────────────────

def analyze(raw_ticker: str) -> Dict:
    # 1. Resolver
    ticker, info = resolve_ticker(raw_ticker)

    # 2. Datos
    financials = yfc.get_financials(ticker)

    # 3. Metadatos
    company_name  = info.get("longName") or info.get("shortName") or ticker
    sector        = get_sector(info)
    industry      = get_industry(info)
    country       = get_country(info)
    currency      = info.get("currency", "USD")
    exchange      = info.get("exchange", "")
    market_cap    = info.get("marketCap")
    description   = ((info.get("longBusinessSummary") or "")[:300] + "…") if info.get("longBusinessSummary") else ""
    current_price = (
        info.get("regularMarketPrice") or
        info.get("currentPrice") or
        info.get("previousClose")
    )

    logger.info("Analizando %s | %s / %s | País: %s", ticker, sector, industry, country)

    # 4. Detección previa de estrategia (para pesos correctos desde el inicio)
    pre_strategy = detect_strategy_heuristic(info)
    logger.info("Estrategia previa (heurística): %s", pre_strategy)

    # 5. Agente cuantitativo con pesos de la estrategia detectada
    quant = run_quant(info, sector, financials, industry=industry, strategy=pre_strategy)

    # 6. Agente cualitativo — ahora recibe también financials para consistencia
    qual  = run_qual(ticker, info, sector, financials=financials, industry=industry)

    # 7. Riesgo país
    cr          = _get_country_risk(country)
    country_bonus = cr["bonus"]

    # 8. Score final
    raw_score   = quant["total_score"] + qual["total_score"]
    final_score = round(min(raw_score + country_bonus, MAX_TOTAL_SCORE), 2)

    # 9. Clasificar estrategia (con las puntuaciones reales)
    category_scores = compute_category_scores(quant["metrics_detail"])
    strategy, strategy_meta = classify(category_scores)

    # Si la estrategia real difiere de la heurística inicial → re-score
    # (en la práctica suele coincidir; si no, el delta es pequeño)
    if strategy != pre_strategy:
        logger.info("Estrategia real (%s) difiere de heurística (%s) — re-scoring", strategy, pre_strategy)
        quant = run_quant(info, sector, financials, industry=industry, strategy=strategy)
        raw_score   = quant["total_score"] + qual["total_score"]
        final_score = round(min(raw_score + country_bonus, MAX_TOTAL_SCORE), 2)

    # 10. Precio objetivo
    pt = compute_price_target(
        info       = info,
        benchmarks = quant["benchmarks"],
        qual_score = qual["total_score"],
        current_price = current_price,
    )

    score_breakdown = {
        "quantitative":  quant["total_score"],
        "qualitative":   qual["total_score"],
        "country_bonus": country_bonus,
        "total":         final_score,
        "max":           MAX_TOTAL_SCORE,
        "strategy_weights_used": strategy,
    }

    return {
        # Empresa
        "ticker":         ticker,
        "company_name":   company_name,
        "sector":         sector,
        "industry":       industry,
        "country":        country,
        "currency":       currency,
        "exchange":       exchange,
        "market_cap":     market_cap,
        "current_price":  current_price,
        "description":    description,

        # Scores
        "score_breakdown":   score_breakdown,
        "category_scores":   category_scores,

        # Cuantitativo
        "metrics_detail":    quant["metrics_detail"],
        "etf_ticker":        quant["etf_ticker"],
        "etf_level":         quant["etf_level"],
        "strategy_applied":  strategy,

        # Cualitativo
        "moat_score":        qual["moat_score"],
        "management_score":  qual["management_score"],
        "moat_detail":       qual["moat_detail"],
        "management_detail": qual["management_detail"],

        # País
        "country_risk":      cr,

        # Precio objetivo
        "price_target":      pt,

        # Estrategia
        "strategy":          strategy,
        "strategy_meta":     strategy_meta,
    }
