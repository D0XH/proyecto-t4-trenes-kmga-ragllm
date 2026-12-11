import csv
import json
import os
import random
import time
from typing import Any, Dict, List, Optional, Tuple

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import google.generativeai as genai
from dotenv import load_dotenv
from langchain.embeddings.base import Embeddings
from langchain_community.vectorstores.faiss import FAISS
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from sentence_transformers import SentenceTransformer

DIRECCION_ACTUAL = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(DIRECCION_ACTUAL, "..", ".."))
DEFAULT_CORPUS_DIR = os.path.join(PROJECT_ROOT, "corpus")
DEFAULT_DATOS_DIR = os.path.join(PROJECT_ROOT, "datos")
DEFAULT_FAISS_DIR = os.path.join(DIRECCION_ACTUAL, "faiss_index")

FORMATOS_SOPORTADOS = (".csv", ".json", ".txt", ".pdf", ".md")

# Archivos estructurados de datos/ que alimentan directamente al RAG-LLM
ARCHIVOS_DATOS_RAG = (
    "horario_A.csv",
    "horario_B.csv",
    "horarios_resumen.json",
)

# Markdowns redundantes de horarios que ya NO se indexan (sustituidos por CSV y JSON de datos/)
ARCHIVOS_MD_IGNORADOS = {
    "horario_A.md",
    "horario_B.md",
    "comparativa_horarios.md",
}

MODELOS_PREFERIDOS = [
    "models/gemini-3.5-flash-lite",
    "models/gemini-3.5-flash",
    "models/gemini-3.8-flash",
    "models/gemini-flash-lite-latest",
    "models/gemini-flash-latest",
]

SYSTEM_PROMPT_FERROVIARIO = """Eres un asistente técnico de análisis ferroviario y optimización combinatoria.

REGLAS ESTRICTAS DE RESPUESTA:
1. Responde EXCLUSIVAMENTE con base en los documentos recuperados en el contexto proporcionado (principalmente los archivos CSV y JSON generados en `datos/`, más el documento base de reglas si aparece). No uses conocimiento externo ni hagas suposiciones.
2. Cita SIEMPRE el nombre exacto del archivo fuente (por ejemplo: `datos/horarios_resumen.json`, `datos/horario_A.csv`, `datos/horario_B.csv` o `corpus/corpus_red_ferroviaria.md`) que respalda cada dato, ruta, tiempo o comparación.
3. Si la pregunta solicita datos ausentes en las fuentes (por ejemplo: demanda de pasajeros, costos, tarifas, señalización, clima, andenes, mantenimiento o eventos no documentados), responde explícitamente que no se dispone de esa información en las fuentes consultadas, citando la fuente de supuestos/limitaciones.
4. NUNCA inventes valores, intervalos ni resultados.
5. NUNCA recomiendes qué horario es "mejor", "más conveniente" o "preferible" para el operador. Limítate a describir y comparar objetivamente las métricas disponibles.
6. REGLA DE DESGLOSE DE TIEMPOS MUERTOS: Siempre que el usuario pregunte por tiempos muertos (o compare alternativas respecto a tiempos muertos), entrega OBLIGATORIAMENTE los tres niveles de detalle para cada alternativa (Alternativa A y Alternativa B):
   a) **Tiempos muertos globales** de cada alternativa (con límite en su `Cmax` respectivo) y la diferencia entre A y B.
   b) **Tiempos muertos por tramo de vía / segmento de ruta (`R1`, `R2`, `R3`)**, indicando los minutos muertos y sus intervalos exactos `[inicio-fin]` en los que ningún tren circula por ese tramo hasta `Cmax`.
   c) **Desglose por ruta de tren (`T1` a `T5`)**, indicando para cada ruta (ej. `T1: Expreso A -> D`) su tiempo de espera en estaciones durante el recorrido y su tiempo inactivo respecto al `Cmax`, aclarando explícitamente que la suma que conforma el tiempo muerto global de la red es la de los tramos `R1 + R2 + R3`.
7. Responde en español, de forma clara, estructurada y verificable."""

_MODELO_CACHE: Optional[str] = None
_EMBEDDING_CACHE: Optional["SentenceTransformerEmbeddings"] = None


