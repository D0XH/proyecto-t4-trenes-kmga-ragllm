# ==============================================================================
# MOTOR KM-GA / GA BASE EN R PARA PROGRAMACIÓN SIMPLIFICADA DE TRENES
# (5 TRENES x 3 TRAMOS — DOS INSTANCIAS DIFERENCIADAS: A y B)
#   - Red lineal: Estación A — R1 — Estación B — R2 — Estación C — R3 — Estación D
#   - Alternativa A: Instancia A + KM-GA híbrido (60% aleatorio / 40% K-Means + STPT)
#   - Alternativa B: Instancia B (variación ligera de tiempos por tramo) + GA base 100% aleatorio
#   - Cálculo exacto de Tiempos Muertos: minutos sin ningún tren circulando por tramo hasta Cmax
#   - Exportación directa a CSV y JSON en datos/ para el RAG-LLM + diagramas Gantt (PNG)
# ==============================================================================

suppressPackageStartupMessages({
  library(jsonlite)
  library(ggplot2)
  library(gridExtra)
})

# ------------------------------------------------------------------------------
# PARÁMETROS FIJOS DEL PROYECTO
# ------------------------------------------------------------------------------
N_TRENES       <- 5L
N_TRAMOS       <- 3L
N_INDIVIDUOS   <- 20L     # N
M_GENERACIONES <- 50L     # G
K_TORNEO       <- 3L      # k torneo
K_CLUSTERS     <- 2L      # k K-Means
PROP_ALEATORIA <- 0.60    # 60% aleatorio (12) + 40% K-Means + STPT (8)

CONFIG_DESC_A <- "KM-GA: Tiempo de procesamiento + STPT, k=2 (60% aleatorio / 40% K-Means) sobre Instancia A"
CONFIG_DESC_B <- "GA Base: 100% población inicial aleatoria (sin K-Means) sobre Instancia B"
CONFIG_DESC   <- CONFIG_DESC_A

SEMILLAS_CANDIDATAS <- c(
  789L, 101L, 2026L, 303L, 999L, 77L, 555L, 808L, 1337L, 2025L,
  42L, 314L, 2718L, 6174L, 8888L, 1111L, 2222L, 3333L, 4444L, 5555L
)

# ------------------------------------------------------------------------------
# METADATOS DE TRENES Y SECUENCIAS (COMUNES A INSTANCIA A E INSTANCIA B)
# ------------------------------------------------------------------------------
TRENES_META <- data.frame(
  tren_id = 1:5,
  tren = c("T1", "T2", "T3", "T4", "T5"),
  tipo = c("Expreso", "Local", "Expreso", "Carga", "Local"),
  ruta = c(
    "Expreso A -> D",
    "Local B -> D",
    "Expreso D -> A (contraflujo)",
    "Carga A -> C",
    "Local C -> A (contraflujo)"
  ),
  sentido = c("A -> D", "B -> D", "D -> A (contraflujo)", "A -> C", "C -> A (contraflujo)"),
  secuencia_texto = c("1, 2, 3", "2, 3, 0", "3, 2, 1", "1, 2, 0", "2, 1, 0"),
  secuencia_tramos_texto = c("R1 -> R2 -> R3", "R2 -> R3", "R3 -> R2 -> R1", "R1 -> R2", "R2 -> R1"),
  stringsAsFactors = FALSE
)

# Secuencia de operaciones (tramos requeridos por cada tren; 0 = relleno)
secuencia_ops <- matrix(c(
  1L, 2L, 3L,   # T1: R1 -> R2 -> R3
  2L, 3L, 0L,   # T2: R2 -> R3
  3L, 2L, 1L,   # T3: R3 -> R2 -> R1
  1L, 2L, 0L,   # T4: R1 -> R2
  2L, 1L, 0L    # T5: R2 -> R1
), nrow = N_TRENES, byrow = TRUE)

# INSTANCIA A (Tiempos base de ocupación por tramo en minutos)
# Carga total por tramo: R1 = 44 min, R2 = 40 min, R3 = 29 min (Total = 113 min)
tiempos_ops_A <- matrix(c(
  # R1, R2, R3
  10,  8, 12,   # T1 (total 30 min)
   0,  9,  7,   # T2 (total 16 min)
  11,  7, 10,   # T3 (total 28 min)
  14, 10,  0,   # T4 (total 24 min)
   9,  6,  0    # T5 (total 15 min)
), nrow = N_TRENES, byrow = TRUE)

# INSTANCIA B (Variación ligera de +/- 1 min en tiempos de los tramos)
# Carga total por tramo: R1 = 48 min, R2 = 42 min, R3 = 28 min (Total = 118 min)
tiempos_ops_B <- matrix(c(
  # R1, R2, R3
  11,  7, 11,   # T1 (total 29 min; R1:+1, R2:-1, R3:-1)
   0, 10,  8,   # T2 (total 18 min; R2:+1, R3:+1)
  12,  8,  9,   # T3 (total 29 min; R1:+1, R2:+1, R3:-1)
  15, 11,  0,   # T4 (total 26 min; R1:+1, R2:+1)
  10,  6,  0    # T5 (total 16 min; R1:+1, R2:0)
), nrow = N_TRENES, byrow = TRUE)

# Alias por compatibilidad con el código base
tiempos_ops <- tiempos_ops_A

rownames(secuencia_ops) <- TRENES_META$tren
rownames(tiempos_ops_A) <- TRENES_META$tren
colnames(tiempos_ops_A) <- c("R1", "R2", "R3")
rownames(tiempos_ops_B) <- TRENES_META$tren
colnames(tiempos_ops_B) <- c("R1", "R2", "R3")

# Validación básica de consistencia de ambas instancias
validar_consistencia_instancia <- function(mat_tiempos, nombre) {
  for (j in seq_len(N_TRENES)) {
    tramos_j <- secuencia_ops[j, secuencia_ops[j, ] != 0L]
    if (length(tramos_j) > 0L && any(mat_tiempos[j, tramos_j] <= 0)) {
      stop(sprintf("%s inconsistente: T%d tiene un tramo en secuencia_ops sin tiempo positivo.", nombre, j))
    }
  }
}
validar_consistencia_instancia(tiempos_ops_A, "Instancia A")
validar_consistencia_instancia(tiempos_ops_B, "Instancia B")

# ------------------------------------------------------------------------------
# UTILIDADES SEGURAS
# ------------------------------------------------------------------------------
sample_seguro <- function(x) {
  if (length(x) <= 1L) return(x)
  sample(x)
}

parse_args_cli <- function(args) {
  res <- list(semillaA = 123L, semillaB = 456L, root = ".")
  i <- 1L
  while (i <= length(args)) {
    arg <- args[i]
    if (arg == "--semillaA" && i < length(args)) {
      res$semillaA <- as.integer(args[i + 1L])
      i <- i + 2L
    } else if (arg == "--semillaB" && i < length(args)) {
      res$semillaB <- as.integer(args[i + 1L])
      i <- i + 2L
    } else if (arg == "--root" && i < length(args)) {
      res$root <- args[i + 1L]
      i <- i + 2L
    } else {
      i <- i + 1L
    }
  }
  if (is.na(res$semillaA) || res$semillaA <= 0L) stop("semillaA debe ser entero positivo.")
  if (is.na(res$semillaB) || res$semillaB <= 0L) stop("semillaB debe ser entero positivo.")
  res
}

