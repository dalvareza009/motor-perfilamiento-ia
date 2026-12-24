"""Motor de ciberseguridad: vulnerabilidades que pueden afectar a la compañía.

Fuentes verídicas (sin Google), editables en Ciberseguridad:
  - NVD (NIST) API 2.0: CVE publicados en la ventana.
  - CVE.org: registro oficial de CVE recién publicados.
  - CISA KEV: catálogo de vulnerabilidades explotadas conocidas (JSON).
  - Boletines RSS de CISA (advisories) que mencionen los recursos vigilados.
  - Páginas añadidas a mano: se abren y se cruzan con los recursos vigilados.

Por cada recurso del catálogo (PHP, Python, Java, R, Angular, Linux,
Windows, NGINX, IIS, VMware, SQL Server, Sybase, AWS, Azure…) se cruza
el CVE con sus términos + palabras clave editables. No se afirma que la
compañía ESTÉ afectada sin versión: se marca "confirmar versión" y el
nivel de peligro (KEV y/o CVSS). El Excel acumulativo replica el formato
de Gestion_Vulnerabilidades_Boletines_Externos.xlsx (Registro 22 col.,
ANS por criticidad) y se actualiza en cada corrida sin duplicar CVE.
"""
from __future__ import annotations

import json
import re
import subprocess
import unicodedata
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

import requests

try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

try:
    from app import bonos_correo, ciber_catalogo, ciber_destinatarios, ciber_fuentes, correo_estilo
except ImportError:  # ejecución directa
    import bonos_correo  # type: ignore
    import ciber_catalogo  # type: ignore
    import ciber_destinatarios  # type: ignore
    import ciber_fuentes  # type: ignore
    import correo_estilo  # type: ignore

COLOMBIA = timezone(timedelta(hours=-5))
RAIZ = Path(__file__).resolve().parents[1]
CARPETA = RAIZ / "resultados_ciberseguridad"
EXCEL_ACUM = CARPETA / "Gestion_Vulnerabilidades_Boletines_Externos.xlsx"
_ULTIMO = CARPETA / "ultimo.json"

NVD_URL = ciber_fuentes.NVD_API
KEV_URL = ciber_fuentes.KEV_JSON
CVE_API = ciber_fuentes.CVE_API
UA = {"User-Agent": "GlobalSeguros-MonitorCiber/1.0", "Accept": "application/json"}
CVE_TOPE = 800


def fuentes_guardadas():
    return ciber_fuentes.leer()["fuentes"]


def _fuente_activa(consulta):
    for f in ciber_fuentes.activas():
        if f.get("consulta") == consulta:
            return f
    return None

COLUMNAS_REGISTRO = [
    "N°", "Fecha de detección", "Fuente", "Código CVE", "CVSS (0–10)", "Criticidad",
    "Sistemas / activos afectados", "Activo crítico", "Vector de ataque utilizado",
    "Existe parche a la fecha", "Controles recomendados", "Controles compensatorios",
    "Estado", "Responsable", "Días máx. remediación (ANS)", "Fecha límite remediación",
    "Fecha compromiso", "Fecha de cierre / remediación", "Cumplimiento ANS",
    "Días abiertos", "Justificación / Plan de acción / Riesgo residual", "Nota",
]

ANS_DIAS = {"Crítica": 15, "Alta": 30, "Media": 60, "Baja": 90, "Sin datos": 90}


def _norm(texto):
    t = unicodedata.normalize("NFKD", (texto or "").casefold())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in t if not unicodedata.combining(c))))


def _contiene(texto_norm, termino):
    """Coincidencia por palabra/frase completa (tokens), no subcadena.

    Evita que 'PHP' capture phpMyAdmin u otros productos que solo lo
    mencionan de paso, y que 'Java' capture JavaScript.
    """
    t = _norm(termino)
    if not t:
        return False
    return f" {t} " in f" {texto_norm} "


def criticidad_de(cvss):
    try:
        v = float(cvss)
    except (TypeError, ValueError):
        return "Sin datos"
    if v >= 9:
        return "Crítica"
    if v >= 7:
        return "Alta"
    if v >= 4:
        return "Media"
    if v > 0:
        return "Baja"
    return "Sin datos"


# ------------------------------------------------------------------ fuentes
def _get_json(url, timeout=60, **kw):
    r = requests.get(url, headers=UA, timeout=timeout, **kw)
    r.raise_for_status()
    return r.json()


def descargar_kev(url=None):
    datos = _get_json(url or KEV_URL, timeout=90)
    out = {}
    for v in datos.get("vulnerabilities") or []:
        cve = (v.get("cveID") or "").strip()
        if cve:
            out[cve] = v
    return out


def descargar_nvd(inicio_dt, fin_dt, url=None):
    """Todos los CVE publicados en la ventana (paginado), sin keyword: se cruza local."""
    fmt = "%Y-%m-%dT%H:%M:%S.000"
    base = url or NVD_URL
    cves, start, total = [], 0, None
    while total is None or start < total:
        params = {
            "pubStartDate": inicio_dt.strftime(fmt), "pubEndDate": fin_dt.strftime(fmt),
            "resultsPerPage": 2000, "startIndex": start,
        }
        datos = _get_json(base, timeout=120, params=params)
        total = int(datos.get("totalResults") or 0)
        lote = datos.get("vulnerabilities") or []
        if not lote:
            break
        cves.extend(lote)
        start += len(lote)
        print(f"  NVD: {len(cves)}/{total} CVE de la ventana…")
        if len(lote) < 2000:
            break
    return cves


def descargar_boletines(inicio, fin, terminos_norm, fuentes=None):
    """RSS activos: ítems en ventana que mencionen algún término vigilado."""
    hallazgos, estado = [], []
    pares = fuentes if fuentes is not None else [
        (f["nombre"], f.get("url_consulta") or f["url"])
        for f in ciber_fuentes.activas() if f.get("consulta") == "rss"
    ]
    for nombre, url in pares:
        try:
            r = requests.get(url, headers=UA, timeout=60)
            r.raise_for_status()
            raiz = ET.fromstring(r.content)
            items = raiz.findall(".//item")
            n = 0
            for it in items:
                titulo = " ".join((it.findtext("title") or "").split())
                link = " ".join((it.findtext("link") or "").split())
                fecha_txt = it.findtext("pubDate") or ""
                try:
                    fh = datetime.strptime(fecha_txt[:25].strip(), "%a, %d %b %Y %H:%M:%S").date()
                except ValueError:
                    fh = None
                if fh and not (inicio <= fh <= fin):
                    continue
                tn = _norm(titulo)
                hits = [t for t in terminos_norm if _contiene(tn, t)]
                if not hits:
                    continue
                hallazgos.append({"fuente": nombre, "titulo": titulo, "enlace": link,
                                  "fecha": str(fh or ""), "terminos": hits})
                n += 1
            estado.append({"fuente": nombre, "estado": "OK", "resultados": len(items), "relevantes": n})
        except Exception as e:
            estado.append({"fuente": nombre, "estado": f"ERROR {type(e).__name__}: {e}",
                           "resultados": 0, "relevantes": 0})
    return hallazgos, estado


