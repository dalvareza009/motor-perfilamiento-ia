// Monitor de bonos: el menu lateral elige la categoria; aqui periodo, keywords,
// bonos de la categoria activa, scraping y correo.
import { del, get, post, put, sesion } from "../api.js";
import { estado } from "../estado.js";
import { seguirTarea } from "../tarea.js";
import { alerta, badge, cabecera, campo, cargando, errorCaja, h, icono, num, tabla, toast } from "../ui.js";

function nivelBadge(nivel) {
  return badge(nivel || "—", nivel === "relevante" ? "peligro" : nivel === "contexto" ? "warn" : "info");
}

async function descargarExcel() {
  const s = sesion.get();
  const r = await fetch("/api/bonos/descargar", { headers: s?.token ? { Authorization: `Bearer ${s.token}` } : {} });
  if (!r.ok) { toast("No se pudo descargar el Excel.", "error"); return; }
  const blob = await r.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "Noticias_bonos_viales.xlsx";
  a.click();
  URL.revokeObjectURL(a.href);
}

function pintarResumen(zona, resultado) {
  if (!resultado) {
    zona.replaceChildren(alerta("Todavía no hay ninguna ejecución. Ejecuta la primera con el botón de arriba.", "info"));
    return;
  }
  const a = resultado.analisis || {};
  const correo = resultado.correo;
  zona.replaceChildren(h("div", { class: "pila" },
    h("div", { class: "card pila-sm" },
      h("div", { class: "card-cab" },
        h("h2", {}, `Periodo ${resultado.inicio} a ${resultado.fin}`),
        a.hay_relevancia ? badge("Hay señales relevantes", "peligro") : badge("Sin nada relevante", "ok")),
      h("p", {}, a.resumen_ejecutivo || "Sin resumen."),
      h("p", { class: "muted pequeño" },
        `${num(a.noticias_unicas || 0)} noticia(s) únicas · ${num(a.relaciones || 0)} relación(es) · ` +
        `Consultas: ${JSON.stringify(a.consultas || {})} · Análisis: ${a.fuente || "—"}`),
      correo ? h("p", { class: "pequeño" }, !correo.enviado
        ? `✉ El correo NO salió (${correo.destino}): ${correo.motivo}`
        : correo.transporte === "outlook"
          ? `✉ Correo enviado por Outlook a ${correo.destino} (con el Excel adjunto).`
          : `✉ Correo enviado (${correo.transporte}) a ${correo.destino}.`) : null,
      h("button", { class: "btn", onclick: descargarExcel }, icono("mail"), "Descargar Excel de esta ejecución")),
    h("div", { class: "card pila-sm" }, h("h2", {}, "Por bono"),
      tabla([
        { titulo: "Bono", valor: (p) => `${p.codigo}` },
        { titulo: "Nivel", valor: (p) => nivelBadge(p.nivel) },
        { titulo: "Qué cambió", valor: (p) => p.que_cambio || "—" },
        { titulo: "Por qué importa para el pago", valor: (p) => p.por_que_importa || "—" },
        { titulo: "Próximo hito", valor: (p) => p.proximo_hito || "No consta" },
      ], a.por_bono || [], { vacioTexto: "Sin análisis por bono." }))));
}

