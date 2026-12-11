# Base Documental del Sistema Ferroviario y Motor KM-GA / GA Base

Este documento (`corpus/corpus_red_ferroviaria.md`) describe la infraestructura ferroviaria, las dos instancias utilizadas (Instancia A e Instancia B), la equivalencia con el Job-Shop Scheduling Problem (JSSP), la definición de tiempos muertos y los supuestos y limitaciones del prototipo académico. Los horarios detallados y métricas numéricas se consultan directamente desde `datos/horario_A.csv`, `datos/horario_B.csv` y `datos/horarios_resumen.json`.

---

## 1. Descripción de la Red Ferroviaria Lineal y Regla de Vía Única

La red ferroviaria modelada es un corredor lineal compuesto por cuatro estaciones y tres tramos de vía única:

`Estación A — R1 — Estación B — R2 — Estación C — R3 — Estación D`

- **Estaciones:** `Estación A`, `Estación B`, `Estación C`, `Estación D`.
- **Tramos de vía única (recursos):**
  - **R1:** conecta `Estación A` con `Estación B` (circulación bidireccional A ↔ B).
  - **R2:** conecta `Estación B` con `Estación C` (circulación bidireccional B ↔ C).
  - **R3:** conecta `Estación C` con `Estación D` (circulación bidireccional C ↔ D).
- **Regla estricta de vía única (capacidad unitaria):** ambos sentidos de circulación de un mismo tramo comparten exactamente el mismo recurso físico de vía única. Cada tramo (`R1`, `R2` o `R3`) tiene **capacidad unitaria** (máximo un tren a la vez, cero traslapes).

---

## 2. Dos Instancias Evaluadas (5 Trenes × 3 Tramos)

Ambas instancias conservan exactamente las mismas rutas (`secuencia_ops`), variando únicamente los tiempos de ocupación por tramo (en minutos):

### Instancia A (Base — utilizada en Alternativa A con KM-GA 60/40)

| Tren | Ruta y sentido | `secuencia_ops` | Tramos en orden | R1 (min) | R2 (min) | R3 (min) | Tiempo total |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: |
| **T1** | Expreso A → D | `1, 2, 3` | `R1 → R2 → R3` | 10 | 8 | 12 | 30 min |
| **T2** | Local B → D | `2, 3, 0` | `R2 → R3` | 0 | 9 | 7 | 16 min |
| **T3** | Expreso D → A (contraflujo) | `3, 2, 1` | `R3 → R2 → R1` | 11 | 7 | 10 | 28 min |
| **T4** | Carga A → C | `1, 2, 0` | `R1 → R2` | 14 | 10 | 0 | 24 min |
| **T5** | Local C → A (contraflujo) | `2, 1, 0` | `R2 → R1` | 9 | 6 | 0 | 15 min |

- Carga total por tramo (Instancia A): `R1 = 44 min`, `R2 = 40 min`, `R3 = 29 min` (Total = `113 min`).

### Instancia B (Variación ligera ±1 min — utilizada en Alternativa B con GA Base 100% aleatorio)

| Tren | Ruta y sentido | `secuencia_ops` | Tramos en orden | R1 (min) | R2 (min) | R3 (min) | Tiempo total |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: |
| **T1** | Expreso A → D | `1, 2, 3` | `R1 → R2 → R3` | 11 (+1) | 7 (-1) | 11 (-1) | 29 min (-1) |
| **T2** | Local B → D | `2, 3, 0` | `R2 → R3` | 0 | 10 (+1) | 8 (+1) | 18 min (+2) |
| **T3** | Expreso D → A (contraflujo) | `3, 2, 1` | `R3 → R2 → R1` | 12 (+1) | 8 (+1) | 9 (-1) | 29 min (+1) |
| **T4** | Carga A → C | `1, 2, 0` | `R1 → R2` | 15 (+1) | 11 (+1) | 0 | 26 min (+2) |
| **T5** | Local C → A (contraflujo) | `2, 1, 0` | `R2 → R1` | 10 (+1) | 6 (0) | 0 | 16 min (+1) |

- Carga total por tramo (Instancia B): `R1 = 48 min`, `R2 = 42 min`, `R3 = 28 min` (Total = `118 min`).

---

## 3. Definición de Métricas Clave

- **Makespan ($C_{\max}$):** Tiempo total transcurrido desde `t = 0` hasta que el último tren termina su último tramo.
- **Fin por tren (`fin_tren`):** Minuto exacto en que cada tren completa el último tramo de su recorrido.
- **Tiempos muertos:** Suma de todos los minutos dentro del intervalo `[0, Cmax]` en los que cada tramo (`R1`, `R2`, `R3`) permanece libre sin ningún tren circulando. Matemáticamente, para cada tramo $r$, $\text{tiempo\_muerto}_r = C_{\max} - \text{ocupación}_r$, y el total es la suma sobre los 3 tramos.

---

## 4. Configuración Algorítmica

- **Parámetros comunes:** `N = 20`, `G = 50`, `k_torneo = 3`, cruce PMX fila por fila, mutación mixta progresiva (`swap` / `inversión`) y elitismo por makespan.
- **Alternativa A (Instancia A):** KM-GA híbrido con 60% población inicial aleatoria (12 individuos) y 40% inicialización informada con K-Means (`k = 2`) sobre tiempos de procesamiento + regla STPT (8 individuos).
- **Alternativa B (Instancia B):** GA Base con 100% población inicial aleatoria (20 individuos, sin K-Means).

---

## 5. Supuestos y Limitaciones Explícitas

1. **Disponibilidad inicial:** Todos los trenes (`T1`–`T5`) están disponibles desde `t = 0`.
2. **Espera en estaciones:** Si un tren termina un tramo y el siguiente tramo está ocupado, espera en la estación sin límite de capacidad.
3. **Datos NO modelados (fuera de alcance):** Este sistema **no** incluye ni dispone de información sobre **demanda real de pasajeros**, ocupación de vagones, boletaje, costos operativos, tarifas, tiempos de seguridad adicionales (*headways*), señalización, asignación de andenes, clima ni mantenimiento.
4. **Alcance académico:** Es un prototipo académico de optimización combinatoria y consulta documental RAG-LLM; no emite recomendaciones prescriptivas sobre qué horario es mejor.
