# Programación Simplificada de Trenes con KM-GA (R) + Plataforma RAG-LLM (Gemini API)

Aplicación web unificada que adapta el **Algoritmo Genético con K-Means (KM-GA)** en **R** al problema de **programación simplificada de trenes en vía única (5 Trenes × 3 Tramos)** y lo integra con un asistente documental **RAG-LLM (FAISS + SentenceTransformers + API de Gemini)** y un registro persistente de preferencias del usuario.

---

## 1. Estructura de Carpetas

```text
Proyecto T4 RAGLLM/
├── .env                         # Clave GEMINI_API_KEY (excluido de control de versiones)
├── .env.example                 # Plantilla sin clave para configuración
├── .gitignore                   # Excluye .env, venv/, índices FAISS y cachés
├── requirements.txt             # Dependencias Python (UTF-8)
├── README.md                    # Guía de instalación, ejecución y trazabilidad
├── pruebas_funcionales.py       # Script ejecutable de las 5 pruebas obligatorias
├── evidencia_pruebas.md         # Reporte Resultado Esperado vs. Observado
├── preferencias_usuario.csv     # Historial de elecciones (Alternativa A / B / Indiferencia)
├── r_engine/
│   └── km_ga_trenes.R           # Motor KM-GA en R, validador estricto, exportador y Gantt
├── corpus/
│   ├── corpus_red_ferroviaria.md # Base documental ferroviaria + supuestos/limitaciones
│   ├── horario_A.md             # Horario candidato A generado por R
│   ├── horario_B.md             # Horario candidato B generado por R
│   └── comparativa_horarios.md  # Comparativa objetiva A vs B generada por R
├── datos/
│   ├── horario_A.csv            # Programación estructurada de A
│   ├── horario_B.csv            # Programación estructurada de B
│   ├── horarios_combinados.csv  # Tabla unificada A y B
│   └── horarios_resumen.json    # Metadatos, clústeres, validación y métricas
└── src/
    ├── app.py                   # Backend Flask unificado + puente Rscript + API REST
    ├── LLM/
    │   ├── __init__.py
    │   ├── base_llm.py          # Motor RAG (FAISS, all-MiniLM-L6-v2, Gemini API)
    │   └── faiss_index/         # Índice vectorial generado automáticamente
    ├── templates/
    │   └── index.html           # Interfaz todo-en-uno ferroviaria
    └── static/
        ├── css/styles.css       # Estilos de la interfaz
        ├── js/app.js            # Lógica cliente (KM-GA, Gantt SVG, Chat RAG, Preferencias)
        └── images/              # Gráficas Gantt PNG generadas por R (A, B y comparativo)
```

---

## 2. Requisitos Previos

- **R** (`Rscript >= 4.2`) con los paquetes:
  - `jsonlite`
  - `ggplot2`
  - `gridExtra`
- **Python 3.11** (entorno virtual local en `.venv/`).

---

## 3. Instalación y Configuración Segura de `GEMINI_API_KEY`

1. **Crear o verificar el entorno virtual Python 3.11** (si no existe `.venv/`):
   ```bash
   python3.11 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```
2. **Configurar la API Key de Gemini** (nunca escribirla en el código fuente):
   - Copia `.env.example` a `.env`:
     ```bash
     cp .env.example .env
     ```
   - Edita `.env` y coloca tu clave:
     ```env
     GEMINI_API_KEY=TU_CLAVE_DE_GEMINI
     ```
   - Alternativamente, exporta la variable en tu sesión de terminal:
     ```bash
     export GEMINI_API_KEY="TU_CLAVE_DE_GEMINI"
     ```

---

## 4. Ejecución de la Aplicación y Pruebas

### A) Ejecutar únicamente el motor KM-GA en R (opcional, la app también lo invoca)
```bash
Rscript r_engine/km_ga_trenes.R --semillaA 123 --semillaB 456
```

### B) Iniciar la aplicación web unificada
```bash
.venv/bin/python src/app.py
```
Abrir en el navegador: **http://127.0.0.1:5000**

Desde la interfaz puedes:
1. Visualizar la red `Estación A — R1 — Estación B — R2 — Estación C — R3 — Estación D`, la tabla de los 5 trenes y regenerar las **Alternativas A y B** con distintas semillas desde R.
2. Comparar los **Diagramas de Gantt** (tanto el SVG interactivo sincronizado como los PNG generados con `ggplot2` en R).
3. Realizar consultas al **RAG-LLM (Gemini API)** con citación obligatoria de fuentes y respeto estricto de evidencia.
4. Registrar la **preferencia del operador** (`Alternativa A`, `Alternativa B` o `Indiferencia`) en `preferencias_usuario.csv`.

