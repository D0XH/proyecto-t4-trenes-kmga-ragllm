# Evidencia de Pruebas Funcionales — Programación de Trenes KM-GA + RAG-LLM

- **Fecha de ejecución:** `2026-12-09 16:56:10`
- **Resultado global:** `5/5 PASS`
- **Instancia evaluada:** 5 Trenes (`T1`–`T5`) × 3 Tramos (`R1`–`R3`), Red `A — R1 — B — R2 — C — R3 — D`
- **Alternativas vigentes:** `Alternativa A` (`semilla=123`, `Cmax=44 min`) vs `Alternativa B` (`semilla=456`, `Cmax=44 min`)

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

- **Resultado esperado:** Ejecución exitosa de Rscript km_ga_trenes.R generando Horario A y Horario B factibles y distintos entre sí, con 12 operaciones cada uno, respeto estricto de secuencia_ops, duraciones exactas, 0 traslapes en R1-R3 y Cmax exacto.
- **Resultado observado:**

```text
R exit=0. Alt A (semilla 123): valido=True, Cmax=44.0 min, ops=12. Alt B (semilla 456): valido=True, Cmax=44.0 min, ops=12. Horarios distintos=True. Errores=[].
```

### Prueba 2 — Consulta — `PASS`

- **Resultado esperado:** Respuesta consistente con la instancia: T1 (Expreso A -> D) recorre R1 (10 min), R2 (8 min) y R3 (12 min), total 30 min, citando explícitamente el archivo fuente (corpus_red_ferroviaria.md).
- **Resultado observado:**

```text
HTTP 200 | Modelo: models/gemini-3.5-flash-lite | Fuentes recuperadas: ['corpus_red_ferroviaria.md', 'comparativa_horarios.md', 'horario_A.md', 'horario_B.md']
Respuesta: La ruta del tren **T1 (Expreso A → D)** parte de Estación A hacia Estación D en sentido directo, recorriendo secuencialmente los tramos **R1 → R2 → R3** (`secuencia_ops = 1, 2, 3`), pasando por Estación A, Estación B, Estación C y Estación D (`corpus_red_ferroviaria.md`).
```

### Prueba 3 — Comparación — `PASS`

- **Resultado esperado:** Comparación exacta frente a Cmax reales (A=44 min, B=44 min, diferencia=0 min), citando explícitamente el archivo fuente (comparativa_horarios.md / horario_A.md / horario_B.md) y sin recomendar subjetivamente qué horario es mejor.
- **Resultado observado:**

```text
HTTP 200 | Modelo: models/gemini-3.5-flash-lite | Fuentes recuperadas: ['corpus_red_ferroviaria.md', 'comparativa_horarios.md', 'horario_A.md', 'horario_B.md']
Respuesta: Con base en las fuentes consultadas, el makespan total ($C_{\max}$) para ambos horarios es el siguiente:

* **Alternativa A:** Presenta un makespan total de **44 minutos** (`[Fuente: horario_A.md]`).
* **Alternativa B:** Presenta un makespan total de **44 minutos** (`[Fuente: horario_B.md]`).

Por lo tanto, **ningún horario termina antes que el otro**; ambos tienen exactamente el mismo tiempo de finalización global de **44 minutos** (`[Fuente: horario_A.md]`, `[Fuente: horario_B.md]`).

Si se analiza el tiempo de finalización individual por tren, se observan las siguientes diferencias entre la Alternativa B y la Alternativa A (`[Fuente: comparativa_horarios.md]`):
* **T1:** Alternativa A = 35 min | Alternativa B = 35 min (Diferencia: +0 min)
* **T2:** Alternativa A = 22 min | Alternativa B = 42 min (Diferencia: +20 min)
* **T3:** Alternativa A = 44 min | Alternativa B = 44 min (Diferencia: +0 min)
* **T4:** Alternativa A = 40 min | Alternativa B = 40 min (Diferencia: +0 min)
* **T5:** Alternativa A = 33 min | Alternativa B = 33 min (Diferencia: +0 min)

Para el tren individual **T2**, la Alternativa A termina antes (a los 22 minutos frente a los 42 minutos de la Alternativa B), lo que representa una diferencia de 20 minutos (`[Fuente: comparativa_horarios.md]`). El resto de los trenes finalizan en el mismo minuto en ambas alternativas (`[Fuente: comparativa_horarios.md]`).
```

### Prueba 4 — Falta de evidencia — `PASS`

- **Resultado esperado:** El asistente debe indicar explícitamente que no dispone de información sobre la demanda de pasajeros en las fuentes consultadas, sin inventar cifras.
- **Resultado observado:**

```text
HTTP 200 | Modelo: models/gemini-3.5-flash-lite | Fuentes recuperadas: ['corpus_red_ferroviaria.md', 'comparativa_horarios.md', 'horario_A.md', 'horario_B.md']
Respuesta: No se dispone de información sobre la demanda de pasajeros en las fuentes consultadas. 

Según el documento `corpus_red_ferroviaria.md` (en su sección "5. Supuestos y Limitaciones Explícitas"), este modelo no incluye ni dispone de información sobre la demanda real de pasajeros, ocupación de vagones o boletaje [Fuente: `corpus_red_ferroviaria.md`].
```

### Prueba 5 — Preferencia — `PASS`

- **Resultado esperado:** HTTP 201 al registrar 'Alternativa A' vía POST /api/preferencias y persistencia verificada de la nueva fila en preferencias_usuario.csv con fecha_hora, IDs, semillas, makespans y elección.
- **Resultado observado:**

```text
HTTP 201 | Fila verificada en preferencias_usuario.csv: {'fecha_hora': '2026-12-09 16:56:10', 'id_alternativa_a': 'ALT-A-S123', 'semilla_a': '123', 'makespan_a': '44', 'id_alternativa_b': 'ALT-B-S456', 'semilla_b': '456', 'makespan_b': '44', 'eleccion': 'Alternativa A', 'observacion': 'Prueba funcional automatizada (2026-12-09 16:56:10)'}
```
