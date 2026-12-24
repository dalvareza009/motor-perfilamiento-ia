"""Estética común de los correos de los scrapings (plantilla de Jurídico).

Título azul oscuro, resumen, línea gris con los datos de la corrida y una
tarjeta por elemento: franja de título azul oscuro, franja azul clara y
filas «rótulo / valor». Se arma con tablas para que Outlook de escritorio
la muestre igual que el correo web. Cada scraping decide el contenido.
"""
import html
import re

AZUL = "#1f3864"
AZUL_CLARO = "#dce6f1"
BORDE = "#b8c6db"
ENLACE = "#1f5fa8"
_URL = re.compile(r"https?://[^\s<>\"']+")

# Outlook de escritorio con cuerpo HTML y adjunto opcional.
PS_OUTLOOK_HTML = r"""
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


def esc(valor):
    return html.escape(str("" if valor is None else valor))


def texto_con_enlaces(valor):
    """Escapa el texto y deja las direcciones web como enlaces."""
    texto = str("" if valor is None else valor)
    partes, fin = [], 0
    for m in _URL.finditer(texto):
        url = m.group(0).rstrip(".,;)]")
        partes.append(esc(texto[fin:m.start()]))
        partes.append(f'<a href="{esc(url)}" style="color:{ENLACE}">{esc(url)}</a>')
        fin = m.start() + len(url)
    partes.append(esc(texto[fin:]))
    return "".join(partes).replace("\n", "<br>")


def _marco(titulo, interior):
    return (
        f'<table width="100%" cellpadding="0" cellspacing="0" border="0" '
        f'style="border-collapse:separate;border:1px solid {BORDE};border-radius:6px;'
        f'font-family:Arial,sans-serif">'
        f'<tr><td bgcolor="{AZUL}" style="background:{AZUL};color:#ffffff;padding:12px 16px;'
        f'font-size:17px;font-weight:bold">{esc(titulo)}</td></tr>'
        f'{interior}</table><div style="height:18px;line-height:18px">&nbsp;</div>')


def _franja(datos):
    if not datos:
        return ""
    piezas = [f"{esc(rotulo)}: <b>{esc(valor)}</b>" if destacado else f"{esc(rotulo)}: {esc(valor)}"
              for rotulo, valor, destacado in datos]
    return (f'<tr><td bgcolor="{AZUL_CLARO}" style="background:{AZUL_CLARO};padding:7px 16px;'
            f'font-size:13px">{" &nbsp;|&nbsp; ".join(piezas)}</td></tr>')


def tarjeta(titulo, franja=(), filas=(), enlace="", nota=""):
    """franja = [(rótulo, valor, destacado)]; filas = [(rótulo, valor)]."""
    cuerpo = "".join(
        f'<tr><td width="170" valign="top" style="padding:6px 10px;font-weight:bold;color:{AZUL};'
        f'width:170px;border-bottom:1px solid {AZUL_CLARO}">{esc(k)}</td>'
        f'<td valign="top" style="padding:6px 10px;border-bottom:1px solid {AZUL_CLARO}">'
        f'{texto_con_enlaces(v)}</td></tr>'
        for k, v in filas if str(v if v is not None else "").strip())
    interior = _franja(franja)
    if cuerpo:
        interior += ('<tr><td><table width="100%" cellpadding="0" cellspacing="0" border="0" '
                     f'style="border-collapse:collapse;font-size:14px">{cuerpo}</table></td></tr>')
    pie = []
    if enlace:
        pie.append(f'<a href="{esc(enlace)}" style="color:{ENLACE}">Ver fuente</a>')
    if nota:
        pie.append(f'<span style="color:#666666">{esc(nota)}</span>')
    if pie:
        interior += f'<tr><td style="padding:9px 16px;font-size:13px">{" · ".join(pie)}</td></tr>'
    return _marco(titulo, interior)


def cuadro_resumen(titulo, encabezados, filas):
    """Tarjeta con una tabla de cifras o niveles."""
    cab = "".join(
        f'<td bgcolor="{AZUL_CLARO}" style="background:{AZUL_CLARO};padding:7px 10px;'
        f'font-weight:bold;color:{AZUL};font-size:13px">{esc(e)}</td>' for e in encabezados)
    cuerpo = "".join(
        "<tr>" + "".join(
            f'<td valign="top" style="padding:6px 10px;border-bottom:1px solid {AZUL_CLARO}">'
            f'{texto_con_enlaces(v)}</td>' for v in fila) + "</tr>"
        for fila in filas)
    interior = ('<tr><td><table width="100%" cellpadding="0" cellspacing="0" border="0" '
                f'style="border-collapse:collapse;font-size:14px"><tr>{cab}</tr>{cuerpo}'
                '</table></td></tr>')
    return _marco(titulo, interior)


def documento(titulo, intro_html, meta, bloques, pie):
    """Correo completo. intro_html ya viene escapado por quien lo arma."""
    return (
        '<div style="font-family:Arial,sans-serif;max-width:900px">'
        f'<h2 style="color:{AZUL}">{esc(titulo)}</h2>'
        f'{intro_html}'
        f'<p style="font-size:13px;color:#444444">{esc(meta)}</p>'
        f'{"".join(bloques)}'
        f'<p style="font-size:12px;color:#666666">{esc(pie)}</p></div>')
