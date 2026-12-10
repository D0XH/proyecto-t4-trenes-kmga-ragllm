# Comparativa Objetiva de Horarios — Alternativa A vs Alternativa B

Este documento compara objetivamente las métricas de los dos horarios factibles y distintos generados por el motor KM-GA en R, sin emitir recomendaciones ni juicios de valor.

## Métricas globales

| Métrica | Alternativa A | Alternativa B |
| :--- | :---: | :---: |
| Semilla utilizada | 123 | 557 |
| Configuración | KM-GA: Tiempo de procesamiento + STPT, k=2 (60% aleatorio / 40% K-Means) | KM-GA: Tiempo de procesamiento + STPT, k=2 (60% aleatorio / 40% K-Means) |
| Makespan (Cmax) | 44 min | 44 min |
| Tiempo de ejecución | 13.6080 s | 12.8980 s |
| Espera acumulada de trenes | 61 min | 67 min |
| Validación estricta (0 traslapes) | VÁLIDO | VÁLIDO |

## Comparación de tiempo de finalización (Makespan)

- **Resultado de comparación temporal:** Ambas alternativas tienen exactamente el mismo makespan de 44 minutos (diferencia de 0 minutos).
- **Diferencia absoluta de makespan:** `0` minutos.
- **Control automático de semillas para B:** semilla solicitada = `557`; semilla final utilizada = `557`; semillas evaluadas = `557`.

## Tiempo de finalización por tren (minutos)

| Tren | Fin en Alternativa A (min) | Fin en Alternativa B (min) | Diferencia (B - A) |
| :--- | :---: | :---: | :---: |
| T1 | 35 | 44 | +9 |
| T2 | 22 | 17 | -5 |
| T3 | 44 | 44 | +0 |
| T4 | 40 | 42 | +2 |
| T5 | 33 | 33 | +0 |
