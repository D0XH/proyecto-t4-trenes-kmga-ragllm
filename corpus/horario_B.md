# Horario Candidato — Alternativa B

- **Identificador:** `Alternativa B`
- **Semilla utilizada:** `557`
- **Configuración del algoritmo:** `KM-GA: Tiempo de procesamiento + STPT, k=2 (60% aleatorio / 40% K-Means)`
- **Parámetros:** `N = 20`, `G = 50`, `k_torneo = 3`, `k = 2`
- **Tiempo de ejecución (s):** `12.8980`
- **Makespan total (Cmax):** `44` minutos
- **Validación estricta de factibilidad:** `VÁLIDO` (secuencias=TRUE, duraciones=TRUE, sin_traslapes=TRUE, makespan=TRUE)

## Tabla de programación — Alternativa B

| alternativa | tren | tramo | inicio (min) | fin (min) | duracion (min) | espera_tren (min) | makespan (min) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| B | T4 | R1 | 0 | 14 | 14 | 0 | 44 |
| B | T2 | R2 | 0 | 9 | 9 | 0 | 44 |
| B | T3 | R3 | 0 | 10 | 10 | 0 | 44 |
| B | T5 | R2 | 9 | 15 | 6 | 9 | 44 |
| B | T2 | R3 | 10 | 17 | 7 | 1 | 44 |
| B | T1 | R1 | 14 | 24 | 10 | 14 | 44 |
| B | T3 | R2 | 15 | 22 | 7 | 5 | 44 |
| B | T5 | R1 | 24 | 33 | 9 | 9 | 44 |
| B | T1 | R2 | 24 | 32 | 8 | 0 | 44 |
| B | T4 | R2 | 32 | 42 | 10 | 18 | 44 |
| B | T1 | R3 | 32 | 44 | 12 | 0 | 44 |
| B | T3 | R1 | 33 | 44 | 11 | 11 | 44 |

## Resumen por tren y por tramo — Alternativa B

- **T1**: finaliza en `t = 44` min; espera acumulada = `14` min.
- **T2**: finaliza en `t = 17` min; espera acumulada = `1` min.
- **T3**: finaliza en `t = 44` min; espera acumulada = `16` min.
- **T4**: finaliza en `t = 42` min; espera acumulada = `18` min.
- **T5**: finaliza en `t = 33` min; espera acumulada = `18` min.

- **Tramo R1**: último uso finaliza en `t = 44` min.
- **Tramo R2**: último uso finaliza en `t = 42` min.
- **Tramo R3**: último uso finaliza en `t = 44` min.
