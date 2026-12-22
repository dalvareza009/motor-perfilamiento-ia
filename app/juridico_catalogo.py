"""Catálogo editable de Scraping Jurídico (aparte de los otros scrapings).

Fuentes oficiales de consulta normativa (las del documento «Links de
consulta normativa») + palabras clave editables. Todo queda en
configuracion/juridico/catalogo.json y se reutiliza en cada
corrida. Desde el visual Jurídico se pueden añadir/eliminar links,
activar/desactivar fuentes y editar palabras clave (globales y por
compañía: Global Seguros, CICOL, GICOL).

Ojo anualidades: varias entidades dividen sus novedades por año y
cambian la URL cada año (p. ej. «...-2026/»). Esas fuentes van marcadas
con ``es_anual=True`` para recordar actualizarlas periódicamente.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RUTA = RAIZ / "configuracion" / "juridico" / "catalogo.json"
_RUTA_ANTERIOR = RAIZ / "resultados_juridico" / "catalogo_juridico.json"
_LOCK = threading.Lock()

COMPANIAS = ("Global Seguros", "CICOL", "GICOL")


def _slug(texto):
    s = re.sub(r"[^a-z0-9]+", "-", (texto or "").casefold()).strip("-")
    return s[:48] or "fuente"


def _f(entidad, tipo, nombre, url, es_anual=False, notas=""):
    return {"id": _slug(f"{entidad}-{nombre}"), "entidad": entidad, "tipo": tipo,
            "nombre": nombre, "url": url, "activa": True,
            "es_anual": bool(es_anual), "notas": notas}


def _semilla():
    fuentes = [
        # --- Superintendencia Financiera ---
        _f("Superintendencia Financiera", "expedida", "Circulares externas 2026",
           "https://www.superfinanciera.gov.co/publicaciones/10115974/circulares-externas-2026/", True),
        _f("Superintendencia Financiera", "expedida", "Resoluciones 2026",
           "https://www.superfinanciera.gov.co/publicaciones/10115976/resoluciones-2026/", True),
        _f("Superintendencia Financiera", "expedida", "Cartas circulares 2026",
           "https://www.superfinanciera.gov.co/publicaciones/10115975/cartas-circulares-2026/", True),
        _f("Superintendencia Financiera", "proyecto", "Proyectos de norma",
           "https://www.superfinanciera.gov.co/publicaciones/10082380/normativaproyectos-de-normatividadproyectos-de-norma-10082380/"),
        # --- Superintendencia de Sociedades ---
        _f("Superintendencia de Sociedades", "expedida", "Circulares",
           "https://www.supersociedades.gov.co/web/nuestra-entidad/normativa?id=1256465"),
        _f("Superintendencia de Sociedades", "expedida", "Resoluciones",
           "https://www.supersociedades.gov.co/web/nuestra-entidad/normativa?id=1256464"),
        _f("Superintendencia de Sociedades", "proyecto", "Proyectos de normativa",
           "https://www.supersociedades.gov.co/web/nuestra-entidad/proyectos-de-normativa"),
        # --- Superintendencia de Industria y Comercio ---
        _f("Superintendencia de Industria y Comercio", "expedida", "Normativa aplicable",
           "https://sedeelectronica.sic.gov.co/transparencia/normativa/normativa-de-la-entidad/normativa-aplicable"),
        _f("Superintendencia de Industria y Comercio", "proyecto", "Proyectos normativos para comentarios",
           "https://sedeelectronica.sic.gov.co/transparencia/normativa/proyectos-normas-para-comentarios/proyectos-normativos"),
        # --- Presidencia ---
        _f("Presidencia", "expedida", "Decretos 2026",
           "https://dapre.presidencia.gov.co/normativa/decretos-2026/decretos-julio-2026", True,
           "La URL cambia por mes/año: actualizar periódicamente."),
        _f("Presidencia", "expedida", "Leyes", "https://dapre.presidencia.gov.co/normativa/leyes"),
        _f("Presidencia", "expedida", "Actos legislativos",
           "https://dapre.presidencia.gov.co/normativa/actos-legislativos"),
        # --- DIAN ---
        _f("DIAN", "expedida", "Resoluciones", "https://www.dian.gov.co/normatividad/Paginas/Resoluciones.aspx"),
        _f("DIAN", "expedida", "Circulares", "https://www.dian.gov.co/normatividad/Paginas/Circulares.aspx"),
        # --- Congreso ---
        _f("Senado", "expedida", "Leyes", "https://leyes.senado.gov.co/"),
        _f("Senado", "proyecto", "Proyectos de ley", "https://leyes.senado.gov.co/#pdly"),
        _f("Cámara de Representantes", "proyecto", "Proyectos de ley",
           "https://www.camara.gov.co/proyectos-de-ley/"),
        # --- Ministerio de Comercio, Industria y Turismo ---
        _f("Ministerio de Comercio", "expedida", "Decretos", "https://www.mincit.gov.co/normatividad/decretos"),
        _f("Ministerio de Comercio", "expedida", "Circulares", "https://www.mincit.gov.co/normatividad/circulares"),
        _f("Ministerio de Comercio", "expedida", "Resoluciones", "https://www.mincit.gov.co/normatividad/resoluciones"),
        _f("Ministerio de Comercio", "proyecto", "Proyectos de normatividad",
           "https://www.mincit.gov.co/normatividad/proyectos-de-normatividad"),
        # --- Ministerio de Educación ---
        _f("Ministerio de Educación", "expedida", "Decretos (Normograma)",
           "https://normograma.info/men/compilacion/compilacion/cndsed_presidencia_republica.html"),
        _f("Ministerio de Educación", "expedida", "Circulares (Normograma)",
           "https://normograma.info/men/compilacion/compilacion/cndsec_ministerio_educacion_nacional.html"),
        _f("Ministerio de Educación", "expedida", "Resoluciones (Normograma)",
           "https://normograma.info/men/compilacion/compilacion/cndser_ministerio_educacion_nacional.html"),
        _f("Ministerio de Educación", "proyecto", "Proyectos de normatividad",
           "https://www.mineducacion.gov.co/1780/w3-multipropertyvalues-49843-69916.html#data=%7B%22orfilter%22:%2249870%22,%22page%22:1%7D"),
        # --- Ministerio de Hacienda ---
        _f("Ministerio de Hacienda", "expedida", "Decretos 2026",
           "https://www.minhacienda.gov.co/decretos-2026", True),
        _f("Ministerio de Hacienda", "expedida", "Resoluciones y circulares 2026",
           "https://www.minhacienda.gov.co/resoluciones-2026/-/document_library/rcan/view/2968037?p_r_p_resetCur=false&_com_liferay_document_library_web_portlet_DLPortlet_INSTANCE_rcan_folderId=2968037&_com_liferay_document_library_web_portlet_DLPortlet_INSTANCE_rcan_navigation=home&_com_liferay_document_library_web_portlet_DLPortlet_INSTANCE_rcan_orderByCol=creationDate&_com_liferay_document_library_web_portlet_DLPortlet_INSTANCE_rcan_orderByType=desc&_com_liferay_document_library_web_portlet_DLPortlet_INSTANCE_rcan_deltaEntry=20&_com_liferay_document_library_web_portlet_DLPortlet_INSTANCE_rcan_curEntry=1", True),
        _f("Ministerio de Hacienda", "proyecto", "Proyectos de decretos 2026",
           "https://www.minhacienda.gov.co/normativa/proyectos-de-decretos/2026", True),
        _f("Ministerio de Hacienda", "proyecto", "Proyectos de resolución y circulares 2026",
           "https://www.minhacienda.gov.co/normativa/proyectos-de-resolucion-circulares/2026", True),
        # --- Ministerio de Salud ---
        _f("Ministerio de Salud", "expedida", "Decretos",
           "https://www.minsalud.gov.co/Normativa/Paginas/Norm_Decretos.aspx"),
        _f("Ministerio de Salud", "expedida", "Circulares",
           "https://www.minsalud.gov.co/Normativa/Paginas/Norm_Circulares.aspx"),
        _f("Ministerio de Salud", "expedida", "Resoluciones",
           "https://www.minsalud.gov.co/Normativa/Paginas/Norm_Resoluciones.aspx"),
        _f("Ministerio de Salud", "proyecto", "Proyectos de actos administrativos",
           "https://www.minsalud.gov.co/Normativa/Paginas/proyectos-actos-administrativos.aspx"),
        # --- Ministerio TIC / Trabajo ---
        _f("Ministerio TIC", "expedida", "Compilación normativa sector TIC",
           "https://normograma.mintic.gov.co/mintic/compilacion/compilacion_normativa_sector_tic.html"),
        _f("Ministerio del Trabajo", "expedida", "Marco legal",
           "https://www.mintrabajo.gov.co/web/guest/marco-legal"),
    ]
    return {
        "version": 1,
        "palabras_clave_globales": [],
        "palabras_clave_compania": {"Global Seguros": [], "CICOL": [], "GICOL": []},
        "fuentes": fuentes,
    }


def leer():
    if not RUTA.is_file() and _RUTA_ANTERIOR.is_file():
        RUTA.parent.mkdir(parents=True, exist_ok=True)
        RUTA.write_text(_RUTA_ANTERIOR.read_text(encoding="utf-8"), encoding="utf-8")
    try:
        datos = json.loads(RUTA.read_text(encoding="utf-8"))
        if isinstance(datos, dict) and datos.get("fuentes"):
            datos.setdefault("palabras_clave_globales", [])
            pk = datos.setdefault("palabras_clave_compania", {})
            for c in COMPANIAS:
                pk.setdefault(c, [])
            return datos
    except (OSError, json.JSONDecodeError):
        pass
    datos = _semilla()
    guardar(datos)
    return datos


def guardar(datos):
    with _LOCK:
        RUTA.parent.mkdir(parents=True, exist_ok=True)
        tmp = RUTA.with_suffix(".tmp")
        tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(RUTA)
    return datos


def vista():
    return leer()


def fuentes_activas():
    return [f for f in leer()["fuentes"] if f.get("activa", True)]


def upsert_fuente(entidad, tipo, nombre, url, es_anual=False, notas=""):
    url = (url or "").strip()
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("La URL debe empezar por http:// o https://")
    if not (nombre or "").strip():
        raise ValueError("El nombre de la fuente es obligatorio.")
    datos = leer()
    fid = _slug(f"{entidad}-{nombre}")
    nuevo = {"id": fid, "entidad": (entidad or "Otra entidad").strip(),
             "tipo": tipo if tipo in ("proyecto", "expedida") else "expedida",
             "nombre": nombre.strip(), "url": url, "activa": True,
             "es_anual": bool(es_anual), "notas": (notas or "").strip()}
    for i, f in enumerate(datos["fuentes"]):
        if f["id"] == fid or f["url"] == url:
            nuevo["activa"] = f.get("activa", True)
            datos["fuentes"][i] = nuevo
            return guardar(datos)
    datos["fuentes"].append(nuevo)
    return guardar(datos)


def eliminar_fuente(fid):
    datos = leer()
    antes = len(datos["fuentes"])
    datos["fuentes"] = [f for f in datos["fuentes"] if f["id"] != fid]
    if len(datos["fuentes"]) == antes:
        raise ValueError("No existe esa fuente.")
    return guardar(datos)


def activar_fuente(fid, activa):
    datos = leer()
    for f in datos["fuentes"]:
        if f["id"] == fid:
            f["activa"] = bool(activa)
            return guardar(datos)
    raise ValueError("No existe esa fuente.")


def agregar_palabra_clave(texto, alcance="global", compania=None):
    texto = (texto or "").strip()
    if not texto:
        raise ValueError("La palabra clave no puede estar vacía.")
    datos = leer()
    if alcance == "global":
        if texto not in datos["palabras_clave_globales"]:
            datos["palabras_clave_globales"].append(texto)
        return guardar(datos)
    if compania not in COMPANIAS:
        raise ValueError(f"Compañía inválida. Opciones: {', '.join(COMPANIAS)}.")
    lista = datos["palabras_clave_compania"].setdefault(compania, [])
    if texto not in lista:
        lista.append(texto)
    return guardar(datos)


def quitar_palabra_clave(texto, alcance="global", compania=None):
    datos = leer()
    if alcance == "global":
        datos["palabras_clave_globales"] = [
            k for k in datos["palabras_clave_globales"] if k != texto]
        return guardar(datos)
    if compania in COMPANIAS:
        lista = datos["palabras_clave_compania"].get(compania, [])
        datos["palabras_clave_compania"][compania] = [k for k in lista if k != texto]
    return guardar(datos)
