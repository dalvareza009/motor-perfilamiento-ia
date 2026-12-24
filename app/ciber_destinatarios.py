"""Destinatarios del correo de Ciberseguridad, organizados por grupos.

Cada grupo tiene un nombre y personas (nombre + correo). El correo de la
corrida sale a las personas marcadas, de uno o varios grupos. Todo se
edita en Ciberseguridad → «Correo de la corrida» y queda guardado en
resultados_ciberseguridad/destinatarios_grupos.json hasta que alguien lo
cambie.

La primera vez se crean los grupos iniciales y se conserva, en un grupo
aparte, la lista de correos que Ciberseguridad venía usando.
"""
import json
import re
import uuid
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
_RUTA = RAIZ / "resultados_ciberseguridad" / "destinatarios_grupos.json"
_RUTA_ANTERIOR = RAIZ / "resultados_noticias_bonos" / "destinatarios.json"
_EMAIL_RE = re.compile(r"^[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}$", re.I)

GRUPOS_INICIALES = ["Infraestructura", "Base de datos", "Arquitectura",
                    "Soporte de aplicaciones", "Desarrollo", "Seguridad"]
GRUPO_ANTERIOR = "Destinatarios anteriores"


def _id():
    return uuid.uuid4().hex[:10]


def _correo(texto):
    e = str(texto or "").strip().casefold()
    return e if _EMAIL_RE.match(e) else ""


def _nombre(texto, largo=80):
    return " ".join(str(texto or "").split())[:largo]


def _inicial():
    grupos = [{"id": _id(), "nombre": n, "miembros": []} for n in GRUPOS_INICIALES]
    try:
        anterior = json.loads(_RUTA_ANTERIOR.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        anterior = {}
    activos = {_correo(x) for x in (anterior.get("activos") or [])}
    miembros = []
    for raw in anterior.get("lista") or []:
        e = _correo(raw)
        if e and all(m["correo"] != e for m in miembros):
            miembros.append({"id": _id(), "nombre": "", "correo": e, "activo": e in activos})
    if miembros:
        grupos.append({"id": _id(), "nombre": GRUPO_ANTERIOR, "miembros": miembros})
    return {"grupos": grupos}


def _limpiar(datos):
    grupos, ids, nombres = [], set(), set()
    for g in (datos or {}).get("grupos") or []:
        if not isinstance(g, dict):
            continue
        nombre = _nombre(g.get("nombre"), 60)
        if not nombre or nombre.casefold() in nombres:
            continue
        nombres.add(nombre.casefold())
        gid = str(g.get("id") or "") or _id()
        while gid in ids:
            gid = _id()
        ids.add(gid)
        miembros, correos = [], set()
        for m in g.get("miembros") or []:
            if not isinstance(m, dict):
                continue
            e = _correo(m.get("correo"))
            if not e or e in correos:
                continue
            correos.add(e)
            mid = str(m.get("id") or "") or _id()
            while mid in ids:
                mid = _id()
            ids.add(mid)
            miembros.append({"id": mid, "nombre": _nombre(m.get("nombre")),
                             "correo": e, "activo": bool(m.get("activo"))})
        grupos.append({"id": gid, "nombre": nombre, "miembros": miembros})
    return {"grupos": grupos}


def _escribir(datos):
    _RUTA.parent.mkdir(parents=True, exist_ok=True)
    _RUTA.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def leer():
    if not _RUTA.is_file():
        datos = _inicial()
        _escribir(datos)
        return datos
    try:
        return _limpiar(json.loads(_RUTA.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError):
        return {"grupos": []}


def guardar(datos):
    limpio = _limpiar(datos)
    _escribir(limpio)
    return limpio


def activos():
    """Correos marcados, sin repetir aunque la persona esté en varios grupos."""
    salida = []
    for g in leer()["grupos"]:
        for m in g["miembros"]:
            if m["activo"] and m["correo"] not in salida:
                salida.append(m["correo"])
    return salida


def destino():
    """Cadena para el campo To (varios: separados por '; ')."""
    return "; ".join(activos())
