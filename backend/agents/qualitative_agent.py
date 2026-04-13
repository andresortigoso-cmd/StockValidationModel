"""
qualitative_agent.py — Agente cualitativo ampliado: 20 pts (Moat + Gestión).

MOAT (10 pts) — Ahora 5 componentes:
  A) ROE vs sector              (2.5 pts) — retorno sobre capital
  B) Margen neto vs sector      (2.0 pts) — poder de fijación de precios
  C) Margen bruto vs sector     (1.5 pts) — estructura de costes
  D) Activos intangibles/total  (2.0 pts) — barreras de entrada
  E) Consistencia de beneficios (2.0 pts) — estabilidad del negocio
     → ratio de años con beneficio positivo en los últimos 4 años

GESTIÓN (10 pts) — 3 componentes:
  A) Performance acción vs ETF 3 años  (3.5 pts)
  B) Insider ownership                 (3.0 pts)
  C) Antigüedad CEO (best-effort)      (3.5 pts)
     → si no hay 'since' en yfinance, usa señales indirectas
"""
import logging
import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import utils.yfinance_client as yfc
from utils.scoring_functions import score_metric
from utils.etf_comparator    import get_sector_benchmarks, get_etf_for_sector
from config import (
    MOAT_MAX_POINTS, MANAGEMENT_MAX_POINTS,
    MOAT_ROE_WEIGHT, MOAT_MARGIN_WEIGHT, MOAT_INTANGIBLES_WEIGHT,
    MOAT_CONSISTENCY_WEIGHT, MOAT_GROSS_MARGIN_WEIGHT,
    MGMT_TENURE_WEIGHT, MGMT_PERF_WEIGHT, MGMT_INSIDER_WEIGHT,
    INSIDER_HIGH_PCT, INSIDER_MED_PCT,
    CEO_TENURE_GREAT, CEO_TENURE_OK,
)

logger = logging.getLogger(__name__)


def _safe(val: Any) -> Optional[float]:
    try:
        v = float(val)
        return None if (math.isnan(v) or math.isinf(v)) else v
    except (TypeError, ValueError):
        return None


# ─── Componentes MOAT ─────────────────────────────────────────────────────────

def _score_roe_moat(roe, bm_roe) -> Dict:
    if roe is None or bm_roe is None:
        return {"score": round(MOAT_ROE_WEIGHT*0.5,2), "comment": "ROE no disponible", "raw": None}
    raw, dev = score_metric(roe, bm_roe, "higher_better")
    pts = round(raw/5.0*MOAT_ROE_WEIGHT, 2)
    pct = abs(dev)*100
    if dev >= 0.30:   comment = f"ROE muy superior al sector (+{pct:.0f}%) — amplio moat"
    elif dev >= 0.05: comment = f"ROE superior al sector (+{pct:.0f}%)"
    elif dev >= -0.10:comment = f"ROE en línea con el sector"
    else:             comment = f"ROE inferior al sector (-{pct:.0f}%)"
    return {"score": pts, "comment": comment, "raw": round(roe*100,1)}


def _score_margin_moat(margin, bm_margin) -> Dict:
    if margin is None or bm_margin is None:
        return {"score": round(MOAT_MARGIN_WEIGHT*0.5,2), "comment": "Margen no disponible", "raw": None}
    raw, dev = score_metric(margin, bm_margin, "higher_better")
    pts = round(raw/5.0*MOAT_MARGIN_WEIGHT, 2)
    pct = abs(dev)*100
    if dev >= 0.30:   comment = f"Margen neto muy superior al sector (+{pct:.0f}%) — pricing power"
    elif dev >= 0.05: comment = f"Margen neto superior al sector (+{pct:.0f}%)"
    elif dev >= -0.10:comment = f"Margen neto en línea con el sector"
    else:             comment = f"Margen neto por debajo del sector (-{pct:.0f}%)"
    return {"score": pts, "comment": comment, "raw": round(margin*100,1)}


