"""Correo de Scraping Jurídico a la Alta Gerencia (destinatarios propios).

Formato como el histórico de Vigilancia Normativa: una tarjeta azul por
novedad con Compañía(s) / Sector, Aspectos principales, Impacto,
Alcance/Cambios/Fechas/Vigencia y «Ver fuente». Sin adjuntos: este
correo nunca lleva Excel (el Excel es solo descarga interna del agente).

Destinatarios SOLO de Jurídico (Alta Gerencia): se eligen en el visual
Jurídico y persisten en resultados_juridico/destinatarios.json. No se
mezclan con Bonos/Ciber. Transporte: mismo Outlook/SMTP del motor.
"""
import html
import json
import re
import subprocess
from email.message import EmailMessage
from pathlib import Path

try:
    from app import bonos_correo
except ImportError:
    import bonos_correo  # type: ignore

RAIZ = Path(__file__).resolve().parents[1]
_RUTA_DEST = RAIZ / "resultados_juridico" / "destinatarios.json"

# Outlook con cuerpo HTML (tarjetas azules del formato de Vigilancia
# Normativa). El script generico del motor solo manda texto plano.
_PS_OUTLOOK_HTML = r"""
param([Parameter(Mandatory=$true)][string]$Para,
      [Parameter(Mandatory=$true)][string]$Asunto,
      [Parameter(Mandatory=$true)][string]$CuerpoHtmlArchivo,
      [string]$Adjunto = "")
$ErrorActionPreference = "Stop"
try {
    try { $outlook = [Runtime.InteropServices.Marshal]::GetActiveObject("Outlook.Application") }
    catch { $outlook = New-Object -ComObject Outlook.Application }
    $ns = $outlook.GetNamespace("MAPI")
    if ($ns.Accounts.Count -lt 1) { throw "Outlook no tiene ninguna cuenta configurada." }
    $mail = $outlook.CreateItem(0)
    $mail.To = $Para
    $mail.Subject = $Asunto
    $mail.HTMLBody = [IO.File]::ReadAllText($CuerpoHtmlArchivo, [Text.Encoding]::UTF8)
    if ($Adjunto -and (Test-Path $Adjunto)) { [void]$mail.Attachments.Add($Adjunto) }
    $mail.Send()
    Write-Output "ENVIADO"
} catch {
    Write-Error $_.Exception.Message
    exit 1
}
"""


def leer_destinatarios():
    datos = {"lista": [], "activos": []}
    try:
        guardado = json.loads(_RUTA_DEST.read_text(encoding="utf-8"))
        if isinstance(guardado, dict):
            datos.update(guardado)
    except (OSError, json.JSONDecodeError):
        pass
    lista = [bonos_correo._validar_email(e) for e in datos.get("lista") or []]
    lista = [e for e in dict.fromkeys(lista) if e]
    activos = [e for e in lista if e in {bonos_correo._validar_email(x) for x in datos.get("activos") or []}]
    return {"lista": lista, "activos": activos}


def guardar_destinatarios(datos):
    lista, vistos = [], set()
    for raw in (datos or {}).get("lista") or []:
        e = bonos_correo._validar_email(raw)
        if e and e not in vistos:
            vistos.add(e)
            lista.append(e)
    pedidas = {bonos_correo._validar_email(x) for x in (datos or {}).get("activos") or []}
    limpio = {"lista": lista, "activos": [e for e in lista if e in pedidas]}
    _RUTA_DEST.parent.mkdir(parents=True, exist_ok=True)
    _RUTA_DEST.write_text(json.dumps(limpio, ensure_ascii=False, indent=2), encoding="utf-8")
    return limpio


def destino():
    activos = leer_destinatarios()["activos"]
    return "; ".join(activos)


def _esc(s):
    return html.escape(str(s or ""))


