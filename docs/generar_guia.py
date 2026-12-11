import html
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Dict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import weasyprint

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = PROJECT_ROOT / "docs"
IMG_DIR = DOCS_DIR / "img"
PDF_OUT = DOCS_DIR / "Guia_Estudio_Proyecto_T4.pdf"


def extraer_lineas_r(ruta: Path) -> Dict[str, int]:
    """Extrae líneas de definición de funciones en R."""
    lineas: Dict[str, int] = {}
    pat = re.compile(r"^\s*([A-Za-z_.][A-Za-z0-9_.]*)\s*<-\s*function\s*\(")
    with ruta.open("r", encoding="utf-8") as f:
        for idx, line in enumerate(f, start=1):
            m = pat.match(line)
            if m:
                lineas[m.group(1)] = idx
    return lineas


def extraer_lineas_py(ruta: Path) -> Dict[str, int]:
    """Extrae líneas de funciones def y rutas @app.route en Python."""
    lineas: Dict[str, int] = {}
    pat_def = re.compile(r"^def\s+(\w+)\s*\(")
    pat_cls = re.compile(r"^class\s+(\w+)")
    pat_route = re.compile(r'^@app\.route\("([^"]+)"')
    with ruta.open("r", encoding="utf-8") as f:
        for idx, line in enumerate(f, start=1):
            m_def = pat_def.match(line)
            if m_def:
                lineas[m_def.group(1)] = idx
            m_cls = pat_cls.match(line)
            if m_cls:
                lineas[f"class:{m_cls.group(1)}"] = idx
            m_rt = pat_route.match(line)
            if m_rt:
                lineas[f"route:{m_rt.group(1)}"] = idx
    return lineas


def extraer_lineas_js(ruta: Path) -> Dict[str, int]:
    """Extrae líneas de funciones en JS."""
    lineas: Dict[str, int] = {}
    pat = re.compile(r"^\s*(?:async\s+)?function\s+(\w+)\s*\(")
    with ruta.open("r", encoding="utf-8") as f:
        for idx, line in enumerate(f, start=1):
            m = pat.match(line)
            if m:
                lineas[m.group(1)] = idx
    return lineas


# ---------------------------------------------------------------------------
# GENERACIÓN DE DIAGRAMAS CON MATPLOTLIB
# ---------------------------------------------------------------------------
def _caja(ax, x, y, w, h, texto, fc="#eef2ff", ec="#1e3a8a", tc="#0f172a", fs=8.5, bold=True):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.015,rounding_size=0.02",
        facecolor=fc, edgecolor=ec, linewidth=1.4,
    )
    ax.add_patch(patch)
    ax.text(
        x + w / 2, y + h / 2, texto,
        ha="center", va="center", fontsize=fs,
        fontweight="bold" if bold else "normal",
        color=tc, family="DejaVu Sans",
    )


def _flecha(ax, x1, y1, x2, y2, label="", color="#334155", rad=0.0, lx=None, ly=None):
    ax.annotate(
        "",
        xy=(x2, y2), xytext=(x1, y1),
        arrowprops=dict(
            arrowstyle="-|>", color=color, lw=1.4,
            connectionstyle=f"arc3,rad={rad}",
            shrinkA=2, shrinkB=2,
        ),
    )
    if label:
        tx = lx if lx is not None else (x1 + x2) / 2
        ty = ly if ly is not None else (y1 + y2) / 2 + 0.018
        ax.text(
            tx, ty, label, ha="center", va="center",
            fontsize=7.3, color="#1e293b", family="DejaVu Sans",
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.88),
        )


