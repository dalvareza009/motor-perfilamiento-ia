// Arranque: inicio de sesión, estructura (menú según el rol), estado de servicios y enrutador por #hash.
import { del, get, post, sesion } from "./api.js";
import { estado, puede } from "./estado.js";
import { alerta, conBoton, errorCaja, h, icono, toast } from "./ui.js";

const VISTAS = [
  { id: "panel", texto: "Panel", icono: "grid", permiso: "contar", cargar: () => import("./vistas/panel.js") },
  { id: "asistente", texto: "Asistente", icono: "chat", permiso: "contar", cargar: () => import("./vistas/asistente.js") },
  { id: "segmentos", texto: "Segmentos", icono: "layers", permiso: "contar", cargar: () => import("./vistas/segmentos.js") },
  { id: "clientes", texto: "Clientes", icono: "users", permiso: "listar", cargar: () => import("./vistas/clientes.js") },
  { id: "borradores", texto: "Borradores", icono: "mail", permiso: "ver_mensajes", cargar: () => import("./vistas/borradores.js") },
  { id: "conocimiento", texto: "Conocimiento", icono: "book", permiso: "admin_conocimiento", cargar: () => import("./vistas/conocimiento.js") },
  { id: "perfiles", texto: "Perfiles públicos", icono: "idcard", permiso: "admin_perfiles", cargar: () => import("./vistas/perfiles.js?v=20261223ejec") },
  { id: "mensajes-prueba", texto: "Mensajes de prueba", icono: "whatsapp", permiso: "admin_perfiles", cargar: () => import("./vistas/mensajes_prueba.js") },
  { id: "bonos", texto: "Bonos", icono: "shield", permiso: "admin_bonos", cargar: () => import("./vistas/bonos.js?v=20261223ejec") },
  { id: "ciber", texto: "Ciberseguridad", icono: "alert", permiso: "admin_ciber", cargar: () => import("./vistas/ciber.js?v=20261223fuentes3") },
  { id: "juridico", texto: "Jurídico", icono: "book", permiso: "admin_juridico", cargar: () => import("./vistas/juridico.js?v=20261223ejec") },
  { id: "duplicados", texto: "Duplicados", icono: "merge", permiso: "admin_clientes", cargar: () => import("./vistas/duplicados.js") },
  { id: "auditoria", texto: "Auditoría", icono: "shield", permiso: "ver_auditoria", cargar: () => import("./vistas/auditoria.js") },
];

// Scrapings separados: nada de uno se mezcla con otro.
const SCRAPINGS = [
  { id: "mercadeo", titulo: "Scraping Mercadeo", texto: "Perfiles, segmentos, clientes y borradores. Tiene roles: Analista, Asesor y Administrador.", icono: "users" },
  { id: "financiero", titulo: "Scraping Financiero", texto: "Monitor de noticias de bonos. Sin roles: entras directo.", icono: "shield" },
  { id: "ciber", titulo: "Scraping Ciberseguridad", texto: "Vigilancia de vulnerabilidades (NVD, CVE.org y CISA KEV). Sin roles: entras directo.", icono: "alert" },
  { id: "juridico", titulo: "Scraping Jurídico", texto: "Vigilancia normativa oficial para Global Seguros, CICOL y GICOL. Sin roles: entras directo.", icono: "book" },
];

const ROLES_MERCADEO = [
  { id: "analista", titulo: "Analista", texto: "Cifras agregadas, resúmenes y plantillas por segmento. Los grupos pequeños se ocultan (k-anonimato)." },
  { id: "asesor", titulo: "Asesor", texto: "Además: buscar clientes y generar, revisar y aprobar borradores de WhatsApp y correo." },
  { id: "admin", titulo: "Administrador", texto: "Además: revisión del conocimiento, perfiles públicos, publicaciones de LinkedIn, duplicados, ingesta y auditoría." },
];

// Rol interno con el que entra cada scraping sin roles.
const ROL_DIRECTO = { financiero: "financiero", ciber: "ciber", juridico: "juridico" };
const VISTA_INICIAL = { mercadeo: "#/panel", financiero: "#/bonos", ciber: "#/ciber", juridico: "#/juridico" };

const raiz = document.getElementById("raiz");
let contenido = null;
let tituloEl = null;

