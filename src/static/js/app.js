document.addEventListener('DOMContentLoaded', () => {
  const TRAIN_COLORS = {
    T1: '#1f77b4',
    T2: '#2ca02c',
    T3: '#d95f02',
    T4: '#7570b3',
    T5: '#e7298a'
  }

  const TRAIN_LABELS = {
    T1: 'T1 (Expreso A -> D)',
    T2: 'T2 (Local B -> D)',
    T3: 'T3 (Expreso D -> A)',
    T4: 'T4 (Carga A -> C)',
    T5: 'T5 (Local C -> A)'
  }

  let estadoActual = null

  function escaparHtml (str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;')
  }

  function formatearRespuesta (texto) {
    return escaparHtml(texto)
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\n/g, '<br>')
  }

  function mostrarFeedback (el, msg, tipo) {
    el.textContent = msg
    el.className = `feedback ${tipo}`
  }

  function celdaConDelta (valor, delta) {
    if (delta === undefined || delta === null || Number(delta) === 0) {
      return `${valor}`
    }
    const d = Number(delta)
    const signo = d > 0 ? `+${d}` : `${d}`
    const cls = d > 0 ? 'delta-up' : 'delta-down'
    return `<span class="cell-changed">${valor} <span class="delta-badge ${cls}">${signo}</span></span>`
  }

  function renderTablaInstancia (tableId, tfootId, filas, carga, mostrarDeltas = false) {
    const tbody = document.querySelector(`#${tableId} tbody`)
    const tfoot = document.getElementById(tfootId)
    tbody.innerHTML = ''
    ;(filas || []).forEach(row => {
      const tr = document.createElement('tr')
      tr.innerHTML = `
        <td><strong>${escaparHtml(row.tren)}</strong></td>
        <td>${escaparHtml(row.ruta)}</td>
        <td><code>${escaparHtml(row.secuencia_ops)}</code></td>
        <td>${mostrarDeltas ? celdaConDelta(row.R1, row.delta_R1) : row.R1}</td>
        <td>${mostrarDeltas ? celdaConDelta(row.R2, row.delta_R2) : row.R2}</td>
        <td>${mostrarDeltas ? celdaConDelta(row.R3, row.delta_R3) : row.R3}</td>
        <td><strong>${mostrarDeltas ? celdaConDelta(row.tiempo_total, row.delta_total) : row.tiempo_total} m</strong></td>
      `
      tbody.appendChild(tr)
    })

    if (tfoot && carga) {
      tfoot.innerHTML = `
        <tr class="tfoot-summary">
          <td colspan="3"><strong>Carga total por tramo</strong></td>
          <td><strong>${carga.R1} m</strong></td>
          <td><strong>${carga.R2} m</strong></td>
          <td><strong>${carga.R3} m</strong></td>
          <td><strong>${carga.total} m</strong></td>
        </tr>
      `
    }
  }

  function renderInstancias (resumen) {
    const instA = resumen.instancia_A || resumen.instancia || []
    const instB = resumen.instancia_B || instA
    const cargaA = resumen.carga_tramos ? resumen.carga_tramos.instancia_A : null
    const cargaB = resumen.carga_tramos ? resumen.carga_tramos.instancia_B : null

    renderTablaInstancia('tabla-instancia-a', 'tfoot-instancia-a', instA, cargaA, false)
    renderTablaInstancia('tabla-instancia-b', 'tfoot-instancia-b', instB, cargaB, true)

    const params = resumen.parametros_kmga
    const kv = document.getElementById('lista-parametros')
    kv.innerHTML = `
      <li><strong>Alternativa A:</strong> ${escaparHtml(params.configuracion_A || params.configuracion)}</li>
      <li><strong>Alternativa B:</strong> ${escaparHtml(params.configuracion_B || 'GA Base 100% aleatorio')}</li>
      <li><strong>Población (N):</strong> ${params.N} | <strong>Generaciones (G):</strong> ${params.G} | <strong>k_torneo:</strong> ${params.k_torneo} | <strong>k K-Means:</strong> ${params.k_clusters}</li>
      <li><strong>Permutación STPT base (Instancia A):</strong> <code>${(params.permutacion_stpt_base || []).join(' → ')}</code></li>
    `

    const cGrid = document.getElementById('clusters-info')
    cGrid.innerHTML = ''
    ;(params.clusters || []).forEach(c => {
      const div = document.createElement('div')
      div.className = 'cluster-box'
      div.innerHTML = `
        <strong>Clúster ${c.cluster_id} (Orden STPT #${c.orden_stpt})</strong><br>
        Trenes: <code>${(c.trenes || []).join(', ')}</code><br>
        TPT promedio: <strong>${c.tiempo_total_promedio} min</strong>
      `
      cGrid.appendChild(div)
    })
  }

  function renderTarjetaAlternativa (alt, sufijo) {
    document.getElementById(`title-alt-${sufijo}`).textContent =
      `Semilla ${alt.semilla} (${alt.id})`
    document.getElementById(`cmax-alt-${sufijo}`).textContent = `${alt.makespan} min`

    const tm = alt.tiempos_muertos_por_tramo || { R1: 0, R2: 0, R3: 0 }
    const tmTotal = alt.tiempos_muertos ?? 0

    document.getElementById(`meta-alt-${sufijo}`).innerHTML = `
      <span><strong>Ejecución:</strong> ${Number(alt.tiempo_ejecucion).toFixed(4)} s</span>
      <span><strong>Tiempos muertos:</strong> <strong>${tmTotal} min</strong> <small>(R1: ${tm.R1}m · R2: ${tm.R2}m · R3: ${tm.R3}m)</small></span>
      <span><strong>Operaciones:</strong> ${alt.validacion.total_operaciones}</span>
    `

    const v = alt.validacion
    const checks = [
      ['Secuencias', v.secuencias_ok],
      ['Duraciones', v.duraciones_ok],
      ['0 Traslapes', v.sin_traslapes_ok],
      ['Makespan Cmax', v.makespan_ok]
    ]
    const vRow = document.getElementById(`validacion-alt-${sufijo}`)
    vRow.innerHTML = checks
      .map(
        ([label, ok]) =>
          `<span class="v-badge ${ok ? 'v-ok' : 'v-err'}">${ok ? '✓' : '✗'} ${label}</span>`
      )
      .join('')
  }

  function renderTablaHorario (tbodySelector, operaciones) {
    const tbody = document.querySelector(tbodySelector)
    tbody.innerHTML = ''
    operaciones.forEach(op => {
      const tr = document.createElement('tr')
      tr.innerHTML = `
        <td>${escaparHtml(op.alternativa)}</td>
        <td><strong>${escaparHtml(op.tren)}</strong></td>
        <td><code>${escaparHtml(op.tramo)}</code></td>
        <td>${op.inicio}</td>
        <td>${op.fin}</td>
        <td>${op.duracion}</td>
        <td>${op.espera_tren}</td>
        <td><strong>${op.fin_tren ?? '—'}</strong></td>
        <td>${op.makespan}</td>
      `
      tbody.appendChild(tr)
    })
  }

  function renderGanttSvg (resumen) {
    const legend = document.getElementById('svg-gantt-legend')
    const trainItems = Object.entries(TRAIN_LABELS)
      .map(
        ([t, label]) => `
        <div class="legend-item">
          <span class="legend-swatch" style="background:${TRAIN_COLORS[t]}"></span>
          <span>${escaparHtml(label)}</span>
        </div>`
      )
      .join('')

    legend.innerHTML =
      trainItems +
      `
      <div class="legend-item">
        <span class="legend-swatch legend-dead"></span>
        <span>Tiempo muerto (tramo libre hasta Cmax)</span>
      </div>`

    const maxCmax = Math.max(resumen.alternativa_A.makespan, resumen.alternativa_B.makespan)
    const xMax = Math.ceil((maxCmax * 1.12) / 5) * 5
    const container = document.getElementById('svg-gantt-container')
    container.innerHTML = ''

    ;[resumen.alternativa_A, resumen.alternativa_B].forEach(alt => {
      const card = document.createElement('div')
      card.className = 'svg-gantt-card'
      const width = 940
      const height = 225
      const padL = 85
      const padR = 35
      const padT = 26
      const padB = 34
      const plotW = width - padL - padR
      const tramos = ['R1', 'R2', 'R3']
      const rowH = (height - padT - padB) / tramos.length
      const scaleX = min => padL + (min / xMax) * plotW

      let ticks = ''
      for (let t = 0; t <= xMax; t += 5) {
        const x = scaleX(t)
        ticks += `<line x1="${x}" y1="${padT}" x2="${x}" y2="${height - padB}" stroke="#e2e8f0" stroke-dasharray="3,3" />`
        ticks += `<text x="${x}" y="${height - 12}" text-anchor="middle" font-size="11" fill="#475569">${t}m</text>`
      }

      let rows = ''
      tramos.forEach((tramo, idx) => {
        const yCenter = padT + rowH * idx + rowH / 2
        rows += `<text x="${padL - 10}" y="${yCenter + 4}" text-anchor="end" font-size="12" font-weight="700" fill="#0f172a">${tramo}</text>`
        rows += `<line x1="${padL}" y1="${yCenter}" x2="${padL + plotW}" y2="${yCenter}" stroke="#e2e8f0" />`
      })

      // Dibujar bloques de tiempos muertos por tramo hasta Cmax
      let deadBars = ''
      const intervalos = alt.intervalos_muertos_por_tramo || {}
      tramos.forEach((tramo, idx) => {
        const huecos = intervalos[tramo] || []
        const yTop = padT + rowH * idx + 9
        const barH = rowH - 18
        huecos.forEach(h => {
          const x1 = scaleX(h.inicio)
          const x2 = scaleX(h.fin)
          const bw = Math.max(2, x2 - x1)
          const titulo = `Tiempo muerto en ${tramo}: [${h.inicio}, ${h.fin}] min (${h.duracion} min sin ningún tren)`
          const etiquetaMuerto = bw >= 42 ? `${h.duracion}m` : ''
          deadBars += `
            <g>
              <title>${escaparHtml(titulo)}</title>
              <rect x="${x1}" y="${yTop}" width="${bw}" height="${barH}" rx="3" fill="url(#deadHatch-${alt.alternativa})" stroke="#94a3b8" stroke-width="1" stroke-dasharray="3,2" />
              ${etiquetaMuerto ? `<text x="${x1 + bw / 2}" y="${yTop + barH / 2 + 4}" text-anchor="middle" font-size="10" font-weight="600" fill="#64748b">${etiquetaMuerto}</text>` : ''}
            </g>
          `
        })
      })

      let bars = ''
      alt.operaciones.forEach(op => {
        const idx = tramos.indexOf(op.tramo)
        const yTop = padT + rowH * idx + 7
        const barH = rowH - 14
        const x1 = scaleX(op.inicio)
        const x2 = scaleX(op.fin)
        const bw = Math.max(2, x2 - x1)
        const color = TRAIN_COLORS[op.tren] || '#334155'
        const titulo = `${op.tren} en ${op.tramo}: [${op.inicio}, ${op.fin}] min (duración ${op.duracion}m, fin tren ${op.fin_tren}m)`

        bars += `
          <g>
            <title>${escaparHtml(titulo)}</title>
            <rect x="${x1}" y="${yTop}" width="${bw}" height="${barH}" rx="4" fill="${color}" stroke="#0f172a" stroke-width="1" opacity="0.93" />
            <text x="${x1 + bw / 2}" y="${yTop + barH / 2 + 4}" text-anchor="middle" font-size="11" font-weight="700" fill="#ffffff">${op.tren} (${op.inicio}-${op.fin})</text>
          </g>
        `
      })

      const cmaxX = scaleX(alt.makespan)
      const cmaxAnchor = alt.makespan > xMax * 0.85 ? 'end' : 'start'
      const cmaxDx = alt.makespan > xMax * 0.85 ? -6 : 6
      const tm = alt.tiempos_muertos_por_tramo || { R1: 0, R2: 0, R3: 0 }
      const instLabel = alt.instancia_nombre || `Instancia ${alt.alternativa}`

      card.innerHTML = `
        <h4>Alternativa ${alt.alternativa} (${escaparHtml(instLabel)}) — Semilla ${alt.semilla} | Cmax = ${alt.makespan} min | Tiempos muertos = ${alt.tiempos_muertos ?? 0} min (R1: ${tm.R1}m, R2: ${tm.R2}m, R3: ${tm.R3}m)</h4>
        <svg viewBox="0 0 ${width} ${height}" width="100%" height="auto" role="img" aria-label="Gantt Alternativa ${alt.alternativa}">
          <defs>
            <pattern id="deadHatch-${alt.alternativa}" width="8" height="8" patternTransform="rotate(45 0 0)" patternUnits="userSpaceOnUse">
              <rect width="8" height="8" fill="#f1f5f9" />
              <line x1="0" y1="0" x2="0" y2="8" stroke="#cbd5e1" stroke-width="2" />
            </pattern>
          </defs>
          <rect x="${padL}" y="${padT}" width="${plotW}" height="${height - padT - padB}" fill="#ffffff" stroke="#cbd5e1" />
          ${ticks}
          ${rows}
          ${deadBars}
          ${bars}
          <line x1="${cmaxX}" y1="${padT - 4}" x2="${cmaxX}" y2="${height - padB}" stroke="#dc2626" stroke-width="2" stroke-dasharray="5,4" />
          <text x="${cmaxX + cmaxDx}" y="${padT - 8}" text-anchor="${cmaxAnchor}" font-size="12" font-weight="700" fill="#b91c1c">Cmax = ${alt.makespan} min</text>
        </svg>
      `
      container.appendChild(card)
    })
  }

  function renderEstadoCompleto (data) {
    estadoActual = data
    const resumen = data.resumen

    document.getElementById('pill-r-status').textContent =
      `Motor R: A=${resumen.alternativa_A.makespan}m | B=${resumen.alternativa_B.makespan}m`
    document.getElementById('pill-r-status').className = 'pill pill-ok'

    const geminiPill = document.getElementById('pill-gemini-status')
    if (data.gemini && data.gemini.api_key_configurada) {
      geminiPill.textContent = `Gemini: ${data.gemini.modelo}`
      geminiPill.className = 'pill pill-ok'
    } else {
      geminiPill.textContent = 'Gemini API: clave faltante en .env'
      geminiPill.className = 'pill pill-err'
    }

    document.getElementById('input-semilla-a').value = resumen.control_semillas.semilla_A
    document.getElementById('input-semilla-b').value = resumen.control_semillas.semilla_final_B

    renderInstancias(resumen)
    renderTarjetaAlternativa(resumen.alternativa_A, 'a')
    renderTarjetaAlternativa(resumen.alternativa_B, 'b')
    renderTablaHorario('#tabla-horario-a tbody', resumen.alternativa_A.operaciones)
    renderTablaHorario('#tabla-horario-b tbody', resumen.alternativa_B.operaciones)

    const comp = resumen.comparativa
    let compTexto = ''
    if (comp.horario_mas_corto === 'EMPATE') {
      compTexto = `Empate en makespan: Alternativa A (${comp.makespan_A} min) y Alternativa B (${comp.makespan_B} min), diferencia de 0 min.`
    } else {
      compTexto = `Alternativa ${comp.horario_mas_corto} termina antes por ${comp.diferencia_makespan} min (A: ${comp.makespan_A} min vs B: ${comp.makespan_B} min).`
    }
    compTexto += ` Tiempos muertos: A = ${comp.tiempos_muertos_A ?? 0} min vs B = ${comp.tiempos_muertos_B ?? 0} min (diferencia: ${comp.diferencia_tiempos_muertos ?? 0} min).`
    document.getElementById('resumen-comparativo-texto').textContent = compTexto

    renderGanttSvg(resumen)

    const corpusDiv = document.getElementById('corpus-badges')
    corpusDiv.innerHTML = (data.documentos_corpus || [])
      .map(doc => `<span class="doc-badge">${escaparHtml(doc)}</span>`)
      .join('')
  }

  function renderPreferencias (lista) {
    const tbody = document.querySelector('#tabla-preferencias tbody')
    tbody.innerHTML = ''
    if (!lista || !lista.length) {
      const tr = document.createElement('tr')
      tr.innerHTML = '<td colspan="7" class="muted">Sin preferencias registradas todavía.</td>'
      tbody.appendChild(tr)
      return
    }
    lista.forEach(item => {
      const tr = document.createElement('tr')
      tr.innerHTML = `
        <td>${escaparHtml(item.fecha_hora)}</td>
        <td><code>${escaparHtml(item.id_alternativa_a)}</code></td>
        <td>${escaparHtml(item.makespan_a)} min</td>
        <td><code>${escaparHtml(item.id_alternativa_b)}</code></td>
        <td>${escaparHtml(item.makespan_b)} min</td>
        <td><strong>${escaparHtml(item.eleccion)}</strong></td>
        <td>${escaparHtml(item.observacion || '—')}</td>
      `
      tbody.appendChild(tr)
    })
  }

  async function cargarInicial () {
    const [resEstado, resPref] = await Promise.all([
      fetch('/api/estado').then(r => r.json()),
      fetch('/api/preferencias').then(r => r.json())
    ])
    if (resEstado.ok) {
      renderEstadoCompleto(resEstado)
    } else {
      mostrarFeedback(document.getElementById('kmga-feedback'), resEstado.error || 'Error cargando estado.', 'err')
    }
    if (resPref.ok) {
      renderPreferencias(resPref.preferencias)
    }
  }

  // Tabs tablas A/B
  document.querySelectorAll('[data-table-tab]').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('[data-table-tab]').forEach(b => b.classList.remove('active'))
      btn.classList.add('active')
      const mode = btn.getAttribute('data-table-tab')
      const pA = document.getElementById('panel-tabla-a')
      const pB = document.getElementById('panel-tabla-b')
      const cont = document.getElementById('contenedor-tablas-horarios')
      pA.classList.toggle('hidden', mode === 'B')
      pB.classList.toggle('hidden', mode === 'A')
      cont.style.gridTemplateColumns = mode === 'ambas' ? '' : '1fr'
    })
  })

  // Regenerar horarios en R
  document.getElementById('kmga-form').addEventListener('submit', async e => {
    e.preventDefault()
    const btn = document.getElementById('btn-regenerar')
    const fb = document.getElementById('kmga-feedback')
    const semillaA = Number(document.getElementById('input-semilla-a').value)
    const semillaB = Number(document.getElementById('input-semilla-b').value)

    btn.disabled = true
    btn.textContent = 'Ejecutando motor R...'
    mostrarFeedback(fb, 'Ejecutando KM-GA (Instancia A) y GA Base (Instancia B) en R y actualizando FAISS desde CSV/JSON...', 'ok')

    try {
      const res = await fetch('/api/ejecutar_kmga', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ semilla_a: semillaA, semilla_b: semillaB })
      })
      const json = await res.json()
      if (!res.ok || !json.ok) {
        throw new Error(json.error || 'Error ejecutando motor en R.')
      }

      const geminiActual = estadoActual ? estadoActual.gemini : null
      renderEstadoCompleto({ ...json, gemini: geminiActual })

      const ctrl = json.resumen.control_semillas
      const notaSemilla = ctrl.semilla_solicitada_B !== ctrl.semilla_final_B
        ? ` (Control automático ajustó Semilla B de ${ctrl.semilla_solicitada_B} a ${ctrl.semilla_final_B})`
        : ''
      mostrarFeedback(
        fb,
        `Horarios regenerados y validados. Semilla A=${ctrl.semilla_A}, Semilla B=${ctrl.semilla_final_B}${notaSemilla}. Índice FAISS actualizado desde datos/*.csv y datos/horarios_resumen.json.`,
        'ok'
      )
    } catch (err) {
      mostrarFeedback(fb, err.message, 'err')
    } finally {
      btn.disabled = false
      btn.textContent = 'Regenerar Horarios (R)'
    }
  })

  // Chat RAG-LLM
  const chatBox = document.getElementById('chat-messages')
  const chatInput = document.getElementById('chat-input')

  function agregarMensajeChat (texto, tipo, fuentes = []) {
    const div = document.createElement('div')
    div.className = `msg ${tipo === 'user' ? 'msg-user' : 'msg-bot'}`
    const body = document.createElement('div')
    body.className = 'msg-body'
    body.innerHTML = tipo === 'user' ? escaparHtml(texto) : formatearRespuesta(texto)
    div.appendChild(body)

    if (tipo === 'bot' && Array.isArray(fuentes) && fuentes.length) {
      const srcDiv = document.createElement('div')
      srcDiv.className = 'msg-sources'
      srcDiv.innerHTML = fuentes
        .map(f => `<span class="msg-source-tag">Fuente: ${escaparHtml(f)}</span>`)
        .join('')
      div.appendChild(srcDiv)
    }

    chatBox.appendChild(div)
    chatBox.scrollTop = chatBox.scrollHeight
    return div
  }

  async function enviarPreguntaRag (pregunta) {
    const btn = document.getElementById('btn-enviar-chat')
    agregarMensajeChat(pregunta, 'user')
    const typing = agregarMensajeChat('Consultando FAISS (CSV/JSON) y Gemini...', 'bot')
    btn.disabled = true

    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pregunta })
      })
      const json = await res.json()
      typing.remove()
      agregarMensajeChat(json.respuesta || json.error || 'Sin respuesta.', 'bot', json.fuentes || [])
    } catch (err) {
      typing.remove()
      agregarMensajeChat(`Error de conexión: ${err.message}`, 'bot')
    } finally {
      btn.disabled = false
    }
  }

  document.getElementById('chat-form').addEventListener('submit', async e => {
    e.preventDefault()
    const pregunta = chatInput.value.trim()
    if (!pregunta) return
    chatInput.value = ''
    await enviarPreguntaRag(pregunta)
  })

  document.querySelectorAll('.chip-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const prompt = btn.getAttribute('data-prompt')
      if (prompt) {
        enviarPreguntaRag(prompt)
      }
    })
  })

  // Guardar preferencia
  document.getElementById('pref-form').addEventListener('submit', async e => {
    e.preventDefault()
    const seleccionada = document.querySelector('input[name="eleccion"]:checked')
    const fb = document.getElementById('pref-feedback')
    if (!seleccionada) {
      mostrarFeedback(fb, 'Selecciona Alternativa A, Alternativa B o Indiferencia.', 'err')
      return
    }

    const btn = document.getElementById('btn-guardar-pref')
    const observacion = document.getElementById('pref-observacion').value.trim()
    btn.disabled = true

    try {
      const res = await fetch('/api/preferencias', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ eleccion: seleccionada.value, observacion })
      })
      const json = await res.json()
      if (!res.ok || !json.ok) {
        throw new Error(json.error || 'No se pudo guardar la preferencia.')
      }
      renderPreferencias(json.preferencias)
      document.getElementById('pref-observacion').value = ''
      mostrarFeedback(
        fb,
        `Preferencia "${json.registro.eleccion}" guardada en preferencias_usuario.csv (${json.registro.fecha_hora}).`,
        'ok'
      )
    } catch (err) {
      mostrarFeedback(fb, err.message, 'err')
    } finally {
      btn.disabled = false
    }
  })

  cargarInicial()
})