def _extraer_cve(item):
    c = item.get("cve") or {}
    desc = ""
    for d in c.get("descriptions") or []:
        if d.get("lang") == "en":
            desc = d.get("value") or ""
            break
    if not desc and c.get("descriptions"):
        desc = c["descriptions"][0].get("value") or ""
    cvss, vector = None, ""
    for m in c.get("metrics") or {}:
        for entrada in (c.get("metrics") or {}).get(m) or []:
            data = entrada.get("cvssData") or {}
            if data.get("baseScore") is not None:
                cvss, vector = data.get("baseScore"), data.get("vectorString") or ""
                break
        if cvss is not None:
            break
    refs = [r.get("url") or "" for r in c.get("references") or []]
    tags = set()
    for r in c.get("references") or []:
        for t in r.get("tags") or []:
            tags.add(str(t).casefold())
    afectados = []

    def _rec_nodos(nodos):
        for node in nodos or []:
            for m in node.get("cpeMatch") or []:
                crit = m.get("criteria") or ""
                if crit:
                    afectados.append(crit)
            _rec_nodos(node.get("children") or [])

    for conf in c.get("configurations") or []:
        _rec_nodos(conf.get("nodes") or [])
    publicado = (c.get("published") or "")[:10]
    return {
        "cve": c.get("id") or "", "descripcion": desc, "cvss": cvss, "vector": vector,
        "referencias": refs, "tags": tags, "afectados_cpe": afectados[:6],
        "publicado": publicado, "publicado_en": c.get("published") or "",
    }


def _cvss_de_metricas(metricas):
    cvss, vector = None, ""
    for bloque in metricas or []:
        if not isinstance(bloque, dict):
            continue
        for clave in ("cvssV3_1", "cvssV3_0", "cvssV4_0", "cvssV2_0"):
            data = bloque.get(clave) or {}
            if data.get("baseScore") is not None:
                return data.get("baseScore"), data.get("vectorString") or ""
    return cvss, vector


def extraer_cve_org(registro):
    """Ficha oficial CVE JSON 5.x (CVE.org / CVE Services)."""
    meta = registro.get("cveMetadata") or {}
    if str(meta.get("state") or "").upper() == "REJECTED":
        return None
    cna = ((registro.get("containers") or {}).get("cna") or {})
    desc = ""
    for d in cna.get("descriptions") or []:
        if d.get("lang") in ("en", "en-US") or not desc:
            desc = d.get("value") or desc
            if d.get("lang") in ("en", "en-US"):
                break
    afectados = []
    for a in cna.get("affected") or []:
        partes = [a.get("vendor") or "", a.get("product") or ""]
        for v in a.get("versions") or []:
            if str(v.get("status") or "").casefold() == "affected":
                partes.append(v.get("version") or "")
        texto = " ".join(p for p in partes if p and p not in ("n/a", "N/A"))
        if texto:
            afectados.append(texto)
    cvss, vector = _cvss_de_metricas(cna.get("metrics"))
    if cvss is None:
        for adp in (registro.get("containers") or {}).get("adp") or []:
            cvss, vector = _cvss_de_metricas(adp.get("metrics"))
            if cvss is not None:
                break
    refs = [r.get("url") or "" for r in cna.get("references") or [] if r.get("url")]
    publicado_en = meta.get("datePublished") or meta.get("dateUpdated") or ""
    cve = meta.get("cveId") or ""
    return {
        "cve": cve, "descripcion": desc, "cvss": cvss, "vector": vector,
        "referencias": refs, "tags": set(), "afectados_cpe": afectados[:8],
        "publicado": publicado_en[:10], "publicado_en": publicado_en,
        "enlace": f"https://www.cve.org/CVERecord?id={cve}" if cve else "",
    }


def _hits_recurso(info, terminos):
    """El término debe ser el producto afectado, no una mención de paso."""
    texto_cpe = _norm(" ".join(info.get("afectados_cpe") or []))
    texto_desc = _norm(info.get("descripcion") or "")
    hits = [t for t in terminos if _contiene(texto_cpe, t)]
    if hits or info.get("afectados_cpe"):
        return hits
    def _es_producto_version(t):
        tn = _norm(t)
        if not tn or not _contiene(texto_desc, t):
            return False
        return bool(re.search(
            rf"\b{re.escape(tn)}\s+(before\s+)?\d|"
            rf"\b{re.escape(tn)}\s+versions?\b|"
            rf"\bin\s+{re.escape(tn)}\s+before\b|"
            rf"\b{re.escape(tn)}\s+is vulnerable\b",
            texto_desc))
    return [t for t in terminos if _es_producto_version(t)]


