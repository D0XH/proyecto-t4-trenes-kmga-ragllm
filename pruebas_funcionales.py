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

TIEMPOS_ESPERADOS_A = {
    ("T1", "R1"): 10.0, ("T1", "R2"): 8.0,  ("T1", "R3"): 12.0,
    ("T2", "R2"): 9.0,  ("T2", "R3"): 7.0,
    ("T3", "R1"): 11.0, ("T3", "R2"): 7.0,  ("T3", "R3"): 10.0,
    ("T4", "R1"): 14.0, ("T4", "R2"): 10.0,
    ("T5", "R1"): 9.0,  ("T5", "R2"): 6.0,
}

TIEMPOS_ESPERADOS_B = {
    ("T1", "R1"): 11.0, ("T1", "R2"): 7.0,  ("T1", "R3"): 11.0,
    ("T2", "R2"): 10.0, ("T2", "R3"): 8.0,
    ("T3", "R1"): 12.0, ("T3", "R2"): 8.0,  ("T3", "R3"): 9.0,
    ("T4", "R1"): 15.0, ("T4", "R2"): 11.0,
    ("T5", "R1"): 10.0, ("T5", "R2"): 6.0,
}


def validar_csv_independiente(
    ruta_csv: str,
    alternativa_esperada: str,
    tiempos_esperados: Dict[Tuple[str, str], float],
) -> Tuple[bool, Dict]:
    """Valida secuencias, duraciones, 0 traslapes, fin_tren, Cmax y tiempos muertos desde CSV."""
    with open(ruta_csv, "r", encoding="utf-8", newline="") as f:
        filas = list(csv.DictReader(f))

    errores: List[str] = []
    if len(filas) != 12:
        errores.append(f"Se esperaban 12 operaciones y se leyeron {len(filas)}.")

    # 1) Secuencias, precedencia y fin_tren
    for tren, ruta_esp in SECUENCIAS_ESPERADAS.items():
        ops_t = [x for x in filas if x["tren"] == tren]
        ops_t.sort(key=lambda r: float(r["inicio"]))
        ruta_obs = [x["tramo"] for x in ops_t]
        if ruta_obs != ruta_esp:
            errores.append(f"{tren}: secuencia observada {ruta_obs} != esperada {ruta_esp}.")
        for idx in range(1, len(ops_t)):
            if float(ops_t[idx]["inicio"]) < float(ops_t[idx - 1]["fin"]) - 1e-9:
                errores.append(f"{tren}: viola precedencia en {ops_t[idx]['tramo']}.")
        if ops_t and "fin_tren" in ops_t[0]:
            fin_real = max(float(x["fin"]) for x in ops_t)
            for x in ops_t:
                if abs(float(x["fin_tren"]) - fin_real) > 1e-9:
                    errores.append(f"{tren}: fin_tren ({x['fin_tren']}) != real ({fin_real}).")

    # 2) Duraciones exactas
    for x in filas:
        if x["alternativa"] != alternativa_esperada:
            errores.append(f"Alternativa inesperada {x['alternativa']}.")
        clave = (x["tren"], x["tramo"])
        dur_esp = tiempos_esperados.get(clave)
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

    # 4) Cmax exacto y Tiempos muertos exactos (sum_r (Cmax - ocupacion_r))
    cmax_calc = max(float(x["fin"]) for x in filas)
    cmax_rep = float(filas[0]["makespan"])
    if abs(cmax_calc - cmax_rep) > 1e-9:
        errores.append(f"Cmax reportado ({cmax_rep}) != calculado ({cmax_calc}).")

    ocupacion_total = sum(float(x["duracion"]) for x in filas)
    muertos_calc = 3.0 * cmax_calc - ocupacion_total
    muertos_rep = float(filas[0]["tiempos_muertos"])
    if abs(muertos_calc - muertos_rep) > 1e-9:
        errores.append(f"Tiempos muertos reportados ({muertos_rep}) != calculados ({muertos_calc}).")

    firma = sorted((x["tren"], x["tramo"], float(x["inicio"]), float(x["fin"])) for x in filas)
    return len(errores) == 0, {
        "cmax": cmax_rep,
        "tiempos_muertos": muertos_rep,
        "operaciones": len(filas),
        "errores": errores,
        "firma": firma,
    }