def _tarjeta_html(n):
    filas = []
    if n["aspectos"]:
        filas.append(("Aspectos principales", n["aspectos"]))
    if n["sectores"]:
        pass
    # La fecha de publicación aparece UNA sola vez, con este rótulo.
    fecha_pub = n.get("fecha_publicacion_texto") or n.get("fecha_publicacion") or "Sin fecha de publicación en la fuente"
    if n.get("origen_fecha") and n.get("fecha_publicacion"):
        fecha_pub = f"{fecha_pub} ({n['origen_fecha']})"
    filas.append(("Fecha de publicación", fecha_pub))
    if n["es_proyecto"]:
        if n["cambios"]:
            filas.append(("Cambios vs. anterior", n["cambios"]))
        filas.append(("Límite de comentarios", n["limite_comentarios"] or
                      "Proyecto en trámite (la fuente no indica fecha límite)"))
        if n["vigencia"]:
            filas.append(("Entrada en vigencia", n["vigencia"]))
    else:
        if n["alcance"]:
            filas.append(("Alcance", n["alcance"]))
        filas.append(("Impacto principal", n["impacto"]))
        if n["cambios"]:
            filas.append(("Cambios vs. anterior", n["cambios"]))
        if n["vigencia"]:
            filas.append(("Entrada en vigencia", n["vigencia"]))
    if n.get("lectura_contenido"):
        filas.append(("Lectura del contenido", n["lectura_contenido"]))
    if n["procesos_afectados"]:
        filas.append(("Procesos que puede afectar", ", ".join(n["procesos_afectados"])))
    tabla = "".join(
        f'<tr><td style="padding:6px 10px;font-weight:bold;color:#1f3864;vertical-align:top;'
        f'width:170px;border-bottom:1px solid #dce6f1">{_esc(k)}</td>'
        f'<td style="padding:6px 10px;border-bottom:1px solid #dce6f1">{_esc(v)}</td></tr>'
        for k, v in filas)
    companias = ", ".join(n["companias"]) or "Sin impacto identificado (revisar)"
    tipo_txt = " (Proyecto para comentarios)" if n["es_proyecto"] else ""
    return f"""
<div style="border:1px solid #b8c6db;border-radius:6px;margin:18px 0;overflow:hidden;font-family:Arial,sans-serif">
  <div style="background:#1f3864;color:#fff;padding:12px 16px;font-size:17px;font-weight:bold">
    {_esc(n['titulo'])}{_esc(tipo_txt)}</div>
  <div style="background:#dce6f1;padding:7px 16px;font-size:13px">
    Compañía(s): <b>{_esc(companias)}</b> &nbsp;|&nbsp; Sector: {_esc(", ".join(n["sectores"]) or "—")}
    &nbsp;|&nbsp; Fuente: {_esc(n['entidad'])}</div>
  <table style="border-collapse:collapse;width:100%;font-size:14px">{tabla}</table>
  <div style="padding:9px 16px;font-size:13px">
    <a href="{_esc(n['enlace'])}" style="color:#1f5fa8">Ver fuente</a>
    <span style="color:#666"> · Encontrado en el scraping del {_esc(n['fecha_scraping'].replace('T', ' '))}</span></div>
</div>"""


def construir_html(resultado, con_adjunto=False):
    """HTML del correo (tarjetas azules, como el formato de referencia).

    Esta estetica vive SOLO en el correo que se envia; no es una vista
    del agente. El flujo de n8n nunca adjunta Excel: por eso el texto
    no anuncia adjunto (con_adjunto queda solo por compatibilidad).
    """
    a = resultado["analisis"]
    novedades = [n for n in a["novedades"] if n["con_impacto"] and n.get("nueva", True)]
    tarjetas = "".join(_tarjeta_html(n) for n in novedades)
    return f"""<div style="font-family:Arial,sans-serif;max-width:900px">
<h2 style="color:#1f3864">Vigilancia Normativa — {_esc(resultado['inicio'])} a {_esc(resultado['fin'])}</h2>
<p>Se identificaron <b>{a['con_impacto']} novedad(es) normativa(s)</b> con impacto potencial
para la compañía, de {a['total']} encontradas en las fuentes oficiales consultadas
({a['proyectos']} proyecto(s) para comentarios · {a['expedidas']} expedida(s)).</p>
<p style="font-size:13px;color:#444">Scraping hecho el {_esc(resultado['fecha_scraping'].replace('T', ' '))} (Colombia) ·
Franja consultada: {_esc(resultado['desde'].replace('T', ' '))} a {_esc(resultado['hasta'].replace('T', ' '))} ·
Revise cada norma en su fuente oficial (enlace «Ver fuente» en cada tarjeta).</p>
{tarjetas}
<p style="font-size:12px;color:#666">Mensaje generado automáticamente por Scraping Jurídico.
Verifique cada norma en la fuente oficial antes de actuar.</p></div>"""


