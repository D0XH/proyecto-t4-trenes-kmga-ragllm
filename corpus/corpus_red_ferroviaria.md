# Base Documental del Sistema Ferroviario y Motor KM-GA

Este documento (`corpus_red_ferroviaria.md`) describe la infraestructura ferroviaria, la instancia de los 5 trenes y 3 tramos, la equivalencia con el problema Job-Shop Scheduling Problem (JSSP), la configuración del algoritmo KM-GA y los supuestos y limitaciones del prototipo académico.

---

## 1. Descripción de la Red Ferroviaria Lineal y Regla de Vía Única

La red ferroviaria modelada es un corredor lineal compuesto por cuatro estaciones y tres tramos de vía única:

`Estación A — R1 — Estación B — R2 — Estación C — R3 — Estación D`

- **Estaciones:** `Estación A`, `Estación B`, `Estación C`, `Estación D`.
- **Tramos de vía única (recursos):**
  - **R1:** conecta `Estación A` con `Estación B` (circulación bidireccional A ↔ B).
  - **R2:** conecta `Estación B` con `Estación C` (circulación bidireccional B ↔ C).
  - **R3:** conecta `Estación C` con `Estación D` (circulación bidireccional C ↔ D).
- **Regla estricta de vía única (capacidad unitaria):** ambos sentidos de circulación de un mismo tramo comparten exactamente el mismo recurso físico de vía única. Cada tramo (`R1`, `R2` o `R3`) tiene **capacidad unitaria** (máximo un tren a la vez). No puede haber dos trenes ocupando el mismo tramo simultáneamente (cero traslapes).

---

## 2. Instancia del Proyecto: 5 Trenes × 3 Tramos

Cada tren tiene una ruta fija (`secuencia_ops`) y tiempos de ocupación determinísticos expresados en **minutos**. El valor `0` en `secuencia_ops` indica relleno para trenes que solo utilizan 2 tramos.

| Tren | Ruta y sentido | `secuencia_ops` | Tramos en orden | R1 (min) | R2 (min) | R3 (min) | Tiempo total |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: |
| **T1** | Expreso A → D | `1, 2, 3` | `R1 → R2 → R3` | 10 | 8 | 12 | 30 min |
| **T2** | Local B → D | `2, 3, 0` | `R2 → R3` | 0 | 9 | 7 | 16 min |
| **T3** | Expreso D → A (contraflujo) | `3, 2, 1` | `R3 → R2 → R1` | 11 | 7 | 10 | 28 min |
| **T4** | Carga A → C | `1, 2, 0` | `R1 → R2` | 14 | 10 | 0 | 24 min |
| **T5** | Local C → A (contraflujo) | `2, 1, 0` | `R2 → R1` | 9 | 6 | 0 | 15 min |

### Detalle por tren
- **Tren T1 (Expreso A → D):** Parte de Estación A hacia Estación D en sentido directo. Su ruta recorre secuencialmente los tramos **R1 → R2 → R3** (`secuencia_ops = 1, 2, 3`), pasando por Estación A, Estación B, Estación C y Estación D. Ocupa `R1` durante 10 minutos, `R2` durante 8 minutos y `R3` durante 12 minutos, con un tiempo total de circulación efectiva de **30 minutos**.
- **Tren T2 (Local B → D):** Parte de Estación B hacia Estación D en sentido directo. Su ruta recorre los tramos **R2 → R3** (`secuencia_ops = 2, 3, 0`). Ocupa `R2` durante 9 minutos y `R3` durante 7 minutos (`R1 = 0`), con un tiempo total de **16 minutos**.
- **Tren T3 (Expreso D → A, contraflujo):** Parte de Estación D hacia Estación A en sentido inverso (contraflujo). Su ruta recorre los tramos **R3 → R2 → R1** (`secuencia_ops = 3, 2, 1`). Ocupa `R3` durante 10 minutos, `R2` durante 7 minutos y `R1` durante 11 minutos, con un tiempo total de **28 minutos**.
- **Tren T4 (Carga A → C):** Parte de Estación A hacia Estación C en sentido directo. Su ruta recorre los tramos **R1 → R2** (`secuencia_ops = 1, 2, 0`). Ocupa `R1` durante 14 minutos y `R2` durante 10 minutos (`R3 = 0`), con un tiempo total de **24 minutos**.
- **Tren T5 (Local C → A, contraflujo):** Parte de Estación C hacia Estación A en sentido inverso (contraflujo). Su ruta recorre los tramos **R2 → R1** (`secuencia_ops = 2, 1, 0`). Ocupa `R2` durante 6 minutos y `R1` durante 9 minutos (`R3 = 0`), con un tiempo total de **15 minutos**.