def generar_diagrama_1_arquitectura(out_path: Path):
    fig, ax = plt.subplots(figsize=(10.5, 5.4), dpi=180)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.96, "Arquitectura Unificada en Capas — Proyecto T4", ha="center", va="center",
            fontsize=12, fontweight="bold", color="#0f2942", family="DejaVu Sans")

    # Capa 1: Motor R
    _caja(ax, 0.03, 0.62, 0.25, 0.25,
          "1. Motor Combinatorio (R)\nr_engine/km_ga_trenes.R\n\n• Alt A: Inst. A + KM-GA 60/40\n• Alt B: Inst. B + GA Aleatorio\n• Validador + Tiempos Muertos",
          fc="#dbeafe", ec="#1d4ed8", fs=8.0)

    # Capa 2: Artefactos en disco
    _caja(ax, 0.03, 0.22, 0.25, 0.28,
          "2. Datos y Corpus\ndatos/*.csv, horarios_resumen.json\ncorpus/corpus_red_ferroviaria.md\nsrc/static/images/gantt_*.png\npreferencias_usuario.csv",
          fc="#fef3c7", ec="#b45309", fs=7.8)

    # Capa 3: Backend Flask
    _caja(ax, 0.36, 0.56, 0.28, 0.31,
          "3. Backend Unificado (Python)\nsrc/app.py (Flask 3.1.2)\n\n• Puente subprocess -> Rscript\n• API REST (/api/estado, /api/chat,\n  /api/ejecutar_kmga, /api/preferencias)\n• Threading Lock + Jinja2",
          fc="#e0f2fe", ec="#0369a1", fs=7.9)

    # Capa 4: Motor RAG-LLM
    _caja(ax, 0.36, 0.14, 0.28, 0.31,
          "4. Motor RAG-LLM\nsrc/LLM/base_llm.py\n\n• Embeddings all-MiniLM-L6-v2\n• FAISS (src/LLM/faiss_index/)\n• System Prompt (7 reglas)\n• API Gemini (.env GEMINI_API_KEY)",
          fc="#dcfce7", ec="#15803d", fs=7.9)

    # Capa 5: Navegador Frontend
    _caja(ax, 0.72, 0.30, 0.25, 0.54,
          "5. Interfaz Web (Navegador)\nsrc/templates/index.html\nsrc/static/js/app.js\nsrc/static/css/styles.css\n\n• Red A-R1-B-R2-C-R3-D\n• Tablas Instancias A/B y Horarios\n• Gantt SVG + Tiempos Muertos\n• Chat RAG con citas exactas\n• Registro de Preferencias",
          fc="#f3e8ff", ec="#6d28d9", fs=7.9)

    # Flechas
    _flecha(ax, 0.155, 0.62, 0.155, 0.50, "Exporta")
    _flecha(ax, 0.36, 0.74, 0.28, 0.74, "subprocess\nRscript", lx=0.32, ly=0.79)
    _flecha(ax, 0.28, 0.30, 0.36, 0.30, "Indexa\nCSV/JSON/MD", lx=0.32, ly=0.35)
    _flecha(ax, 0.28, 0.43, 0.36, 0.63, "Lee JSON/CSV", rad=-0.1, lx=0.31, ly=0.55)
    _flecha(ax, 0.50, 0.56, 0.50, 0.45, "Consulta\nRAG")
    _flecha(ax, 0.64, 0.70, 0.72, 0.64, "HTML / JSON", lx=0.68, ly=0.71)
    _flecha(ax, 0.72, 0.54, 0.64, 0.60, "Fetch API\nREST", lx=0.68, ly=0.52)

    fig.tight_layout()
    fig.savefig(out_path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def generar_diagrama_2_flujo_kmga(out_path: Path):
    fig, ax = plt.subplots(figsize=(10.5, 6.0), dpi=180)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.96, "Flujo Evolutivo del Motor KM-GA / GA Base (ejecutar_kmga)", ha="center", va="center",
            fontsize=11.5, fontweight="bold", color="#0f2942", family="DejaVu Sans")

    _caja(ax, 0.04, 0.77, 0.28, 0.13,
          "1. Población Inicial P (N=20)\nAlt A: 60% aleat. + 40% K-Means(k=2)+STPT\nAlt B: 100% aleatoria (GA Base)",
          fc="#dbeafe", ec="#1d4ed8", fs=7.7)
    _caja(ax, 0.37, 0.77, 0.26, 0.13,
          "2. Decodificar y Evaluar P\ndecodificar_evaluar()\nManejo explícito de 0 de relleno",
          fc="#e0f2fe", ec="#0369a1", fs=7.8)
    _caja(ax, 0.68, 0.77, 0.28, 0.13,
          "3. Mejor Histórico inicial\nGuardar C*, S*, Cmax*\nHistorial gen = 0",
          fc="#dcfce7", ec="#15803d", fs=7.8)

    _caja(ax, 0.68, 0.52, 0.28, 0.14,
          "4. Fitness y Torneo (k=3)\nfit = max(Cmax) - Cmax + 1\nSeleccionar N=20 ganadores",
          fc="#fef3c7", ec="#b45309", fs=7.8)
    _caja(ax, 0.36, 0.52, 0.27, 0.14,
          "5. Cruce PMX Fila por Fila\n~95% hijos (18) + clones (2)\nNueva población P'",
          fc="#fef3c7", ec="#b45309", fs=7.8)
    _caja(ax, 0.04, 0.52, 0.27, 0.14,
          "6. Mutación Progresiva P'\nrho_g: 0.02 -> 0.05 según g/G\nSwap o Inversión por fila",
          fc="#fef3c7", ec="#b45309", fs=7.8)

    _caja(ax, 0.04, 0.28, 0.27, 0.14,
          "7. Evaluar P' y Elitismo\nSi Cmax* < peor(P'),\nsustituir peor(P') por C*",
          fc="#f3e8ff", ec="#6d28d9", fs=7.8)
    _caja(ax, 0.36, 0.28, 0.27, 0.14,
          "8. Actualizar C* y P <- P'\nSi min(P') < Cmax*,\nactualizar C*, S*, Cmax*",
          fc="#f3e8ff", ec="#6d28d9", fs=7.8)
    _caja(ax, 0.68, 0.28, 0.28, 0.14,
          "9. ¿g < G (50)?\nSí: siguiente generación\nNo: salir del ciclo",
          fc="#fee2e2", ec="#b91c1c", fs=7.8)

    _caja(ax, 0.20, 0.05, 0.60, 0.14,
          "10. Post-procesamiento y Exportación (ejecutar_y_exportar)\nvalidar_horario() (4 criterios) + calcular_tiempos_muertos() + calcular_tiempos_por_ruta_tren()\nControl de semillas (B != A) -> CSV, JSON y PNGs de Gantt",
          fc="#dcfce7", ec="#15803d", fs=7.9)

    _flecha(ax, 0.32, 0.835, 0.37, 0.835)
    _flecha(ax, 0.63, 0.835, 0.68, 0.835)
    _flecha(ax, 0.82, 0.77, 0.82, 0.66)
    _flecha(ax, 0.68, 0.59, 0.63, 0.59)
    _flecha(ax, 0.36, 0.59, 0.31, 0.59)
    _flecha(ax, 0.175, 0.52, 0.175, 0.42)
    _flecha(ax, 0.31, 0.35, 0.36, 0.35)
    _flecha(ax, 0.63, 0.35, 0.68, 0.35)
    _flecha(ax, 0.82, 0.42, 0.82, 0.52, "Sí (g+1)", lx=0.87, ly=0.47)
    _flecha(ax, 0.76, 0.28, 0.60, 0.19, "No (fin)", lx=0.71, ly=0.22)

    fig.tight_layout()
    fig.savefig(out_path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def generar_diagrama_3_rag(out_path: Path):
    fig, ax = plt.subplots(figsize=(10.5, 4.8), dpi=180)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.95, "Pipeline RAG-LLM (src/LLM/base_llm.py)", ha="center", va="center",
            fontsize=11.5, fontweight="bold", color="#0f2942", family="DejaVu Sans")

    # Fila superior: Indexación
    ax.text(0.03, 0.86, "FASE DE INDEXACIÓN (construir_base_desde_corpus)", fontsize=8.5, fontweight="bold", color="#1e3a8a")
    _caja(ax, 0.03, 0.60, 0.21, 0.22,
          "Fuentes\ndatos/horario_A.csv\ndatos/horario_B.csv\ndatos/horarios_resumen.json\ncorpus_red_ferroviaria.md",
          fc="#fef3c7", ec="#b45309", fs=7.3)
    _caja(ax, 0.28, 0.60, 0.21, 0.22,
          "Lectura y Formateo\nleer_archivo_corpus()\n_formatear_json_para_rag()\n(5 secciones semánticas)",
          fc="#dbeafe", ec="#1d4ed8", fs=7.5)
    _caja(ax, 0.53, 0.60, 0.20, 0.22,
          "Chunking + Metadata\nTextSplitter\nchunk_size = 1400\nchunk_overlap = 180\nmetadata={source}",
          fc="#e0f2fe", ec="#0369a1", fs=7.5)
    _caja(ax, 0.77, 0.60, 0.20, 0.22,
          "Embeddings + FAISS\nall-MiniLM-L6-v2\nFAISS.from_documents()\nsrc/LLM/faiss_index/",
          fc="#dcfce7", ec="#15803d", fs=7.5)

    _flecha(ax, 0.24, 0.71, 0.28, 0.71)
    _flecha(ax, 0.49, 0.71, 0.53, 0.71)
    _flecha(ax, 0.73, 0.71, 0.77, 0.71)

    # Fila inferior: Consulta
    ax.text(0.03, 0.45, "FASE DE CONSULTA (responder_con_gemini)", fontsize=8.5, fontweight="bold", color="#065f46")
    _caja(ax, 0.03, 0.14, 0.19, 0.24,
          "Pregunta Usuario\nPOST /api/chat\nembed_query()",
          fc="#f3e8ff", ec="#6d28d9", fs=7.7)
    _caja(ax, 0.26, 0.14, 0.22, 0.24,
          "Búsqueda Vectorial\nbuscar_contexto()\ntop_k = 16, max = 24000\nPrefija [Fuente: archivo]",
          fc="#dcfce7", ec="#15803d", fs=7.4)
    _caja(ax, 0.52, 0.14, 0.23, 0.24,
          "Prompt + Gemini API\nSYSTEM_PROMPT_FERROVIARIO\n(7 reglas, temp = 0.0)\ngemini-3.5-flash-lite",
          fc="#dbeafe", ec="#1d4ed8", fs=7.4)
    _caja(ax, 0.79, 0.14, 0.18, 0.24,
          "Respuesta en UI\nTexto verificado\n+ etiquetas de fuente\n(sin recomendar)",
          fc="#f3e8ff", ec="#6d28d9", fs=7.5)

    _flecha(ax, 0.22, 0.26, 0.26, 0.26)
    _flecha(ax, 0.48, 0.26, 0.52, 0.26)
    _flecha(ax, 0.75, 0.26, 0.79, 0.26)
    _flecha(ax, 0.87, 0.60, 0.37, 0.38, "similarity_search_by_vector", rad=0.14, lx=0.63, ly=0.50)

    fig.tight_layout()
    fig.savefig(out_path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def generar_diagrama_4_secuencia(out_path: Path):
    fig, ax = plt.subplots(figsize=(10.5, 5.5), dpi=180)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.96, "Secuencia General: Desde la Ejecución hasta la Visualización e Interacción",
            ha="center", va="center", fontsize=11.3, fontweight="bold", color="#0f2942", family="DejaVu Sans")

    actores = [
        (0.10, "Usuario / Fish\n(./ejecutar.fish)"),
        (0.32, "Flask Backend\n(src/app.py)"),
        (0.54, "Motor R\n(km_ga_trenes.R)"),
        (0.74, "FAISS + Gemini\n(base_llm.py)"),
        (0.91, "Navegador\n(index.html + app.js)"),
    ]
    for x, nom in actores:
        _caja(ax, x - 0.08, 0.83, 0.16, 0.09, nom, fc="#0f2942", ec="#0f2942", tc="#ffffff", fs=7.3)
        ax.plot([x, x], [0.06, 0.83], color="#94a3b8", linestyle="--", lw=1.0, zorder=0)

    pasos = [
        (0.76, 0.10, 0.32, "1. .venv/bin/python src/app.py"),
        (0.68, 0.32, 0.54, "2. inicializar_sistema() -> Rscript (si falta/viejo)"),
        (0.60, 0.54, 0.32, "3. Genera datos/*.csv, JSON y gantt_*.png"),
        (0.52, 0.32, 0.74, "4. Construye/carga índice FAISS (datos/ + corpus/)"),
        (0.44, 0.32, 0.91, "5. app.run(127.0.0.1:5000) -> GET / -> index.html"),
        (0.36, 0.91, 0.32, "6. cargarInicial() -> GET /api/estado y /api/preferencias"),
        (0.28, 0.32, 0.91, "7. renderEstadoCompleto(): tablas, tarjetas y Gantt SVG"),
        (0.19, 0.91, 0.32, "8a. Botón Regenerar -> POST /api/ejecutar_kmga -> R + FAISS"),
        (0.11, 0.91, 0.74, "8b. Chat -> POST /api/chat -> FAISS + Gemini | Pref -> CSV"),
    ]
    for y, x1, x2, txt in pasos:
        _flecha(ax, x1, y, x2, y, txt, color="#1d4ed8" if x1 < x2 else "#0f766e", lx=(x1 + x2) / 2, ly=y + 0.022)

    fig.tight_layout()
    fig.savefig(out_path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def generar_diagrama_5_comparacion(out_path: Path):
    fig, ax = plt.subplots(figsize=(10.5, 4.4), dpi=180)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.94, "Evolución Arquitectónica: Focus_T3 (Original) vs. Proyecto T4 (Ferroviario)",
            ha="center", va="center", fontsize=11.5, fontweight="bold", color="#0f2942", family="DejaVu Sans")

    _caja(ax, 0.03, 0.10, 0.42, 0.76,
          "Focus_T3 (Arquitectura Base)\n\n"
          "• Dominio: Ferretería (SQLite login.db)\n"
          "• Backend: Flask + CORS + /login /upload /chat\n"
          "• Prompts rígidos: intent_detector, variable_extractor,\n"
          "  system_prompt_templates (requiere {{producto}})\n"
          "• Ingesta: SQLite + PDF con OCR (Tesseract/Poppler)\n"
          "• Splitter: 1000 / 200 | base_pdf_gemini/\n"
          "• Embeddings: all-MiniLM-L6-v2 + FAISS\n"
          "• LLM: Gemini (temperature=0.7, top_k=5)\n"
          "• UI: Plantillas múltiples (consulta.html, chatLLM.js)",
          fc="#fee2e2", ec="#b91c1c", fs=7.6)

    _caja(ax, 0.55, 0.10, 0.42, 0.76,
          "Proyecto T4 (Arquitectura Adaptada)\n\n"
          "• Dominio: Programación de Trenes (Motor R KM-GA/GA)\n"
          "• Backend: Flask + CORS + subprocess Rscript + Lock\n"
          "• Chat libre: Sin detector rígido ni login; preguntas abiertas\n"
          "  con 7 reglas estrictas (citas + tiempos muertos)\n"
          "• Ingesta: CSV/JSON directos de datos/ + corpus/ (.md/.txt/.pdf)\n"
          "• Splitter: 1400 / 180 | faiss_index/ | _formatear_json_para_rag\n"
          "• Embeddings: all-MiniLM-L6-v2 + FAISS (reutilizado)\n"
          "• LLM: Gemini (temperature=0.0, top_k=16, system_instruction)\n"
          "• UI: Página única (Instancias, Gantt SVG, Chat, Preferencias)",
          fc="#dcfce7", ec="#15803d", fs=7.6)

    _flecha(ax, 0.45, 0.52, 0.55, 0.52, "Reutiliza\nNúcleo RAG\ny Adapta", lx=0.50, ly=0.61)

    fig.tight_layout()
    fig.savefig(out_path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------------------
# CONSTRUCCIÓN DEL HTML PARA WEASYPRINT
# ---------------------------------------------------------------------------
def build_html(r_lines, app_lines, llm_lines, js_lines) -> str:
    fecha_hoy = datetime.now().strftime("%Y-%m-%d")

    def ln(d, k):
        return d.get(k, "?")

    # Tabla de funciones de R
    r_funcs_meta = [
        ("validar_consistencia_instancia", "mat_tiempos, nombre", "NULL (error si falla)", "Verifica que todo tramo requerido en secuencia_ops tenga tiempo positivo."),
        ("sample_seguro", "x", "vector permutado o x", "Evita la trampa de sample(k) cuando x tiene longitud <= 1."),
        ("parse_args_cli", "args", "list(semillaA, semillaB, root)", "Lee argumentos CLI --semillaA, --semillaB y --root."),
        ("cruza_pmx", "padreA, padreB", "list(hA, hB)", "Aplica cruce PMX (Partially Mapped Crossover) fila por fila."),
        ("decodificar_evaluar", "cromosoma, tiempos, secuencias", "list(makespan, calendario, Tm_final, Tj_final, valido)", "Decodifica matriz 3x5 respetando precedencias, vía única y ceros de relleno."),
        ("evaluar_poblacion", "poblacion, tiempos, secuencias", "list(makespans, calendarios, Tm_finales, Tj_finales, validos)", "Evalúa todos los N=20 individuos llamando a decodificar_evaluar."),
        ("calcular_tiempos_muertos", "calendario, makespan, n_tramos", "list(total, por_tramo, intervalos)", "Calcula los huecos sin ningún tren en [0, Cmax] por cada tramo R1-R3."),
        ("calcular_tiempos_por_ruta_tren", "calendario, makespan", "lista nombrada T1..T5", "Resume duración efectiva, espera en estaciones, fin_tren e inactividad hasta Cmax."),
        ("generar_poblacion_inicial_kmga", "tiempos, N, n_tramos, n_trenes, k=2, prop=0.60", "list(poblacion, n_aleatorios, n_km_stpt, permutacion_stpt_base, clusters)", "Genera 12 individuos aleatorios + 8 con K-Means (k=2) + STPT con variación intra-clúster."),
        ("generar_poblacion_inicial_aleatoria", "N, n_tramos, n_trenes", "list(poblacion, n_aleatorios=20, ...)", "Genera el 100% de población inicial aleatoria para la Alternativa B (GA Base)."),
        ("validar_horario", "calendario, tiempos, secuencias, makespan_reportado", "list(valido, secuencias_ok, duraciones_ok, sin_traslapes_ok, makespan_ok, ...)", "Audita independientemente los 4 criterios de factibilidad del calendario."),
        ("ejecutar_kmga", "semilla, tiempos_inst, usar_kmeans, nombre_instancia", "resultado completo (calendario, Cmax, tiempos_muertos, validacion, historial)", "Ejecuta las G=50 generaciones (fitness, torneo, PMX, mutación progresiva, elitismo)."),
        ("horarios_son_iguales", "calA, calB", "TRUE / FALSE", "Compara exactamente ambos calendarios por (Tren_id, Tramo_id, TInicio, TFin)."),
        ("construir_plot_gantt", "res, etiqueta_alt, xlim_max", "objeto ggplot", "Construye gráfica Gantt con bloques de trenes, huecos muertos y línea Cmax."),
        ("generar_gantts", "resA, resB, dir_img", "archivos PNG en disco", "Exporta gantt_A.png, gantt_B.png y gantt_comparativo.png (con gridExtra)."),
        ("formatear_df_export", "res, alt_label", "data.frame exportable", "Prepara columnas CSV (inicio, fin, duracion, espera_tren, fin_tren, tiempos_muertos, etc.)."),
        ("construir_instancia_df", "mat_tiempos, mat_ref", "data.frame instancia (+deltas)", "Arma tabla de instancia y calcula columnas delta_* respecto a Instancia A."),
        ("ejecutar_y_exportar", "semillaA, semillaB, root", "resumen_json (invisible)", "Orquesta Alt. A y B, busca semilla distinta si hace falta, valida y exporta CSV/JSON/PNG."),
    ]
    rows_r = "\n".join(
        f"<tr><td><code>{html.escape(n)}</code></td><td class='c'>L{ln(r_lines, n)}</td>"
        f"<td><code>{html.escape(e)}</code></td><td>{html.escape(s)}</td><td>{html.escape(p)}</td></tr>"
        for n, e, s, p in r_funcs_meta
    )

    # Tabla funciones JS
    js_funcs_meta = [
        ("escaparHtml", "str", "Sanea texto para evitar inyección HTML/XSS al renderizar mensajes o tablas."),
        ("formatearRespuesta", "texto", "Convierte **negritas**, `código` y saltos de línea de Gemini en HTML seguro."),
        ("mostrarFeedback", "el, msg, tipo", "Muestra alertas de éxito/error (.ok / .err) en paneles de motor R y preferencias."),
        ("celdaConDelta", "valor, delta", "Muestra valores de Instancia B con badge visual de variación (+1 / -1) respecto a A."),
        ("renderTablaInstancia", "tableId, tfootId, filas, carga, mostrarDeltas", "Puebla las tablas de Instancia A y B y el pie de carga total por tramo."),
        ("renderInstancias", "resumen", "Renderiza ambas instancias, la lista de parámetros y las tarjetas de clústeres K-Means."),
        ("renderTarjetaAlternativa", "alt, sufijo", "Actualiza tarjetas de resumen A/B con semilla, Cmax, tiempos muertos y 4 badges."),
        ("renderTablaHorario", "tbodySelector, operaciones", "Llena las tablas detalladas de programación (#tabla-horario-a y #tabla-horario-b)."),
        ("renderGanttSvg", "resumen", "Dibuja en SVG interactivo ambos diagramas de Gantt con patrón rayado de tiempos muertos."),
        ("renderEstadoCompleto", "data", "Coordina el renderizado de pills de estado, instancias, tarjetas, tablas, Gantt y corpus."),
        ("renderPreferencias", "lista", "Puebla #tabla-preferencias con el historial leído de preferencias_usuario.csv."),
        ("cargarInicial", "—", "Al cargar el DOM, consulta en paralelo /api/estado y /api/preferencias vía fetch."),
        ("agregarMensajeChat", "texto, tipo, fuentes", "Inserta burbujas de usuario/bot y etiquetas de fuente en #chat-messages."),
        ("enviarPreguntaRag", "pregunta", "Envía POST /api/chat con la consulta del usuario y muestra la respuesta citada."),
    ]
    rows_js = "\n".join(
        f"<tr><td><code>{html.escape(n)}</code></td><td class='c'>L{ln(js_lines, n)}</td>"
        f"<td><code>{html.escape(p)}</code></td><td>{html.escape(d)}</td></tr>"
        for n, p, d in js_funcs_meta
    )

    # Tabla funciones base_llm.py
    llm_funcs_meta = [
        ("configurar_api_gemini", "Lee .env desde la raíz del proyecto y configura genai.configure(api_key)."),
        ("SentenceTransformerEmbeddings (clase)", "Wrapper LangChain para el modelo local all-MiniLM-L6-v2 (embed_documents / embed_query)."),
        ("obtener_embedding_model", "Singleton en memoria para no recargar el modelo SentenceTransformer en cada petición."),
        ("_formatear_json_para_rag", "Transforma datos/horarios_resumen.json en 5 secciones semánticas limpias sin romper llaves JSON."),
        ("leer_archivo_corpus", "Lee .csv (fila por fila), .json, .md, .txt y .pdf (con pypdf) devolviendo bloques de texto."),
        ("_recolectar_fuentes", "Prioriza datos/horario_A.csv, horario_B.csv y horarios_resumen.json + archivos válidos en corpus/."),
        ("listar_documentos_corpus", "Retorna los nombres lógicos de los documentos indexados (ej. datos/horarios_resumen.json)."),
        ("construir_base_desde_corpus", "Divide en chunks (1400/180), asigna metadata source y guarda FAISS en src/LLM/faiss_index/."),
        ("cargar_base_conocimiento", "Carga el índice FAISS de disco o llama a construir_base_desde_corpus si aún no existe."),
        ("buscar_contexto", "Ejecuta similarity_search_by_vector (top_k=16, max=24000) y prefija [Fuente: nombre]."),
        ("obtener_modelo_disponible", "Consulta genai.list_models() y cachea el primer modelo operativo de MODELOS_PREFERIDOS."),
        ("responder_con_gemini", "Combina contexto + SYSTEM_PROMPT_FERROVIARIO, llama a Gemini (temp=0.0) con reintentos/fallback."),
    ]
    rows_llm = []
    for n, d in llm_funcs_meta:
        clave = "class:SentenceTransformerEmbeddings" if n.startswith("SentenceTransformerEmbeddings") else n
        rows_llm.append(
            f"<tr><td><code>{html.escape(n)}</code></td><td class='c'>L{ln(llm_lines, clave)}</td><td>{html.escape(d)}</td></tr>"
        )
    rows_llm_html = "\n".join(rows_llm)

    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<title>Guía de Estudio — Proyecto T4</title>
<style>
  @page {{
    size: A4;
    margin: 1.8cm 1.55cm 2.0cm 1.55cm;
    @bottom-center {{
      content: "Guía de Estudio — Proyecto T4 (KM-GA + RAG-LLM)   |   Página " counter(page) " de " counter(pages);
      font-family: "DejaVu Sans", sans-serif;
      font-size: 8pt;
      color: #64748b;
    }}
  }}
  @page :first {{
    @bottom-center {{ content: none; }}
  }}
  body {{
    font-family: "DejaVu Sans", "Noto Sans", sans-serif;
    font-size: 9.5pt;
    line-height: 1.48;
    color: #0f172a;
    margin: 0;
  }}
  code, pre {{
    font-family: "DejaVu Sans Mono", monospace;
  }}
  code {{
    background: #f1f5f9;
    border: 1px solid #e2e8f0;
    padding: 0.5pt 3pt;
    border-radius: 3pt;
    font-size: 8.2pt;
    color: #0f2942;
  }}
  pre {{
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-left: 3.5pt solid #1d4ed8;
    border-radius: 4pt;
    padding: 7pt 9pt;
    font-size: 7.7pt;
    line-height: 1.38;
    white-space: pre-wrap;
    word-wrap: break-word;
    page-break-inside: avoid;
  }}
  .cover {{
    page-break-after: always;
    padding-top: 2.2cm;
  }}
  .cover-badge {{
    display: inline-block;
    background: #dbeafe;
    color: #1e40af;
    font-weight: bold;
    font-size: 8.5pt;
    padding: 4pt 10pt;
    border-radius: 999pt;
    margin-bottom: 14pt;
  }}
  .cover h1 {{
    font-size: 22pt;
    color: #0f2942;
    margin: 0 0 10pt;
    line-height: 1.2;
    border: none;
  }}
  .cover .sub {{
    font-size: 11.5pt;
    color: #475569;
    margin-bottom: 24pt;
  }}
  .cover-box {{
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-left: 4pt solid #0f2942;
    border-radius: 5pt;
    padding: 12pt 14pt;
    margin-bottom: 20pt;
    font-size: 9pt;
  }}
  .toc h2 {{
    font-size: 12pt;
    color: #0f2942;
    border-bottom: 1.5pt solid #0f2942;
    padding-bottom: 4pt;
  }}
  .toc ol {{
    padding-left: 16pt;
    line-height: 1.75;
    font-size: 9.5pt;
  }}
  .toc a {{
    color: #1d4ed8;
    text-decoration: none;
    font-weight: bold;
  }}
  h1, h2, h3, h4 {{
    color: #0f2942;
    page-break-after: avoid;
    break-after: avoid;
  }}
  h2.sec {{
    font-size: 14pt;
    border-bottom: 2pt solid #1d4ed8;
    padding-bottom: 4pt;
    margin-top: 18pt;
    margin-bottom: 8pt;
  }}
  h3 {{
    font-size: 10.8pt;
    margin-top: 12pt;
    margin-bottom: 5pt;
    color: #1e3a8a;
  }}
  p {{ margin: 0 0 7pt; text-align: justify; }}
  ul, ol {{ margin: 0 0 8pt; padding-left: 16pt; }}
  li {{ margin-bottom: 3pt; }}
  table {{
    width: 100%;
    border-collapse: collapse;
    table-layout: fixed;
    margin: 7pt 0 11pt;
    font-size: 8.0pt;
    word-wrap: break-word;
    overflow-wrap: break-word;
  }}
  thead {{ display: table-header-group; }}
  tr {{ page-break-inside: avoid; break-inside: avoid; }}
  th {{
    background: #0f2942;
    color: #ffffff;
    font-weight: bold;
    text-align: left;
    padding: 5pt 5pt;
    border: 1px solid #0f2942;
  }}
  td {{
    padding: 4pt 5pt;
    border: 1px solid #cbd5e1;
    vertical-align: top;
  }}
  tbody tr:nth-child(even) {{ background: #f8fafc; }}
  td.c, th.c {{ text-align: center; }}
  .figure {{
    page-break-inside: avoid;
    break-inside: avoid;
    text-align: center;
    margin: 10pt 0 12pt;
    padding: 6pt;
    border: 1px solid #e2e8f0;
    border-radius: 5pt;
    background: #ffffff;
  }}
  .figure img {{
    max-width: 100%;
    height: auto;
  }}
  .figcaption {{
    font-size: 8.2pt;
    color: #475569;
    margin-top: 4pt;
    font-style: italic;
  }}
  .callout {{
    background: #eff6ff;
    border: 1px solid #bfdbfe;
    border-left: 4pt solid #1d4ed8;
    border-radius: 4pt;
    padding: 8pt 10pt;
    margin: 8pt 0;
    font-size: 8.8pt;
    page-break-inside: avoid;
  }}
  .callout-warn {{
    background: #fefce8;
    border: 1px solid #fde047;
    border-left: 4pt solid #ca8a04;
  }}
  .page-break {{ page-break-before: always; }}
  .two-col {{
    display: flex;
    gap: 10pt;
  }}
  .two-col > div {{ flex: 1; }}
  .glossary dt {{
    font-weight: bold;
    color: #0f2942;
    margin-top: 5pt;
    font-size: 9pt;
    page-break-after: avoid;
  }}
  .glossary dd {{
    margin: 1pt 0 4pt 12pt;
    font-size: 8.6pt;
    color: #334155;
  }}
</style>
</head>
<body>

<!-- ==================== PORTADA ==================== -->
<div class="cover">
  <div class="cover-badge">MANUAL DE ESTUDIO Y ARQUITECTURA TÉCNICA</div>
  <h1>Proyecto T4: Programación Simplificada de Trenes con KM-GA (R) + Plataforma RAG-LLM (Gemini API)</h1>
  <p class="sub">
    Guía completa de funciones, interfaz web, flujo de ejecución, reutilización de Focus_T3 y glosario global de arquitectura.
  </p>

  <div class="cover-box">
    <strong>Proyecto:</strong> Análisis y Diseño de Algoritmos — Proyecto Final T4<br />
    <strong>Stack Principal:</strong> R 4.6.2 (<code>jsonlite</code>, <code>ggplot2</code>, <code>gridExtra</code>) · Python 3.11 (<code>Flask</code>, <code>FAISS</code>, <code>SentenceTransformers</code>, <code>google-generativeai</code>) · HTML5 / CSS3 / JavaScript SVG<br />
    <strong>Fecha de generación:</strong> {fecha_hoy}
  </div>

  <div class="toc">
    <h2>Índice de Contenidos</h2>
    <ol>
      <li><a href="#sec1">Visión General del Proyecto y las Dos Instancias (A vs. B)</a></li>
      <li><a href="#sec2">Reporte Completo de <code>r_engine/km_ga_trenes.R</code> y Terminología</a></li>
      <li><a href="#sec3">Resumen de la Interfaz Web y Endpoints REST</a></li>
      <li><a href="#sec4">Papel de los Archivos Relacionados con el LLM (RAG + Gemini)</a></li>
      <li><a href="#sec5">Secuencia General del Proyecto hasta la Visualización de la Página</a></li>
      <li><a href="#sec6">Reutilización de la Arquitectura RAG-LLM Original (Focus_T3)</a></li>
      <li><a href="#sec7">Glosario Global de la Arquitectura</a></li>
      <li><a href="#apendice">Apéndice: Estructura de Carpetas y Comandos en Fish</a></li>
    </ol>
  </div>
</div>

<!-- ==================== SECCIÓN 1 ==================== -->
<h2 id="sec1" class="sec">1. Visión General del Proyecto y las Dos Instancias (A vs. B)</h2>
<p>
  Este sistema integra en una sola aplicación web dos componentes complementarios: un <strong>motor de optimización combinatoria en R</strong> (<code>r_engine/km_ga_trenes.R</code>) y un <strong>asistente documental RAG-LLM en Python</strong> (<code>src/app.py</code> + <code>src/LLM/base_llm.py</code>). El problema modelado es una adaptación del <em>Job-Shop Scheduling Problem</em> (JSSP) a una red ferroviaria lineal de vía única:
</p>
<div class="callout">
  <strong>Red lineal:</strong> <code>Estación A — R1 — Estación B — R2 — Estación C — R3 — Estación D</code>.<br />
  Cada tramo (<code>R1</code>, <code>R2</code>, <code>R3</code>) es bidireccional de <strong>capacidad unitaria</strong> (máximo 1 tren a la vez, cero traslapes). Hay <strong>5 trenes</strong> (<code>T1</code>–<code>T5</code>) disponibles desde <code>t = 0</code>.
</div>

<p>
  En la versión actual del proyecto, el motor compara dos alternativas bajo <strong>dos matrices de tiempos</strong> y <strong>dos estrategias de inicialización</strong> distintas (manteniendo idéntica <code>secuencia_ops</code> en <code>r_engine/km_ga_trenes.R:58-64</code>):
</p>
<ul>
  <li><strong>Alternativa A (Instancia A + KM-GA 60/40):</strong> usa tiempos base (<code>tiempos_ops_A</code>, carga total 113 min) e inicialización híbrida: 60% aleatoria (12 individuos) + 40% K-Means (<code>k=2</code>) con regla STPT (8 individuos).</li>
  <li><strong>Alternativa B (Instancia B + GA Base):</strong> usa tiempos con variación de ±1 minuto por tramo (<code>tiempos_ops_B</code>, carga total 118 min) e inicialización 100% aleatoria (sin K-Means).</li>
</ul>

<table>
  <colgroup>
    <col style="width:7%" /><col style="width:23%" /><col style="width:14%" />
    <col style="width:14%" /><col style="width:14%" /><col style="width:14%" /><col style="width:14%" />
  </colgroup>
  <thead>
    <tr>
      <th>Tren</th><th>Ruta y sentido</th><th>secuencia_ops</th>
      <th>Instancia A (R1 / R2 / R3)</th><th>Total A</th>
      <th>Instancia B (R1 / R2 / R3)</th><th>Total B</th>
    </tr>
  </thead>
  <tbody>
    <tr><td><strong>T1</strong></td><td>Expreso A → D</td><td><code>1, 2, 3</code></td><td>10 / 8 / 12</td><td>30 min</td><td>11 / 7 / 11</td><td>29 min</td></tr>
    <tr><td><strong>T2</strong></td><td>Local B → D</td><td><code>2, 3, 0</code></td><td>0 / 9 / 7</td><td>16 min</td><td>0 / 10 / 8</td><td>18 min</td></tr>
    <tr><td><strong>T3</strong></td><td>Expreso D → A (contraflujo)</td><td><code>3, 2, 1</code></td><td>11 / 7 / 10</td><td>28 min</td><td>12 / 8 / 9</td><td>29 min</td></tr>
    <tr><td><strong>T4</strong></td><td>Carga A → C</td><td><code>1, 2, 0</code></td><td>14 / 10 / 0</td><td>24 min</td><td>15 / 11 / 0</td><td>26 min</td></tr>
    <tr><td><strong>T5</strong></td><td>Local C → A (contraflujo)</td><td><code>2, 1, 0</code></td><td>9 / 6 / 0</td><td>15 min</td><td>10 / 6 / 0</td><td>16 min</td></tr>
    <tr><td colspan="3"><strong>Carga total por tramo</strong></td><td><strong>44 / 40 / 29</strong></td><td><strong>113 min</strong></td><td><strong>48 / 42 / 28</strong></td><td><strong>118 min</strong></td></tr>
  </tbody>
</table>

<div class="figure">
  <img src="docs/img/diag1_arquitectura.png" alt="Arquitectura en capas del proyecto" />
  <div class="figcaption">Figura 1. Arquitectura general en capas del sistema unificado (R + Flask + FAISS + Gemini + UI web).</div>
</div>

<!-- ==================== SECCIÓN 2 ==================== -->
<div class="page-break"></div>
<h2 id="sec2" class="sec">2. Reporte Completo de <code>r_engine/km_ga_trenes.R</code> y Terminología</h2>

<h3>2.1 Parámetros Globales y Metadatos</h3>
<p>
  Definidos al inicio de <code>r_engine/km_ga_trenes.R</code> (líneas 20–95):
</p>
<ul>
  <li><code>N_TRENES = 5L</code>, <code>N_TRAMOS = 3L</code>, tamaño de población <code>N_INDIVIDUOS = 20L</code>, generaciones <code>M_GENERACIONES = 50L</code>, torneo <code>K_TORNEO = 3L</code>, clústeres <code>K_CLUSTERS = 2L</code>, proporción aleatoria <code>PROP_ALEATORIA = 0.60</code>.</li>
  <li><code>CONFIG_DESC_A</code> / <code>CONFIG_DESC_B</code> (L28–30): descripciones textuales exportadas al JSON/CSV para distinguir el método de A y B.</li>
  <li><code>SEMILLAS_CANDIDATAS</code> (L32–35): vector de 20 semillas enteras de respaldo para asegurar que el Horario B sea distinto del A.</li>
  <li><code>TRENES_META</code> (L40–55): <code>data.frame</code> con <code>tren_id</code>, <code>tren</code>, <code>tipo</code>, <code>ruta</code>, <code>sentido</code>, <code>secuencia_texto</code> y <code>secuencia_tramos_texto</code>.</li>
</ul>

<h3>2.2 Inventario Completo de Funciones en <code>km_ga_trenes.R</code></h3>
<p>
  El archivo contiene <strong>18 funciones globales</strong>, una función auxiliar interna (<code>construir_resumen_alt</code> en L1169 dentro de <code>ejecutar_y_exportar</code>) y el punto de entrada CLI (<code>if (sys.nframe() == 0L)</code> en L1298):
</p>

<table>
  <colgroup>
    <col style="width:24%" /><col style="width:9%" /><col style="width:19%" /><col style="width:22%" /><col style="width:26%" />
  </colgroup>
  <thead>
    <tr><th>Función</th><th class="c">Línea</th><th>Entradas</th><th>Salida</th><th>Propósito</th></tr>
  </thead>
  <tbody>
    {rows_r}
  </tbody>
</table>

<h3>2.3 Explicación Detallada de las Funciones Clave</h3>

<p><strong>1) <code>decodificar_evaluar</code> (<code>km_ga_trenes.R:L{ln(r_lines, "decodificar_evaluar")}</code>):</strong> Recibe un cromosoma matricial <code>3×5</code> (tramos × trenes) y simula la asignación cronológica de operaciones. Mantiene <code>Tm</code> (liberación de <code>R1..R3</code>), <code>Tj</code> (liberación de <code>T1..T5</code>), <code>paso_trabajo</code> y un vector lógico <code>completado</code>. En cada barrido por columnas (<code>col = 1..5</code>, <code>m = 1..3</code>), si <code>completado[trabajo]</code> es falso y el siguiente tramo requerido coincide con <code>m</code>, calcula <code>TInicio = max(Tj[trabajo], Tm[m])</code>, <code>TFin = TInicio + duracion</code> y registra la espera <code>TInicio - Tj_antes</code>. <strong>Manejo de ceros de relleno:</strong> cuando <code>paso_siguiente &gt; ncol(secuencias)</code> o <code>secuencias[trabajo, paso_siguiente] == 0L</code>, marca <code>completado[trabajo] &lt;- TRUE</code>, evitando bloqueos en trenes de 2 tramos (<code>T2, T4, T5</code>).</p>
<pre>while operaciones_pendientes &gt; 0:
  recorrer columnas 1..5 y filas 1..3:
    si !completado[t] y secuencias[t, paso[t]] == m:
      TInicio = max(Tj[t], Tm[m]); TFin = TInicio + tiempos[t, m]
      actualizar Tj[t] = Tm[m] = TFin; paso[t] += 1
      si paso[t] &gt; 3 o secuencias[t, paso[t]] == 0: completado[t] = TRUE
Cmax = max(Tm)</pre>

<p><strong>2) <code>generar_poblacion_inicial_kmga</code> (<code>km_ga_trenes.R:L{ln(r_lines, "generar_poblacion_inicial_kmga")}</code>):</strong> Crea 12 cromosomas aleatorios (<code>sample(1:5)</code> por fila) y 8 informados. Ejecuta <code>stats::kmeans(tiempos, centers=2, nstart=20L)</code> sobre los vectores de tiempo de los trenes, calcula <code>tpt = rowSums(tiempos)</code>, ordena ambos clústeres por TPT promedio ascendente y dentro de cada clúster ordena sus trenes por TPT (regla STPT). El individuo 13 usa la matriz STPT pura; los individuos 14–20 aplican swaps o permutaciones <em>intra-clúster</em> verificando unicidad mediante <code>crom_key</code> para evitar clones idénticos.</p>

<p><strong>3) <code>ejecutar_kmga</code> (<code>km_ga_trenes.R:L{ln(r_lines, "ejecutar_kmga")}</code>):</strong> Fija la semilla (<code>set.seed</code>), elige inicialización híbrida o 100% aleatoria según <code>usar_kmeans</code>, guarda el mejor inicial <code>C*</code> e itera <code>G = 50</code> generaciones: calcula <code>fitness[v] = peor_valido - Cmax[v] + 1</code>, realiza 20 torneos de tamaño 3, cruza el ~95% (18 hijos) con <code>cruza_pmx</code> fila por fila + 2 clones, aplica mutación mixta progresiva (<code>swap</code> o <code>inversion</code> al 50% por fila, con tasa <code>rho_g</code> de <code>0.02, 0.03, 0.04, 0.05</code> según <code>gen/50</code>), evalúa <code>P'</code>, aplica <strong>elitismo</strong> sustituyendo al peor de <code>P'</code> por <code>C*</code> si <code>Cmax*</code> es menor, actualiza <code>C*</code> y reemplaza <code>P &lt;- P'</code>. Al terminar valida el calendario y calcula tiempos muertos.</p>

