import csv
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from typing import Any, Dict, List

from flask import Flask, jsonify, render_template, request
from flask_cors import CORS

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SRC_DIR, ".."))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from LLM.base_llm import (  # noqa: E402
    DEFAULT_CORPUS_DIR,
    DEFAULT_DATOS_DIR,
    DEFAULT_FAISS_DIR,
    MODELOS_PREFERIDOS,
    configurar_api_gemini,
    construir_base_desde_corpus,
    cargar_base_conocimiento,
    listar_documentos_corpus,
    obtener_modelo_disponible,
    responder_con_gemini,
)

R_SCRIPT_PATH = os.path.join(PROJECT_ROOT, "r_engine", "km_ga_trenes.R")
DATOS_DIR = DEFAULT_DATOS_DIR
RESUMEN_JSON_PATH = os.path.join(DATOS_DIR, "horarios_resumen.json")
PREFERENCIAS_CSV_PATH = os.path.join(PROJECT_ROOT, "preferencias_usuario.csv")

PREFERENCIAS_HEADERS = [
    "fecha_hora",
    "id_alternativa_a",
    "semilla_a",
    "makespan_a",
    "id_alternativa_b",
    "semilla_b",
    "makespan_b",
    "eleccion",
    "observacion",
]
ELECCIONES_VALIDAS = {"Alternativa A", "Alternativa B", "Indiferencia"}

app = Flask(
    __name__,
    template_folder=os.path.join(SRC_DIR, "templates"),
    static_folder=os.path.join(SRC_DIR, "static"),
)
CORS(app)

_LOCK = threading.Lock()
_VECTORSTORE = None
_EMBEDDING_MODEL = None
_ARCHIVOS_INDEXADOS: List[str] = []


