"""Motor de ciberseguridad: vulnerabilidades que pueden afectar a la compañía.

Fuentes verídicas (sin Google):
  - NVD (NIST) API 2.0: CVE publicados/modificados en la ventana.
  - CISA KEV: catálogo de vulnerabilidades explotadas conocidas (JSON).
  - Boletines RSS de CISA (advisories) que mencionen los recursos vigilados.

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
    from app import bonos_correo, ciber_catalogo
except ImportError:  # ejecución directa
    import bonos_correo  # type: ignore
    import ciber_catalogo  # type: ignore

COLOMBIA = timezone(timedelta(hours=-5))
RAIZ = Path(__file__).resolve().parents[1]
CARPETA = RAIZ / "resultados_ciberseguridad"
EXCEL_ACUM = CARPETA / "Gestion_Vulnerabilidades_Boletines_Externos.xlsx"
_ULTIMO = CARPETA / "ultimo.json"

NVD_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
UA = {"User-Agent": "GlobalSeguros-MonitorCiber/1.0", "Accept": "application/json"}

FUENTES = [
    ("NVD - National Vulnerability Database (NIST)", "https://nvd.nist.gov/vuln/search",
     "CVE, CVSS, versiones afectadas y referencias oficiales.", "Base pública de vulnerabilidades (CVE/NVD)"),
    ("CISA Known Exploited Vulnerabilities (KEV)", "https://www.cisa.gov/known-exploited-vulnerabilities-catalog",
     "Vulnerabilidades con explotación activa confirmada: prioridad máxima.", "CSIRT / CERT"),
    ("CISA Cybersecurity Advisories", "https://www.cisa.gov/news-events/bulletins",
     "Boletines y alertas de CISA (RSS).", "CSIRT / CERT"),
    ("PHP.net - Security", "https://www.php.net/archive/",
     "Anuncios y versiones corregidas de PHP.", "Boletín de fabricante"),
    ("Python Security (PSRT)", "https://mail.python.org/archives/list/security-announce@python.org/",
     "Anuncios de seguridad de CPython.", "Boletín de fabricante"),
    ("Oracle Critical Patch Updates / Java", "https://www.oracle.com/security-alerts/",
     "CPU trimestrales y alertas Java/OpenJDK.", "Boletín de fabricante"),
    ("Angular Blog / Security", "https://blog.angular.dev/",
     "Notas de versión y seguridad de Angular.", "Boletín de fabricante"),
    ("R / CRAN", "https://cran.r-project.org/",
     "Actualizaciones de R y paquetes CRAN.", "Boletín de fabricante"),
    ("Ubuntu Security Notices", "https://ubuntu.com/security/notices",
     "USN de Ubuntu (Linux).", "Boletín de fabricante"),
    ("Debian Security", "https://www.debian.org/security/",
     "DSA de Debian (Linux).", "Boletín de fabricante"),
    ("Microsoft MSRC", "https://msrc.microsoft.com/update-guide",
     "Patch Tuesday: Windows Server, IIS, SQL Server.", "Boletín de fabricante"),
    ("VMware / Broadcom Security Advisories", "https://www.vmware.com/security/advisories.html",
     "VMSA de vCenter/ESXi.", "Boletín de fabricante"),
    ("NGINX Security Advisories", "https://nginx.org/en/security_advisories.html",
     "Vulnerabilidades y versiones corregidas de NGINX.", "Boletín de fabricante"),
    ("AWS Security Bulletins", "https://aws.amazon.com/security/security-bulletins/",
     "Boletines de seguridad de AWS.", "Boletín de fabricante"),
    ("Azure Security (MSRC / Azure updates)", "https://azure.microsoft.com/en-us/updates/",
     "Actualizaciones y avisos de Azure.", "Boletín de fabricante"),
    ("ColCERT (Colombia)", "https://www.colcert.gov.co/",
     "Alertas del CSIRT nacional colombiano.", "CSIRT / CERT"),
]

RSS_BOLETINES = [
    ("CISA Advisories", "https://www.cisa.gov/cybersecurity-advisories/all.xml"),
]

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


def descargar_kev():
    datos = _get_json(KEV_URL, timeout=90)
    out = {}
    for v in datos.get("vulnerabilities") or []:
        cve = (v.get("cveID") or "").strip()
        if cve:
            out[cve] = v
    return out


def descargar_nvd(inicio_dt, fin_dt):
    """Todos los CVE publicados en la ventana (paginado), sin keyword: se cruza local."""
    fmt = "%Y-%m-%dT%H:%M:%S.000"
    cves, start, total = [], 0, None
    while total is None or start < total:
        params = {
            "pubStartDate": inicio_dt.strftime(fmt), "pubEndDate": fin_dt.strftime(fmt),
            "resultsPerPage": 2000, "startIndex": start,
        }
        datos = _get_json(NVD_URL, timeout=120, params=params)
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


def descargar_boletines(inicio, fin, terminos_norm):
    """RSS de CISA: ítems en ventana que mencionen algún término vigilado."""
    hallazgos, estado = [], []
    for nombre, url in RSS_BOLETINES:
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
                 f"· Nuevas en esta corrida: {agregados}")
    filas_kpi = [
        ("TOTAL VULNERABILIDADES", total), ("ABIERTAS (EN GESTIÓN)", abiertas),
        ("% REMEDIADAS / CERRADAS", round(cerradas / total, 4) if total else 0),
        ("CRÍTICAS (CVSS 9.0-10)", criticas), ("VENCIDAS (ANS INCUMPLIDO)", vencidas),
        ("% CERRADAS EN PLAZO (ANS)", round(cerradas_plazo / cerradas, 4) if cerradas else 0),
        ("EN PELIGRO ahora (KEV o crítica nueva)", resumen["en_peligro"]),
        ("Hallazgos nuevos esta corrida", agregados),
        ("Boletines relevantes esta corrida", len(boletines)),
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

    hoja("Resumen_corrida",
         ["Recurso", "Categoría", "Nivel de peligro", "Nuevos", "Críticas", "En KEV", "Detalle"],
         [[p["nombre"], p["categoria"], p["nivel"], p["nuevos"], p["criticas"], p["kev"], p["detalle"]]
          for p in por_recurso],
         [26, 24, 16, 9, 9, 9, 70])
    hoja("Hallazgos_corrida",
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
         ["Fuente", "Página a consultar", "Qué trae", "Tipo (Catálogos)"],
         [[n, u, q, t] for n, u, q, t in FUENTES],
         [42, 52, 52, 28])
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
        tipos = sorted({t for *_ , t in [(f[0], f[1], f[2], f[3]) for f in FUENTES]})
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
def enviar_correo_ciber(resultado):
    destino = bonos_correo.destino()
    if not destino:
        return {"enviado": False, "destino": "", "transporte": bonos_correo.transporte(),
                "motivo": "Sin destinatarios activos (configúralos en Bonos/Ciberseguridad)."}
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
    ruta = Path(resultado["excel"])
    if ruta.is_file():
        msg.add_attachment(ruta.read_bytes(), maintype="application",
                           subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           filename=ruta.name)
    t = bonos_correo.transporte()
    try:
        if t in ("outlook", "auto") and bonos_correo.outlook_disponible() and bonos_correo.outlook_tiene_cuenta():
            carpeta = Path(resultado["carpeta"]); carpeta.mkdir(parents=True, exist_ok=True)
            cuerpo = carpeta / "correo_ciber.txt"
            cuerpo.write_text(msg.get_body(preferencelist=("plain",)).get_content(), encoding="utf-8")
            ps = carpeta / "correo_ciber_outlook.ps1"
            ps.write_text(bonos_correo._PS_OUTLOOK, encoding="utf-8-sig")
            args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps),
                    "-Para", destino, "-Asunto", str(msg["Subject"]), "-CuerpoArchivo", str(cuerpo)]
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

    print("Descargando CISA KEV…")
    try:
        kev = descargar_kev()
        consultas.append({"fuente": "CISA KEV", "estado": "OK", "resultados": len(kev),
                          "relevantes": 0, "detalle": KEV_URL})
    except Exception as e:
        kev = {}
        consultas.append({"fuente": "CISA KEV", "estado": f"ERROR {type(e).__name__}: {e}",
                          "resultados": 0, "relevantes": 0, "detalle": KEV_URL})
        print(f"  KEV falló: {e}")

    print("Descargando CVE de NVD en la franja elegida…")
    ini_utc = inicio_dt.astimezone(timezone.utc)
    fin_utc = fin_dt.astimezone(timezone.utc)
    crudos = descargar_nvd(ini_utc, fin_utc)
    consultas.append({"fuente": "NVD", "estado": "OK", "resultados": len(crudos),
                      "relevantes": 0,
                      "detalle": f"Publicados entre {inicio_dt:%Y-%m-%d %H:%M} y {fin_dt:%Y-%m-%d %H:%M} (Colombia)"})

    terminos_todos = []
    for cat, rec in pares:
        terminos_todos.extend(_terminos_recurso(cat, rec, globales))
    boletines, est_bol = descargar_boletines(inicio, fin, list(dict.fromkeys(terminos_todos)))
    consultas.extend(est_bol)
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
                "fuente": "NVD + CISA KEV + boletines CISA"}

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
