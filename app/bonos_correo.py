"""Correo del monitor semanal de bonos, con credenciales solo desde el .env.

Variables (nunca en codigo):
  SMTP_HOST, SMTP_PORT (587), SMTP_USER, SMTP_PASSWORD,
  SMTP_FROM (si falta, SMTP_USER), SMTP_TLS (1=STARTTLS, 0=sin TLS).

Los destinatarios NO van en el .env: se eligen en la vista Bonos y quedan
guardados en resultados_noticias_bonos/destinatarios.json hasta que alguien
los cambie (semana a semana se reutilizan).

Transporte (BONOS_CORREO_TRANSPORTE):
  outlook  Outlook clasico de escritorio por COM: usa la sesion ya
           iniciada de la operadora, sin contrasena ni SMTP. Pensado
           para Microsoft 365 con SMTP AUTH / contrasenas de aplicacion
           deshabilitadas por TI. Es el valor por defecto.
  smtp     SMTP clasico con las credenciales del .env.
  auto     SMTP si esta completo; si no, Outlook.

Si ningun transporte esta disponible NO se finge el envio: se guarda el
correo listo como .eml en la carpeta de la corrida y se devuelve
``enviado=False`` con el motivo (o conectarlo despues a n8n).
"""
import json
import os
import re
import smtplib
import subprocess
from email.message import EmailMessage
from pathlib import Path

try:
    from app import correo_estilo
except ImportError:
    import correo_estilo  # type: ignore

_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
_RUTA_DEST = Path(__file__).resolve().parents[1] / "resultados_noticias_bonos" / "destinatarios.json"
_EMAIL_RE = re.compile(r"^[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}$", re.I)


def _get(clave, defecto=""):
    """Del .env del motor (releido en cada llamada) y, si no, del entorno."""
    try:
        for linea in _ENV_FILE.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if linea.startswith(clave + "=") and not linea.startswith("#"):
                return linea.split("=", 1)[1].strip().strip('"').strip("'") or defecto
    except OSError:
        pass
    return (os.getenv(clave) or defecto).strip()


def _normalizar_email(texto):
    return (texto or "").strip().casefold()


def _validar_email(texto):
    e = _normalizar_email(texto)
    return e if e and _EMAIL_RE.match(e) else ""


def _defecto_destinatarios():
    return {"lista": [], "activos": []}


def leer_destinatarios():
    """lista = correos disponibles; activos = a quienes se envia (persisten)."""
    datos = _defecto_destinatarios()
    try:
        guardado = json.loads(_RUTA_DEST.read_text(encoding="utf-8"))
        if isinstance(guardado, dict):
            datos.update(guardado)
    except (OSError, json.JSONDecodeError):
        pass
    lista, vistos = [], set()
    for raw in datos.get("lista") or []:
        e = _validar_email(raw)
        if e and e not in vistos:
            vistos.add(e)
            lista.append(e)
    # Respaldo legacy: si no hay lista, un BONOS_CORREO_DESTINO antiguo del .env.
    if not lista:
        for parte in re.split(r"[;,\s]+", _get("BONOS_CORREO_DESTINO")):
            e = _validar_email(parte)
            if e and e not in vistos:
                vistos.add(e)
                lista.append(e)
    activos_set = {_validar_email(x) for x in (datos.get("activos") or [])}
    activos_set.discard("")
    activos = [e for e in lista if e in activos_set]
    if not activos and lista and datos.get("activos") is None:
        # Primera carga sin activos definidos: no auto-seleccionar.
        activos = []
    return {"lista": lista, "activos": activos}


def guardar_destinatarios(datos):
    """Persiste lista y activos. Los activos deben estar en la lista."""
    lista, vistos = [], set()
    for raw in (datos or {}).get("lista") or []:
        e = _validar_email(raw)
        if e and e not in vistos:
            vistos.add(e)
            lista.append(e)
    pedidas = {_validar_email(x) for x in ((datos or {}).get("activos") or [])}
    pedidas.discard("")
    activos = [e for e in lista if e in pedidas]
    limpio = {"lista": lista, "activos": activos}
    _RUTA_DEST.parent.mkdir(parents=True, exist_ok=True)
    _RUTA_DEST.write_text(json.dumps(limpio, ensure_ascii=False, indent=2), encoding="utf-8")
    return limpio