// ------------------------------------------------------------------ estado de servicios
function pill(texto, ok, detalle) {
  return h("span", { class: `pill ${ok === true ? "ok" : ok === "medio" ? "medio" : "mal"}`, title: detalle }, h("span", { class: "punto" }), texto);
}

async function servicios(contenedor) {
  try {
    const e = await get("/api/estado");
    const ollamaOk = e.ollama.ok ? (e.ollama.modelo_ok && e.ollama.embed_ok ? true : "medio") : false;
    const ollamaDet = e.ollama.ok
      ? `Modelo ${e.ollama.modelo}: ${e.ollama.modelo_ok ? "listo" : "NO descargado"} · Embeddings ${e.ollama.embed}: ${e.ollama.embed_ok ? "listo" : "NO descargado (la búsqueda vectorial cae al conocimiento completo)"}`
      : "Ollama no responde en localhost:11434: el asistente y los borradores no funcionarán.";
    contenedor.replaceChildren(
      pill("Base de datos", e.bd.ok, e.bd.ok ? "PostgreSQL conectado" : `Sin conexión: ${e.bd.detalle || ""}`),
      pill("Ollama", ollamaOk, ollamaDet),
      pill("Firecrawl", e.firecrawl.ok ? true : "medio", e.firecrawl.ok ? `Clave configurada · sitio ${e.firecrawl.sitio || "sin SITIO_DOMINIO"}` : "Sin FIRECRAWL_API_KEY: la ingesta web y de perfiles no funcionará."));
    return e;
  } catch {
    contenedor.replaceChildren(pill("Servidor", false, "No responde"));
    return null;
  }
}

