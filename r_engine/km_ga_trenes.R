# ==============================================================================
# MOTOR KM-GA EN R PARA PROGRAMACIÓN SIMPLIFICADA DE TRENES (5 TRENES x 3 TRAMOS)
# Adaptado del Algoritmo Genético para JSSP del curso, incorporando:
#   - Instancia ferroviaria lineal A — R1 — B — R2 — C — R3 — D (vía única)
#   - Decodificador con manejo explícito de ceros de relleno en secuencia_ops
#   - Inicialización híbrida 60% aleatoria / 40% K-Means (k=2, tiempos_ops) + STPT
#   - Control automático de semillas para garantizar Alternativa A != Alternativa B
#   - Validador estricto de factibilidad (secuencias, duraciones, 0 traslapes, Cmax)
#   - Exportación CSV / JSON / Markdown y diagramas de Gantt comparativos (PNG)
# ==============================================================================

suppressPackageStartupMessages({
  library(jsonlite)
  library(ggplot2)
  library(gridExtra)
})

# ------------------------------------------------------------------------------
# PARÁMETROS FIJOS DEL PROYECTO (KM-GA)
# ------------------------------------------------------------------------------
N_TRENES       <- 5L
N_TRAMOS       <- 3L
N_INDIVIDUOS   <- 20L     # N
M_GENERACIONES <- 50L     # G
K_TORNEO       <- 3L      # k torneo
K_CLUSTERS     <- 2L      # k K-Means
PROP_ALEATORIA <- 0.60    # 60% aleatorio (12) + 40% K-Means + STPT (8)

CONFIG_DESC <- "KM-GA: Tiempo de procesamiento + STPT, k=2 (60% aleatorio / 40% K-Means)"

SEMILLAS_CANDIDATAS <- c(
  789L, 101L, 2026L, 303L, 999L, 77L, 555L, 808L, 1337L, 2025L,
  42L, 314L, 2718L, 6174L, 8888L, 1111L, 2222L, 3333L, 4444L, 5555L
)

# ------------------------------------------------------------------------------
# INSTANCIA ÚNICA DEL PROYECTO (5 TRENES x 3 TRAMOS)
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

# Tiempos de ocupación por tramo en minutos (tren x tramo R1..R3)
tiempos_ops <- matrix(c(
  # R1, R2, R3
  10,  8, 12,   # T1 (total 30 min)
   0,  9,  7,   # T2 (total 16 min)
  11,  7, 10,   # T3 (total 28 min)
  14, 10,  0,   # T4 (total 24 min)
   9,  6,  0    # T5 (total 15 min)
), nrow = N_TRENES, byrow = TRUE)

rownames(secuencia_ops) <- TRENES_META$tren
rownames(tiempos_ops)   <- TRENES_META$tren
colnames(tiempos_ops)   <- c("R1", "R2", "R3")