def construir_texto(resultado):
    a = resultado["analisis"]
    lineas = [f"Vigilancia Normativa — {resultado['inicio']} a {resultado['fin']}", "",
              f"Se identificaron {a['con_impacto']} novedad(es) con impacto potencial "
              f"({a['proyectos']} proyecto(s), {a['expedidas']} expedida(s)).",
              f"Scraping: {resultado['fecha_scraping']} · Franja: {resultado['desde']} a {resultado['hasta']}", ""]
    for n in a["novedades"]:
        if not n["con_impacto"] or not n.get("nueva", True):
            continue
        lineas += [f"== {n['titulo']} ({n['tipo']})",
                   f"Compañía(s): {', '.join(n['companias'])} · Sector: {', '.join(n['sectores'])}",
                   "Fecha de publicación: " + (n.get("fecha_publicacion_texto") or
                                               n.get("fecha_publicacion") or
                                               "Sin fecha de publicación en la fuente")]
        if n["aspectos"]:
            lineas.append(f"Aspectos principales: {n['aspectos']}")
        lineas.append(f"Impacto principal: {n['impacto']}")
        if n["procesos_afectados"]:
            lineas.append(f"Procesos que puede afectar: {', '.join(n['procesos_afectados'])}")
        lineas += [f"Fuente: {n['entidad']} — {n['enlace']}", ""]
    lineas.append("Verifique cada norma en la fuente oficial.")
    return "\n".join(lineas)


def enviar_correo_juridico(resultado):
    dest = destino()
    if not dest:
        return {"enviado": False, "destino": "", "transporte": bonos_correo.transporte(),
                "motivo": "Sin destinatarios activos de Alta Gerencia: el correo NO salió. "
                          "Agrega y activa al menos un correo en Jurídico → «Correo a Alta Gerencia»."}
    a = resultado["analisis"]
    msg = EmailMessage()
    msg["Subject"] = (f"[Vigilancia Normativa] {a['con_impacto']} novedad(es) - "
                      f"{resultado['inicio']} a {resultado['fin']}")
    msg["From"] = (bonos_correo._get("SMTP_FROM") or bonos_correo._get("SMTP_USER")
                   or "vigilancia-normativa@globalseguro.co")
    msg["To"] = dest
    msg.set_content(construir_texto(resultado))
    msg.add_alternative(construir_html(resultado), subtype="html")
    # Sin adjuntos: el correo de Juridico nunca lleva Excel (ni directo
    # ni por n8n). El Excel sigue existiendo solo como descarga interna.
    t = bonos_correo.transporte()
    try:
        if t in ("outlook", "auto") and bonos_correo.outlook_disponible() and bonos_correo.outlook_tiene_cuenta():
            carpeta = Path(resultado["carpeta"]); carpeta.mkdir(parents=True, exist_ok=True)
            cuerpo_html = carpeta / "correo_juridico.html"
            cuerpo_html.write_text(construir_html(resultado), encoding="utf-8")
            cuerpo = carpeta / "correo_juridico.txt"
            cuerpo.write_text(construir_texto(resultado), encoding="utf-8")
            ps = carpeta / "correo_juridico_outlook.ps1"
            ps.write_text(_PS_OUTLOOK_HTML, encoding="utf-8-sig")
            args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps),
                    "-Para", dest, "-Asunto", str(msg["Subject"]), "-CuerpoHtmlArchivo", str(cuerpo_html)]
            proc = subprocess.run(args, capture_output=True, text=True, timeout=180,
                                  encoding="utf-8", errors="replace")
            if proc.returncode == 0 and "ENVIADO" in (proc.stdout or ""):
                return {"enviado": True, "destino": dest, "transporte": "outlook",
                        "motivo": f"Correo enviado a {dest} desde Outlook (sin adjuntos)."}
            raise RuntimeError(((proc.stderr or proc.stdout or "").strip().splitlines() or ["sin detalle"])[-1][:300])
        if not bonos_correo.configurado():
            return {"enviado": False, "destino": dest, "transporte": t,
                    "motivo": "Sin Outlook con cuenta ni SMTP configurado: correo no enviado."}
        import smtplib
        host = bonos_correo._get("SMTP_HOST")
        puerto = int(bonos_correo._get("SMTP_PORT", "587") or "587")
        with smtplib.SMTP(host, puerto, timeout=60) as smtp:
            if (bonos_correo._get("SMTP_TLS", "1").lower() not in ("0", "false", "no")):
                smtp.starttls()
            smtp.login(bonos_correo._get("SMTP_USER"), bonos_correo._get("SMTP_PASSWORD"))
            smtp.send_message(msg)
        return {"enviado": True, "destino": dest, "transporte": "smtp",
                "motivo": f"Correo enviado a {dest} (HTML con tarjetas, sin adjuntos)."}
    except Exception as e:
        return {"enviado": False, "destino": dest, "transporte": t,
                "motivo": f"{type(e).__name__}: {e}"}
