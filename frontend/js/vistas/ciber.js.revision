// Ciberseguridad: categorias por lenguaje/recurso, palabras clave editables,
// programacion flexible (dia/hora o intervalo) + corrida manual, NVD + CISA
// KEV y Excel acumulativo de gestion.
import { del, get, post, put, sesion } from "../api.js";
import { estado } from "../estado.js";
import { seguirTarea } from "../tarea.js";
import { alerta, badge, cabecera, campo, cargando, errorCaja, h, icono, num, tabla, toast } from "../ui.js";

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
    zona.replaceChildren(alerta("Todavía no hay ninguna corrida. Ejecuta la primera con el botón de abajo.", "info"));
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
      h("h2", {}, "Hallazgos de esta corrida"),
      h("p", { class: "muted pequeño" }, "Fecha de publicación = cuándo salió la vulnerabilidad en NVD/CISA · Fecha del scraping = cuándo la encontró esta corrida."),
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
      toast("Palabra clave guardada: se usará en las próximas corridas.", "ok");
      alCambiar(cat);
    } catch (e) { toast(e.message, "error"); }
    finally { add.disabled = false; }
  });
  input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); add.click(); } });
  return h("div", { class: "pila-sm bloque-kw" },
    h("h3", { class: "pequeño" }, titulo),
    h("p", { class: "muted pequeño" }, "Se guardan y se reutilizan en cada corrida."),
    zona,
    h("div", { class: "fila", style: { gap: "8px", flexWrap: "wrap", alignItems: "center" } }, input, add));
}

function bloqueDestinatarios(datos, alCambiar) {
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
      }) : [h("p", { class: "muted pequeño" }, "⚠ Sin correos: agrega al menos uno y déjalo activo, o el correo de la corrida NO saldrá.")]));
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
      const r = await put("/api/ciber/destinatarios", { lista, activos: [...activos] });
      lista = [...r.lista]; activos = new Set(r.activos);
      pintar();
      toast(r.activos.length ? `Correo saldrá a: ${r.activos.join("; ")}` : "Guardado, pero sin correos activos el correo NO saldrá.", r.activos.length ? "ok" : "error");
      if (alCambiar) alCambiar(r);
    } catch (e) { toast(e.message, "error"); }
    finally { guardar.disabled = false; }
  });
  return h("div", { class: "card pila" },
    h("div", { class: "card-cab" }, h("h2", {}, "Correo de la corrida"),
      activos.size ? badge(`${activos.size} activo(s)`, "ok") : badge("Sin destinatarios", "peligro")),
    h("p", { class: "muted pequeño" },
      "A quién le llega el correo con el Excel (y el aviso de Teams sale del mismo resumen). " +
      "Se guarda y se reutiliza en cada corrida hasta que lo cambies. Sin correos activos, el correo no sale."),
    zona,
    h("div", { class: "fila", style: { gap: "8px", flexWrap: "wrap", alignItems: "center" } }, input, add),
    guardar);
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
      toast(a.activo ? `Programación guardada: ${a.descripcion}` : "Agenda apagada: solo corrida manual.", "ok");
      estadoTxt.textContent = `${a.descripcion}${a.activo && a.proxima ? ` Próxima: ${a.proxima.replace("T", " ")}.` : ""}`;
    } catch (e) { toast(e.message, "error"); }
    finally { guardar.disabled = false; }
  });
  return h("div", { class: "card pila" },
    h("div", { class: "card-cab" }, h("h2", {}, "Programación de corridas"),
      agenda.activo ? badge("Activa", "ok") : badge("Apagada — solo manual", "info")),
    h("p", { class: "muted pequeño" },
      "Tú decides cuándo corre: a una hora, en días puntuales o cada cierto intervalo. " +
      "Sin programación también puedes correr a mano con «Ejecutar ahora» (abajo, en Ejecutar vigilancia). " +
      `Fuentes: NVD (NIST) + CISA KEV + boletines CISA. Correo activo: ${destino || "(ninguno — agrégalo abajo en «Correo de la corrida»)"}. ` +
      "Al terminar, el aviso va al correo (con el Excel) y al grupo de Teams de Ciberseguridad."),
    h("label", { class: "fila pequeño", style: { gap: "6px" } }, activo, "Activar corridas automáticas"),
    campo("Tipo de programación", modo),
    zonaDiario, zonaSemanal, zonaIntervalo,
    h("div", { class: "fila", style: { gap: "16px", flexWrap: "wrap", alignItems: "end" } },
      campo("Ventana por corrida (horas hacia atrás)", ventana)),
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

export async function render(cont) {
  const zonaAgenda = h("div", {});
  const zonaDest = h("div", {});
  const zonaPanel = h("div", {}, cargando());
  const zonaTarea = h("div", {});
  const zonaResumen = h("div", {});
  let catalogo = estado.ciberCatalogo;
  let infoEstado = null;

  cont.append(
    cabecera("Ciberseguridad", "Elige la categoría en el menú de la izquierda (lenguajes, sistemas, plataformas…). Aquí vigilas vulnerabilidades: programa día/hora o intervalo, o corre a mano cuando quieras."),
    zonaAgenda, zonaDest, zonaPanel, zonaTarea, zonaResumen);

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

    const fuentes = infoEstado?.fuentes || [];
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
          "Añade productos o términos nuevos (p. ej. una librería) y el monitor los cruzará contra NVD/KEV en la próxima corrida."),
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
          "«EN PELIGRO» = CVE crítica o en CISA KEV que coincide con un recurso: hay que confirmar la versión instalada, no es afectación confirmada.")),

      fuentes.length ? h("div", { class: "card pila-sm" },
        h("h2", {}, "Páginas confiables que se consultan"),
        tabla([
          { titulo: "Fuente", valor: (f) => f.nombre },
          { titulo: "Qué trae", valor: (f) => f.que },
          { titulo: "Página", valor: (f) => f.url },
        ], fuentes, { vacioTexto: "—" })) : null));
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