// ------------------------------------------------------------------ inicio de sesión
// Paso 1: elegir scraping (Mercadeo / Financiero / Ciberseguridad).
// Paso 2: solo Mercadeo despliega roles; los otros dos entran directo.
function pantallaIngreso() {
  let scraping = null;             // null = aún eligiendo scraping
  let rol = "asesor";              // rol de Mercadeo
  let recordado = "";
  try { recordado = localStorage.getItem("motor_usuario") || ""; } catch { /* sin almacenamiento */ }
  const usuario = h("input", { type: "text", placeholder: "Tu usuario (queda en la auditoría)", value: recordado, autocomplete: "username" });
  const clave = h("input", { type: "password", placeholder: "Clave de acceso (si el servidor la pide)", autocomplete: "current-password" });
  const campoClave = h("div", { class: "campo", hidden: true }, h("span", {}, "Clave"), clave);
  let pideClaveGlobal = false;
  const zonaRoles = h("div", { class: "pila-sm" });
  const boton = h("button", { class: "btn btn-primario", type: "submit", style: { width: "100%", padding: "10px" } }, "Ingresar");
  const btnTexto = () => {
    boton.textContent = scraping === "mercadeo" ? `Ingresar a Mercadeo como ${ROLES_MERCADEO.find((r) => r.id === rol)?.titulo || ""}`
      : scraping === "financiero" ? "Ingresar a Scraping Financiero"
        : scraping === "ciber" ? "Ingresar a Scraping Ciberseguridad"
          : scraping === "juridico" ? "Ingresar a Scraping Jurídico" : "Elige un scraping";
  };

  function pintarRoles() {
    if (scraping !== "mercadeo") { zonaRoles.replaceChildren(); return; }
    const lista = h("div", { class: "roles" },
      ...ROLES_MERCADEO.map((r) => h("label", { class: `rol ${r.id === rol ? "activo" : ""}` },
        h("input", { type: "radio", name: "rol", checked: r.id === rol, onchange: () => { rol = r.id; pintarRoles(); pintarPaso(); } }),
        h("div", {}, h("strong", {}, r.titulo), h("span", { class: "muted pequeño" }, r.texto)))));
    zonaRoles.replaceChildren(
      h("div", { class: "campo" }, h("span", {}, "Rol en Mercadeo"), lista));
  }

  function pintarPaso() {
    // La clave solo aplica a Mercadeo (DEMO_CLAVE). Financiero/Ciber: nunca.
    campoClave.hidden = !(scraping === "mercadeo" && pideClaveGlobal);
    pintarRoles();
    btnTexto();
  }

  const tarjetas = h("div", { class: "roles tarjetas-scraping" },
    ...SCRAPINGS.map((s) => h("button", {
      type: "button", class: "rol", style: { textAlign: "left", cursor: "pointer", width: "100%" },
      onclick: () => { scraping = s.id; pintarIngreso(); },
    }, h("span", { class: "rol-ico" }, icono(s.icono)),
      h("div", {}, h("strong", {}, s.titulo), h("span", { class: "muted pequeño" }, s.texto)))));

  const estadoServ = h("div", { class: "servicios" });
  const volver = h("button", { class: "btn btn-fantasma btn-sm", type: "button" }, "← Cambiar scraping");
  volver.addEventListener("click", () => { scraping = null; pintarIngreso(); });

  const form = h("form", { class: "card pila", onsubmit: async (ev) => {
    ev.preventDefault();
    if (!scraping) { toast("Elige primero un scraping.", "error"); return; }
    const u = usuario.value.trim();
    if (u.length < 2) { toast("Escribe tu usuario.", "error"); usuario.focus(); return; }
    const rolFinal = scraping === "mercadeo" ? rol : ROL_DIRECTO[scraping];
    const s = await conBoton(boton, () => post("/api/sesion", {
      usuario: u, rol: rolFinal, clave: scraping === "mercadeo" ? clave.value : "",
    }));
    if (!s) return;
    try { localStorage.setItem("motor_usuario", u); } catch { /* sin almacenamiento */ }
    sesion.set(s);
    estado.sesion = s;
    location.hash = VISTA_INICIAL[scraping];
    montarApp();
  } },
  volver,
  h("div", { class: "campo" }, h("span", {}, "Usuario"), usuario),
  campoClave,
  zonaRoles,
  boton,
  h("p", { class: "muted pequeño" },
    "Cada scraping es independiente: no comparte menú, datos ni ejecuciones con los otros."),
  h("div", { class: "fila" }, h("span", { class: "muted pequeño" }, "Servicios:"), estadoServ));

  function pintarIngreso() {
    if (!scraping) {
      raiz.replaceChildren(h("div", { class: "login" }, h("div", { class: "login-caja" },
        h("div", { class: "login-marca" }, h("img", { src: "/img/logo-global.svg", alt: "Global Seguros", class: "logo-global" }),
          h("div", {}, h("h1", {}, "Agente-Web Scraping"), h("p", { class: "muted" }, "Elige a qué scraping quieres entrar"))),
        h("div", { class: "card pila" },
          h("div", { class: "campo" }, h("span", {}, "¿Qué scraping vas a usar?"), tarjetas),
          h("div", { class: "fila" }, h("span", { class: "muted pequeño" }, "Servicios:"), estadoServ)),
        h("p", { class: "muted pequeño", style: { marginTop: "12px", textAlign: "center" } },
          "Herramienta interna. Cada scraping funciona por separado."))));
      return;
    }
    const s = SCRAPINGS.find((x) => x.id === scraping);
    raiz.replaceChildren(h("div", { class: "login" }, h("div", { class: "login-caja" },
      h("div", { class: "login-marca" }, h("img", { src: "/img/logo-global.svg", alt: "Global Seguros", class: "logo-global" }),
        h("div", {}, h("h1", {}, "Agente-Web Scraping"),
          h("p", { class: "muted" }, `${s.titulo} · ${s.texto}`))),
      form,
      h("p", { class: "muted pequeño", style: { marginTop: "12px", textAlign: "center" } },
        "Herramienta interna. Cada consulta queda registrada en la auditoría con tu usuario."))));
    pintarPaso();
    usuario.focus();
  }

  pintarIngreso();
  servicios(estadoServ).then((e) => {
    if (e && e.pide_clave) { pideClaveGlobal = true; pintarPaso(); }
  });
}

// ------------------------------------------------------------------ nav de bonos (categorias + nombres, sin URLs)
let navEl = null;
let appEl = null;

function irVista(id) {
  const destino = `#/${id}`;
  if (location.hash === destino) window.dispatchEvent(new HashChangeEvent("hashchange"));
  else location.hash = destino;
  if (appEl) appEl.classList.remove("menu-abierto");
}

function elegirCategoriaBonos(catId) {
  estado.bonosCatId = catId || "viales";
  irVista("bonos");
  window.dispatchEvent(new CustomEvent("bonos-categoria", { detail: { id: estado.bonosCatId } }));
  pintarNav();
}

