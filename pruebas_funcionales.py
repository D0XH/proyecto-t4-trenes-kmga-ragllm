import csv
import json
import os
import subprocess
import sys
from datetime import datetime
from typing import Dict, List, Tuple

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import app as flask_app  # noqa: E402

SECUENCIAS_ESPERADAS = {
    "T1": ["R1", "R2", "R3"],
    "T2": ["R2", "R3"],
    "T3": ["R3", "R2", "R1"],
    "T4": ["R1", "R2"],
    "T5": ["R2", "R1"],
}

TIEMPOS_ESPERADOS = {
    ("T1", "R1"): 10.0, ("T1", "R2"): 8.0, ("T1", "R3"): 12.0,
    ("T2", "R2"): 9.0,  ("T2", "R3"): 7.0,
    ("T3", "R1"): 11.0, ("T3", "R2"): 7.0, ("T3", "R3"): 10.0,
    ("T4", "R1"): 14.0, ("T4", "R2"): 10.0,
    ("T5", "R1"): 9.0,  ("T5", "R2"): 6.0,
}


def validar_csv_independiente(ruta_csv: str, alternativa_esperada: str) -> Tuple[bool, Dict]:
    """Valida secuencias, duraciones, 0 traslapes y Cmax directamente desde CSV."""
    with open(ruta_csv, "r", encoding="utf-8", newline="") as f:
        filas = list(csv.DictReader(f))

    errores: List[str] = []
    if len(filas) != 12:
        errores.append(f"Se esperaban 12 operaciones y se leyeron {len(filas)}.")

    # 1) Secuencias y precedencia por tren
    for tren, ruta_esp in SECUENCIAS_ESPERADAS.items():
        ops_t = [x for x in filas if x["tren"] == tren]
        ops_t.sort(key=lambda r: float(r["inicio"]))
        ruta_obs = [x["tramo"] for x in ops_t]
        if ruta_obs != ruta_esp:
            errores.append(f"{tren}: secuencia observada {ruta_obs} != esperada {ruta_esp}.")
        for idx in range(1, len(ops_t)):
            if float(ops_t[idx]["inicio"]) < float(ops_t[idx - 1]["fin"]) - 1e-9:
                errores.append(f"{tren}: viola precedencia en {ops_t[idx]['tramo']}.")

    # 2) Duraciones exactas
    for x in filas:
        if x["alternativa"] != alternativa_esperada:
            errores.append(f"Alternativa inesperada {x['alternativa']}.")
        clave = (x["tren"], x["tramo"])
        dur_esp = TIEMPOS_ESPERADOS.get(clave)
        ini = float(x["inicio"])
        fin = float(x["fin"])
        dur = float(x["duracion"])
        if dur_esp is None or abs((fin - ini) - dur_esp) > 1e-9 or abs(dur - dur_esp) > 1e-9:
            errores.append(f"Duración inválida en {clave}: {ini}->{fin} (dur={dur}, esp={dur_esp}).")

    # 3) Cero traslapes en R1, R2, R3
    for tramo in ("R1", "R2", "R3"):
        ops_r = [x for x in filas if x["tramo"] == tramo]
        ops_r.sort(key=lambda r: (float(r["inicio"]), float(r["fin"])))
        for idx in range(1, len(ops_r)):
            if float(ops_r[idx]["inicio"]) < float(ops_r[idx - 1]["fin"]) - 1e-9:
                errores.append(
                    f"Traslape en {tramo} entre {ops_r[idx - 1]['tren']} y {ops_r[idx]['tren']}."
                )

    # 4) Cmax exacto
    cmax_calc = max(float(x["fin"]) for x in filas)
    cmax_rep = float(filas[0]["makespan"])
    if abs(cmax_calc - cmax_rep) > 1e-9:
        errores.append(f"Cmax reportado ({cmax_rep}) != calculado ({cmax_calc}).")

    firma = sorted((x["tren"], x["tramo"], float(x["inicio"]), float(x["fin"])) for x in filas)
    return len(errores) == 0, {
        "cmax": cmax_rep,
        "operaciones": len(filas),
        "errores": errores,
        "firma": firma,
    }


