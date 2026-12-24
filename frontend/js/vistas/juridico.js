// Scraping Jurídico: vigilancia normativa oficial (fuentes editables),
// análisis por compañía/sector (Global Seguros, CICOL, GICOL), proyectos
// para comentarios vs normas expedidas, y correo a Alta Gerencia con
// Excel acumulativo. Apartado independiente de los demás scrapings.
import { del, get, post, put, sesion } from "../api.js";
import { seguirTarea } from "../tarea.js";
import { alerta, badge, cabecera, campo, cargando, errorCaja, h, icono, num, tabla, toast } from "../ui.js";

const COMPANIAS = ["Global Seguros", "CICOL", "GICOL"];

async function descargarExcel() {
  const s = sesion.get();
  const r = await fetch("/api/juridico/descargar", { headers: s?.token ? { Authorization: `Bearer ${s.token}` } : {} });
  if (!r.ok) { toast("Todavía no hay Excel de Vigilancia Normativa.", "error"); return; }
  const blob = await r.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "Vigilancia_Normativa.xlsx";
  a.click();
  URL.revokeObjectURL(a.href);
}

function chips(lista, alQuitar) {
  return h("div", { class: "chips-kw" },
    ...(lista || []).map((k) => h("span", { class: "chip-kw" },
      k, h("button", { type: "button", class: "chip-x", title: "Quitar", onclick: () => alQuitar(k) }, "×"))),
    !(lista || []).length ? h("span", { class: "muted pequeño" }, "Sin palabras clave aún.") : null);
}

function bloquePalabrasClave({ titulo, lista, alcance, compania, alCambiar }) {
  const input = h("input", { type: "text", placeholder: "Nuevo término (p. ej. seguro de crédito)…", style: { minWidth: "220px", flex: "1" } });
  const zona = h("div", {});
  function pintar() {
    zona.replaceChildren(chips(lista, async (texto) => {
      try {
        const c = await del("/api/juridico/palabras-clave", { texto, alcance, compania: compania || null });
        toast("Palabra clave eliminada.", "ok");
        alCambiar(c);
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
      const c = await post("/api/juridico/palabras-clave", { texto, alcance, compania: compania || null });
      input.value = "";
      toast("Palabra clave guardada: se usará en las próximas ejecuciones.", "ok");
      alCambiar(c);
    } catch (e) { toast(e.message, "error"); }
    finally { add.disabled = false; }
  });
  input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); add.click(); } });
  return h("div", { class: "pila-sm bloque-kw" },
    h("h3", { class: "pequeño" }, titulo), zona,
    h("div", { class: "fila", style: { gap: "8px", flexWrap: "wrap", alignItems: "center" } }, input, add));
}

function bloqueDestinatarios(datos) {
  let lista = [...(datos?.lista || [])];
  let activos = new Set(datos?.activos || []);
  const zona = h("div", { class: "pila-sm" });
  const input = h("input", { type: "email", placeholder: "correo@empresa.com", style: { minWidth: "240px", flex: "1" } });
  function pintar() {
    zona.replaceChildren(
      ...(lista.length ? lista.map((correo) => {
        const check = h("input", { type: "checkbox", checked: activos.has(correo) });
        check.addEventListener("change", () => { check.checked ? activos.add(correo) : activos.delete(correo); });
        const quitar = h("button", { class: "btn btn-sm btn-peligro", type: "button" }, "Quitar");
        quitar.addEventListener("click", () => { lista = lista.filter((x) => x !== correo); activos.delete(correo); pintar(); });
        return h("div", { class: "fila", style: { gap: "8px", alignItems: "center" } },
          h("label", { class: "fila pequeño", style: { gap: "6px" } }, check, correo), quitar);
      }) : [h("p", { class: "muted pequeño" }, "⚠ Sin correos: agrega al menos uno y déjalo activo, o el correo a Alta Gerencia NO saldrá.")]));
  }
  pintar();
  const add = h("button", { class: "btn btn-sm", type: "button" }, "Añadir correo");
  add.addEventListener("click", () => {
    const v = (input.value || "").trim().toLowerCase();
    if (!v || !v.includes("@")) { toast("Escribe un correo válido.", "error"); return; }
    if (!lista.includes(v)) lista.push(v);
    activos.add(v);
    input.value = "";
    pintar();
  });
  const guardar = h("button", { class: "btn btn-primario", type: "button" }, "Guardar destinatarios");
  guardar.addEventListener("click", async () => {
    guardar.disabled = true;
    try {
      const r = await put("/api/juridico/destinatarios", { lista, activos: [...activos] });
      lista = [...r.lista]; activos = new Set(r.activos);
      pintar();
      toast(r.activos.length ? `El correo saldrá a: ${r.activos.join("; ")}` : "Guardado, pero sin correos activos el correo NO saldrá.", r.activos.length ? "ok" : "error");
    } catch (e) { toast(e.message, "error"); }
    finally { guardar.disabled = false; }
  });
  return h("div", { class: "card pila" },
    h("div", { class: "card-cab" }, h("h2", {}, "Correo a Alta Gerencia"),
      activos.size ? badge(`${activos.size} activo(s)`, "ok") : badge("Sin destinatarios", "peligro")),
    h("p", { class: "muted pequeño" },
      "Destinatarios SOLO de Jurídico (no se mezcla con Bonos ni Ciberseguridad). Se guarda y se reutiliza en cada ejecución."),
    zona,
    h("div", { class: "fila", style: { gap: "8px", flexWrap: "wrap", alignItems: "center" } }, input, add),
    guardar);
}