async function cargarCatalogoBonos(forzar = false) {
  if (!puede("admin_bonos")) return null;
  if (!forzar && estado.bonosCatalogo) return estado.bonosCatalogo;
  try {
    estado.bonosCatalogo = await get("/api/bonos/catalogo");
  } catch {
    estado.bonosCatalogo = null;
  }
  return estado.bonosCatalogo;
}

function nodoNavBonos() {
  const cat = estado.bonosCatalogo;
  const cats = cat?.categorias || [];
  const activa = estado.bonosCatId || "viales";
  const bloque = h("div", { class: "nav-bonos" },
    h("button", {
      type: "button", class: `nav-item ${location.hash.includes("/bonos") ? "activo" : ""}`,
      "data-vista": "bonos",
      onclick: () => elegirCategoriaBonos(activa),
    }, icono("shield"), "Bonos"),
    h("div", { class: "nav-bonos-lista" },
      ...cats.map((c) => h("div", { class: `nav-cat ${c.id === activa ? "activa" : ""}` },
        h("div", { class: "nav-cat-fila" },
          h("button", {
            type: "button", class: "nav-cat-btn",
            onclick: () => elegirCategoriaBonos(c.id),
          }, c.nombre, h("span", { class: "n" }, String((c.bonos || []).length))),
          c.id === "viales" ? null : h("button", {
            type: "button", class: "nav-cat-x", title: "Eliminar categoría",
            onclick: async (ev) => {
              ev.stopPropagation();
              if (!confirm(`¿Eliminar la categoría «${c.nombre}»?`)) return;
              try {
                estado.bonosCatalogo = await del(`/api/bonos/categorias/${c.id}`);
                if (estado.bonosCatId === c.id) estado.bonosCatId = "viales";
                toast("Categoría eliminada.", "ok");
                window.dispatchEvent(new CustomEvent("bonos-catalogo", { detail: estado.bonosCatalogo }));
                pintarNav();
                elegirCategoriaBonos(estado.bonosCatId);
              } catch (e) { toast(e.message, "error"); }
            },
          }, "×")),
        h("div", { class: "nav-bonos-items" },
          ...(c.bonos || []).map((b) => h("button", {
            type: "button", class: "nav-bono-item",
            title: b.codigo,
            onclick: () => elegirCategoriaBonos(c.id),
          }, b.bono || b.codigo)),
          !(c.bonos || []).length ? h("span", { class: "nav-bono-vacio" }, "Sin bonos aún") : null))),
      h("button", {
        type: "button", class: "nav-cat-add",
        onclick: async () => {
          const nombre = prompt("Nombre de la nueva categoría:");
          if (!nombre || !nombre.trim()) return;
          try {
            estado.bonosCatalogo = await post("/api/bonos/categorias", { nombre: nombre.trim() });
            const nueva = estado.bonosCatalogo.categorias[estado.bonosCatalogo.categorias.length - 1];
            toast("Categoría creada.", "ok");
            window.dispatchEvent(new CustomEvent("bonos-catalogo", { detail: estado.bonosCatalogo }));
            elegirCategoriaBonos(nueva.id);
          } catch (e) { toast(e.message, "error"); }
        },
      }, "+ Nueva categoría")));
  return bloque;
}

function elegirCategoriaCiber(catId) {
  estado.ciberCatId = catId || "lenguajes";
  irVista("ciber");
  window.dispatchEvent(new CustomEvent("ciber-categoria", { detail: { id: estado.ciberCatId } }));
  pintarNav();
}

async function cargarCatalogoCiber(forzar = false) {
  if (!puede("admin_ciber")) return null;
  if (!forzar && estado.ciberCatalogo) return estado.ciberCatalogo;
  try {
    estado.ciberCatalogo = await get("/api/ciber/catalogo");
  } catch {
    estado.ciberCatalogo = null;
  }
  return estado.ciberCatalogo;
}