# ------------------------------------------------------------------------------
# CRUCE PMX (FILA POR FILA)
# ------------------------------------------------------------------------------
cruza_pmx <- function(padreA, padreB) {
  celdas <- length(padreA)

  cortes <- sort(sample(2:(celdas - 1L), 2L))
  inicio <- cortes[1L]
  fin <- cortes[2L]

  hijoA <- rep(NA_integer_, celdas)
  hijoB <- rep(NA_integer_, celdas)

  hijoA[inicio:fin] <- padreB[inicio:fin]
  hijoB[inicio:fin] <- padreA[inicio:fin]

  for (c in seq_len(celdas)) {
    if (c < inicio || c > fin) {
      val <- padreA[c]
      while (val %in% hijoA[inicio:fin]) {
        ind <- which(hijoA == val)
        val <- padreA[ind]
      }
      hijoA[c] <- val
    }
  }

  for (c in seq_len(celdas)) {
    if (c < inicio || c > fin) {
      val <- padreB[c]
      while (val %in% hijoB[inicio:fin]) {
        ind <- which(hijoB == val)
        val <- padreB[ind]
      }
      hijoB[c] <- val
    }
  }

  list(hA = hijoA, hB = hijoB)
}

# ------------------------------------------------------------------------------
# DECODIFICAR Y EVALUAR UN CROMOSOMA (TRAMOS x TRENES)
# ------------------------------------------------------------------------------
decodificar_evaluar <- function(cromosoma, tiempos, secuencias) {
  n_tramos_loc <- nrow(cromosoma)
  n_trenes_loc <- ncol(cromosoma)

  Tm <- rep(0, n_tramos_loc)
  Tj <- rep(0, n_trenes_loc)

  names(Tm) <- paste0("R", seq_len(n_tramos_loc))
  names(Tj) <- paste0("T", seq_len(n_trenes_loc))

  paso_trabajo <- rep(1L, n_trenes_loc)
  completado <- logical(n_trenes_loc)
  for (t in seq_len(n_trenes_loc)) {
    if (ncol(secuencias) == 0L || secuencias[t, 1L] == 0L) {
      completado[t] <- TRUE
    }
  }

  operaciones_pendientes <- sum(secuencias != 0L)

  calendario <- data.frame(
    Operacion = character(0),
    Tren_id = integer(0),
    Tren = character(0),
    Tramo_id = integer(0),
    Tramo = character(0),
    Paso = integer(0),
    Duracion = numeric(0),
    LiberaO_Tj_antes = numeric(0),
    LiberaM_Tm_antes = numeric(0),
    Espera_tren = numeric(0),
    TInicio = numeric(0),
    TFin = numeric(0),
    stringsAsFactors = FALSE
  )

  while (operaciones_pendientes > 0L) {
    asignacion_hecha <- FALSE

    for (col in seq_len(n_trenes_loc)) {
      for (m in seq_len(n_tramos_loc)) {
        trabajo <- cromosoma[m, col]

        if (completado[trabajo]) next

        paso <- paso_trabajo[trabajo]
        if (paso > ncol(secuencias)) {
          completado[trabajo] <- TRUE
          next
        }

        maq_requerida <- secuencias[trabajo, paso]
        if (maq_requerida == 0L) {
          completado[trabajo] <- TRUE
          next
        }

        if (maq_requerida == m) {
          duracion <- tiempos[trabajo, m]

          if (duracion <= 0) {
            return(list(
              makespan = Inf,
              calendario = calendario,
              Tm_final = Tm,
              Tj_final = Tj,
              valido = FALSE
            ))
          }

          Tj_antes <- Tj[trabajo]
          Tm_antes <- Tm[m]
          TInicio <- max(Tj_antes, Tm_antes)
          TFin <- TInicio + duracion

          calendario <- rbind(
            calendario,
            data.frame(
              Operacion = sprintf("O%d,%d", trabajo, paso),
              Tren_id = trabajo,
              Tren = paste0("T", trabajo),
              Tramo_id = m,
              Tramo = paste0("R", m),
              Paso = paso,
              Duracion = duracion,
              LiberaO_Tj_antes = unname(Tj_antes),
              LiberaM_Tm_antes = unname(Tm_antes),
              Espera_tren = unname(TInicio - Tj_antes),
              TInicio = TInicio,
              TFin = TFin,
              stringsAsFactors = FALSE
            )
          )

          Tj[trabajo] <- TFin
          Tm[m] <- TFin

          paso_siguiente <- paso + 1L
          paso_trabajo[trabajo] <- paso_siguiente
          if (paso_siguiente > ncol(secuencias) || secuencias[trabajo, paso_siguiente] == 0L) {
            completado[trabajo] <- TRUE
          }

          operaciones_pendientes <- operaciones_pendientes - 1L
          asignacion_hecha <- TRUE
        }
      }
    }

    if (!asignacion_hecha) {
      return(list(
        makespan = Inf,
        calendario = calendario,
        Tm_final = Tm,
        Tj_final = Tj,
        valido = FALSE
      ))
    }
  }

  Cmax <- max(Tm)

  list(
    makespan = Cmax,
    calendario = calendario,
    Tm_final = Tm,
    Tj_final = Tj,
    valido = TRUE
  )
}

evaluar_poblacion <- function(poblacion, tiempos, secuencias) {
  N <- length(poblacion)
  makespans <- numeric(N)
  calendarios <- vector("list", N)
  Tm_finales <- vector("list", N)
  Tj_finales <- vector("list", N)
  validos <- logical(N)

  for (i in seq_len(N)) {
    res <- decodificar_evaluar(poblacion[[i]], tiempos, secuencias)
    makespans[i] <- res$makespan
    calendarios[[i]] <- res$calendario
    Tm_finales[[i]] <- res$Tm_final
    Tj_finales[[i]] <- res$Tj_final
    validos[i] <- res$valido
  }

  list(
    makespans = makespans,
    calendarios = calendarios,
    Tm_finales = Tm_finales,
    Tj_finales = Tj_finales,
    validos = validos
  )
}