def _score_gross_margin_moat(info: dict, benchmarks: dict) -> Dict:
    """
    Margen bruto = Gross Profit / Revenue.
    yfinance: 'grossMargins'
    Benchmarks sectoriales aproximados (no en nuestro JSON → estimamos desde márgenes netos).
    """
    gross_margin = _safe(info.get("grossMargins"))
    # Estimación del benchmark: el margen bruto sectorial suele ser ~2-3x el margen neto
    bm_net = benchmarks.get("net_margin")
    bm_gross = (bm_net * 2.5) if bm_net else None

    if gross_margin is None:
        return {"score": round(MOAT_GROSS_MARGIN_WEIGHT*0.5,2), "comment": "Margen bruto no disponible", "raw": None}

    if bm_gross is None:
        # Sin benchmark → valorar el margen bruto en absoluto
        if gross_margin >= 0.50:   pts, comment = MOAT_GROSS_MARGIN_WEIGHT, f"Margen bruto muy alto ({gross_margin*100:.1f}%) — fuertes barreras"
        elif gross_margin >= 0.30: pts, comment = round(MOAT_GROSS_MARGIN_WEIGHT*0.67,2), f"Margen bruto sólido ({gross_margin*100:.1f}%)"
        elif gross_margin >= 0.15: pts, comment = round(MOAT_GROSS_MARGIN_WEIGHT*0.40,2), f"Margen bruto moderado ({gross_margin*100:.1f}%)"
        else:                      pts, comment = round(MOAT_GROSS_MARGIN_WEIGHT*0.17,2), f"Margen bruto bajo ({gross_margin*100:.1f}%) — negocio intensivo en costes"
        return {"score": pts, "comment": comment, "raw": round(gross_margin*100,1)}

    raw, dev = score_metric(gross_margin, bm_gross, "higher_better")
    pts = round(raw/5.0*MOAT_GROSS_MARGIN_WEIGHT, 2)
    pct = abs(dev)*100
    if dev >= 0.20:   comment = f"Margen bruto muy superior al sector (+{pct:.0f}%)"
    elif dev >= 0.05: comment = f"Margen bruto superior al sector (+{pct:.0f}%)"
    elif dev >= -0.10:comment = f"Margen bruto en línea con el sector"
    else:             comment = f"Margen bruto inferior al sector (-{pct:.0f}%)"
    return {"score": pts, "comment": comment, "raw": round(gross_margin*100,1)}


def _score_intangibles(info: dict) -> Dict:
    goodwill    = _safe(info.get("goodwill")) or 0.0
    intangibles = _safe(info.get("intangibleAssets")) or 0.0
    total_int   = goodwill + intangibles
    total_assets = _safe(info.get("totalAssets"))

    if not total_assets or total_assets <= 0:
        return {"score": round(MOAT_INTANGIBLES_WEIGHT*0.4,2), "comment": "Balance no disponible", "raw": None}

    ratio = total_int / total_assets
    if ratio > 0.35:   pts,comment = MOAT_INTANGIBLES_WEIGHT, f"Alto ratio intangibles ({ratio*100:.1f}%) — marcas, patentes, goodwill"
    elif ratio > 0.15: pts,comment = round(MOAT_INTANGIBLES_WEIGHT*0.67,2), f"Ratio intangibles moderado ({ratio*100:.1f}%)"
    elif ratio > 0.05: pts,comment = round(MOAT_INTANGIBLES_WEIGHT*0.33,2), f"Bajo ratio intangibles ({ratio*100:.1f}%)"
    else:              pts,comment = round(MOAT_INTANGIBLES_WEIGHT*0.17,2), f"Activos principalmente tangibles ({ratio*100:.1f}%)"
    return {"score": pts, "comment": comment, "raw": round(ratio*100,1)}


def _score_earnings_consistency(ticker: str, financials: dict) -> Dict:
    """
    Consistencia de beneficios: ¿cuántos de los últimos 4 años tuvo beneficio neto positivo?
    Fuente: income statement de yfinance (net_income por año).
    """
    max_pts = MOAT_CONSISTENCY_WEIGHT
    try:
        income = financials.get("income")
        if income is None or income.empty:
            raise ValueError("Sin income statement")

        net_income_keys = ["Net Income", "Net Income Common Stockholders", "Net Income From Continuing Operations"]
        ni_row = next((k for k in net_income_keys if k in income.index), None)
        if ni_row is None:
            ni_row = next((r for r in income.index if "NET INCOME" in str(r).upper()), None)

        if ni_row is None:
            raise ValueError("Fila de net income no encontrada")

        values = [float(v) for v in income.loc[ni_row].dropna()][:4]
        if not values:
            raise ValueError("Sin datos de net income")

        positive_years = sum(1 for v in values if v > 0)
        total_years    = len(values)
        ratio          = positive_years / total_years

        if ratio >= 1.0:
            pts     = max_pts
            comment = f"Beneficio positivo los {total_years} últimos años — negocio consistente"
        elif ratio >= 0.75:
            pts     = round(max_pts * 0.70, 2)
            comment = f"Beneficio positivo {positive_years}/{total_years} años — cierta volatilidad"
        elif ratio >= 0.50:
            pts     = round(max_pts * 0.40, 2)
            comment = f"Beneficio positivo solo {positive_years}/{total_years} años — negocio cíclico o en recuperación"
        else:
            pts     = round(max_pts * 0.10, 2)
            comment = f"Pérdidas frecuentes ({positive_years}/{total_years} años con beneficio)"

        return {"score": pts, "comment": comment, "raw": f"{positive_years}/{total_years} años"}

    except Exception as exc:
        logger.debug("No se pudo calcular consistencia de beneficios: %s", exc)
        return {
            "score":   round(max_pts * 0.5, 2),
            "comment": "Historial de beneficios no disponible — puntuación neutra",
            "raw":     None,
        }


