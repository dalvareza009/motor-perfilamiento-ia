"""Catalogo editable de categorias, bonos y palabras clave.

Los 6 bonos viales originales se siembran la primera vez. Todo lo demas
(categorias nuevas, bonos, keywords globales / por categoria / por bono)
queda en ``resultados_noticias_bonos/catalogo_bonos.json`` y se reutiliza
en corridas futuras.
"""
from __future__ import annotations

import json
import re
import threading
from copy import deepcopy
from pathlib import Path

try:
    from app.bonos_noticias import BONOS_SEMILLA
except ImportError:
    from bonos_noticias import BONOS_SEMILLA  # type: ignore

RAIZ = Path(__file__).resolve().parents[1]
RUTA = RAIZ / "resultados_noticias_bonos" / "catalogo_bonos.json"
_LOCK = threading.Lock()


def _listar(valor):
    if valor is None:
        return []
    if isinstance(valor, str):
        return [valor] if valor.strip() else []
    return [str(x) for x in valor if str(x).strip()]


def _bono_a_json(codigo, bono):
    out = {
        "codigo": codigo,
        "bono": bono.get("bono") or codigo,
        "emisor": bono.get("emisor") or "",
        "concesionaria": bono.get("concesionaria") or "",
        "vencimiento": bono.get("vencimiento") or "",
        "margen_uvr_pct": float(bono.get("margen_uvr_pct") or 0),
        "isin": bono.get("isin") or "",
        "alias": _listar(bono.get("alias")),
        "alias_titular": _listar(bono.get("alias_titular")),
        "fuertes": _listar(bono.get("fuertes")),
        "agencias": _listar(bono.get("agencias")) or ["Fitch"],
        "palabras_clave": _listar(bono.get("palabras_clave")),
    }
    if bono.get("nombre_calificacion"):
        out["nombre_calificacion"] = bono["nombre_calificacion"]
    if bono.get("consulta_adicional"):
        out["consulta_adicional"] = bono["consulta_adicional"]
    return out


def _semilla():
    return {
        "version": 1,
        "palabras_clave_globales": [
            "ANI", "vigencias futuras", "calificación crediticia", "notice to holders",
        ],
        "categorias": [
            {
                "id": "viales",
                "nombre": "Bonos viales",
                "descripcion": "Concesiones viales de la cartera (UDS, MDM, ARM, RAM, COS, P3).",
                "palabras_clave": [],
                "bonos": [_bono_a_json(c, b) for c, b in BONOS_SEMILLA.items()],
            }
        ],
    }


def _normalizar_catalogo(datos):
    datos = deepcopy(datos) if datos else _semilla()
    datos.setdefault("version", 1)
    datos["palabras_clave_globales"] = _listar(datos.get("palabras_clave_globales"))
    cats = []
    for cat in datos.get("categorias") or []:
        bonos_in = cat.get("bonos") or []
        if isinstance(bonos_in, dict):
            bonos_in = [_bono_a_json(c, b) for c, b in bonos_in.items()]
        bonos = []
        vistos = set()
        for b in bonos_in:
            codigo = str(b.get("codigo") or "").strip().upper()
            if not codigo or codigo in vistos:
                continue
            vistos.add(codigo)
            bonos.append(_bono_a_json(codigo, b))
        cats.append({
            "id": str(cat.get("id") or "").strip() or _slug(cat.get("nombre") or "categoria"),
            "nombre": (cat.get("nombre") or cat.get("id") or "Categoria").strip(),
            "descripcion": (cat.get("descripcion") or "").strip(),
            "palabras_clave": _listar(cat.get("palabras_clave")),
            "bonos": bonos,
        })
    datos["categorias"] = cats
    return datos


def _slug(texto):
    s = re.sub(r"[^a-z0-9]+", "-", (texto or "").casefold()).strip("-")
    return s[:40] or "categoria"