# ------------------------------------------------------------------------------
# CÁLCULO EXACTO DE TIEMPOS MUERTOS (CON LÍMITE = MAKESPAN Cmax)
# Suma todos los minutos en [0, Cmax] en los que cada tramo (R1, R2, R3)
# permanece libre sin ningún tren circulando.
# ------------------------------------------------------------------------------
calcular_tiempos_muertos <- function(calendario, makespan, n_tramos = N_TRAMOS) {
  por_tramo <- numeric(n_tramos)
  names(por_tramo) <- paste0("R", seq_len(n_tramos))
  intervalos <- list()

  for (r in seq_len(n_tramos)) {
    nombre_r <- paste0("R", r)
    sub_r <- calendario[calendario$Tramo_id == r, , drop = FALSE]
    cursor <- 0
    huecos_r <- list()

    if (nrow(sub_r) > 0L) {
      sub_r <- sub_r[order(sub_r$TInicio, sub_r$TFin), , drop = FALSE]
      for (k in seq_len(nrow(sub_r))) {
        ini_k <- as.numeric(sub_r$TInicio[k])
        fin_k <- as.numeric(sub_r$TFin[k])
        if (ini_k > cursor + 1e-9) {
          huecos_r[[length(huecos_r) + 1L]] <- list(
            tramo = nombre_r,
            inicio = cursor,
            fin = ini_k,
            duracion = round(ini_k - cursor, 4)
          )
        }
        if (fin_k > cursor) {
          cursor <- fin_k
        }
      }
    }

    if (makespan > cursor + 1e-9) {
      huecos_r[[length(huecos_r) + 1L]] <- list(
        tramo = nombre_r,
        inicio = cursor,
        fin = as.numeric(makespan),
        duracion = round(as.numeric(makespan) - cursor, 4)
      )
    }

    por_tramo[nombre_r] <- if (length(huecos_r) > 0L) {
      sum(vapply(huecos_r, function(h) h$duracion, numeric(1)))
    } else {
      0
    }
    intervalos[[nombre_r]] <- huecos_r
  }

  list(
    total = sum(por_tramo),
    por_tramo = as.list(por_tramo),
    intervalos = intervalos
  )
}

# ------------------------------------------------------------------------------
# DESGLOSE DE ESPERA E INACTIVIDAD POR RUTA DE TREN (T1..T5)
# Para cada tren (y su ruta), reporta duración efectiva, espera acumulada
# en estaciones durante el recorrido, minuto de finalización (fin_tren)
# e inactividad total dentro de [0, Cmax].
# ------------------------------------------------------------------------------
calcular_tiempos_por_ruta_tren <- function(calendario, makespan) {
  res_lista <- lapply(seq_len(nrow(TRENES_META)), function(idx) {
    tr <- TRENES_META$tren[idx]
    sub_t <- calendario[calendario$Tren == tr, , drop = FALSE]
    dur_efectiva <- sum(sub_t$Duracion)
    espera_ruta <- sum(sub_t$Espera_tren)
    fin_t <- max(sub_t$TFin)
    list(
      tren = tr,
      ruta = TRENES_META$ruta[idx],
      sentido = TRENES_META$sentido[idx],
      tramos_ruta = TRENES_META$secuencia_tramos_texto[idx],
      duracion_efectiva = as.numeric(dur_efectiva),
      espera_en_estaciones = as.numeric(espera_ruta),
      fin_tren = as.numeric(fin_t),
      tiempo_muerto_tren_hasta_cmax = as.numeric(makespan - dur_efectiva)
    )
  })
  names(res_lista) <- TRENES_META$tren
  res_lista
}

# ------------------------------------------------------------------------------
# INICIALIZACIÓN HÍBRIDA KM-GA: 60% ALEATORIA (12) + 40% K-MEANS + STPT (8)
# ------------------------------------------------------------------------------
generar_poblacion_inicial_kmga <- function(tiempos, n_individuos, n_tramos, n_trenes,
                                           k_clusters = 2L, prop_aleatoria = 0.60) {
  n_aleatorios <- as.integer(round(n_individuos * prop_aleatoria))
  n_km_stpt <- n_individuos - n_aleatorios

  poblacion <- vector("list", n_individuos)

  for (i in seq_len(n_aleatorios)) {
    poblacion[[i]] <- t(sapply(seq_len(n_tramos), function(x) sample(seq_len(n_trenes))))
  }

  km <- stats::kmeans(tiempos, centers = k_clusters, nstart = 20L)
  tpt <- rowSums(tiempos)

  cluster_ids <- sort(unique(km$cluster))
  promedios_cluster <- sapply(cluster_ids, function(c_id) {
    mean(tpt[km$cluster == c_id])
  })
  orden_clusters <- cluster_ids[order(promedios_cluster, cluster_ids)]

  grupos_ordenados <- lapply(orden_clusters, function(c_id) {
    miembros <- which(km$cluster == c_id)
    miembros[order(tpt[miembros], miembros)]
  })

  permutacion_stpt_base <- unlist(grupos_ordenados, use.names = FALSE)
  crom_base <- do.call(rbind, replicate(n_tramos, permutacion_stpt_base, simplify = FALSE))

  crom_key <- function(mat) paste(as.integer(mat), collapse = ",")
  claves_km <- character(0)

  if (n_km_stpt >= 1L) {
    poblacion[[n_aleatorios + 1L]] <- crom_base
    claves_km <- c(claves_km, crom_key(crom_base))
  }

  if (n_km_stpt >= 2L) {
    for (idx_local in 2:n_km_stpt) {
      candidato <- crom_base
      encontrado <- FALSE

      for (intento in 1:80) {
        cand_mat <- matrix(NA_integer_, nrow = n_tramos, ncol = n_trenes)
        for (m in seq_len(n_tramos)) {
          fila_grupos <- lapply(grupos_ordenados, function(g) {
            if (length(g) <= 1L) {
              g
            } else if (runif(1) < 0.75) {
              sample_seguro(g)
            } else {
              pos <- sample(seq_along(g), 2L)
              g_mod <- g
              tmp <- g_mod[pos[1L]]
              g_mod[pos[1L]] <- g_mod[pos[2L]]
              g_mod[pos[2L]] <- tmp
              g_mod
            }
          })
          cand_mat[m, ] <- unlist(fila_grupos, use.names = FALSE)
        }

        k_str <- crom_key(cand_mat)
        if (!(k_str %in% claves_km)) {
          candidato <- cand_mat
          claves_km <- c(claves_km, k_str)
          encontrado <- TRUE
          break
        }
      }

      if (!encontrado) {
        claves_km <- c(claves_km, crom_key(candidato))
      }
      poblacion[[n_aleatorios + idx_local]] <- candidato
    }
  }

  info_clusters <- lapply(seq_along(orden_clusters), function(idx_c) {
    c_id <- orden_clusters[idx_c]
    miembros <- grupos_ordenados[[idx_c]]
    list(
      cluster_id = as.integer(c_id),
      orden_stpt = as.integer(idx_c),
      trenes = paste0("T", miembros),
      tiempo_total_promedio = round(mean(tpt[miembros]), 2),
      tiempos_totales = setNames(as.list(tpt[miembros]), paste0("T", miembros))
    )
  })

  list(
    poblacion = poblacion,
    n_aleatorios = n_aleatorios,
    n_km_stpt = n_km_stpt,
    permutacion_stpt_base = paste0("T", permutacion_stpt_base),
    clusters = info_clusters
  )
}