def ejecutar_motor_r(semilla_a: int = 123, semilla_b: int = 456) -> subprocess.CompletedProcess:
    """Ejecuta el motor en R para generar Horario A (Instancia A), Horario B (Instancia B), CSVs, JSON y Gantts."""
    if not os.path.isfile(R_SCRIPT_PATH):
        raise FileNotFoundError(f"No se encontró el script R en {R_SCRIPT_PATH}")

    cmd = [
        "Rscript",
        R_SCRIPT_PATH,
        "--semillaA",
        str(semilla_a),
        "--semillaB",
        str(semilla_b),
        "--root",
        PROJECT_ROOT,
    ]
    resultado = subprocess.run(
        cmd,
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if resultado.returncode != 0:
        raise RuntimeError(
            f"Error al ejecutar Rscript (código {resultado.returncode}): "
            f"{resultado.stderr or resultado.stdout}"
        )
    return resultado


def cargar_resumen_horarios() -> Dict[str, Any]:
    """Lee datos/horarios_resumen.json."""
    with open(RESUMEN_JSON_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def inicializar_sistema(forzar_r: bool = False, forzar_faiss: bool = False) -> None:
    """Asegura CSV/JSON generados en R e índice FAISS actualizado leyendo datos/ directamente."""
    global _VECTORSTORE, _EMBEDDING_MODEL, _ARCHIVOS_INDEXADOS

    requiere_r = forzar_r or any(
        not os.path.isfile(p)
        for p in [
            RESUMEN_JSON_PATH,
            os.path.join(DATOS_DIR, "horario_A.csv"),
            os.path.join(DATOS_DIR, "horario_B.csv"),
            os.path.join(SRC_DIR, "static", "images", "gantt_comparativo.png"),
        ]
    )

    # Si el JSON es de una versión anterior (sin instancia_B o tiempos_muertos), regenerar automáticamente
    if not requiere_r:
        try:
            res_actual = cargar_resumen_horarios()
            if (
                "instancia_B" not in res_actual
                or "tiempos_muertos" not in res_actual.get("alternativa_A", {})
                or "tiempos_por_ruta_tren" not in res_actual.get("alternativa_A", {})
            ):
                requiere_r = True
        except Exception:
            requiere_r = True

    with _LOCK:
        if requiere_r:
            ejecutar_motor_r(123, 456)
            forzar_faiss = True

        if forzar_faiss or _VECTORSTORE is None:
            if forzar_faiss:
                _VECTORSTORE, _EMBEDDING_MODEL, _ARCHIVOS_INDEXADOS = construir_base_desde_corpus(
                    corpus_dir=DEFAULT_CORPUS_DIR,
                    faiss_dir=DEFAULT_FAISS_DIR,
                    datos_dir=DATOS_DIR,
                )
            else:
                _VECTORSTORE, _EMBEDDING_MODEL, _ARCHIVOS_INDEXADOS = cargar_base_conocimiento(
                    corpus_dir=DEFAULT_CORPUS_DIR,
                    faiss_dir=DEFAULT_FAISS_DIR,
                    datos_dir=DATOS_DIR,
                )


def leer_preferencias_csv() -> List[Dict[str, str]]:
    """Lee el historial de preferencias desde preferencias_usuario.csv."""
    if not os.path.isfile(PREFERENCIAS_CSV_PATH):
        return []
    with open(PREFERENCIAS_CSV_PATH, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        filas = list(reader)
    filas.reverse()
    return filas


def registrar_preferencia_csv(eleccion: str, observacion: str = "") -> Dict[str, Any]:
    """Guarda una nueva fila en preferencias_usuario.csv usando los horarios vigentes."""
    inicializar_sistema()
    resumen = cargar_resumen_horarios()
    alt_a = resumen["alternativa_A"]
    alt_b = resumen["alternativa_B"]

    registro = {
        "fecha_hora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "id_alternativa_a": str(alt_a.get("id", f"ALT-A-S{alt_a['semilla']}")),
        "semilla_a": str(alt_a["semilla"]),
        "makespan_a": str(alt_a["makespan"]),
        "id_alternativa_b": str(alt_b.get("id", f"ALT-B-S{alt_b['semilla']}")),
        "semilla_b": str(alt_b["semilla"]),
        "makespan_b": str(alt_b["makespan"]),
        "eleccion": eleccion,
        "observacion": observacion.strip(),
    }

    with _LOCK:
        archivo_nuevo = not os.path.isfile(PREFERENCIAS_CSV_PATH) or os.path.getsize(PREFERENCIAS_CSV_PATH) == 0
        with open(PREFERENCIAS_CSV_PATH, "a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=PREFERENCIAS_HEADERS)
            if archivo_nuevo:
                writer.writeheader()
            writer.writerow(registro)

    return registro


@app.after_request
def deshabilitar_cache_dinamico(response):
    if request.path.startswith("/static/images/") or request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/estado", methods=["GET"])
def api_estado():
    try:
        inicializar_sistema()
        resumen = cargar_resumen_horarios()
        api_ok = configurar_api_gemini()
        try:
            modelo_activo = obtener_modelo_disponible() if api_ok else MODELOS_PREFERIDOS[0]
        except Exception:
            modelo_activo = MODELOS_PREFERIDOS[0]

        ts = int(time.time() * 1000)
        return jsonify({
            "ok": True,
            "resumen": resumen,
            "documentos_corpus": listar_documentos_corpus(DEFAULT_CORPUS_DIR, DATOS_DIR),
            "archivos_indexados": _ARCHIVOS_INDEXADOS,
            "gemini": {
                "api_key_configurada": api_ok,
                "modelo": modelo_activo,
            },
            "gantt_urls": {
                "comparativo": f"/static/images/gantt_comparativo.png?t={ts}",
                "alternativa_A": f"/static/images/gantt_A.png?t={ts}",
                "alternativa_B": f"/static/images/gantt_B.png?t={ts}",
            },
        })
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/ejecutar_kmga", methods=["POST"])
def api_ejecutar_kmga():
    data = request.get_json(silent=True) or {}
    try:
        semilla_a = int(data.get("semilla_a", 123))
        semilla_b = int(data.get("semilla_b", 456))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Las semillas deben ser números enteros positivos."}), 400

    if semilla_a <= 0 or semilla_b <= 0:
        return jsonify({"ok": False, "error": "Las semillas deben ser mayores que cero."}), 400

    try:
        global _VECTORSTORE, _EMBEDDING_MODEL, _ARCHIVOS_INDEXADOS
        with _LOCK:
            proc = ejecutar_motor_r(semilla_a, semilla_b)
            _VECTORSTORE, _EMBEDDING_MODEL, _ARCHIVOS_INDEXADOS = construir_base_desde_corpus(
                corpus_dir=DEFAULT_CORPUS_DIR,
                faiss_dir=DEFAULT_FAISS_DIR,
                datos_dir=DATOS_DIR,
            )

        resumen = cargar_resumen_horarios()
        ts = int(time.time() * 1000)
        return jsonify({
            "ok": True,
            "mensaje": "Horarios A y B regenerados en R y reindexados en FAISS desde datos/ (CSV y JSON).",
            "log_r": proc.stdout.strip(),
            "resumen": resumen,
            "documentos_corpus": listar_documentos_corpus(DEFAULT_CORPUS_DIR, DATOS_DIR),
            "gantt_urls": {
                "comparativo": f"/static/images/gantt_comparativo.png?t={ts}",
                "alternativa_A": f"/static/images/gantt_A.png?t={ts}",
                "alternativa_B": f"/static/images/gantt_B.png?t={ts}",
            },
            "timestamp": ts,
        })
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/chat", methods=["POST"])
def api_chat():
    data = request.get_json(silent=True) or {}
    pregunta = (data.get("pregunta") or data.get("mensaje") or "").strip()

    if not pregunta:
        return jsonify({"ok": False, "error": "La pregunta no puede estar vacía."}), 400

    try:
        inicializar_sistema()
        with _LOCK:
            vs = _VECTORSTORE
            emb = _EMBEDDING_MODEL

        resultado = responder_con_gemini(
            pregunta=pregunta,
            vectorstore=vs,
            embedding_model=emb,
        )
        status_code = 200 if resultado.get("ok") else 502
        return jsonify(resultado), status_code
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc), "respuesta": str(exc)}), 500


@app.route("/api/preferencias", methods=["GET", "POST"])
def api_preferencias():
    if request.method == "GET":
        try:
            return jsonify({"ok": True, "preferencias": leer_preferencias_csv()})
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500

    data = request.get_json(silent=True) or {}
    eleccion = (data.get("eleccion") or "").strip()
    observacion = (data.get("observacion") or "").strip()

    if eleccion not in ELECCIONES_VALIDAS:
        return jsonify({
            "ok": False,
            "error": "Elección inválida. Debe ser 'Alternativa A', 'Alternativa B' o 'Indiferencia'.",
        }), 400

    try:
        registro = registrar_preferencia_csv(eleccion=eleccion, observacion=observacion)
        return jsonify({
            "ok": True,
            "registro": registro,
            "preferencias": leer_preferencias_csv(),
        }), 201
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


if __name__ == "__main__":
    inicializar_sistema()
    port = int(os.getenv("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=False)