def leer():
    with _LOCK:
        if not RUTA.is_file():
            datos = _semilla()
            RUTA.parent.mkdir(parents=True, exist_ok=True)
            RUTA.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
            return deepcopy(datos)
        try:
            datos = json.loads(RUTA.read_text(encoding="utf-8"))
        except Exception:
            datos = _semilla()
        return _normalizar_catalogo(datos)


def guardar(datos):
    datos = _normalizar_catalogo(datos)
    with _LOCK:
        RUTA.parent.mkdir(parents=True, exist_ok=True)
        tmp = RUTA.with_suffix(".tmp")
        tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(RUTA)
    return datos


def vista():
    """Catalogo listo para la UI."""
    return leer()


def categoria(cat_id):
    cat_id = (cat_id or "viales").strip()
    for c in leer()["categorias"]:
        if c["id"] == cat_id:
            return c
    return None


def bonos_de(cat_id=None):
    """Dict codigo -> bono listo para scraping (tuplas donde aplica)."""
    cat = categoria(cat_id or "viales")
    if not cat:
        return {}
    out = {}
    for b in cat["bonos"]:
        codigo = b["codigo"]
        item = dict(b)
        for campo in ("alias", "alias_titular", "fuertes", "agencias", "palabras_clave"):
            item[campo] = tuple(item.get(campo) or ())
        out[codigo] = item
    return out


def palabras_clave_efectivas(cat_id, codigo_bono=None):
    """Globales + de la categoria + del bono, sin duplicados, orden de insercion."""
    datos = leer()
    vistas = []
    for k in datos.get("palabras_clave_globales") or []:
        if k not in vistas:
            vistas.append(k)
    cat = categoria(cat_id or "viales")
    if cat:
        for k in cat.get("palabras_clave") or []:
            if k not in vistas:
                vistas.append(k)
        if codigo_bono:
            for b in cat["bonos"]:
                if b["codigo"] == codigo_bono:
                    for k in b.get("palabras_clave") or []:
                        if k not in vistas:
                            vistas.append(k)
                    break
    return vistas


# ------------------------------------------------------------------ mutaciones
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
        "id": cat_id,
        "nombre": nombre.strip() or cat_id,
        "descripcion": (descripcion or "").strip(),
        "palabras_clave": _listar(palabras_clave),
        "bonos": [],
    })
    return guardar(datos)


def eliminar_categoria(cat_id):
    datos = leer()
    if cat_id == "viales":
        raise ValueError("La categoria «Bonos viales» es la base y no se puede eliminar.")
    antes = len(datos["categorias"])
    datos["categorias"] = [c for c in datos["categorias"] if c["id"] != cat_id]
    if len(datos["categorias"]) == antes:
        raise ValueError(f"No existe la categoria «{cat_id}».")
    return guardar(datos)


def upsert_bono(cat_id, bono):
    datos = leer()
    cat = next((c for c in datos["categorias"] if c["id"] == cat_id), None)
    if not cat:
        raise ValueError(f"No existe la categoria «{cat_id}».")
    codigo = str(bono.get("codigo") or "").strip().upper()
    if not codigo:
        raise ValueError("El codigo del bono es obligatorio.")
    if not (bono.get("bono") or "").strip():
        raise ValueError("El nombre del bono es obligatorio.")
    # Si no trae fuertes, usar el nombre como identificador minimo.
    if not bono.get("fuertes") and not bono.get("alias"):
        bono = dict(bono)
        bono["fuertes"] = [bono["bono"]]
        bono["alias"] = [bono["bono"]]
    nuevo = _bono_a_json(codigo, bono)
    for i, b in enumerate(cat["bonos"]):
        if b["codigo"] == codigo:
            # Conserva campos no enviados.
            merged = dict(b)
            merged.update({k: v for k, v in nuevo.items() if v or k in ("margen_uvr_pct", "palabras_clave")})
            cat["bonos"][i] = _bono_a_json(codigo, merged)
            return guardar(datos)
    cat["bonos"].append(nuevo)
    return guardar(datos)


