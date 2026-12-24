"""Agenda flexible de Scraping Jurídico (sin horario por defecto).

El usuario decide la programación desde el visual, como en Bonos pero
con más opciones:

  diario    -> una o varias horas cada día (p. ej. 07:00, 19:00)
  semanal   -> día(s) de la semana + una hora (p. ej. lunes y jueves 08:00)
  intervalo -> cada X horas desde la última corrida programada

Por defecto viene APAGADA y sin horas: no corre nada sola hasta que el
usuario la configure. La corrida manual («Ejecutar ahora») siempre está
disponible, con o sin agenda.

Mientras el motor esté encendido, un hilo revisa cada 30 s. Si el PC
estaba apagado a la hora programada pero enciende después ese mismo
día/slot, corre al encender (una sola vez por slot).
"""
import json
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

try:
    from app.juridico_normas import CARPETA, COLOMBIA
except ImportError:
    from juridico_normas import CARPETA, COLOMBIA  # type: ignore

_RUTA = CARPETA / "agenda_juridico.json"
_lock = threading.Lock()
_lanzar = None
_hilo_iniciado = False

DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MODOS = ("diario", "semanal", "intervalo")


def _defecto():
    return {"activo": False, "modo": "diario", "horas": [], "dias": [],
            "hora_semanal": "08:00", "cada_horas": 24,
            "horas_ventana": 168, "enviar_correo": True,
            "ultimas_claves": [], "ultima_inicio": "", "ultimo_usuario": "",
            "categoria_id": "", "intervalo_base": ""}


def _hora_ok(valor):
    try:
        h, m = str(valor).split(":")
        return f"{max(0, min(23, int(h))):02d}:{max(0, min(59, int(m))):02d}"
    except Exception:
        return None


def leer_horas(horas):
    out = []
    for h in horas or []:
        ok = _hora_ok(h)
        if ok and ok not in out:
            out.append(ok)
    return sorted(out)


def leer():
    datos = _defecto()
    try:
        guardado = json.loads(_RUTA.read_text(encoding="utf-8"))
        if isinstance(guardado, dict):
            datos.update(guardado)
    except (OSError, json.JSONDecodeError):
        pass
    datos["modo"] = datos["modo"] if datos.get("modo") in MODOS else "diario"
    datos["horas"] = leer_horas(datos.get("horas"))
    dias = []
    for d in datos.get("dias") or []:
        try:
            d = int(d) % 7
        except Exception:
            continue
        if d not in dias:
            dias.append(d)
    datos["dias"] = sorted(dias)
    datos["hora_semanal"] = _hora_ok(datos.get("hora_semanal")) or "08:00"
    datos["cada_horas"] = max(1, min(720, int(datos.get("cada_horas") or 12)))
    datos["activo"] = bool(datos["activo"])
    datos["horas_ventana"] = max(1, min(720, int(datos.get("horas_ventana") or 24)))
    datos["ultimas_claves"] = list(datos.get("ultimas_claves") or [])[-21:]
    return datos


def guardar(datos):
    anterior = leer()
    limpio = _defecto()
    limpio.update({k: datos.get(k, limpio[k]) for k in limpio})
    limpio = {**limpio}
    # normalizar reutilizando leer() sobre lo limpio
    tmp = dict(limpio)
    limpio["modo"] = tmp["modo"] if tmp.get("modo") in MODOS else "diario"
    limpio["horas"] = leer_horas(tmp.get("horas"))
    limpio["dias"] = sorted({int(d) % 7 for d in (tmp.get("dias") or []) if str(d).lstrip("-").isdigit()})
    limpio["hora_semanal"] = _hora_ok(tmp.get("hora_semanal")) or "08:00"
    limpio["cada_horas"] = max(1, min(720, int(tmp.get("cada_horas") or 12)))
    limpio["activo"] = bool(tmp["activo"])
    limpio["enviar_correo"] = bool(tmp["enviar_correo"])
    limpio["horas_ventana"] = max(1, min(720, int(tmp.get("horas_ventana") or 24)))
    limpio["ultimas_claves"] = list(tmp.get("ultimas_claves") or [])[-21:]
    # Al activar el intervalo (o cambiar cada_horas) la cuenta arranca ahora.
    if limpio["activo"] and limpio["modo"] == "intervalo" and (
            not anterior.get("intervalo_base") or not anterior.get("activo")
            or anterior.get("modo") != "intervalo"
            or anterior.get("cada_horas") != limpio["cada_horas"]):
        limpio["intervalo_base"] = datetime.now(COLOMBIA).isoformat(timespec="seconds")
    _RUTA.parent.mkdir(parents=True, exist_ok=True)
    _RUTA.write_text(json.dumps(limpio, ensure_ascii=False, indent=2), encoding="utf-8")
    return limpio