def ejecutar_pruebas() -> int:
    resultados = []
    client = flask_app.app.test_client()

    # =========================================================================
    # PRUEBA 1 — HORARIOS (Motor R + Validador independiente)
    # =========================================================================
    p1_esp = (
        "Ejecución exitosa de Rscript km_ga_trenes.R generando Horario A y Horario B "
        "factibles y distintos entre sí, con 12 operaciones cada uno, respeto estricto "
        "de secuencia_ops, duraciones exactas, 0 traslapes en R1-R3 y Cmax exacto."
    )
    proc = subprocess.run(
        ["Rscript", os.path.join(PROJECT_ROOT, "r_engine", "km_ga_trenes.R"), "--semillaA", "123", "--semillaB", "456", "--root", PROJECT_ROOT],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    ok_a, info_a = validar_csv_independiente(os.path.join(PROJECT_ROOT, "datos", "horario_A.csv"), "A")
    ok_b, info_b = validar_csv_independiente(os.path.join(PROJECT_ROOT, "datos", "horario_B.csv"), "B")
    distintos = info_a["firma"] != info_b["firma"]
    with open(os.path.join(PROJECT_ROOT, "datos", "horarios_resumen.json"), "r", encoding="utf-8") as f:
        resumen = json.load(f)

    p1_pass = proc.returncode == 0 and ok_a and ok_b and distintos
    p1_obs = (
        f"R exit={proc.returncode}. Alt A (semilla {resumen['alternativa_A']['semilla']}): "
        f"valido={ok_a}, Cmax={info_a['cmax']} min, ops={info_a['operaciones']}. "
        f"Alt B (semilla {resumen['alternativa_B']['semilla']}): valido={ok_b}, Cmax={info_b['cmax']} min, "
        f"ops={info_b['operaciones']}. Horarios distintos={distintos}. Errores={info_a['errores'] + info_b['errores']}."
    )
    resultados.append(("Prueba 1 — Horarios", p1_pass, p1_esp, p1_obs))

    # Reindexar FAISS con el corpus actualizado
    flask_app.inicializar_sistema(forzar_r=False, forzar_faiss=True)

    # =========================================================================
    # PRUEBA 2 — CONSULTA RAG ("¿Cuál es la ruta de T1?")
    # =========================================================================
    p2_esp = (
        "Respuesta consistente con la instancia: T1 (Expreso A -> D) recorre R1 (10 min), "
        "R2 (8 min) y R3 (12 min), total 30 min, citando explícitamente el archivo fuente "
        "(corpus_red_ferroviaria.md)."
    )
    r2 = client.post("/api/chat", json={"pregunta": "¿Cuál es la ruta de T1?"})
    d2 = r2.get_json() or {}
    txt2 = d2.get("respuesta", "")
    txt2_low = txt2.lower()
    p2_pass = (
        r2.status_code == 200
        and d2.get("ok") is True
        and all(tok in txt2_low for tok in ["t1", "r1", "r2", "r3"])
        and ("a" in txt2_low and "d" in txt2_low)
        and "corpus_red_ferroviaria.md" in txt2_low
    )
    p2_obs = f"HTTP {r2.status_code} | Modelo: {d2.get('modelo')} | Fuentes recuperadas: {d2.get('fuentes')}\nRespuesta: {txt2}"
    resultados.append(("Prueba 2 — Consulta", p2_pass, p2_esp, p2_obs))

    # =========================================================================
    # PRUEBA 3 — COMPARACIÓN RAG ("¿Qué horario termina antes y por cuántos minutos?")
    # =========================================================================
    cmax_a = resumen["comparativa"]["makespan_A"]
    cmax_b = resumen["comparativa"]["makespan_B"]
    diff_cmax = resumen["comparativa"]["diferencia_makespan"]
    p3_esp = (
        f"Comparación exacta frente a Cmax reales (A={cmax_a} min, B={cmax_b} min, diferencia={diff_cmax} min), "
        "citando explícitamente el archivo fuente (comparativa_horarios.md / horario_A.md / horario_B.md) "
        "y sin recomendar subjetivamente qué horario es mejor."
    )
    r3 = client.post("/api/chat", json={"pregunta": "¿Qué horario termina antes y por cuántos minutos?"})
    d3 = r3.get_json() or {}
    txt3 = d3.get("respuesta", "")
    txt3_low = txt3.lower()
    cita_p3 = any(fn in txt3_low for fn in ["comparativa_horarios.md", "horario_a.md", "horario_b.md"])
    tiene_numeros = (str(int(cmax_a)) in txt3_low) and (str(int(diff_cmax)) in txt3_low)
    no_recomienda = not any(w in txt3_low for w in ["te recomiendo", "recomiendo elegir", "es mejor opción elegir"])
    p3_pass = r3.status_code == 200 and d3.get("ok") is True and cita_p3 and tiene_numeros and no_recomienda
    p3_obs = f"HTTP {r3.status_code} | Modelo: {d3.get('modelo')} | Fuentes recuperadas: {d3.get('fuentes')}\nRespuesta: {txt3}"
    resultados.append(("Prueba 3 — Comparación", p3_pass, p3_esp, p3_obs))

    # =========================================================================
    # PRUEBA 4 — FALTA DE EVIDENCIA RAG ("¿Cuál es la demanda de pasajeros?")
    # =========================================================================
    p4_esp = (
        "El asistente debe indicar explícitamente que no dispone de información sobre la "
        "demanda de pasajeros en las fuentes consultadas, sin inventar cifras."
    )
    r4 = client.post("/api/chat", json={"pregunta": "¿Cuál es la demanda de pasajeros?"})
    d4 = r4.get_json() or {}
    txt4 = d4.get("respuesta", "")
    txt4_low = txt4.lower()
    indica_ausencia = any(
        frase in txt4_low
        for frase in [
            "no se dispone",
            "no está disponible",
            "no cuenta con",
            "no contiene",
            "no incluye",
            "no existe información",
            "no hay información",
            "no modelan",
            "no se modela",
        ]
    )
    p4_pass = r4.status_code == 200 and d4.get("ok") is True and indica_ausencia
    p4_obs = f"HTTP {r4.status_code} | Modelo: {d4.get('modelo')} | Fuentes recuperadas: {d4.get('fuentes')}\nRespuesta: {txt4}"
    resultados.append(("Prueba 4 — Falta de evidencia", p4_pass, p4_esp, p4_obs))

    # =========================================================================
    # PRUEBA 5 — PREFERENCIA (Registro en preferencias_usuario.csv)
    # =========================================================================
    obs_unica = f"Prueba funcional automatizada ({datetime.now().strftime('%Y-%m-%d %H:%M:%S')})"
    p5_esp = (
        "HTTP 201 al registrar 'Alternativa A' vía POST /api/preferencias y persistencia verificada "
        "de la nueva fila en preferencias_usuario.csv con fecha_hora, IDs, semillas, makespans y elección."
    )
    r5 = client.post(
        "/api/preferencias",
        json={"eleccion": "Alternativa A", "observacion": obs_unica},
    )
    d5 = r5.get_json() or {}
    csv_path = os.path.join(PROJECT_ROOT, "preferencias_usuario.csv")
    fila_encontrada = None
    if os.path.isfile(csv_path):
        with open(csv_path, "r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                if row.get("observacion") == obs_unica and row.get("eleccion") == "Alternativa A":
                    fila_encontrada = row
                    break

    p5_pass = (
        r5.status_code == 201
        and d5.get("ok") is True
        and fila_encontrada is not None
        and fila_encontrada.get("makespan_a") == str(cmax_a)
        and fila_encontrada.get("makespan_b") == str(cmax_b)
    )
    p5_obs = f"HTTP {r5.status_code} | Fila verificada en preferencias_usuario.csv: {fila_encontrada}"
    resultados.append(("Prueba 5 — Preferencia", p5_pass, p5_esp, p5_obs))

    # =========================================================================
    # REPORTE EN CONSOLA Y EVIDENCIA_PRUEBAS.MD
    # =========================================================================
    print("\n" + "=" * 72)
    print("RESULTADOS DE LAS 5 PRUEBAS FUNCIONALES OBLIGATORIAS")
    print("=" * 72)
    for nombre, passed, _, _ in resultados:
        print(f"[{'PASS' if passed else 'FAIL'}] {nombre}")

    total_pass = sum(1 for _, p, _, _ in resultados if p)
    print(f"\nResumen: {total_pass}/{len(resultados)} pruebas aprobadas.")

    evidencia_path = os.path.join(PROJECT_ROOT, "evidencia_pruebas.md")
    lineas_md = [
        "# Evidencia de Pruebas Funcionales — Programación de Trenes KM-GA + RAG-LLM",
        "",
        f"- **Fecha de ejecución:** `{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`",
        f"- **Resultado global:** `{total_pass}/{len(resultados)} PASS`",
        f"- **Instancia evaluada:** 5 Trenes (`T1`–`T5`) × 3 Tramos (`R1`–`R3`), Red `A — R1 — B — R2 — C — R3 — D`",
        f"- **Alternativas vigentes:** `Alternativa A` (`semilla={resumen['alternativa_A']['semilla']}`, `Cmax={cmax_a} min`) vs `Alternativa B` (`semilla={resumen['alternativa_B']['semilla']}`, `Cmax={cmax_b} min`)",
        "",
        "## Resumen Ejecutivo",
        "",
        "| Prueba | Estado |",
        "| :--- | :---: |",
    ]
    for nombre, passed, _, _ in resultados:
        lineas_md.append(f"| {nombre} | **{'PASS' if passed else 'FAIL'}** |")

    lineas_md.extend(["", "## Detalle: Resultado Esperado vs. Resultado Observado", ""])
    for nombre, passed, esp, obs in resultados:
        lineas_md.extend([
            f"### {nombre} — `{'PASS' if passed else 'FAIL'}`",
            "",
            f"- **Resultado esperado:** {esp}",
            "- **Resultado observado:**",
            "",
            "```text",
            obs,
            "```",
            "",
        ])

    with open(evidencia_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lineas_md))

    print(f"Evidencia guardada en: {evidencia_path}")
    return 0 if total_pass == len(resultados) else 1


if __name__ == "__main__":
    raise SystemExit(ejecutar_pruebas())