# ─── Componentes GESTIÓN ──────────────────────────────────────────────────────

_CEO_TITLES = [
    "CHIEF EXECUTIVE OFFICER", "CEO", "PRESIDENT AND CEO",
    "PRESIDENT & CEO", "CO-CEO", "MANAGING DIRECTOR", "EXECUTIVE CHAIRMAN",
]

def _find_officer(officers: List[dict], keywords: List[str]) -> Optional[dict]:
    for o in officers:
        title = (o.get("title") or "").upper()
        if any(kw in title for kw in keywords):
            return o
    return None


def _parse_tenure(officer: dict) -> Optional[float]:
    now = datetime.now(tz=timezone.utc)
    for field in ("since", "sinceEpoch", "startDate"):
        val = officer.get(field)
        if val:
            try:
                ts = int(val)
                start = datetime.fromtimestamp(ts, tz=timezone.utc)
                years = (now - start).days / 365.25
                if 0 < years < 60:
                    return round(years, 1)
            except Exception:
                pass
    return None


def _score_ceo_tenure(info: dict) -> Dict:
    officers = info.get("companyOfficers") or []
    if not officers:
        return {
            "score": round(MGMT_TENURE_WEIGHT*0.5,2),
            "comment": "yfinance no provee datos de directivos para este ticker",
            "raw": None, "ceo_name": "N/D",
        }

    ceo = _find_officer(officers, _CEO_TITLES) or officers[0]
    name  = ceo.get("name") or "CEO"
    title = ceo.get("title") or ""
    tenure = _parse_tenure(ceo)

    if tenure is None:
        # Señal indirecta: si hay edad del CEO y es > 60, probablemente veterano
        age = _safe(ceo.get("age"))
        if age and age >= 58:
            pts     = round(MGMT_TENURE_WEIGHT * 0.60, 2)
            comment = f"{name} ({title}) — fecha de nombramiento no disponible; edad {int(age)} sugiere cierta experiencia"
        else:
            pts     = round(MGMT_TENURE_WEIGHT * 0.50, 2)
            comment = f"{name} ({title}) — fecha de nombramiento no disponible en yfinance"
        return {"score": pts, "comment": comment, "raw": None, "ceo_name": name}

    if tenure >= CEO_TENURE_GREAT:
        pts     = MGMT_TENURE_WEIGHT
        comment = f"{name}: {tenure:.1f} años en el cargo — alta estabilidad directiva"
    elif tenure >= CEO_TENURE_OK:
        pts     = round(MGMT_TENURE_WEIGHT*0.57, 2)
        comment = f"{name}: {tenure:.1f} años en el cargo — estabilidad moderada"
    else:
        pts     = round(MGMT_TENURE_WEIGHT*0.14, 2)
        comment = f"{name}: {tenure:.1f} años — CEO relativamente nuevo"

    return {"score": pts, "comment": comment, "raw": tenure, "ceo_name": name}


def _score_management_performance(ticker: str, sector: str, industry: str = "") -> Dict:
    from utils.etf_comparator import get_etf_for_industry_sector
    etf_ticker, _ = get_etf_for_industry_sector(industry=industry, sector=sector)

    try:
        sh = yfc.get_history(ticker, "3y")
        eh = yfc.get_history(etf_ticker, "3y")
        if sh is None or eh is None or sh.empty or eh.empty or len(sh) < 30:
            raise ValueError("Historial insuficiente")

        sr = (sh["Close"].iloc[-1] / sh["Close"].iloc[0]) - 1
        er = (eh["Close"].iloc[-1] / eh["Close"].iloc[0]) - 1
        alpha = sr - er

        if alpha >= 0.30:   pts,comment = MGMT_PERF_WEIGHT, f"Supera al ETF {etf_ticker} en +{alpha*100:.0f}% (3a) — excelente asignación de capital"
        elif alpha >= 0.08: pts,comment = round(MGMT_PERF_WEIGHT*0.71,2), f"Ligera outperformance vs {etf_ticker} (+{alpha*100:.0f}%)"
        elif alpha >= -0.10:pts,comment = round(MGMT_PERF_WEIGHT*0.43,2), f"Performance en línea con {etf_ticker} ({alpha*100:+.0f}%)"
        else:               pts,comment = round(MGMT_PERF_WEIGHT*0.14,2), f"Underperformance vs {etf_ticker} ({alpha*100:+.0f}% en 3a)"
        return {"score": pts, "comment": comment, "raw": round(alpha*100,1)}

    except Exception as exc:
        logger.debug("No se pudo calcular performance: %s", exc)
        return {"score": round(MGMT_PERF_WEIGHT*0.5,2), "comment": "Historial insuficiente para comparar vs ETF", "raw": None}