def destino():
    """Cadena para el campo To (varios: separados por '; '). Persistida en JSON."""
    activos = leer_destinatarios()["activos"]
    if activos:
        return "; ".join(activos)
    # Solo si aun no hay archivo/config: no devolver un correo hardcodeado.
    return ""


def destino_lista():
    return list(leer_destinatarios()["activos"])


def configurado():
    return all(_get(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"))


def transporte():
    return _get("BONOS_CORREO_TRANSPORTE", "outlook").lower()


def outlook_disponible():
    for ruta in (r"C:\Program Files\Microsoft Office\root\Office16\OUTLOOK.EXE",
                 r"C:\Program Files (x86)\Microsoft Office\root\Office16\OUTLOOK.EXE"):
        if Path(ruta).is_file():
            return True
    return False


def outlook_tiene_cuenta():
    """True si el perfil de Outlook clasico ya tiene alguna cuenta creada.

    Sin cuenta, crear el objeto COM abre el asistente «Agregar cuenta» y el
    envio se quedaria esperando a la operadora; mejor avisar antes.
    """
    try:
        import winreg
        base = r"Software\Microsoft\Office\16.0\Outlook\Profiles"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base) as perfiles:
            for i in range(winreg.QueryInfoKey(perfiles)[0]):
                ruta_cuentas = (f"{base}\\{winreg.EnumKey(perfiles, i)}"
                                r"\9375CFF0413111d3B88A00104B2A6676")
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ruta_cuentas) as cuentas:
                        for j in range(winreg.QueryInfoKey(cuentas)[0]):
                            with winreg.OpenKey(cuentas, winreg.EnumKey(cuentas, j)) as cuenta:
                                try:
                                    nombre, _ = winreg.QueryValueEx(cuenta, "Account Name")
                                except OSError:
                                    continue
                                if "@" in str(nombre):
                                    return True
                except OSError:
                    continue
    except OSError:
        pass
    return False


def listo_para_enviar():
    t = transporte()
    return configurado() if t == "smtp" else (outlook_tiene_cuenta() or configurado())


_PS_OUTLOOK = r"""
param([Parameter(Mandatory=$true)][string]$Para,
      [Parameter(Mandatory=$true)][string]$Asunto,
      [Parameter(Mandatory=$true)][string]$CuerpoArchivo,
      [string]$Adjunto = "")
$ErrorActionPreference = "Stop"
try {
    # Primero la ventana de Outlook ya abierta; lanzar otra instancia
    # puede fallar (0xc0000142) o abrir el asistente de cuentas.
    try { $outlook = [Runtime.InteropServices.Marshal]::GetActiveObject("Outlook.Application") }
    catch { $outlook = New-Object -ComObject Outlook.Application }
    $ns = $outlook.GetNamespace("MAPI")
    if ($ns.Accounts.Count -lt 1) { throw "Outlook no tiene ninguna cuenta configurada." }
    $mail = $outlook.CreateItem(0)
    $mail.To = $Para
    $mail.Subject = $Asunto
    $mail.Body = [IO.File]::ReadAllText($CuerpoArchivo, [Text.Encoding]::UTF8)
    if ($Adjunto -and (Test-Path $Adjunto)) { [void]$mail.Attachments.Add($Adjunto) }
    $mail.Send()
    Write-Output "ENVIADO"
} catch {
    Write-Error $_.Exception.Message
    exit 1
}
"""


def _enviar_outlook(resultado, destinatario=None):
    msg = construir(resultado, destinatario)
    quien = str(msg["To"])
    cuerpo = msg.get_body(preferencelist=("plain",)).get_content()
    carpeta = Path(resultado["carpeta"]); carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "correo_cuerpo.txt").write_text(cuerpo, encoding="utf-8")
    cuerpo_ruta = carpeta / "correo_bonos.html"
    cuerpo_ruta.write_text(construir_html(resultado), encoding="utf-8")
    ps_ruta = carpeta / "correo_outlook.ps1"
    ps_ruta.write_text(correo_estilo.PS_OUTLOOK_HTML, encoding="utf-8-sig")
    args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_ruta),
            "-Para", quien, "-Asunto", str(msg["Subject"]), "-CuerpoHtmlArchivo", str(cuerpo_ruta)]
    excel = Path(resultado["excel"])
    if excel.is_file():
        args += ["-Adjunto", str(excel)]
    print("Enviando correo desde Outlook de escritorio (tu sesion, sin contrasena SMTP)…")
    proc = subprocess.run(args, capture_output=True, text=True, timeout=180,
                          encoding="utf-8", errors="replace")
    if proc.returncode == 0 and "ENVIADO" in (proc.stdout or ""):
        return {"enviado": True, "destino": quien, "transporte": "outlook",
                "motivo": f"Correo enviado a {quien} desde tu Outlook, con el Excel adjunto."}
    detalle = ((proc.stderr or "") + (proc.stdout or "")).strip().splitlines()
    raise RuntimeError("Outlook no pudo enviar: " + (detalle[-1][:300] if detalle else "sin detalle. "
                       "Abre Outlook, confirma que tu cuenta este iniciada y reintenta."))


