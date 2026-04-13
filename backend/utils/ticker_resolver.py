"""
ticker_resolver.py — Resolucion de tickers con soporte ampliado de exchanges.

Mejoras:
  - Soporte BME (Bolsa de Madrid): OHLA → prueba OHLA.MC automáticamente
  - Detección robusta de país: campo 'country' + sufijo exchange + mapa ampliado
  - ETF detection: mensaje más útil que sugiere buscar el ticker correcto
  - Mensaje específico para tickers españoles no encontrados
"""
import logging
from typing import Optional, Tuple

import utils.yfinance_client as yfc

logger = logging.getLogger(__name__)

_NON_STOCK_TYPES = {"ETF", "MUTUALFUND", "FUTURE", "INDEX", "CURRENCY", "CRYPTOCURRENCY"}

# ─── Sufijos por exchange ─────────────────────────────────────────────────────
# Se añaden automáticamente si el ticker sin sufijo no se encuentra
_EXCHANGE_SUFFIXES = [
    ".MC",   # Bolsa de Madrid (BME)
    ".L",    # London Stock Exchange
    ".PA",   # Euronext Paris
    ".DE",   # Xetra (Alemania)
    ".MI",   # Borsa Italiana
    ".AS",   # Euronext Amsterdam
    ".BR",   # Euronext Bruselas
    ".LS",   # Euronext Lisboa
    ".VI",   # Bolsa de Viena
    ".ST",   # Nasdaq Stockholm
    ".HE",   # Nasdaq Helsinki
    ".OL",   # Oslo Bors
    ".CO",   # Nasdaq Copenhagen
    ".SW",   # SIX Swiss Exchange
    ".TO",   # Toronto Stock Exchange
    ".AX",   # Australian Securities Exchange
    ".HK",   # Hong Kong
    ".T",    # Tokyo Stock Exchange
    ".KS",   # Korea Exchange
    ".SS",   # Shanghai
    ".SZ",   # Shenzhen
    ".SA",   # B3 (Brasil)
    ".NS",   # NSE India
    ".BO",   # BSE India
]

_EXCHANGE_TO_COUNTRY = {
    "MC": "Spain",     "BME": "Spain",
    "L":  "United Kingdom",
    "PA": "France",
    "DE": "Germany",   "F":  "Germany",  "BE": "Germany",  "HM": "Germany",
    "MI": "Italy",
    "AS": "Netherlands",
    "BR": "Belgium",
    "LS": "Portugal",
    "VI": "Austria",
    "ST": "Sweden",
    "HE": "Finland",
    "OL": "Norway",
    "CO": "Denmark",
    "SW": "Switzerland",
    "VX": "Switzerland",
    "TO": "Canada",    "V": "Canada",
    "AX": "Australia",
    "HK": "Hong Kong",
    "T":  "Japan",
    "KS": "South Korea", "KQ": "South Korea",
    "SS": "China",     "SZ": "China",
    "SA": "Brazil",
    "NS": "India",     "BO": "India",
    "JK": "Indonesia",
    "BK": "Thailand",
    "KL": "Malaysia",
    "IS": "Turkey",
    "TW": "Taiwan",    "TWO": "Taiwan",
    "SG": "Singapore",
    "NZ": "New Zealand",
    "MX": "Mexico",
    "BA": "Argentina",
    "SN": "Chile",
    "LM": "Peru",
}


def _generate_variants(ticker: str) -> list:
    ticker = ticker.upper().strip()
    variants = [ticker]

    # Variantes por caracteres especiales
    if "." in ticker and not any(ticker.endswith(sfx.upper()) for sfx in _EXCHANGE_SUFFIXES):
        variants.append(ticker.replace(".", "-"))
        variants.append(ticker.replace(".", ""))
    if " " in ticker:
        variants.append(ticker.replace(" ", "-"))
        variants.append(ticker.replace(" ", ""))

    # Si el ticker no tiene sufijo de exchange, probar exchanges europeos/mundiales
    # Solo si es corto (≤ 5 chars), para no saturar
    if "." not in ticker and len(ticker) <= 6:
        for sfx in _EXCHANGE_SUFFIXES:
            variants.append(ticker + sfx)

    return list(dict.fromkeys(variants))