### C) Ejecutar las 5 pruebas funcionales obligatorias
```bash
.venv/bin/python pruebas_funcionales.py
```
Este script ejecuta de extremo a extremo las 5 pruebas y genera automáticamente [`evidencia_pruebas.md`](evidencia_pruebas.md).

### D) Usuarios de fish shell
En **fish**, el comando `source .venv/bin/activate` (de bash) **no funciona**. Usa `activate.fish` dentro de la carpeta del proyecto (entre comillas por los espacios y la `ñ` de la ruta):

```fish
cd "/home/santii/Documents/Trabajos de Analisis y Diseños de Algoritmos/Proyecto final ada/Proyecto T4 RAGLLM"
source .venv/bin/activate.fish
python src/app.py
# o para ejecutar las pruebas:
python pruebas_funcionales.py
deactivate
```

También puedes usar directamente el lanzador incluido `./ejecutar.fish` sin activar manualmente el entorno:
```fish
./ejecutar.fish          # Inicia la aplicación web en http://127.0.0.1:5000
./ejecutar.fish pruebas  # Ejecuta las 5 pruebas funcionales
./ejecutar.fish r        # Ejecuta únicamente el motor KM-GA en R
```

---

## 5. Trazabilidad: Qué se Reutilizó vs. Qué se Modificó / Creó

| Componente / Archivo | Origen | Qué se reutilizó y qué se adaptó |
| :--- | :--- | :--- |
| **`r_engine/km_ga_trenes.R`** | Adaptado de `JSSP_AGS v3.R` | Se reutilizó intacta la lógica evolutiva (`cruza_pmx`, `evaluar_poblacion`, selección por torneo, mutación mixta progresiva y elitismo por makespan). Se adaptó a `5 trenes × 3 tramos`, se hizo explícito el estado `completado` para `0` de relleno en `decodificar_evaluar`, y se agregaron K-Means (`k=2`) + STPT (`40%`), control automático de semillas (`A != B`), `validar_horario()`, exportación CSV/JSON/MD y Gantt comparativos con `ggplot2` + `gridExtra`. |
| **`src/LLM/base_llm.py`** | Adaptado de `Focus_T3/src/LLM/base_llm.py` | Se reutilizó `SentenceTransformerEmbeddings` (`all-MiniLM-L6-v2`), `FAISS`, `RecursiveCharacterTextSplitter`, `dotenv` (`GEMINI_API_KEY`) y el ciclo de invocación/reintentos de `google-generativeai`. Se eliminó SQLite de ferretería y rutas Windows de OCR; se añadió soporte multi-formato (`.md`, `.txt`, `.csv`, `.json`, `.pdf`), metadatos `[Fuente: <archivo>]`, `temperature=0.0` y el `system_instruction` estricto ferroviario. |
| **`src/app.py`** | Adaptado de `Focus_T3/src/app.py` | Se reutilizó el servidor Flask + `flask-cors` y el flujo `/api/chat`. Se eliminó la lógica de login/ferretería/validación rígida por `producto` y se añadieron el puente `subprocess` hacia `Rscript` (`/api/ejecutar_kmga`), `/api/estado`, reconstrucción automática de FAISS y persistencia de `/api/preferencias` en `preferencias_usuario.csv`. |
| **`src/templates/index.html`, `styles.css`, `app.js`** | Nuevo / Reemplaza vistas de `Focus_T3` | Reemplaza las vistas de ferretería/inmobiliaria por una sola interfaz ferroviaria unificada con red lineal, tablas A/B, Gantt comparativo (R PNG + SVG interactivo), chat RAG con citas y tabla en vivo de preferencias. |
| **`corpus/corpus_red_ferroviaria.md`** | Nuevo (Fase 2) | Corpus documental completo con red, tabla `T1`–`T5`, equivalencia JSSP, configuración KM-GA y supuestos/limitaciones explícitas. |
| **`pruebas_funcionales.py` y `evidencia_pruebas.md`** | Nuevo (Fase 4) | Suite automatizada de las 5 pruebas obligatorias y su reporte de resultados observados. |
