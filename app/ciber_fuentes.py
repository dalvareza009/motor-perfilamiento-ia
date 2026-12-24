"""Páginas del scraping de Ciberseguridad.

La lista se ve y se edita en Ciberseguridad → «Páginas del scraping».
Queda guardada en resultados_ciberseguridad/fuentes.json y la siguiente
ejecución usa las páginas activas.

consulta:
  nvd, kev, rss, cve  → se descargan en cada ejecución
  pagina             → página añadida a mano; se abre y se cruza con los recursos
  catalogo           → referencia editable del catálogo (boletines de fabricante)
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from urllib.parse import urlparse

RAIZ = Path(__file__).resolve().parents[1]
_RUTA = RAIZ / "resultados_ciberseguridad" / "fuentes.json"

NVD_API = "https://services.nvd.nist.gov/rest/json/cves/2.0"
KEV_JSON = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
CISA_RSS = "https://www.cisa.gov/cybersecurity-advisories/all.xml"
CVE_DELTA = "https://raw.githubusercontent.com/CVEProject/cvelistV5/main/cves/deltaLog.json"
CVE_API = "https://cveawg.mitre.org/api/cve/"

CONSULTAS = {"nvd", "kev", "rss", "cve", "pagina", "catalogo"}

# nombre, página, qué trae, tipo, consulta, enlace que se descarga
INICIALES = [
    ("NVD - National Vulnerability Database (NIST)", "https://nvd.nist.gov/vuln/search",
     "CVE, CVSS, versiones afectadas y referencias oficiales.",
     "Base pública de vulnerabilidades (CVE/NVD)", "nvd", NVD_API),
    ("CVE.org", "https://www.cve.org/",
     "Registro oficial de CVE publicados. Complementa a NVD con fichas recién publicadas.",
     "Base pública de vulnerabilidades (CVE/NVD)", "cve", CVE_DELTA),
    ("CISA Known Exploited Vulnerabilities (KEV)", "https://www.cisa.gov/known-exploited-vulnerabilities-catalog",
     "Vulnerabilidades con explotación activa confirmada: prioridad máxima.",
     "CSIRT / CERT", "kev", KEV_JSON),
    ("CISA Cybersecurity Advisories", "https://www.cisa.gov/news-events/cybersecurity-advisories",
     "Boletines y alertas de CISA (RSS).", "CSIRT / CERT", "rss", CISA_RSS),
    ("PHP.net - Security", "https://www.php.net/archive/",
     "Anuncios y versiones corregidas de PHP.", "Boletín de fabricante", "catalogo",
     "https://www.php.net/archive/"),
    ("Python Security (PSRT)", "https://mail.python.org/archives/list/security-announce@python.org/",
     "Anuncios de seguridad de CPython.", "Boletín de fabricante", "catalogo",
     "https://mail.python.org/archives/list/security-announce@python.org/"),
    ("Oracle Critical Patch Updates / Java", "https://www.oracle.com/security-alerts/",
     "CPU trimestrales y alertas Java/OpenJDK.", "Boletín de fabricante", "catalogo",
     "https://www.oracle.com/security-alerts/"),
    ("Angular Blog / Security", "https://blog.angular.dev/",
     "Notas de versión y seguridad de Angular.", "Boletín de fabricante", "catalogo",
     "https://blog.angular.dev/"),
    ("R / CRAN", "https://cran.r-project.org/",
     "Actualizaciones de R y paquetes CRAN.", "Boletín de fabricante", "catalogo",
     "https://cran.r-project.org/"),
    ("Ubuntu Security Notices", "https://ubuntu.com/security/notices",
     "USN de Ubuntu (Linux).", "Boletín de fabricante", "catalogo",
     "https://ubuntu.com/security/notices"),
    ("Debian Security", "https://www.debian.org/security/",
     "DSA de Debian (Linux).", "Boletín de fabricante", "catalogo",
     "https://www.debian.org/security/"),
    ("Microsoft MSRC", "https://msrc.microsoft.com/update-guide",
     "Patch Tuesday: Windows Server, IIS, SQL Server.", "Boletín de fabricante", "catalogo",
     "https://msrc.microsoft.com/update-guide"),
    ("VMware / Broadcom Security Advisories", "https://www.vmware.com/security/advisories.html",
     "VMSA de vCenter/ESXi.", "Boletín de fabricante", "catalogo",
     "https://www.vmware.com/security/advisories.html"),
    ("NGINX Security Advisories", "https://nginx.org/en/security_advisories.html",
     "Vulnerabilidades y versiones corregidas de NGINX.", "Boletín de fabricante", "catalogo",
     "https://nginx.org/en/security_advisories.html"),
    ("AWS Security Bulletins", "https://aws.amazon.com/security/security-bulletins/",
     "Boletines de seguridad de AWS.", "Boletín de fabricante", "catalogo",
     "https://aws.amazon.com/security/security-bulletins/"),
    ("Azure Security (MSRC / Azure updates)", "https://azure.microsoft.com/en-us/updates/",
     "Actualizaciones y avisos de Azure.", "Boletín de fabricante", "catalogo",
     "https://azure.microsoft.com/en-us/updates/"),
    ("ColCERT (Colombia)", "https://www.colcert.gov.co/",
     "Alertas del CSIRT nacional colombiano.", "CSIRT / CERT", "catalogo",
     "https://www.colcert.gov.co/"),
]


def _id():
    return uuid.uuid4().hex[:10]


def _texto(valor, largo=180):
    return " ".join(str(valor or "").split())[:largo]


def _url(valor):
    u = str(valor or "").strip()
    p = urlparse(u)
    if p.scheme not in ("http", "https") or not p.netloc:
        return ""
    return u[:500]


def _consulta(valor, url_consulta):
    c = str(valor or "").strip().casefold()
    if c in CONSULTAS:
        return c
    bajo = (url_consulta or "").casefold()
    if bajo.endswith((".xml", ".rss", "/rss", "/feed", "/feed/")) or "rss" in bajo or "/feed" in bajo:
        return "rss"
    return "pagina"


def _inicial():
    fuentes = []
    for nombre, url, que, tipo, consulta, url_consulta in INICIALES:
        fuentes.append({
            "id": _id(), "nombre": nombre, "url": url, "que": que, "tipo": tipo,
            "consulta": consulta, "url_consulta": url_consulta, "activa": True,
        })
    return {"fuentes": fuentes}


def _limpiar_una(raw, ids):
    if not isinstance(raw, dict):
        return None
    nombre = _texto(raw.get("nombre"), 120)
    url = _url(raw.get("url"))
    if not nombre or not url:
        return None
    url_consulta = _url(raw.get("url_consulta")) or url
    fid = str(raw.get("id") or "") or _id()
    while fid in ids:
        fid = _id()
    ids.add(fid)
    return {
        "id": fid,
        "nombre": nombre,
        "url": url,
        "que": _texto(raw.get("que"), 240),
        "tipo": _texto(raw.get("tipo"), 80) or "Otra",
        "consulta": _consulta(raw.get("consulta"), url_consulta),
        "url_consulta": url_consulta,
        "activa": raw.get("activa") is not False,
    }


def _limpiar(datos):
    fuentes, ids, urls = [], set(), set()
    for raw in (datos or {}).get("fuentes") or []:
        item = _limpiar_una(raw, ids)
        if not item or item["url"] in urls:
            continue
        urls.add(item["url"])
        fuentes.append(item)
    return {"fuentes": fuentes}


def _escribir(datos):
    _RUTA.parent.mkdir(parents=True, exist_ok=True)
    _RUTA.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def leer():
    if not _RUTA.is_file():
        datos = _inicial()
        _escribir(datos)
        return datos
    try:
        datos = _limpiar(json.loads(_RUTA.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError):
        datos = _inicial()
        _escribir(datos)
        return datos
    if not datos["fuentes"]:
        datos = _inicial()
        _escribir(datos)
    return datos


def guardar(datos):
    limpio = _limpiar(datos)
    if not limpio["fuentes"]:
        raise ValueError("Deja al menos una página en la lista.")
    _escribir(limpio)
    return limpio


def activas():
    return [f for f in leer()["fuentes"] if f.get("activa")]


def agregar(nombre, url, que="", url_consulta="", tipo="Otra"):
    datos = leer()
    url_ok = _url(url)
    if not _texto(nombre, 120) or not url_ok:
        raise ValueError("Escribe el nombre y una URL que empiece por http:// o https://.")
    if any(f["url"] == url_ok for f in datos["fuentes"]):
        raise ValueError("Esa página ya está en la lista.")
    consulta_url = _url(url_consulta) or url_ok
    datos["fuentes"].append({
        "id": _id(), "nombre": _texto(nombre, 120), "url": url_ok,
        "que": _texto(que, 240), "tipo": _texto(tipo, 80) or "Otra",
        "consulta": _consulta("", consulta_url), "url_consulta": consulta_url, "activa": True,
    })
    return guardar(datos)


def actualizar(fid, nombre, url, que="", url_consulta="", tipo=None):
    datos = leer()
    url_ok = _url(url)
    nombre_ok = _texto(nombre, 120)
    if not nombre_ok or not url_ok:
        raise ValueError("Escribe el nombre y una URL que empiece por http:// o https://.")
    hallada = None
    for f in datos["fuentes"]:
        if f["id"] == fid:
            hallada = f
            break
    if not hallada:
        raise ValueError("No encontré esa página.")
    if any(f["url"] == url_ok and f["id"] != fid for f in datos["fuentes"]):
        raise ValueError("Esa página ya está en la lista.")
    consulta_url = _url(url_consulta) or hallada.get("url_consulta") or url_ok
    # Si la página pública era también el enlace de consulta, el cambio viaja con ella.
    if not _url(url_consulta) and hallada.get("url_consulta") == hallada.get("url"):
        consulta_url = url_ok
    hallada["nombre"] = nombre_ok
    hallada["url"] = url_ok
    hallada["que"] = _texto(que, 240)
    hallada["url_consulta"] = consulta_url
    if tipo is not None:
        hallada["tipo"] = _texto(tipo, 80) or hallada.get("tipo") or "Otra"
    if hallada.get("consulta") in ("pagina", "rss"):
        hallada["consulta"] = _consulta("", consulta_url)
    return guardar(datos)


def activar(fid, activa):
    datos = leer()
    for f in datos["fuentes"]:
        if f["id"] == fid:
            f["activa"] = bool(activa)
            return guardar(datos)
    raise ValueError("No encontré esa página.")


def eliminar(fid):
    datos = leer()
    quedan = [f for f in datos["fuentes"] if f["id"] != fid]
    if len(quedan) == len(datos["fuentes"]):
        raise ValueError("No encontré esa página.")
    if not quedan:
        raise ValueError("Deja al menos una página en la lista.")
    datos["fuentes"] = quedan
    return guardar(datos)


def vista():
    fuentes = leer()["fuentes"]
    return {
        "fuentes": fuentes,
        "activas": sum(1 for f in fuentes if f.get("activa")),
        "total": len(fuentes),
    }
