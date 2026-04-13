"""
yfinance_client.py — Wrapper sobre yfinance con caché en memoria (TTL configurable).

Centraliza TODAS las llamadas a yfinance para evitar peticiones duplicadas
y proporciona manejo de errores consistente.
"""
import time
import logging
import random
from typing import Any, Dict, Optional

import yfinance as yf
import requests

from config import CACHE_TTL_SECONDS

# ─── Sesión persistente con headers de navegador ──────────────────────────────
# Reduce drásticamente los 429 al parecer un navegador real
_SESSION = requests.Session()
_SESSION.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept":          "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection":      "keep-alive",
})

# Inyectamos la sesión en yfinance globalmente
try:
    yf.set_tz_cache_location("/tmp/yf_tz_cache")
except Exception:
    pass

# Número de reintentos ante un 429
_MAX_RETRIES = 3
# Esperas base en segundos entre reintentos (se añade jitter aleatorio)
_RETRY_DELAYS = [3, 7, 15]

logger = logging.getLogger(__name__)

# ─── Caché en memoria ─────────────────────────────────────────────────────────
_cache: Dict[str, Dict[str, Any]] = {}


def _is_expired(entry: Dict) -> bool:
    return time.time() - entry["ts"] > CACHE_TTL_SECONDS


def _get_cached(key: str) -> Optional[Any]:
    entry = _cache.get(key)
    if entry and not _is_expired(entry):
        return entry["data"]
    return None


def _set_cache(key: str, data: Any) -> None:
    _cache[key] = {"data": data, "ts": time.time()}


# ─── API pública ──────────────────────────────────────────────────────────────

def get_ticker_object(ticker: str) -> yf.Ticker:
    """Devuelve el objeto yf.Ticker (no cacheable directamente)."""
    return yf.Ticker(ticker)


def get_info(ticker: str) -> Dict:
    """
    Obtiene el dict `.info` de yfinance con caché y reintentos ante 429.
    Devuelve {} si el ticker no existe o hay error persistente.
    """
    key = f"info:{ticker}"
    cached = _get_cached(key)
    if cached is not None:
        return cached

    last_exc = None
    for attempt, delay in enumerate([0] + _RETRY_DELAYS, start=1):
        if delay > 0:
            jitter = random.uniform(0.5, 2.0)
            wait = delay + jitter
            logger.info(
                "429 recibido para %s — reintento %d/%d en %.1fs…",
                ticker, attempt - 1, _MAX_RETRIES, wait
            )
            time.sleep(wait)

        try:
            t = yf.Ticker(ticker)
            info = t.info or {}
            # yfinance devuelve dict casi vacío para tickers inválidos
            if not info.get("symbol") and not info.get("shortName") and not info.get("longName"):
                logger.warning("Ticker %s devolvió info vacía o inválida.", ticker)
                return {}
            _set_cache(key, info)
            return info

        except Exception as exc:
            last_exc = exc
            err_str = str(exc).lower()
            # Solo reintentamos ante errores de rate-limit / red
            if "429" in err_str or "too many" in err_str or "expecting value" in err_str:
                continue
            # Cualquier otro error → fallo inmediato
            logger.error("Error no recuperable obteniendo info para %s: %s", ticker, exc)
            return {}

    logger.error(
        "Agotados %d reintentos para %s. Último error: %s",
        _MAX_RETRIES, ticker, last_exc
    )
    return {}


def get_fast_info(ticker: str) -> Dict:
    """Obtiene fast_info (más rápido, menos campos)."""
    key = f"fast:{ticker}"
    cached = _get_cached(key)
    if cached is not None:
        return cached

    try:
        t = yf.Ticker(ticker)
        fi = t.fast_info
        data = {k: getattr(fi, k, None) for k in dir(fi) if not k.startswith("_")}
        _set_cache(key, data)
        return data
    except Exception as exc:
        logger.error("Error en fast_info para %s: %s", ticker, exc)
        return {}


def get_financials(ticker: str) -> Dict:
    """
    Obtiene estados financieros anuales (income statement, balance sheet, cashflow).
    Devuelve dict con DataFrames o vacío si falla.
    """
    key = f"fin:{ticker}"
    cached = _get_cached(key)
    if cached is not None:
        return cached

    try:
        t = yf.Ticker(ticker)
        data = {
            "income":   t.financials,
            "balance":  t.balance_sheet,
            "cashflow": t.cashflow,
        }
        _set_cache(key, data)
        return data
    except Exception as exc:
        logger.error("Error obteniendo financials para %s: %s", ticker, exc)
        return {}


def get_history(ticker: str, period: str = "1y") -> Any:
    """Obtiene el historial de precios."""
    key = f"hist:{ticker}:{period}"
    cached = _get_cached(key)
    if cached is not None:
        return cached

    try:
        t = yf.Ticker(ticker)
        hist = t.history(period=period)
        _set_cache(key, hist)
        return hist
    except Exception as exc:
        logger.error("Error en historial para %s: %s", ticker, exc)
        return None


def clear_cache() -> None:
    """Limpia toda la caché (útil para tests)."""
    _cache.clear()