def _proxima(datos, ahora=None):
    ahora = ahora or datetime.now(COLOMBIA)
    if not datos["activo"]:
        return None
    if datos["modo"] == "diario":
        if not datos["horas"]:
            return None
        candidatas = []
        for h in datos["horas"]:
            hh, mm = (int(x) for x in h.split(":"))
            obj = ahora.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if obj <= ahora:
                obj += timedelta(days=1)
            candidatas.append(obj)
        return min(candidatas)
    if datos["modo"] == "semanal":
        if not datos["dias"]:
            return None
        hh, mm = (int(x) for x in datos["hora_semanal"].split(":"))
        candidatas = []
        for d in datos["dias"]:
            obj = ahora.replace(hour=hh, minute=mm, second=0, microsecond=0)
            obj += timedelta(days=(d - ahora.weekday()) % 7)
            if obj <= ahora:
                obj += timedelta(days=7)
            candidatas.append(obj)
        return min(candidatas)
    # intervalo
    try:
        base = datetime.fromisoformat(datos["intervalo_base"])
    except Exception:
        base = ahora
    obj = base + timedelta(hours=datos["cada_horas"])
    while obj <= ahora:
        obj += timedelta(hours=datos["cada_horas"])
    return obj


def _descripcion(datos):
    if not datos["activo"]:
        return "Agenda apagada: solo ejecución manual con «Ejecutar ahora»."
    if datos["modo"] == "diario":
        return (f"Diario a las {', '.join(datos['horas']) or '—'} (Colombia), "
                f"ventana de {datos['horas_ventana']} h por ejecución.")
    if datos["modo"] == "semanal":
        dias = ", ".join(DIAS[d] for d in datos["dias"]) or "—"
        return (f"Semanal: {dias} a las {datos['hora_semanal']} (Colombia), "
                f"ventana de {datos['horas_ventana']} h por ejecución.")
    return (f"Cada {datos['cada_horas']} h, ventana de {datos['horas_ventana']} h por ejecución.")


def vista():
    datos = leer()
    proxima = _proxima(datos)
    return {**datos, "dias_nombres": list(DIAS), "descripcion": _descripcion(datos),
            "proxima": proxima.isoformat(timespec="minutes") if proxima else None,
            "ahora_colombia": datetime.now(COLOMBIA).isoformat(timespec="minutes")}


def registrar_lanzador(fn):
    global _lanzar
    _lanzar = fn


def _hay_corrida_en_curso():
    try:
        from app import tareas
    except ImportError:
        import tareas  # type: ignore
    return any(t.tipo == "juridico_normas" and t.estado == "en_curso" for t in tareas.TAREAS.values())


def _toca(datos, ahora):
    """(clave_slot, etiqueta) si toca correr ahora; (None, '') si no."""
    if datos["modo"] == "diario":
        for h in datos["horas"]:
            hh, mm = (int(x) for x in h.split(":"))
            if (ahora.hour, ahora.minute) >= (hh, mm):
                return f"{ahora.date().isoformat()}T{h}", f"diaria de las {h}"
        return None, ""
    if datos["modo"] == "semanal":
        if ahora.weekday() not in datos["dias"]:
            return None, ""
        hh, mm = (int(x) for x in datos["hora_semanal"].split(":"))
        if (ahora.hour, ahora.minute) < (hh, mm):
            return None, ""
        return (f"{ahora.date().isoformat()}T{datos['hora_semanal']}",
                f"semanal ({DIAS[ahora.weekday()]} {datos['hora_semanal']})")
    # intervalo: toca si ya pasó cada_horas desde la base/última corrida
    try:
        base = datetime.fromisoformat(datos["intervalo_base"])
    except Exception:
        return f"intervalo-{ahora:%Y%m%d%H}", "por intervalo (primera)"
    if ahora >= base + timedelta(hours=datos["cada_horas"]):
        slot = base + timedelta(hours=datos["cada_horas"])
        return f"intervalo-{slot:%Y%m%d%H%M}", f"por intervalo (cada {datos['cada_horas']} h)"
    return None, ""


def revisar():
    with _lock:
        datos = leer()
        if not datos["activo"] or _lanzar is None:
            return False
        if datos["modo"] == "diario" and not datos["horas"]:
            return False
        if datos["modo"] == "semanal" and not datos["dias"]:
            return False
        ahora = datetime.now(COLOMBIA)
        clave, etiqueta = _toca(datos, ahora)
        if not clave:
            return False
        if clave in set(datos.get("ultimas_claves") or []) or _hay_corrida_en_curso():
            return False
        datos.setdefault("ultimas_claves", []).append(clave)
        datos["ultimas_claves"] = datos["ultimas_claves"][-21:]
        datos["ultima_inicio"] = ahora.isoformat(timespec="seconds")
        if datos["modo"] == "intervalo":
            datos["intervalo_base"] = ahora.isoformat(timespec="seconds")
        guardar(datos)
        print(f"Agenda jurídica: corrida {etiqueta} (ventana {datos['horas_ventana']} h).")
        _lanzar(datos)
        return True


def _bucle():
    while True:
        time.sleep(30)
        try:
            revisar()
        except Exception as e:
            print(f"Agenda jurídica: {type(e).__name__}: {e}")


def iniciar():
    global _hilo_iniciado
    if _hilo_iniciado:
        return
    _hilo_iniciado = True
    threading.Thread(target=_bucle, name="agenda-juridico", daemon=True).start()