# ------------------------------------------------------------------------------
# INICIALIZACIÓN BASE GA: 100% POBLACIÓN ALEATORIA (ALTERNATIVA B)
# ------------------------------------------------------------------------------
generar_poblacion_inicial_aleatoria <- function(n_individuos, n_tramos, n_trenes) {
  poblacion <- vector("list", n_individuos)

  for (i in seq_len(n_individuos)) {
    poblacion[[i]] <- t(sapply(seq_len(n_tramos), function(x) sample(seq_len(n_trenes))))
  }

  list(
    poblacion = poblacion,
    n_aleatorios = as.integer(n_individuos),
    n_km_stpt = 0L,
    permutacion_stpt_base = character(0),
    clusters = list()
  )
}

# ------------------------------------------------------------------------------
# VALIDADOR ESTRICTO DE FACTIBILIDAD
# ------------------------------------------------------------------------------
validar_horario <- function(calendario, tiempos, secuencias, makespan_reportado) {
  errores <- character(0)

  if (is.null(calendario) || nrow(calendario) == 0L) {
    return(list(
      valido = FALSE,
      secuencias_ok = FALSE,
      duraciones_ok = FALSE,
      sin_traslapes_ok = FALSE,
      makespan_ok = FALSE,
      makespan_verificado = NA_real_,
      total_operaciones = 0L,
      errores = "Calendario vacío."
    ))
  }

  secuencias_ok <- TRUE
  ops_esperadas <- sum(secuencias != 0L)
  if (nrow(calendario) != ops_esperadas) {
    secuencias_ok <- FALSE
    errores <- c(errores, sprintf("Número de operaciones (%d) distinto al esperado (%d).",
                                  nrow(calendario), ops_esperadas))
  }

  for (t in seq_len(nrow(secuencias))) {
    ruta_esperada <- as.integer(secuencias[t, secuencias[t, ] != 0L])
    sub_t <- calendario[calendario$Tren_id == t, , drop = FALSE]
    sub_t <- sub_t[order(sub_t$Paso, sub_t$TInicio), , drop = FALSE]

    if (!identical(as.integer(sub_t$Tramo_id), ruta_esperada)) {
      secuencias_ok <- FALSE
      errores <- c(errores, sprintf("T%d no respeta la secuencia de tramos (%s).",
                                    t, paste(ruta_esperada, collapse = ",")))
    }

    if (nrow(sub_t) > 1L) {
      for (k in 2:nrow(sub_t)) {
        if (sub_t$TInicio[k] < sub_t$TFin[k - 1L]) {
          secuencias_ok <- FALSE
          errores <- c(errores, sprintf(
            "T%d viola precedencia entre paso %d (fin=%.2f) y paso %d (inicio=%.2f).",
            t, sub_t$Paso[k - 1L], sub_t$TFin[k - 1L], sub_t$Paso[k], sub_t$TInicio[k]
          ))
        }
      }
    }
  }

  duraciones_ok <- TRUE
  for (i in seq_len(nrow(calendario))) {
    t_id <- calendario$Tren_id[i]
    r_id <- calendario$Tramo_id[i]
    dur_esp <- tiempos[t_id, r_id]
    dur_calc <- calendario$TFin[i] - calendario$TInicio[i]

    if (calendario$TInicio[i] < 0 || dur_esp <= 0 ||
        abs(dur_calc - dur_esp) > 1e-9 ||
        abs(calendario$Duracion[i] - dur_esp) > 1e-9) {
      duraciones_ok <- FALSE
      errores <- c(errores, sprintf(
        "Duración inválida en T%d-R%d: inicio=%.2f, fin=%.2f, esperada=%.2f.",
        t_id, r_id, calendario$TInicio[i], calendario$TFin[i], dur_esp
      ))
    }
  }

  sin_traslapes_ok <- TRUE
  for (r in seq_len(ncol(tiempos))) {
    sub_r <- calendario[calendario$Tramo_id == r, , drop = FALSE]
    if (nrow(sub_r) > 1L) {
      sub_r <- sub_r[order(sub_r$TInicio, sub_r$TFin), , drop = FALSE]
      for (k in 2:nrow(sub_r)) {
        if (sub_r$TInicio[k] < sub_r$TFin[k - 1L] - 1e-9) {
          sin_traslapes_ok <- FALSE
          errores <- c(errores, sprintf(
            "Traslape en R%d entre T%d [%.2f, %.2f] y T%d [%.2f, %.2f].",
            r,
            sub_r$Tren_id[k - 1L], sub_r$TInicio[k - 1L], sub_r$TFin[k - 1L],
            sub_r$Tren_id[k], sub_r$TInicio[k], sub_r$TFin[k]
          ))
        }
      }
    }
  }

  makespan_verificado <- max(calendario$TFin)
  makespan_ok <- is.finite(makespan_reportado) && abs(makespan_verificado - makespan_reportado) < 1e-9
  if (!makespan_ok) {
    errores <- c(errores, sprintf(
      "Makespan reportado (%.2f) difiere del calculado (%.2f).",
      makespan_reportado, makespan_verificado
    ))
  }

  valido <- secuencias_ok && duraciones_ok && sin_traslapes_ok && makespan_ok

  list(
    valido = valido,
    secuencias_ok = secuencias_ok,
    duraciones_ok = duraciones_ok,
    sin_traslapes_ok = sin_traslapes_ok,
    makespan_ok = makespan_ok,
    makespan_verificado = makespan_verificado,
    total_operaciones = nrow(calendario),
    errores = errores
  )
}

