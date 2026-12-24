// Ciberseguridad: categorias por lenguaje/recurso, palabras clave editables,
// programacion flexible (dia/hora o intervalo) + corrida manual, NVD + CISA
// KEV y Excel acumulativo de gestion.
import { del, get, post, put, sesion } from "../api.js";
import { estado } from "../estado.js";
import { seguirTarea } from "../tarea.js";
import { alerta, badge, cabecera, campo, cargando, errorCaja, h, icono, num, poner, tabla, toast } from "../ui.js";

function nivelBadge(nivel) {
  return badge(nivel || "—", nivel === "EN PELIGRO" ? "peligro" : nivel === "REVISAR" ? "warn" : "ok");
}

async function descargarExcel() {
  const s = sesion.get();
  const r = await fetch("/api/ciber/descargar", { headers: s?.token ? { Authorization: `Bearer ${s.token}` } : {} });
  if (!r.ok) { toast("Todavía no hay Excel de ciberseguridad.", "error"); return; }
  const blob = await r.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "Gestion_Vulnerabilidades_Boletines_Externos.xlsx";
  a.click();
  URL.revokeObjectURL(a.href);
}

function pintarResumen(zona, resultado) {
  if (!resultado) {
    zona.replaceChildren(alerta("Todavía no hay ninguna ejecución. Ejecuta la primera con el botón de abajo.", "info"));
    return;
  }
  const a = resultado.analisis || {};
  const correo = resultado.correo;
  const fechaScraping = resultado.fecha_scraping || a.fecha_scraping || resultado.generado_en || "—";
  const desde = (resultado.desde || a.desde || resultado.inicio || "").replace("T", " ");
  const hasta = (resultado.hasta || a.hasta || resultado.fin || "").replace("T", " ");
  zona.replaceChildren(h("div", { class: "pila" },
    h("div", { class: "card pila-sm" },
      h("div", { class: "card-cab" },
        h("h2", {}, `Ventana ${resultado.inicio} a ${resultado.fin}`),
        a.en_peligro ? badge(`EN PELIGRO posible · ${a.en_peligro}`, "peligro")
          : a.nuevos ? badge(`${a.nuevos} nueva(s) por revisar`, "warn") : badge("Sin novedades", "ok")),
      h("p", {}, a.resumen_ejecutivo || "Sin resumen."),
      h("p", { class: "pequeño" },
        `🕒 Scraping hecho el: ${fechaScraping.replace("T", " ")} (Colombia) · Franja consultada: ${desde} a ${hasta}`),
      h("p", { class: "muted pequeño" },
        `${num(a.nuevos || 0)} coincidencia(s) · ${num(a.agregados_excel || 0)} fila(s) nuevas en el Registro · ` +
        `${num(a.boletines || 0)} boletín(es) · Fuentes: ${a.fuente || "—"}`),
      correo ? h("p", { class: "pequeño" }, !correo.enviado
        ? `✉ El correo NO salió (${correo.destino || "sin destino"}): ${correo.motivo}`
        : `✉ Correo enviado (${correo.transporte}) a ${correo.destino}.`) : null,
      h("button", { class: "btn", onclick: descargarExcel }, icono("mail"), "Descargar Excel de gestión")),
    h("div", { class: "card pila-sm" }, h("h2", {}, "Por recurso vigilado"),
      tabla([
        { titulo: "Recurso", valor: (p) => p.nombre },
        { titulo: "Categoría", valor: (p) => p.categoria },
        { titulo: "Peligro", valor: (p) => nivelBadge(p.nivel) },
        { titulo: "Nuevos", valor: (p) => p.nuevos },
        { titulo: "Críticas", valor: (p) => p.criticas },
        { titulo: "En KEV", valor: (p) => p.kev },
        { titulo: "Detalle", valor: (p) => p.detalle || "—" },
      ], a.por_recurso || [], { vacioTexto: "Sin análisis por recurso." })),
    (a.hallazgos || []).length ? h("div", { class: "card pila-sm" },
      h("h2", {}, "Hallazgos de esta ejecución"),
      h("p", { class: "muted pequeño" }, "Fecha de publicación = cuándo salió la vulnerabilidad en NVD/CISA · Fecha del scraping = cuándo la encontró esta ejecución."),
      tabla([
        { titulo: "CVE", valor: (x) => x.cve },
        { titulo: "Recurso", valor: (x) => x.recurso },
        { titulo: "Fecha de publicación", valor: (x) => x.fecha_publicacion || "—" },
        { titulo: "Fecha del scraping", valor: (x) => (x.fecha_scraping || "—").replace("T", " ") },
        { titulo: "Criticidad", valor: (x) => x.criticidad || "—" },
        { titulo: "En KEV", valor: (x) => (x.kev ? "Sí" : "No") },
      ], a.hallazgos, { vacioTexto: "Sin hallazgos." })) : null));
}

function chips(lista, alQuitar) {
  return h("div", { class: "chips-kw" },
    ...(lista || []).map((k) => h("span", { class: "chip-kw" },
      k,
      h("button", { type: "button", class: "chip-x", title: "Quitar", onclick: () => alQuitar(k) }, "×"))),
    !(lista || []).length ? h("span", { class: "muted pequeño" }, "Sin palabras clave aún.") : null);
}

