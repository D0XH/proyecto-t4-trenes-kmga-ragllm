# Horario Candidato — Alternativa A

- **Identificador:** `Alternativa A`
- **Semilla utilizada:** `123`
- **Configuración del algoritmo:** `KM-GA: Tiempo de procesamiento + STPT, k=2 (60% aleatorio / 40% K-Means)`
- **Parámetros:** `N = 20`, `G = 50`, `k_torneo = 3`, `k = 2`
- **Tiempo de ejecución (s):** `13.6080`
- **Makespan total (Cmax):** `44` minutos
- **Validación estricta de factibilidad:** `VÁLIDO` (secuencias=TRUE, duraciones=TRUE, sin_traslapes=TRUE, makespan=TRUE)

## Tabla de programación — Alternativa A

| alternativa | tren | tramo | inicio (min) | fin (min) | duracion (min) | espera_tren (min) | makespan (min) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| A | T1 | R1 | 0 | 10 | 10 | 0 | 44 |
| A | T5 | R2 | 0 | 6 | 6 | 0 | 44 |
| A | T3 | R3 | 0 | 10 | 10 | 0 | 44 |
| A | T2 | R2 | 6 | 15 | 9 | 6 | 44 |
| A | T4 | R1 | 10 | 24 | 14 | 10 | 44 |
| A | T1 | R2 | 15 | 23 | 8 | 5 | 44 |
| A | T2 | R3 | 15 | 22 | 7 | 0 | 44 |
| A | T3 | R2 | 23 | 30 | 7 | 13 | 44 |
| A | T1 | R3 | 23 | 35 | 12 | 0 | 44 |
| A | T5 | R1 | 24 | 33 | 9 | 18 | 44 |
| A | T4 | R2 | 30 | 40 | 10 | 6 | 44 |
| A | T3 | R1 | 33 | 44 | 11 | 3 | 44 |

## Resumen por tren y por tramo — Alternativa A

- **T1**: finaliza en `t = 35` min; espera acumulada = `5` min.
- **T2**: finaliza en `t = 22` min; espera acumulada = `6` min.
- **T3**: finaliza en `t = 44` min; espera acumulada = `16` min.
- **T4**: finaliza en `t = 40` min; espera acumulada = `16` min.
- **T5**: finaliza en `t = 33` min; espera acumulada = `18` min.

- **Tramo R1**: último uso finaliza en `t = 44` min.
- **Tramo R2**: último uso finaliza en `t = 40` min.
- **Tramo R3**: último uso finaliza en `t = 35` min.