# ------------------------------------------------------------------------------
# EJECUTOR PRINCIPAL DE KM-GA / GA BASE PARA UNA SEMILLA Y UNA INSTANCIA
# ------------------------------------------------------------------------------
ejecutar_kmga <- function(semilla, tiempos_inst = tiempos_ops_A, usar_kmeans = TRUE, nombre_instancia = "Instancia A") {
  set.seed(semilla)
  t_ini <- proc.time()[["elapsed"]]

  if (isTRUE(usar_kmeans)) {
    init_info <- generar_poblacion_inicial_kmga(
      tiempos = tiempos_inst,
      n_individuos = N_INDIVIDUOS,
      n_tramos = N_TRAMOS,
      n_trenes = N_TRENES,
      k_clusters = K_CLUSTERS,
      prop_aleatoria = PROP_ALEATORIA
    )
    config_usada <- CONFIG_DESC_A
  } else {
    init_info <- generar_poblacion_inicial_aleatoria(
      n_individuos = N_INDIVIDUOS,
      n_tramos = N_TRAMOS,
      n_trenes = N_TRENES
    )
    config_usada <- CONFIG_DESC_B
  }
  P <- init_info$poblacion

  evaluacion_P <- evaluar_poblacion(P, tiempos_inst, secuencia_ops)
  makespans_P <- evaluacion_P$makespans
  calendarios_P <- evaluacion_P$calendarios
  Tm_finales_P <- evaluacion_P$Tm_finales
  Tj_finales_P <- evaluacion_P$Tj_finales

  if (!any(is.finite(makespans_P))) {
    stop(sprintf("Semilla %d (%s): la población inicial no contiene ningún cromosoma válido.", semilla, nombre_instancia))
  }

  idx_mejor <- which.min(makespans_P)
  C_estrella <- P[[idx_mejor]]
  S_estrella <- calendarios_P[[idx_mejor]]
  Tm_estrella <- Tm_finales_P[[idx_mejor]]
  Tj_estrella <- Tj_finales_P[[idx_mejor]]
  Cmax_estrella <- makespans_P[idx_mejor]

  historial_cmax <- numeric(M_GENERACIONES + 1L)
  historial_cmax[1L] <- Cmax_estrella

  for (gen in seq_len(M_GENERACIONES)) {
    validos <- is.finite(makespans_P)
    if (!any(validos)) {
      stop(sprintf("Semilla %d, generación %d: P no contiene individuos válidos.", semilla, gen))
    }

    peor_makespan_valido <- max(makespans_P[validos])
    epsilon_fitness <- 1

    fitness <- rep(0, N_INDIVIDUOS)
    fitness[validos] <- peor_makespan_valido - makespans_P[validos] + epsilon_fitness

    ganadores <- vector("list", N_INDIVIDUOS)
    for (i in seq_len(N_INDIVIDUOS)) {
      participantes <- sample(seq_len(N_INDIVIDUOS), K_TORNEO)
      idx_ganador <- participantes[which.max(fitness[participantes])]
      ganadores[[i]] <- P[[idx_ganador]]
    }

    P_prima <- list()
    n_hijos_objetivo <- 2L * floor((0.95 * N_INDIVIDUOS) / 2L)

    while (length(P_prima) < n_hijos_objetivo) {
      idx_padres <- sample(seq_len(N_INDIVIDUOS), 2L)
      padreA <- ganadores[[idx_padres[1L]]]
      padreB <- ganadores[[idx_padres[2L]]]

      hijoA <- matrix(NA_integer_, nrow = N_TRAMOS, ncol = N_TRENES)
      hijoB <- matrix(NA_integer_, nrow = N_TRAMOS, ncol = N_TRENES)

      for (maq in seq_len(N_TRAMOS)) {
        hijos_fila <- cruza_pmx(padreA[maq, ], padreB[maq, ])
        hijoA[maq, ] <- hijos_fila$hA
        hijoB[maq, ] <- hijos_fila$hB
      }

      P_prima[[length(P_prima) + 1L]] <- hijoA
      P_prima[[length(P_prima) + 1L]] <- hijoB
    }

    while (length(P_prima) < N_INDIVIDUOS) {
      idx_clon <- sample(seq_len(N_INDIVIDUOS), 1L)
      P_prima[[length(P_prima) + 1L]] <- ganadores[[idx_clon]]
    }

    progreso <- gen / M_GENERACIONES
    if (progreso <= 0.25) {
      rho_g <- 0.02
    } else if (progreso <= 0.50) {
      rho_g <- 0.03
    } else if (progreso <= 0.60) {
      rho_g <- 0.04
    } else {
      rho_g <- 0.05
    }

    num_mutar <- max(1L, round(N_INDIVIDUOS * rho_g))
    idx_a_mutar <- sample(seq_len(N_INDIVIDUOS), num_mutar)

    for (idx in idx_a_mutar) {
      cromosoma_mutar <- P_prima[[idx]]
      for (maq in seq_len(N_TRAMOS)) {
        tipo <- sample(c("swap", "inversion"), 1L, prob = c(0.5, 0.5))
        pts <- sort(sample(seq_len(N_TRENES), 2L))

        if (tipo == "swap") {
          temp <- cromosoma_mutar[maq, pts[1L]]
          cromosoma_mutar[maq, pts[1L]] <- cromosoma_mutar[maq, pts[2L]]
          cromosoma_mutar[maq, pts[2L]] <- temp
        } else {
          cromosoma_mutar[maq, pts[1L]:pts[2L]] <- rev(cromosoma_mutar[maq, pts[1L]:pts[2L]])
        }
      }
      P_prima[[idx]] <- cromosoma_mutar
    }

    evaluacion_P_prima <- evaluar_poblacion(P_prima, tiempos_inst, secuencia_ops)
    makespans_P_prima <- evaluacion_P_prima$makespans
    calendarios_P_prima <- evaluacion_P_prima$calendarios
    Tm_finales_P_prima <- evaluacion_P_prima$Tm_finales
    Tj_finales_P_prima <- evaluacion_P_prima$Tj_finales

    idx_peor_P_prima <- which.max(makespans_P_prima)[1L]
    if (Cmax_estrella < makespans_P_prima[idx_peor_P_prima]) {
      P_prima[[idx_peor_P_prima]] <- C_estrella
      makespans_P_prima[idx_peor_P_prima] <- Cmax_estrella
      calendarios_P_prima[[idx_peor_P_prima]] <- S_estrella
      Tm_finales_P_prima[[idx_peor_P_prima]] <- Tm_estrella
      Tj_finales_P_prima[[idx_peor_P_prima]] <- Tj_estrella
    }

    idx_mejor_P_prima <- which.min(makespans_P_prima)
    if (makespans_P_prima[idx_mejor_P_prima] < Cmax_estrella) {
      C_estrella <- P_prima[[idx_mejor_P_prima]]
      S_estrella <- calendarios_P_prima[[idx_mejor_P_prima]]
      Tm_estrella <- Tm_finales_P_prima[[idx_mejor_P_prima]]
      Tj_estrella <- Tj_finales_P_prima[[idx_mejor_P_prima]]
      Cmax_estrella <- makespans_P_prima[idx_mejor_P_prima]
    }

    P <- P_prima
    makespans_P <- makespans_P_prima
    calendarios_P <- calendarios_P_prima
    Tm_finales_P <- Tm_finales_P_prima
    Tj_finales_P <- Tj_finales_P_prima

    historial_cmax[gen + 1L] <- Cmax_estrella
  }

  tiempo_ejecucion <- round(proc.time()[["elapsed"]] - t_ini, 4)

  S_ordenado <- S_estrella[order(S_estrella$TInicio, S_estrella$Tramo_id, S_estrella$Tren_id), , drop = FALSE]
  rownames(S_ordenado) <- NULL

  validacion <- validar_horario(S_ordenado, tiempos_inst, secuencia_ops, Cmax_estrella)
  info_muertos <- calcular_tiempos_muertos(S_ordenado, Cmax_estrella, N_TRAMOS)
  info_rutas_tren <- calcular_tiempos_por_ruta_tren(S_ordenado, Cmax_estrella)

  list(
    semilla = as.integer(semilla),
    instancia_nombre = nombre_instancia,
    usar_kmeans = isTRUE(usar_kmeans),
    configuracion = config_usada,
    tiempo_ejecucion = tiempo_ejecucion,
    makespan = Cmax_estrella,
    tiempos_muertos = info_muertos$total,
    tiempos_muertos_por_tramo = info_muertos$por_tramo,
    intervalos_muertos_por_tramo = info_muertos$intervalos,
    tiempos_por_ruta_tren = info_rutas_tren,
    cromosoma = C_estrella,
    calendario = S_ordenado,
    Tm_final = Tm_estrella,
    Tj_final = Tj_estrella,
    validacion = validacion,
    init_info = init_info,
    historial_cmax = historial_cmax
  )
}