# Validación básica de consistencia de la instancia
for (j in seq_len(N_TRENES)) {
  tramos_j <- secuencia_ops[j, secuencia_ops[j, ] != 0L]
  if (length(tramos_j) > 0L && any(tiempos_ops[j, tramos_j] <= 0)) {
    stop(sprintf("Instancia inconsistente: T%d tiene un tramo en secuencia_ops sin tiempo positivo.", j))
  }
}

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

  # Completar hijo A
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

  # Completar hijo B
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
# Maneja explícitamente los 0 de relleno en secuencia_ops marcando trenes
# como completados cuando su siguiente paso supera ncol(secuencias) o es 0.
# ------------------------------------------------------------------------------
decodificar_evaluar <- function(cromosoma, tiempos, secuencias) {
  n_tramos_loc <- nrow(cromosoma)
  n_trenes_loc <- ncol(cromosoma)

  Tm <- rep(0, n_tramos_loc)  # tiempo de liberación de cada tramo R1..R3
  Tj <- rep(0, n_trenes_loc)  # tiempo de liberación de cada tren T1..T5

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
# INICIALIZACIÓN HÍBRIDA KM-GA: 60% ALEATORIA (12) + 40% K-MEANS + STPT (8)
# ------------------------------------------------------------------------------
generar_poblacion_inicial_kmga <- function(tiempos, n_individuos, n_tramos, n_trenes,
                                           k_clusters = 2L, prop_aleatoria = 0.60) {
  n_aleatorios <- as.integer(round(n_individuos * prop_aleatoria))
  n_km_stpt <- n_individuos - n_aleatorios

  poblacion <- vector("list", n_individuos)

  # 1) 60% población aleatoria (permutaciones válidas de 1:5 por tramo)
  for (i in seq_len(n_aleatorios)) {
    poblacion[[i]] <- t(sapply(seq_len(n_tramos), function(x) sample(seq_len(n_trenes))))
  }

  # 2) 40% K-Means (k=2, distancia euclidiana sobre tiempos_ops) + STPT
  km <- stats::kmeans(tiempos, centers = k_clusters, nstart = 20L)
  tpt <- rowSums(tiempos)

  # Ordenar clústeres de menor a mayor tiempo total promedio (STPT inter-clúster)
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
  crom_base <- matrix(
    rep(permutacion_stpt_base, each = n_tramos),
    nrow = n_tramos,
    ncol = n_trenes
  )
  # Corregir construcción por filas
  crom_base <- do.call(rbind, replicate(n_tramos, permutacion_stpt_base, simplify = FALSE))

  crom_key <- function(mat) paste(as.integer(mat), collapse = ",")
  claves_km <- character(0)

  if (n_km_stpt >= 1L) {
    poblacion[[n_aleatorios + 1L]] <- crom_base
    claves_km <- c(claves_km, crom_key(crom_base))
  }

  # Resto de individuos K-Means + STPT con variación controlada intra-clúster
  if (n_km_stpt >= 2L) {
    for (idx_local in 2:n_km_stpt) {
      candidato <- crom_base
      encontrado <- FALSE

      for (intento in 1:80) {
        cand_mat <- matrix(NA_integer_, nrow = n_tramos, ncol = n_trenes)
        for (m in seq_len(n_tramos)) {
          # Variar orden intra-clúster respetando la precedencia STPT entre clústeres
          fila_grupos <- lapply(grupos_ordenados, function(g) {
            if (length(g) <= 1L) {
              g
            } else if (runif(1) < 0.75) {
              sample_seguro(g)
            } else {
              # Swap aleatorio de 2 miembros del mismo clúster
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
# VALIDADOR ESTRICTO DE FACTIBILIDAD
# Verifica:
#   1) Respeto estricto de secuencia_ops (12 ops, orden de pasos y precedencia)
#   2) Duraciones exactas iguales a tiempos_ops
#   3) Cero traslapes en R1, R2 y R3
#   4) Cálculo exacto de makespan (Cmax)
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

  # 1) Respeto estricto de secuencia_ops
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

  # 2) Duraciones exactas iguales a tiempos_ops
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

  # 3) Cero traslapes en R1, R2 y R3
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

  # 4) Cálculo exacto de makespan (Cmax)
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
# EJECUTOR PRINCIPAL DE KM-GA PARA UNA SEMILLA
# ------------------------------------------------------------------------------
ejecutar_kmga <- function(semilla) {
  set.seed(semilla)
  t_ini <- proc.time()[["elapsed"]]

  # 1. Población inicial híbrida (60% aleatoria / 40% K-Means + STPT)
  init_info <- generar_poblacion_inicial_kmga(
    tiempos = tiempos_ops,
    n_individuos = N_INDIVIDUOS,
    n_tramos = N_TRAMOS,
    n_trenes = N_TRENES,
    k_clusters = K_CLUSTERS,
    prop_aleatoria = PROP_ALEATORIA
  )
  P <- init_info$poblacion

  # 2. Decodificar y evaluar P
  evaluacion_P <- evaluar_poblacion(P, tiempos_ops, secuencia_ops)
  makespans_P <- evaluacion_P$makespans
  calendarios_P <- evaluacion_P$calendarios
  Tm_finales_P <- evaluacion_P$Tm_finales
  Tj_finales_P <- evaluacion_P$Tj_finales

  if (!any(is.finite(makespans_P))) {
    stop(sprintf("Semilla %d: la población inicial no contiene ningún cromosoma válido.", semilla))
  }

  # 3. Mejor histórico C*, S* y Cmax*
  idx_mejor <- which.min(makespans_P)
  C_estrella <- P[[idx_mejor]]
  S_estrella <- calendarios_P[[idx_mejor]]
  Tm_estrella <- Tm_finales_P[[idx_mejor]]
  Tj_estrella <- Tj_finales_P[[idx_mejor]]
  Cmax_estrella <- makespans_P[idx_mejor]

  historial_cmax <- numeric(M_GENERACIONES + 1L)
  historial_cmax[1L] <- Cmax_estrella

  # 4. Evolución durante G = 50 generaciones
  for (gen in seq_len(M_GENERACIONES)) {
    validos <- is.finite(makespans_P)
    if (!any(validos)) {
      stop(sprintf("Semilla %d, generación %d: P no contiene individuos válidos.", semilla, gen))
    }

    peor_makespan_valido <- max(makespans_P[validos])
    epsilon_fitness <- 1

    fitness <- rep(0, N_INDIVIDUOS)
    fitness[validos] <- peor_makespan_valido - makespans_P[validos] + epsilon_fitness

    # Selección: N torneos de tamaño k sobre P
    ganadores <- vector("list", N_INDIVIDUOS)
    for (i in seq_len(N_INDIVIDUOS)) {
      participantes <- sample(seq_len(N_INDIVIDUOS), K_TORNEO)
      idx_ganador <- participantes[which.max(fitness[participantes])]
      ganadores[[i]] <- P[[idx_ganador]]
    }

    # Construir nueva población P': ~95% PMX fila por fila + clones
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

    # Mutación mixta progresiva de P'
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

    # Decodificar y evaluar P'
    evaluacion_P_prima <- evaluar_poblacion(P_prima, tiempos_ops, secuencia_ops)
    makespans_P_prima <- evaluacion_P_prima$makespans
    calendarios_P_prima <- evaluacion_P_prima$calendarios
    Tm_finales_P_prima <- evaluacion_P_prima$Tm_finales
    Tj_finales_P_prima <- evaluacion_P_prima$Tj_finales

    # Elitismo por makespan
    idx_peor_P_prima <- which.max(makespans_P_prima)[1L]
    if (Cmax_estrella < makespans_P_prima[idx_peor_P_prima]) {
      P_prima[[idx_peor_P_prima]] <- C_estrella
      makespans_P_prima[idx_peor_P_prima] <- Cmax_estrella
      calendarios_P_prima[[idx_peor_P_prima]] <- S_estrella
      Tm_finales_P_prima[[idx_peor_P_prima]] <- Tm_estrella
      Tj_finales_P_prima[[idx_peor_P_prima]] <- Tj_estrella
    }

    # Actualizar C*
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

  validacion <- validar_horario(S_ordenado, tiempos_ops, secuencia_ops, Cmax_estrella)

  list(
    semilla = as.integer(semilla),
    configuracion = CONFIG_DESC,
    tiempo_ejecucion = tiempo_ejecucion,
    makespan = Cmax_estrella,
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
construir_plot_gantt <- function(calendario, makespan, semilla, etiqueta_alt, xlim_max) {
  colores_tren <- c(
    "T1" = "#1f77b4",
    "T2" = "#2ca02c",
    "T3" = "#d95f02",
    "T4" = "#7570b3",
    "T5" = "#e7298a"
  )

  rutas_legend <- c(
    "T1" = "T1 (Expreso A -> D, 30m)",
    "T2" = "T2 (Local B -> D, 16m)",
    "T3" = "T3 (Expreso D -> A, 28m)",
    "T4" = "T4 (Carga A -> C, 24m)",
    "T5" = "T5 (Local C -> A, 15m)"
  )

  df <- calendario
  df$Tramo <- factor(df$Tramo, levels = c("R3", "R2", "R1"))
  df$Tren  <- factor(df$Tren, levels = c("T1", "T2", "T3", "T4", "T5"))
  df$y_num <- as.numeric(df$Tramo)
  df$etiqueta <- sprintf("%s\n[%g-%g]", df$Tren, df$TInicio, df$TFin)

  ggplot(df) +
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
      title = sprintf("Alternativa %s — Semilla %d | Cmax = %g min | 0 Traslapes", etiqueta_alt, semilla, makespan),
      x = "Tiempo (minutos desde t = 0)",
      y = "Tramo de vía única"
    ) +
    theme_minimal(base_size = 11.5) +
    theme(
      plot.title = element_text(face = "bold", size = 12.5, color = "#0f172a"),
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

  pA <- construir_plot_gantt(resA$calendario, resA$makespan, resA$semilla, "A", xlim_max)
  pB <- construir_plot_gantt(resB$calendario, resB$makespan, resB$semilla, "B", xlim_max)

  ggsave(
    filename = file.path(dir_img, "gantt_A.png"),
    plot = pA,
    width = 11,
    height = 4.6,
    dpi = 160,
    bg = "#ffffff"
  )

  ggsave(
    filename = file.path(dir_img, "gantt_B.png"),
    plot = pB,
    width = 11,
    height = 4.6,
    dpi = 160,
    bg = "#ffffff"
  )

  combinado <- gridExtra::arrangeGrob(pA, pB, ncol = 1)
  ggsave(
    filename = file.path(dir_img, "gantt_comparativo.png"),
    plot = combinado,
    width = 11.5,
    height = 8.6,
    dpi = 160,
    bg = "#ffffff"
  )
}

# ------------------------------------------------------------------------------
# EXPORTACIÓN DE CSV, JSON Y MARKDOWN PARA RAG
# ------------------------------------------------------------------------------
formatear_df_export <- function(res, alt_label) {
  cal <- res$calendario
  data.frame(
    alternativa = rep(alt_label, nrow(cal)),
    tren = cal$Tren,
    tramo = cal$Tramo,
    inicio = cal$TInicio,
    fin = cal$TFin,
    duracion = cal$Duracion,
    espera_tren = cal$Espera_tren,
    makespan = rep(res$makespan, nrow(cal)),
    semilla = rep(res$semilla, nrow(cal)),
    configuracion = rep(res$configuracion, nrow(cal)),
    tiempo_ejecucion = rep(res$tiempo_ejecucion, nrow(cal)),
    stringsAsFactors = FALSE
  )
}

escribir_markdown_alternativa <- function(res, alt_label, ruta_md) {
  df <- formatear_df_export(res, alt_label)
  val <- res$validacion
  trenes_fin <- sapply(TRENES_META$tren, function(tr) {
    sub <- df[df$tren == tr, , drop = FALSE]
    max(sub$fin)
  })
  esperas_tren <- sapply(TRENES_META$tren, function(tr) {
    sub <- df[df$tren == tr, , drop = FALSE]
    sum(sub$espera_tren)
  })

  lineas <- c(
    sprintf("# Horario Candidato — Alternativa %s", alt_label),
    "",
    sprintf("- **Identificador:** `Alternativa %s`", alt_label),
    sprintf("- **Semilla utilizada:** `%d`", res$semilla),
    sprintf("- **Configuración del algoritmo:** `%s`", res$configuracion),
    sprintf("- **Parámetros:** `N = %d`, `G = %d`, `k_torneo = %d`, `k = %d`", N_INDIVIDUOS, M_GENERACIONES, K_TORNEO, K_CLUSTERS),
    sprintf("- **Tiempo de ejecución (s):** `%.4f`", res$tiempo_ejecucion),
    sprintf("- **Makespan total (Cmax):** `%g` minutos", res$makespan),
    sprintf("- **Validación estricta de factibilidad:** `%s` (secuencias=%s, duraciones=%s, sin_traslapes=%s, makespan=%s)",
            ifelse(val$valido, "VÁLIDO", "INVÁLIDO"),
            val$secuencias_ok, val$duraciones_ok, val$sin_traslapes_ok, val$makespan_ok),
    "",
    sprintf("## Tabla de programación — Alternativa %s", alt_label),
    "",
    "| alternativa | tren | tramo | inicio (min) | fin (min) | duracion (min) | espera_tren (min) | makespan (min) |",
    "| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |"
  )

  for (i in seq_len(nrow(df))) {
    lineas <- c(lineas, sprintf(
      "| %s | %s | %s | %g | %g | %g | %g | %g |",
      df$alternativa[i], df$tren[i], df$tramo[i],
      df$inicio[i], df$fin[i], df$duracion[i], df$espera_tren[i], df$makespan[i]
    ))
  }

  lineas <- c(
    lineas,
    "",
    sprintf("## Resumen por tren y por tramo — Alternativa %s", alt_label),
    ""
  )

  for (tr in names(trenes_fin)) {
    lineas <- c(lineas, sprintf(
      "- **%s**: finaliza en `t = %g` min; espera acumulada = `%g` min.",
      tr, trenes_fin[[tr]], esperas_tren[[tr]]
    ))
  }

  lineas <- c(lineas, "")
  for (r in names(res$Tm_final)) {
    lineas <- c(lineas, sprintf("- **Tramo %s**: último uso finaliza en `t = %g` min.", r, res$Tm_final[[r]]))
  }

  writeLines(lineas, con = ruta_md, useBytes = FALSE)
}

escribir_markdown_comparativa <- function(resA, resB, semilla_solicitada_B, semillas_intentadas_B, ruta_md) {
  cmaxA <- resA$makespan
  cmaxB <- resB$makespan
  diff_cmax <- abs(cmaxA - cmaxB)

  if (cmaxA < cmaxB) {
    ganador_tiempo <- sprintf("La Alternativa A termina antes por %g minutos (A: %g min vs B: %g min).", diff_cmax, cmaxA, cmaxB)
  } else if (cmaxB < cmaxA) {
    ganador_tiempo <- sprintf("La Alternativa B termina antes por %g minutos (B: %g min vs A: %g min).", diff_cmax, cmaxB, cmaxA)
  } else {
    ganador_tiempo <- sprintf("Ambas alternativas tienen exactamente el mismo makespan de %g minutos (diferencia de 0 minutos).", cmaxA)
  }

  espera_total_A <- sum(resA$calendario$Espera_tren)
  espera_total_B <- sum(resB$calendario$Espera_tren)

  lineas <- c(
    "# Comparativa Objetiva de Horarios — Alternativa A vs Alternativa B",
    "",
    "Este documento compara objetivamente las métricas de los dos horarios factibles y distintos generados por el motor KM-GA en R, sin emitir recomendaciones ni juicios de valor.",
    "",
    "## Métricas globales",
    "",
    "| Métrica | Alternativa A | Alternativa B |",
    "| :--- | :---: | :---: |",
    sprintf("| Semilla utilizada | %d | %d |", resA$semilla, resB$semilla),
    sprintf("| Configuración | %s | %s |", resA$configuracion, resB$configuracion),
    sprintf("| Makespan (Cmax) | %g min | %g min |", cmaxA, cmaxB),
    sprintf("| Tiempo de ejecución | %.4f s | %.4f s |", resA$tiempo_ejecucion, resB$tiempo_ejecucion),
    sprintf("| Espera acumulada de trenes | %g min | %g min |", espera_total_A, espera_total_B),
    sprintf("| Validación estricta (0 traslapes) | %s | %s |",
            ifelse(resA$validacion$valido, "VÁLIDO", "INVÁLIDO"),
            ifelse(resB$validacion$valido, "VÁLIDO", "INVÁLIDO")),
    "",
    "## Comparación de tiempo de finalización (Makespan)",
    "",
    sprintf("- **Resultado de comparación temporal:** %s", ganador_tiempo),
    sprintf("- **Diferencia absoluta de makespan:** `%g` minutos.", diff_cmax),
    sprintf("- **Control automático de semillas para B:** semilla solicitada = `%d`; semilla final utilizada = `%d`; semillas evaluadas = `%s`.",
            semilla_solicitada_B, resB$semilla, paste(semillas_intentadas_B, collapse = ", ")),
    "",
    "## Tiempo de finalización por tren (minutos)",
    "",
    "| Tren | Fin en Alternativa A (min) | Fin en Alternativa B (min) | Diferencia (B - A) |",
    "| :--- | :---: | :---: | :---: |"
  )

  for (tr in TRENES_META$tren) {
    finA <- max(resA$calendario$TFin[resA$calendario$Tren == tr])
    finB <- max(resB$calendario$TFin[resB$calendario$Tren == tr])
    lineas <- c(lineas, sprintf("| %s | %g | %g | %+g |", tr, finA, finB, finB - finA))
  }

  writeLines(lineas, con = ruta_md, useBytes = FALSE)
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

  cat(sprintf("Ejecutando KM-GA para Alternativa A (semilla = %d)...\n", semillaA))
  resA <- ejecutar_kmga(semillaA)
  if (!resA$validacion$valido) {
    stop(paste("Alternativa A no es factible:", paste(resA$validacion$errores, collapse = "; ")))
  }

  # Búsqueda y control automático de semilla para B != A
  candidatas <- unique(c(semillaB, SEMILLAS_CANDIDATAS))
  candidatas <- candidatas[candidatas != semillaA]

  resB <- NULL
  semillas_intentadas_B <- integer(0)

  for (s_cand in candidatas) {
    semillas_intentadas_B <- c(semillas_intentadas_B, s_cand)
    cat(sprintf("Probando KM-GA para Alternativa B (semilla = %d)...\n", s_cand))
    candB <- ejecutar_kmga(s_cand)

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

  # Exportar CSVs
  dfA <- formatear_df_export(resA, "A")
  dfB <- formatear_df_export(resB, "B")
  dfComb <- rbind(dfA, dfB)

  write.csv(dfA, file.path(dir_datos, "horario_A.csv"), row.names = FALSE)
  write.csv(dfB, file.path(dir_datos, "horario_B.csv"), row.names = FALSE)
  write.csv(dfComb, file.path(dir_datos, "horarios_combinados.csv"), row.names = FALSE)

  # Exportar Markdown al corpus
  escribir_markdown_alternativa(resA, "A", file.path(dir_corpus, "horario_A.md"))
  escribir_markdown_alternativa(resB, "B", file.path(dir_corpus, "horario_B.md"))
  escribir_markdown_comparativa(resA, resB, semillaB, semillas_intentadas_B, file.path(dir_corpus, "comparativa_horarios.md"))

  # Exportar Gantt PNGs
  generar_gantts(resA, resB, dir_img)

  # Preparar JSON resumen estructurado
  diff_cmax <- abs(resA$makespan - resB$makespan)
  mas_rapido <- if (resA$makespan < resB$makespan) {
    "A"
  } else if (resB$makespan < resA$makespan) {
    "B"
  } else {
    "EMPATE"
  }

  construir_resumen_alt <- function(res, alt_label) {
    df_exp <- formatear_df_export(res, alt_label)
    list(
      id = paste0("ALT-", alt_label, "-S", res$semilla),
      alternativa = alt_label,
      semilla = res$semilla,
      configuracion = res$configuracion,
      tiempo_ejecucion = res$tiempo_ejecucion,
      makespan = res$makespan,
      espera_total = sum(res$calendario$Espera_tren),
      tm_final = as.list(res$Tm_final),
      tj_final = as.list(res$Tj_final),
      validacion = res$validacion,
      operaciones = df_exp
    )
  }

  instancia_df <- data.frame(
    tren = TRENES_META$tren,
    ruta = TRENES_META$ruta,
    sentido = TRENES_META$sentido,
    secuencia_ops = TRENES_META$secuencia_texto,
    secuencia_tramos = TRENES_META$secuencia_tramos_texto,
    R1 = tiempos_ops[, "R1"],
    R2 = tiempos_ops[, "R2"],
    R3 = tiempos_ops[, "R3"],
    tiempo_total = rowSums(tiempos_ops),
    stringsAsFactors = FALSE
  )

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
      configuracion = CONFIG_DESC
    ),
    red = list(
      descripcion = "Estación A — R1 — Estación B — R2 — Estación C — R3 — Estación D",
      estaciones = c("Estación A", "Estación B", "Estación C", "Estación D"),
      tramos = c("R1", "R2", "R3")
    ),
    instancia = instancia_df,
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
      horario_mas_corto = mas_rapido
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

  cat("\n=== RESUMEN KM-GA TRENES ===\n")
  cat(sprintf("Alternativa A -> Semilla: %d | Cmax: %g min | Tiempo: %.4fs | Válido: %s\n",
              resA$semilla, resA$makespan, resA$tiempo_ejecucion, resA$validacion$valido))
  cat(sprintf("Alternativa B -> Semilla: %d | Cmax: %g min | Tiempo: %.4fs | Válido: %s\n",
              resB$semilla, resB$makespan, resB$tiempo_ejecucion, resB$validacion$valido))
  cat(sprintf("Diferencia de Cmax: %g min | Horarios distintos: %s\n",
              diff_cmax, !horarios_son_iguales(resA$calendario, resB$calendario)))

  invisible(resumen_json)
}

if (sys.nframe() == 0L) {
  opts <- parse_args_cli(commandArgs(trailingOnly = TRUE))
  ejecutar_y_exportar(semillaA = opts$semillaA, semillaB = opts$semillaB, root = opts$root)
}