function bloqueAgenda(agenda, destino) {
  const DIAS = agenda.dias_nombres || ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"];
  const activo = h("input", { type: "checkbox", checked: !!agenda.activo });
  const modo = h("select", {},
    h("option", { value: "diario", selected: agenda.modo === "diario" }, "Diario — a una o varias horas"),
    h("option", { value: "semanal", selected: agenda.modo === "semanal" }, "Semanal — día(s) y hora"),
    h("option", { value: "intervalo", selected: agenda.modo === "intervalo" }, "Intervalo — cada X horas"));
  const horas = h("input", { type: "text", value: (agenda.horas || []).join(", "), placeholder: "08:00", style: { minWidth: "180px" } });
  const horaSem = h("input", { type: "time", value: agenda.hora_semanal || "08:00" });
  const cada = h("input", { type: "number", value: String(agenda.cada_horas || 24), min: "1", max: "720", style: { width: "90px" } });
  const ventana = h("input", { type: "number", value: String(agenda.horas_ventana || 168), min: "1", max: "8760", style: { width: "90px" } });
  const checksDias = DIAS.map((nombre, i) => {
    const c = h("input", { type: "checkbox", checked: (agenda.dias || []).includes(i) });
    c.dataset.dia = String(i);
    return h("label", { class: "fila pequeño", style: { gap: "4px" } }, c, nombre);
  });
  const zonaDiario = h("div", {}, campo("Horas del día (Colombia, separadas por coma)", horas));
  const zonaSemanal = h("div", { class: "pila-sm" },
    h("div", { class: "fila", style: { gap: "10px", flexWrap: "wrap" } }, ...checksDias),
    campo("Hora (Colombia)", horaSem));
  const zonaIntervalo = h("div", {}, campo("Cada cuántas horas", cada));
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
    if (activo.checked && modo.value === "semanal" && !listaDias.length) { toast("Elige al menos un día.", "error"); return; }
    guardar.disabled = true;
    try {
      const a = await put("/api/juridico/agenda", {
        activo: activo.checked, modo: modo.value, horas: listaHoras, dias: listaDias,
        hora_semanal: horaSem.value || "08:00", cada_horas: Number(cada.value) || 24,
        horas_ventana: Number(ventana.value) || 168, enviar_correo: true, categoria_id: "",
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
      "Sin horario impuesto: diario, semanal por día(s) o cada X horas. Sin programación, corre a mano con «Ejecutar ahora». " +
      `Correo activo (Alta Gerencia): ${destino || "(ninguno — agrégalo en «Correo a Alta Gerencia»)"}.`),
    h("label", { class: "fila pequeño", style: { gap: "6px" } }, activo, "Activar ejecuciones automáticas"),
    campo("Tipo de programación", modo), zonaDiario, zonaSemanal, zonaIntervalo,
    campo("Ventana por ejecución (horas hacia atrás)", ventana),
    guardar, estadoTxt);
}

function bloqueFuentes(catalogo, alCambiar) {
  const fuentes = catalogo?.fuentes || [];
  const entidad = h("input", { placeholder: "Entidad (p. ej. DIAN)", style: { minWidth: "180px" } });
  const nombre = h("input", { placeholder: "Nombre (p. ej. Resoluciones 2027)", style: { minWidth: "200px", flex: "1" } });
  const url = h("input", { placeholder: "https://…", style: { minWidth: "260px", flex: "1" } });
  const tipo = h("select", {},
    h("option", { value: "expedida" }, "Normas expedidas"),
    h("option", { value: "proyecto" }, "Proyectos para comentarios"));
  const anual = h("input", { type: "checkbox" });
  const add = h("button", { class: "btn btn-sm", type: "button" }, "+ Añadir link");
  add.addEventListener("click", async () => {
    if (!nombre.value.trim() || !url.value.trim()) { toast("Escribe nombre y URL de la fuente.", "error"); return; }
    add.disabled = true;
    try {
      const c = await post("/api/juridico/fuentes", {
        entidad: entidad.value.trim(), tipo: tipo.value, nombre: nombre.value.trim(),
        url: url.value.trim(), es_anual: anual.checked, notas: "",
      });
      toast("Fuente guardada: se consultará en las próximas ejecuciones.", "ok");
      entidad.value = nombre.value = url.value = "";
      alCambiar(c);
    } catch (e) { toast(e.message, "error"); }
    finally { add.disabled = false; }
  });
  const filas = fuentes.map((f) => ({
    ...f,
    _toggle: h("input", {
      type: "checkbox", checked: f.activa !== false,
      onchange: async (ev) => {
        try { alCambiar(await put(`/api/juridico/fuentes/${f.id}/activa`, { activa: ev.target.checked })); }
        catch (e) { toast(e.message, "error"); }
      },
    }),
    _del: h("button", {
      class: "btn btn-sm btn-peligro", type: "button",
      onclick: async () => {
        if (!confirm(`¿Eliminar la fuente «${f.nombre}»?`)) return;
        try { alCambiar(await del(`/api/juridico/fuentes/${f.id}`)); toast("Fuente eliminada.", "ok"); }
        catch (e) { toast(e.message, "error"); }
      },
    }, "Eliminar"),
  }));
  return h("div", { class: "card pila" },
    h("div", { class: "card-cab" }, h("h2", {}, "Links de consulta normativa (fuentes oficiales)"),
      badge(`${fuentes.filter((f) => f.activa !== false).length}/${fuentes.length} activa(s)`, "info")),
    h("p", { class: "muted pequeño" },
      "Estas son las páginas que consulta el scraping. Puedes añadir o eliminar links a tu conveniencia, " +
      "y apagar temporalmente una fuente con el check. Las marcadas «anual» cambian de URL cada año: actualízalas periódicamente."),
    tabla([
      { titulo: "Activa", valor: (f) => f._toggle },
      { titulo: "Entidad", valor: (f) => f.entidad },
      { titulo: "Fuente", valor: (f) => f.nombre },
      { titulo: "Tipo", valor: (f) => (f.tipo === "proyecto" ? badge("Proyecto", "warn") : badge("Expedida", "ok")) },
      { titulo: "Anual", valor: (f) => (f.es_anual ? "Sí — revisar cada año" : "—") },
      { titulo: "URL", valor: (f) => f.url },
      { titulo: "", valor: (f) => f._del },
    ], filas, { vacioTexto: "Sin fuentes. Añade la primera abajo." }),
    h("div", { class: "fila", style: { gap: "8px", flexWrap: "wrap", alignItems: "end" } },
      campo("Entidad", entidad), campo("Nombre", nombre), campo("URL oficial", url), campo("Tipo", tipo),
      h("label", { class: "fila pequeño", style: { gap: "6px" } }, anual, "URL cambia cada año")),
    add);
}

function pintarResumen(zona, resultado) {
  if (!resultado) {
    zona.replaceChildren(alerta("Todavía no hay ninguna ejecución. Ejecuta la primera con «Ejecutar ahora».", "info"));
    return;
  }
  const a = resultado.analisis || {};
  const correo = resultado.correo;
  const novedades = a.novedades || [];
  zona.replaceChildren(h("div", { class: "pila" },
    h("div", { class: "card pila-sm" },
      h("div", { class: "card-cab" },
        h("h2", {}, `Vigilancia Normativa · ${resultado.inicio} a ${resultado.fin}`),
        a.con_impacto ? badge(`${a.con_impacto} con impacto`, "warn") : badge("Sin impacto identificado", "ok")),
      h("p", {}, a.resumen_ejecutivo || "Sin resumen."),
      h("p", { class: "pequeño" },
        `🕒 Scraping hecho el: ${(resultado.fecha_scraping || "").replace("T", " ")} (Colombia) · ` +
        `Franja consultada: ${(resultado.desde || "").replace("T", " ")} a ${(resultado.hasta || "").replace("T", " ")} · ` +
        `${num(a.proyectos || 0)} proyecto(s) · ${num(a.expedidas || 0)} expedida(s) · ` +
        `${num(a.agregados_excel || 0)} fila(s) nuevas en el Registro normativo`),
      correo ? h("p", { class: "pequeño" }, !correo.enviado
        ? `✉ El correo NO salió (${correo.destino || "sin destino"}): ${correo.motivo}`
        : `✉ Correo enviado (${correo.transporte}) a ${correo.destino}.`) : null,
      h("button", { class: "btn", onclick: descargarExcel }, icono("mail"), "Descargar Excel de Vigilancia Normativa")),
    h("div", { class: "card pila-sm" }, h("h2", {}, "Todas las novedades encontradas (incluye sin impacto identificado, para revisión manual)"),
      tabla([
        { titulo: "Título", valor: (n) => n.titulo },
        { titulo: "Compañía(s)", valor: (n) => (n.companias || []).join(", ") || "Sin impacto identificado" },
        { titulo: "Fecha de publicación", valor: (n) => h("div", {},
            n.fecha_publicacion
              ? h("span", {}, n.fecha_publicacion_texto || n.fecha_publicacion)
              : badge("Sin fecha de publicación en la fuente", "warn"),
            n.origen_fecha ? h("span", { class: "celda-sub" }, n.origen_fecha) : null) },
        { titulo: "Estado", valor: (n) => n.ya_reportada
            ? badge(`Ya reportada ${(n.reportada_el || "").slice(0, 10)}`, "info")
            : badge("Nueva", "ok") },
        { titulo: "Lectura del contenido", valor: (n) => n.lectura_contenido || "—" },
        { titulo: "Aspectos principales", valor: (n) => n.aspectos || "—" },
        { titulo: "Fuente", valor: (n) => n.fuente },
        { titulo: "Enlace", valor: (n) => n.enlace },
      ], novedades, { vacioTexto: "Sin novedades en la franja." })),
    h("div", { class: "card pila-sm" }, h("h2", {}, "Fuentes consultadas en esta ejecución"),
      tabla([
        { titulo: "Entidad", valor: (f) => f.entidad },
        { titulo: "Fuente", valor: (f) => f.fuente },
        { titulo: "Estado", valor: (f) => f.estado },
        { titulo: "Candidatos", valor: (f) => f.candidatos },
        { titulo: "Con impacto", valor: (f) => f.relevantes },
        { titulo: "URL consultada", valor: (f) => f.url },
      ], a.fuentes_consultadas || [], { vacioTexto: "Sin registro de consultas." }))));
}

export async function render(cont) {
  const zonaAgenda = h("div", {});
  const zonaDest = h("div", {});
  const zonaPanel = h("div", {}, cargando());
  const zonaTarea = h("div", {});
  const zonaResumen = h("div", {});
  let catalogo = null;
  let infoEstado = null;

  cont.append(
    cabecera("Scraping Jurídico", "Vigilancia normativa oficial para Global Seguros, CICOL y GICOL. Apartado independiente: no comparte fuentes, correos ni ejecuciones con los otros scrapings."),
    zonaAgenda, zonaDest, zonaPanel, zonaTarea, zonaResumen);

  function pintarPanel() {
    const zonaForm = h("div", {});
    const horasVentana = h("input", { type: "number", value: "168", min: "1", max: "8760", style: { width: "90px" } });
    const fmtLocal = (dt) => {
      const p = (n) => String(n).padStart(2, "0");
      return `${dt.getFullYear()}-${p(dt.getMonth() + 1)}-${p(dt.getDate())}T${p(dt.getHours())}:${p(dt.getMinutes())}`;
    };
    const ahoraLocal = new Date();
    const desdeInput = h("input", { type: "datetime-local", value: fmtLocal(new Date(ahoraLocal.getTime() - 7 * 24 * 3600 * 1000)) });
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
    const boton = h("button", { class: "btn btn-primario" }, icono("refresh"), "Ejecutar ahora");
    boton.addEventListener("click", async () => {
      let fecha_desde = null, fecha_hasta = null;
      if (modoFranja.value === "rango") {
        fecha_desde = desdeInput.value || null;
        fecha_hasta = hastaInput.value || null;
        if (!fecha_desde || !fecha_hasta) { toast("Elige fecha/hora desde y hasta.", "error"); return; }
        if (fecha_hasta <= fecha_desde) { toast("«Hasta» debe ser posterior a «desde».", "error"); return; }
      }
      boton.disabled = true;
      try {
        const r = await post("/api/juridico/ejecutar", {
          horas_ventana: Number(horasVentana.value) || 168, fecha_desde, fecha_hasta, enviar_correo: true,
        });
        zonaTarea.replaceChildren(seguirTarea(r.tarea, {
          titulo: "Scraping Jurídico · Vigilancia Normativa",
          alTerminar: (resultado) => { pintarResumen(zonaResumen, resultado); boton.disabled = false; },
        }));
      } catch (e) {
        zonaTarea.replaceChildren(errorCaja(e));
        boton.disabled = false;
      }
    });

    zonaPanel.replaceChildren(h("div", { class: "pila" },
      bloqueFuentes(catalogo, (c) => { catalogo = c; pintarPanel(); }),
      h("div", { class: "card pila" },
        h("h2", {}, "Palabras clave de impacto"),
        h("p", { class: "muted pequeño" },
          "Además de las reglas por sector (asegurador, educativo, SAGRILAFT, crédito, inmobiliario…), " +
          "los términos que agregues aquí afinan la clasificación: los globales solo informan; los de cada compañía asignan la novedad a esa compañía."),
        bloquePalabrasClave({
          titulo: "Globales", lista: catalogo?.palabras_clave_globales || [], alcance: "global",
          alCambiar: (c) => { catalogo = c; pintarPanel(); },
        }),
        ...COMPANIAS.map((comp) => bloquePalabrasClave({
          titulo: `De ${comp}`, lista: catalogo?.palabras_clave_compania?.[comp] || [],
          alcance: "compania", compania: comp,
          alCambiar: (c) => { catalogo = c; pintarPanel(); },
        }))),
      h("div", { class: "card pila" },
        h("div", { class: "card-cab" }, h("h2", {}, "Ejecutar vigilancia normativa"), boton),
        h("div", { class: "fila", style: { gap: "16px", flexWrap: "wrap", alignItems: "end" } },
          campo("Franja a consultar", modoFranja)),
        zonaHoras, zonaRango,
        h("p", { class: "muted pequeño" },
          "Tú escoges la franja. Al terminar se actualiza el Excel acumulativo y se envía el correo a Alta Gerencia " +
          "con las tarjetas de cada novedad (aspectos, impacto, alcance, cambios, fechas, vigencia y «Ver fuente»). " +
          "Lo que no calce con ningún sector queda como «Sin impacto identificado» para revisión manual, nunca se descarta en silencio.")),
      zonaForm));
  }

  try {
    const [e, cat] = await Promise.all([get("/api/juridico/estado"), get("/api/juridico/catalogo")]);
    infoEstado = e;
    catalogo = cat || e.catalogo;
    zonaAgenda.replaceChildren(bloqueAgenda(e.agenda || {}, e.destino || ""));
    zonaDest.replaceChildren(bloqueDestinatarios(e.destinatarios || { lista: [], activos: [] }));
    pintarPanel();
    pintarResumen(zonaResumen, e.ultimo);
  } catch (err) {
    zonaPanel.replaceChildren(errorCaja(err));
  }
}