def estado_asunto(a):
    if a.get("corrida_fallida"):
        return "EJECUCIÓN FALLIDA, revisar"
    if a.get("corrida_incompleta"):
        return "ejecución INCOMPLETA" + (" · hay señales relevantes" if a.get("hay_relevancia") else "")
    return "hay señales relevantes" if a.get("hay_relevancia") else "sin nada relevante esta semana"


def _nivel_texto(nivel):
    return str(nivel or "sin evidencia").replace("_", " ").capitalize()


def construir_html(resultado):
    """HTML del correo de bonos con la plantilla común."""
    a = resultado["analisis"]
    bonos = sorted(a.get("por_bono", []), key=lambda p: p.get("nivel") != "relevante")
    relevantes = sum(1 for p in bonos if p.get("nivel") == "relevante")
    if a.get("corrida_fallida") or a.get("corrida_incompleta"):
        intro = f"<p><b>{correo_estilo.esc(estado_asunto(a))}</b></p>"
    else:
        intro = (f"<p>Se identificaron <b>{relevantes} bono(s) con señales relevantes</b> "
                 f"para el pago a los tenedores, de {len(bonos)} bono(s) vigilados.</p>")
    intro += f"<p>{correo_estilo.texto_con_enlaces(a.get('resumen_ejecutivo', ''))}</p>"
    generado = str(resultado.get("generado_en") or "").replace("T", " ")
    meta = (f"{'Scraping hecho el ' + generado + ' (Colombia) · ' if generado else ''}"
            f"Franja consultada: {resultado['inicio']} a {resultado['fin']} · "
            "Va adjunto el Excel con el detalle.")
    bloques = []
    for p in bonos:
        bloques.append(correo_estilo.tarjeta(
            f"Bono {p.get('codigo', '')}",
            franja=[("Nivel", _nivel_texto(p.get("nivel")), True)],
            filas=[("Qué cambió", p.get("que_cambio")),
                   ("Por qué importa para el pago", p.get("por_que_importa")),
                   ("Evidencias", "\n".join(str(e) for e in (p.get("evidencias") or [])[:3])),
                   ("Próximo hito", p.get("proximo_hito") or "No consta")]))
    preguntas = a.get("preguntas_pendientes") or []
    if preguntas:
        bloques.append(correo_estilo.cuadro_resumen(
            "Preguntas pendientes", ["Pregunta"], [[q] for q in preguntas]))
    consultas = a.get("consultas") or {}
    bloques.append(correo_estilo.cuadro_resumen(
        "Cifras de la ejecución", ["Indicador", "Valor"],
        [["Noticias únicas", a.get("noticias_unicas", 0)],
         ["Relaciones noticia-bono", a.get("relaciones", 0)],
         ["Consultas", ", ".join(f"{k}: {v}" for k, v in consultas.items()) or "—"]]))
    return correo_estilo.documento(
        f"Monitor de bonos viales — {resultado['inicio']} a {resultado['fin']}",
        intro, meta, bloques,
        "Mensaje generado automáticamente por Scraping Financiero. "
        "Verifique cada noticia en su fuente antes de actuar.")