def _parse_iso(texto):
    try:
        dt = datetime.fromisoformat(str(texto or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _ids_cve_org(delta, inicio_dt, fin_dt):
    """CVE nuevos del registro oficial cuya fecha cae en la franja."""
    vistos, salida = set(), []
    ini = inicio_dt.astimezone(timezone.utc)
    fin = fin_dt.astimezone(timezone.utc)
    for bloque in delta or []:
        ft = _parse_iso(bloque.get("fetchTime"))
        if ft and ft < ini - timedelta(hours=6):
            continue
        for item in bloque.get("new") or []:
            cve = (item.get("cveId") or "").strip()
            if not cve or cve in vistos:
                continue
            fh = _parse_iso(item.get("dateUpdated")) or ft
            if fh and not (ini <= fh <= fin):
                continue
            vistos.add(cve)
            salida.append(item)
    salida.sort(key=lambda x: x.get("dateUpdated") or "", reverse=True)
    return salida


def _bajar_ficha_cve(item):
    cve = item.get("cveId") or ""
    try:
        return extraer_cve_org(_get_json(CVE_API + cve, timeout=30))
    except Exception:
        enlace = item.get("githubLink") or ""
        if not enlace:
            raise
        return extraer_cve_org(_get_json(enlace, timeout=30))


def descargar_cve_org(inicio_dt, fin_dt, url_delta=None):
    """CVE nuevos publicados en CVE.org dentro de la franja."""
    delta = _get_json(url_delta or ciber_fuentes.CVE_DELTA, timeout=90)
    if isinstance(delta, dict):
        delta = [delta]
    candidatos = _ids_cve_org(delta, inicio_dt, fin_dt)
    recorte = candidatos[:CVE_TOPE]
    fichas, errores = [], 0
    if recorte:
        with ThreadPoolExecutor(max_workers=8) as pool:
            futuros = {pool.submit(_bajar_ficha_cve, item): item for item in recorte}
            for fut in as_completed(futuros):
                try:
                    info = fut.result()
                except Exception:
                    errores += 1
                    continue
                if info and info.get("cve"):
                    fichas.append(info)
    return fichas, {
        "candidatos": len(candidatos), "leidos": len(fichas), "errores": errores,
        "tope": len(candidatos) > CVE_TOPE,
    }


def descargar_pagina(fuente, terminos):
    """Abre una página añadida a mano y arma boletines si menciona un recurso."""
    url = fuente.get("url_consulta") or fuente.get("url")
    r = requests.get(url, headers={**UA, "Accept": "*/*"}, timeout=45)
    r.raise_for_status()
    tipo = (r.headers.get("content-type") or "").casefold()
    texto = r.text or ""
    hallazgos = []
    if "xml" in tipo or texto.lstrip().startswith("<"):
        try:
            raiz = ET.fromstring(r.content)
            items = raiz.findall(".//item") or raiz.findall(".//{http://www.w3.org/2005/Atom}entry")
            for it in items:
                titulo = " ".join((it.findtext("title") or it.findtext("{http://www.w3.org/2005/Atom}title") or "").split())
                link = " ".join((it.findtext("link") or "").split())
                if not link:
                    nodo = it.find("{http://www.w3.org/2005/Atom}link")
                    link = (nodo.get("href") if nodo is not None else "") or url
                tn = _norm(titulo)
                hits = [t for t in terminos if _contiene(tn, t)]
                if hits:
                    hallazgos.append({"fuente": fuente["nombre"], "titulo": titulo or fuente["nombre"],
                                      "enlace": link, "fecha": "", "terminos": hits})
            return hallazgos, len(items)
        except ET.ParseError:
            pass
    plano = _norm(re.sub(r"<[^>]+>", " ", texto))
    hits = [t for t in terminos if _contiene(plano, t)]
    if hits:
        hallazgos.append({"fuente": fuente["nombre"], "titulo": f"Mención en {fuente['nombre']}",
                          "enlace": fuente.get("url") or url, "fecha": "", "terminos": hits})
    return hallazgos, 1 if texto else 0


def _terminos_recurso(cat, recurso, globales):
    terminos, vistos = [], set()
    for t in (*(recurso.get("terminos") or []), *(recurso.get("palabras_clave") or []),
              *(cat.get("palabras_clave") or []), *globales):
        n = _norm(t)
        if n and n not in vistos:
            vistos.add(n)
            terminos.append(t)
    return terminos


# ------------------------------------------------------------------ Excel
def _leer_registro_existente(wb):
    claves = set()
    if "Registro" not in wb.sheetnames:
        return claves, 4
    ws = wb["Registro"]
    for fila in ws.iter_rows(min_row=5, values_only=True):
        if not fila or len(fila) < 7:
            continue
        cve = str(fila[3] or "").strip()
        sist = str(fila[6] or "").strip()
        if cve:
            claves.add((cve, sist))
    return claves, ws.max_row


def _escribir_excel(resumen, nuevos, por_recurso, boletines, consultas):
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    CARPETA.mkdir(parents=True, exist_ok=True)
    if EXCEL_ACUM.is_file():
        wb = openpyxl.load_workbook(EXCEL_ACUM)
    else:
        wb = openpyxl.Workbook()
    claves, _ = _leer_registro_existente(wb) if "Registro" in wb.sheetnames else (set(), 4)

    # --- Registro (mismo formato que la plantilla) ---
    if "Registro" not in wb.sheetnames:
        ws = wb.active
        ws.title = "Registro"
        ws["A1"] = "Registro de Vulnerabilidades – Fuentes Externas (Boletines SOC / NVD / CISA)"
        ws["A2"] = "Alineado a GS-ITD-INS-047 · Actualizado automáticamente por el monitor de ciberseguridad"
        for j, col in enumerate(COLUMNAS_REGISTRO, start=1):
            c = ws.cell(row=4, column=j, value=col)
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1F4E79")
            c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.freeze_panes = "A5"
    ws = wb["Registro"]
    hoy = date.today()
    fila = ws.max_row
    # max_row puede contar celdas con estilo; buscar última fila con CVE
    while fila >= 5 and not ws.cell(row=fila, column=4).value:
        fila -= 1
    if fila < 4:
        fila = 4
    agregados = 0
    for h in nuevos:
        clave = (h["cve"], h["sistemas"])
        if clave in claves:
            continue
        claves.add(clave)
        fila += 1
        nro = fila - 4
        det = h["fecha_deteccion"]
        try:
            det_d = date.fromisoformat(det)
        except ValueError:
            det_d = hoy
        dias_ans = ANS_DIAS.get(h["criticidad"], 90)
        limite = det_d + timedelta(days=dias_ans)
        valores = [
            nro, det, h["fuente"], h["cve"], h["cvss"], h["criticidad"], h["sistemas"],
            "Sí" if h["critico"] else "No", h["vector"] or "Ver boletín (enlace en Nota)",
            h["parche"], h["controles"], h["compensatorios"], "Identificada",
            h["responsable"], dias_ans, str(limite), "", "",
            "Vencida" if limite < hoy else "En plazo", (hoy - det_d).days,
            h["justificacion"], h["nota"],
        ]
        for j, v in enumerate(valores, start=1):
            c = ws.cell(row=fila, column=j, value=v)
            c.alignment = Alignment(wrap_text=True, vertical="top")
        agregados += 1
    for j, ancho in enumerate([6, 13, 16, 16, 9, 10, 42, 9, 30, 11, 42, 36, 16, 20, 11, 13, 13, 13, 12, 9, 46, 30], start=1):
        ws.column_dimensions[get_column_letter(j)].width = ancho

    # --- Tablero KPI (recalculado desde Registro) ---
    if "Tablero KPI" in wb.sheetnames:
        del wb["Tablero KPI"]
    kpi = wb.create_sheet("Tablero KPI", 0)
    total = abiertas = criticas = vencidas = cerradas = cerradas_plazo = 0
    for f in ws.iter_rows(min_row=5, values_only=True):
        if not f or not str(f[3] or "").strip():
            continue
        total += 1
        estado = str(f[12] or "")
        if estado in ("Cerrada", "Remediada"):
            cerradas += 1
            if str(f[18] or "") == "Cumplida en plazo":
                cerradas_plazo += 1
        else:
            abiertas += 1
        if str(f[5] or "") == "Crítica":
            criticas += 1
        if str(f[18] or "") == "Vencida":
            vencidas += 1
    kpi["B1"] = "Tablero de KPIs – Gestión de Vulnerabilidades Boletines Externos"
    kpi["B1"].font = Font(bold=True, size=13)
    kpi["B2"] = (f"Actualización automática · Scraping hecho el: {resumen.get('fecha_scraping', resumen['generado_en'])} "
                 f"· Franja consultada: {resumen.get('desde', resumen['inicio'])} a {resumen.get('hasta', resumen['fin'])} "
                 f"· Nuevas en esta ejecución: {agregados}")
    filas_kpi = [
        ("TOTAL VULNERABILIDADES", total), ("ABIERTAS (EN GESTIÓN)", abiertas),
        ("% REMEDIADAS / CERRADAS", round(cerradas / total, 4) if total else 0),
        ("CRÍTICAS (CVSS 9.0-10)", criticas), ("VENCIDAS (ANS INCUMPLIDO)", vencidas),
        ("% CERRADAS EN PLAZO (ANS)", round(cerradas_plazo / cerradas, 4) if cerradas else 0),
        ("EN PELIGRO ahora (KEV o crítica nueva)", resumen["en_peligro"]),
        ("Hallazgos nuevos esta ejecución", agregados),
        ("Boletines relevantes esta ejecución", len(boletines)),
    ]
    r = 4
    for etiqueta, valor in filas_kpi:
        kpi.cell(row=r, column=2, value=etiqueta).font = Font(bold=True)
        kpi.cell(row=r, column=3, value=valor)
        r += 1
    kpi.column_dimensions["B"].width = 42
    kpi.column_dimensions["C"].width = 18

    # --- Hojas de la corrida (se reemplazan) ---
    def hoja(nombre, columnas, filas, anchos):
        if nombre in wb.sheetnames:
            del wb[nombre]
        s = wb.create_sheet(nombre)
        for j, col in enumerate(columnas, start=1):
            c = s.cell(row=1, column=j, value=col)
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="548235")
        for i, f in enumerate(filas, start=2):
            for j, v in enumerate(f, start=1):
                c = s.cell(row=i, column=j, value=v)
                c.alignment = Alignment(wrap_text=True, vertical="top")
        for j, a in enumerate(anchos, start=1):
            s.column_dimensions[get_column_letter(j)].width = a
        s.freeze_panes = "A2"
        return s

    for vieja in ("Resumen_corrida", "Hallazgos_corrida"):
        if vieja in wb.sheetnames:
            del wb[vieja]
    hoja("Resumen_ejecucion",
         ["Recurso", "Categoría", "Nivel de peligro", "Nuevos", "Críticas", "En KEV", "Detalle"],
         [[p["nombre"], p["categoria"], p["nivel"], p["nuevos"], p["criticas"], p["kev"], p["detalle"]]
          for p in por_recurso],
         [26, 24, 16, 9, 9, 9, 70])
    hoja("Hallazgos_ejecucion",
         ["CVE", "Recurso", "Fecha de publicación", "Fecha del scraping", "Fuente",
          "Criticidad", "CVSS", "En KEV (explotación activa)", "Enlace"],
         [[hl["cve"], hl.get("_recurso", ""), hl.get("fecha_publicacion") or hl["fecha_deteccion"],
           hl.get("fecha_scraping") or resumen.get("fecha_scraping", ""), hl["fuente"],
           hl["criticidad"], hl["cvss"], "Sí" if hl.get("_kev") else "No", hl["nota"]]
          for hl in nuevos],
         [18, 16, 18, 18, 26, 12, 8, 16, 52])
    hoja("Alertas_boletines",
         ["Fuente", "Fecha", "Título", "Términos", "Enlace"],
         [[b["fuente"], b["fecha"], b["titulo"], ", ".join(b["terminos"]), b["enlace"]] for b in boletines],
         [20, 12, 70, 26, 50])
    hoja("Consultas",
         ["Fuente / Recurso", "Estado", "Resultados", "Relevantes", "Detalle"],
         [[c.get("fuente", ""), c.get("estado", ""), c.get("resultados", 0), c.get("relevantes", 0),
           c.get("detalle", "")] for c in consultas],
         [28, 34, 12, 12, 60])
    hoja("Fuentes",
         ["Fuente", "Página a consultar", "Qué trae", "Tipo (Catálogos)", "Activa"],
         [[f["nombre"], f["url"], f.get("que") or "", f.get("tipo") or "",
           "Sí" if f.get("activa") else "No"] for f in fuentes_guardadas()],
         [42, 52, 52, 28, 10])
    hoja("Recursos_compania",
         ["Recurso vigilado", "Categoría", "Responsable", "Activo crítico", "Notas (consolidado / compañía)"],
         [[p["nombre"], p["categoria"], p["responsable"], "Sí" if p["critico"] else "No", p["notas"]]
          for p in por_recurso],
         [26, 24, 24, 12, 80])

    # --- Catálogos (parámetros plantilla) ---
    if "Catálogos" not in wb.sheetnames:
        cat = wb.create_sheet("Catálogos")
        cat["A1"] = "Catálogos y parámetros – alineado a GS-ITD-INS-047"
        cat["A3"], cat["B3"], cat["C3"], cat["D3"], cat["E3"] = (
            "Fuente", "Criticidad (CVSS)", "¿Existe parche?", "Estado", "Activo crítico")
        tipos = sorted({f.get("tipo") or "" for f in fuentes_guardadas() if f.get("tipo")})
        for i, v in enumerate(["Boletín de fabricante", "Base pública de vulnerabilidades (CVE/NVD)",
                               "Boletin SOC", "CSIRT / CERT", "Otra"], start=4):
            cat.cell(row=i, column=1, value=v)
        for i, v in enumerate(["Crítica", "Alta", "Media", "Baja"], start=4):
            cat.cell(row=i, column=2, value=v)
        for i, v in enumerate(["Sí", "No", "Parcial / Workaround"], start=4):
            cat.cell(row=i, column=3, value=v)
        for i, v in enumerate(["Identificada", "En análisis de aplicabilidad", "En remediación",
                               "Remediada", "Riesgo aceptado", "Cerrada"], start=4):
            cat.cell(row=i, column=4, value=v)
        cat["G3"] = "ANS – Días máx. remediación"
        for i, (sev, dias) in enumerate(ANS_DIAS.items(), start=4):
            cat.cell(row=i, column=7, value=sev)
            cat.cell(row=i, column=8, value=dias)

    wb.save(EXCEL_ACUM)
    return agregados


# ------------------------------------------------------------------ correo
def construir_html(resultado):
    """HTML del correo de Ciberseguridad con la plantilla común."""
    a = resultado["analisis"]
    recursos = a.get("por_recurso", [])
    orden = {"EN PELIGRO": 0, "REVISAR": 1}
    con_novedad = sorted((p for p in recursos if p.get("nuevos")),
                         key=lambda p: (orden.get(p.get("nivel"), 2), -p.get("kev", 0), -p.get("criticas", 0)))
    sin_novedad = [p for p in recursos if not p.get("nuevos")]
    scraping = str(resultado.get("fecha_scraping") or resultado.get("generado_en") or "").replace("T", " ")
    desde = str(resultado.get("desde") or resultado["inicio"]).replace("T", " ")
    hasta = str(resultado.get("hasta") or resultado["fin"]).replace("T", " ")
    intro = (f"<p>Se identificaron <b>{a.get('nuevos', 0)} vulnerabilidad(es)</b> que coinciden con la "
             f"tecnología vigilada, con {a.get('en_peligro', 0)} crítica(s) o con explotación activa.</p>"
             f"<p>{correo_estilo.esc(a.get('resumen_ejecutivo', ''))}</p>")
    meta = (f"Scraping hecho el {scraping} (Colombia) · Franja consultada: {desde} a {hasta} · "
            f"Fuentes: {a.get('fuente') or 'NVD + CISA KEV'} · Va adjunto el Excel de gestión.")
    bloques = [
        correo_estilo.tarjeta(
            p.get("nombre"),
            franja=[("Categoría", p.get("categoria"), False), ("Peligro", p.get("nivel"), True)],
            filas=[("Nuevos", p.get("nuevos", 0)),
                   ("Críticas", p.get("criticas", 0)),
                   ("En KEV", p.get("kev", 0)),
                   ("Detalle", p.get("detalle"))])
        for p in con_novedad]
    if sin_novedad:
        bloques.append(correo_estilo.cuadro_resumen(
            "Sin novedades en esta franja", ["Recurso", "Categoría", "Peligro"],
            [[p.get("nombre"), p.get("categoria"), p.get("nivel")] for p in sin_novedad]))
    return correo_estilo.documento(
        f"Ciberseguridad — {resultado['inicio']} a {resultado['fin']}",
        intro, meta, bloques,
        "Mensaje generado automáticamente por Scraping Ciberseguridad. «EN PELIGRO» significa que hay "
        "una vulnerabilidad crítica o con explotación activa sobre un recurso vigilado: falta confirmar "
        "la versión instalada.")


def enviar_correo_ciber(resultado):
    destino = ciber_destinatarios.destino()
    if not destino:
        return {"enviado": False, "destino": "", "transporte": bonos_correo.transporte(),
                "motivo": "Sin destinatarios activos (configúralos en Ciberseguridad → «Correo de la ejecución»)."}
    a = resultado["analisis"]
    nivel = "EN PELIGRO" if a["en_peligro"] else ("hay novedades" if a["nuevos"] else "sin novedades críticas")
    msg = EmailMessage()
    msg["Subject"] = (f"Ciberseguridad · {resultado['inicio']} a {resultado['fin']} · "
                      f"{nivel} · {a['nuevos']} nueva(s)")
    msg["From"] = (bonos_correo._get("SMTP_FROM") or bonos_correo._get("SMTP_USER")
                   or "monitor-ciber@globalseguro.co")
    msg["To"] = destino
    lineas = [f"Monitor de ciberseguridad — {resultado['inicio']} a {resultado['fin']}",
              f"Scraping hecho el: {resultado.get('fecha_scraping') or resultado.get('generado_en') or ''}",
              f"Franja consultada: {resultado.get('desde') or resultado['inicio']} a "
              f"{resultado.get('hasta') or resultado['fin']} (Colombia)", "",
              a["resumen_ejecutivo"], "", "Por recurso:"]
    for p in a["por_recurso"]:
        lineas.append(f"- {p['nombre']} · {p['nivel']}: {p['detalle']}")
    if a.get("hallazgos"):
        lineas += ["", "Hallazgos (fecha de publicación · fecha del scraping):"]
        for hl in a["hallazgos"]:
            lineas.append(f"- {hl['cve']} · {hl['recurso']} · publicado: {hl['fecha_publicacion']} "
                          f"· scraping: {hl['fecha_scraping']} · {hl['criticidad']}")
    lineas += ["", f"Excel acumulativo actualizado: {resultado['excel']}",
               "Las filas nuevas quedan en «Registro» con estado Identificada; "
               "confirmar versión instalada antes de declarar afectación."]
    msg.set_content("\n".join(lineas))
    msg.add_alternative(construir_html(resultado), subtype="html")
    ruta = Path(resultado["excel"])
    if ruta.is_file():
        msg.add_attachment(ruta.read_bytes(), maintype="application",
                           subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           filename=ruta.name)
    t = bonos_correo.transporte()
    try:
        if t in ("outlook", "auto") and bonos_correo.outlook_disponible() and bonos_correo.outlook_tiene_cuenta():
            carpeta = Path(resultado["carpeta"]); carpeta.mkdir(parents=True, exist_ok=True)
            cuerpo = carpeta / "correo_ciber.html"
            cuerpo.write_text(construir_html(resultado), encoding="utf-8")
            ps = carpeta / "correo_ciber_outlook.ps1"
            ps.write_text(correo_estilo.PS_OUTLOOK_HTML, encoding="utf-8-sig")
            args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps),
                    "-Para", destino, "-Asunto", str(msg["Subject"]), "-CuerpoHtmlArchivo", str(cuerpo)]
            if ruta.is_file():
                args += ["-Adjunto", str(ruta)]
            proc = subprocess.run(args, capture_output=True, text=True, timeout=180,
                                  encoding="utf-8", errors="replace")
            if proc.returncode == 0 and "ENVIADO" in (proc.stdout or ""):
                return {"enviado": True, "destino": destino, "transporte": "outlook",
                        "motivo": f"Correo enviado a {destino} desde Outlook, con el Excel adjunto."}
            raise RuntimeError(((proc.stderr or proc.stdout or "").strip().splitlines() or ["sin detalle"])[-1][:300])
        if not bonos_correo.configurado():
            return {"enviado": False, "destino": destino, "transporte": t,
                    "motivo": "Sin Outlook con cuenta ni SMTP configurado: correo no enviado."}
        import smtplib
        host = bonos_correo._get("SMTP_HOST")
        puerto = int(bonos_correo._get("SMTP_PORT", "587") or "587")
        with smtplib.SMTP(host, puerto, timeout=60) as smtp:
            if (bonos_correo._get("SMTP_TLS", "1").lower() not in ("0", "false", "no")):
                smtp.starttls()
            smtp.login(bonos_correo._get("SMTP_USER"), bonos_correo._get("SMTP_PASSWORD"))
            smtp.send_message(msg)
        return {"enviado": True, "destino": destino, "transporte": "smtp",
                "motivo": f"Correo enviado a {destino} con el Excel adjunto."}
    except Exception as e:
        return {"enviado": False, "destino": destino, "transporte": t,
                "motivo": f"{type(e).__name__}: {e}"}


