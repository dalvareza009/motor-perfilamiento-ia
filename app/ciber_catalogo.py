"""Catalogo editable de Ciberseguridad: categorias -> recursos a vigilar.

Equivalente al catalogo de bonos, pero separado por lenguaje / recurso:
PHP, Python, Java, R, Angular, Linux, Windows, NGINX, IIS, VMware, SQL, etc.
Queda en configuracion/ciberseguridad/catalogo.json y se reutiliza en
cada corrida (2+ veces al dia). Palabras clave: globales, por categoria
y por recurso; el usuario las edita desde la vista Ciberseguridad.
"""
from __future__ import annotations

import json
import re
import threading
from copy import deepcopy
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RUTA = RAIZ / "configuracion" / "ciberseguridad" / "catalogo.json"
_RUTA_ANTERIOR = RAIZ / "resultados_ciberseguridad" / "catalogo_ciber.json"
_LOCK = threading.Lock()


def _listar(valor):
    if valor is None:
        return []
    if isinstance(valor, str):
        return [valor] if valor.strip() else []
    return [str(x).strip() for x in valor if str(x).strip()]


def _slug(texto):
    s = re.sub(r"[^a-z0-9]+", "-", (texto or "").casefold()).strip("-")
    return s[:40] or "categoria"


def _recurso_a_json(codigo, r):
    return {
        "codigo": codigo,
        "nombre": r.get("nombre") or codigo,
        "terminos": _listar(r.get("terminos")) or [r.get("nombre") or codigo],
        "responsable": r.get("responsable") or "Seguridad TI",
        "critico": bool(r.get("critico", True)),
        "notas": r.get("notas") or "",
        "palabras_clave": _listar(r.get("palabras_clave")),
    }


def _r(codigo, nombre, terminos, responsable="Seguridad TI", critico=True, notas=""):
    return {"codigo": codigo, "nombre": nombre, "terminos": terminos,
            "responsable": responsable, "critico": critico, "notas": notas,
            "palabras_clave": []}


def _semilla():
    return {
        "version": 1,
        "palabras_clave_globales": [],
        "categorias": [
            {
                "id": "lenguajes",
                "nombre": "Lenguajes de programación",
                "descripcion": "Stack de desarrollo declarado por la compañía.",
                "palabras_clave": [],
                "recursos": [
                    _r("PHP", "PHP", ["PHP"], "Equipo de desarrollo", True,
                       "Lenguaje declarado. Confirmar versión en servidores web."),
                    _r("PYTHON", "Python", ["Python", "CPython"], "Equipo de desarrollo", True,
                       "Lenguaje declarado (APIs AWS/gsv-*)."),
                    _r("JAVA", "Java / OpenJDK", ["Java", "OpenJDK", "Oracle Java"], "Equipo de desarrollo", True,
                       "GlassFish / WsSign en ATENEA; OpenJDK en Registro previo."),
                    _r("R", "R", ["R language", "CRAN", "RStudio"], "Equipo de desarrollo", False,
                       "Lenguaje declarado para analítica."),
                    _r("ANGULAR", "Angular", ["Angular", "AngularJS"], "Equipo de desarrollo", True,
                       "Frontend declarado. Revisar también dependencias npm."),
                ],
            },
            {
                "id": "sistemas",
                "nombre": "Sistemas operativos",
                "descripcion": "Según consolidado: ~174 instancias Linux/UNIX en AWS y Windows Server en CLARO/LIBERTY.",
                "palabras_clave": [],
                "recursos": [
                    _r("LINUX", "Linux", ["Linux kernel", "Ubuntu", "Debian", "Red Hat"], "Arquitectura/Infraestructura", True,
                       "174 instancias Linux/UNIX en AWS (Prod + Desarrollo)."),
                    _r("WINDOWS", "Windows Server", ["Windows Server", "Microsoft Windows"], "Arquitectura/Infraestructura", True,
                       "Windows Server 2008–2025 en CLARO/LIBERTY; varios EOL (2008/2012)."),
                ],
            },
            {
                "id": "plataformas",
                "nombre": "Servidores y plataformas",
                "descripcion": "Servidores web, virtualización y contenedores de aplicaciones del consolidado.",
                "palabras_clave": [],
                "recursos": [
                    _r("NGINX", "NGINX", ["NGINX", "nginx"], "Arquitectura/Infraestructura", True,
                       "nginx-legacy (AWS Prod) y Nginx-Develop; proxy principal EC2."),
                    _r("IIS", "IIS", ["IIS", "Internet Information Services"], "Arquitectura/Infraestructura", True,
                       "Servicios en línea, pagos y portales en CLARO/LIBERTY."),
                    _r("VMWARE", "VMware", ["VMware", "vCenter", "ESXi"], "Equipo de infraestructura", True,
                       "Virtualización VMWARE en datacenter CLARO."),
                    _r("GLASSFISH", "GlassFish", ["GlassFish"], "Equipo de desarrollo", False,
                       "WsSign (firmado digital) en ATENEA."),
                ],
            },
            {
                "id": "bases-datos",
                "nombre": "Bases de datos",
                "descripcion": "Motores del consolidado (SISE, pagos, ETL).",
                "palabras_clave": [],
                "recursos": [
                    _r("SQLSERVER", "SQL Server", ["SQL Server", "Microsoft SQL"], "Administradores BD", True,
                       "ERP Kactus/Seven, pagos Bco Bogotá, datamart."),
                    _r("SYBASE", "Sybase", ["Sybase", "SAP ASE"], "Administradores BD", True,
                       "SISE / Fenix; réplica DRP en LIBERTY."),
                ],
            },
            {
                "id": "nube",
                "nombre": "Nube y aplicaciones",
                "descripcion": "Servicios cloud y aplicaciones empresariales a vigilar.",
                "palabras_clave": [],
                "recursos": [
                    _r("AWS", "AWS", ["Amazon AWS", "AWS"], "Arquitectura/Infraestructura", True,
                       "~285 instancias EC2 Prod/Desarrollo según consolidado."),
                    _r("AZURE", "Azure", ["Microsoft Azure", "Azure"], "Arquitectura/Infraestructura", True,
                       "VMs y App Services en Azure (SARLAFT, Veeam, WVD)."),
                    _r("BIZAGI", "Bizagi", ["Bizagi"], "Arquitectura/Infraestructura", False,
                       "Ambientes de pruebas Bizagi en LIBERTY/CLARO."),
                    _r("WORDPRESS", "WordPress", ["WordPress"], "Equipo de desarrollo", False,
                       "Aparece en vulnerabilidades previas del Registro; confirmar si aplica."),
                ],
            },
        ],
    }