# ------------------------------------------------------------------------------
# COMPARACIÓN EXACTA ENTRE DOS CALENDARIOS
# ------------------------------------------------------------------------------
horarios_son_iguales <- function(calA, calB) {
  if (nrow(calA) != nrow(calB)) return(FALSE)

  ordA <- calA[order(calA$Tren_id, calA$Tramo_id, calA$TInicio, calA$TFin), , drop = FALSE]
  ordB <- calB[order(calB$Tren_id, calB$Tramo_id, calB$TInicio, calB$TFin), , drop = FALSE]

  identical(as.integer(ordA$Tren_id), as.integer(ordB$Tren_id)) &&
    identical(as.integer(ordA$Tramo_id), as.integer(ordB$Tramo_id)) &&
    isTRUE(all.equal(as.numeric(ordA$TInicio), as.numeric(ordB$TInicio), tolerance = 1e-9)) &&
    isTRUE(all.equal(as.numeric(ordA$TFin), as.numeric(ordB$TFin), tolerance = 1e-9))
}

# ------------------------------------------------------------------------------
# GRÁFICAS DE GANTT CON GGPLOT2 + GRIDEXTRA
# ------------------------------------------------------------------------------
construir_plot_gantt <- function(res, etiqueta_alt, xlim_max) {
  calendario <- res$calendario
  makespan <- res$makespan
  semilla <- res$semilla

  colores_tren <- c(
    "T1" = "#1f77b4",
    "T2" = "#2ca02c",
    "T3" = "#d95f02",
    "T4" = "#7570b3",
    "T5" = "#e7298a"
  )

  rutas_legend <- c(
    "T1" = "T1 (Expreso A -> D)",
    "T2" = "T2 (Local B -> D)",
    "T3" = "T3 (Expreso D -> A)",
    "T4" = "T4 (Carga A -> C)",
    "T5" = "T5 (Local C -> A)"
  )

  df <- calendario
  df$Tramo <- factor(df$Tramo, levels = c("R3", "R2", "R1"))
  df$Tren  <- factor(df$Tren, levels = c("T1", "T2", "T3", "T4", "T5"))
  df$y_num <- as.numeric(df$Tramo)
  df$etiqueta <- sprintf("%s\n[%g-%g]", df$Tren, df$TInicio, df$TFin)

  # Construir bloques de tiempos muertos por tramo hasta Cmax
  filas_muertos <- list()
  for (r_name in names(res$intervalos_muertos_por_tramo)) {
    huecos <- res$intervalos_muertos_por_tramo[[r_name]]
    y_val <- match(r_name, c("R3", "R2", "R1"))
    for (h in huecos) {
      filas_muertos[[length(filas_muertos) + 1L]] <- data.frame(
        xmin = h$inicio,
        xmax = h$fin,
        ymin = y_val - 0.30,
        ymax = y_val + 0.30,
        dur = h$duracion,
        stringsAsFactors = FALSE
      )
    }
  }
  df_muertos <- if (length(filas_muertos) > 0L) do.call(rbind, filas_muertos) else NULL

  p <- ggplot(df)
  if (!is.null(df_muertos) && nrow(df_muertos) > 0L) {
    p <- p + geom_rect(
      data = df_muertos,
      aes(xmin = xmin, xmax = xmax, ymin = ymin, ymax = ymax),
      fill = "#e2e8f0",
      color = "#94a3b8",
      linetype = "dashed",
      linewidth = 0.35,
      alpha = 0.65,
      inherit.aes = FALSE
    )
  }

  p +
    geom_rect(
      aes(
        xmin = TInicio,
        xmax = TFin,
        ymin = y_num - 0.34,
        ymax = y_num + 0.34,
        fill = Tren
      ),
      color = "#1e293b",
      linewidth = 0.45,
      alpha = 0.92
    ) +
    geom_text(
      aes(
        x = (TInicio + TFin) / 2,
        y = y_num,
        label = etiqueta
      ),
      color = "#ffffff",
      fontface = "bold",
      size = 3.1,
      lineheight = 0.9
    ) +
    geom_vline(
      xintercept = makespan,
      linetype = "dashed",
      color = "#dc2626",
      linewidth = 0.9
    ) +
    annotate(
      "text",
      x = makespan,
      y = 3.46,
      label = sprintf("Cmax = %g min", makespan),
      color = "#b91c1c",
      fontface = "bold",
      size = 3.4,
      hjust = ifelse(makespan > xlim_max * 0.85, 1.05, -0.05)
    ) +
    scale_fill_manual(
      values = colores_tren,
      labels = rutas_legend,
      name = "Trenes",
      drop = FALSE
    ) +
    scale_y_continuous(
      breaks = 1:3,
      labels = c("R3 (C <-> D)", "R2 (B <-> C)", "R1 (A <-> B)"),
      limits = c(0.45, 3.62),
      expand = c(0, 0)
    ) +
    scale_x_continuous(
      limits = c(0, xlim_max),
      breaks = seq(0, ceiling(xlim_max / 5) * 5, by = 5),
      expand = c(0.01, 0)
    ) +
    labs(
      title = sprintf(
        "Alternativa %s (%s · %s) — Semilla %d | Cmax = %g min | Tiempos muertos = %g min",
        etiqueta_alt,
        res$instancia_nombre,
        ifelse(etiqueta_alt == "A", "KM-GA 60/40", "GA 100% Aleatorio"),
        semilla,
        makespan,
        res$tiempos_muertos
      ),
      x = "Tiempo (minutos desde t = 0)",
      y = "Tramo de vía única"
    ) +
    theme_minimal(base_size = 11.2) +
    theme(
      plot.title = element_text(face = "bold", size = 11.6, color = "#0f172a"),
      panel.grid.minor = element_blank(),
      panel.grid.major.y = element_line(color = "#e2e8f0", linewidth = 0.4),
      panel.grid.major.x = element_line(color = "#e2e8f0", linetype = "dotted"),
      axis.text = element_text(color = "#334155", face = "bold"),
      legend.position = "bottom",
      legend.title = element_text(face = "bold"),
      plot.background = element_rect(fill = "#ffffff", color = NA),
      panel.background = element_rect(fill = "#f8fafc", color = "#cbd5e1", linewidth = 0.5)
    )
}

generar_gantts <- function(resA, resB, dir_img) {
  dir.create(dir_img, recursive = TRUE, showWarnings = FALSE)
  xlim_max <- max(resA$makespan, resB$makespan) * 1.14

  pA <- construir_plot_gantt(resA, "A", xlim_max)
  pB <- construir_plot_gantt(resB, "B", xlim_max)

  ggsave(
    filename = file.path(dir_img, "gantt_A.png"),
    plot = pA,
    width = 11.5,
    height = 4.6,
    dpi = 160,
    bg = "#ffffff"
  )

  ggsave(
    filename = file.path(dir_img, "gantt_B.png"),
    plot = pB,
    width = 11.5,
    height = 4.6,
    dpi = 160,
    bg = "#ffffff"
  )

  combinado <- gridExtra::arrangeGrob(pA, pB, ncol = 1)
  ggsave(
    filename = file.path(dir_img, "gantt_comparativo.png"),
    plot = combinado,
    width = 11.8,
    height = 8.8,
    dpi = 160,
    bg = "#ffffff"
  )
}