function nodoNavCiber() {
  const cat = estado.ciberCatalogo;
  const cats = cat?.categorias || [];
  const activa = estado.ciberCatId || "lenguajes";
  const bloque = h("div", { class: "nav-bonos" },
    h("button", {
      type: "button", class: `nav-item ${location.hash.includes("/ciber") ? "activo" : ""}`,
      "data-vista": "ciber",
      onclick: () => elegirCategoriaCiber(activa),
    }, icono("alert"), "Ciberseguridad"),
    h("div", { class: "nav-bonos-lista" },
      ...cats.map((c) => h("div", { class: `nav-cat ${c.id === activa ? "activa" : ""}` },
        h("div", { class: "nav-cat-fila" },
          h("button", {
            type: "button", class: "nav-cat-btn",
            onclick: () => elegirCategoriaCiber(c.id),
          }, c.nombre, h("span", { class: "n" }, String((c.recursos || []).length))),
          h("button", {
            type: "button", class: "nav-cat-x", title: "Eliminar categoría",
            onclick: async (ev) => {
              ev.stopPropagation();
              if (!confirm(`¿Eliminar la categoría «${c.nombre}»?`)) return;
              try {
                estado.ciberCatalogo = await del(`/api/ciber/categorias/${c.id}`);
                if (estado.ciberCatId === c.id) estado.ciberCatId = "lenguajes";
                toast("Categoría eliminada.", "ok");
                window.dispatchEvent(new CustomEvent("ciber-catalogo", { detail: estado.ciberCatalogo }));
                pintarNav();
                elegirCategoriaCiber(estado.ciberCatId);
              } catch (e) { toast(e.message, "error"); }
            },
          }, "×")),
        h("div", { class: "nav-bonos-items" },
          ...(c.recursos || []).map((b) => h("button", {
            type: "button", class: "nav-bono-item",
            title: b.codigo,
            onclick: () => elegirCategoriaCiber(c.id),
          }, b.nombre || b.codigo)),
          !(c.recursos || []).length ? h("span", { class: "nav-bono-vacio" }, "Sin recursos aún") : null))),
      h("button", {
        type: "button", class: "nav-cat-add",
        onclick: async () => {
          const nombre = prompt("Nombre de la nueva categoría:");
          if (!nombre || !nombre.trim()) return;
          try {
            estado.ciberCatalogo = await post("/api/ciber/categorias", { nombre: nombre.trim() });
            const nueva = estado.ciberCatalogo.categorias[estado.ciberCatalogo.categorias.length - 1];
            toast("Categoría creada.", "ok");
            window.dispatchEvent(new CustomEvent("ciber-catalogo", { detail: estado.ciberCatalogo }));
            elegirCategoriaCiber(nueva.id);
          } catch (e) { toast(e.message, "error"); }
        },
      }, "+ Nueva categoría")));
  return bloque;
}

function pintarNav() {
  if (!navEl) return;
  const visibles = VISTAS.filter((v) => puede(v.permiso));
  const nodos = [];
  for (const v of visibles) {
    if (v.id === "bonos") {
      nodos.push(nodoNavBonos());
      continue;
    }
    if (v.id === "ciber") {
      nodos.push(nodoNavCiber());
      continue;
    }
    // Boton (no <a>): evita mostrar la URL al pasar el mouse.
    nodos.push(h("button", {
      type: "button",
      class: `nav-item ${(location.hash.match(/^#\/([\w-]+)/) || [])[1] === v.id ? "activo" : ""}`,
      "data-vista": v.id,
      onclick: () => irVista(v.id),
    }, icono(v.icono), v.texto));
  }
  navEl.replaceChildren(...nodos);
}

