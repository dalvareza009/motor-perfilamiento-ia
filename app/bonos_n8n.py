"""Entrega del monitor de bonos a n8n: la interfaz ya NO envia el correo.

Al terminar el scraping + analisis con el modelo local exclusivo de bonos,
el motor hace POST al webhook de n8n (BONOS_N8N_WEBHOOK_URL en el .env) con
un JSON que trae todo lo que el flujo necesita para condensar y enviar el
correo desde n8n:

  evento, periodo, destino, hay_relevancia, resumen_ejecutivo (del LLM
  local), por_bono (nivel/que cambio/por que importa/evidencias/hito),
  preguntas_pendientes, metricas y el Excel en base64 con su nombre.

El payload completo (sin el base64) queda guardado en la carpeta de la
corrida como ``entrega_n8n.json``. Si el webhook no esta configurado o
n8n no responde, se devuelve enviado=False con el motivo: no se finge el
envio y el correo tampoco sale desde la interfaz.
"""
import base64
import json
import time
from pathlib import Path

import requests

try:  # La red corporativa intercepta TLS con su propio certificado, que
    # Python no trae de fabrica: usar el almacen de certificados de Windows.
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass

try:
    from app import bonos_correo
    from app.bonos_correo import _get, destino, estado_asunto
except ImportError:
    import bonos_correo  # type: ignore
    from bonos_correo import _get, destino, estado_asunto  # type: ignore


def webhook_configurado():
    return bool(_get("BONOS_N8N_WEBHOOK_URL"))


def construir_payload(resultado):
    a = resultado["analisis"]
    ruta_excel = Path(resultado["excel"])
    excel_b64 = ""
    if ruta_excel.is_file():
        excel_b64 = base64.b64encode(ruta_excel.read_bytes()).decode("ascii")
    asunto_estado = estado_asunto(a)
    return {
        "evento": "monitor_bonos_semanal",
        "generado_en": resultado.get("generado_en"),
        "inicio": resultado["inicio"],
        "fin": resultado["fin"],
        "destino": destino(),
        "asunto_sugerido": (f"Monitor semanal de bonos viales · {resultado['inicio']} a "
                            f"{resultado['fin']} · {asunto_estado}"),
        "hay_relevancia": bool(a.get("hay_relevancia")),
        "resumen_ejecutivo": a.get("resumen_ejecutivo", ""),
        "fuente_analisis": a.get("fuente", ""),
        "por_bono": a.get("por_bono", []),
        "preguntas_pendientes": a.get("preguntas_pendientes", []),
        "metricas": {
            "noticias_unicas": a.get("noticias_unicas", 0),
            "relaciones": a.get("relaciones", 0),
            "consultas": a.get("consultas", {}),
            "bloqueado_por_google": bool(a.get("bloqueado_por_google")),
        },
        "excel_nombre": ruta_excel.name,
        "excel_base64": excel_b64,
        "excel_ruta_local": str(ruta_excel),
        # Correo ya armado con la plantilla común de los scrapings.
        "html_correo": bonos_correo.construir_html(resultado),
    }


def entregar(resultado, webhook_url=None):
    """POST al webhook de n8n. Devuelve {enviado, destino, motivo, ...}."""
    payload = construir_payload(resultado)
    carpeta = Path(resultado["carpeta"]); carpeta.mkdir(parents=True, exist_ok=True)
    guardado = dict(payload); guardado.pop("excel_base64", None)
    guardado["excel_base64"] = f"<{len(payload['excel_base64'])} caracteres; ver entrega en n8n>"
    (carpeta / "entrega_n8n.json").write_text(
        json.dumps(guardado, ensure_ascii=False, indent=2), encoding="utf-8")
    url = (webhook_url or _get("BONOS_N8N_WEBHOOK_URL")).strip()
    if not url:
        return {"enviado": False, "transporte": "n8n", "destino": payload["destino"],
                "motivo": "BONOS_N8N_WEBHOOK_URL no esta en el .env: el payload quedo en "
                          f"{carpeta / 'entrega_n8n.json'} y el correo NO se envio. Configura el "
                          "webhook del flujo de n8n e intentalo de nuevo."}
    print(f"Activando flujo de n8n: POST {url} …")
    ultimo_error = None
    for intento in range(3):
        try:
            r = requests.post(url, json=payload, timeout=120)
            r.raise_for_status()
            break
        except Exception as e:
            ultimo_error = e
            print(f"  n8n intento {intento + 1}/3 fallo: {type(e).__name__}")
            if intento < 2:
                time.sleep(8 * (intento + 1))
    else:
        detalle = ""
        try:
            detalle = (f" HTTP {ultimo_error.response.status_code}"
                       if getattr(ultimo_error, "response", None) is not None else "")
        except Exception:
            pass
        return {"enviado": False, "transporte": "n8n", "destino": payload["destino"],
                "motivo": f"n8n no recibio la activacion ({type(ultimo_error).__name__}{detalle}): "
                          f"{ultimo_error}. El payload quedo en {carpeta / 'entrega_n8n.json'}."}
    return {"enviado": True, "transporte": "n8n", "destino": payload["destino"],
            "estado_http": r.status_code,
            "motivo": f"Flujo de n8n activado (HTTP {r.status_code}): el correo con el Excel "
                      f"saldra desde n8n hacia {payload['destino']}."}