def _normalizar(datos):
    datos = deepcopy(datos) if datos else _semilla()
    datos.setdefault("version", 1)
    datos["palabras_clave_globales"] = _listar(datos.get("palabras_clave_globales"))
    cats = []
    for cat in datos.get("categorias") or []:
        recursos_in = cat.get("recursos") or cat.get("bonos") or []
        if isinstance(recursos_in, dict):
            recursos_in = [{"codigo": k, **(v if isinstance(v, dict) else {"nombre": v})}
                            for k, v in recursos_in.items()]
        recursos, vistos = [], set()
        for r in recursos_in:
            codigo = str(r.get("codigo") or "").strip().upper()
            if not codigo or codigo in vistos:
                continue
            vistos.add(codigo)
            recursos.append(_recurso_a_json(codigo, r))
        cats.append({
            "id": str(cat.get("id") or "").strip() or _slug(cat.get("nombre") or "categoria"),
            "nombre": (cat.get("nombre") or cat.get("id") or "Categoría").strip(),
            "descripcion": (cat.get("descripcion") or "").strip(),
            "palabras_clave": _listar(cat.get("palabras_clave")),
            "recursos": recursos,
        })
    datos["categorias"] = cats
    return datos


def leer():
    with _LOCK:
        if not RUTA.is_file() and _RUTA_ANTERIOR.is_file():
            RUTA.parent.mkdir(parents=True, exist_ok=True)
            RUTA.write_text(_RUTA_ANTERIOR.read_text(encoding="utf-8"), encoding="utf-8")
        if not RUTA.is_file():
            datos = _semilla()
            RUTA.parent.mkdir(parents=True, exist_ok=True)
            RUTA.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
            return deepcopy(datos)
        try:
            datos = json.loads(RUTA.read_text(encoding="utf-8"))
        except Exception:
            datos = _semilla()
        return _normalizar(datos)


def guardar(datos):
    datos = _normalizar(datos)
    with _LOCK:
        RUTA.parent.mkdir(parents=True, exist_ok=True)
        tmp = RUTA.with_suffix(".tmp")
        tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(RUTA)
    return datos


def vista():
    return leer()


def categoria(cat_id):
    for c in leer()["categorias"]:
        if c["id"] == cat_id:
            return c
    return None


def recursos_de(cat_id=None):
    """Lista de (categoria, recurso) a vigilar. Sin cat_id: todos."""
    datos = leer()
    out = []
    for cat in datos["categorias"]:
        if cat_id and cat["id"] != cat_id:
            continue
        for r in cat["recursos"]:
            out.append((cat, r))
    return out


def palabras_clave_efectivas(cat_id=None, codigo=None):
    datos = leer()
    vistas = []
    for k in datos.get("palabras_clave_globales") or []:
        if k not in vistas:
            vistas.append(k)
    for cat in datos["categorias"]:
        if cat_id and cat["id"] != cat_id:
            continue
        for k in cat.get("palabras_clave") or []:
            if k not in vistas:
                vistas.append(k)
        if codigo:
            for r in cat["recursos"]:
                if r["codigo"] == codigo:
                    for k in r.get("palabras_clave") or []:
                        if k not in vistas:
                            vistas.append(k)
    return vistas