# ------------------------------------------------------------------------------
# EXPORTACIÓN DE CSV Y JSON PARA RAG-LLM (SIN MARKDOWNS REDUNDANTES DE HORARIOS)
# ------------------------------------------------------------------------------
formatear_df_export <- function(res, alt_label) {
  cal <- res$calendario
  data.frame(
    alternativa = rep(alt_label, nrow(cal)),
    instancia = rep(res$instancia_nombre, nrow(cal)),
    tren = cal$Tren,
    tramo = cal$Tramo,
    inicio = cal$TInicio,
    fin = cal$TFin,
    duracion = cal$Duracion,
    espera_tren = cal$Espera_tren,
    fin_tren = as.numeric(res$Tj_final[cal$Tren]),
    makespan = rep(res$makespan, nrow(cal)),
    tiempos_muertos = rep(res$tiempos_muertos, nrow(cal)),
    tiempos_muertos_tramo = as.numeric(unlist(res$tiempos_muertos_por_tramo[cal$Tramo])),
    semilla = rep(res$semilla, nrow(cal)),
    configuracion = rep(res$configuracion, nrow(cal)),
    tiempo_ejecucion = rep(res$tiempo_ejecucion, nrow(cal)),
    stringsAsFactors = FALSE
  )
}

construir_instancia_df <- function(mat_tiempos, mat_ref = NULL) {
  df <- data.frame(
    tren = TRENES_META$tren,
    ruta = TRENES_META$ruta,
    sentido = TRENES_META$sentido,
    secuencia_ops = TRENES_META$secuencia_texto,
    secuencia_tramos = TRENES_META$secuencia_tramos_texto,
    R1 = as.numeric(mat_tiempos[, "R1"]),
    R2 = as.numeric(mat_tiempos[, "R2"]),
    R3 = as.numeric(mat_tiempos[, "R3"]),
    tiempo_total = as.numeric(rowSums(mat_tiempos)),
    stringsAsFactors = FALSE
  )
  if (!is.null(mat_ref)) {
    df$delta_R1 <- as.numeric(mat_tiempos[, "R1"] - mat_ref[, "R1"])
    df$delta_R2 <- as.numeric(mat_tiempos[, "R2"] - mat_ref[, "R2"])
    df$delta_R3 <- as.numeric(mat_tiempos[, "R3"] - mat_ref[, "R3"])
    df$delta_total <- as.numeric(rowSums(mat_tiempos) - rowSums(mat_ref))
  }
  df
}