function bloqueDestinatarios(inicial) {
  let lista = [...(inicial?.lista || [])];
  let activos = new Set(inicial?.activos || []);
  const zonaLista = h("div", {});
  const input = h("input", {
    type: "email", placeholder: "correo@empresa.com",
    style: { minWidth: "240px", flex: "1" },
  });
  const resumen = h("p", { class: "muted pequeño" });

  function pintarResumen() {
    const sel = lista.filter((e) => activos.has(e));
    resumen.textContent = sel.length
      ? `Se enviará a: ${sel.join(", ")}. Queda así hasta que lo cambies.`
      : "Ningún correo activo: el scraping corre, pero el correo no saldrá hasta que marques al menos uno.";
  }

  function pintarLista() {
    zonaLista.replaceChildren(
      ...(lista.length ? lista.map((email) => {
        const check = h("input", {
          type: "checkbox", checked: activos.has(email),
          onchange: () => {
            if (check.checked) activos.add(email);
            else activos.delete(email);
            pintarResumen();
          },
        });
        return h("label", { class: "fila chip-kw", style: { gap: "8px", cursor: "pointer" } },
          check,
          h("span", {}, email),
          h("button", {
            type: "button", class: "chip-x", title: "Quitar de la lista",
            onclick: (ev) => {
              ev.preventDefault();
              lista = lista.filter((x) => x !== email);
              activos.delete(email);
              pintarLista();
              pintarResumen();
            },
          }, "×"));
      }) : [h("span", { class: "muted pequeño" }, "Sin correos en la lista. Añade el primero.")]),
    );
    pintarResumen();
  }
  pintarLista();

  const add = h("button", { class: "btn btn-sm", type: "button" }, "Añadir a la lista");
  add.addEventListener("click", () => {
    const email = (input.value || "").trim().toLowerCase();
    if (!email || !email.includes("@")) {
      toast("Escribe un correo válido.", "error");
      return;
    }
    if (!lista.includes(email)) lista.push(email);
    activos.add(email);
    input.value = "";
    pintarLista();
  });
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") { ev.preventDefault(); add.click(); }
  });

  const guardar = h("button", { class: "btn btn-primario", type: "button" }, "Guardar destinatarios");
  guardar.addEventListener("click", async () => {
    guardar.disabled = true;
    try {
      const r = await put("/api/bonos/destinatarios", {
        lista,
        activos: lista.filter((e) => activos.has(e)),
      });
      lista = [...(r.lista || [])];
      activos = new Set(r.activos || []);
      pintarLista();
      toast(activos.size
        ? `Destinatarios guardados (${[...activos].join(", ")}).`
        : "Lista guardada. Marca al menos un correo activo para el envío.", "ok");
    } catch (e) {
      toast(e.message, "error");
    } finally {
      guardar.disabled = false;
    }
  });

  return h("div", { class: "card pila" },
    h("div", { class: "card-cab" },
      h("h2", {}, "Correo de la ejecución"),
      badge("Persistente", "info")),
    h("p", { class: "muted pequeño" },
      "Añade o quita correos de la lista y marca a quién se envía esta semana. "
      + "Si la próxima semana no cambias nada, se envía a los mismos."),
    zonaLista,
    h("div", { class: "fila", style: { gap: "8px", flexWrap: "wrap", alignItems: "center" } },
      input, add),
    guardar, resumen);
}

function calendario(zona, agenda, destinatarios) {
  let dia = agenda.dia;
  const nombres = agenda.dias_nombres || ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"];
  const activo = h("input", { type: "checkbox", checked: agenda.activo });
  const hora = h("input", { type: "time", value: `${String(agenda.hora).padStart(2, "0")}:${String(agenda.minuto).padStart(2, "0")}` });
  const dias = h("div", { class: "dias-agenda" });
  const estadoTxt = h("p", { class: "muted pequeño" });

  function pintarDias() {
    dias.replaceChildren(...nombres.map((nombre, i) => h("button", {
      type: "button", class: `btn btn-sm ${i === dia ? "activo" : ""}`,
      onclick: () => { dia = i; pintarDias(); },
    }, nombre.slice(0, 3))));
  }
  function pintarEstado(a) {
    estadoTxt.textContent = a.activo
      ? `Programado cada ${a.dia_nombre} a las ${String(a.hora).padStart(2, "0")}:${String(a.minuto).padStart(2, "0")} (Colombia). Próxima: ${(a.proxima || "").replace("T", " ")}.`
      : "La programación semanal está apagada. Puedes scrapear cualquier día o mes a mano abajo.";
  }
  pintarDias();
  pintarEstado(agenda);

  const guardar = h("button", { class: "btn btn-primario", type: "button" }, "Guardar programación");
  guardar.addEventListener("click", async () => {
    const [hh, mm] = (hora.value || "08:00").split(":");
    guardar.disabled = true;
    try {
      const a = await put("/api/bonos/agenda", {
        activo: activo.checked, dia, hora: Number(hh), minuto: Number(mm),
        enviar_correo: true, dias_ventana: 7,
      });
      dia = a.dia;
      pintarDias();
      pintarEstado(a);
      toast(a.activo ? `Quedó programado cada ${a.dia_nombre}.` : "Programación apagada.", "ok");
    } catch (e) {
      toast(e.message, "error");
    } finally {
      guardar.disabled = false;
    }
  });

  zona.replaceChildren(
    bloqueDestinatarios(destinatarios || { lista: [], activos: [] }),
    h("div", { class: "card pila" },
      h("div", { class: "card-cab" }, h("h2", {}, "Programación semanal automática"),
        agenda.activo ? badge("Activa", "ok") : badge("Apagada", "info")),
      h("p", { class: "muted pequeño" }, "Solo para la ejecución recurrente. Las categorías y bonos se gestionan en el menú de la izquierda."),
      h("label", { class: "fila pequeño", style: { gap: "6px" } }, activo, "Activar ejecución automática semanal"),
      campo("Día de la semana", dias),
      h("div", { class: "fila", style: { gap: "16px", flexWrap: "wrap", alignItems: "end" } },
        campo("Hora (Colombia)", hora)),
      guardar, estadoTxt));
}