function bloquePalabrasClave({ titulo, lista, alcance, categoriaId, codigoRecurso, alCambiar }) {
  const input = h("input", { type: "text", placeholder: "Nuevo producto / término (p. ej. Log4j)…", style: { minWidth: "220px", flex: "1" } });
  const zona = h("div", {});
  function pintar() {
    zona.replaceChildren(chips(lista, async (texto) => {
      try {
        const cat = await del("/api/ciber/palabras-clave", {
          texto, alcance, categoria_id: categoriaId || null, codigo_bono: codigoRecurso || null,
        });
        toast("Palabra clave eliminada.", "ok");
        alCambiar(cat);
      } catch (e) { toast(e.message, "error"); }
    }));
  }
  pintar();
  const add = h("button", { class: "btn btn-sm", type: "button" }, "Añadir");
  add.addEventListener("click", async () => {
    const texto = (input.value || "").trim();
    if (!texto) return;
    add.disabled = true;
    try {
      const cat = await post("/api/ciber/palabras-clave", {
        texto, alcance, categoria_id: categoriaId || null, codigo_bono: codigoRecurso || null,
      });
      input.value = "";
      toast("Palabra clave guardada: se usará en las próximas ejecuciones.", "ok");
      alCambiar(cat);
    } catch (e) { toast(e.message, "error"); }
    finally { add.disabled = false; }
  });
  input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); add.click(); } });
  return h("div", { class: "pila-sm bloque-kw" },
    h("h3", { class: "pequeño" }, titulo),
    h("p", { class: "muted pequeño" }, "Se guardan y se reutilizan en cada ejecución."),
    zona,
    h("div", { class: "fila", style: { gap: "8px", flexWrap: "wrap", alignItems: "center" } }, input, add));
}

const CORREO_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const nuevoId = () => Math.random().toString(36).slice(2, 12);