def upsert_categoria(nombre, descripcion="", cat_id=None, palabras_clave=None):
    datos = leer()
    cat_id = (cat_id or _slug(nombre)).strip()
    for c in datos["categorias"]:
        if c["id"] == cat_id:
            c["nombre"] = nombre.strip() or c["nombre"]
            if descripcion is not None:
                c["descripcion"] = descripcion.strip()
            if palabras_clave is not None:
                c["palabras_clave"] = _listar(palabras_clave)
            return guardar(datos)
    datos["categorias"].append({
        "id": cat_id, "nombre": nombre.strip() or cat_id,
        "descripcion": (descripcion or "").strip(),
        "palabras_clave": _listar(palabras_clave), "recursos": [],
    })
    return guardar(datos)


def eliminar_categoria(cat_id):
    datos = leer()
    antes = len(datos["categorias"])
    datos["categorias"] = [c for c in datos["categorias"] if c["id"] != cat_id]
    if len(datos["categorias"]) == antes:
        raise ValueError(f"No existe la categoría «{cat_id}».")
    return guardar(datos)


def upsert_recurso(cat_id, recurso):
    datos = leer()
    cat = next((c for c in datos["categorias"] if c["id"] == cat_id), None)
    if not cat:
        raise ValueError(f"No existe la categoría «{cat_id}».")
    codigo = str(recurso.get("codigo") or "").strip().upper()
    if not codigo:
        raise ValueError("El código del recurso es obligatorio.")
    if not (recurso.get("nombre") or "").strip():
        raise ValueError("El nombre del recurso es obligatorio.")
    nuevo = _recurso_a_json(codigo, recurso)
    for i, r in enumerate(cat["recursos"]):
        if r["codigo"] == codigo:
            merged = dict(r)
            merged.update(nuevo)
            cat["recursos"][i] = _recurso_a_json(codigo, merged)
            return guardar(datos)
    cat["recursos"].append(nuevo)
    return guardar(datos)


def eliminar_recurso(cat_id, codigo):
    datos = leer()
    cat = next((c for c in datos["categorias"] if c["id"] == cat_id), None)
    if not cat:
        raise ValueError(f"No existe la categoría «{cat_id}».")
    codigo = codigo.strip().upper()
    antes = len(cat["recursos"])
    cat["recursos"] = [r for r in cat["recursos"] if r["codigo"] != codigo]
    if len(cat["recursos"]) == antes:
        raise ValueError(f"No existe el recurso «{codigo}» en «{cat_id}».")
    return guardar(datos)


def agregar_palabra_clave(texto, alcance="global", cat_id=None, codigo=None):
    texto = (texto or "").strip()
    if not texto:
        raise ValueError("La palabra clave no puede estar vacía.")
    datos = leer()
    if alcance == "global":
        if texto not in datos["palabras_clave_globales"]:
            datos["palabras_clave_globales"].append(texto)
        return guardar(datos)
    cat = next((c for c in datos["categorias"] if c["id"] == cat_id), None)
    if not cat:
        raise ValueError(f"No existe la categoría «{cat_id}».")
    if alcance == "categoria":
        if texto not in cat["palabras_clave"]:
            cat["palabras_clave"].append(texto)
        return guardar(datos)
    if alcance == "recurso":
        codigo_n = (codigo or "").strip().upper()
        for r in cat["recursos"]:
            if r["codigo"] == codigo_n:
                if texto not in r["palabras_clave"]:
                    r["palabras_clave"].append(texto)
                return guardar(datos)
        raise ValueError(f"No existe el recurso «{codigo_n}».")
    raise ValueError("Alcance inválido: use global, categoria o recurso.")


def quitar_palabra_clave(texto, alcance="global", cat_id=None, codigo=None):
    texto = (texto or "").strip()
    datos = leer()
    if alcance == "global":
        datos["palabras_clave_globales"] = [k for k in datos["palabras_clave_globales"] if k != texto]
        return guardar(datos)
    cat = next((c for c in datos["categorias"] if c["id"] == cat_id), None)
    if not cat:
        raise ValueError(f"No existe la categoría «{cat_id}».")
    if alcance == "categoria":
        cat["palabras_clave"] = [k for k in cat["palabras_clave"] if k != texto]
        return guardar(datos)
    if alcance == "recurso":
        codigo_n = (codigo or "").strip().upper()
        for r in cat["recursos"]:
            if r["codigo"] == codigo_n:
                r["palabras_clave"] = [k for k in r["palabras_clave"] if k != texto]
                return guardar(datos)
        raise ValueError(f"No existe el recurso «{codigo_n}».")
    raise ValueError("Alcance inválido.")