function chips(lista, alQuitar) {
  return h("div", { class: "chips-kw" },
    ...(lista || []).map((k) => h("span", { class: "chip-kw" },
      k,
      h("button", {
        type: "button", class: "chip-x", title: "Quitar",
        onclick: () => alQuitar(k),
      }, "×"))),
    !(lista || []).length ? h("span", { class: "muted pequeño" }, "Sin palabras clave aún.") : null);
}

function bloquePalabrasClave({ titulo, lista, alcance, categoriaId, codigoBono, alCambiar }) {
  const input = h("input", { type: "text", placeholder: "Nueva palabra o frase…", style: { minWidth: "220px", flex: "1" } });
  const zona = h("div", {});
  function pintar() {
    zona.replaceChildren(chips(lista, async (texto) => {
      try {
        const cat = await del("/api/bonos/palabras-clave", {
          texto, alcance, categoria_id: categoriaId || null, codigo_bono: codigoBono || null,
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
      const cat = await post("/api/bonos/palabras-clave", {
        texto, alcance, categoria_id: categoriaId || null, codigo_bono: codigoBono || null,
      });
      input.value = "";
      toast("Palabra clave guardada.", "ok");
      alCambiar(cat);
    } catch (e) { toast(e.message, "error"); }
    finally { add.disabled = false; }
  });
  input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); add.click(); } });
  return h("div", { class: "pila-sm bloque-kw" },
    h("h3", { class: "pequeño" }, titulo),
    h("p", { class: "muted pequeño" }, "Se guardan y se reutilizan en futuras búsquedas."),
    zona,
    h("div", { class: "fila", style: { gap: "8px", flexWrap: "wrap", alignItems: "center" } }, input, add));
}

function selectorPeriodo() {
  const hoy = new Date();
  const yyyy = hoy.getFullYear();
  const mm = String(hoy.getMonth() + 1).padStart(2, "0");
  const dd = String(hoy.getDate()).padStart(2, "0");
  const modo = h("select", {},
    h("option", { value: "semana", selected: true }, "Últimos N días (semana)"),
    h("option", { value: "dia" }, "Un día concreto"),
    h("option", { value: "mes" }, "Un mes completo"),
    h("option", { value: "rango" }, "Rango de fechas"));
  const dias = h("input", { type: "number", value: "7", min: "1", max: "366", style: { width: "90px" } });
  const fecha = h("input", { type: "date", value: `${yyyy}-${mm}-${dd}` });
  const anio = h("input", { type: "number", value: String(yyyy), min: "2015", max: "2100", style: { width: "90px" } });
  const mes = h("input", { type: "number", value: String(Number(mm)), min: "1", max: "12", style: { width: "70px" } });
  const inicio = h("input", { type: "date", value: `${yyyy}-${mm}-01` });
  const fin = h("input", { type: "date", value: `${yyyy}-${mm}-${dd}` });
  const limite = h("input", { type: "number", placeholder: "Todas", min: "1", max: "500", style: { width: "90px" } });
  const campos = h("div", { class: "fila", style: { gap: "16px", flexWrap: "wrap", alignItems: "end" } });

  function pintarCampos() {
    const m = modo.value;
    const nodos = [campo("Modo de periodo", modo)];
    if (m === "semana") nodos.push(campo("Días hacia atrás", dias));
    if (m === "dia") nodos.push(campo("Día", fecha));
    if (m === "mes") nodos.push(campo("Año", anio), campo("Mes (1-12)", mes));
    if (m === "rango") nodos.push(campo("Desde", inicio), campo("Hasta", fin));
    nodos.push(campo("Límite de consultas (prueba)", limite));
    campos.replaceChildren(...nodos);
  }
  modo.addEventListener("change", pintarCampos);
  pintarCampos();

  return {
    el: h("div", { class: "pila-sm" },
      h("p", { class: "muted pequeño" }, "Elige un día, un mes o un rango de cualquier momento del año."),
      campos),
    payload() {
      const m = modo.value;
      const base = {
        enviar_correo: true,
        limite_consultas: limite.value ? Number(limite.value) : null,
        modo: m,
        dias: Number(dias.value) || 7,
      };
      if (m === "dia") return { ...base, fecha: fecha.value };
      if (m === "mes") return { ...base, anio: Number(anio.value), mes: Number(mes.value) };
      if (m === "rango") return { ...base, inicio: inicio.value, fin: fin.value };
      return base;
    },
  };
}