def _parse_dt(valor):
    """ISO (fecha u fecha+hora) -> datetime con zona Colombia."""
    if not valor:
        return None
    t = str(valor).strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(t)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=COLOMBIA)
    return dt.astimezone(COLOMBIA)


# ------------------------------------------------------------------ corrida
def ejecutar(horas_ventana=24, categoria_id=None, limite_recursos=None, tarea=None,
             enviar=False, fecha_desde=None, fecha_hasta=None):
    """Corrida de scraping.

    Franja elegible: si vienen fecha_desde/fecha_hasta (fecha u hora
    exactas) se usa ese rango; si no, las últimas ``horas_ventana`` horas.
    NVD no acepta rangos de publicación mayores a 120 días.
    """
    ahora = datetime.now(COLOMBIA)
    if fecha_desde or fecha_hasta:
        inicio_dt, fin_dt = _parse_dt(fecha_desde), _parse_dt(fecha_hasta)
        if not inicio_dt or not fin_dt:
            raise ValueError("Franja incompleta: elige fecha/hora desde y hasta.")
        if fin_dt <= inicio_dt:
            raise ValueError("Franja inválida: «hasta» debe ser posterior a «desde».")
        if fin_dt - inicio_dt > timedelta(days=120):
            raise ValueError("Franja demasiado amplia: NVD permite máximo 120 días por consulta. "
                             "Parte el rango en tramos menores.")
        modo_franja = "rango"
    else:
        fin_dt = ahora
        inicio_dt = ahora - timedelta(hours=max(1, int(horas_ventana or 24)))
        modo_franja = "ultimas_horas"
    inicio, fin = inicio_dt.date(), fin_dt.date()
    carpeta = CARPETA / f"{inicio}_a_{fin}_{ahora:%Y%m%d_%H%M%S}"
    carpeta.mkdir(parents=True, exist_ok=True)
    pares = ciber_catalogo.recursos_de(categoria_id)
    if limite_recursos:
        pares = pares[: int(limite_recursos)]
    if not pares:
        raise ValueError("No hay recursos a vigilar en la categoría elegida.")
    globales = ciber_catalogo.leer().get("palabras_clave_globales") or []
    print(f"Ciberseguridad · {inicio_dt} a {fin_dt} (Colombia) · {len(pares)} recurso(s)")
    consultas = []

    fuente_kev = _fuente_activa("kev")
    print("Descargando CISA KEV…")
    if not fuente_kev:
        kev = {}
        consultas.append({"fuente": "CISA KEV", "estado": "Apagada", "resultados": 0,
                          "relevantes": 0, "detalle": "La página está desactivada."})
    else:
        url_kev = fuente_kev.get("url_consulta") or KEV_URL
        try:
            kev = descargar_kev(url_kev)
            consultas.append({"fuente": fuente_kev["nombre"], "estado": "OK", "resultados": len(kev),
                              "relevantes": 0, "detalle": url_kev})
        except Exception as e:
            kev = {}
            consultas.append({"fuente": fuente_kev["nombre"], "estado": f"ERROR {type(e).__name__}: {e}",
                              "resultados": 0, "relevantes": 0, "detalle": url_kev})
            print(f"  KEV falló: {e}")

    print("Descargando CVE de NVD en la franja elegida…")
    ini_utc = inicio_dt.astimezone(timezone.utc)
    fin_utc = fin_dt.astimezone(timezone.utc)
    fuente_nvd = _fuente_activa("nvd")
    if not fuente_nvd:
        crudos = []
        consultas.append({"fuente": "NVD", "estado": "Apagada", "resultados": 0,
                          "relevantes": 0, "detalle": "La página está desactivada."})
    else:
        try:
            crudos = descargar_nvd(ini_utc, fin_utc, fuente_nvd.get("url_consulta") or NVD_URL)
            consultas.append({"fuente": fuente_nvd["nombre"], "estado": "OK", "resultados": len(crudos),
                              "relevantes": 0,
                              "detalle": f"Publicados entre {inicio_dt:%Y-%m-%d %H:%M} y {fin_dt:%Y-%m-%d %H:%M} (Colombia)"})
        except Exception as e:
            crudos = []
            consultas.append({"fuente": fuente_nvd["nombre"], "estado": f"ERROR {type(e).__name__}: {e}",
                              "resultados": 0, "relevantes": 0, "detalle": fuente_nvd.get("url_consulta") or NVD_URL})
            print(f"  NVD falló: {e}")

    fuente_cve = _fuente_activa("cve")
    fichas_cve = []
    if not fuente_cve:
        consultas.append({"fuente": "CVE.org", "estado": "Apagada", "resultados": 0,
                          "relevantes": 0, "detalle": "La página está desactivada."})
    else:
        print("Descargando CVE nuevos de CVE.org…")
        try:
            fichas_cve, meta_cve = descargar_cve_org(
                inicio_dt, fin_dt, fuente_cve.get("url_consulta") or ciber_fuentes.CVE_DELTA)
            detalle = (f"{meta_cve['candidatos']} CVE nuevo(s) en la franja; "
                       f"{meta_cve['leidos']} ficha(s) leídas")
            if meta_cve["errores"]:
                detalle += f"; {meta_cve['errores']} sin ficha"
            if meta_cve["tope"]:
                detalle += f"; se leyeron los {CVE_TOPE} más recientes"
            consultas.append({"fuente": fuente_cve["nombre"], "estado": "OK",
                              "resultados": meta_cve["leidos"], "relevantes": 0, "detalle": detalle})
            print(f"  CVE.org: {detalle}")
        except Exception as e:
            consultas.append({"fuente": fuente_cve["nombre"], "estado": f"ERROR {type(e).__name__}: {e}",
                              "resultados": 0, "relevantes": 0,
                              "detalle": fuente_cve.get("url_consulta") or fuente_cve["url"]})
            print(f"  CVE.org falló: {e}")

    terminos_todos = []
    for cat, rec in pares:
        terminos_todos.extend(_terminos_recurso(cat, rec, globales))
    terminos_unicos = list(dict.fromkeys(terminos_todos))
    boletines, est_bol = descargar_boletines(inicio, fin, terminos_unicos)
    consultas.extend(est_bol)
    for fuente_pag in ciber_fuentes.activas():
        if fuente_pag.get("consulta") != "pagina":
            continue
        try:
            hallados, n = descargar_pagina(fuente_pag, terminos_unicos)
            boletines.extend(hallados)
            consultas.append({"fuente": fuente_pag["nombre"], "estado": "OK", "resultados": n,
                              "relevantes": len(hallados), "detalle": fuente_pag.get("url") or ""})
        except Exception as e:
            consultas.append({"fuente": fuente_pag["nombre"], "estado": f"ERROR {type(e).__name__}: {e}",
                              "resultados": 0, "relevantes": 0, "detalle": fuente_pag.get("url") or ""})
    print(f"Boletines relevantes: {len(boletines)}")

    # Cruce CVE x recurso
    hallazgos, vistos = [], set()
    por_recurso_map = {}
    for cat, rec in pares:
        por_recurso_map[rec["codigo"]] = {
            "codigo": rec["codigo"], "nombre": rec["nombre"], "categoria": cat["nombre"],
            "categoria_id": cat["id"], "responsable": rec["responsable"],
            "critico": rec["critico"], "notas": rec.get("notas") or "",
            "nuevos": 0, "criticas": 0, "kev": 0, "nivel": "SIN NOVEDAD", "detalle": "Sin CVE nuevos en la ventana.",
            "_terminos": _terminos_recurso(cat, rec, globales),
        }
    for item in crudos:
        info = _extraer_cve(item)
        if not info["cve"]:
            continue
        # Filtro estricto por la franja elegida, con la fecha de
        # publicación real de NVD (no la fecha de la corrida).
        pub_dt = None
        try:
            pub_dt = datetime.fromisoformat(str(info["publicado_en"]).replace("Z", "+00:00"))
            if pub_dt.tzinfo is None:
                pub_dt = pub_dt.replace(tzinfo=timezone.utc)
        except Exception:
            pub_dt = None
        if pub_dt is not None and not (ini_utc <= pub_dt <= fin_utc):
            continue
        fecha_publicacion = (f"{pub_dt.astimezone(COLOMBIA):%Y-%m-%d %H:%M}"
                             if pub_dt else (info["publicado"] or ""))
        # Discernir: el término debe ser el PRODUCTO afectado (CPE de NVD),
        # no una mención de paso en la descripción (p. ej. plugins de
        # WordPress que "requieren PHP" no son vulnerabilidades de PHP).
        # Solo si NVD aún no trae CPE se cae a la descripción.
        texto_cpe = _norm(" ".join(info["afectados_cpe"]))
        texto_desc = _norm(info["descripcion"])
        desc_cruda = (info["descripcion"] or "").casefold()
        en_kev = info["cve"] in kev
        for cat, rec in pares:
            pr = por_recurso_map[rec["codigo"]]
            hits = [t for t in pr["_terminos"] if _contiene(texto_cpe, t)]
            if not hits and not info["afectados_cpe"]:
                # Sin CPE: exigir patrón de producto+versión ("PHP before 8.1",
                # "Python versions 3.x", "in Java before…"). Apps escritas EN
                # el lenguaje (plugins WordPress, CMS en PHP, apps Java) no
                # son vulnerabilidades del lenguaje y quedan fuera.
                def _es_producto_version(t):
                    tn = _norm(t)
                    if not tn or not _contiene(texto_desc, t):
                        return False
                    return bool(re.search(
                        rf"\b{re.escape(tn)}\s+(before\s+)?\d|"
                        rf"\b{re.escape(tn)}\s+versions?\b|"
                        rf"\bin\s+{re.escape(tn)}\s+before\b|"
                        rf"\b{re.escape(tn)}\s+is vulnerable\b",
                        texto_desc))
                hits = [t for t in pr["_terminos"] if _es_producto_version(t)]
            if not hits:
                continue
            clave = (info["cve"], rec["codigo"])
            if clave in vistos:
                continue
            vistos.add(clave)
            crit = criticidad_de(info["cvss"])
            parche = "Sí" if ({"patch", "vendor advisory"} & info["tags"]) else "Revisar boletín"
            kev_txt = ""
            if en_kev:
                kv = kev[info["cve"]]
                kev_txt = (f" CISA KEV: explotación conocida"
                           f"{' (ransomware)' if kv.get('knownRansomwareCampaignUse') == 'Known' else ''},"
                           f" acción requerida: {kv.get('requiredAction') or 'ver KEV'}.")
            hallazgos.append({
                "cve": info["cve"], "fecha_deteccion": info["publicado"] or str(fin),
                "fecha_publicacion": fecha_publicacion,
                "fecha_scraping": ahora.isoformat(timespec="minutes"),
                "fuente": "CISA KEV + NVD" if en_kev else "Base pública de vulnerabilidades (CVE/NVD)",
                "cvss": info["cvss"], "criticidad": crit,
                "sistemas": f"{rec['nombre']} — confirmar versión. Afectados (NVD): "
                            f"{('; '.join(info['afectados_cpe']) or info['descripcion'][:220])}",
                "critico": rec["critico"] or en_kev or crit == "Crítica",
                "vector": info["vector"], "parche": parche,
                "controles": f"Actualizar {rec['nombre']} según boletín oficial y validar versión instalada. "
                             f"{info['descripcion'][:320]}",
                "compensatorios": ("Aislar/restringir el servicio expuesto y monitorear IOC mientras se parchea."
                                   if en_kev or crit == "Crítica" else
                                   "Monitorear y programar actualización en ventana de mantenimiento."),
                "responsable": rec["responsable"],
                "justificacion": (f"Términos coincidentes: {', '.join(hits)}. "
                                  f"Aplicabilidad: POSIBLE — confirmar si la versión instalada en la compañía "
                                  f"está en el rango afectado antes de declarar afectación.{kev_txt} "
                                  f"Notas del recurso: {rec.get('notas') or '—'}"),
                "nota": (info["referencias"][0] if info["referencias"] else
                         f"https://nvd.nist.gov/vuln/detail/{info['cve']}"),
                "_recurso": rec["codigo"], "_kev": en_kev, "_crit": crit,
            })
            pr["nuevos"] += 1
            if crit == "Crítica":
                pr["criticas"] += 1
            if en_kev:
                pr["kev"] += 1

    # CVE.org: fichas oficiales que NVD todavía no cruzó en esta ejecución.
    relevantes_cve = 0
    for info in fichas_cve:
        pub_dt = _parse_iso(info.get("publicado_en"))
        fecha_publicacion = (f"{pub_dt.astimezone(COLOMBIA):%Y-%m-%d %H:%M}"
                             if pub_dt else (info.get("publicado") or ""))
        en_kev = info["cve"] in kev
        for cat, rec in pares:
            pr = por_recurso_map[rec["codigo"]]
            hits = _hits_recurso(info, pr["_terminos"])
            if not hits:
                continue
            clave = (info["cve"], rec["codigo"])
            if clave in vistos:
                continue
            vistos.add(clave)
            crit = criticidad_de(info["cvss"])
            kev_txt = ""
            if en_kev:
                kv = kev[info["cve"]]
                kev_txt = (f" CISA KEV: explotación conocida"
                           f"{' (ransomware)' if kv.get('knownRansomwareCampaignUse') == 'Known' else ''},"
                           f" acción requerida: {kv.get('requiredAction') or 'ver KEV'}.")
            hallazgos.append({
                "cve": info["cve"], "fecha_deteccion": info["publicado"] or str(fin),
                "fecha_publicacion": fecha_publicacion,
                "fecha_scraping": ahora.isoformat(timespec="minutes"),
                "fuente": "CISA KEV + CVE.org" if en_kev else "CVE.org",
                "cvss": info["cvss"], "criticidad": crit,
                "sistemas": f"{rec['nombre']} — confirmar versión. Afectados (CVE.org): "
                            f"{('; '.join(info['afectados_cpe']) or info['descripcion'][:220])}",
                "critico": rec["critico"] or en_kev or crit == "Crítica",
                "vector": info["vector"], "parche": "Revisar boletín",
                "controles": f"Actualizar {rec['nombre']} según boletín oficial y validar versión instalada. "
                             f"{info['descripcion'][:320]}",
                "compensatorios": ("Aislar/restringir el servicio expuesto y monitorear IOC mientras se parchea."
                                   if en_kev or crit == "Crítica" else
                                   "Monitorear y programar actualización en ventana de mantenimiento."),
                "responsable": rec["responsable"],
                "justificacion": (f"Términos coincidentes: {', '.join(hits)}. "
                                  f"Aplicabilidad: POSIBLE — confirmar si la versión instalada en la compañía "
                                  f"está en el rango afectado antes de declarar afectación.{kev_txt} "
                                  f"Notas del recurso: {rec.get('notas') or '—'}"),
                "nota": info.get("enlace") or f"https://www.cve.org/CVERecord?id={info['cve']}",
                "_recurso": rec["codigo"], "_kev": en_kev, "_crit": crit,
            })
            relevantes_cve += 1
            pr["nuevos"] += 1
            if crit == "Crítica":
                pr["criticas"] += 1
            if en_kev:
                pr["kev"] += 1
    if fuente_cve:
        for c in consultas:
            if c.get("fuente") == fuente_cve["nombre"] and c.get("estado") == "OK":
                c["relevantes"] = relevantes_cve
    por_recurso = []
    for cat, rec in pares:
        pr = por_recurso_map[rec["codigo"]]
        if pr["kev"] or pr["criticas"]:
            pr["nivel"] = "EN PELIGRO"
            pr["detalle"] = (f"{pr['nuevos']} CVE nuevo(s), {pr['criticas']} crítica(s), "
                             f"{pr['kev']} en KEV (explotación activa). Confirmar versión y parchear.")
        elif pr["nuevos"]:
            pr["nivel"] = "REVISAR"
            pr["detalle"] = f"{pr['nuevos']} CVE nuevo(s) sin crítica/KEV. Revisar aplicabilidad."
        pr.pop("_terminos", None)
        por_recurso.append(pr)
        consultas.append({"fuente": rec["nombre"], "estado": "OK", "resultados": len(crudos),
                          "relevantes": pr["nuevos"], "detalle": pr["detalle"]})
        print(f"  {rec['nombre']}: {pr['nuevos']} nuevo(s) · nivel {pr['nivel']}")
        if tarea is not None:
            tarea.avance(len(por_recurso), len(pares))

    en_peligro = sum(1 for h in hallazgos if h["_kev"] or h["_crit"] == "Crítica")
    nombre_por_codigo = {rec["codigo"]: rec["nombre"] for _, rec in pares}
    lista_hallazgos = [{
        "cve": h["cve"], "recurso": nombre_por_codigo.get(h["_recurso"], h["_recurso"]),
        "fecha_publicacion": h.get("fecha_publicacion") or h["fecha_deteccion"],
        "fecha_scraping": h.get("fecha_scraping") or ahora.isoformat(timespec="minutes"),
        "fuente": h["fuente"], "criticidad": h["criticidad"], "cvss": h["cvss"],
        "kev": bool(h["_kev"]), "enlace": h["nota"],
    } for h in hallazgos]
    resumen = {
        "generado_en": ahora.isoformat(timespec="seconds"), "inicio": str(inicio), "fin": str(fin),
        "desde": inicio_dt.isoformat(timespec="minutes"), "hasta": fin_dt.isoformat(timespec="minutes"),
        "fecha_scraping": ahora.isoformat(timespec="minutes"), "modo_franja": modo_franja,
        "nuevos": len(hallazgos), "en_peligro": en_peligro,
    }
    if en_peligro:
        resumen_ej = (f"EN PELIGRO POSIBLE: {en_peligro} vulnerabilidad(es) crítica(s) o con explotación "
                      f"activa (KEV) coinciden con recursos de la compañía. No significa afectación "
                      f"confirmada: hay que contrastar la versión instalada hoy mismo.")
    elif hallazgos:
        resumen_ej = (f"{len(hallazgos)} vulnerabilidad(es) nueva(s) coinciden con el stack vigilado, "
                      f"sin críticas ni KEV. Revisar aplicabilidad por versión.")
    else:
        resumen_ej = "Sin vulnerabilidades nuevas que coincidan con los recursos vigilados en la ventana."
    analisis = {"resumen_ejecutivo": resumen_ej, "hay_relevancia": bool(hallazgos),
                "nuevos": len(hallazgos), "en_peligro": en_peligro,
                "boletines": len(boletines), "por_recurso": por_recurso,
                "hallazgos": lista_hallazgos,
                "fecha_scraping": resumen["fecha_scraping"],
                "desde": resumen["desde"], "hasta": resumen["hasta"],
                "modo_franja": modo_franja,
                "fuente": "NVD + CVE.org + CISA KEV + boletines CISA"}

    agregados = _escribir_excel(resumen, hallazgos, por_recurso, boletines, consultas)
    analisis["agregados_excel"] = agregados
    resultado = {"inicio": str(inicio), "fin": str(fin), "carpeta": str(carpeta),
                 "desde": resumen["desde"], "hasta": resumen["hasta"],
                 "fecha_scraping": resumen["fecha_scraping"], "modo_franja": modo_franja,
                 "excel": str(EXCEL_ACUM), "generado_en": resumen["generado_en"],
                 "analisis": analisis}
    (carpeta / "resumen_ciber.json").write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    CARPETA.mkdir(parents=True, exist_ok=True)
    _ULTIMO.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(resumen_ej)
    print(f"Excel acumulativo: {EXCEL_ACUM} (+{agregados} fila(s) nuevas en Registro)")
    if enviar:
        resultado["correo"] = enviar_correo_ciber(resultado)
        print(f"Correo: {resultado['correo']['motivo']}")
        _ULTIMO.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    return resultado


def leer_ultimo():
    try:
        return json.loads(_ULTIMO.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