function bloqueDestinatarios(datos, alCambiar) {
  // Grupos editables: nombre del grupo, personas (nombre + correo), marcar
  // una persona, un grupo entero o varios grupos. Nada se aplica hasta «Guardar».
  let grupos = JSON.parse(JSON.stringify(datos?.grupos || []));
  let guardado = JSON.stringify(grupos);
  let editando = null; // { tipo: "grupo" | "miembro", id }
  const abiertos = new Set(); // listas de destinatarios desplegadas dentro de cada caja
  const cabecera = h("div", { class: "card-cab" });
  const resumen = h("div", { class: "dest-resumen" });
  const zona = h("div", { class: "dest-grupos" });
  const estadoGuardado = h("span", { class: "pequeño" });

  const pendientes = () => JSON.stringify(grupos) !== guardado;
  const marcados = () => {
    const vistos = new Set();
    for (const g of grupos) for (const m of g.miembros) if (m.activo) vistos.add(m.correo);
    return [...vistos];
  };
  const correoValido = (v) => CORREO_RE.test(v);
  const nombreRepetido = (nombre, exceptoId) =>
    grupos.some((g) => g.id !== exceptoId && g.nombre.toLowerCase() === nombre.toLowerCase());

  function pintarCabecera() {
    const n = marcados().length;
    const gruposMarcados = grupos.filter((g) => g.miembros.some((m) => m.activo)).length;
    poner(cabecera,
      h("h2", {}, "Correo de la ejecución"),
      n ? badge(`${n} destinatario(s) en ${gruposMarcados} grupo(s)`, "ok") : badge("Sin destinatarios", "peligro"),
      pendientes() ? badge("Cambios sin guardar", "warn") : null);
    const lista = marcados();
    poner(resumen,
      h("b", {}, "El correo saldrá a: "),
      lista.length ? lista.join("; ") : "nadie. Marca al menos una persona o el correo NO saldrá.");
    resumen.classList.toggle("dest-resumen-vacio", !lista.length);
    estadoGuardado.textContent = pendientes() ? "Tienes cambios sin guardar." : "Todo guardado.";
    estadoGuardado.className = `pequeño ${pendientes() ? "dest-pendiente" : "muted"}`;
  }

  function filaMiembro(g, m) {
    if (editando?.tipo === "miembro" && editando.id === m.id) {
      const nombre = h("input", { type: "text", value: m.nombre, placeholder: "Nombre", "aria-label": "Nombre" });
      const correo = h("input", { type: "email", value: m.correo, placeholder: "correo@empresa.com", "aria-label": "Correo" });
      const aceptar = () => {
        const c = correo.value.trim().toLowerCase();
        if (!correoValido(c)) { toast("Escribe un correo válido.", "error"); return; }
        if (g.miembros.some((x) => x.id !== m.id && x.correo === c)) { toast("Ese correo ya está en este grupo.", "error"); return; }
        m.nombre = nombre.value.trim(); m.correo = c; editando = null; abiertos.add(g.id); pintar();
      };
      correo.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); aceptar(); } });
      nombre.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); aceptar(); } });
      return h("div", { class: "dest-miembro dest-editando" },
        h("span", {}), nombre, correo,
        h("div", { class: "dest-acciones" },
          h("button", { class: "btn btn-sm btn-primario", type: "button", onclick: aceptar }, "Listo"),
          h("button", { class: "btn btn-sm", type: "button", onclick: () => { editando = null; pintar(); } }, "Cancelar")));
    }
    const check = h("input", { type: "checkbox", checked: m.activo, "aria-label": `Enviar a ${m.nombre || m.correo}` });
    check.addEventListener("change", () => { m.activo = check.checked; abiertos.add(g.id); pintar(); });
    return h("div", { class: `dest-miembro${m.activo ? " dest-activo" : ""}` },
      check,
      h("span", { class: "dest-nombre" }, m.nombre || h("span", { class: "muted" }, "Sin nombre")),
      h("span", { class: "dest-correo" }, m.correo),
      h("div", { class: "dest-acciones" },
        h("button", { class: "btn btn-sm", type: "button", onclick: () => { editando = { tipo: "miembro", id: m.id }; abiertos.add(g.id); pintar(); } }, "Editar"),
        h("button", { class: "btn btn-sm btn-peligro-suave", type: "button", onclick: () => {
          g.miembros = g.miembros.filter((x) => x.id !== m.id); abiertos.add(g.id); pintar();
        } }, "Quitar")));
  }

  function tarjetaGrupo(g) {
    const activos = g.miembros.filter((m) => m.activo).length;
    const todos = h("input", { type: "checkbox", checked: g.miembros.length > 0 && activos === g.miembros.length,
      disabled: !g.miembros.length, "aria-label": `Marcar todo ${g.nombre}` });
    todos.indeterminate = activos > 0 && activos < g.miembros.length;
    todos.addEventListener("change", () => { g.miembros.forEach((m) => { m.activo = todos.checked; }); pintar(); });

    let titulo;
    if (editando?.tipo === "grupo" && editando.id === g.id) {
      const nombre = h("input", { type: "text", value: g.nombre, "aria-label": "Nombre del grupo", style: { maxWidth: "260px" } });
      const aceptar = () => {
        const v = nombre.value.trim().replace(/\s+/g, " ");
        if (!v) { toast("El grupo necesita un nombre.", "error"); return; }
        if (nombreRepetido(v, g.id)) { toast("Ya existe un grupo con ese nombre.", "error"); return; }
        g.nombre = v; editando = null; pintar();
      };
      nombre.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); aceptar(); } });
      titulo = h("div", { class: "fila", style: { gap: "6px", flex: "1" } }, nombre,
        h("button", { class: "btn btn-sm btn-primario", type: "button", onclick: aceptar }, "Listo"),
        h("button", { class: "btn btn-sm", type: "button", onclick: () => { editando = null; pintar(); } }, "Cancelar"));
      setTimeout(() => nombre.focus(), 0);
    } else {
      titulo = h("label", { class: "dest-grupo-titulo" }, todos, h("b", {}, g.nombre),
        h("span", { class: "muted pequeño" }, g.miembros.length ? `${activos} de ${g.miembros.length} marcado(s)` : "Sin personas"));
    }

    const nombreNuevo = h("input", { type: "text", placeholder: "Nombre", "aria-label": `Nombre de la persona en ${g.nombre}` });
    const correoNuevo = h("input", { type: "email", placeholder: "correo@empresa.com", "aria-label": `Correo de la persona en ${g.nombre}` });
    const agregar = () => {
      const c = correoNuevo.value.trim().toLowerCase();
      if (!correoValido(c)) { toast("Escribe un correo válido.", "error"); return; }
      if (g.miembros.some((m) => m.correo === c)) { toast("Ese correo ya está en este grupo.", "error"); return; }
      g.miembros.push({ id: nuevoId(), nombre: nombreNuevo.value.trim(), correo: c, activo: true });
      abiertos.add(g.id);
      pintar();
    };
    for (const campo of [nombreNuevo, correoNuevo]) {
      campo.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); agregar(); } });
    }

    const abierto = abiertos.has(g.id);
    const alternar = h("button", {
      class: "dest-desplegar", type: "button",
      "aria-expanded": abierto ? "true" : "false",
      onclick: () => { abierto ? abiertos.delete(g.id) : abiertos.add(g.id); pintar(); },
    }, h("span", { "aria-hidden": "true" }, abierto ? "▾" : "▸"),
      abierto ? "Ocultar destinatarios" : `Ver destinatarios (${g.miembros.length})`);

    return h("div", { class: `dest-grupo${activos ? " dest-grupo-activo" : ""}` },
      h("div", { class: "dest-grupo-cab" }, titulo,
        editando?.tipo === "grupo" && editando.id === g.id ? null : h("div", { class: "dest-acciones" },
          h("button", { class: "btn btn-sm", type: "button", onclick: () => { editando = { tipo: "grupo", id: g.id }; pintar(); } }, "Renombrar"),
          h("button", { class: "btn btn-sm btn-peligro-suave", type: "button", onclick: () => {
            if (g.miembros.length && !confirm(`¿Quitar el grupo «${g.nombre}» con sus ${g.miembros.length} persona(s)?`)) return;
            grupos = grupos.filter((x) => x.id !== g.id); abiertos.delete(g.id); pintar();
          } }, "Quitar grupo"))),
      g.miembros.length
        ? alternar
        : h("p", { class: "muted pequeño dest-vacio" }, "Todavía no hay personas en este grupo."),
      abierto && g.miembros.length
        ? h("div", { class: "dest-miembros" }, g.miembros.map((m) => filaMiembro(g, m)))
        : null,
      h("div", { class: "dest-agregar" }, nombreNuevo, correoNuevo,
        h("button", { class: "btn btn-sm", type: "button", onclick: agregar }, "Añadir persona")));
  }

  function pintar() {
    pintarCabecera();
    poner(zona, ...(grupos.length ? grupos.map(tarjetaGrupo)
      : [h("p", { class: "muted pequeño" }, "No hay grupos. Crea uno abajo para añadir destinatarios.")]));
  }

  const nombreGrupo = h("input", { type: "text", placeholder: "Nombre del nuevo grupo", "aria-label": "Nombre del nuevo grupo", style: { maxWidth: "280px" } });
  const crearGrupo = () => {
    const v = nombreGrupo.value.trim().replace(/\s+/g, " ");
    if (!v) { toast("Escribe el nombre del grupo.", "error"); return; }
    if (nombreRepetido(v)) { toast("Ya existe un grupo con ese nombre.", "error"); return; }
    const id = nuevoId();
    grupos.push({ id, nombre: v, miembros: [] });
    abiertos.add(id);
    nombreGrupo.value = "";
    pintar();
  };
  nombreGrupo.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); crearGrupo(); } });

  const guardar = h("button", { class: "btn btn-primario", type: "button" }, "Guardar destinatarios");
  guardar.addEventListener("click", async () => {
    if (editando) { toast("Termina la edición pendiente con «Listo» antes de guardar.", "error"); return; }
    guardar.disabled = true;
    try {
      const r = await put("/api/ciber/destinatarios", { grupos });
      grupos = JSON.parse(JSON.stringify(r.grupos || []));
      guardado = JSON.stringify(grupos);
      pintar();
      const lista = marcados();
      toast(lista.length ? `Correo saldrá a ${lista.length} destinatario(s).` : "Guardado, pero sin personas marcadas el correo NO saldrá.", lista.length ? "ok" : "error");
      if (alCambiar) alCambiar(r);
    } catch (e) { toast(e.message, "error"); }
    finally { guardar.disabled = false; }
  });

  pintar();
  return h("div", { class: "card pila" },
    cabecera,
    h("p", { class: "muted pequeño" },
      "Organiza a quién le llega el correo con el Excel por grupos. Marca un grupo entero con su casilla, o despliega la lista para elegir, editar o quitar a una persona. " +
      "Puedes renombrar grupos y añadir destinatarios en cada caja. " +
      "Lo guardado se reutiliza en cada ejecución; si una persona está en varios grupos, recibe un solo correo."),
    resumen,
    zona,
    h("div", { class: "dest-nuevo-grupo" }, nombreGrupo,
      h("button", { class: "btn btn-sm", type: "button", onclick: crearGrupo }, "Añadir grupo")),
    h("div", { class: "fila", style: { gap: "12px", alignItems: "center" } }, guardar, estadoGuardado));
}