def _enviar_outlook(resultado):
    """Envio real del correo desde Outlook de escritorio."""
    try:
        return bonos_correo.enviar(resultado)
    except Exception as e:
        return {"enviado": False, "transporte": "outlook", "destino": destino(),
                "motivo": f"Outlook no pudo enviar: {type(e).__name__}: {e}"}


def entregar_siempre(resultado):
    """El correo debe salir en TODA corrida.

    El webhook de n8n responde HTTP 200 apenas recibe el POST
    (responseMode=onReceived), sin esperar a que el nodo de correo termine.
    Por eso un 200 NO garantiza que el correo haya salido. El envio real lo
    hace Outlook de escritorio; n8n sigue recibiendo la activacion.

    BONOS_CORREO_VIA:
      outlook (defecto) → Outlook manda el correo; n8n solo si Outlook falla
      n8n               → solo n8n (con respaldo Outlook si el POST falla)
      ambos             → Outlook y n8n (puede llegar el correo dos veces)
    """
    via = (_get("BONOS_CORREO_VIA") or "outlook").strip().lower()
    n8n_res = None
    out_res = None

    if via in ("n8n", "ambos"):
        n8n_res = entregar(resultado)

    if via in ("outlook", "ambos") or (
            via == "n8n" and not (n8n_res or {}).get("enviado")
            and _get("BONOS_RESPALDO_OUTLOOK", "1").lower() not in ("0", "false", "no")):
        if via == "n8n":
            print(f"n8n no confirmo activacion. Enviando por Outlook…")
        else:
            print("Enviando correo por Outlook (via garantizada)…")
        out_res = _enviar_outlook(resultado)

    # En modo outlook, n8n queda como respaldo: activarlo siempre
    # mandaba un segundo correo con el diseño del flujo.
    if via == "outlook" and not (out_res or {}).get("enviado") and webhook_configurado():
        try:
            n8n_res = entregar(resultado)
        except Exception as e:
            n8n_res = {"enviado": False, "transporte": "n8n", "destino": destino(),
                       "motivo": f"Activacion n8n fallo: {type(e).__name__}: {e}"}

    if via == "outlook":
        res = out_res or {"enviado": False, "destino": destino(),
                          "motivo": "No se intento Outlook."}
        res["n8n"] = n8n_res
        if out_res and out_res.get("enviado"):
            res["motivo"] = f"Correo enviado por Outlook a {out_res.get('destino')}."
            res["transporte"] = "outlook"
        elif n8n_res:
            res["motivo"] = f"{res.get('motivo', '')} · Respaldo n8n: {n8n_res.get('motivo', '')}"
            res["enviado"] = bool(n8n_res.get("enviado"))
    elif via == "ambos":
        res = {
            "enviado": bool((out_res or {}).get("enviado") or (n8n_res or {}).get("enviado")),
            "destino": destino(),
            "transporte": "ambos",
            "outlook": out_res,
            "n8n": n8n_res,
            "motivo": (f"Outlook: {(out_res or {}).get('motivo', '—')} | "
                       f"n8n: {(n8n_res or {}).get('motivo', '—')}"),
        }
    else:  # n8n
        if out_res and out_res.get("enviado"):
            res = out_res
            res["motivo"] = (f"RESPALDO Outlook tras fallo de n8n · {out_res['motivo']} "
                             f"(n8n: {(n8n_res or {}).get('motivo', '')[:200]})")
            res["n8n"] = n8n_res
        else:
            res = n8n_res or {"enviado": False, "destino": destino(),
                              "motivo": "Sin entrega."}
            if out_res and not out_res.get("enviado"):
                res["motivo"] += f" · Respaldo Outlook: {out_res.get('motivo')}"

    _registrar_entrega(resultado, res)
    return res


def _registrar_entrega(resultado, res):
    """Deja constancia del envio en la corrida y en ultimo.json (auditable)."""
    resultado["correo"] = res
    contenido = json.dumps(resultado, ensure_ascii=False, indent=2)
    try:
        carpeta = Path(resultado["carpeta"])
        (carpeta / "resumen_semanal.json").write_text(contenido, encoding="utf-8")
        (carpeta / "entrega_resultado.json").write_text(
            json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        (carpeta.parent / "ultimo.json").write_text(contenido, encoding="utf-8")
    except OSError as e:
        print(f"No se pudo registrar el resultado del envio: {e}")
