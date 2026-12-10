import csv
import json
import os
import random
import time
from typing import List, Optional, Tuple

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
DEFAULT_FAISS_DIR = os.path.join(DIRECCION_ACTUAL, "faiss_index")

FORMATOS_SOPORTADOS = (".md", ".txt", ".csv", ".json", ".pdf")

MODELOS_PREFERIDOS = [
    "models/gemini-3.5-flash-lite",
    "models/gemini-3.5-flash",
    "models/gemini-3.8-flash",
    "models/gemini-flash-lite-latest",
    "models/gemini-flash-latest",
]

SYSTEM_PROMPT_FERROVIARIO = """Eres un asistente técnico de análisis ferroviario y optimización combinatoria.

REGLAS ESTRICTAS DE RESPUESTA:
1. Responde EXCLUSIVAMENTE con base en los documentos recuperados en el contexto proporcionado. No uses conocimiento externo ni hagas suposiciones.
2. Cita SIEMPRE el nombre exacto del archivo/documento fuente (por ejemplo: `corpus_red_ferroviaria.md`, `horario_A.md`, `horario_B.md`, `comparativa_horarios.md`) que respalda cada dato, ruta, tiempo o comparación.
3. Si la pregunta solicita datos ausentes en las fuentes (por ejemplo: demanda de pasajeros, costos, tarifas, señalización, clima, andenes, mantenimiento o eventos no documentados), responde explícitamente que no se dispone de esa información en las fuentes consultadas, citando el documento de supuestos/limitaciones si aparece en el contexto.
4. NUNCA inventes valores, intervalos ni resultados.
5. NUNCA recomiendes qué horario es "mejor", "más conveniente" o "preferible" para el operador. Limítate a describir y comparar objetivamente las métricas disponibles (como makespan Cmax, tiempos de finalización por tren y esperas acumuladas).
6. Responde en español, de forma clara, precisa y verificable."""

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


def leer_archivo_corpus(ruta_archivo: str) -> str:
    """Lee archivos .md, .txt, .csv, .json o .pdf en texto plano legible para indexación."""
    ext = os.path.splitext(ruta_archivo)[1].lower()

    if ext in (".md", ".txt"):
        with open(ruta_archivo, "r", encoding="utf-8") as f:
            return f.read()

    if ext == ".csv":
        filas = []
        with open(ruta_archivo, "r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            for row in reader:
                filas.append(" | ".join(row))
        return "\n".join(filas)

    if ext == ".json":
        with open(ruta_archivo, "r", encoding="utf-8") as f:
            data = json.load(f)
        return json.dumps(data, ensure_ascii=False, indent=2)

    if ext == ".pdf":
        reader = PdfReader(ruta_archivo)
        paginas = []
        for idx, page in enumerate(reader.pages, start=1):
            texto = page.extract_text() or ""
            if texto.strip():
                paginas.append(f"--- Página {idx} ---\n{texto}")
        return "\n".join(paginas)

    raise ValueError(f"Formato no soportado para el corpus: {ext}")


def listar_documentos_corpus(corpus_dir: str = DEFAULT_CORPUS_DIR) -> List[str]:
    """Devuelve los nombres de archivo válidos ordenados dentro de corpus/."""
    if not os.path.isdir(corpus_dir):
        return []
    archivos = [
        nombre
        for nombre in sorted(os.listdir(corpus_dir))
        if os.path.isfile(os.path.join(corpus_dir, nombre))
        and nombre.lower().endswith(FORMATOS_SOPORTADOS)
    ]
    return archivos


def construir_base_desde_corpus(
    corpus_dir: str = DEFAULT_CORPUS_DIR,
    faiss_dir: str = DEFAULT_FAISS_DIR,
) -> Tuple[FAISS, SentenceTransformerEmbeddings, List[str]]:
    """Construye y guarda el índice FAISS desde los archivos del corpus con metadatos de fuente."""
    archivos = listar_documentos_corpus(corpus_dir)
    if not archivos:
        raise FileNotFoundError(f"No hay documentos válidos en el directorio de corpus: {corpus_dir}")

    splitter = RecursiveCharacterTextSplitter(chunk_size=1200, chunk_overlap=150)
    embedding_model = obtener_embedding_model()

    documentos: List[Document] = []
    for nombre in archivos:
        ruta = os.path.join(corpus_dir, nombre)
        contenido = leer_archivo_corpus(ruta).strip()
        if not contenido:
            continue
        chunks = splitter.split_text(contenido)
        for idx, chunk in enumerate(chunks, start=1):
            documentos.append(
                Document(
                    page_content=chunk,
                    metadata={"source": nombre, "chunk_id": idx},
                )
            )

    if not documentos:
        raise RuntimeError("Los documentos del corpus están vacíos.")

    vectorstore = FAISS.from_documents(documentos, embedding_model)
    os.makedirs(faiss_dir, exist_ok=True)
    vectorstore.save_local(faiss_dir)
    return vectorstore, embedding_model, archivos


def cargar_base_conocimiento(
    corpus_dir: str = DEFAULT_CORPUS_DIR,
    faiss_dir: str = DEFAULT_FAISS_DIR,
    forzar_reconstruccion: bool = False,
) -> Tuple[FAISS, SentenceTransformerEmbeddings, List[str]]:
    """Carga el índice FAISS existente o lo construye desde corpus/."""
    archivos = listar_documentos_corpus(corpus_dir)
    index_file = os.path.join(faiss_dir, "index.faiss")
    if forzar_reconstruccion or not os.path.exists(index_file):
        return construir_base_desde_corpus(corpus_dir=corpus_dir, faiss_dir=faiss_dir)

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
    top_k: int = 10,
    max_chars: int = 15000,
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
    top_k: int = 10,
) -> dict:
    """Ejecuta consulta RAG + Gemini garantizando citas exactas y cero alucinaciones."""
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
        "- Cita explícitamente el nombre del archivo fuente (por ejemplo `[Fuente: ...]` o el nombre exacto del `.md`) para cada dato.\n"
        "- Si el dato solicitado no existe en el contexto, indica explícitamente que no se dispone de esa información en las fuentes.\n"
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