function bloqueAgenda(agenda, destino) {
  // Programación flexible (como en Bonos, con más opciones): diario con
  // una/varias horas, semanal por día(s)+hora, o cada X horas. Sin
  // horario por defecto: queda apagada hasta que el usuario la configure.
  // La corrida manual («Ejecutar ahora») siempre está disponible abajo.
  const DIAS = agenda.dias_nombres || ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"];
  const activo = h("input", { type: "checkbox", checked: !!agenda.activo });
  const modo = h("select", {},
    h("option", { value: "diario", selected: agenda.modo === "diario" }, "Diario — a una o varias horas"),
    h("option", { value: "semanal", selected: agenda.modo === "semanal" }, "Semanal — día(s) y hora"),
    h("option", { value: "intervalo", selected: agenda.modo === "intervalo" }, "Intervalo — cada X horas"));
  const horas = h("input", { type: "text", value: (agenda.horas || []).join(", "), placeholder: "07:00, 19:00", style: { minWidth: "180px" } });
  const horaSem = h("input", { type: "time", value: agenda.hora_semanal || "08:00" });
  const cada = h("input", { type: "number", value: String(agenda.cada_horas || 12), min: "1", max: "720", style: { width: "90px" } });
  const ventana = h("input", { type: "number", value: String(agenda.horas_ventana || 24), min: "1", max: "720", style: { width: "90px" } });
  const checksDias = DIAS.map((nombre, i) => {
    const c = h("input", { type: "checkbox", checked: (agenda.dias || []).includes(i) });
    c.dataset.dia = String(i);
    return h("label", { class: "fila pequeño", style: { gap: "4px" } }, c, nombre);
  });
  const zonaDiario = h("div", { class: "fila", style: { gap: "16px", flexWrap: "wrap", alignItems: "end" } },
    campo("Horas del día (Colombia, separadas por coma)", horas));
  const zonaSemanal = h("div", { class: "pila-sm" },
    h("div", { class: "fila", style: { gap: "10px", flexWrap: "wrap" } }, ...checksDias),
    campo("Hora (Colombia)", horaSem));
  const zonaIntervalo = h("div", { class: "fila", style: { gap: "16px", flexWrap: "wrap", alignItems: "end" } },
    campo("Cada cuántas horas", cada));
  function pintarModo() {
    zonaDiario.style.display = modo.value === "diario" ? "" : "none";
    zonaSemanal.style.display = modo.value === "semanal" ? "" : "none";
    zonaIntervalo.style.display = modo.value === "intervalo" ? "" : "none";
  }
  modo.addEventListener("change", pintarModo);
  pintarModo();
  const estadoTxt = h("p", { class: "muted pequeño" },
    `${agenda.descripcion || "Agenda apagada."}${agenda.activo && agenda.proxima ? ` Próxima: ${agenda.proxima.replace("T", " ")}.` : ""}`);
  const guardar = h("button", { class: "btn btn-primario", type: "button" }, "Guardar programación");
  guardar.addEventListener("click", async () => {
    const listaHoras = (horas.value || "").split(",").map((x) => x.trim()).filter(Boolean);
    const listaDias = checksDias.map((l) => l.querySelector("input")).filter((c) => c.checked).map((c) => Number(c.dataset.dia));
    if (activo.checked && modo.value === "diario" && !listaHoras.length) { toast("Escribe al menos una hora (HH:MM).", "error"); return; }
    if (activo.checked && modo.value === "semanal" && !listaDias.length) { toast("Elige al menos un día de la semana.", "error"); return; }
    guardar.disabled = true;
    try {
      const a = await put("/api/ciber/agenda", {
        activo: activo.checked, modo: modo.value, horas: listaHoras, dias: listaDias,
        hora_semanal: horaSem.value || "08:00", cada_horas: Number(cada.value) || 12,
        horas_ventana: Number(ventana.value) || 24, enviar_correo: true, categoria_id: "",
      });
      toast(a.activo ? `Programación guardada: ${a.descripcion}` : "Agenda apagada: solo ejecución manual.", "ok");
      estadoTxt.textContent = `${a.descripcion}${a.activo && a.proxima ? ` Próxima: ${a.proxima.replace("T", " ")}.` : ""}`;
    } catch (e) { toast(e.message, "error"); }
    finally { guardar.disabled = false; }
  });
  return h("div", { class: "card pila" },
    h("div", { class: "card-cab" }, h("h2", {}, "Programación de ejecuciones"),
      agenda.activo ? badge("Activa", "ok") : badge("Apagada — solo manual", "info")),
    h("p", { class: "muted pequeño" },
      "Tú decides cuándo corre: a una hora, en días puntuales o cada cierto intervalo. " +
      "Sin programación también puedes correr a mano con «Ejecutar ahora» (abajo, en Ejecutar vigilancia). " +
      `Fuentes: NVD (NIST) + CVE.org + CISA KEV + boletines CISA. Correo activo: ${destino || "(ninguno — agrégalo abajo en «Correo de la ejecución»)"}. ` +
      "Al terminar, el aviso va al correo (con el Excel) y al grupo de Teams de Ciberseguridad."),
    h("label", { class: "fila pequeño", style: { gap: "6px" } }, activo, "Activar ejecuciones automáticas"),
    campo("Tipo de programación", modo),
    zonaDiario, zonaSemanal, zonaIntervalo,
    h("div", { class: "fila", style: { gap: "16px", flexWrap: "wrap", alignItems: "end" } },
      campo("Ventana por ejecución (horas hacia atrás)", ventana)),
    guardar, estadoTxt);
}

