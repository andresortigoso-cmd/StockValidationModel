"""
etf_comparator.py — Benchmark de dos niveles: industria > sector > default.

Flujo de resolucion del ETF:
  1. Busca por industry (ej. "Marine Shipping" → SEA)
  2. Si no hay match, busca por sector (ej. "Industrials" → XLI)
  3. Si tampoco, usa SPY como fallback

Esto evita comparar GSL (PER ~4) contra XLI (PER ~20).
Con el mapa de industria, GSL se compara contra SEA (PER ~6-8).
"""
import json
import logging
import os
from typing import Dict, Optional, Tuple

import utils.yfinance_client as yfc

logger = logging.getLogger(__name__)

_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")

def _load_json(filename):
    filepath = os.path.join(_DATA_DIR, filename)
    if not os.path.exists(filepath):
        logger.warning("Archivo %s no encontrado, usando diccionario vacío", filename)
        return {}
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)

# Cargar mapeo de ETFs
_etf_map_raw = _load_json("sector_etf_map.json")

# El JSON actual es plano: {"Technology": "XLK", "Shipping": "SEA", ...}
# Lo tratamos como un mapa unificado para búsqueda por industria/sector
_industry_etf_map = {}
_sector_etf_map = {}

# Separar claves específicas de industria vs sector general
# Las industrias suelen ser más específicas (Shipping, Transportation)
_industry_keys = {"Transportation", "Shipping", "Marine Shipping"}

for key, value in _etf_map_raw.items():
    if key in _industry_keys or key not in ["default"]:
        # Si es una industria conocida o no es un sector estándar
        if key in _industry_keys:
            _industry_etf_map[key] = value
        else:
            _sector_etf_map[key] = value

# Asegurar que default esté en sector
if "default" in _etf_map_raw:
    _sector_etf_map["default"] = _etf_map_raw["default"]

_metric_weights = _load_json("metric_weights.json")
_sector_benchmarks = _metric_weights.get("sector_benchmarks", {})
_industry_benchmarks = _metric_weights.get("industry_benchmarks", {})


def _safe_float(value) -> Optional[float]:
    try:
        v = float(value)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


# ─── Resolucion de ETF de referencia ─────────────────────────────────────────

def get_etf_for_industry_sector(industry: str = "", sector: str = "") -> Tuple[str, str]:
    """
    Devuelve (etf_ticker, nivel_usado) donde nivel_usado es
    'industry', 'sector' o 'default'.

    Ejemplo:
      get_etf_for_industry_sector("Marine Shipping", "Industrials")
      → ("SEA", "industry")

      get_etf_for_industry_sector("Farm Machinery", "Industrials")
      → ("XLI", "sector")
    """
    # Nivel 1: industria exacta
    if industry:
        etf = _industry_etf_map.get(industry)
        if etf:
            logger.info("ETF resuelto por industria: '%s' → %s", industry, etf)
            return etf, "industry"

        # Busqueda parcial: "Marine Shipping & Transport" matchea "Marine Shipping"
        industry_lower = industry.lower()
        for key, val in _industry_etf_map.items():
            if key.lower() in industry_lower or industry_lower in key.lower():
                logger.info("ETF resuelto por industria (parcial): '%s' ~ '%s' → %s", industry, key, val)
                return val, "industry"

    # Nivel 2: sector
    if sector:
        etf = _sector_etf_map.get(sector)
        if etf:
            logger.info("ETF resuelto por sector: '%s' → %s", sector, etf)
            return etf, "sector"

    # Nivel 3: default
    default_etf = _sector_etf_map.get("default", "SPY")
    logger.warning("Sin ETF para industry='%s' sector='%s' → usando %s", industry, sector, default_etf)
    return default_etf, "default"


# Mantener compatibilidad con codigo existente
def get_etf_for_sector(sector: str) -> str:
    etf, _ = get_etf_for_industry_sector(sector=sector)
    return etf


# ─── Benchmarks de referencia ─────────────────────────────────────────────────

def get_sector_benchmarks(sector: str, industry: str = "") -> Dict[str, Optional[float]]:
    """
    Devuelve las metricas de referencia. Jerarquía de prioridad:
      1. Datos live del ETF de industria (más granular y actual)
      2. Benchmarks estáticos por industria (industry_benchmarks en JSON)
      3. Benchmarks estáticos por sector   (sector_benchmarks en JSON)
      4. Default

    Ejemplo para GSL (Marine Shipping / Industrials):
      - ETF resuelto: SEA (por industria)
      - Static fallback: industry_benchmarks["Marine Shipping"] → PER ~6x
      - NO usa Industrials (PER ~20x) que distorsionaría el análisis
    """
    etf_ticker, resolution_level = get_etf_for_industry_sector(industry, sector)

    # Base: primero industria estática, luego sector, luego default
    industry_static = _industry_benchmarks.get(industry, {})
    sector_static = _sector_benchmarks.get(sector) or _sector_benchmarks.get("default", {})

    # Combinar: industria tiene prioridad sobre sector
    static = {**sector_static, **industry_static}

    # Enriquecer con datos live del ETF (máxima prioridad si son válidos)
    live = _get_etf_live_metrics(etf_ticker)
    merged = {**static, **{k: v for k, v in live.items() if v is not None}}

    logger.debug(
        "Benchmarks sector='%s' industry='%s': ETF=%s (via %s). Live: %s",
        sector, industry, etf_ticker, resolution_level,
        {k: f"{v:.1f}" for k, v in live.items()} if live else "ninguno"
    )

    return merged


def _get_etf_live_metrics(etf_ticker: str) -> Dict[str, Optional[float]]:
    """
    Extrae metricas del ETF via yfinance.
    Los ETFs exponen trailingPE, priceToBook y priceToSalesTrailingTwelveMonths.
    """
    try:
        info = yfc.get_info(etf_ticker)
        if not info:
            return {}

        result: Dict[str, Optional[float]] = {}

        result["per"] = _safe_float(info.get("trailingPE"))
        result["pb"] = _safe_float(info.get("priceToBook"))
        result["ps"] = _safe_float(info.get("priceToSalesTrailingTwelveMonths"))

        # Filtrar valores absurdos
        if result.get("per") and (result["per"] < 0 or result["per"] > 500):
            result["per"] = None

        cleaned = {k: v for k, v in result.items() if v is not None}
        if cleaned:
            logger.info("ETF %s metricas live: %s", etf_ticker, {k: f"{v:.1f}" for k, v in cleaned.items()})
        return cleaned

    except Exception as exc:
        logger.warning("No se pudo obtener metricas live del ETF %s: %s", etf_ticker, exc)
        return {}