def ejecutar_pruebas() -> int:
    resultados = []
    client = flask_app.app.test_client()

    # =========================================================================
    # PRUEBA 1 — HORARIOS (Motor R + Validador independiente para Instancia A y B)
    # =========================================================================
    p1_esp = (
        "Ejecución exitosa de Rscript km_ga_trenes.R generando Horario A (Instancia A) y "
        "Horario B (Instancia B) factibles y distintos, con 12 operaciones cada uno, respeto "
        "estricto de secuencia_ops, duraciones exactas, 0 traslapes, Cmax y tiempos muertos exactos."
    )
    proc = subprocess.run(
        ["Rscript", os.path.join(PROJECT_ROOT, "r_engine", "km_ga_trenes.R"), "--semillaA", "123", "--semillaB", "456", "--root", PROJECT_ROOT],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    ok_a, info_a = validar_csv_independiente(
        os.path.join(PROJECT_ROOT, "datos", "horario_A.csv"), "A", TIEMPOS_ESPERADOS_A
    )
    ok_b, info_b = validar_csv_independiente(
        os.path.join(PROJECT_ROOT, "datos", "horario_B.csv"), "B", TIEMPOS_ESPERADOS_B
    )
    distintos = info_a["firma"] != info_b["firma"]
    with open(os.path.join(PROJECT_ROOT, "datos", "horarios_resumen.json"), "r", encoding="utf-8") as f:
        resumen = json.load(f)

    p1_pass = proc.returncode == 0 and ok_a and ok_b and distintos
    p1_obs = (
        f"R exit={proc.returncode}. Alt A (Instancia A, semilla {resumen['alternativa_A']['semilla']}): "
        f"valido={ok_a}, Cmax={info_a['cmax']} min, tiempos_muertos={info_a['tiempos_muertos']} min. "
        f"Alt B (Instancia B, semilla {resumen['alternativa_B']['semilla']}): "
        f"valido={ok_b}, Cmax={info_b['cmax']} min, tiempos_muertos={info_b['tiempos_muertos']} min. "
        f"Horarios distintos={distintos}. Errores={info_a['errores'] + info_b['errores']}."
    )
    resultados.append(("Prueba 1 — Horarios", p1_pass, p1_esp, p1_obs))

    # Reindexar FAISS directamente desde datos/ (CSV y JSON) + documento base
    flask_app.inicializar_sistema(forzar_r=False, forzar_faiss=True)

    # =========================================================================
    # PRUEBA 2 — CONSULTA RAG ("¿Cuál es la ruta de T1?")
    # =========================================================================
    p2_esp = (
        "Respuesta consistente con la instancia: T1 (Expreso A -> D) recorre R1, R2 y R3, "
        "citando explícitamente la fuente (datos/horarios_resumen.json, datos/horario_A.csv o corpus/corpus_red_ferroviaria.md)."
    )
    r2 = client.post("/api/chat", json={"pregunta": "¿Cuál es la ruta de T1?"})
    d2 = r2.get_json() or {}
    txt2 = d2.get("respuesta", "")
    txt2_low = txt2.lower()
    cita_p2 = any(
        fn in txt2_low
        for fn in ["horarios_resumen.json", "horario_a.csv", "horario_b.csv", "corpus_red_ferroviaria.md"]
    )
    p2_pass = (
        r2.status_code == 200
        and d2.get("ok") is True
        and all(tok in txt2_low for tok in ["t1", "r1", "r2", "r3"])
        and ("a" in txt2_low and "d" in txt2_low)
        and cita_p2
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
        "citando explícitamente datos/horarios_resumen.json, datos/horario_A.csv o datos/horario_B.csv "
        "y sin recomendar subjetivamente qué horario es mejor."
    )
    r3 = client.post("/api/chat", json={"pregunta": "¿Qué horario termina antes y por cuántos minutos?"})
    d3 = r3.get_json() or {}
    txt3 = d3.get("respuesta", "")
    txt3_low = txt3.lower()
    cita_p3 = any(fn in txt3_low for fn in ["horarios_resumen.json", "horario_a.csv", "horario_b.csv"])
    tiene_numeros = (
        str(int(cmax_a)) in txt3_low
        and str(int(cmax_b)) in txt3_low
        and str(int(diff_cmax)) in txt3_low
    )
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
        f"- **Instancias evaluadas:** Instancia A (Alt A · KM-GA) e Instancia B (Alt B · GA Base), 5 Trenes × 3 Tramos",
        f"- **Alternativas vigentes:** `Alternativa A` (`semilla={resumen['alternativa_A']['semilla']}`, `Cmax={cmax_a} min`, `Tiempos muertos={resumen['alternativa_A']['tiempos_muertos']} min`) vs `Alternativa B` (`semilla={resumen['alternativa_B']['semilla']}`, `Cmax={cmax_b} min`, `Tiempos muertos={resumen['alternativa_B']['tiempos_muertos']} min`)",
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