function formularioRecurso(catId, recurso, alGuardar, alCancelar) {
  const esNuevo = !recurso;
  const codigo = h("input", { value: recurso?.codigo || "", disabled: !esNuevo, placeholder: "PHP" });
  const nombre = h("input", { value: recurso?.nombre || "", placeholder: "Nombre del recurso" });
  const terminos = h("input", { value: (recurso?.terminos || []).join(", "), placeholder: "términos NVD separados por coma" });
  const responsable = h("input", { value: recurso?.responsable || "Seguridad TI" });
  const critico = h("input", { type: "checkbox", checked: recurso?.critico ?? true });
  const notas = h("input", { value: recurso?.notas || "", placeholder: "Notas: dónde está en la compañía" });
  const kw = h("input", { value: (recurso?.palabras_clave || []).join(", "), placeholder: "palabras clave del recurso" });
  const guardar = h("button", { class: "btn btn-primario", type: "button" }, esNuevo ? "Crear recurso" : "Guardar recurso");
  guardar.addEventListener("click", async () => {
    const split = (s) => (s || "").split(",").map((x) => x.trim()).filter(Boolean);
    guardar.disabled = true;
    try {
      const cat = await post(`/api/ciber/categorias/${catId}/recursos`, {
        codigo: (codigo.value || "").trim().toUpperCase(),
        nombre: (nombre.value || "").trim(),
        terminos: split(terminos.value),
        responsable: responsable.value.trim() || "Seguridad TI",
        critico: critico.checked,
        notas: notas.value.trim(),
        palabras_clave: split(kw.value),
      });
      toast(esNuevo ? "Recurso creado." : "Recurso actualizado.", "ok");
      alGuardar(cat);
    } catch (e) { toast(e.message, "error"); }
    finally { guardar.disabled = false; }
  });
  return h("div", { class: "card pila-sm form-bono" },
    h("h3", {}, esNuevo ? "Nuevo recurso a vigilar" : `Editar ${recurso.codigo}`),
    h("div", { class: "grille-form" },
      campo("Código", codigo), campo("Nombre", nombre),
      campo("Términos de búsqueda (coma)", terminos), campo("Responsable", responsable),
      campo("Notas", notas), campo("Palabras clave (coma)", kw)),
    h("label", { class: "fila pequeño", style: { gap: "6px" } }, critico, "Activo crítico"),
    h("div", { class: "fila", style: { gap: "8px" } },
      guardar, h("button", { class: "btn", type: "button", onclick: alCancelar }, "Cancelar")));
}