// ------------------------------------------------------------------ estructura principal
function montarApp() {
  const s = estado.sesion;
  navEl = h("nav", { class: "nav" });
  const estadoServ = h("div", { class: "servicios fila" });
  tituloEl = h("div", { class: "titulo" });
  contenido = h("main", { class: "contenido", id: "contenido" });
  appEl = h("div", { class: "app" },
    h("aside", { class: "lateral" },
      h("div", { class: "marca" },
        h("span", { class: "marca-logo" }, h("img", { src: "/img/logo-global.svg", alt: "Global Seguros" })),
        h("div", {}, h("strong", { class: "app-nombre" }, "Agente-Web Scraping"), h("small", {}, "Global Seguros"))),
      navEl,
      h("div", { class: "usuario" },
        h("div", { class: "avatar-u" }, s.usuario.slice(0, 2)),
        h("div", { class: "datos" }, h("div", { class: "recortar" }, s.usuario), h("small", {}, s.rol)),
        h("button", { class: "btn btn-fantasma btn-icono", title: "Cerrar sesión", onclick: cerrarSesion }, icono("logout")))),
    h("div", { class: "principal" },
      h("header", { class: "barra-sup" },
        h("button", { class: "btn btn-fantasma btn-icono menu-movil", title: "Menú", onclick: () => appEl.classList.toggle("menu-abierto") }, icono("menu")),
        tituloEl,
        h("div", { class: "fila", title: "Estado de los servicios (clic para actualizar)", onclick: () => servicios(estadoServ) }, estadoServ)),
      contenido));
  raiz.replaceChildren(appEl);
  pintarNav();
  if (puede("admin_bonos")) {
    cargarCatalogoBonos(true).then(() => pintarNav());
  }
  if (puede("admin_ciber")) {
    cargarCatalogoCiber(true).then(() => pintarNav());
  }
  window.addEventListener("bonos-catalogo", (ev) => {
    if (ev.detail) estado.bonosCatalogo = ev.detail;
    pintarNav();
  });
  window.addEventListener("ciber-catalogo", (ev) => {
    if (ev.detail) estado.ciberCatalogo = ev.detail;
    pintarNav();
  });
  servicios(estadoServ);
  clearInterval(intervaloServicios);
  intervaloServicios = setInterval(() => servicios(estadoServ), 60000);
  enrutar();
}
let intervaloServicios = null;

async function cerrarSesion() {
  try { await del("/api/sesion"); } catch { /* da igual: se limpia localmente */ }
  sesion.limpiar();
  estado.sesion = null;
  estado.opciones = null;
  estado.catalogo = null;
  clearInterval(intervaloServicios);
  history.replaceState(null, "", location.pathname);
  pantallaIngreso();
}

// ------------------------------------------------------------------ enrutador
let limpiezaActual = null;
let navegacion = 0;

async function enrutar() {
  if (!estado.sesion || !contenido) return;
  const visibles = VISTAS.filter((v) => puede(v.permiso));
  const id = (location.hash.match(/^#\/([\w-]+)/) || [])[1];
  const vista = visibles.find((v) => v.id === id) || visibles[0];
  if (!vista) { contenido.replaceChildren(alerta("Tu rol no tiene vistas disponibles.", "warn")); return; }
  if (vista.id !== id) { history.replaceState(null, "", `#/${vista.id}`); }
  pintarNav();
  const catNombre = vista.id === "bonos"
    ? (estado.bonosCatalogo?.categorias || []).find((c) => c.id === (estado.bonosCatId || "viales"))?.nombre
    : vista.id === "ciber"
      ? (estado.ciberCatalogo?.categorias || []).find((c) => c.id === (estado.ciberCatId || "lenguajes"))?.nombre
      : null;
  tituloEl.textContent = catNombre ? `Bonos · ${catNombre}` : vista.texto;
  document.title = `${vista.texto} · Agente-Web Scraping`;
  if (typeof limpiezaActual === "function") limpiezaActual();
  limpiezaActual = null;
  const turno = ++navegacion;
  const cont = h("div", { class: "vista" });
  contenido.replaceChildren(cont);
  contenido.scrollTop = 0;
  try {
    const modulo = await vista.cargar();
    if (turno !== navegacion) return;
    limpiezaActual = await modulo.render(cont);
  } catch (e) {
    if (turno === navegacion) cont.replaceChildren(errorCaja(e, enrutar));
  }
}

window.addEventListener("hashchange", enrutar);
window.addEventListener("sesion-vencida", () => {
  if (!estado.sesion) return;            // al arrancar con un token viejo no hace falta avisar
  toast("Tu sesión venció (el servidor se reinició). Ingresa de nuevo.", "info");
  estado.sesion = null;
  clearInterval(intervaloServicios);
  pantallaIngreso();
});

// ------------------------------------------------------------------ arranque
(async () => {
  const guardada = sesion.get();
  if (guardada && guardada.token) {
    try {
      const s = await get("/api/sesion");
      estado.sesion = { ...guardada, ...s };
      montarApp();
      return;
    } catch { sesion.limpiar(); }
  }
  pantallaIngreso();
})();