def configurar_api_gemini() -> bool:
    """Carga variables de entorno desde .env sin exponer la clave."""
    load_dotenv(os.path.join(PROJECT_ROOT, ".env"), override=False)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key:
        genai.configure(api_key=api_key)
        return True
    return False


class SentenceTransformerEmbeddings(Embeddings):
    """Wrapper de embeddings locales all-MiniLM-L6-v2 reutilizado de Focus_T3."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.model_name = model_name
        self.model = SentenceTransformer(model_name)

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return self.model.encode(texts, convert_to_numpy=True).tolist()

    def embed_query(self, text: str) -> List[float]:
        return self.model.encode([text], convert_to_numpy=True)[0].tolist()


def obtener_embedding_model() -> SentenceTransformerEmbeddings:
    global _EMBEDDING_CACHE
    if _EMBEDDING_CACHE is None:
        _EMBEDDING_CACHE = SentenceTransformerEmbeddings()
    return _EMBEDDING_CACHE


def _formatear_json_para_rag(data: Any, nombre_fuente: str) -> List[str]:
    """
    Convierte `horarios_resumen.json` (o cualquier JSON) en bloques semánticos
    limpios preservando TODOS los valores numéricos exactos sin romper llaves
    al hacer chunking en FAISS.
    """
    if not isinstance(data, dict) or "alternativa_A" not in data:
        return [f"[Fuente: {nombre_fuente}]\n{json.dumps(data, ensure_ascii=False, indent=2)}"]

    secciones: List[str] = []

    # 1) Red, definiciones de métricas y supuestos/limitaciones
    red = data.get("red", {})
    defs = data.get("definicion_metricas", {})
    sup = data.get("supuestos_y_limitaciones", {})
    lineas_red = [
        f"RED FERROVIARIA Y SUPUESTOS ({nombre_fuente})",
        f"- Descripción de la red: {red.get('descripcion', '')}",
        f"- Regla de vía única: {red.get('regla_via_unica', '')}",
        f"- Estaciones: {', '.join(red.get('estaciones', []))}",
        f"- Tramos: {', '.join(red.get('tramos', []))}",
        f"- Definición de makespan (Cmax): {defs.get('makespan', '')}",
        f"- Definición de fin_tren: {defs.get('fin_tren', '')}",
        f"- Definición de tiempos muertos: {defs.get('tiempos_muertos', '')}",
        f"- Disponibilidad inicial: {sup.get('disponibilidad_inicial', '')}",
        f"- Espera en estaciones: {sup.get('espera_estaciones', '')}",
        f"- Alcance: {sup.get('alcance', '')}",
    ]
    for item in sup.get("datos_no_modelados", []):
        lineas_red.append(f"- Dato NO modelado / no disponible: {item}")
    secciones.append("\n".join(lineas_red))

    # 2) Instancia A e Instancia B (tiempos por tramo y variaciones)
    inst_a = data.get("instancia_A") or data.get("instancia") or []
    inst_b = data.get("instancia_B") or []
    carga = data.get("carga_tramos", {})

    lineas_inst_a = [f"INSTANCIA A — TIEMPOS DE OCUPACIÓN POR TRAMO PARA ALTERNATIVA A ({nombre_fuente})"]
    for row in inst_a:
        lineas_inst_a.append(
            f"- {row['tren']} ({row['ruta']}, sentido {row['sentido']}): "
            f"secuencia_ops={row['secuencia_ops']} ({row['secuencia_tramos']}); "
            f"R1={row['R1']} min, R2={row['R2']} min, R3={row['R3']} min; "
            f"tiempo_total={row['tiempo_total']} min."
        )
    if "instancia_A" in carga:
        ca = carga["instancia_A"]
        lineas_inst_a.append(
            f"- Carga total por tramo en Instancia A: R1={ca.get('R1')} min, R2={ca.get('R2')} min, "
            f"R3={ca.get('R3')} min, Total ocupación={ca.get('total')} min."
        )
    secciones.append("\n".join(lineas_inst_a))

    if inst_b:
        lineas_inst_b = [f"INSTANCIA B — TIEMPOS DE OCUPACIÓN POR TRAMO PARA ALTERNATIVA B ({nombre_fuente})"]
        for row in inst_b:
            delta_txt = (
                f"variación respecto a Instancia A -> R1:{row.get('delta_R1', 0):+g}, "
                f"R2:{row.get('delta_R2', 0):+g}, R3:{row.get('delta_R3', 0):+g}, "
                f"Total:{row.get('delta_total', 0):+g} min"
            )
            lineas_inst_b.append(
                f"- {row['tren']} ({row['ruta']}, sentido {row['sentido']}): "
                f"secuencia_ops={row['secuencia_ops']} ({row['secuencia_tramos']}); "
                f"R1={row['R1']} min, R2={row['R2']} min, R3={row['R3']} min; "
                f"tiempo_total={row['tiempo_total']} min ({delta_txt})."
            )
        if "instancia_B" in carga:
            cb = carga["instancia_B"]
            lineas_inst_b.append(
                f"- Carga total por tramo en Instancia B: R1={cb.get('R1')} min, R2={cb.get('R2')} min, "
                f"R3={cb.get('R3')} min, Total ocupación={cb.get('total')} min."
            )
        secciones.append("\n".join(lineas_inst_b))

    # 3) Parámetros KM-GA y Comparativa Global (Makespan y Tiempos Muertos)
    params = data.get("parametros_kmga", {})
    comp = data.get("comparativa", {})
    ctrl = data.get("control_semillas", {})
    cmax_a = comp.get("makespan_A")
    cmax_b = comp.get("makespan_B")
    diff_cmax = comp.get("diferencia_makespan")
    mas_corto = comp.get("horario_mas_corto")
    if mas_corto == "EMPATE":
        frase_cmax = f"Empate en makespan: Alternativa A ({cmax_a} min) y Alternativa B ({cmax_b} min), diferencia de 0 minutos."
    else:
        frase_cmax = (
            f"La Alternativa {mas_corto} termina antes por {diff_cmax} minutos "
            f"(Alternativa A: {cmax_a} min vs Alternativa B: {cmax_b} min)."
        )

    lineas_comp = [
        f"COMPARATIVA OBJETIVA ALTERNATIVA A vs ALTERNATIVA B ({nombre_fuente})",
        f"- Comparación de makespan (Cmax): {frase_cmax}",
        f"- Makespan Alternativa A: {cmax_a} min | Makespan Alternativa B: {cmax_b} min | Diferencia absoluta: {diff_cmax} min.",
        f"- Tiempos muertos Alternativa A: {comp.get('tiempos_muertos_A')} min | "
        f"Tiempos muertos Alternativa B: {comp.get('tiempos_muertos_B')} min | "
        f"Diferencia absoluta de tiempos muertos: {comp.get('diferencia_tiempos_muertos')} min "
        f"(menor tiempos muertos: {comp.get('menor_tiempos_muertos')}).",
        f"- Parámetros algorítmicos: N={params.get('N')}, G={params.get('G')}, "
        f"k_torneo={params.get('k_torneo')}, k_clusters={params.get('k_clusters')}, "
        f"prop_aleatoria={params.get('prop_aleatoria')}.",
        f"- Configuración Alternativa A: {params.get('configuracion_A', params.get('configuracion'))}",
        f"- Configuración Alternativa B: {params.get('configuracion_B', params.get('configuracion'))}",
        f"- Control de semillas: semilla_A={ctrl.get('semilla_A')}, "
        f"semilla_solicitada_B={ctrl.get('semilla_solicitada_B')}, "
        f"semilla_final_B={ctrl.get('semilla_final_B')}, "
        f"horarios_distintos={ctrl.get('horarios_distintos')}.",
    ]
    secciones.append("\n".join(lineas_comp))

    # 4) Detalle por alternativa (Tiempos muertos por tramo, fin_tren y validación)
    for clave_alt in ("alternativa_A", "alternativa_B"):
        alt = data.get(clave_alt)
        if not isinstance(alt, dict):
            continue
        tm_tramo = alt.get("tiempos_muertos_por_tramo", {})
        intervalos = alt.get("intervalos_muertos_por_tramo", {})
        tj_fin = alt.get("tj_final", {})
        tm_fin = alt.get("tm_final", {})
        val = alt.get("validacion", {})

        lineas_alt = [
            f"RESUMEN ALTERNATIVA {alt.get('alternativa')} — {alt.get('instancia_nombre', '')} ({nombre_fuente})",
            f"- ID: {alt.get('id')} | Semilla: {alt.get('semilla')} | Configuración: {alt.get('configuracion')}",
            f"- Makespan (Cmax): {alt.get('makespan')} min | Tiempo de ejecución: {alt.get('tiempo_ejecucion')} s",
            f"- Tiempos muertos totales (minutos sin tren por tramo hasta Cmax): {alt.get('tiempos_muertos')} min",
            f"- Tiempos muertos por tramo: R1={tm_tramo.get('R1')} min, R2={tm_tramo.get('R2')} min, R3={tm_tramo.get('R3')} min",
            f"- Validación factibilidad: valido={val.get('valido')}, secuencias_ok={val.get('secuencias_ok')}, "
            f"duraciones_ok={val.get('duraciones_ok')}, sin_traslapes_ok={val.get('sin_traslapes_ok')}, "
            f"makespan_ok={val.get('makespan_ok')}",
            "- Tiempo final por tren (fin_tren): "
            + ", ".join(f"{k}={v} min" for k, v in tj_fin.items()),
            "- Último uso por tramo (Tm_final): "
            + ", ".join(f"{k}={v} min" for k, v in tm_fin.items()),
        ]
        for tramo, huecos in intervalos.items():
            if huecos:
                desc_huecos = ", ".join(
                    f"[{h['inicio']}-{h['fin']}] ({h['duracion']} min)" for h in huecos
                )
            else:
                desc_huecos = "0 min (ocupado continuamente hasta Cmax)"
            lineas_alt.append(f"- Intervalos muertos en {tramo}: {desc_huecos}")
        rutas_tren = alt.get("tiempos_por_ruta_tren", {})
        if isinstance(rutas_tren, dict) and rutas_tren:
            lineas_alt.append("- Detalle por ruta de tren (espera en estaciones e inactividad hasta Cmax):")
            for tr_key, info_tr in rutas_tren.items():
                lineas_alt.append(
                    f"  * {tr_key} ({info_tr.get('ruta', '')} | {info_tr.get('tramos_ruta', '')}): "
                    f"espera_en_estaciones={info_tr.get('espera_en_estaciones')} min, "
                    f"duracion_efectiva={info_tr.get('duracion_efectiva')} min, "
                    f"fin_tren={info_tr.get('fin_tren')} min, "
                    f"tiempo_muerto_tren_hasta_cmax={info_tr.get('tiempo_muerto_tren_hasta_cmax')} min."
                )
        secciones.append("\n".join(lineas_alt))

    # 5) Bloque dedicado y unificado de TIEMPOS MUERTOS (Global + por Tramo R1-R3 + por Ruta de Tren T1-T5)
    etiquetas_tramo = {
        "R1": "R1 (Estación A <-> Estación B)",
        "R2": "R2 (Estación B <-> Estación C)",
        "R3": "R3 (Estación C <-> Estación D)",
    }
    lineas_tm = [
        f"DESGLOSE COMPLETO DE TIEMPOS MUERTOS: GLOBAL, POR TRAMO (R1-R3) Y POR RUTA DE TREN (T1-T5) ({nombre_fuente})",
        f"- Comparativa global: Alternativa A = {comp.get('tiempos_muertos_A')} min (Cmax={cmax_a} min) | "
        f"Alternativa B = {comp.get('tiempos_muertos_B')} min (Cmax={cmax_b} min) | "
        f"Diferencia = {comp.get('diferencia_tiempos_muertos')} min.",
    ]
    for clave_alt in ("alternativa_A", "alternativa_B"):
        alt = data.get(clave_alt)
        if not isinstance(alt, dict):
            continue
        lbl = alt.get("alternativa")
        tm_tot = alt.get("tiempos_muertos")
        tm_tr = alt.get("tiempos_muertos_por_tramo", {})
        inter = alt.get("intervalos_muertos_por_tramo", {})
        lineas_tm.append(
            f"Alternativa {lbl} ({alt.get('instancia_nombre', '')}, Cmax={alt.get('makespan')} min) -> "
            f"Tiempo muerto GLOBAL = {tm_tot} min (suma R1+R2+R3):"
        )
        for r_code in ("R1", "R2", "R3"):
            huecos = inter.get(r_code, [])
            huecos_txt = (
                ", ".join(f"[{h['inicio']}-{h['fin']}] ({h['duracion']} min)" for h in huecos)
                if huecos
                else "0 min sin huecos"
            )
            lineas_tm.append(
                f"  * Tramo {etiquetas_tramo[r_code]}: {tm_tr.get(r_code, 0)} min muertos | intervalos: {huecos_txt}."
            )
        rutas_tren = alt.get("tiempos_por_ruta_tren", {})
        if isinstance(rutas_tren, dict) and rutas_tren:
            lineas_tm.append(f"  * Tiempos por ruta de tren en Alternativa {lbl}:")
            for tr_key, info_tr in rutas_tren.items():
                lineas_tm.append(
                    f"    - Ruta {tr_key} ({info_tr.get('ruta', '')}, tramos {info_tr.get('tramos_ruta', '')}): "
                    f"espera en estaciones = {info_tr.get('espera_en_estaciones')} min; "
                    f"tiempo muerto/inactivo del tren hasta Cmax = {info_tr.get('tiempo_muerto_tren_hasta_cmax')} min "
                    f"(circulación efectiva = {info_tr.get('duracion_efectiva')} min, termina en t={info_tr.get('fin_tren')} min)."
                )
    secciones.append("\n".join(lineas_tm))

    return secciones


def leer_archivo_corpus(ruta_archivo: str, nombre_fuente: Optional[str] = None) -> List[str]:
    """
    Lee archivos .csv, .json, .md, .txt o .pdf y devuelve bloques de texto
    estructurados preservando encabezados y valores exactos para indexación FAISS.
    """
    ext = os.path.splitext(ruta_archivo)[1].lower()
    etiqueta = nombre_fuente or os.path.basename(ruta_archivo)

    if ext == ".csv":
        filas_fmt = [f"TABLA CSV ({etiqueta})"]
        with open(ruta_archivo, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for idx, row in enumerate(reader, start=1):
                pares = " | ".join(f"{k}={v}" for k, v in row.items())
                filas_fmt.append(f"Operación {idx}: {pares}")
        return ["\n".join(filas_fmt)]

    if ext == ".json":
        with open(ruta_archivo, "r", encoding="utf-8") as f:
            data = json.load(f)
        return _formatear_json_para_rag(data, etiqueta)

    if ext in (".md", ".txt"):
        with open(ruta_archivo, "r", encoding="utf-8") as f:
            return [f.read()]

    if ext == ".pdf":
        reader = PdfReader(ruta_archivo)
        paginas = []
        for idx, page in enumerate(reader.pages, start=1):
            texto = page.extract_text() or ""
            if texto.strip():
                paginas.append(f"--- Página {idx} ---\n{texto}")
        return ["\n".join(paginas)]

    raise ValueError(f"Formato no soportado para el corpus: {ext}")


def _recolectar_fuentes(
    corpus_dir: str = DEFAULT_CORPUS_DIR,
    datos_dir: str = DEFAULT_DATOS_DIR,
) -> List[Tuple[str, str]]:
    """
    Devuelve pares (nombre_logico_fuente, ruta_absoluta) priorizando los archivos
    CSV y JSON de datos/ y manteniendo solo el documento base de reglas en corpus/
    si existe (ignorando markdowns redundantes de horarios).
    """
    fuentes: List[Tuple[str, str]] = []

    # 1) Archivos estructurados CSV y JSON generados por R en datos/
    if datos_dir and os.path.isdir(datos_dir):
        for nombre in ARCHIVOS_DATOS_RAG:
            ruta = os.path.join(datos_dir, nombre)
            if os.path.isfile(ruta):
                fuentes.append((f"datos/{nombre}", ruta))

    # 2) Documento base de reglas/supuestos en corpus/ (sin markdowns de horarios)
    if corpus_dir and os.path.isdir(corpus_dir):
        for nombre in sorted(os.listdir(corpus_dir)):
            if nombre in ARCHIVOS_MD_IGNORADOS:
                continue
            ruta = os.path.join(corpus_dir, nombre)
            if os.path.isfile(ruta) and nombre.lower().endswith(FORMATOS_SOPORTADOS):
                fuentes.append((f"corpus/{nombre}", ruta))

    return fuentes


def listar_documentos_corpus(
    corpus_dir: str = DEFAULT_CORPUS_DIR,
    datos_dir: str = DEFAULT_DATOS_DIR,
) -> List[str]:
    """Devuelve los nombres lógicos de los documentos indexados (datos/*.csv, datos/*.json y base)."""
    return [nombre for nombre, _ in _recolectar_fuentes(corpus_dir=corpus_dir, datos_dir=datos_dir)]


def construir_base_desde_corpus(
    corpus_dir: str = DEFAULT_CORPUS_DIR,
    faiss_dir: str = DEFAULT_FAISS_DIR,
    datos_dir: str = DEFAULT_DATOS_DIR,
) -> Tuple[FAISS, SentenceTransformerEmbeddings, List[str]]:
    """Construye y guarda el índice FAISS desde los CSV/JSON de datos/ y el documento base."""
    fuentes = _recolectar_fuentes(corpus_dir=corpus_dir, datos_dir=datos_dir)
    if not fuentes:
        raise FileNotFoundError(
            f"No hay documentos válidos en datos ({datos_dir}) ni corpus ({corpus_dir})."
        )

    splitter = RecursiveCharacterTextSplitter(chunk_size=1400, chunk_overlap=180)
    embedding_model = obtener_embedding_model()

    documentos: List[Document] = []
    nombres_indexados: List[str] = []

    for nombre_logico, ruta in fuentes:
        bloques = leer_archivo_corpus(ruta, nombre_fuente=nombre_logico)
        chunk_counter = 0
        for bloque in bloques:
            bloque_limpio = (bloque or "").strip()
            if not bloque_limpio:
                continue
            chunks = splitter.split_text(bloque_limpio)
            for chunk in chunks:
                chunk_counter += 1
                documentos.append(
                    Document(
                        page_content=chunk,
                        metadata={"source": nombre_logico, "chunk_id": chunk_counter},
                    )
                )
        if chunk_counter > 0:
            nombres_indexados.append(nombre_logico)

    if not documentos:
        raise RuntimeError("Los documentos fuente están vacíos.")

    vectorstore = FAISS.from_documents(documentos, embedding_model)
    os.makedirs(faiss_dir, exist_ok=True)
    vectorstore.save_local(faiss_dir)
    return vectorstore, embedding_model, nombres_indexados


def cargar_base_conocimiento(
    corpus_dir: str = DEFAULT_CORPUS_DIR,
    faiss_dir: str = DEFAULT_FAISS_DIR,
    forzar_reconstruccion: bool = False,
    datos_dir: str = DEFAULT_DATOS_DIR,
) -> Tuple[FAISS, SentenceTransformerEmbeddings, List[str]]:
    """Carga el índice FAISS existente o lo reconstruye desde datos/ y corpus/."""
    archivos = listar_documentos_corpus(corpus_dir=corpus_dir, datos_dir=datos_dir)
    index_file = os.path.join(faiss_dir, "index.faiss")
    if forzar_reconstruccion or not os.path.exists(index_file):
        return construir_base_desde_corpus(
            corpus_dir=corpus_dir,
            faiss_dir=faiss_dir,
            datos_dir=datos_dir,
        )

    embedding_model = obtener_embedding_model()
    vectorstore = FAISS.load_local(
        faiss_dir,
        embeddings=embedding_model,
        allow_dangerous_deserialization=True,
    )
    return vectorstore, embedding_model, archivos


def buscar_contexto(
    pregunta: str,
    vectorstore: FAISS,
    embedding_model: SentenceTransformerEmbeddings,
    top_k: int = 16,
    max_chars: int = 24000,
) -> Tuple[str, List[str]]:
    """Recupera fragmentos relevantes desde FAISS preservando la cita exacta del archivo."""
    ntotal = getattr(vectorstore.index, "ntotal", top_k)
    k_efectivo = max(1, min(top_k, int(ntotal)))

    query_vector = embedding_model.embed_query(pregunta)
    docs_similares = vectorstore.similarity_search_by_vector(query_vector, k=k_efectivo)

    bloques: List[str] = []
    fuentes: List[str] = []
    total_chars = 0

    for doc in docs_similares:
        fuente = doc.metadata.get("source", "desconocido")
        bloque = f"--- [Fuente: {fuente}] ---\n{doc.page_content}"
        if total_chars + len(bloque) > max_chars and bloques:
            break
        bloques.append(bloque)
        total_chars += len(bloque) + 2
        if fuente not in fuentes:
            fuentes.append(fuente)

    return "\n\n".join(bloques), fuentes


def obtener_modelo_disponible(forzar_refresco: bool = False) -> str:
    """Selecciona y cachea el primer modelo Gemini operativo de MODELOS_PREFERIDOS."""
    global _MODELO_CACHE
    if _MODELO_CACHE and not forzar_refresco:
        return _MODELO_CACHE

    if not configurar_api_gemini():
        raise RuntimeError("GEMINI_API_KEY no está configurada en el entorno ni en .env.")

    disponibles = {
        m.name
        for m in genai.list_models()
        if "generateContent" in getattr(m, "supported_generation_methods", [])
    }
    for modelo in MODELOS_PREFERIDOS:
        if modelo in disponibles:
            _MODELO_CACHE = modelo
            return modelo

    raise RuntimeError("Ningún modelo preferido de Gemini está disponible para generateContent.")


def responder_con_gemini(
    pregunta: str,
    vectorstore: FAISS,
    embedding_model: SentenceTransformerEmbeddings,
    reintentos: int = 3,
    top_k: int = 16,
) -> dict:
    """Ejecuta consulta RAG + Gemini garantizando citas exactas a CSV/JSON y cero alucinaciones."""
    if not configurar_api_gemini():
        return {
            "ok": False,
            "respuesta": "No se encontró GEMINI_API_KEY configurada en .env o variables de entorno.",
            "fuentes": [],
            "modelo": None,
        }

    contexto, fuentes = buscar_contexto(
        pregunta=pregunta,
        vectorstore=vectorstore,
        embedding_model=embedding_model,
        top_k=top_k,
    )

    prompt_usuario = (
        f"CONTEXTO RECUPERADO:\n{contexto}\n\n"
        f"PREGUNTA DEL USUARIO:\n{pregunta}\n\n"
        "INSTRUCCIONES FINALES:\n"
        "- Responde únicamente usando los datos del CONTEXTO RECUPERADO.\n"
        "- Cita explícitamente el nombre exacto del archivo fuente (por ejemplo `[Fuente: datos/horarios_resumen.json]`, `datos/horario_A.csv`, `datos/horario_B.csv` o `corpus/corpus_red_ferroviaria.md`) para cada dato.\n"
        "- Si el dato solicitado no existe en el contexto, indica explícitamente que no se dispone de esa información en las fuentes.\n"
        "- Si la pregunta involucra tiempos muertos, incluye SIEMPRE tanto el total global por alternativa como el desglose por tramo (R1, R2, R3) con sus intervalos y el desglose por ruta de tren (T1-T5).\n"
        "- No recomiendes qué horario es mejor."
    )

    try:
        modelo_principal = obtener_modelo_disponible()
    except Exception as exc:
        return {
            "ok": False,
            "respuesta": f"Error al inicializar modelo de Gemini: {exc}",
            "fuentes": fuentes,
            "modelo": None,
        }

    candidatos_modelo = [modelo_principal] + [m for m in MODELOS_PREFERIDOS if m != modelo_principal]

    ultimo_error = None
    for modelo_id in candidatos_modelo:
        modelo = genai.GenerativeModel(
            model_name=modelo_id,
            system_instruction=SYSTEM_PROMPT_FERROVIARIO,
        )
        for intento in range(reintentos):
            try:
                respuesta = modelo.generate_content(
                    prompt_usuario,
                    generation_config=genai.types.GenerationConfig(
                        temperature=0.0,
                        top_p=0.95,
                        max_output_tokens=1024,
                    ),
                )
                texto = (getattr(respuesta, "text", None) or "").strip()
                if not texto:
                    raise ValueError("El modelo devolvió una respuesta vacía.")
                global _MODELO_CACHE
                _MODELO_CACHE = modelo_id
                return {
                    "ok": True,
                    "respuesta": texto,
                    "fuentes": fuentes,
                    "modelo": modelo_id,
                }
            except Exception as exc:
                ultimo_error = exc
                msg = str(exc)
                if "429" in msg and intento < reintentos - 1:
                    espera = 15 + random.randint(1, 5)
                    time.sleep(espera)
                    continue
                if "404" in msg or "not found" in msg.lower():
                    break
                if intento < reintentos - 1:
                    time.sleep(2)

    return {
        "ok": False,
        "respuesta": f"Ocurrió un error al consultar Gemini: {ultimo_error}",
        "fuentes": fuentes,
        "modelo": modelo_principal,
    }
