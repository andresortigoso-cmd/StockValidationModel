"""
app.py — Punto de entrada Flask.

Rutas:
  GET  /              → Sirve el frontend (index.html)
  POST /api/analyze   → Analiza un ticker y devuelve JSON
  GET  /api/health    → Health check
"""
import logging
import os
import sys

# Asegura que el directorio backend esté en sys.path
sys.path.insert(0, os.path.dirname(__file__))

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

from config import DEBUG, HOST, PORT
from agents.scoring_engine import analyze

# ─── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.DEBUG if DEBUG else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# ─── Flask app ────────────────────────────────────────────────────────────────
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path="")
CORS(app)   # Permite peticiones cross-origin (útil en desarrollo)


# ─── Rutas ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    """Sirve el frontend."""
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "version": "1.0.0"})


@app.route("/api/analyze", methods=["POST"])
def analyze_ticker():
    """
    Endpoint principal de análisis.

    Body JSON: {"ticker": "AAPL"}

    Response JSON: ver scoring_engine.analyze()
    """
    body = request.get_json(silent=True) or {}
    raw_ticker = (body.get("ticker") or "").strip().upper()

    if not raw_ticker:
        return jsonify({"error": "El campo 'ticker' es obligatorio."}), 400

    # Sanitizar: solo letras, números, puntos, guiones
    import re
    if not re.match(r'^[A-Z0-9.\-]{1,20}$', raw_ticker):
        return jsonify({"error": f"Ticker inválido: '{raw_ticker}'."}), 400

    logger.info("Solicitud de análisis: %s", raw_ticker)

    try:
        result = analyze(raw_ticker)
        return jsonify(result)
    except ValueError as exc:
        logger.warning("Ticker no encontrado: %s — %s", raw_ticker, exc)
        return jsonify({"error": str(exc)}), 404
    except Exception as exc:
        logger.exception("Error inesperado al analizar %s", raw_ticker)
        return jsonify({"error": "Error interno del servidor. Inténtalo de nuevo."}), 500


# ─── Arranque ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    logger.info("🚀 Stock Analyzer arrancando en http://%s:%d", HOST, PORT)
    app.run(host=HOST, port=PORT, debug=DEBUG)