function formularioBono(catId, bono, alGuardar, alCancelar) {
  const esNuevo = !bono;
  const codigo = h("input", { value: bono?.codigo || "", disabled: !esNuevo, placeholder: "UDS" });
  const nombre = h("input", { value: bono?.bono || "", placeholder: "Nombre del bono / concesión" });
  const emisor = h("input", { value: bono?.emisor || "", placeholder: "Emisor / patrimonio autónomo" });
  const concesionaria = h("input", { value: bono?.concesionaria || "", placeholder: "Concesionaria" });
  const isin = h("input", { value: bono?.isin || "", placeholder: "ISIN (opcional)" });
  const vencimiento = h("input", { value: bono?.vencimiento || "", placeholder: "AAAA-MM-DD" });
  const margen = h("input", { type: "number", step: "0.01", value: bono?.margen_uvr_pct ?? 0 });
  const fuertes = h("input", { value: (bono?.fuertes || []).join(", "), placeholder: "alias fuertes separados por coma" });
  const alias = h("input", { value: (bono?.alias || []).join(", "), placeholder: "alias separados por coma" });
  const kw = h("input", { value: (bono?.palabras_clave || []).join(", "), placeholder: "palabras clave del bono" });
  const guardar = h("button", { class: "btn btn-primario", type: "button" }, esNuevo ? "Crear bono" : "Guardar bono");
  guardar.addEventListener("click", async () => {
    const split = (s) => (s || "").split(",").map((x) => x.trim()).filter(Boolean);
    guardar.disabled = true;
    try {
      const cat = await post(`/api/bonos/categorias/${catId}/bonos`, {
        codigo: (codigo.value || "").trim().toUpperCase(),
        bono: (nombre.value || "").trim(),
        emisor: emisor.value.trim(),
        concesionaria: concesionaria.value.trim(),
        isin: isin.value.trim(),
        vencimiento: vencimiento.value.trim(),
        margen_uvr_pct: Number(margen.value) || 0,
        fuertes: split(fuertes.value),
        alias: split(alias.value),
        palabras_clave: split(kw.value),
        agencias: bono?.agencias || ["Fitch"],
      });
      toast(esNuevo ? "Bono creado." : "Bono actualizado.", "ok");
      alGuardar(cat);
    } catch (e) { toast(e.message, "error"); }
    finally { guardar.disabled = false; }
  });
  return h("div", { class: "card pila-sm form-bono" },
    h("h3", {}, esNuevo ? "Nuevo bono en esta categoría" : `Editar ${bono.codigo}`),
    h("div", { class: "grille-form" },
      campo("Código", codigo), campo("Nombre", nombre),
      campo("Emisor", emisor), campo("Concesionaria", concesionaria),
      campo("ISIN", isin), campo("Vencimiento", vencimiento),
      campo("Margen UVR %", margen),
      campo("Alias fuertes (coma)", fuertes),
      campo("Alias (coma)", alias),
      campo("Palabras clave del bono (coma)", kw)),
    h("div", { class: "fila", style: { gap: "8px" } },
      guardar,
      h("button", { class: "btn", type: "button", onclick: alCancelar }, "Cancelar")));
}

function publicarCatalogo(cat) {
  estado.bonosCatalogo = cat;
  window.dispatchEvent(new CustomEvent("bonos-catalogo", { detail: cat }));
}