def _score_insider_ownership(info: dict) -> Dict:
    held = _safe(info.get("heldPercentInsiders")) or _safe(info.get("insidersPercentHeld"))
    if held is None:
        return {"score": round(MGMT_INSIDER_WEIGHT*0.33,2), "comment": "Insider ownership no disponible en yfinance", "raw": None}
    pct = held * 100
    if held >= INSIDER_HIGH_PCT:   pts,comment = MGMT_INSIDER_WEIGHT, f"Alto insider ownership ({pct:.1f}%) — alineación directivos-accionistas"
    elif held >= INSIDER_MED_PCT:  pts,comment = round(MGMT_INSIDER_WEIGHT*0.5,2), f"Insider ownership moderado ({pct:.1f}%)"
    else:                          pts,comment = round(MGMT_INSIDER_WEIGHT*0.17,2), f"Bajo insider ownership ({pct:.1f}%) — posible desalineación"
    return {"score": pts, "comment": comment, "raw": round(pct,1)}


# ─── Agente principal ─────────────────────────────────────────────────────────

def run(ticker: str, info: dict, sector: str, industry: str = "", financials: dict = None) -> Dict:
    benchmarks = get_sector_benchmarks(sector, industry=industry)
    if financials is None:
        financials = yfc.get_financials(ticker)

    # MOAT
    roe_r      = _score_roe_moat(_safe(info.get("returnOnEquity")), benchmarks.get("roe"))
    margin_r   = _score_margin_moat(_safe(info.get("profitMargins")), benchmarks.get("net_margin"))
    gross_r    = _score_gross_margin_moat(info, benchmarks)
    intang_r   = _score_intangibles(info)
    consist_r  = _score_earnings_consistency(ticker, financials)

    moat_score = round(min(
        roe_r["score"] + margin_r["score"] + gross_r["score"] + intang_r["score"] + consist_r["score"],
        MOAT_MAX_POINTS
    ), 2)

    moat_detail = [
        {"label": "ROE vs Sector",              "score": roe_r["score"],     "max": MOAT_ROE_WEIGHT,          "comment": roe_r["comment"],     "raw": f"{roe_r['raw']}%"      if roe_r["raw"]     is not None else "N/D"},
        {"label": "Margen Neto vs Sector",      "score": margin_r["score"],  "max": MOAT_MARGIN_WEIGHT,       "comment": margin_r["comment"],  "raw": f"{margin_r['raw']}%"   if margin_r["raw"]  is not None else "N/D"},
        {"label": "Margen Bruto vs Sector",     "score": gross_r["score"],   "max": MOAT_GROSS_MARGIN_WEIGHT, "comment": gross_r["comment"],   "raw": f"{gross_r['raw']}%"    if gross_r["raw"]   is not None else "N/D"},
        {"label": "Activos Intangibles/Total",  "score": intang_r["score"],  "max": MOAT_INTANGIBLES_WEIGHT,  "comment": intang_r["comment"],  "raw": f"{intang_r['raw']}%"   if intang_r["raw"]  is not None else "N/D"},
        {"label": "Consistencia Beneficios",    "score": consist_r["score"], "max": MOAT_CONSISTENCY_WEIGHT,  "comment": consist_r["comment"], "raw": consist_r["raw"] or "N/D"},
    ]

    # GESTIÓN
    tenure_r  = _score_ceo_tenure(info)
    perf_r    = _score_management_performance(ticker, sector, industry)
    insider_r = _score_insider_ownership(info)

    mgmt_score = round(min(
        tenure_r["score"] + perf_r["score"] + insider_r["score"],
        MANAGEMENT_MAX_POINTS
    ), 2)

    management_detail = [
        {"label": f"Antigüedad CEO ({tenure_r.get('ceo_name','N/D')})", "score": tenure_r["score"],  "max": MGMT_TENURE_WEIGHT,  "comment": tenure_r["comment"],  "raw": f"{tenure_r['raw']} años" if tenure_r["raw"] is not None else "N/D"},
        {"label": "Performance Acción vs ETF (3 años)",                 "score": perf_r["score"],    "max": MGMT_PERF_WEIGHT,    "comment": perf_r["comment"],    "raw": f"{perf_r['raw']:+.1f}%"  if perf_r["raw"]  is not None else "N/D"},
        {"label": "Insider Ownership",                                   "score": insider_r["score"], "max": MGMT_INSIDER_WEIGHT, "comment": insider_r["comment"], "raw": f"{insider_r['raw']}%"    if insider_r["raw"] is not None else "N/D"},
    ]

    return {
        "moat_detail":       moat_detail,
        "management_detail": management_detail,
        "moat_score":        moat_score,
        "management_score":  mgmt_score,
        "total_score":       round(moat_score + mgmt_score, 2),
    }