# ------------------------------------------------------------------------------
# EJECUCIÓN COMPLETA Y EXPORTACIÓN
# ------------------------------------------------------------------------------
ejecutar_y_exportar <- function(semillaA = 123L, semillaB = 456L, root = ".") {
  dir_datos  <- file.path(root, "datos")
  dir_corpus <- file.path(root, "corpus")
  dir_img    <- file.path(root, "src", "static", "images")

  dir.create(dir_datos, recursive = TRUE, showWarnings = FALSE)
  dir.create(dir_corpus, recursive = TRUE, showWarnings = FALSE)
  dir.create(dir_img, recursive = TRUE, showWarnings = FALSE)

  cat(sprintf("Ejecutando KM-GA (60%% aleatorio + 40%% K-Means/STPT) sobre Instancia A (semilla = %d)...\n", semillaA))
  resA <- ejecutar_kmga(semillaA, tiempos_inst = tiempos_ops_A, usar_kmeans = TRUE, nombre_instancia = "Instancia A")
  if (!resA$validacion$valido) {
    stop(paste("Alternativa A no es factible:", paste(resA$validacion$errores, collapse = "; ")))
  }

  # Búsqueda y control automático de semilla para Alternativa B (Instancia B + GA Base 100% aleatorio) != A
  candidatas <- unique(c(semillaB, SEMILLAS_CANDIDATAS))

  resB <- NULL
  semillas_intentadas_B <- integer(0)

  for (s_cand in candidatas) {
    semillas_intentadas_B <- c(semillas_intentadas_B, s_cand)
    cat(sprintf("Probando GA Base (100%% aleatorio) sobre Instancia B (semilla = %d)...\n", s_cand))
    candB <- ejecutar_kmga(s_cand, tiempos_inst = tiempos_ops_B, usar_kmeans = FALSE, nombre_instancia = "Instancia B")

    if (candB$validacion$valido && !horarios_son_iguales(resA$calendario, candB$calendario)) {
      resB <- candB
      break
    } else {
      cat(sprintf(" -> Semilla %d produjo un horario igual a A o inválido; probando siguiente semilla.\n", s_cand))
    }
  }

  if (is.null(resB)) {
    stop("No se encontró un Horario B factible y distinto al Horario A en las semillas candidatas.")
  }

  # Exportar CSVs en datos/ (fuentes directas para el RAG-LLM)
  dfA <- formatear_df_export(resA, "A")
  dfB <- formatear_df_export(resB, "B")
  dfComb <- rbind(dfA, dfB)

  write.csv(dfA, file.path(dir_datos, "horario_A.csv"), row.names = FALSE)
  write.csv(dfB, file.path(dir_datos, "horario_B.csv"), row.names = FALSE)
  write.csv(dfComb, file.path(dir_datos, "horarios_combinados.csv"), row.names = FALSE)

  # Limpiar markdowns redundantes de horarios en corpus/ si existían de versiones previas
  for (md_viejo in c("horario_A.md", "horario_B.md", "comparativa_horarios.md")) {
    ruta_vieja <- file.path(dir_corpus, md_viejo)
    if (file.exists(ruta_vieja)) {
      unlink(ruta_vieja)
    }
  }

  # Exportar Gantt PNGs
  generar_gantts(resA, resB, dir_img)

  # Preparar JSON resumen estructurado (fuente principal de metadatos y comparativa para el RAG-LLM)
  diff_cmax <- abs(resA$makespan - resB$makespan)
  mas_rapido <- if (resA$makespan < resB$makespan) {
    "A"
  } else if (resB$makespan < resA$makespan) {
    "B"
  } else {
    "EMPATE"
  }

  diff_muertos <- abs(resA$tiempos_muertos - resB$tiempos_muertos)
  menor_muertos <- if (resA$tiempos_muertos < resB$tiempos_muertos) {
    "A"
  } else if (resB$tiempos_muertos < resA$tiempos_muertos) {
    "B"
  } else {
    "EMPATE"
  }

  construir_resumen_alt <- function(res, alt_label) {
    df_exp <- formatear_df_export(res, alt_label)
    list(
      id = paste0("ALT-", alt_label, "-S", res$semilla),
      alternativa = alt_label,
      instancia_nombre = res$instancia_nombre,
      semilla = res$semilla,
      configuracion = res$configuracion,
      tiempo_ejecucion = res$tiempo_ejecucion,
      makespan = res$makespan,
      tiempos_muertos = res$tiempos_muertos,
      tiempos_muertos_por_tramo = res$tiempos_muertos_por_tramo,
      intervalos_muertos_por_tramo = res$intervalos_muertos_por_tramo,
      tiempos_por_ruta_tren = res$tiempos_por_ruta_tren,
      tm_final = as.list(res$Tm_final),
      tj_final = as.list(res$Tj_final),
      validacion = res$validacion,
      operaciones = df_exp
    )
  }

  instancia_A_df <- construir_instancia_df(tiempos_ops_A)
  instancia_B_df <- construir_instancia_df(tiempos_ops_B, mat_ref = tiempos_ops_A)

  resumen_json <- list(
    generado_en = format(Sys.time(), "%Y-%m-%d %H:%M:%S"),
    parametros_kmga = list(
      N = N_INDIVIDUOS,
      G = M_GENERACIONES,
      k_torneo = K_TORNEO,
      k_clusters = K_CLUSTERS,
      prop_aleatoria = PROP_ALEATORIA,
      n_aleatorios = resA$init_info$n_aleatorios,
      n_kmeans_stpt = resA$init_info$n_km_stpt,
      permutacion_stpt_base = resA$init_info$permutacion_stpt_base,
      clusters = resA$init_info$clusters,
      configuracion = sprintf("Alt A: %s | Alt B: %s", CONFIG_DESC_A, CONFIG_DESC_B),
      configuracion_A = CONFIG_DESC_A,
      configuracion_B = CONFIG_DESC_B
    ),
    red = list(
      descripcion = "Estación A — R1 — Estación B — R2 — Estación C — R3 — Estación D",
      regla_via_unica = "Cada tramo (R1, R2, R3) es de vía única bidireccional con capacidad unitaria: máximo 1 tren simultáneo por tramo (0 traslapes).",
      estaciones = c("Estación A", "Estación B", "Estación C", "Estación D"),
      tramos = c("R1", "R2", "R3")
    ),
    definicion_metricas = list(
      makespan = "Tiempo transcurrido desde t = 0 hasta que termina su último tramo el último tren de la red (Cmax).",
      fin_tren = "Minuto exacto en el que cada tren completa el último tramo de su recorrido.",
      tiempos_muertos = "Suma de todos los minutos dentro del intervalo [0, Cmax] en los que cada tramo (R1, R2, R3) no está siendo recorrido por ningún tren: sum_r (Cmax - ocupacion_total_tramo_r)."
    ),
    supuestos_y_limitaciones = list(
      disponibilidad_inicial = "Todos los trenes (T1-T5) están disponibles desde t = 0.",
      espera_estaciones = "Se permite esperar en las estaciones sin límite de capacidad ni penalización energética.",
      datos_no_modelados = c(
        "No se dispone de información ni se modela demanda real de pasajeros, ocupación de vagones o boletaje.",
        "No se modelan costos operativos, tarifas, ingresos ni prioridades comerciales.",
        "No se modelan tiempos de seguridad adicionales (headways), señalización, asignación de andenes, clima ni mantenimiento."
      ),
      alcance = "Prototipo académico de optimización combinatoria (KM-GA/GA en R) y consulta documental RAG-LLM; no es un modelo operativo ferroviario real ni emite recomendaciones subjetivas."
    ),
    instancia = instancia_A_df,
    instancia_A = instancia_A_df,
    instancia_B = instancia_B_df,
    carga_tramos = list(
      instancia_A = list(
        R1 = as.numeric(sum(tiempos_ops_A[, "R1"])),
        R2 = as.numeric(sum(tiempos_ops_A[, "R2"])),
        R3 = as.numeric(sum(tiempos_ops_A[, "R3"])),
        total = as.numeric(sum(tiempos_ops_A))
      ),
      instancia_B = list(
        R1 = as.numeric(sum(tiempos_ops_B[, "R1"])),
        R2 = as.numeric(sum(tiempos_ops_B[, "R2"])),
        R3 = as.numeric(sum(tiempos_ops_B[, "R3"])),
        total = as.numeric(sum(tiempos_ops_B))
      )
    ),
    control_semillas = list(
      semilla_A = resA$semilla,
      semilla_solicitada_B = as.integer(semillaB),
      semilla_final_B = resB$semilla,
      semillas_intentadas_B = as.integer(semillas_intentadas_B),
      horarios_distintos = !horarios_son_iguales(resA$calendario, resB$calendario)
    ),
    comparativa = list(
      makespan_A = resA$makespan,
      makespan_B = resB$makespan,
      diferencia_makespan = diff_cmax,
      horario_mas_corto = mas_rapido,
      tiempos_muertos_A = resA$tiempos_muertos,
      tiempos_muertos_B = resB$tiempos_muertos,
      diferencia_tiempos_muertos = diff_muertos,
      menor_tiempos_muertos = menor_muertos,
      tiempos_muertos_por_tramo_A = resA$tiempos_muertos_por_tramo,
      tiempos_muertos_por_tramo_B = resB$tiempos_muertos_por_tramo
    ),
    alternativa_A = construir_resumen_alt(resA, "A"),
    alternativa_B = construir_resumen_alt(resB, "B")
  )

  jsonlite::write_json(
    resumen_json,
    path = file.path(dir_datos, "horarios_resumen.json"),
    auto_unbox = TRUE,
    pretty = TRUE
  )

  cat("\n=== RESUMEN KM-GA / GA BASE TRENES (2 INSTANCIAS) ===\n")
  cat(sprintf(
    "Alternativa A [Instancia A · KM-GA 60/40]       -> Semilla: %d | Cmax: %g min | Tiempos muertos: %g min (R1=%g, R2=%g, R3=%g) | Tiempo: %.4fs | Válido: %s\n",
    resA$semilla, resA$makespan, resA$tiempos_muertos,
    resA$tiempos_muertos_por_tramo$R1, resA$tiempos_muertos_por_tramo$R2, resA$tiempos_muertos_por_tramo$R3,
    resA$tiempo_ejecucion, resA$validacion$valido
  ))
  cat(sprintf(
    "Alternativa B [Instancia B · GA 100%% Aleatorio] -> Semilla: %d | Cmax: %g min | Tiempos muertos: %g min (R1=%g, R2=%g, R3=%g) | Tiempo: %.4fs | Válido: %s\n",
    resB$semilla, resB$makespan, resB$tiempos_muertos,
    resB$tiempos_muertos_por_tramo$R1, resB$tiempos_muertos_por_tramo$R2, resB$tiempos_muertos_por_tramo$R3,
    resB$tiempo_ejecucion, resB$validacion$valido
  ))
  cat(sprintf(
    "Diferencia de Cmax: %g min | Diferencia Tiempos muertos: %g min | Horarios distintos: %s\n",
    diff_cmax, diff_muertos, !horarios_son_iguales(resA$calendario, resB$calendario)
  ))

  invisible(resumen_json)
}

if (sys.nframe() == 0L) {
  opts <- parse_args_cli(commandArgs(trailingOnly = TRUE))
  ejecutar_y_exportar(semillaA = opts$semillaA, semillaB = opts$semillaB, root = opts$root)
}
