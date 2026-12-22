"""Entrega de Scraping Juridico a n8n (correo a Alta Gerencia), APARTE
de Bonos y de Ciberseguridad.

Al terminar cada corrida (manual o de la agenda flexible), el motor hace
POST al webhook propio de Juridico (``JURIDICO_N8N_WEBHOOK_URL`` en el
.env, path ``juridico-vigilancia-normativa``) con el resumen de
Vigilancia Normativa, las novedades con impacto y el HTML del correo
(tarjetas azules, la estetica de referencia que va SOLO en el correo).

El flujo de n8n manda el correo a la Alta Gerencia SIN adjuntos:
este flujo nunca envia Excel.

Variables (.env):
  JURIDICO_N8N_WEBHOOK_URL  Production URL del webhook de Juridico.
  JURIDICO_CORREO_VIA       n8n (defecto si hay webhook): el correo sale
                            desde n8n; si el POST falla, respaldo por
                            Outlook/SMTP del motor.
                            outlook: el correo sale del motor y el
                            payload va con enviar_correo_desde_n8n=false
                            (el flujo registra pero NO duplica el correo).

Destinatarios: los de Juridico (Alta Gerencia), guardados en el visual
Juridico -> "Correo a Alta Gerencia" (resultados_juridico/
destinatarios.json). Nunca se mezclan con Bonos ni Ciberseguridad.
"""
import json
import time
from pathlib import Path

import requests

try:  # La red corporativa intercepta TLS con su propio certificado.
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass

try:
    from app import bonos_correo, juridico_correo
    from app.bonos_correo import _get
except ImportError:
    import bonos_correo  # type: ignore
    import juridico_correo  # type: ignore
    from bonos_correo import _get  # type: ignore


def webhook_configurado():
    return bool(_get("JURIDICO_N8N_WEBHOOK_URL"))


def via():
    v = (_get("JURIDICO_CORREO_VIA") or "").strip().lower()
    if v in ("n8n", "outlook"):
        return v
    return "n8n" if webhook_configurado() else "outlook"


def construir_payload(resultado, correo_desde_n8n=True):
    a = resultado["analisis"]
    # Solo novedades NUEVAS con impacto: lo ya reportado en corridas
    # anteriores no se vuelve a enviar en el correo.
    novedades_impacto = [n for n in a.get("novedades", [])
                         if n.get("con_impacto") and n.get("nueva", True)]
    return {
        "evento": "vigilancia_normativa_juridico",
        "generado_en": resultado.get("generado_en"),
        "inicio": resultado["inicio"],
        "fin": resultado["fin"],
        "desde": resultado.get("desde") or resultado["inicio"],
        "hasta": resultado.get("hasta") or resultado["fin"],
        "fecha_scraping": resultado.get("fecha_scraping") or resultado.get("generado_en"),
        "modo_franja": resultado.get("modo_franja") or "",
        "destino": juridico_correo.destino(),
        "asunto_sugerido": (f"[Vigilancia Normativa] {a.get('con_impacto', 0)} novedad(es) - "
                            f"{resultado['inicio']} a {resultado['fin']}"),
        "resumen_ejecutivo": a.get("resumen_ejecutivo", ""),
        "total": a.get("total", 0),
        "con_impacto": a.get("con_impacto", 0),
        "proyectos": a.get("proyectos", 0),
        "expedidas": a.get("expedidas", 0),
        # Solo las novedades CON impacto (las que van en el correo).
        "novedades": novedades_impacto,
        "fuentes_consultadas": a.get("fuentes_consultadas", []),
        # Correo ya armado por el motor (tarjetas azules + texto plano),
        # para que el nodo Code de n8n no tenga que reconstruirlo.
        # Sin Excel: este flujo nunca manda adjuntos.
        "html_correo": juridico_correo.construir_html(resultado),
        "texto_correo": juridico_correo.construir_texto(resultado),
        "enviar_correo_desde_n8n": bool(correo_desde_n8n),
    }


def entregar(resultado, correo_desde_n8n=True, webhook_url=None):
    """POST al webhook de Juridico. Devuelve {enviado, destino, motivo, ...}."""
    payload = construir_payload(resultado, correo_desde_n8n=correo_desde_n8n)
    carpeta = Path(resultado["carpeta"]); carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "entrega_n8n_juridico.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    url = (webhook_url or _get("JURIDICO_N8N_WEBHOOK_URL")).strip()
    if not url:
        return {"enviado": False, "transporte": "n8n", "destino": payload["destino"],
                "motivo": "JURIDICO_N8N_WEBHOOK_URL no esta en el .env: el payload quedo en "
                          f"{carpeta / 'entrega_n8n_juridico.json'} y n8n NO recibio nada. "
                          "Configura el webhook del flujo de Juridico e intentalo de nuevo."}
    print(f"Activando flujo n8n de Juridico: POST {url} ...")
    ultimo_error = None
    r = None
    for intento in range(3):
        try:
            r = requests.post(url, json=payload, timeout=120)
            r.raise_for_status()
            break
        except Exception as e:
            ultimo_error = e
            print(f"  n8n juridico intento {intento + 1}/3 fallo: {type(e).__name__}")
            if intento < 2:
                time.sleep(8 * (intento + 1))
    else:
        return {"enviado": False, "transporte": "n8n", "destino": payload["destino"],
                "motivo": f"n8n no recibio la activacion ({type(ultimo_error).__name__}): "
                          f"{ultimo_error}. El payload quedo en {carpeta / 'entrega_n8n_juridico.json'}."}
    return {"enviado": True, "transporte": "n8n", "destino": payload["destino"],
            "estado_http": r.status_code,
            "motivo": f"Flujo n8n de Juridico activado (HTTP {r.status_code}): "
                      f"el correo a Alta Gerencia saldra desde n8n hacia {payload['destino']}."}