def construir(resultado, destinatario=None):
    a = resultado["analisis"]
    quien = (destinatario or destino() or "").strip()
    if not quien:
        raise ValueError(
            "No hay destinatarios activos. En la vista Bonos agrega correos y marca "
            "a quién se envía; se guardan hasta que los cambies.")
    relevantes = [p for p in a.get("por_bono", []) if p.get("nivel") == "relevante"]
    asunto_estado = estado_asunto(a)
    msg = EmailMessage()
    msg["Subject"] = (f"Monitor semanal de bonos viales · {resultado['inicio']} a {resultado['fin']} · "
                      f"{asunto_estado}")
    msg["From"] = (_get("SMTP_FROM") or _get("SMTP_USER") or "monitor-bonos@globalseguro.co")
    msg["To"] = quien

    lineas = [f"Monitor semanal de bonos viales — {resultado['inicio']} a {resultado['fin']}",
              "", a.get("resumen_ejecutivo", ""), ""]
    if relevantes:
        lineas.append("Señales relevantes para el pago a los tenedores:")
    elif a.get("hay_relevancia"):
        lineas.append("Resumen por bono:")
    else:
        lineas.append("Esta semana no se encontro nada relevante para los activos de la empresa "
                      "(sin evidencia suficiente o solo contexto). El detalle completo va en el Excel adjunto:")
    lineas.append("")
    for p in a.get("por_bono", []):
        lineas.append(f"- {p.get('codigo')} · {p.get('nivel')}: {p.get('que_cambio', '')} "
                      f"Por que importa: {p.get('por_que_importa', '')}")
        for ev in (p.get("evidencias") or [])[:3]:
            lineas.append(f"    Evidencia: {ev}")
    lineas += ["",
               f"Noticias unicas: {a.get('noticias_unicas', 0)} · Relaciones noticia-bono: {a.get('relaciones', 0)} "
               f"· Consultas: {a.get('consultas', {})}",
               "Analisis sobre titulares y, cuando el scraper pudo abrirlos, cuerpos de articulo del Excel "
               f"(fuente: {a.get('fuente', '')}).",
               "Va adjunto el Excel con Resumen, Noticias_por_bono, Noticias_unicas, Consultas y Resumen_semanal."]
    texto = "\n".join(lineas)
    msg.set_content(texto)
    msg.add_alternative(construir_html(resultado), subtype="html")

    ruta_excel = Path(resultado["excel"])
    if ruta_excel.is_file() and ruta_excel.suffix == ".xlsx":
        msg.add_attachment(ruta_excel.read_bytes(),
                           maintype="application",
                           subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           filename=ruta_excel.name)
    return msg


def enviar(resultado, destinatario=None):
    """Devuelve {enviado, destino, motivo}. Sin transporte guarda el .eml."""
    try:
        msg = construir(resultado, destinatario)
    except ValueError as e:
        return {"enviado": False, "destino": "", "motivo": str(e)}
    quien = str(msg["To"])
    t = transporte()
    if t == "outlook" or (t == "auto" and not configurado()):
        if outlook_disponible() and not outlook_tiene_cuenta():
            carpeta = Path(resultado["carpeta"])
            ruta_eml = carpeta / "correo_semanal.eml"
            ruta_eml.write_bytes(bytes(msg))
            return {"enviado": False, "destino": quien, "transporte": "outlook",
                    "motivo": "Outlook clasico aun no tiene tu cuenta configurada (se abrio en "
                              "«Agregar cuenta»). Agregala una vez con tu correo de Microsoft 365 "
                              f"y vuelve a ejecutar; mientras tanto el correo quedo en {ruta_eml}."}
        if outlook_disponible():
            return _enviar_outlook(resultado, destinatario)
    if not configurado():
        carpeta = Path(resultado["carpeta"])
        ruta_eml = carpeta / "correo_semanal.eml"
        ruta_eml.write_bytes(bytes(msg))
        return {"enviado": False, "destino": quien,
                "motivo": "No hay transporte disponible (sin Outlook y sin SMTP en el .env): el correo "
                          f"quedo listo en {ruta_eml} (con el Excel adjunto), sin enviar."}
    host = _get("SMTP_HOST")
    puerto = int(_get("SMTP_PORT", "587") or "587")
    usuario = _get("SMTP_USER")
    with smtplib.SMTP(host, puerto, timeout=60) as smtp:
        if (_get("SMTP_TLS", "1").lower() not in ("0", "false", "no")):
            smtp.starttls()
        smtp.login(usuario, _get("SMTP_PASSWORD"))
        smtp.send_message(msg)
    return {"enviado": True, "destino": quien,
            "motivo": f"Correo enviado a {quien} con el Excel adjunto."}