<p><strong>4) <code>validar_horario</code> (<code>km_ga_trenes.R:L{ln(r_lines, "validar_horario")}</code>):</strong> Audita independientemente cuatro condiciones: (1) total de 12 operaciones, secuencia exacta de tramos y precedencia <code>TInicio[k] &gt;= TFin[k-1]</code> por tren; (2) duraciones exactas iguales a <code>tiempos_ops</code>; (3) cero traslapes por tramo en <code>R1..R3</code>; y (4) <code>max(TFin) == makespan_reportado</code>.</p>

<p><strong>5) <code>calcular_tiempos_muertos</code> (<code>km_ga_trenes.R:L{ln(r_lines, "calcular_tiempos_muertos")}</code>) y <code>calcular_tiempos_por_ruta_tren</code> (<code>L{ln(r_lines, "calcular_tiempos_por_ruta_tren")}</code>):</strong> La primera recorre las operaciones ordenadas por tramo en <code>[0, Cmax]</code> registrando cada intervalo libre <code>[cursor, ini_k]</code> y la cola final <code>[cursor, Cmax]</code>; su suma es el <em>tiempo muerto global</em>. La segunda resume por cada tren <code>T1..T5</code> su duración efectiva, espera acumulada en estaciones, <code>fin_tren</code> e inactividad hasta <code>Cmax</code>.</p>

