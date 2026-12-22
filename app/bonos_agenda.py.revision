"""Agenda semanal del monitor de bonos.

El usuario elige un dia y una hora (hora de Colombia). Mientras el motor
este encendido, un hilo revisa cada 30 s y, si ya paso esa hora del dia
elegido y esta semana todavia no corrio, lanza la misma corrida que el
boton manual (scraping + modelo local + webhook de n8n).

Si el PC estaba apagado a la hora exacta pero se enciende mas tarde ese
mismo dia, igual corre una vez. Si se pierde el dia entero, espera a la
semana siguiente. No se lanza una segunda corrida si ya hay una en curso.
"""
import json
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

try:
    from app.bonos_noticias import COLOMBIA, CARPETA_SALIDA
except ImportError:
    from bonos_noticias import COLOMBIA, CARPETA_SALIDA  # type: ignore

DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_RUTA = CARPETA_SALIDA / "agenda.json"
_lock = threading.Lock()
_lanzar = None
_hilo_iniciado = False


def _defecto():
    return {"activo": False, "dia": 0, "hora": 8, "minuto": 0,
            "dias_ventana": 7, "enviar_correo": True,
            "ultima_semana": "", "ultima_inicio": "", "ultimo_usuario": ""}


def leer():
    datos = _defecto()
    try:
        guardado = json.loads(_RUTA.read_text(encoding="utf-8"))
        if isinstance(guardado, dict):
            datos.update(guardado)
    except (OSError, json.JSONDecodeError):
        pass
    datos["dia"] = int(datos["dia"]) % 7
    datos["hora"] = max(0, min(23, int(datos["hora"])))
    datos["minuto"] = max(0, min(59, int(datos["minuto"])))
    datos["activo"] = bool(datos["activo"])
    return datos


def guardar(datos):
    limpio = _defecto()
    limpio.update({k: datos.get(k, limpio[k]) for k in limpio})
    limpio["dia"] = int(limpio["dia"]) % 7
    limpio["hora"] = max(0, min(23, int(limpio["hora"])))
    limpio["minuto"] = max(0, min(59, int(limpio["minuto"])))
    limpio["activo"] = bool(limpio["activo"])
    limpio["enviar_correo"] = bool(limpio["enviar_correo"])
    limpio["dias_ventana"] = max(1, min(31, int(limpio["dias_ventana"] or 7)))
    _RUTA.parent.mkdir(parents=True, exist_ok=True)
    _RUTA.write_text(json.dumps(limpio, ensure_ascii=False, indent=2), encoding="utf-8")
    return limpio


def _proxima(datos, ahora=None):
    ahora = ahora or datetime.now(COLOMBIA)
    objetivo = ahora.replace(hour=datos["hora"], minute=datos["minuto"], second=0, microsecond=0)
    salto = (datos["dia"] - ahora.weekday()) % 7
    objetivo += timedelta(days=salto)
    if objetivo <= ahora:
        objetivo += timedelta(days=7)
    return objetivo


def vista():
    datos = leer()
    ahora = datetime.now(COLOMBIA)
    proxima = _proxima(datos, ahora) if datos["activo"] else None
    return {**datos, "dia_nombre": DIAS[datos["dia"]], "dias_nombres": list(DIAS),
            "proxima": proxima.isoformat(timespec="minutes") if proxima else None,
            "ahora_colombia": ahora.isoformat(timespec="minutes")}


def registrar_lanzador(fn):
    global _lanzar
    _lanzar = fn


def _hay_corrida_en_curso():
    try:
        from app import tareas
    except ImportError:
        import tareas  # type: ignore
    return any(t.tipo == "bonos_noticias" and t.estado == "en_curso" for t in tareas.TAREAS.values())


def revisar():
    """Lanza la corrida si toca. Devuelve True si la disparo."""
    with _lock:
        datos = leer()
        if not datos["activo"] or _lanzar is None:
            return False
        ahora = datetime.now(COLOMBIA)
        if ahora.weekday() != datos["dia"]:
            return False
        if (ahora.hour, ahora.minute) < (datos["hora"], datos["minuto"]):
            return False
        semana = ahora.strftime("%G-W%V")
        if datos.get("ultima_semana") == semana or _hay_corrida_en_curso():
            return False
        datos["ultima_semana"] = semana
        datos["ultima_inicio"] = ahora.isoformat(timespec="seconds")
        guardar(datos)
    print(f"Agenda de bonos: corrida semanal ({DIAS[datos['dia']]} {datos['hora']:02d}:{datos['minuto']:02d}).")
    _lanzar(datos)
    return True


def _bucle():
    while True:
        time.sleep(30)
        try:
            revisar()
        except Exception as e:
            print(f"Agenda de bonos: {type(e).__name__}: {e}")


def iniciar():
    global _hilo_iniciado
    if _hilo_iniciado:
        return
    _hilo_iniciado = True
    threading.Thread(target=_bucle, name="agenda-bonos", daemon=True).start()