function publicarCatalogo(cat) {
  estado.ciberCatalogo = cat;
  window.dispatchEvent(new CustomEvent("ciber-catalogo", { detail: cat }));
}

function usoFuente(f) {
  return f.consulta === "catalogo" ? "Referencia" : "Se consulta";
}

function bloqueFuentes(inicial, alCambiar) {
  let fuentes = inicial || [];
  let editando = null;
  const zona = h("div", { class: "card pila" });
  const nombre = h("input", { placeholder: "Nombre (p. ej. CVE.org)", style: { minWidth: "180px", flex: "1" } });
  const url = h("input", { placeholder: "https://…", style: { minWidth: "240px", flex: "1" } });
  const que = h("input", { placeholder: "Qué trae", style: { minWidth: "200px", flex: "1" } });
  const consulta = h("input", { placeholder: "Enlace que se descarga (opcional)", style: { minWidth: "240px", flex: "1" } });

  function pintar() {
    const activas = fuentes.filter((f) => f.activa !== false).length;
    const filas = fuentes.map((f) => {
      if (editando === f.id) {
        const n = h("input", { value: f.nombre, "aria-label": "Nombre de la página" });
        const u = h("input", { value: f.url, "aria-label": "Página" });
        const q = h("input", { value: f.que || "", "aria-label": "Qué trae" });
        const c = h("input", { value: f.url_consulta || f.url, "aria-label": "Enlace que se consulta" });
        return {
          ...f,
          _activa: "—",
          _nombre: n,
          _que: q,
          _url: h("div", { class: "pila-sm" }, u, c),
          _uso: usoFuente(f),
          _acc: h("div", { class: "fila", style: { gap: "4px" } },
            h("button", { class: "btn btn-sm btn-primario", type: "button", onclick: async () => {
              try {
                const vista = await put(`/api/ciber/fuentes/${f.id}`, {
                  nombre: n.value.trim(), url: u.value.trim(), que: q.value.trim(),
                  url_consulta: c.value.trim(), tipo: f.tipo || "Otra",
                });
                fuentes = vista.fuentes || [];
                editando = null;
                toast("Página actualizada. Se usará en las próximas ejecuciones.", "ok");
                pintar();
                alCambiar?.(fuentes);
              } catch (e) { toast(e.message, "error"); }
            } }, "Guardar"),
            h("button", { class: "btn btn-sm", type: "button", onclick: () => { editando = null; pintar(); } }, "Cancelar")),
        };
      }
      return {
        ...f,
        _activa: h("input", {
          type: "checkbox", checked: f.activa !== false,
          onchange: async (ev) => {
            try {
              const vista = await put(`/api/ciber/fuentes/${f.id}/activa`, { activa: ev.target.checked });
              fuentes = vista.fuentes || [];
              pintar();
              alCambiar?.(fuentes);
            } catch (e) { toast(e.message, "error"); ev.target.checked = !ev.target.checked; }
          },
        }),
        _nombre: f.nombre,
        _que: f.que || "—",
        _url: h("div", { class: "pila-sm" },
          h("a", { href: f.url, target: "_blank", rel: "noopener" }, f.url),
          f.url_consulta && f.url_consulta !== f.url
            ? h("span", { class: "muted pequeño" }, `Consulta: ${f.url_consulta}`) : null),
        _uso: usoFuente(f),
        _acc: h("div", { class: "fila", style: { gap: "4px" } },
          h("button", { class: "btn btn-sm", type: "button", onclick: () => { editando = f.id; pintar(); } }, "Editar"),
          h("button", { class: "btn btn-sm btn-peligro", type: "button", onclick: async () => {
            if (!confirm(`¿Quitar la página «${f.nombre}»?`)) return;
            try {
              const vista = await del(`/api/ciber/fuentes/${f.id}`);
              fuentes = vista.fuentes || [];
              toast("Página eliminada.", "ok");
              pintar();
              alCambiar?.(fuentes);
            } catch (e) { toast(e.message, "error"); }
          } }, "Eliminar")),
      };
    });
    poner(zona,
      h("div", { class: "card-cab" }, h("h2", {}, "Páginas del scraping"),
        badge(`${activas}/${fuentes.length} activa(s)`, "info")),
      h("p", { class: "muted pequeño" },
        "Estas son las páginas del scraping de ciberseguridad, incluida CVE.org. " +
        "Puedes editar el nombre y el enlace, apagar una página o añadir otra. El cambio queda guardado para las próximas ejecuciones."),
      tabla([
        { titulo: "Activa", valor: (f) => f._activa },
        { titulo: "Fuente", valor: (f) => f._nombre },
        { titulo: "Qué trae", valor: (f) => f._que },
        { titulo: "Página", valor: (f) => f._url },
        { titulo: "Uso", valor: (f) => f._uso },
        { titulo: "", valor: (f) => f._acc },
      ], filas, { vacioTexto: "Sin páginas. Añade la primera abajo." }),
      h("div", { class: "fila", style: { gap: "8px", flexWrap: "wrap", alignItems: "end" } },
        campo("Nombre", nombre), campo("Página", url), campo("Qué trae", que), campo("Enlace de consulta", consulta),
        h("button", { class: "btn btn-sm", type: "button", onclick: async () => {
          if (!nombre.value.trim() || !url.value.trim()) { toast("Escribe nombre y URL de la página.", "error"); return; }
          try {
            const vista = await post("/api/ciber/fuentes", {
              nombre: nombre.value.trim(), url: url.value.trim(), que: que.value.trim(),
              url_consulta: consulta.value.trim(), tipo: "Otra",
            });
            fuentes = vista.fuentes || [];
            nombre.value = url.value = que.value = consulta.value = "";
            toast("Página guardada: se consultará en las próximas ejecuciones.", "ok");
            pintar();
            alCambiar?.(fuentes);
          } catch (e) { toast(e.message, "error"); }
        } }, "+ Añadir página")));
  }
  pintar();
  return zona;
}