def eliminar_bono(cat_id, codigo):
    datos = leer()
    cat = next((c for c in datos["categorias"] if c["id"] == cat_id), None)
    if not cat:
        raise ValueError(f"No existe la categoria «{cat_id}».")
    codigo = codigo.strip().upper()
    antes = len(cat["bonos"])
    cat["bonos"] = [b for b in cat["bonos"] if b["codigo"] != codigo]
    if len(cat["bonos"]) == antes:
        raise ValueError(f"No existe el bono «{codigo}» en «{cat_id}».")
    return guardar(datos)


def set_palabras_clave_globales(lista):
    datos = leer()
    datos["palabras_clave_globales"] = _listar(lista)
    return guardar(datos)


def set_palabras_clave_categoria(cat_id, lista):
    datos = leer()
    cat = next((c for c in datos["categorias"] if c["id"] == cat_id), None)
    if not cat:
        raise ValueError(f"No existe la categoria «{cat_id}».")
    cat["palabras_clave"] = _listar(lista)
    return guardar(datos)


def set_palabras_clave_bono(cat_id, codigo, lista):
    datos = leer()
    cat = next((c for c in datos["categorias"] if c["id"] == cat_id), None)
    if not cat:
        raise ValueError(f"No existe la categoria «{cat_id}».")
    codigo = codigo.strip().upper()
    bono = next((b for b in cat["bonos"] if b["codigo"] == codigo), None)
    if not bono:
        raise ValueError(f"No existe el bono «{codigo}».")
    bono["palabras_clave"] = _listar(lista)
    return guardar(datos)


def agregar_palabra_clave(texto, alcance="global", cat_id=None, codigo_bono=None):
    texto = (texto or "").strip()
    if not texto:
        raise ValueError("La palabra clave no puede estar vacia.")
    datos = leer()
    if alcance == "global":
        if texto not in datos["palabras_clave_globales"]:
            datos["palabras_clave_globales"].append(texto)
        return guardar(datos)
    if alcance == "categoria":
        cat = next((c for c in datos["categorias"] if c["id"] == cat_id), None)
        if not cat:
            raise ValueError(f"No existe la categoria «{cat_id}».")
        if texto not in cat["palabras_clave"]:
            cat["palabras_clave"].append(texto)
        return guardar(datos)
    if alcance == "bono":
        cat = next((c for c in datos["categorias"] if c["id"] == cat_id), None)
        if not cat:
            raise ValueError(f"No existe la categoria «{cat_id}».")
        codigo = (codigo_bono or "").strip().upper()
        for b in cat["bonos"]:
            if b["codigo"] == codigo:
                if texto not in b["palabras_clave"]:
                    b["palabras_clave"].append(texto)
                return guardar(datos)
        raise ValueError(f"No existe el bono «{codigo}».")
    raise ValueError("Alcance invalido: use global, categoria o bono.")


def quitar_palabra_clave(texto, alcance="global", cat_id=None, codigo_bono=None):
    texto = (texto or "").strip()
    datos = leer()
    if alcance == "global":
        datos["palabras_clave_globales"] = [k for k in datos["palabras_clave_globales"] if k != texto]
        return guardar(datos)
    if alcance == "categoria":
        cat = next((c for c in datos["categorias"] if c["id"] == cat_id), None)
        if not cat:
            raise ValueError(f"No existe la categoria «{cat_id}».")
        cat["palabras_clave"] = [k for k in cat["palabras_clave"] if k != texto]
        return guardar(datos)
    if alcance == "bono":
        cat = next((c for c in datos["categorias"] if c["id"] == cat_id), None)
        if not cat:
            raise ValueError(f"No existe la categoria «{cat_id}».")
        codigo = (codigo_bono or "").strip().upper()
        for b in cat["bonos"]:
            if b["codigo"] == codigo:
                b["palabras_clave"] = [k for k in b["palabras_clave"] if k != texto]
                return guardar(datos)
        raise ValueError(f"No existe el bono «{codigo}».")
    raise ValueError("Alcance invalido.")