def _is_valid_info(info: dict) -> bool:
    if not info:
        return False
    has_name  = bool(info.get("longName") or info.get("shortName"))
    has_price = bool(
        info.get("regularMarketPrice") or
        info.get("currentPrice") or
        info.get("previousClose")
    )
    return bool(has_name or has_price)


def _detect_instrument_type(info: dict) -> str:
    qt = (info.get("quoteType") or "").upper()
    if qt:
        return qt
    if info.get("fundFamily"):
        return "ETF"
    return "EQUITY"


def resolve_ticker(raw_ticker: str) -> Tuple[str, dict]:
    """
    Resuelve un ticker probando variantes.
    Para tickers europeos (ej. OHLA) prueba automáticamente OHLA.MC, OHLA.L, etc.

    Raises ValueError con mensaje útil si falla o si es un ETF/fondo.
    """
    variants = _generate_variants(raw_ticker)
    logger.info("Variantes para '%s': %s", raw_ticker, variants[:8], )

    found_etf_name = None

    for variant in variants:
        info = yfc.get_info(variant)
        if not _is_valid_info(info):
            continue

        instrument_type = _detect_instrument_type(info)
        name = info.get("longName") or info.get("shortName") or variant

        if instrument_type in _NON_STOCK_TYPES:
            # Guardamos el nombre del ETF para el mensaje de error
            if found_etf_name is None:
                found_etf_name = f"{name} ({variant})"
            logger.debug("Ticker '%s' es %s — continuando búsqueda", variant, instrument_type)
            continue   # ← seguimos buscando, no paramos aquí

        # Acción encontrada
        if variant != raw_ticker.upper():
            logger.info("'%s' resuelto como '%s' (%s)", raw_ticker, variant, name)
        return variant, info

    # No se encontró ninguna acción
    if found_etf_name:
        raise ValueError(
            f"El ticker '{raw_ticker}' corresponde al ETF/Fondo: {found_etf_name}. "
            f"Si buscas una empresa, usa su ticker exacto de Yahoo Finance "
            f"(puede incluir sufijo de exchange, ej. 'OHLA.MC', 'VOD.L')."
        )

    raise ValueError(
        f"No se encontraron datos para '{raw_ticker}'. "
        f"Comprueba el ticker en finance.yahoo.com. "
        f"Para acciones europeas añade el sufijo del mercado: "
        f"España (.MC), Londres (.L), París (.PA), Alemania (.DE)."
    )


def get_country(info: dict) -> str:
    """Detecta el país de la empresa con múltiples estrategias."""
    # 1. Campo directo (más fiable)
    country = (info.get("country") or "").strip()
    if country:
        return country

    # 2. Sufijo del exchange en el campo 'exchange'
    exchange = (info.get("exchange") or "").strip()
    suffix = exchange.split(".")[-1] if "." in exchange else exchange
    country_from_exchange = _EXCHANGE_TO_COUNTRY.get(suffix)
    if country_from_exchange:
        return country_from_exchange

    # 3. Sufijo del campo 'symbol' (ej. "OHLA.MC")
    symbol = (info.get("symbol") or "").upper()
    if "." in symbol:
        sym_suffix = symbol.split(".")[-1]
        country_from_symbol = _EXCHANGE_TO_COUNTRY.get(sym_suffix)
        if country_from_symbol:
            return country_from_symbol

    # 4. Campo 'market' (ej. "es_market", "gb_market")
    market = (info.get("market") or "").lower()
    market_country_map = {
        "es_market": "Spain",
        "gb_market": "United Kingdom",
        "de_market": "Germany",
        "fr_market": "France",
        "it_market": "Italy",
        "us_market": "United States",
        "ca_market": "Canada",
        "au_market": "Australia",
        "jp_market": "Japan",
        "cn_market": "China",
        "hk_market": "Hong Kong",
        "br_market": "Brazil",
        "in_market": "India",
    }
    if market in market_country_map:
        return market_country_map[market]

    return "United States"


def get_sector(info: dict) -> str:
    return (info.get("sector") or "").strip() or "default"


def get_industry(info: dict) -> str:
    return (info.get("industry") or "").strip()