export async function render(cont) {
  const zonaAgenda = h("div", {});
  const zonaDest = h("div", {});
  const zonaFuentes = h("div", {});
  const zonaPanel = h("div", {}, cargando());
  const zonaTarea = h("div", {});
  const zonaResumen = h("div", {});
  let catalogo = estado.ciberCatalogo;
  let infoEstado = null;

  cont.append(
    cabecera("Ciberseguridad", "Elige la categoría en el menú de la izquierda (lenguajes, sistemas, plataformas…). Aquí vigilas vulnerabilidades: programa día/hora o intervalo, o corre a mano cuando quieras."),
    zonaAgenda, zonaDest, zonaFuentes, zonaPanel, zonaTarea, zonaResumen);

  function catActiva() {
    const id = estado.ciberCatId || "lenguajes";
    return (catalogo?.categorias || []).find((c) => c.id === id) || (catalogo?.categorias || [])[0] || null;
  }

  function pintarPanel() {
    const cat = catActiva();
    if (!cat) {
      zonaPanel.replaceChildren(alerta("Crea una categoría con «+ Nueva categoría» en el menú de la izquierda.", "info"));
      return;
    }
    const zonaForm = h("div", {});
    const horasVentana = h("input", { type: "number", value: "24", min: "1", max: "720", style: { width: "90px" } });
    const fmtLocal = (dt) => {
      const p = (n) => String(n).padStart(2, "0");
      return `${dt.getFullYear()}-${p(dt.getMonth() + 1)}-${p(dt.getDate())}T${p(dt.getHours())}:${p(dt.getMinutes())}`;
    };
    const ahoraLocal = new Date();
    const desdeInput = h("input", { type: "datetime-local", value: fmtLocal(new Date(ahoraLocal.getTime() - 24 * 3600 * 1000)) });
    const hastaInput = h("input", { type: "datetime-local", value: fmtLocal(ahoraLocal) });
    const modoFranja = h("select", {},
      h("option", { value: "horas", selected: true }, "Últimas X horas"),
      h("option", { value: "rango", selected: false }, "Franja fecha-hora (desde – hasta)"));
    const zonaHoras = h("div", {}, campo("Ventana (horas hacia atrás)", horasVentana));
    const zonaRango = h("div", { class: "fila", style: { gap: "16px", flexWrap: "wrap", alignItems: "end" } },
      campo("Desde", desdeInput), campo("Hasta", hastaInput));
    zonaRango.style.display = "none";
    modoFranja.addEventListener("change", () => {
      zonaHoras.style.display = modoFranja.value === "horas" ? "" : "none";
      zonaRango.style.display = modoFranja.value === "rango" ? "" : "none";
    });
    const alcance = h("select", {},
      h("option", { value: "categoria", selected: true }, "Solo esta categoría"),
      h("option", { value: "todas" }, "Todas las categorías"));
    const boton = h("button", { class: "btn btn-primario" }, icono("refresh"), "Ejecutar ahora");
    boton.addEventListener("click", async () => {
      let fecha_desde = null, fecha_hasta = null;
      if (modoFranja.value === "rango") {
        fecha_desde = desdeInput.value || null;
        fecha_hasta = hastaInput.value || null;
        if (!fecha_desde || !fecha_hasta) { toast("Elige fecha/hora desde y hasta.", "error"); return; }
        if (fecha_hasta <= fecha_desde) { toast("«Hasta» debe ser posterior a «desde».", "error"); return; }
        if ((new Date(fecha_hasta) - new Date(fecha_desde)) > 120 * 24 * 3600 * 1000) {
          toast("Franja demasiado amplia: NVD permite máximo 120 días por consulta.", "error"); return;
        }
      }
      boton.disabled = true;
      try {
        const r = await post("/api/ciber/ejecutar", {
          horas_ventana: Number(horasVentana.value) || 24,
          fecha_desde, fecha_hasta,
          categoria_id: alcance.value === "todas" ? null : cat.id,
          enviar_correo: true,
        });
        zonaTarea.replaceChildren(seguirTarea(r.tarea, {
          titulo: `Ciberseguridad · ${cat.nombre}`,
          alTerminar: (resultado) => { pintarResumen(zonaResumen, resultado); boton.disabled = false; },
        }));
      } catch (e) {
        zonaTarea.replaceChildren(errorCaja(e));
        boton.disabled = false;
      }
    });

    const addRecurso = h("button", { class: "btn btn-sm", type: "button" }, "+ Añadir recurso");
    addRecurso.addEventListener("click", () => {
      zonaForm.replaceChildren(formularioRecurso(cat.id, null, (c) => {
        zonaForm.replaceChildren();
        publicarCatalogo(c);
        catalogo = c;
        pintarPanel();
      }, () => zonaForm.replaceChildren()));
    });

    zonaPanel.replaceChildren(h("div", { class: "pila" },
      h("div", { class: "card pila-sm" },
        h("div", { class: "card-cab" },
          h("h2", {}, cat.nombre),
          badge(`${(cat.recursos || []).length} recurso(s)`, "info")),
        cat.descripcion ? h("p", { class: "muted pequeño" }, cat.descripcion) : null,
        tabla([
          { titulo: "Código", valor: (b) => b.codigo },
          { titulo: "Recurso", valor: (b) => b.nombre },
          { titulo: "Términos", valor: (b) => (b.terminos || []).join(", ") || "—" },
          { titulo: "Responsable", valor: (b) => b.responsable || "—" },
          { titulo: "Crítico", valor: (b) => (b.critico ? "Sí" : "No") },
          { titulo: "Palabras clave", valor: (b) => (b.palabras_clave || []).join(", ") || "—" },
          {
            titulo: "",
            valor: (b) => h("div", { class: "fila", style: { gap: "4px" } },
              h("button", {
                class: "btn btn-sm", type: "button",
                onclick: () => zonaForm.replaceChildren(formularioRecurso(cat.id, b, (c) => {
                  zonaForm.replaceChildren();
                  publicarCatalogo(c);
                  catalogo = c;
                  pintarPanel();
                }, () => zonaForm.replaceChildren())),
              }, "Editar"),
              h("button", {
                class: "btn btn-sm btn-peligro", type: "button",
                onclick: async () => {
                  if (!confirm(`¿Dejar de vigilar ${b.codigo}?`)) return;
                  try {
                    const c = await del(`/api/ciber/categorias/${cat.id}/recursos/${b.codigo}`);
                    toast("Recurso eliminado.", "ok");
                    publicarCatalogo(c);
                    catalogo = c;
                    pintarPanel();
                  } catch (e) { toast(e.message, "error"); }
                },
              }, "Eliminar")),
          },
        ], cat.recursos || [], { vacioTexto: "Sin recursos. Usa «+ Añadir recurso»." }),
        h("div", { class: "fila", style: { gap: "8px", flexWrap: "wrap" } }, addRecurso),
        zonaForm),

      h("div", { class: "card pila" },
        h("h2", {}, "Palabras clave de búsqueda"),
        h("p", { class: "muted pequeño" },
          "Añade productos o términos nuevos (p. ej. una librería) y el monitor los cruzará contra NVD/KEV en la próxima ejecución."),
        bloquePalabrasClave({
          titulo: "Globales (todas las categorías)",
          lista: catalogo.palabras_clave_globales || [],
          alcance: "global",
          alCambiar: (c) => { publicarCatalogo(c); catalogo = c; pintarPanel(); },
        }),
        bloquePalabrasClave({
          titulo: `De «${cat.nombre}»`,
          lista: cat.palabras_clave || [],
          alcance: "categoria",
          categoriaId: cat.id,
          alCambiar: (c) => { publicarCatalogo(c); catalogo = c; pintarPanel(); },
        })),

      h("div", { class: "card pila" },
        h("div", { class: "card-cab" }, h("h2", {}, "Ejecutar vigilancia"), boton),
        h("div", { class: "fila", style: { gap: "16px", flexWrap: "wrap", alignItems: "end" } },
          campo("Franja a consultar", modoFranja),
          campo("Alcance", alcance)),
        zonaHoras, zonaRango,
        h("p", { class: "muted pequeño" },
          "Tú escoges la franja: últimas X horas o un rango fecha-hora exacto (máx. 120 días por NVD). " +
          "Al terminar se actualiza el Excel acumulativo de gestión y se envía el correo a los destinatarios activos. " +
          "«EN PELIGRO» = CVE crítica o en CISA KEV que coincide con un recurso: hay que confirmar la versión instalada, no es afectación confirmada."))));
  }

  const onCat = () => pintarPanel();
  const onCatalogo = (ev) => {
    if (ev.detail) catalogo = ev.detail;
    pintarPanel();
  };
  window.addEventListener("ciber-categoria", onCat);
  window.addEventListener("ciber-catalogo", onCatalogo);

  try {
    const [e, cat] = await Promise.all([get("/api/ciber/estado"), get("/api/ciber/catalogo")]);
    infoEstado = e;
    catalogo = cat || e.catalogo;
    publicarCatalogo(catalogo);
    zonaAgenda.replaceChildren(bloqueAgenda(e.agenda || {}, e.destino || ""));
    zonaDest.replaceChildren(bloqueDestinatarios(e.destinatarios || { lista: [], activos: [] }, null));
    zonaFuentes.replaceChildren(bloqueFuentes(e.fuentes || [], (lista) => { infoEstado.fuentes = lista; }));
    pintarPanel();
    pintarResumen(zonaResumen, e.ultimo);
  } catch (err) {
    zonaPanel.replaceChildren(errorCaja(err));
  }

  return () => {
    window.removeEventListener("ciber-categoria", onCat);
    window.removeEventListener("ciber-catalogo", onCatalogo);
  };
}