<p><strong>6) <code>ejecutar_y_exportar</code> (<code>km_ga_trenes.R:L{ln(r_lines, "ejecutar_y_exportar")}</code>):</strong> Ejecuta A con <code>semillaA</code> y busca para B una semilla en <code>c(semillaB, SEMILLAS_CANDIDATAS)</code> cuyo calendario sea válido y distinto de A (<code>!horarios_son_iguales</code>). Exporta <code>datos/horario_A.csv</code>, <code>horario_B.csv</code>, <code>horarios_combinados.csv</code>, <code>horarios_resumen.json</code>, elimina archivos <code>horario_A/B.md</code> y <code>comparativa_horarios.md</code> antiguos en <code>corpus/</code> y genera los PNG con <code>generar_gantts</code>.</p>

<div class="figure">
  <img src="docs/img/diag2_flujo_kmga.png" alt="Flujo del algoritmo KM-GA" />
  <div class="figcaption">Figura 2. Diagrama de flujo completo del ciclo evolutivo y exportación en <code>r_engine/km_ga_trenes.R</code>.</div>
</div>

<h3>2.4 Ejemplo de Cromosoma (3 × 5) y Gráfica Gantt Comparativa</h3>
<p>
  Un cromosoma es una matriz de 3 filas (tramos <code>R1, R2, R3</code>) por 5 columnas (prioridad de trenes <code>1..5</code>). Por ejemplo, la permutación STPT base de la Instancia A es <code>T5 → T4 → T2 → T3 → T1</code>:
</p>
<pre>     col1  col2  col3  col4  col5
R1 [  5     4     2     3     1  ]
R2 [  5     4     2     3     1  ]
R3 [  5     4     2     3     1  ]</pre>

<div class="figure">
  <img src="src/static/images/gantt_comparativo.png" alt="Diagrama de Gantt Comparativo generado en R" />
  <div class="figcaption">Figura 3. Salida real de <code>generar_gantts()</code> en <code>src/static/images/gantt_comparativo.png</code> (bloques grises punteados = tiempos muertos hasta <code>Cmax</code>).</div>
</div>

<h3>2.5 Terminología del Motor Combinatorio</h3>
<dl class="glossary">
  <dt>JSSP (Job-Shop Scheduling Problem)</dt><dd>Problema de secuenciar trabajos con rutas fijas sobre máquinas de capacidad unitaria minimizando el tiempo total.</dd>
  <dt>Cromosoma / Representación matricial</dt><dd>Matriz de tamaño <code>tramos × trenes</code> (<code>3 × 5</code>) donde cada fila es una permutación de <code>1:5</code> que dicta prioridad por tramo.</dd>
  <dt>Decodificador (<code>decodificar_evaluar</code>)</dt><dd>Algoritmo que transforma un cromosoma en un calendario factible de intervalos <code>[TInicio, TFin]</code> respetando precedencias y exclusión mutua.</dd>
  <dt>Relleno <code>0</code> en <code>secuencia_ops</code></dt><dd>Marcador posicional para trenes que solo recorren 2 tramos (<code>T2, T4, T5</code>); activa la bandera <code>completado</code>.</dd>
  <dt>Makespan (<code>Cmax</code>)</dt><dd>Tiempo total desde <code>t = 0</code> hasta que el último tren finaliza su último tramo (<code>max(Tm)</code>).</dd>
  <dt><code>Tj</code> y <code>Tm</code> (Tiempos de liberación)</dt><dd><code>Tj[i]</code> registra cuándo queda libre el tren <code>Ti</code>; <code>Tm[r]</code> registra cuándo queda libre el tramo <code>Rr</code>.</dd>
  <dt>Fitness y <code>epsilon_fitness</code></dt><dd>Aptitud asignada como <code>max_valido - makespan + 1</code> (los inválidos reciben 0; <code>ε = 1</code> separa al peor válido de los inválidos).</dd>
  <dt>Selección por torneo (<code>k = 3</code>)</dt><dd>Muestrea 3 individuos al azar y elige al de mayor fitness para reproducirse.</dd>
  <dt>Cruce PMX (Partially Mapped Crossover)</dt><dd>Cruce entre dos permutaciones que copia un segmento central del otro padre y resuelve duplicados por mapeo, garantizando permutaciones válidas.</dd>
  <dt>Mutación swap / inversión y tasa progresiva <code>rho_g</code></dt><dd>Intercambio de 2 posiciones o reversión de un subsegmento en cada fila; la fracción mutada crece de 2% a 5% conforme avanza <code>gen / G</code>.</dd>
  <dt>Elitismo</dt><dd>Preserva la mejor solución histórica <code>C*</code> sustituyendo al peor individuo de <code>P'</code> cuando <code>Cmax* &lt; max(makespans_P')</code>.</dd>
  <dt><code>C*</code>, <code>S*</code> y semilla (<code>set.seed</code>)</dt><dd>Mejor cromosoma, mejor calendario y número entero que hace determinista la generación pseudoaleatoria.</dd>
  <dt>K-Means (<code>k = 2</code>, distancia euclidiana, <code>nstart = 20</code>)</dt><dd>Agrupamiento no supervisado sobre los vectores de duración <code>tiempos_ops</code> en 2 grupos con 20 reinicios de centroides.</dd>
  <dt>STPT (Shortest Total Processing Time)</dt><dd>Heurística que ordena clústeres y trenes de menor a mayor tiempo total de procesamiento acumulado.</dd>
  <dt>Variación intra-clúster</dt><dd>Permutaciones o swaps dentro de cada clúster manteniendo el orden relativo entre clústeres para evitar clones en los 8 individuos KM-GA.</dd>
  <dt>Factibilidad, precedencia y traslape</dt><dd>Un horario es factible si cada tren sigue el orden de sus tramos sin solapar sus propios pasos (precedencia) ni compartir un tramo con otro tren simultáneamente (0 traslapes).</dd>
  <dt>Vía única / capacidad unitaria</dt><dd>Restricción física: cada tramo <code>R1, R2, R3</code> admite un único tren a la vez en cualquier sentido.</dd>
  <dt>Espera en estación, <code>fin_tren</code> y tiempo muerto</dt><dd><code>Espera = TInicio - Tj_antes</code>; <code>fin_tren</code> es el minuto final de un tren; <strong>tiempo muerto</strong> es la suma de intervalos libres en <code>[0, Cmax]</code> a lo largo de <code>R1 + R2 + R3</code>.</dd>
  <dt>Instancia A vs. Instancia B</dt><dd>Dos matrices de duración: base (<code>tiempos_ops_A</code>, 113 min) y modificada en ±1 min por tramo (<code>tiempos_ops_B</code>, 118 min).</dd>