export async function render(cont) {
  const zonaAgenda = h("div", {});
  const zonaPanel = h("div", {}, cargando());
  const zonaTarea = h("div", {});
  const zonaResumen = h("div", {});
  let catalogo = estado.bonosCatalogo;
  let infoEstado = null;

  cont.append(
    cabecera("Bonos", "Elige la categoría en el menú de la izquierda. Aquí configuras el periodo, las palabras clave y ejecutas el scraping."),
    zonaAgenda, zonaPanel, zonaTarea, zonaResumen);

  function catActiva() {
    const id = estado.bonosCatId || "viales";
    return (catalogo?.categorias || []).find((c) => c.id === id) || (catalogo?.categorias || [])[0] || null;
  }

  function pintarPanel() {
    const cat = catActiva();
    if (!cat) {
      zonaPanel.replaceChildren(alerta("Crea una categoría con «+ Nueva categoría» en el menú de la izquierda.", "info"));
      return;
    }
    const periodo = selectorPeriodo();
    const zonaForm = h("div", {});
    const boton = h("button", { class: "btn btn-primario" }, icono("refresh"), "Ejecutar scraping de esta categoría");
    boton.addEventListener("click", async () => {
      if (!(cat.bonos || []).length) {
        toast("Agrega al menos un bono antes de scrapear.", "error");
        return;
      }
      boton.disabled = true;
      try {
        const r = await post("/api/bonos/ejecutar", { ...periodo.payload(), categoria_id: cat.id });
        zonaTarea.replaceChildren(seguirTarea(r.tarea, {
          titulo: `Monitor · ${cat.nombre}`,
          alTerminar: (resultado) => { pintarResumen(zonaResumen, resultado); boton.disabled = false; },
        }));
      } catch (e) {
        zonaTarea.replaceChildren(errorCaja(e));
        boton.disabled = false;
      }
    });

    const addBono = h("button", { class: "btn btn-sm", type: "button" }, "+ Añadir bono");
    addBono.addEventListener("click", () => {
      zonaForm.replaceChildren(formularioBono(cat.id, null, (c) => {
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
          badge(`${(cat.bonos || []).length} bono(s)`, "info")),
        cat.descripcion ? h("p", { class: "muted pequeño" }, cat.descripcion) : null,
        infoEstado ? h("p", { class: "pequeño" },
          `Correo activo: ${infoEstado.destino || "(ninguno)"} · Modelo: ${infoEstado.modelo}`) : null,
        tabla([
          { titulo: "Código", valor: (b) => b.codigo },
          { titulo: "Bono", valor: (b) => b.bono },
          { titulo: "ISIN", valor: (b) => b.isin || "—" },
          { titulo: "Vencimiento", valor: (b) => b.vencimiento || "—" },
          { titulo: "Palabras clave", valor: (b) => (b.palabras_clave || []).join(", ") || "—" },
          {
            titulo: "",
            valor: (b) => h("div", { class: "fila", style: { gap: "4px" } },
              h("button", {
                class: "btn btn-sm", type: "button",
                onclick: () => zonaForm.replaceChildren(formularioBono(cat.id, b, (c) => {
                  zonaForm.replaceChildren();
                  publicarCatalogo(c);
                  catalogo = c;
                  pintarPanel();
                }, () => zonaForm.replaceChildren())),
              }, "Editar"),
              h("button", {
                class: "btn btn-sm btn-peligro", type: "button",
                onclick: async () => {
                  if (!confirm(`¿Eliminar el bono ${b.codigo}?`)) return;
                  try {
                    const c = await del(`/api/bonos/categorias/${cat.id}/bonos/${b.codigo}`);
                    toast("Bono eliminado.", "ok");
                    publicarCatalogo(c);
                    catalogo = c;
                    pintarPanel();
                  } catch (e) { toast(e.message, "error"); }
                },
              }, "Eliminar")),
          },
        ], cat.bonos || [], { vacioTexto: "Sin bonos. Usa «+ Añadir bono» o créalos desde aquí." }),
        h("div", { class: "fila", style: { gap: "8px", flexWrap: "wrap" } }, addBono),
        zonaForm),

      h("div", { class: "card pila" },
        h("h2", {}, "Palabras clave de búsqueda"),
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
        h("div", { class: "card-cab" }, h("h2", {}, "Periodo a scrapear"), boton),
        periodo.el,
        h("p", { class: "muted pequeño" }, "Al terminar siempre se envía el correo con el Excel."))));
  }

  const onCat = () => pintarPanel();
  const onCatálogo = (ev) => {
    if (ev.detail) catalogo = ev.detail;
    pintarPanel();
  };
  window.addEventListener("bonos-categoria", onCat);
  window.addEventListener("bonos-catalogo", onCatálogo);

  try {
    const [e, agenda, cat, dest] = await Promise.all([
      get("/api/bonos/estado"), get("/api/bonos/agenda"), get("/api/bonos/catalogo"),
      get("/api/bonos/destinatarios"),
    ]);
    infoEstado = e;
    catalogo = cat || e.catalogo;
    publicarCatalogo(catalogo);
    calendario(zonaAgenda, agenda, dest || e.destinatarios);
    pintarPanel();
    pintarResumen(zonaResumen, e.ultimo);
  } catch (err) {
    zonaPanel.replaceChildren(errorCaja(err));
  }

  return () => {
    window.removeEventListener("bonos-categoria", onCat);
    window.removeEventListener("bonos-catalogo", onCatálogo);
  };
}
