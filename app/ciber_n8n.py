"""Entrega de Ciberseguridad a n8n (correo + aviso en Teams), APARTE de Bonos.

Al terminar cada corrida (manual o de la agenda flexible), el motor hace
POST al webhook propio de Ciber (``CIBER_N8N_WEBHOOK_URL`` en el .env,
path ``ciber-vulnerabilidades``) con el resumen NVD/KEV, la tabla por
recurso y el Excel acumulativo en base64.

El flujo de n8n manda el correo (con el Excel adjunto) y publica el
resumen en el grupo de Teams de Ciberseguridad. El mensaje de Teams NO
lleva el Excel: cierra invitando a abrir el correo de la corrida, donde
va el Excel acumulativo completo.

Variables (.env):
  CIBER_N8N_WEBHOOK_URL  Production URL del webhook de Ciber.
  CIBER_CORREO_VIA       n8n (defecto si hay webhook): el correo sale
                         desde n8n y Teams tambien; si el POST falla,
                         respaldo por Outlook/SMTP del motor.
                         outlook: el correo sale del motor y n8n solo
                         publica en Teams (payload con
                         enviar_correo_desde_n8n=false).
  TEAMS_CIBER_CHAT_ID / TEAMS_CIBER_LINK
                         Grupo de Teams destino (por defecto, el grupo
                         indicado por la usuaria el 2026-12-21).
"""
import base64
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
    from app import bonos_correo, ciber_destinatarios, ciber_vuln
    from app.bonos_correo import _get
    from app.ciber_destinatarios import destino
except ImportError:
    import bonos_correo  # type: ignore
    import ciber_destinatarios  # type: ignore
    import ciber_vuln  # type: ignore
    from bonos_correo import _get  # type: ignore
    from ciber_destinatarios import destino  # type: ignore

# Grupo de Teams (chat de grupo, no canal) indicado por la usuaria.
TEAMS_CHAT_ID_DEFECTO = "19:8585099d3aa643b9bc573350e8f25b68@thread.v2"
TEAMS_LINK_DEFECTO = ("https://teams.microsoft.com/l/chat/"
                      "19%3A8585099d3aa643b9bc573350e8f25b68%40thread.v2/conversations"
                      "?context=%7B%22contextType%22%3A%22chat%22%7D")


def teams_chat_id():
    return (_get("TEAMS_CIBER_CHAT_ID") or TEAMS_CHAT_ID_DEFECTO).strip()


def teams_link():
    return (_get("TEAMS_CIBER_LINK") or TEAMS_LINK_DEFECTO).strip()


def webhook_configurado():
    return bool(_get("CIBER_N8N_WEBHOOK_URL"))


def via():
    v = (_get("CIBER_CORREO_VIA") or "").strip().lower()
    if v in ("n8n", "outlook"):
        return v
    return "n8n" if webhook_configurado() else "outlook"


def mensaje_teams(resultado):
    """Resumen corto para Teams, cerrando con la invitacion al correo."""
    a = resultado["analisis"]
    nivel = "EN PELIGRO posible" if a["en_peligro"] else (
        "hay novedades por revisar" if a["nuevos"] else "sin novedades criticas")
    lineas = [
        f"Ciberseguridad - {resultado['inicio']} a {resultado['fin']} - {nivel}",
        f"Scraping hecho el: {resultado.get('fecha_scraping') or resultado.get('generado_en') or ''}",
        f"Franja consultada: {resultado.get('desde') or resultado['inicio']} a "
        f"{resultado.get('hasta') or resultado['fin']} (Colombia)",
        "",
        a.get("resumen_ejecutivo", ""),
        "",
        "Por recurso:",
    ]
    for p in a.get("por_recurso", []):
        lineas.append(f"- {p['nombre']} ({p.get('categoria', '')}) - {p['nivel']}: {p.get('detalle', '')}")
    if a.get("hallazgos"):
        lineas += ["", "Hallazgos (publicado - scraping):"]
        for hl in a["hallazgos"]:
            lineas.append(f"- {hl['cve']} - {hl['recurso']} - publicado: {hl['fecha_publicacion']} "
                          f"- scraping: {hl['fecha_scraping']} - {hl['criticidad']}")
    lineas += [
        "",
        f"Nuevas: {a.get('nuevos', 0)} - En peligro: {a.get('en_peligro', 0)} - "
        f"Filas nuevas en el Registro: {a.get('agregados_excel', 0)}",
        "",
        "Revisa el correo de esta ejecución: ahi va adjunto el Excel acumulativo "
        "Gestion_Vulnerabilidades_Boletines_Externos.xlsx (Registro + Tablero KPI). "
        "En Teams solo va este resumen, sin adjunto.",
        "EN PELIGRO = CVE critica o con explotacion activa (CISA KEV) que coincide "
        "con un recurso: confirmar la version instalada antes de declarar afectacion.",
    ]
    return "\n".join(lineas)


