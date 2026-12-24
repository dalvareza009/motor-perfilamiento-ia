"""Motor de Scraping Jurídico: vigilancia normativa (aparte de los demás).

PASO 1 · Búsqueda: accede a los sitios oficiales del catálogo editable
(Superfinanciera, Supersociedades, SIC, Presidencia, DIAN, Congreso,
ministerios…) y extrae las novedades publicadas en la franja elegida.

PASO 2 · Análisis: clasifica cada novedad por compañía y sector:
  - Global Seguros: asegurador, educativo (educación superior/precios),
    seguros obligatorios (oportunidad), tributario, propiedad
    intelectual, laboral, inteligencia artificial.
  - CICOL (financiadora): supervisada Supersociedades, SAGRILAFT,
    ética/transparencia, tributario personas jurídicas, crédito.
  - GICOL: inmobiliario.
Distingue proyecto para comentarios vs norma expedida, condensa los
títulos largos, detecta cambios frente a la norma anterior
(modifica/deroga/subroga/adiciona…), fechas, vigencia y los procesos
de la compañía que puede afectar. Lo que no calza con ninguna regla NO
se descarta: queda «Sin impacto identificado» para revisión manual,
con su fuente y enlace. Nada se afirma sin estar en la fuente.

PASO 3 · Remisión: correo a la Alta Gerencia (ver juridico_correo) con
tarjetas como las del formato histórico. Sin Excel adjunto.
"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import requests

try:
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass

try:
    from app import juridico_catalogo
except ImportError:
    import juridico_catalogo  # type: ignore

COLOMBIA = timezone(timedelta(hours=-5))
RAIZ = Path(__file__).resolve().parents[1]
CARPETA = RAIZ / "resultados_juridico"
EXCEL_ACUM = CARPETA / "Vigilancia_Normativa.xlsx"
_ULTIMO = CARPETA / "ultimo.json"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) GlobalSeguros-VigilanciaNormativa/1.0"}

MESES = {m: i for i, m in enumerate(
    ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
     "agosto", "septiembre", "octubre", "noviembre", "diciembre"], start=1)}
MESES_ABR = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7,
             "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12}
_HISTORIAL = CARPETA / "historial_vistos.json"
_OCR_PS = Path(__file__).resolve().parent / "juridico_ocr.ps1"


# ---------------------------------------------------------------- codificación
_MOJIBAKE = re.compile(r"Ã[\u0080-\u00bf]|Â[\u0080-\u00bf\s]|â€")


def _reparar_mojibake(texto):
    """Corrige texto UTF-8 leído como Latin-1 («BÃ¡sica» → «Básica»)."""
    if not texto or not _MOJIBAKE.search(texto):
        return texto or ""
    for codec in ("cp1252", "latin-1"):
        try:
            arreglado = texto.encode(codec).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
        if len(_MOJIBAKE.findall(arreglado)) < len(_MOJIBAKE.findall(texto)):
            return arreglado
    # Reparación por fragmentos cuando hay caracteres que no caben en cp1252.
    def _uno(m):
        frag = m.group(0)
        try:
            return frag.encode("cp1252").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return frag
    return re.sub(r"(?:Ã[\u0080-\u00bf]|Â[\u00a0-\u00bf]|â€[\u0080-\u2122])+", _uno, texto)


def _decodificar_html(respuesta):
    """HTML como texto con la codificación correcta.

    Si el servidor no declara charset, requests asume ISO-8859-1 y las
    tildes salen como «Ã¡». Se prefiere UTF-8 cuando los bytes lo son.
    """
    crudo = respuesta.content or b""
    ctype = (respuesta.headers.get("Content-Type") or "").lower()
    m = re.search(r"charset=([\w-]+)", ctype)
    if not m:
        m2 = re.search(rb"<meta[^>]+charset=[\"']?\s*([\w-]+)", crudo[:4000], re.I)
        declarada = m2.group(1).decode("ascii", "ignore") if m2 else ""
    else:
        declarada = m.group(1)
    try:
        texto = crudo.decode("utf-8")
    except UnicodeDecodeError:
        try:
            texto = crudo.decode(declarada or "cp1252", errors="replace")
        except LookupError:
            texto = crudo.decode("cp1252", errors="replace")
    return _reparar_mojibake(texto)

# ---------------------------------------------------------------- reglas de impacto
# (compañía, sector, términos, procesos que puede afectar)
# Los términos se comparan como palabras o frases completas y solo sobre el
# objeto de la norma (título y aspectos principales). El nombre de la entidad
# que expide la norma no cuenta como tema.
REGLAS = [
    ("Global Seguros", "asegurador",
     ["seguro", "seguros", "asegurador", "aseguradora", "aseguradoras", "aseguradores",
      "actividad aseguradora", "entidades aseguradoras", "compania de seguros",
      "compañía de seguros", "poliza", "póliza", "polizas", "pólizas", "reaseguro",
      "reaseguradora", "tomador", "asegurado", "asegurados", "soat", "arl",
      "riesgos laborales", "ramo de seguros", "ramos de seguros", "siniestro", "siniestros",
      "reserva tecnica", "reservas tecnicas", "prima de seguro", "primas de seguro"],
     ["Suscripción", "Producto", "Cumplimiento normativo", "Actuarial"]),
    ("Global Seguros", "educativo",
     ["educacion superior", "educación superior", "matricula 0", "matrícula cero",
      "instituciones de educacion superior", "instituciones de educación superior",
      "educacion privada", "educación privada", "derechos de grado", "pensiones y cobros",
      "derechos pecuniarios", "seguro educativo", "costos educativos", "tarifas educativas"],
     ["Producto (educación)", "Comercial", "Cumplimiento normativo"]),
    ("Global Seguros", "seguros obligatorios",
     ["seguro obligatorio", "seguros obligatorios", "soat", "seguro de desempleo",
      "seguro agropecuario", "seguro educativo obligatorio"],
     ["Producto (nuevos seguros)", "Comercial", "Suscripción"]),
    ("Global Seguros", "tributario",
     ["tributario", "tributaria", "tributarios", "tributarias", "impuesto sobre la renta",
      "impuesto de renta", "declaracion de renta", "declaración de renta",
      "estatuto tributario", "retencion en la fuente", "retención en la fuente",
      "autorretencion", "autorretención", "impuesto al valor agregado", "iva",
      "calendario tributario", "obligacion tributaria", "obligaciones tributarias",
      "informacion exogena", "información exógena", "reforma tributaria",
      "impuesto de industria y comercio", "gravamen a los movimientos financieros",
      "factura electronica", "factura electrónica", "impuesto de timbre",
      "regimen tributario", "régimen tributario", "contribuyentes"],
     ["Contabilidad e impuestos", "Finanzas", "Cumplimiento normativo"]),
    ("Global Seguros", "propiedad intelectual",
     ["propiedad intelectual", "derechos de autor", "propiedad industrial",
      "registro de marcas", "registro marcario", "signos distintivos", "patentes",
      "patente de invencion", "patente de invención"],
     ["Jurídica", "Marca y comunicaciones", "Cumplimiento normativo"]),
    ("Global Seguros", "laboral",
     ["laboral", "laborales", "trabajadores", "empleador", "empleadores", "salario minimo",
      "salario mínimo", "salarios", "lactantes", "licencia de maternidad",
      "licencia de paternidad", "seguridad social", "codigo sustantivo del trabajo",
      "código sustantivo del trabajo", "teletrabajo", "trabajo en casa", "nomina", "nómina",
      "contrato de trabajo", "acoso laboral", "jornada laboral", "prestaciones sociales",
      "aportes a seguridad social", "sistema de gestion de seguridad y salud en el trabajo"],
     ["Talento Humano", "Nómina", "Jurídica laboral"]),
    ("Global Seguros", "inteligencia artificial y protección de datos",
     ["inteligencia artificial", "ia", "datos personales", "habeas data",
      "proteccion de datos", "protección de datos",       "tratamiento de datos personales", "proteccion de datos personales",
      "suplantacion de identidad", "suplantación de identidad",
      "transformacion digital", "transformación digital", "ciberseguridad"],
     ["Tecnología", "Protección de datos", "Cumplimiento normativo"]),
    ("CICOL", "supervisada por Supersociedades",
     ["sociedades comerciales", "camara de comercio", "cámara de comercio",
      "registro mercantil", "gobierno corporativo", "circular basica juridica",
      "circular básica jurídica", "sociedades supervisadas", "entidades supervisadas",
      "estados financieros", "reorganizacion empresarial", "reorganización empresarial",
      "insolvencia", "representacion de acciones", "representación de acciones",
      "pasivo actuarial", "sostenibilidad empresarial", "reportes de informacion",
      "informacion financiera"],
     ["Jurídica corporativa", "Cumplimiento normativo", "Gobierno corporativo"]),
    ("CICOL", "SAGRILAFT",
     ["sagrilaft", "lavado de activos", "financiacion del terrorismo", "financiación del terrorismo",
      "oficial de cumplimiento", "debida diligencia", "listas restrictivas",
      "financiacion de la proliferacion", "financiación de la proliferación"],
     ["Cumplimiento / Oficial de cumplimiento", "Riesgos LA/FT"]),
    ("CICOL", "ética y transparencia empresarial",
     ["etica empresarial", "ética empresarial", "transparencia empresarial",
      "programa de etica", "programa de ética", "soborno", "corrupcion transnacional",
      "corrupción transnacional", "ptee", "programa de transparencia y etica empresarial"],
     ["Cumplimiento", "Ética y transparencia (PTEE)"]),
    ("CICOL", "tributario personas jurídicas",
     ["beneficiario final", "beneficiarios finales",
      "registro unico de beneficiarios", "registro único de beneficiarios",
      "rub", "impuesto sobre la renta de personas juridicas",
      "renta de las personas juridicas", "regimen simple de tributacion"],
     ["Contabilidad e impuestos", "Finanzas"]),
    ("CICOL", "colocación de crédito",
     ["colocacion de credito", "colocación de crédito", "operaciones de credito",
      "operaciones de crédito", "otorgamiento de credito", "otorgamiento de crédito",
      "cartera de credito", "cartera de crédito", "usura", "tasa de interes",
      "tasa de interés", "interes bancario corriente", "interés bancario corriente",
      "libranza", "credito de consumo", "crédito de consumo",
      "establecimientos de credito", "establecimientos de crédito",
      "habeas data financiero", "centrales de riesgo", "entidades crediticias",
      "apertura de credito", "apertura de crédito", "operadores de informacion financiera"],
     ["Crédito y cartera", "Originación", "Riesgos", "Cumplimiento normativo"]),
    ("GICOL", "inmobiliario",
     ["inmobiliario", "inmobiliaria", "inmobiliarios", "inmobiliarias", "vivienda",
      "arriendo", "arrendamiento", "propiedad horizontal", "licencias urbanisticas",
      "licencias urbanísticas", "licencia de construccion", "licencia de construcción",
      "curaduria", "curaduría", "ordenamiento territorial", "fiducia inmobiliaria",
      "bienes inmuebles", "bien inmueble"],
     ["Operación inmobiliaria", "Proyectos", "Jurídica inmobiliaria"]),
]

# Temas cuyo objeto queda fuera de los sectores de Global Seguros, CICOL y GICOL.
# Si el objeto trata de esto y no habla de seguros ni de los temas de las compañías,
# la novedad queda «Sin impacto identificado» para revisión manual.
TEMAS_AJENOS = [
    "arancel", "aranceles", "arancelario", "arancelaria", "arancelarios",
    "gravamenes ad valorem", "gravamen ad valorem", "ad valorem",
    "franjas de precios", "franja de precios", "safp",
    "comercio exterior", "aduanas", "aduanero", "aduanera", "aduaneros", "aduaneras",
    "importadores", "importacion", "importaciones", "exportacion", "exportaciones",
    "productos agropecuarios", "productos agroindustriales", "subpartida arancelaria",
    "subpartidas arancelarias", "regimen de aduanas", "declaracion de importacion",
    "planta de personal", "manual especifico de funciones", "manual de funciones",
    "empleos de la planta",
    "invima", "medicamentos y alimentos", "registros sanitarios",
    "permisos sindicales", "novedades de personal", "servidores publicos",
]

# Nombres de entidades y membretes que aparecen en cualquier documento de esa
# entidad. Se quitan antes de buscar temas para que no decidan el impacto.
_NOMBRES_ENTIDAD = [
    r"direcci[oó]n de impuestos y aduanas nacionales",
    r"direcci[oó]n de gesti[oó]n de aduanas",
    r"\bdian\b",
    r"superintendencia de industria y comercio",
    r"superintendencia de sociedades",
    r"superintendente de sociedades",
    r"\bsupersociedades\b",
    r"superintendencia financiera( de colombia)?",
    r"\bsuperfinanciera\b",
    r"ministerio de (educaci[oó]n|hacienda|salud|comercio|tecnolog[ií]as|trabajo)[^.,;]{0,40}",
    r"revisores? fiscales?",
    r"espacio r[eo]s[eo]rvado para la dian",
]

# La entidad que publica la norma no basta para asignarla a una compañía:
# el impacto se decide por el objeto de la norma.

PALABRAS_NORMA = ("ley", "decreto", "resolucion", "resolución", "circular", "proyecto",
                  "acto legislativo", "carta circular", "directiva", "acuerdo", "ordenanza")


def _norm(texto):
    t = unicodedata.normalize("NFKD", (texto or "").casefold())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in t if not unicodedata.combining(c))))


def _parse_fecha(texto):
    """Fecha en español dentro de un texto -> date o None."""
    t = f" {_norm(texto)} "
    m = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](20\d{2})\b", t)
    if m:
        try:
            return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1))).date()
        except ValueError:
            pass
    m = re.search(r"\b(\d{1,2}) de (enero|febrero|marzo|abril|mayo|junio|julio|agosto|"
                  r"septiembre|octubre|noviembre|diciembre) de (20\d{2})\b", t)
    if m:
        try:
            return datetime(int(m.group(3)), MESES[m.group(2)], int(m.group(1))).date()
        except (ValueError, KeyError):
            pass
    m = re.search(r"\b(20\d{2})-(\d{2})-(\d{2})\b", t)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).date()
        except ValueError:
            pass
    # Formatos adicionales frecuentes en las fuentes oficiales.
    original = texto or ""
    # «Ago 2, 2026» / «Mayo 25, 2026» (mes primero, estilo SIC)
    m = re.search(r"\b([A-Za-zÁÉÍÓÚáéíóú]{3,10})\.?\s+(\d{1,2}),?\s+(20\d{2})\b", original)
    if m:
        mes = _norm(m.group(1))
        num = MESES.get(mes) or MESES_ABR.get(mes[:3])
        if num:
            try:
                return datetime(int(m.group(3)), num, int(m.group(2))).date()
            except ValueError:
                pass
    # «14 DIC 2026» / «14 dic. 2026»
    m = re.search(r"\b(\d{1,2})\s+([A-Za-z]{3})\.?\s+(20\d{2})\b", original)
    if m:
        num = MESES_ABR.get(m.group(2).lower())
        if num:
            try:
                return datetime(int(m.group(3)), num, int(m.group(1))).date()
            except ValueError:
                pass
    # «2014/03/05» (año/mes/día, encabezados de radicación)
    m = re.search(r"\b(20\d{2})/(\d{1,2})/(\d{1,2})\b", original)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).date()
        except ValueError:
            pass
    # «17-12-2026» dentro del nombre del archivo en la URL
    m = re.search(r"(?<!\d)(\d{1,2})-(\d{1,2})-(20\d{2})(?!\d)", original)
    if m:
        try:
            return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1))).date()
        except ValueError:
            pass
    return None


def _fecha_publicacion_en_texto(texto):
    """Fecha etiquetada como publicación/expedición dentro del contenido."""
    t = " ".join((texto or "").split())
    for etiqueta in (r"fecha\s+(?:de\s+)?publicaci[oó]n", r"publicado\s+el",
                     r"fecha\s+(?:de\s+)?expedici[oó]n", r"ciudad y fecha"):
        m = re.search(etiqueta + r"\s*:?\s*(.{0,50})", t, re.I)
        if m:
            f = _parse_fecha(m.group(1))
            if f:
                return f
    return None


def _fecha_en_url(url):
    nombre = unquote(urlparse(url or "").path.rsplit("/", 1)[-1])
    return _parse_fecha(nombre.replace("_", "-"))


def _fecha_en_documento(texto):
    """Fecha del encabezado del documento: «(18 de diciembre de 2026)» o «Fecha: 2014/03/05»."""
    t = " ".join((texto or "").split())[:2500]
    m = re.search(r"\(\s*(\d{1,2}\s+de\s+[a-záéíóú]+\s+de\s+(?:19|20)\d{2})\s*\)", t, re.I)
    if m:
        f = _parse_fecha(m.group(1))
        if f:
            return f
    m = re.search(r"Fecha\s*:\s*(\d{4}/\d{1,2}/\d{1,2})", t, re.I)
    if m:
        f = _parse_fecha(m.group(1))
        if f:
            return f
    m = re.search(r"\(\s*(\d{1,2}\s+[A-Za-z]{3}\.?\s+(?:19|20)\d{2})\s*\)", t)
    if m:
        f = _parse_fecha(m.group(1))
        if f:
            return f
    m = re.search(r"CIUDAD Y FECHA\s*:?\s*.{0,40}?(\d{1,2}\s+de\s+[A-Za-záéíóú]+\s+de\s+(?:19|20)\d{2})", t, re.I)
    if m:
        f = _parse_fecha(m.group(1))
        if f:
            return f
    return None


def _fmt_fecha(f):
    if not f:
        return ""
    if isinstance(f, str):
        try:
            f = datetime.strptime(f[:10], "%Y-%m-%d").date()
        except ValueError:
            return f
    nombres = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
               "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    return f"{f.day} de {nombres[f.month - 1]} de {f.year}"


def _parse_dt(valor):
    if not valor:
        return None
    t = str(valor).strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(t)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=COLOMBIA)
    return dt.astimezone(COLOMBIA)


# ---------------------------------------------------------------- extracción web
def _descargar(url, timeout=30):
    r = requests.get(url, headers=UA, timeout=timeout)
    r.raise_for_status()
    return r


def _texto_pagina(html_texto, url=""):
    """(texto limpio, [(texto_enlace, url_absoluta, contexto)]) de una página."""
    from lxml import html as lxml_html

    if isinstance(html_texto, bytes):
        try:
            html_texto = html_texto.decode("utf-8")
        except UnicodeDecodeError:
            html_texto = html_texto.decode("cp1252", errors="replace")
    html_texto = _reparar_mojibake(html_texto or "")
    if not html_texto.strip():
        return "", []
    try:
        doc = lxml_html.fromstring(html_texto)
    except Exception:
        return "", []
    for mal in doc.xpath("//script|//style|//noscript|//header|//footer|//nav|//aside"):
        if mal.getparent() is not None:
            mal.getparent().remove(mal)
    enlaces = []
    for a in doc.xpath("//a[@href]"):
        texto = " ".join((a.text_content() or "").split())
        href = urljoin(url, a.get("href") or "")
        # Contexto: texto del bloque padre (suele traer la fecha).
        padre = a.getparent()
        contexto = " ".join((padre.text_content() or "").split())[:300] if padre is not None else ""
        if texto and href.startswith("http"):
            enlaces.append((texto, href, contexto))
    # Preferir el contenido principal si la página lo marca.
    principal = doc.xpath("//main|//*[@role='main']|//article|//*[@id='content']")
    base = principal[0] if principal else doc
    texto = " ".join(_reparar_mojibake(base.text_content() or "").split())
    return texto, enlaces


def _calidad_texto(texto):
    """Proporción de palabras reales: detecta capas OCR basura de PDF escaneados."""
    tokens = (texto or "").split()
    if not tokens:
        return 0.0
    reales = [t for t in tokens if re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{3,}", t)]
    return len(reales) / len(tokens)


def _ocr_imagen(ruta_img):
    """Texto de una imagen con el OCR de Windows (español)."""
    if not _OCR_PS.is_file():
        return ""
    salida = Path(str(ruta_img) + ".txt")
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(_OCR_PS),
             "-Imagen", str(ruta_img), "-Salida", str(salida)],
            capture_output=True, timeout=90)
        if salida.is_file():
            return salida.read_text(encoding="utf-8", errors="replace")
    except Exception:
        pass
    finally:
        try:
            salida.unlink(missing_ok=True)
        except OSError:
            pass
    return ""


def _ocr_pdf(contenido, max_paginas=3):
    """OCR de las imágenes incrustadas en un PDF escaneado (JPEG /DCTDecode)."""
    from io import BytesIO

    from pypdf import PdfReader

    partes = []
    try:
        lector = PdfReader(BytesIO(contenido))
    except Exception:
        return ""
    with tempfile.TemporaryDirectory(prefix="juridico_ocr_") as tmp:
        for i, pag in enumerate(lector.pages[:max_paginas]):
            try:
                # page.images (requiere Pillow) decodifica JPEG, CCITT (fax),
                # Flate, etc.; si falla, se usa el JPEG crudo (DCTDecode).
                imagenes = []
                try:
                    for j, img in enumerate(pag.images):
                        if img.image is not None and img.image.width >= 400:
                            imagenes.append((f"{j}", img.image))
                except Exception:
                    imagenes = []
                if imagenes:
                    for j, im in imagenes[:2]:
                        ruta = Path(tmp) / f"p{i}_{j}.png"
                        if im.mode not in ("RGB", "L"):
                            im = im.convert("L")
                        im.save(ruta)
                        txt = _ocr_imagen(ruta)
                        if txt.strip():
                            partes.append(txt)
                    continue
                recursos = pag.get("/Resources")
                xo = recursos.get_object().get("/XObject") if recursos is not None else None
                if xo is None:
                    continue
                xo = xo.get_object()
                for nombre in xo:
                    obj = xo[nombre].get_object()
                    if str(obj.get("/Subtype")) != "/Image":
                        continue
                    if "DCTDecode" not in str(obj.get("/Filter")):
                        continue
                    if int(obj.get("/Width") or 0) < 400:
                        continue
                    ruta = Path(tmp) / f"p{i}_{str(nombre).strip('/')}.jpg"
                    ruta.write_bytes(obj.get_data())
                    txt = _ocr_imagen(ruta)
                    if txt.strip():
                        partes.append(txt)
            except Exception:
                continue
    return " ".join(" ".join(partes).split())


def _texto_pdf(contenido, max_chars=8000):
    """(texto, origen) del PDF: capa de texto o, si es escaneado, OCR."""
    from io import BytesIO

    from pypdf import PdfReader

    partes = []
    try:
        lector = PdfReader(BytesIO(contenido))
        for pag in lector.pages[:6]:
            partes.append(pag.extract_text() or "")
    except Exception:
        pass
    texto = _reparar_mojibake(" ".join(" ".join(partes).split()))
    calidad = _calidad_texto(texto[:1500])
    # Si ya hay texto legible, no se gasta OCR sobre imágenes de membrete.
    if len(texto) >= 200 and calidad >= 0.45:
        return texto[:max_chars], "pdf_texto"
    if len(texto) >= 80 and calidad >= 0.55:
        return texto[:max_chars], "pdf_texto"
    ocr = _reparar_mojibake(_ocr_pdf(contenido))
    if len(ocr) >= 80 and _calidad_texto(ocr[:1500]) >= max(calidad, 0.4):
        return ocr[:max_chars], "pdf_ocr"
    if texto:
        return texto[:max_chars], "pdf_texto_pobre"
    return "", "pdf_sin_texto"


_NO_DOCUMENTO = (".xlsx", ".xls", ".zip", ".rar", ".csv", ".jpg", ".png")
_DOC_AJENO = ("terminos y condiciones", "infografia", "notificaciones judiciales",
              "decreto unico reglamentario", "sentencias", "poblacion vulnerable",
              "directorio de agremiaciones", "matriz de comentarios", "informe observaciones")


def _enlace_documento(html_texto, url):
    """Enlaces al documento real, ordenados por relevancia.

    - SIC: «Ingresa aquí…» abre un modal con la URL en onclick=showModal.
    - Supersociedades: «Ver proyecto de …» apunta al PDF del proyecto.
    Se ignoran menú, infografías, Excel y PDFs ajenos al título de la ficha.
    """
    from lxml import html as lxml_html

    try:
        doc = lxml_html.fromstring(html_texto)
    except Exception:
        return []
    titulo_pag = " ".join(doc.xpath("//h1//text() | //h2//text() | //title/text()"))
    titulo_n = _norm(titulo_pag)
    claves = [w for w in titulo_n.split() if len(w) >= 5 and w not in _VACIAS][:12]
    ambito = doc.xpath("//main|//article|//*[@role='main']|//*[@class='portlet-body']")
    anclas = ambito[0].xpath(".//a") if ambito else doc.xpath("//a")
    candidatos = []
    vistos = set()
    for a in anclas:
        txt = _norm(a.text_content() or "")
        onclick = a.get("onclick") or ""
        href = a.get("href") or ""
        destino = ""
        m = re.search(r"showModal\(\s*['\"]([^'\"]+)['\"]", onclick)
        if m:
            destino = m.group(1).replace("\\u002F", "/").replace("\\u002D", "-").replace("\\/", "/")
            try:
                destino = destino.encode("utf-8").decode("unicode_escape")
            except UnicodeDecodeError:
                pass
        elif href and not href.lower().startswith(("javascript:", "mailto:", "#")):
            destino = href
        if not destino:
            continue
        destino = urljoin(url, destino)
        clave = destino.split("#")[0].rstrip("/")
        if clave in vistos or clave == url.split("#")[0].rstrip("/"):
            continue
        vistos.add(clave)
        ruta = unquote(destino.lower().split("?")[0])
        if not destino.startswith("http") or any(ruta.endswith(x) for x in _NO_DOCUMENTO):
            continue
        nombre = _norm(ruta.replace("-", " ").replace("_", " ").replace("/", " ").replace("+", " "))
        if any(x in f"{txt} {nombre}" for x in _DOC_AJENO):
            continue
        es_pdf = ruta.endswith(".pdf") or ".pdf/" in ruta
        es_boton = ("ingresa aqui" in txt or "consultar el documento" in txt
                    or txt.startswith(("ver proyecto", "ver documento", "descargar documento",
                                       "ver circular", "ver resolucion", "ver decreto", "ver ")))
        if not es_pdf and not es_boton:
            continue
        if es_pdf and not es_boton and not any(
                p in ruta for p in ("normativ", "proyecto", "circular", "resoluci", "decreto", "/documents/")):
            continue
        puntos = 0
        if es_boton:
            puntos += 8
        if es_pdf:
            puntos += 3
        if "proyecto" in txt or "proyecto" in nombre:
            puntos += 4
        puntos += sum(3 for w in claves if w in nombre or w in txt)
        # PDF de otro año, claramente distinto al de la ficha: penalizar.
        anios = [int(x) for x in re.findall(r"(?:19|20)\d{2}", ruta)]
        anios_tit = [int(x) for x in re.findall(r"(?:19|20)\d{2}", titulo_pag)]
        if anios and anios_tit and max(anios) < min(anios_tit) - 1:
            puntos -= 10
        if puntos <= 0:
            continue
        candidatos.append((puntos, destino))
    candidatos.sort(key=lambda x: -x[0])
    return [d for _p, d in candidatos]


def _leer_binario_o_texto(rd, max_chars):
    ct = (rd.headers.get("Content-Type") or "").lower()
    if "pdf" in ct or rd.content[:5] == b"%PDF-":
        return _texto_pdf(rd.content, max_chars)
    if rd.content[:2] == b"PK" or any(x in ct for x in ("officedocument", "msword", "zip", "octet-stream")):
        return "", "documento_binario"
    tdoc, _x = _texto_pagina(_decodificar_html(rd), "")
    return tdoc[:max_chars], "documento_html"


def _leer_detalle(url, max_chars=8000):
    """Lee el CONTENIDO de la norma.

    -> {texto, origen, enlace_documento, texto_ficha}
    Si la ficha solo muestra metadatos y un botón al documento, sigue ese
    enlace y lee el documento (PDF/HTML) en lugar del botón.
    """
    info = {"texto": "", "origen": "", "enlace_documento": "", "texto_ficha": ""}
    try:
        r = _descargar(url, timeout=40)
    except Exception as e:
        info["origen"] = f"error_descarga:{type(e).__name__}"
        return info
    ctype = (r.headers.get("Content-Type") or "").lower()
    es_pdf = "pdf" in ctype or r.content[:5] == b"%PDF-" or url.lower().split("?")[0].endswith(".pdf")
    if es_pdf:
        info["texto"], info["origen"] = _texto_pdf(r.content, max_chars)
        info["enlace_documento"] = url
        return info
    html_texto = _decodificar_html(r)
    texto, _ = _texto_pagina(html_texto, url)
    info["texto_ficha"] = texto[:max_chars]
    for doc_url in _enlace_documento(html_texto, url)[:4]:
        try:
            rd = _descargar(doc_url, timeout=45)
            tdoc, origen = _leer_binario_o_texto(rd, max_chars)
            if origen == "documento_binario" or len(tdoc) < 80:
                continue
            info["enlace_documento"] = doc_url
            info["texto"] = tdoc[:max_chars]
            info["origen"] = f"documento_enlazado:{origen}"
            return info
        except Exception:
            continue
    info["texto"] = texto[:max_chars]
    info["origen"] = "pagina"
    return info


def _texto_detalle(url, max_chars=6000):
    """Compatibilidad: texto de la norma (página o PDF)."""
    return _leer_detalle(url, max_chars)["texto"]


# Texto de interfaz / navegación / ayuda que NO es contenido de la norma.
_RUIDO_FRASES = [
    r"\(?\s*se abrir[aá] en una nueva pesta[ñn]a\s*\)?",
    r"\|?\s*Sede Electr[oó]nica",
    r"Pasar al contenido principal",
    r"Enlace\s*:?\s*Ingresa aqu[ií] para consultar el documento\.?",
    r"Ingresa aqu[ií]( para consultar el documento)?\.?",
    r"Contraste\s+Reducir letra\s+Aumentar letra",
    r"(Reducir|Aumentar) letra",
    r"¿Necesitas ayuda\?\s*(Soy Gaby[^.]*)?",
    r"Soy Gaby,? tu Asesora Virtual de la SIC",
    r"-\s*Nuestra Entidad\s*-\s*Inicio",
    r"-\s*Nuestra Entidad",
    r"Ruta de navegaci[oó]n",
    r"Men[uú] de navegaci[oó]n",
    r"Men[uú] auxiliar lateral (izquierdo|derecho)",
    r"Informaci[oó]n P[uú]blica( Clasificada)?",
    r"P[aá]gina\s*[:|]\s*\d+",
    r"_{4,}",
    r"En la Superintendencia de Sociedades trabajamos para [^.%]*?sostenible%?",
    r"L[ií]nea [uú]nica de al Ciudadano:\s*[\d\s-]+",
    r"Tel\.? Bogot[aá]:\s*\(\d+\)\s*\d+",
    r"POR FAVOR RESPONDA A ESTE NUMERO",
    r"Compartir en (Facebook|Twitter|X|LinkedIn)",
    r"Volver (arriba|al inicio)",
    r"Imprimir( esta p[aá]gina)?",
    r"Inicio\s*>\s*",
    r"\b\d{6,}\s+DIAN\b",
    r"Espacio\s+r[eo]s[eo]rvado\s+para\s+la\s+DIAN",
    r"\bPara'?\s+De:\s+Asu[aá]to:\s*",
    r"N[uú]mero de formulario",
]


def _quitar_ruido(texto):
    t = " ".join(_reparar_mojibake(texto or "").split())
    for pat in _RUIDO_FRASES:
        t = re.sub(pat, " ", t, flags=re.I)
    # Basura de OCR al inicio (símbolos sueltos, «1 1 ! r ¡'»).
    t = re.sub(r"^(?:[^A-Za-zÁÉÍÓÚÑáéíóúñ0-9“\"(]+|[A-Za-z0-9¡!]{1,2}\s+){3,}", "", t)
    return " ".join(t.split()).strip(" |-·")


def _limpiar_titulo(titulo):
    t = _quitar_ruido(titulo)
    return t or " ".join((titulo or "").split())


def _titulo_corto(titulo):
    """Condensa títulos largos: tipo+número si se detecta y máximo ~150 caracteres."""
    t = " ".join(_limpiar_titulo(titulo).split())
    m = re.search(r"\b(Proyecto de Ley|Proyecto de Decreto|Proyecto de Resoluci[oó]n|"
                  r"Acto Legislativo|Decreto Ley|Decreto|Ley|Resoluci[oó]n|Circular Externa|"
                  r"Circular|Carta Circular|Directiva|Acuerdo)\s+"
                  r"([A-Z]?\s?\d{1,5}(?:\s?de\s?20\d{2}|/\d{2,4})?)", t, re.I)
    base = ""
    if m:
        base = f"{m.group(1).strip().title()} {m.group(2).strip()}".strip()
    if len(t) <= 150:
        return t
    corto = t[:147].rsplit(" ", 1)[0]
    return (f"{base} — {corto}…" if base and not corto.lower().startswith(base.lower()[:10])
            else f"{corto}…")


def _es_proyecto(titulo, fuente):
    tn = _norm(titulo)
    return (fuente.get("tipo") == "proyecto" or "proyecto" in tn
            or "para comentarios" in tn)


def _sin_nombres_entidad(texto):
    t = texto or ""
    for pat in _NOMBRES_ENTIDAD:
        t = re.sub(pat, " ", t, flags=re.I)
    return t


def _contiene_termino(texto_norm, termino):
    """Coincidencia de palabra o frase completa: «arl» no coincide dentro de «aranceles»."""
    t = _norm(termino)
    if not t or not texto_norm:
        return False
    return re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", texto_norm) is not None


def _objeto_norma(titulo, aspectos, alcance=""):
    """Texto que describe de qué trata la norma, sin membretes de la entidad."""
    partes = [titulo or "", aspectos or ""]
    if alcance and _norm(alcance) not in _norm(aspectos or ""):
        partes.append(alcance)
    return _norm(_sin_nombres_entidad(" ".join(partes)))


def _clasificar(titulo, texto, fuente, catalogo, aspectos="", alcance=""):
    """-> (compañías, sectores, procesos, terminos_que_dispararon).

    Decide por el objeto de la norma. Una mención suelta dentro del cuerpo,
    el nombre de la entidad emisora o un tema ajeno (aranceles, aduanas,
    asuntos internos de una entidad) no asignan la novedad a una compañía.
    """
    objeto = _objeto_norma(titulo, aspectos or texto[:700], alcance)
    companias, sectores, procesos, hits = [], [], [], []
    ajenos = [t for t in TEMAS_AJENOS if _contiene_termino(objeto, t)]
    habla_de_seguros = any(_contiene_termino(objeto, t) for t in (
        "seguro", "seguros", "asegurador", "aseguradora", "aseguradoras", "poliza",
        "póliza", "polizas", "reaseguro", "soat"))

    claves_compania = []
    for comp, claves in (catalogo.get("palabras_clave_compania") or {}).items():
        for k in claves or []:
            if _contiene_termino(objeto, k):
                claves_compania.append((comp, k))

    if ajenos and not habla_de_seguros and not claves_compania:
        return [], [], [], []

    for comp, sector, terminos, procs in REGLAS:
        encontrados = []
        for t in terminos:
            if _contiene_termino(objeto, t) and _norm(t) not in {_norm(e) for e in encontrados}:
                encontrados.append(t)
        if not encontrados:
            continue
        # Supersociedades: las instrucciones a sociedades vigiladas corresponden a CICOL.
        # Un asunto laboral interno de la planta de personal no.
        if comp not in companias:
            companias.append(comp)
        if sector not in sectores:
            sectores.append(sector)
        for p in procs:
            if p not in procesos:
                procesos.append(p)
        hits.extend(encontrados[:2])

    # Palabras clave editables: globales informan; por compañía asignan.
    for k in catalogo.get("palabras_clave_globales") or []:
        if _contiene_termino(objeto, k):
            hits.append(k)
    for comp, k in claves_compania:
        if comp not in companias:
            companias.append(comp)
        hits.append(k)

    return companias, sectores, procesos, list(dict.fromkeys(hits))


def _destinatarios_y_objeto(texto):
    """Destinatarios («Para:») y objeto declarado al comienzo del documento."""
    t = " ".join(_quitar_ruido(texto or "").split())[:1800]
    partes = []
    m = re.search(r"\bPara\s*:\s*(.{15,500}?)(?=\s+Asunto\s*:|\s+Ref(?:erencia)?\s*[.:]|$)", t, re.I)
    if m:
        partes.append(m.group(1))
    m = re.search(r"\bAsunto\s*:\s*(.{15,400}?)(?=\s+Consideraciones|\s+Considerando|$)", t, re.I)
    if m:
        partes.append(m.group(1))
    # Epígrafe del encabezado de decretos: «sustituye…», «modifica…», «por el cual…».
    m = re.search(r"\b((?:sustituye|modifica|adiciona|reglamenta|por (?:el|la|medio del) cual)\b.{15,350}?)"
                  r"(?=\s+(?:EL PRESIDENTE|LA MINISTRA|EL MINISTRO|En ejercicio)\b)", t, re.I)
    if m:
        partes.append(m.group(1))
    if re.search(r"autoridad nacional de protecci[oó]n de datos personales", t, re.I):
        partes.append("protección de datos personales")
    return " ".join(partes)


def _limpiar_aspectos(aspectos, texto):
    """Deja en los aspectos el objeto de la norma, sin membretes, números de
    formulario ni considerandos de competencia."""
    a = _quitar_ruido(aspectos or "")
    a = re.sub(r"^\d{4}\s*\)\s*", "", a)
    a = re.sub(r"\b\d{6,}\b", " ", a)
    a = re.split(r"\s+(?:EL SUPERINTENDENTE|En uso de sus atribuciones)\b", a, maxsplit=1, flags=re.I)[0]
    a = re.sub(r"^Funcionarios de la DIAN,\s*importadores y dem[aá]s usuarios del Comercio Exterior\s*"
               r"(?:Director de Gesti[oó]n de Aduanas\s*)?", "Dirigida a funcionarios de la DIAN, importadores y demás usuarios del comercio exterior. ", a, flags=re.I)
    a = re.sub(r"\b(?:Circular de Aranceles Totales del Sistema Andino de Franjas de Precios \(SAFP\))\s*\d*\.?",
               "Circular de Aranceles Totales del Sistema Andino de Franjas de Precios (SAFP).", a, flags=re.I)
    a = " ".join(a.split()).strip(" .'-")
    preambulo = _norm(a).startswith("que el numeral") or "confiere al presidente" in _norm(a[:220])
    if preambulo or len(a) < 25:
        objeto = ""
        t = " ".join(_quitar_ruido(texto or "").split())[:1800]
        m = re.search(r"\b((?:sustituye|modifica|adiciona|reglamenta|por (?:el|la|medio del) cual)\b.{15,400}?)"
                      r"(?=\s+(?:EL PRESIDENTE|LA MINISTRA|EL MINISTRO|En ejercicio)\b)", t, re.I)
        if m:
            objeto = " ".join(m.group(1).split()).strip(" ,;:")
        if objeto:
            a = objeto[0].upper() + objeto[1:]
    if a and not a.endswith((".", "…")):
        a += "."
    return a


def _limpiar_alcance(alcance):
    a = " ".join(_quitar_ruido(alcance or "").split()).strip(" ,;:”\"")
    a = re.sub(r"\)\s*[a-z]?$", "", a).strip()
    if len(_norm(a).split()) < 4:
        return ""
    # Fragmento cortado a mitad de frase: no aporta un alcance claro.
    if re.search(r"\b(el|la|los|las|de|del|y|en|con|para|por|que)$", a, re.I):
        return ""
    return a


_VACIAS = {"proyecto", "nueva", "nuevo", "sobre", "para", "cual", "medio", "donde", "desde",
           "superintendencia", "sociedades", "resolucion", "circular", "decreto", "externa",
           "establece", "establecen", "dictan", "otras", "disposiciones", "modifica", "modificacion"}


def _palabras_clave(texto):
    return {w for w in _norm(texto).split() if len(w) >= 5 and w not in _VACIAS}


def _aspecto_relacionado(aspecto, titulo):
    """El aspecto debe hablar de lo mismo que el título (si el título describe el tema)."""
    claves = _palabras_clave(titulo)
    if len(claves) < 2 or not aspecto:
        return True
    return bool(claves & _palabras_clave(aspecto))


def _aspectos_desde_contenido(texto, titulo, limite=520):
    """Aspectos principales a partir del CONTENIDO de la norma.

    Prioriza: objeto/epígrafe («Por la cual…», «Por medio del cual…»),
    ASUNTO, REFERENCIA y el objeto entre comillas de la ficha.
    Descarta navegación, botones y repeticiones del título.
    """
    t = _quitar_ruido(texto)
    if not t:
        return ""
    piezas = []

    def _agregar(frag):
        frag = " ".join((frag or "").split()).strip(" .:;,-–—“”\"")
        if len(frag) < 25:
            return
        nf = _norm(frag)
        if any(nf[:60] in _norm(p) or _norm(p)[:60] in nf for p in piezas):
            return
        piezas.append(frag[0].upper() + frag[1:])

    # 1) ASUNTO / REFERENCIA del propio documento.
    for pat in (r"\bASUNTO\s*:\s*(.{20,350}?)(?=\s+(?:VIGENTE|CIUDAD Y FECHA|Considerando|CONSIDERANDO|Respetad|\d{1,2}\.\s+[A-ZÁÉÍÓÚ]{4,}|$)|\.\s+[A-ZÁÉÍÓÚ]|$)",
                r"\b(?:REFERENCIA|Ref\.?)\s*:\s*(.{20,300}?)(?=\s+(?:Por considerarlo|De conformidad|\d\.\s|$))"):
        m = re.search(pat, t, re.I)
        if m:
            _agregar(m.group(1))
    # 2) Objeto entre comillas en fichas: “Por el cual se …”
    if not piezas:
        for m in re.finditer(r"[“\"«]\s*((?:Por (?:la|el|medio|los|las) cual|Por la que)[^”\"»]{15,400})[”\"»]", t, re.I):
            _agregar(m.group(1))
    # 3) Epígrafe «Por la cual…» al inicio del documento (no citas internas).
    if not piezas:
        m = re.search(r"\b((?:Por (?:la|el|medio) (?:cual|del cual)|Por la que)\s[^.\n]{15,350})", t[:1200], re.I)
        if m:
            _agregar(m.group(1))
    if piezas:
        return ". ".join(piezas)[:limite].rstrip(" ,;:") + "."

    # Sin epígrafe: frases con contenido, sin repetir el título ni metadatos.
    limpio = t
    nt = _norm(titulo)[:50]
    if nt:
        while nt and nt in _norm(limpio)[:400]:
            idx = limpio.lower().find(titulo.lower()[:30]) if titulo else -1
            if idx < 0:
                break
            limpio = (limpio[:idx] + limpio[idx + len(titulo):]).strip(" .-—")
    limpio = re.sub(r"Fecha (?:de )?(?:Expedici[oó]n|publicaci[oó]n)\s*:?\s*[A-Za-zÁÉÍÓÚáéíóú0-9 ,/.-]{4,25}?\d{4}", " ", limpio)
    frases = []
    for f in re.split(r"(?<=[.;])\s+", limpio):
        f = f.strip()
        if len(f) < 45 or _calidad_texto(f) < 0.6:
            continue
        if titulo and _norm(f)[:50] == _norm(titulo)[:50]:
            continue
        frases.append(f)
        if len(" ".join(frases)) >= limite:
            break
    return " ".join(frases)[:limite].strip()


def _extraer_campos(texto, titulo):
    """Aspectos / cambios / vigencia / alcance desde el texto de la fuente."""
    t = _quitar_ruido(texto)
    out = {"aspectos": "", "cambios": "", "vigencia": "", "alcance": "", "limite_comentarios": ""}

    def _frase(patrones, limite=380):
        for pat in patrones:
            m = re.search(pat, t, re.I)
            if m:
                # Empezar en el inicio de la palabra (no cortar «decreto» → «creto»).
                ini = m.start()
                frag = t[ini: m.start() + limite]
                frag = frag.split(". ")[0] if ". " in frag[:limite] else frag
                frag = _quitar_ruido(frag).strip(" ,;:")
                return (frag[:limite] + ("…" if len(frag) > limite else ""))
        return ""

    t_corto = t[:2200]
    out["cambios"] = ""
    for pat in (r"\b(modifica|deroga|subroga|sustituye|adiciona|corrige|actualiza)\b[^.]{10,280}",):
        m = re.search(pat, t_corto, re.I)
        if m:
            frag = t_corto[m.start(): m.start() + 320].split(". ")[0]
            out["cambios"] = _quitar_ruido(frag).strip(" ,;:")
            break
    out["vigencia"] = _frase([r"(rige|entrar[aá] en vigencia|vigencia)[^.]{5,220}",
                              r"a partir de[^.]{5,180}"])
    out["alcance"] = _frase([r"(aplica|aplicable|entidades supervisadas|entidades vigiladas|"
                             r"establecimientos)[^.]{5,260}"])
    out["limite_comentarios"] = _frase([r"(comentarios)[^.]{5,200}", r"(plazo)[^.]{5,180}"])
    out["aspectos"] = _aspectos_desde_contenido(t, titulo)
    return out


# ---------------------------------------------------------------- corrida
_NAV_EXCLUIR = ("historico", "desde el ano", "ver mas", "ver todos", "consulte",
                "pagina principal", "inicio", "normatividad", "marco legal")


def _es_candidato(titulo, inicio):
    tn = _norm(titulo)
    if len(titulo) < 8 or not any(p in tn for p in PALABRAS_NORMA):
        return False
    if any(x in tn for x in _NAV_EXCLUIR) and not re.search(r"\d{3,}", tn):
        return False
    # Basura típica de portales: «Programas y proyectos en ejecución» no
    # es una norma. Un proyecto válido dice «Proyecto de Ley/Decreto…».
    if tn.startswith("programas y proyectos"):
        return False
    # Páginas índice/sección que no son una norma concreta.
    if tn in ("proyectos normativos para observaciones ciudadanas",
              "proyectos normativos para comentarios", "proyectos de normativa",
              "proyectos de normatividad", "proyectos normativos"):
        return False
    if "proyecto" in tn and not re.search(
            r"proyecto(s)? (de|normativo|para comentarios)", tn):
        return False
    # Debe traer número de norma (no solo el año) o ser un proyecto con
    # título largo: los enlaces de sección («Resoluciones 2026») quedan fuera.
    numeros = re.findall(r"\d+", titulo)
    no_anio = [n for n in numeros if not (len(n) == 4 and 1900 <= int(n) <= 2099)]
    if not no_anio and not ("proyecto" in tn and len(titulo) > 30):
        return False
    # Sin fecha pero con año viejo en el título: no es novedad de la franja.
    anios_full = [int(m) for m in re.findall(r"\b(?:19|20)\d{2}\b", titulo)]
    if anios_full and max(anios_full) < inicio.year:
        return False
    return True


def _filtrar_enlaces(enlaces, fuente, inicio, fin):
    candidatos, vistos = [], set()
    for texto, href, contexto in enlaces:
        texto = _limpiar_titulo(texto)
        if not _es_candidato(texto, inicio):
            continue
        if href.rstrip("/") == fuente["url"].rstrip("/"):
            continue
        fecha = _parse_fecha(contexto) or _parse_fecha(texto) or _fecha_en_url(href)
        origen_fecha = ("listado de la fuente" if (_parse_fecha(contexto) or _parse_fecha(texto))
                        else ("nombre del archivo en la URL" if fecha else ""))
        clave = (href.split("#")[0], _norm(texto)[:80])
        if clave in vistos:
            continue
        vistos.add(clave)
        if fecha and not (inicio <= fecha <= fin):
            continue
        candidatos.append({"titulo_original": " ".join(texto.split())[:400], "enlace": href,
                           "fecha_publicacion": str(fecha) if fecha else "",
                           "origen_fecha": origen_fecha,
                           "contexto_listado": contexto,
                           "sin_fecha": fecha is None})
    con_fecha = [c for c in candidatos if not c["sin_fecha"]]
    # Sin fecha en el listado: se revisan igual, pero la fecha se busca en
    # el contenido/documento y los ya reportados antes no se repiten.
    sin_fecha = [c for c in candidatos if c["sin_fecha"]][:8]
    return (con_fecha + sin_fecha)[:25]


def _html_selenium(url, espera=4):
    """Respaldo para entidades con páginas JavaScript (como en Bonos)."""
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--window-size=1366,900")
    driver = webdriver.Chrome(options=opts)
    try:
        driver.set_page_load_timeout(45)
        driver.get(url)
        import time as _t

        _t.sleep(espera)
        try:
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            _t.sleep(2)
        except Exception:
            pass
        return driver.page_source.encode("utf-8", "ignore")
    finally:
        driver.quit()


def _candidatos_de_fuente(fuente, inicio, fin):
    """Enlaces normativos de la fuente cuya fecha cae en la franja."""
    r = _descargar(fuente["url"], timeout=30)
    _texto, enlaces = _texto_pagina(_decodificar_html(r), fuente["url"])
    candidatos = _filtrar_enlaces(enlaces, fuente, inicio, fin)
    if not candidatos:
        # Página JavaScript o vacía: reintentar renderizando con Chrome.
        try:
            html2 = _html_selenium(fuente["url"])
            _t2, enlaces2 = _texto_pagina(html2, fuente["url"])
            candidatos = _filtrar_enlaces(enlaces2, fuente, inicio, fin)
        except Exception:
            pass
    return candidatos


def _clave_enlace(url):
    return unquote((url or "").split("#")[0]).rstrip("/").lower()


def _leer_historial():
    """{enlace: {primera_vez, titulo, fecha_publicacion}} de normas ya reportadas.

    Si aún no existe, se siembra con las corridas anteriores guardadas,
    para que lo ya reportado no vuelva a salir como novedad.
    """
    try:
        datos = json.loads(_HISTORIAL.read_text(encoding="utf-8"))
        if isinstance(datos, dict):
            return datos
    except (OSError, json.JSONDecodeError):
        pass
    datos = {}
    for resumen in sorted(CARPETA.glob("*/resumen_juridico.json")):
        try:
            r = json.loads(resumen.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for n in (r.get("analisis") or {}).get("novedades", []):
            k = _clave_enlace(n.get("enlace"))
            if k and k not in datos:
                datos[k] = {"primera_vez": n.get("fecha_scraping") or r.get("fecha_scraping", ""),
                            "titulo": n.get("titulo", ""),
                            "fecha_publicacion": n.get("fecha_publicacion", "")}
    return datos


def _guardar_historial(datos):
    CARPETA.mkdir(parents=True, exist_ok=True)
    _HISTORIAL.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


_ORIGEN_LECTURA = {
    "pdf_texto": "Contenido leído del PDF de la norma",
    "pdf_ocr": "Contenido leído con OCR del PDF escaneado",
    "pdf_texto_pobre": "PDF escaneado: texto poco legible, revisar en la fuente",
    "pdf_sin_texto": "PDF escaneado sin texto legible: revisar en la fuente",
    "pagina": "Contenido leído de la página de la norma",
    "documento_html": "Contenido leído del documento enlazado",
}


def _describir_lectura(origen, texto):
    if origen.startswith("documento_enlazado:"):
        base = origen.split(":", 1)[1]
        return "Documento enlazado desde la ficha · " + _ORIGEN_LECTURA.get(base, "contenido leído")
    if origen.startswith("error_descarga"):
        return "No se pudo descargar el contenido: revisar en la fuente"
    desc = _ORIGEN_LECTURA.get(origen, "Contenido leído")
    if not texto and origen not in ("pdf_sin_texto",):
        return "Sin contenido legible: solo se obtuvo el título; revisar en la fuente"
    return desc


def ejecutar(horas_ventana=168, fecha_desde=None, fecha_hasta=None, tarea=None,
             max_detalles=60):
    """Corrida completa: búsqueda + análisis. La remisión va aparte."""
    ahora = datetime.now(COLOMBIA)
    if fecha_desde or fecha_hasta:
        inicio_dt, fin_dt = _parse_dt(fecha_desde), _parse_dt(fecha_hasta)
        if not inicio_dt or not fin_dt:
            raise ValueError("Franja incompleta: elige fecha/hora desde y hasta.")
        if fin_dt <= inicio_dt:
            raise ValueError("Franja inválida: «hasta» debe ser posterior a «desde».")
        if fin_dt - inicio_dt > timedelta(days=366):
            raise ValueError("Franja demasiado amplia: máximo 366 días por ejecución.")
        modo_franja = "rango"
    else:
        fin_dt = ahora
        inicio_dt = ahora - timedelta(hours=max(1, int(horas_ventana or 168)))
        modo_franja = "ultimas_horas"
    inicio, fin = inicio_dt.date(), fin_dt.date()
    carpeta = CARPETA / f"{inicio}_a_{fin}_{ahora:%Y%m%d_%H%M%S}"
    carpeta.mkdir(parents=True, exist_ok=True)

    catalogo = juridico_catalogo.leer()
    fuentes = juridico_catalogo.fuentes_activas()
    print(f"Jurídico · {inicio} a {fin} · {len(fuentes)} fuente(s) oficiales")

    # ---- PASO 1: búsqueda en paralelo ----
    por_fuente, estados = {}, []

    def _una(fuente):
        try:
            cands = _candidatos_de_fuente(fuente, inicio, fin)
            return fuente, cands, {"fuente": fuente["nombre"], "entidad": fuente["entidad"],
                                   "url": fuente["url"], "tipo": fuente["tipo"],
                                   "estado": "OK", "candidatos": len(cands), "relevantes": 0}
        except Exception as e:
            return fuente, [], {"fuente": fuente["nombre"], "entidad": fuente["entidad"],
                                "url": fuente["url"], "tipo": fuente["tipo"],
                                "estado": f"ERROR {type(e).__name__}: {str(e)[:120]}",
                                "candidatos": 0, "relevantes": 0}

    with ThreadPoolExecutor(max_workers=8) as ex:
        for fuente, cands, est in ex.map(_una, fuentes):
            por_fuente[fuente["id"]] = cands
            estados.append(est)
            print(f"  {fuente['entidad']} · {fuente['nombre']}: {est['candidatos']} candidato(s) [{est['estado'][:40]}]")

    # ---- PASO 2: análisis (detalle + clasificación) ----
    novedades, detalles_hechos = [], 0
    vistos_global = set()
    fuera_franja = []
    historial = _leer_historial()
    for fuente in fuentes:
        for cand in por_fuente.get(fuente["id"], []):
            clave_global = (_norm(cand["titulo_original"])[:90], cand["enlace"].split("#")[0])
            # La misma norma listada en dos secciones de la misma entidad
            # (p. ej. circulares y proyectos) entra una sola vez.
            if clave_global in vistos_global or _norm(cand["titulo_original"])[:90] in {
                    c[0] for c in vistos_global}:
                continue
            vistos_global.add(clave_global)
            detalle = {"texto": "", "origen": "no_leido", "enlace_documento": "", "texto_ficha": ""}
            if detalles_hechos < max_detalles:
                detalle = _leer_detalle(cand["enlace"])
                detalles_hechos += 1
            texto = detalle["texto"]
            ficha = detalle.get("texto_ficha") or ""

            # ---- Fecha de publicación: listado → ficha → documento → URL ----
            fecha_pub, origen_fecha = None, ""
            if cand["fecha_publicacion"]:
                fecha_pub = datetime.strptime(cand["fecha_publicacion"], "%Y-%m-%d").date()
                origen_fecha = cand.get("origen_fecha") or "listado de la fuente"
            if not fecha_pub:
                f = _fecha_publicacion_en_texto(ficha) or _fecha_publicacion_en_texto(texto)
                if f:
                    fecha_pub, origen_fecha = f, "fecha de publicación indicada en la fuente"
            if not fecha_pub:
                f = _fecha_en_url(detalle.get("enlace_documento") or "") or _fecha_en_url(cand["enlace"])
                if f:
                    fecha_pub, origen_fecha = f, "nombre del archivo en la URL"
            if not fecha_pub:
                f = _fecha_en_documento(texto)
                if f:
                    fecha_pub, origen_fecha = f, "fecha del encabezado del documento"
            # Con fecha conocida fuera de la franja: no es novedad de esta corrida.
            if fecha_pub and not (inicio <= fecha_pub <= fin):
                fuera_franja.append({"titulo": cand["titulo_original"], "enlace": cand["enlace"],
                                     "fecha_publicacion": str(fecha_pub), "entidad": fuente["entidad"]})
                continue

            clave_hist = _clave_enlace(cand["enlace"])
            previo = historial.get(clave_hist)
            ya_reportada = bool(previo) and str(previo.get("primera_vez", ""))[:16] < ahora.isoformat(timespec="minutes")[:16]

            # No se mezcla el menú de la ficha con el documento: eso metía
            # «Ingresa aquí» y citas ajenas en los aspectos.
            campos = _extraer_campos(texto or ficha, cand["titulo_original"])
            if not campos["aspectos"]:
                campos["aspectos"] = _aspectos_desde_contenido(cand.get("contexto_listado", ""), cand["titulo_original"])
            titulo_desc = _limpiar_titulo(cand["titulo_original"]).rstrip(" .…")
            if campos["aspectos"] and not _aspecto_relacionado(campos["aspectos"], titulo_desc):
                # El fragmento leído es una cita interna o membrete que no
                # corresponde al tema: se usa el objeto que declara el título.
                campos["aspectos"] = ""
            if not campos["aspectos"] and len(_palabras_clave(titulo_desc)) >= 2:
                campos["aspectos"] = f"Objeto según el título publicado: {titulo_desc}."
            lectura = _describir_lectura(detalle["origen"], texto)
            if campos["aspectos"] and detalle["origen"] == "pdf_texto_pobre":
                lectura = "Contenido leído del PDF de la norma (texto parcialmente legible)"
            if not campos["aspectos"]:
                campos["aspectos"] = (f"{lectura}. Título publicado: {cand['titulo_original']}."
                                      if len(cand["titulo_original"]) > 20 else lectura)
            campos["aspectos"] = _limpiar_aspectos(campos["aspectos"], texto or ficha)
            campos["alcance"] = _limpiar_alcance(campos["alcance"])
            companias, sectores, procesos, hits = _clasificar(
                cand["titulo_original"], texto, fuente, catalogo,
                aspectos=f"{campos['aspectos']} {_destinatarios_y_objeto(texto)}",
                alcance=campos["alcance"])
            proyecto = _es_proyecto(cand["titulo_original"], fuente)
            # Otras fechas relevantes (distintas de la de publicación, que va aparte).
            otras = []
            if proyecto and campos["limite_comentarios"]:
                otras.append(f"Límite de comentarios: {campos['limite_comentarios']}")
            novedades.append({
                "titulo": _titulo_corto(cand["titulo_original"]),
                "titulo_original": cand["titulo_original"],
                "tipo": "Proyecto para comentarios" if proyecto else "Norma expedida",
                "es_proyecto": proyecto,
                "companias": companias,
                "sectores": sectores,
                "procesos_afectados": procesos,
                "aspectos": _reparar_mojibake(campos["aspectos"]),
                "lectura_contenido": lectura,
                "contenido_leido": bool(texto) and detalle["origen"] not in ("pdf_sin_texto", "no_leido"),
                "enlace_documento": detalle.get("enlace_documento", ""),
                "impacto": (f"El objeto de la norma se relaciona con {', '.join(sectores)}. "
                            f"Impacto potencial para {', '.join(companias)}."
                            if sectores and companias else
                            "Sin impacto identificado para Global Seguros, CICOL o GICOL: "
                            "el objeto de la norma no corresponde a los sectores de estas compañías. "
                            "Queda para revisión manual."),
                "alcance": _reparar_mojibake(campos["alcance"]),
                "cambios": _reparar_mojibake(campos["cambios"]),
                "fechas_relevantes": " · ".join(otras),
                "fecha_publicacion": str(fecha_pub) if fecha_pub else "",
                "fecha_publicacion_texto": (_fmt_fecha(fecha_pub) if fecha_pub else
                                            "Sin fecha de publicación en la fuente"),
                "origen_fecha": origen_fecha,
                "fecha_scraping": ahora.isoformat(timespec="minutes"),
                "vigencia": _reparar_mojibake(campos["vigencia"]),
                "limite_comentarios": _reparar_mojibake(campos["limite_comentarios"]) if proyecto else "",
                "fuente": fuente["nombre"], "entidad": fuente["entidad"],
                "enlace": cand["enlace"], "terminos": hits,
                "con_impacto": bool(companias),
                "ya_reportada": ya_reportada,
                "reportada_el": (previo or {}).get("primera_vez", "") if ya_reportada else "",
                "nueva": not ya_reportada,
            })
            if clave_hist and not previo:
                historial[clave_hist] = {"primera_vez": ahora.isoformat(timespec="minutes"),
                                         "titulo": cand["titulo_original"],
                                         "fecha_publicacion": str(fecha_pub) if fecha_pub else ""}
            elif previo and fecha_pub and not previo.get("fecha_publicacion"):
                previo["fecha_publicacion"] = str(fecha_pub)
    for est in estados:
        est["relevantes"] = sum(1 for n in novedades
                                if n["fuente"] == est["fuente"] and n["entidad"] == est["entidad"])

    _guardar_historial(historial)
    nuevas = [n for n in novedades if n["nueva"]]
    repetidas = [n for n in novedades if n["ya_reportada"]]
    con_impacto = [n for n in nuevas if n["con_impacto"]]
    proyectos = [n for n in nuevas if n["es_proyecto"]]
    expedidas = [n for n in nuevas if not n["es_proyecto"]]
    sin_fecha = [n for n in nuevas if not n["fecha_publicacion"]]
    resumen_ej = (f"Se identificaron {len(con_impacto)} novedad(es) normativa(s) nuevas con impacto "
                  f"potencial para la compañía ({len(proyectos)} proyecto(s) para comentarios, "
                  f"{len(expedidas)} expedida(s)) y {len(nuevas) - len(con_impacto)} sin "
                  f"impacto identificado (revisión manual) en {len(fuentes)} fuente(s) oficiales. "
                  f"{len(repetidas)} ya se habían reportado en ejecuciones anteriores (no se repiten "
                  f"en el correo); {len(fuera_franja)} tenían fecha de publicación fuera de la franja "
                  f"y se descartaron; {len(sin_fecha)} nueva(s) sin fecha de publicación en la fuente.")
    analisis = {"resumen_ejecutivo": resumen_ej, "total": len(novedades),
                "nuevas": len(nuevas), "ya_reportadas": len(repetidas),
                "fuera_de_franja": len(fuera_franja), "sin_fecha_publicacion": len(sin_fecha),
                "descartadas_fuera_franja": fuera_franja,
                "con_impacto": len(con_impacto), "proyectos": len(proyectos),
                "expedidas": len(expedidas), "novedades": novedades,
                "fuentes_consultadas": estados,
                "fecha_scraping": ahora.isoformat(timespec="minutes"),
                "desde": inicio_dt.isoformat(timespec="minutes"),
                "hasta": fin_dt.isoformat(timespec="minutes"), "modo_franja": modo_franja}
    resultado = {"inicio": str(inicio), "fin": str(fin), "carpeta": str(carpeta),
                 "desde": analisis["desde"], "hasta": analisis["hasta"],
                 "fecha_scraping": analisis["fecha_scraping"], "modo_franja": modo_franja,
                 "excel": str(EXCEL_ACUM), "generado_en": ahora.isoformat(timespec="seconds"),
                 "analisis": analisis}
    agregados = _escribir_excel(resultado, novedades, estados)
    analisis["agregados_excel"] = agregados
    (carpeta / "resumen_juridico.json").write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    CARPETA.mkdir(parents=True, exist_ok=True)
    _ULTIMO.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(resumen_ej)
    print(f"Excel acumulativo: {EXCEL_ACUM} (+{agregados} fila(s) nuevas)")
    return resultado


def _escribir_excel(resultado, novedades, estados):
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    CARPETA.mkdir(parents=True, exist_ok=True)
    if EXCEL_ACUM.is_file():
        wb = openpyxl.load_workbook(EXCEL_ACUM)
    else:
        wb = openpyxl.Workbook()
    columnas = ["N°", "Título (condensado)", "Tipo", "Compañía(s)", "Sector(es)",
                "Procesos que puede afectar", "Aspectos principales", "Impacto principal",
                "Alcance", "Cambios vs. anterior", "Fechas relevantes", "Entrada en vigencia",
                "Límite de comentarios", "Fecha de publicación", "Fecha del scraping",
                "Fuente", "Entidad", "Enlace (revisar manualmente)"]

    if "Registro_normativo" not in wb.sheetnames:
        ws = wb.active
        ws.title = "Registro_normativo"
        ws["A1"] = "Registro de Vigilancia Normativa — Global Seguros / CICOL / GICOL"
        ws["A2"] = ("Actualizado automáticamente por Scraping Jurídico. "
                    f"Último scraping: {resultado['fecha_scraping']} · Franja: "
                    f"{resultado['desde']} a {resultado['hasta']}")
        for j, col in enumerate(columnas, start=1):
            c = ws.cell(row=4, column=j, value=col)
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1F3864")
            c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.freeze_panes = "A5"
    ws = wb["Registro_normativo"]
    ws["A2"] = (f"Último scraping: {resultado['fecha_scraping']} · Franja: "
                f"{resultado['desde']} a {resultado['hasta']}")
    claves = set()
    for fila in ws.iter_rows(min_row=5, values_only=True):
        if fila and fila[17]:
            claves.add(str(fila[17]).split("#")[0])
    # Filas antiguas: «Fechas relevantes» repetía la fecha de publicación.
    for r in range(5, ws.max_row + 1):
        fr, fp = ws.cell(row=r, column=11).value, ws.cell(row=r, column=14).value
        if fr and fp and str(fr).strip() in (str(fp).strip(), "Sin fecha en la fuente"):
            ws.cell(row=r, column=11).value = None
        if fp == "Sin fecha en la fuente":
            ws.cell(row=r, column=14).value = "Sin fecha de publicación en la fuente"
    fila = ws.max_row
    while fila >= 5 and not ws.cell(row=fila, column=18).value:
        fila -= 1
    if fila < 4:
        fila = 4
    agregados = 0
    for n in novedades:
        clave = n["enlace"].split("#")[0]
        if clave in claves:
            continue
        claves.add(clave)
        fila += 1
        valores = [fila - 4, n["titulo"], n["tipo"], ", ".join(n["companias"]) or "Sin impacto identificado",
                   ", ".join(n["sectores"]), ", ".join(n["procesos_afectados"]),
                   n["aspectos"], n["impacto"], n["alcance"], n["cambios"],
                   n["fechas_relevantes"], n["vigencia"], n["limite_comentarios"],
                   (f"{n['fecha_publicacion_texto']} ({n['origen_fecha']})" if n["fecha_publicacion"]
                    else "Sin fecha de publicación en la fuente")
                   + (" · Ya reportada en una ejecución anterior" if n.get("ya_reportada") else ""),
                   n["fecha_scraping"],
                   n["fuente"], n["entidad"], n["enlace"]]
        for j, v in enumerate(valores, start=1):
            c = ws.cell(row=fila, column=j, value=v)
            c.alignment = Alignment(wrap_text=True, vertical="top")
        agregados += 1
    for j, ancho in enumerate([6, 52, 20, 22, 22, 30, 52, 42, 42, 42, 16, 36, 30, 16, 16, 24, 22, 46], start=1):
        ws.column_dimensions[get_column_letter(j)].width = ancho

    def hoja(nombre, cols, filas, anchos):
        if nombre in wb.sheetnames:
            del wb[nombre]
        s = wb.create_sheet(nombre)
        for j, col in enumerate(cols, start=1):
            c = s.cell(row=1, column=j, value=col)
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="548235")
        for i, f in enumerate(filas, start=2):
            for j, v in enumerate(f, start=1):
                c = s.cell(row=i, column=j, value=v)
                c.alignment = Alignment(wrap_text=True, vertical="top")
        for j, a in enumerate(anchos, start=1):
            s.column_dimensions[get_column_letter(j)].width = a
        s.freeze_panes = "A2"

    if "Novedades_corrida" in wb.sheetnames:
        del wb["Novedades_corrida"]
    hoja("Novedades_ejecucion",
         ["Título", "Tipo", "Compañía(s)", "Sector(es)", "Procesos", "Fecha de publicación",
          "Origen de la fecha", "Estado", "Lectura del contenido",
          "Fecha scraping", "Fuente", "Enlace"],
         [[n["titulo"], n["tipo"], ", ".join(n["companias"]), ", ".join(n["sectores"]),
           ", ".join(n["procesos_afectados"]), n["fecha_publicacion_texto"],
           n["origen_fecha"] or "—",
           (f"Ya reportada el {n['reportada_el'].replace('T', ' ')}" if n["ya_reportada"] else "Nueva"),
           n["lectura_contenido"],
           n["fecha_scraping"], n["fuente"], n["enlace"]] for n in novedades],
         [52, 20, 22, 22, 30, 24, 30, 26, 40, 16, 24, 46])
    hoja("Fuentes_consultadas",
         ["Entidad", "Fuente", "Tipo", "Estado", "Candidatos", "Con impacto", "URL consultada"],
         [[e["entidad"], e["fuente"], e["tipo"], e["estado"], e["candidatos"],
           e["relevantes"], e["url"]] for e in estados],
         [30, 34, 14, 44, 12, 12, 60])
    wb.save(EXCEL_ACUM)
    return agregados


def leer_ultimo():
    try:
        return json.loads(_ULTIMO.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