</dl>

<!-- ==================== SECCIÓN 3 ==================== -->
<div class="page-break"></div>
<h2 id="sec3" class="sec">3. Resumen de la Interfaz Web y Endpoints REST</h2>

<h3>3.1 Archivos Involucrados en la Interfaz</h3>
<table>
  <colgroup>
    <col style="width:26%" /><col style="width:14%" /><col style="width:60%" />
  </colgroup>
  <thead>
    <tr><th>Archivo</th><th>Tecnología</th><th>Función en el Proyecto</th></tr>
  </thead>
  <tbody>
    <tr>
      <td><code>src/templates/index.html</code> (358 L)</td><td>HTML5 / Jinja2</td>
      <td>Página única con barra fija superior y 4 secciones: <code>#sec-instancia</code> (L44: red, tablas A/B, clústeres, tarjetas y tablas de horario), <code>#sec-gantt</code> (L232: Gantt SVG interactivo), <code>#sec-rag</code> (L250: badges de fuentes, chips de ejemplo y chat), y <code>#sec-preferencias</code> (L295: formulario e historial CSV).</td>
    </tr>
    <tr>
      <td><code>src/static/css/styles.css</code> (827 L)</td><td>CSS3</td>
      <td>Define variables <code>:root</code> (L1), barra <code>.topbar</code> (L47), esquema visual de vía férrea <code>.rail-network</code> (L248), tarjetas y badges de variación <code>.delta-badge</code> (L761), cuadrícula de Gantt (L531), burbujas de chat (L585) y formulario de preferencias (L689).</td>
    </tr>
    <tr>
      <td><code>src/static/js/app.js</code> (534 L)</td><td>JavaScript (ES6+)</td>
      <td>Orquesta la carga inicial con Fetch API, dibuja las tablas con deltas, genera los gráficos Gantt en SVG (con patrón rayado para tiempos muertos), gestiona los tabs, el chat RAG y el guardado de preferencias.</td>
    </tr>
    <tr>
      <td><code>src/static/images/gantt_*.png</code></td><td>PNG (R/ggplot2)</td>
      <td>Gráficas de Gantt generadas en disco por <code>r_engine/km_ga_trenes.R</code> (<code>gantt_A.png</code>, <code>gantt_B.png</code>, <code>gantt_comparativo.png</code>), servidas como estáticos por Flask.</td>
    </tr>
    <tr>
      <td><code>src/app.py</code> (329 L)</td><td>Python / Flask</td>
      <td>Renderiza <code>index.html</code> en <code>/</code>, sirve <code>/static/*</code> con cabeceras <code>no-store</code> (<code>deshabilitar_cache_dinamico</code>, L{ln(app_lines, "deshabilitar_cache_dinamico")}) y expone los 5 endpoints REST.</td>
    </tr>
  </tbody>
</table>

<h3>3.2 Funciones y Listeners de <code>src/static/js/app.js</code></h3>
<table>
  <colgroup>
    <col style="width:24%" /><col style="width:7%" /><col style="width:24%" /><col style="width:45%" />
  </colgroup>
  <thead>
    <tr><th>Función</th><th class="c">Línea</th><th>Parámetros</th><th>Descripción</th></tr>
  </thead>
  <tbody>
    {rows_js}
  </tbody>
</table>
<p>
  <strong>Listeners principales en <code>app.js</code>:</strong> pestañas de tablas <code>[data-table-tab]</code> (L372), envío de semillas <code>#kmga-form</code> (L387 → <code>POST /api/ejecutar_kmga</code>), envío del chat <code>#chat-form</code> (L478), chips de consulta rápida <code>.chip-btn</code> (L486) y formulario de preferencias <code>#pref-form</code> (L496 → <code>POST /api/preferencias</code>).
</p>

<h3>3.3 Mapa de Endpoints REST (<code>src/app.py</code>)</h3>
<table>
  <colgroup>
    <col style="width:24%" /><col style="width:14%" /><col style="width:24%" /><col style="width:38%" />
  </colgroup>
  <thead>
    <tr><th>Ruta / Método</th><th>Función (Línea)</th><th>Llamado desde JS</th><th>Respuesta / Efecto</th></tr>
  </thead>
  <tbody>
    <tr>
      <td><code>GET /</code></td><td><code>index</code> (L{ln(app_lines, "index")})</td><td>Navegador (carga inicial)</td><td>Renderiza <code>src/templates/index.html</code>.</td>
    </tr>
    <tr>
      <td><code>GET /api/estado</code></td><td><code>api_estado</code> (L{ln(app_lines, "api_estado")})</td><td><code>cargarInicial()</code> (L358)</td><td>Asegura inicialización y devuelve JSON con <code>resumen</code>, <code>documentos_corpus</code>, estado/modelo de Gemini y <code>gantt_urls</code>.</td>
    </tr>
    <tr>
      <td><code>POST /api/ejecutar_kmga</code></td><td><code>api_ejecutar_kmga</code> (L{ln(app_lines, "api_ejecutar_kmga")})</td><td>Submit de <code>#kmga-form</code> (L399)</td><td>Valida semillas &gt; 0, ejecuta <code>Rscript</code> vía <code>subprocess</code>, reconstruye FAISS desde <code>datos/</code> y retorna el nuevo <code>resumen</code>.</td>
    </tr>
    <tr>
      <td><code>POST /api/chat</code></td><td><code>api_chat</code> (L{ln(app_lines, "api_chat")})</td><td><code>enviarPreguntaRag()</code> (L462)</td><td>Invoca <code>responder_con_gemini()</code> sobre el vectorstore FAISS y retorna <code>respuesta</code>, <code>fuentes</code> y <code>modelo</code>.</td>
    </tr>
    <tr>
      <td><code>GET /api/preferencias</code><br /><code>POST /api/preferencias</code></td><td><code>api_preferencias</code> (L{ln(app_lines, "api_preferencias")})</td><td><code>cargarInicial()</code> (L359)<br />Submit <code>#pref-form</code> (L510)</td><td><code>GET</code> lista historial; <code>POST</code> valida <code>eleccion</code> y agrega fila en <code>preferencias_usuario.csv</code> (HTTP 201).</td>
    </tr>
  </tbody>
</table>

<!-- ==================== SECCIÓN 4 ==================== -->
<div class="page-break"></div>
<h2 id="sec4" class="sec">4. Papel de los Archivos Relacionados con el LLM (RAG + Gemini)</h2>

<table>
  <colgroup>
    <col style="width:27%" /><col style="width:73%" />
  </colgroup>
  <thead>
    <tr><th>Archivo / Directorio</th><th>Papel en el Subsistema RAG-LLM</th></tr>
  </thead>
  <tbody>
    <tr><td><code>src/LLM/base_llm.py</code> (594 L)</td><td>Núcleo completo del RAG: ingesta multi-formato, formateo semántico del JSON, generación de embeddings, gestión de índice FAISS, recuperación <code>top_k</code> y llamadas a Gemini con reglas estrictas.</td></tr>
    <tr><td><code>src/LLM/faiss_index/</code></td><td>Almacén vectorial persistente (<code>index.faiss</code> e <code>index.pkl</code>) generado con <code>FAISS.save_local()</code> para evitar re-embeddar en cada arranque.</td></tr>
    <tr><td><code>datos/horario_A.csv</code>, <code>horario_B.csv</code>, <code>horarios_resumen.json</code></td><td>Fuentes primarias indexadas directamente en FAISS (definidas en <code>ARCHIVOS_DATOS_RAG</code>, L28–32) con horarios, métricas, variaciones A/B y desglose exacto de tiempos muertos.</td></tr>
    <tr><td><code>corpus/corpus_red_ferroviaria.md</code></td><td>Documento base en <code>corpus/</code> con descripción de la red, equivalencia JSSP, parámetros KM-GA y supuestos/limitaciones explícitas (los antiguos <code>horario_*.md</code> se listan en <code>ARCHIVOS_MD_IGNORADOS</code>).</td></tr>
    <tr><td><code>.env</code> y <code>.env.example</code></td><td>Almacenan <code>GEMINI_API_KEY</code> de forma segura fuera del código fuente y excluida de Git por <code>.gitignore</code>.</td></tr>
    <tr><td><code>src/app.py</code></td><td>Llama a <code>inicializar_sistema()</code> (L{ln(app_lines, "inicializar_sistema")}), protege reconstrucciones con <code>_LOCK</code> (<code>threading.Lock</code>) y expone <code>/api/chat</code> (L{ln(app_lines, "api_chat")}).</td></tr>
    <tr><td><code>pruebas_funcionales.py</code></td><td>Ejecuta las pruebas automáticas 2 (ruta de T1), 3 (comparación makespan) y 4 (falta de evidencia) contra <code>/api/chat</code> usando <code>app.test_client()</code>.</td></tr>
    <tr><td><code>requirements.txt</code></td><td>Lista las dependencias exactas del RAG: <code>google-generativeai</code>, <code>faiss-cpu</code>, <code>langchain*</code>, <code>sentence-transformers</code>, <code>pypdf</code>, <code>python-dotenv</code>.</td></tr>
  </tbody>
</table>

<h3>4.1 Constantes y Reglas de <code>src/LLM/base_llm.py</code></h3>
<ul>
  <li><strong><code>FORMATOS_SOPORTADOS</code> (L25):</strong> <code>(".csv", ".json", ".txt", ".pdf", ".md")</code>.</li>
  <li><strong><code>ARCHIVOS_DATOS_RAG</code> (L28–32):</strong> <code>horario_A.csv</code>, <code>horario_B.csv</code>, <code>horarios_resumen.json</code>.</li>
  <li><strong><code>MODELOS_PREFERIDOS</code> (L41–47):</strong> <code>gemini-3.5-flash-lite</code>, <code>gemini-3.5-flash</code>, <code>gemini-3.8-flash</code>, <code>gemini-flash-lite-latest</code>, <code>gemini-flash-latest</code>.</li>
  <li><strong><code>SYSTEM_PROMPT_FERROVIARIO</code> (L49–61):</strong> impone 7 reglas estrictas: (1) responder solo con el contexto recuperado; (2) citar siempre el nombre exacto del archivo fuente; (3) declarar falta de información si el dato no existe; (4) nunca inventar valores; (5) nunca recomendar qué horario es mejor; (6) al preguntar por tiempos muertos, entregar siempre global, por tramo (<code>R1–R3</code> con intervalos) y por ruta de tren (<code>T1–T5</code>); (7) responder en español verificable.</li>
</ul>

<h3>4.2 Funciones de <code>src/LLM/base_llm.py</code></h3>
<table>
  <colgroup>
    <col style="width:28%" /><col style="width:7%" /><col style="width:65%" />
  </colgroup>
  <thead>
    <tr><th>Función / Clase</th><th class="c">Línea</th><th>Responsabilidad</th></tr>
  </thead>
  <tbody>
    {rows_llm_html}
  </tbody>
</table>

<div class="figure">
  <img src="docs/img/diag3_pipeline_rag.png" alt="Pipeline RAG-LLM" />
  <div class="figcaption">Figura 4. Flujo de indexación y consulta en <code>src/LLM/base_llm.py</code> (FAISS + <code>all-MiniLM-L6-v2</code> + Gemini).</div>
</div>

<!-- ==================== SECCIÓN 5 ==================== -->
<div class="page-break"></div>
<h2 id="sec5" class="sec">5. Secuencia General del Proyecto hasta la Visualización de la Página</h2>

<ol>
  <li><strong>Arranque desde terminal (<code>fish</code>):</strong> el usuario ejecuta <code>./ejecutar.fish</code> (o <code>source .venv/bin/activate.fish; python src/app.py</code>). Esto lanza el servidor usando el intérprete aislado <code>.venv/bin/python</code> (Python 3.11).</li>
  <li><strong>Inicialización en backend (<code>src/app.py:L{ln(app_lines, "inicializar_sistema")}</code>):</strong> antes de abrir el puerto, <code>inicializar_sistema()</code> verifica bajo <code>_LOCK</code> si existen <code>datos/horarios_resumen.json</code>, <code>horario_A.csv</code>, <code>horario_B.csv</code>, <code>gantt_comparativo.png</code> y si el JSON ya incluye <code>instancia_B</code> y <code>tiempos_muertos</code>.</li>
  <li><strong>Ejecución automática del motor R (si hace falta):</strong> <code>ejecutar_motor_r(123, 456)</code> invoca <code>subprocess.run(["Rscript", "r_engine/km_ga_trenes.R", ...])</code>. R optimiza Instancia A (KM-GA) e Instancia B (GA Base), valida, calcula tiempos muertos y escribe los CSV, el JSON y los PNG.</li>
  <li><strong>Carga o construcción de FAISS:</strong> <code>construir_base_desde_corpus()</code> o <code>cargar_base_conocimiento()</code> carga el modelo local <code>all-MiniLM-L6-v2</code> y deja listo <code>_VECTORSTORE</code> en memoria.</li>
  <li><strong>Exposición HTTP:</strong> <code>app.run(host="127.0.0.1", port=5000)</code> habilita la aplicación web.</li>
  <li><strong>Carga de la página en el navegador:</strong> al visitar <code>http://127.0.0.1:5000</code>, <code>GET /</code> devuelve <code>index.html</code>, que descarga <code>styles.css</code> y <code>app.js</code>.</li>
  <li><strong>Hidratación inicial (<code>app.js:L{ln(js_lines, "cargarInicial")}</code>):</strong> al dispararse <code>DOMContentLoaded</code>, <code>cargarInicial()</code> lanza en paralelo <code>fetch('/api/estado')</code> y <code>fetch('/api/preferencias')</code>.</li>
  <li><strong>Renderizado completo (<code>app.js:L{ln(js_lines, "renderEstadoCompleto")}</code>):</strong> actualiza los pills superiores (estado del motor R y modelo activo de Gemini), llena las tablas de Instancia A e Instancia B con deltas, tarjetas de alternativas, tablas detalladas de horarios, <strong>diagramas de Gantt SVG interactivos</strong> con tiempos muertos rayados, badges de fuentes del corpus e historial de <code>preferencias_usuario.csv</code>.</li>
  <li><strong>Flujos interactivos en vivo:</strong>
    <ul>
      <li><em>Regenerar horarios:</em> <code>#kmga-form</code> → <code>POST /api/ejecutar_kmga</code> → corre <code>Rscript</code> con nuevas semillas → reconstruye FAISS → redibuja toda la UI.</li>
      <li><em>Consulta RAG:</em> <code>#chat-form</code> o chip → <code>POST /api/chat</code> → búsqueda vectorial en FAISS (top-16) → Gemini (<code>temperature=0.0</code>) → respuesta con citas.</li>
      <li><em>Preferencia:</em> <code>#pref-form</code> → <code>POST /api/preferencias</code> → añade fila en <code>preferencias_usuario.csv</code> → refresca tabla.</li>
    </ul>
  </li>
</ol>

<div class="figure">
  <img src="docs/img/diag4_secuencia_web.png" alt="Secuencia general del sistema" />
  <div class="figcaption">Figura 5. Diagrama de secuencia extremo a extremo desde el comando inicial hasta la interacción en el navegador.</div>
</div>

<!-- ==================== SECCIÓN 6 ==================== -->
<div class="page-break"></div>
<h2 id="sec6" class="sec">6. Reutilización de la Arquitectura RAG-LLM Original (Focus_T3)</h2>
<p>
  La plataforma RAG-LLM actual nació adaptando el proyecto base <strong>Focus_T3</strong> (asistente de inventario de ferretería en Python/Flask). Se conservó la columna vertebral vectorial y de conexión con Gemini, sustituyendo la persistencia SQLite y los prompts rígidos por un flujo abierto directo sobre archivos CSV/JSON de optimización.
</p>

<table>
  <colgroup>
    <col style="width:26%" /><col style="width:26%" /><col style="width:13%" /><col style="width:35%" />
  </colgroup>
  <thead>
    <tr><th>Componente en Focus_T3</th><th>Equivalente en Proyecto T4</th><th class="c">Estado</th><th>Qué cambió y por qué</th></tr>
  </thead>
  <tbody>
    <tr>
      <td><code>SentenceTransformerEmbeddings</code> (<code>all-MiniLM-L6-v2</code>)</td><td><code>src/LLM/base_llm.py:L77</code></td><td class="c"><strong>Reutilizado</strong></td><td>Se mantiene idéntico el generador local de embeddings para no depender de API externa de vectorización.</td>
    </tr>
    <tr>
      <td><code>FAISS</code> + <code>save_local</code> / <code>load_local</code></td><td><code>src/LLM/base_llm.py:L420-448</code></td><td class="c"><strong>Reutilizado</strong></td><td>Se usa el mismo motor vectorial en memoria/disco, cambiando la carpeta a <code>src/LLM/faiss_index/</code>.</td>
    </tr>
    <tr>
      <td><code>python-dotenv</code> + <code>GEMINI_API_KEY</code></td><td><code>configurar_api_gemini()</code> (L67)</td><td class="c"><strong>Reutilizado</strong></td><td>Lectura segura de la clave desde <code>.env</code> sin hardcodear credenciales.</td>
    </tr>
    <tr>
      <td><code>obtener_modelo_disponible()</code> + <code>MODELOS_PREFERIDOS</code></td><td><code>src/LLM/base_llm.py:L482</code></td><td class="c"><strong>Reutilizado</strong></td><td>Conserva la selección automática de modelos Gemini disponibles, añadiendo caché en <code>_MODELO_CACHE</code>.</td>
    </tr>
    <tr>
      <td><code>Flask</code> + <code>flask-cors</code> (<code>src/app.py</code>)</td><td><code>src/app.py:L49-54</code></td><td class="c"><strong>Adaptado</strong></td><td>Se conservó el servidor web y <code>/api/chat</code>; se añadieron <code>/api/estado</code>, <code>/api/ejecutar_kmga</code> (puente R) y <code>/api/preferencias</code>.</td>
    </tr>
    <tr>
      <td><code>RecursiveCharacterTextSplitter</code> (1000/200)</td><td><code>base_llm.py:L392</code> (1400/180)</td><td class="c"><strong>Adaptado</strong></td><td>Se amplió el tamaño de fragmento para preservar completas las tablas y secciones del JSON ferroviario.</td>
    </tr>
    <tr>
      <td><code>buscar_contexto()</code> (<code>top_k=5</code>, 5000 chars)</td><td><code>base_llm.py:L451</code> (<code>top_k=16</code>, 24000 chars)</td><td class="c"><strong>Adaptado</strong></td><td>Ahora inyecta metadatos <code>[Fuente: archivo]</code> y amplía el contexto para responder comparaciones complejas.</td>
    </tr>
    <tr>
      <td><code>responder_con_gemini()</code> (<code>temp=0.7</code>)</td><td><code>base_llm.py:L504</code> (<code>temp=0.0</code>)</td><td class="c"><strong>Adaptado</strong></td><td>Se usa <code>system_instruction</code> (7 reglas), temperatura 0 para exactitud numérica y fallback entre modelos.</td>
    </tr>
    <tr>
      <td><code>extraer_texto_hibrido()</code> (solo PDF + OCR Windows)</td><td><code>leer_archivo_corpus()</code> + <code>_formatear_json_para_rag()</code></td><td class="c"><strong>Adaptado</strong></td><td>Soporta <code>.csv, .json, .txt, .pdf, .md</code> en Linux sin dependencias de Tesseract/Poppler Windows.</td>
    </tr>
    <tr>
      <td>SQLite (<code>config/db.py</code>, <code>login.db</code>), <code>prompts/</code> rígidos, <code>/login</code>, <code>/upload</code>, <code>chatLLM.js</code>, carpeta <code>app/</code></td><td>Sustituidos por <code>datos/</code>, <code>corpus/</code> y UI única (<code>index.html</code> + <code>app.js</code>)</td><td class="c"><strong>Eliminado</strong></td><td>El dominio ferroviario requiere consultas abiertas (rutas, comparativas, tiempos muertos, falta de evidencia) sin bloqueo por palabra clave <code>producto</code> ni login.</td>
    </tr>
  </tbody>
</table>

<div class="figure">
  <img src="docs/img/diag5_focus_vs_t4.png" alt="Comparación Focus_T3 vs Proyecto T4" />
  <div class="figcaption">Figura 6. Comparación arquitectónica entre el código original <code>Focus_T3</code> y la implementación unificada del <code>Proyecto T4</code>.</div>
</div>

<!-- ==================== SECCIÓN 7 ==================== -->
<div class="page-break"></div>
<h2 id="sec7" class="sec">7. Glosario Global de la Arquitectura</h2>

<dl class="glossary">
  <dt>API REST</dt><dd>Interfaz HTTP que intercambia datos JSON entre el navegador (<code>app.js</code>) y Flask (<code>src/app.py</code>) mediante rutas como <code>/api/estado</code> y <code>/api/chat</code>.</dd>
  <dt>Chunk / Chunking</dt><dd>Fragmento de texto de tamaño acotado (<code>1400</code> caracteres con <code>180</code> de solapamiento en <code>base_llm.py:L392</code>) usado para indexar en FAISS.</dd>
  <dt>Cita de fuente</dt><dd>Referencia explícita al archivo origen (ej. <code>datos/horarios_resumen.json</code>) exigida por la regla 2 del prompt.</dd>
  <dt>Contexto recuperado</dt><dd>Conjunto de fragmentos devueltos por FAISS e inyectados en el prompt antes de consultar a Gemini.</dd>
  <dt>CORS (Cross-Origin Resource Sharing)</dt><dd>Política HTTP habilitada con <code>flask-cors</code> en <code>src/app.py:L54</code> para permitir peticiones fetch desde el navegador.</dd>
  <dt>CSV (Comma-Separated Values)</dt><dd>Formato tabular usado para exportar horarios (<code>datos/horario_A.csv</code>, <code>horario_B.csv</code>) y guardar elecciones (<code>preferencias_usuario.csv</code>).</dd>
  <dt>Embedding</dt><dd>Vector numérico denso que representa el significado semántico de un texto, generado por <code>all-MiniLM-L6-v2</code>.</dd>
  <dt>Endpoint</dt><dd>URL específica del backend asociada a una función Python mediante <code>@app.route(...)</code>.</dd>
  <dt>Archivo <code>.env</code></dt><dd>Archivo de variables de entorno oculto donde reside <code>GEMINI_API_KEY</code> (excluido de Git en <code>.gitignore</code>).</dd>
  <dt>FAISS (Facebook AI Similarity Search)</dt><dd>Biblioteca de búsqueda vectorial rápida usada para indexar y recuperar fragmentos en <code>src/LLM/faiss_index/</code>.</dd>
  <dt>Fetch API</dt><dd>API nativa de JavaScript (<code>fetch(...)</code> en <code>app.js</code>) para realizar peticiones asíncronas al backend sin recargar la página.</dd>
  <dt>Flask</dt><dd>Microframework web en Python que sirve <code>index.html</code>, los recursos estáticos y la API REST.</dd>
  <dt>Gantt (PNG y SVG)</dt><dd>Diagrama temporal de barras por tramo; se genera en PNG con <code>ggplot2</code> (R) y en SVG interactivo en <code>app.js</code>.</dd>
  <dt>Gemini / <code>GenerativeModel</code></dt><dd>Familia de modelos LLM de Google y clase de <code>google-generativeai</code> usada en <code>base_llm.py:L552</code>.</dd>
  <dt><code>ggplot2</code> y <code>gridExtra</code></dt><dd>Paquetes de visualización en R usados en <code>km_ga_trenes.R</code> para dibujar y apilar las gráficas Gantt de A y B.</dd>
  <dt>Índice vectorial</dt><dd>Estructura matemática almacenada en <code>index.faiss</code> que acelera la búsqueda por similitud entre embeddings.</dd>
  <dt>Jinja2</dt><dd>Motor de plantillas de Flask usado en <code>index.html</code> (ej. <code>url_for('static', ...)</code>).</dd>
  <dt>JSON / <code>jsonlite</code></dt><dd>Formato de intercambio estructurado; <code>jsonlite::write_json</code> genera <code>datos/horarios_resumen.json</code> desde R.</dd>
  <dt>LangChain (<code>langchain_community</code>, <code>text_splitters</code>)</dt><dd>Framework del que se utilizan <code>Document</code>, <code>Embeddings</code>, <code>FAISS</code> y <code>RecursiveCharacterTextSplitter</code>.</dd>
  <dt>LLM (Large Language Model)</dt><dd>Modelo de lenguaje de gran escala (Gemini) que redacta respuestas siguiendo únicamente el contexto recuperado.</dd>
  <dt>Metadatos (<code>metadata</code>)</dt><dd>Diccionario adjunto a cada chunk (<code>{{"source": nombre_logico, "chunk_id": idx}}</code>) que permite rastrear el archivo exacto.</dd>
  <dt><code>preferencias_usuario.csv</code></dt><dd>Registro histórico persistente con fecha, IDs, semillas, makespans, elección y observación del operador.</dd>
  <dt>Prompt</dt><dd>Instrucción textual enviada al LLM combinando el contexto recuperado y la pregunta del usuario.</dd>
  <dt>RAG (Retrieval-Augmented Generation)</dt><dd>Patrón que recupera primero documentos relevantes desde un almacén vectorial antes de generar la respuesta con un LLM.</dd>
  <dt><code>Rscript</code></dt><dd>Ejecutable CLI de R invocado por Flask mediante <code>subprocess.run</code> para recalcular horarios.</dd>
  <dt>SentenceTransformers</dt><dd>Librería Python que ejecuta localmente el modelo de embeddings <code>all-MiniLM-L6-v2</code>.</dd>
  <dt>Similitud vectorial (L2 / Coseno)</dt><dd>Métrica utilizada por FAISS (<code>similarity_search_by_vector</code>) para ordenar los chunks más cercanos a la consulta.</dd>
  <dt><code>subprocess</code></dt><dd>Módulo estándar de Python usado en <code>src/app.py:L77</code> para ejecutar <code>km_ga_trenes.R</code> de forma controlada.</dd>
  <dt>SVG (Scalable Vector Graphics)</dt><dd>Formato gráfico vectorial XML dibujado dinámicamente en el DOM por <code>renderGanttSvg()</code> en <code>app.js</code>.</dd>
  <dt><code>system_instruction</code></dt><dd>Directiva de sistema pasada al modelo Gemini para fijar su rol y las 7 reglas estrictas de citación y objetividad.</dd>
  <dt><code>temperature = 0.0</code></dt><dd>Parámetro de muestreo fijado en cero para obtener respuestas deterministas, precisas y sin creatividad inventada.</dd>
  <dt><code>test_client()</code></dt><dd>Cliente HTTP en memoria de Flask usado en <code>pruebas_funcionales.py</code> para probar endpoints sin levantar puerto TCP.</dd>
  <dt><code>threading.Lock</code></dt><dd>Cerrojo de concurrencia (<code>_LOCK</code> en <code>src/app.py:L57</code>) que evita condiciones de carrera al regenerar R, FAISS o el CSV.</dd>
  <dt><code>top_k</code></dt><dd>Número máximo de fragmentos recuperados por FAISS en cada consulta (actualmente <code>16</code> en <code>base_llm.py:L455</code>).</dd>
  <dt>Vector store</dt><dd>Base de datos especializada en almacenar y consultar vectores de embeddings (en este proyecto, FAISS).</dd>
  <dt>Virtual env (<code>.venv</code>)</dt><dd>Entorno virtual local de Python 3.11 dentro de la carpeta del proyecto que aísla todas sus dependencias.</dd>
</dl>

<!-- ==================== APÉNDICE ==================== -->
<div class="page-break"></div>
<h2 id="apendice" class="sec">Apéndice: Estructura de Carpetas y Comandos en Fish</h2>

<pre>Proyecto T4 RAGLLM/
├── .env                         # Clave GEMINI_API_KEY (excluido de Git)
├── .env.example                 # Plantilla de configuración
├── .gitignore                   # Excluye .env, .venv/, faiss_index/, cachés
├── .venv/                       # Entorno virtual Python 3.11 local
├── .vscode/settings.json        # Intérprete y extraPaths para VS Code
├── pyrightconfig.json           # Configuración para Pyright/Pylance
├── ejecutar.fish                # Lanzador rápido para fish shell
├── requirements.txt             # Dependencias Python
├── README.md                    # Documentación general
├── pruebas_funcionales.py       # 5 pruebas obligatorias automatizadas
├── evidencia_pruebas.md         # Reporte generado por las pruebas
├── preferencias_usuario.csv     # Historial de elecciones del usuario
├── r_engine/
│   └── km_ga_trenes.R           # Motor KM-GA / GA Base + tiempos muertos + Gantt PNG
├── corpus/
│   └── corpus_red_ferroviaria.md # Base documental, reglas y supuestos
├── datos/
│   ├── horario_A.csv            # Programación Alternativa A
│   ├── horario_B.csv            # Programación Alternativa B
│   ├── horarios_combinados.csv  # Unión de A y B
│   └── horarios_resumen.json    # Metadatos, instancias A/B, clústeres y comparativa
├── docs/
│   ├── generar_guia.py          # Script generador de esta guía
│   ├── img/                     # Diagramas generados con matplotlib
│   └── Guia_Estudio_Proyecto_T4.pdf
└── src/
    ├── app.py                   # Backend Flask + puente Rscript + API REST
    ├── LLM/
    │   ├── base_llm.py          # Motor RAG (FAISS + SentenceTransformers + Gemini)
    │   └── faiss_index/         # Índice vectorial persistido
    ├── templates/
    │   └── index.html           # Interfaz web única
    └── static/
        ├── css/styles.css       # Hoja de estilos
        ├── js/app.js            # Lógica cliente y Gantt SVG
        └── images/              # Gantt PNG generados por R</pre>

<h3>Comandos de Ejecución Rápida (Fish Shell)</h3>
<pre># Entrar al proyecto
cd "/home/santii/Documents/Trabajos de Analisis y Diseños de Algoritmos/Proyecto final ada/Proyecto T4 RAGLLM"

# Lanzador directo (sin activar .venv manualmente)
./ejecutar.fish          # Inicia servidor web en http://127.0.0.1:5000
./ejecutar.fish pruebas  # Ejecuta las 5 pruebas funcionales
./ejecutar.fish r        # Ejecuta únicamente el motor R

# O activando el entorno manualmente en fish
source .venv/bin/activate.fish
python src/app.py
deactivate</pre>

</body>
</html>
"""


def main():
    IMG_DIR.mkdir(parents=True, exist_ok=True)

    r_lines = extraer_lineas_r(PROJECT_ROOT / "r_engine" / "km_ga_trenes.R")
    app_lines = extraer_lineas_py(PROJECT_ROOT / "src" / "app.py")
    llm_lines = extraer_lineas_py(PROJECT_ROOT / "src" / "LLM" / "base_llm.py")
    js_lines = extraer_lineas_js(PROJECT_ROOT / "src" / "static" / "js" / "app.js")

    generar_diagrama_1_arquitectura(IMG_DIR / "diag1_arquitectura.png")
    generar_diagrama_2_flujo_kmga(IMG_DIR / "diag2_flujo_kmga.png")
    generar_diagrama_3_rag(IMG_DIR / "diag3_pipeline_rag.png")
    generar_diagrama_4_secuencia(IMG_DIR / "diag4_secuencia_web.png")
    generar_diagrama_5_comparacion(IMG_DIR / "diag5_focus_vs_t4.png")

    html_str = build_html(r_lines, app_lines, llm_lines, js_lines)
    weasyprint.HTML(string=html_str, base_url=str(PROJECT_ROOT)).write_pdf(str(PDF_OUT))
    print(f"PDF generado exitosamente en: {PDF_OUT}")


if __name__ == "__main__":
    main()