def construir_payload(resultado, correo_desde_n8n=True):
    a = resultado["analisis"]
    ruta_excel = Path(resultado["excel"])
    excel_b64 = ""
    if ruta_excel.is_file():
        excel_b64 = base64.b64encode(ruta_excel.read_bytes()).decode("ascii")
    nivel = "EN PELIGRO" if a["en_peligro"] else (
        "hay novedades" if a["nuevos"] else "sin novedades criticas")
    return {
        "evento": "monitor_ciber_vulnerabilidades",
        "generado_en": resultado.get("generado_en"),
        "inicio": resultado["inicio"],
        "fin": resultado["fin"],
        "destino": destino(),
        "asunto_sugerido": (f"Ciberseguridad - {resultado['inicio']} a {resultado['fin']} - "
                            f"{nivel} - {a.get('nuevos', 0)} nueva(s)"),
        "hay_peligro": bool(a["en_peligro"]),
        "en_peligro": a.get("en_peligro", 0),
        "nuevos": a.get("nuevos", 0),
        "desde": resultado.get("desde") or resultado["inicio"],
        "hasta": resultado.get("hasta") or resultado["fin"],
        "fecha_scraping": resultado.get("fecha_scraping") or resultado.get("generado_en"),
        "modo_franja": resultado.get("modo_franja") or "",
        "hallazgos": a.get("hallazgos", []),
        "resumen_ejecutivo": a.get("resumen_ejecutivo", ""),
        "fuente_analisis": a.get("fuente", "NVD + CISA KEV"),
        "por_recurso": a.get("por_recurso", []),
        "metricas": {"boletines": a.get("boletines", 0),
                      "agregados_excel": a.get("agregados_excel", 0)},
        "excel_nombre": ruta_excel.name,
        "excel_base64": excel_b64,
        "excel_ruta_local": str(ruta_excel),
        # Teams: grupo (chat) destino y texto listo para publicar.
        "teams_chat_id": teams_chat_id(),
        "teams_link": teams_link(),
        "mensaje_teams": mensaje_teams(resultado),
        "enviar_correo_desde_n8n": bool(correo_desde_n8n),
        # Correo ya armado con la plantilla común de los scrapings.
        "html_correo": ciber_vuln.construir_html(resultado),
    }


def entregar(resultado, correo_desde_n8n=True, webhook_url=None):
    """POST al webhook de Ciber. Devuelve {enviado, destino, motivo, ...}."""
    payload = construir_payload(resultado, correo_desde_n8n=correo_desde_n8n)
    carpeta = Path(resultado["carpeta"]); carpeta.mkdir(parents=True, exist_ok=True)
    guardado = dict(payload); guardado.pop("excel_base64", None)
    guardado["excel_base64"] = f"<{len(payload['excel_base64'])} caracteres; ver entrega en n8n>"
    (carpeta / "entrega_n8n_ciber.json").write_text(
        json.dumps(guardado, ensure_ascii=False, indent=2), encoding="utf-8")
    url = (webhook_url or _get("CIBER_N8N_WEBHOOK_URL")).strip()
    if not url:
        return {"enviado": False, "transporte": "n8n", "destino": payload["destino"],
                "teams_chat_id": payload["teams_chat_id"],
                "motivo": "CIBER_N8N_WEBHOOK_URL no esta en el .env: el payload quedo en "
                          f"{carpeta / 'entrega_n8n_ciber.json'} y n8n/Teams NO recibieron nada."}
    print(f"Activando flujo n8n de Ciberseguridad: POST {url} ...")
    ultimo_error = None
    r = None
    for intento in range(3):
        try:
            r = requests.post(url, json=payload, timeout=120)
            r.raise_for_status()
            break
        except Exception as e:
            ultimo_error = e
            print(f"  n8n ciber intento {intento + 1}/3 fallo: {type(e).__name__}")
            if intento < 2:
                time.sleep(8 * (intento + 1))
    else:
        return {"enviado": False, "transporte": "n8n", "destino": payload["destino"],
                "teams_chat_id": payload["teams_chat_id"],
                "motivo": f"n8n no recibio la activacion ({type(ultimo_error).__name__}): "
                          f"{ultimo_error}. El payload quedo en {carpeta / 'entrega_n8n_ciber.json'}."}
    return {"enviado": True, "transporte": "n8n", "destino": payload["destino"],
            "estado_http": r.status_code, "teams_chat_id": payload["teams_chat_id"],
            "motivo": f"Flujo n8n de Ciberseguridad activado (HTTP {r.status_code}): "
                      f"correo hacia {payload['destino']} y aviso al grupo de Teams "
                      f"{payload['teams_chat_id']}."}
