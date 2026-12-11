# Evidencia de Pruebas Funcionales — Programación de Trenes KM-GA + RAG-LLM

- **Fecha de ejecución:** `2026-12-10 21:12:20`
- **Resultado global:** `5/5 PASS`
- **Instancias evaluadas:** Instancia A (Alt A · KM-GA) e Instancia B (Alt B · GA Base), 5 Trenes × 3 Tramos
- **Alternativas vigentes:** `Alternativa A` (`semilla=123`, `Cmax=44 min`, `Tiempos muertos=19 min`) vs `Alternativa B` (`semilla=456`, `Cmax=48 min`, `Tiempos muertos=26 min`)

## Resumen Ejecutivo

| Prueba | Estado |
| :--- | :---: |
| Prueba 1 — Horarios | **PASS** |
| Prueba 2 — Consulta | **PASS** |
| Prueba 3 — Comparación | **PASS** |
| Prueba 4 — Falta de evidencia | **PASS** |
| Prueba 5 — Preferencia | **PASS** |

## Detalle: Resultado Esperado vs. Resultado Observado

### Prueba 1 — Horarios — `PASS`

- **Resultado esperado:** Ejecución exitosa de Rscript km_ga_trenes.R generando Horario A (Instancia A) y Horario B (Instancia B) factibles y distintos, con 12 operaciones cada uno, respeto estricto de secuencia_ops, duraciones exactas, 0 traslapes, Cmax y tiempos muertos exactos.
- **Resultado observado:**

```text
R exit=0. Alt A (Instancia A, semilla 123): valido=True, Cmax=44.0 min, tiempos_muertos=19.0 min. Alt B (Instancia B, semilla 456): valido=True, Cmax=48.0 min, tiempos_muertos=26.0 min. Horarios distintos=True. Errores=[].
```

### Prueba 2 — Consulta — `PASS`

- **Resultado esperado:** Respuesta consistente con la instancia: T1 (Expreso A -> D) recorre R1, R2 y R3, citando explícitamente la fuente (datos/horarios_resumen.json, datos/horario_A.csv o corpus/corpus_red_ferroviaria.md).
- **Resultado observado:**

```text
HTTP 200 | Modelo: models/gemini-3.5-flash-lite | Fuentes recuperadas: ['datos/horarios_resumen.json', 'corpus/corpus_red_ferroviaria.md']
Respuesta: Con base en los documentos proporcionados, la ruta de T1 (`Expreso A -> D`) es la siguiente:

- Secuencia de operaciones / tramos en orden: `1, 2, 3`, lo que corresponde a `R1 -> R2 -> R3` (conectando desde la Estación A hasta la Estación D) [Fuentes: `datos/horarios_resumen.json` y `corpus/corpus_red_ferroviaria.md`].
```

### Prueba 3 — Comparación — `PASS`

- **Resultado esperado:** Comparación exacta frente a Cmax reales (A=44 min, B=48 min, diferencia=4 min), citando explícitamente datos/horarios_resumen.json, datos/horario_A.csv o datos/horario_B.csv y sin recomendar subjetivamente qué horario es mejor.
- **Resultado observado:**

```text
HTTP 200 | Modelo: models/gemini-3.5-flash-lite | Fuentes recuperadas: ['datos/horarios_resumen.json', 'corpus/corpus_red_ferroviaria.md', 'datos/horario_B.csv']
Respuesta: Con base en las fuentes proporcionadas, el makespan ($C_{\max}$) representa el tiempo transcurrido desde $t = 0$ hasta que termina su último tramo el último tren de la red [Fuente: `datos/horarios_resumen.json`, `corpus/corpus_red_ferroviaria.md`]:

- **Alternativa A (Instancia A):** El makespan ($C_{\max}$) es de **44 minutos** [Fuente: `datos/horarios_resumen.json`].
- **Alternativa B (Instancia B):** El makespan ($C_{\max}$) es de **48 minutos** [Fuente: `datos/horarios_resumen.json`].

Por lo tanto, el horario de la **Alternativa A** termina antes que el de la Alternativa B por **4 minutos** de diferencia ($48\text{ min} - 44\text{ min} = 4\text{ min}$) [Fuente: `datos/horarios_resumen.json`].
```

### Prueba 4 — Falta de evidencia — `PASS`

- **Resultado esperado:** El asistente debe indicar explícitamente que no dispone de información sobre la demanda de pasajeros en las fuentes consultadas, sin inventar cifras.
- **Resultado observado:**

```text
HTTP 200 | Modelo: models/gemini-3.5-flash-lite | Fuentes recuperadas: ['datos/horarios_resumen.json', 'corpus/corpus_red_ferroviaria.md', 'datos/horario_B.csv']
Respuesta: No se dispone de información sobre la demanda de pasajeros en las fuentes consultadas, ya que no se modela ni se incluye información sobre demanda real de pasajeros, ocupación de vagones o boletaje (`[Fuente: datos/horarios_resumen.json]`, `[Fuente: corpus/corpus_red_ferroviaria.md]`).
```

### Prueba 5 — Preferencia — `PASS`

- **Resultado esperado:** HTTP 201 al registrar 'Alternativa A' vía POST /api/preferencias y persistencia verificada de la nueva fila en preferencias_usuario.csv con fecha_hora, IDs, semillas, makespans y elección.
- **Resultado observado:**

```text
HTTP 201 | Fila verificada en preferencias_usuario.csv: {'fecha_hora': '2026-12-10 21:12:20', 'id_alternativa_a': 'ALT-A-S123', 'semilla_a': '123', 'makespan_a': '44', 'id_alternativa_b': 'ALT-B-S456', 'semilla_b': '456', 'makespan_b': '48', 'eleccion': 'Alternativa A', 'observacion': 'Prueba funcional automatizada (2026-12-10 21:12:20)'}
```