---

## 3. Equivalencia JSSP → Caso Ferroviario

| Concepto en JSSP | Equivalente en Programación de Trenes |
| :--- | :--- |
| Trabajo $J_i$ ($i = 1..5$) | **Tren $T_i$** con recorrido fijo |
| Máquina $M_j$ ($j = 1..3$) | **Tramo de vía única $R_j$** (capacidad unitaria: máximo 1 tren a la vez) |
| Operación $O_{i,p}$ | **Circulación del tren $T_i$ por un tramo $R_j$** en su paso $p$ |
| Tiempo de procesamiento $p_{ij}$ | **Tiempo de ocupación del tramo** en minutos |
| Precedencia tecnológica y exclusión mutua | Respetar el orden de tramos de cada tren sin traslapes en ningún tramo |
| Makespan ($C_{\max}$) | Tiempo total desde `t = 0` hasta que termina su último tramo el último tren |

---

## 4. Configuración del Algoritmo Genético con K-Means (KM-GA)

Los horarios candidatos (Alternativa A y Alternativa B) se generan en R mediante el algoritmo **KM-GA** con representación matricial `tramos × trenes` (`3 × 5`):

- **Tamaño de población (`N`):** `20` individuos.
- **Generaciones (`G`):** `50` generaciones.
- **Selección por torneo (`k_torneo`):** tamaño `3`.
- **Inicialización híbrida (60% / 40%):**
  - **60% (`12` individuos):** permutaciones aleatorias válidas de `1:5` por cada uno de los `3` tramos.
  - **40% (`8` individuos):** inicialización informada con **K-Means (`k = 2`, distancia euclidiana)** sobre el **Perfil de Agrupamiento (a) Tiempo de procesamiento de los trenes** (vectores de `tiempos_ops`), combinado con la **Regla de Ordenamiento STPT** (*Shortest Total Processing Time*, orden ascendente por tiempo total acumulado) con variaciones controladas intra-clúster para preservar diversidad genética.
- **Operadores evolutivos:** cruce **PMX** fila por fila (~95% de `N`), mutación mixta progresiva (`swap` o `inversión` con tasa `rho_g` creciente de `0.02` a `0.05`) y **elitismo** por makespan.
- **Validación estricta de factibilidad:** cada alternativa exportada se valida automáticamente comprobando (1) respeto estricto de `secuencia_ops`, (2) duraciones exactas iguales a `tiempos_ops`, (3) cero traslapes en `R1`, `R2` y `R3`, y (4) cálculo exacto de `makespan` ($C_{\max}$).

---

## 5. Supuestos y Limitaciones Explícitas

1. **Disponibilidad inicial:** Todos los trenes (`T1`–`T5`) están disponibles para iniciar su recorrido desde `t = 0`.
2. **Espera en estaciones:** Si un tren termina un tramo y el siguiente tramo requerido está ocupado, el tren espera en la estación intermedia sin límite de capacidad en las estaciones ni penalización de consumo energético.
3. **Datos NO modelados (fuera de alcance):** Este modelo **no** incluye ni dispone de información sobre:
   - **Demanda real de pasajeros**, ocupación de vagones o boletaje.
   - **Costos operativos**, tarifas o ingresos.
   - **Tiempos de seguridad adicionales** (*headways*), márgenes de frenado o sistemas de **señalización**.
   - **Asignación de andenes** específicos dentro de cada estación.
   - **Clima**, mantenimiento de vía, fallas mecánicas o prioridad comercial entre trenes.
4. **Alcance académico:** El sistema es un **prototipo académico** de optimización combinatoria y consulta documental RAG-LLM; **no** constituye un modelo operativo ferroviario real ni emite recomendaciones prescriptivas sobre qué horario debe elegir el operador.
