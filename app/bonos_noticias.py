"""Monitor semanal de noticias de bonos viales (Google Noticias con Selenium).

Reemplaza el RSS directo con urllib del notebook original
(``Monitor_Noticias_Bonos_Viales V3.ipynb``), que Google bloqueaba con
403/429 y la pagina /sorry de "trafico inusual", por el mismo patron que
ya usa el motor para LinkedIn/Facebook/X:

- Chrome real con perfil persistente (``chrome_noticias_profile/``).
- Pausas gaussianas entre consultas, sin User-Agent de bot.
- La peticion RSS se hace con ``fetch()`` *dentro* del navegador, con las
  cookies y la huella del Chrome del operador, no con urllib.
- Si Google bloquea, se detiene la corrida y se conserva lo recolectado;
  no se insiste (equivalente a PausaGoogle del notebook).

El analisis usa el modelo local via ``app.ollama_client`` (Ollama
``qwen3:4b-instruct`` si no hay LLM_BASE_URL; el LLM entrenado entrara
despues solo cambiando el .env). El prompt semanal deriva del
``Prompt bonos viales.docx``: solo titulares/metadatos del Excel, sin
abrir enlaces, sin inventar, y "sin evidencia suficiente" es valido.

Salida: misma estructura del notebook (Resumen, Noticias_por_bono,
Noticias_unicas, Consultas) + hoja Resumen_semanal, en
``resultados_noticias_bonos/<inicio>_a_<fin>_<sello>/``.
"""
import json
import math
import os
import random
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit

try:
    from app import ollama_client, runtime_nube
except ImportError:  # ejecutado desde app/
    import ollama_client, runtime_nube  # type: ignore

COLOMBIA = timezone(timedelta(hours=-5), "Colombia")
BASE_GOOGLE = "https://news.google.com"
EDICION_GOOGLE = {"hl": "es-419", "gl": "CO", "ceid": "CO:es-419"}
RAIZ = Path(__file__).resolve().parents[1]
CARPETA_SALIDA = RAIZ / "resultados_noticias_bonos"
PERFIL_CHROME = RAIZ / "chrome_noticias_profile"

DOMINIOS_CALIFICADORAS = {"Fitch": "fitchratings.com", "Moody's": "moodys.com"}

# Semilla inicial (la copia editable vive en catalogo_bonos.json).
BONOS_SEMILLA = {
    "UDS": {"bono": "Unión del Sur", "emisor": "Patrimonio Autónomo Unión del Sur",
            "concesionaria": "Concesionaria Vial Unión del Sur", "vencimiento": "2041-02-28",
            "margen_uvr_pct": 6.66, "isin": "USP7648MAA55",
            "alias": ("Rumichaca Pasto", "Concesionaria Vial Unión del Sur", "peaje El Placer"),
            "alias_titular": ("Unión del Sur",), "agencias": ("Fitch", "Moody's"),
            "fuertes": ("rumichaca pasto", "union del sur", "peaje el placer",
                        "concesionaria vial union del sur")},
    "MDM": {"bono": "Montes de María / Puerta de Hierro", "nombre_calificacion": "Montes de María",
            "emisor": "Patrimonio Autónomo Montes de María",
            "concesionaria": "Sociedad Concesionaria Vial Montes de María", "vencimiento": "2045-05-15",
            "margen_uvr_pct": 4.10, "isin": "USP62010AA41",
            "alias": ("Concesionaria Vial Montes de María", "Puerta de Hierro Palmar de Varela", "Carreto Cruz del Viso"),
            "alias_titular": ("Puerta de Hierro",), "agencias": ("Moody's",),
            "consulta_adicional": '"Puerta de Hierro" ("Cruz del Viso" OR "Palmar de Varela" OR DFC)',
            "fuertes": ("montes de maria", "puerta de hierro", "palmar de varela",
                        "cruz del viso", "concesionaria vial montes de maria")},
    "ARM": {"bono": "Autopista Río Magdalena", "emisor": "P.A. Autopista Río Magdalena",
            "concesionaria": "Autopista Río Magdalena S.A.S.", "vencimiento": "2036-06-15",
            "margen_uvr_pct": 6.05, "isin": "USP7400PAA68",
            "alias": ("Autopista Río Magdalena", "Autopista al Río Magdalena 2"),
            "fuertes": ("autopista rio magdalena", "rio magdalena 2", "magdalena 2"),
            "agencias": ("Fitch", "Moody's"),
            "consulta_adicional": '"Magdalena 2" ("Puerto Berrío" OR Remedios OR Aleatica)'},
    "RAM": {"bono": "Ruta al Mar", "emisor": "Fideicomiso P.A. Concesión Ruta al Mar",
            "concesionaria": "Concesión Ruta al Mar S.A.S.", "vencimiento": "2044-02-15",
            "margen_uvr_pct": 6.75, "isin": "USP4R70UAA21",
            "alias": ("Concesión Ruta al Mar", "CORUMAR", "IP Antioquia Bolívar", "Caucasia Cruz del Viso"),
            "alias_titular": ("Ruta al Mar",), "agencias": ("Fitch", "Moody's"),
            "fuertes": ("ruta al mar", "corumar", "concesion ruta al mar", "ip antioquia bolivar"),
            "consulta_adicional": '"Ruta al Mar" (ANI OR laudo OR reversión OR "giro de recursos")'},
    "COS": {"bono": "Costera", "emisor": "Fideicomiso P.A. Costera",
            "concesionaria": "Concesión Costera Cartagena Barranquilla", "vencimiento": "2034-01-15",
            "margen_uvr_pct": 6.25, "isin": "USP40684AB17",
            "alias": ("Ruta Costera", "Circunvalar de la Prosperidad", "peaje Papiros"),
            "fuertes": ("ruta costera", "concesion costera", "circunvalar de la prosperidad",
                        "peaje papiros", "costera cartagena", "cartagena barranquilla"),
            "agencias": ("Fitch",)},
    "P3": {"bono": "Pacífico Tres", "emisor": "Fideicomiso P.A. Pacífico Tres",
           "concesionaria": "Concesión Pacífico Tres S.A.S.", "vencimiento": "2035-01-15",
           "margen_uvr_pct": 7.00, "isin": "USP40689AB04",
           "alias": ("Pacífico Tres", "Pacífico 3", "peaje Irra", "La Virginia La Pintada"),
           "fuertes": ("pacifico tres", "pacifico 3", "peaje irra", "concesion pacifico tres",
                       "la virginia la pintada"),
           "agencias": ("Fitch",)},
}

# Compatibilidad: BONOS apunta a la semilla hasta que el catalogo la cargue.
BONOS = BONOS_SEMILLA


def cargar_bonos(categoria_id=None):
    """Bonos activos de una categoria (catalogo editable) o la semilla."""
    try:
        from app import bonos_catalogo
        bonos = bonos_catalogo.bonos_de(categoria_id or "viales")
        if bonos:
            return bonos
    except Exception:
        pass
    return {c: dict(b) for c, b in BONOS_SEMILLA.items()}


# ------------------------------------------------------------------ consultas (del notebook)
def _frase_o(frases):
    frases = [f for f in dict.fromkeys(frases) if f]
    if not frases:
        return '""'
    return "(" + " OR ".join(f'"{f}"' for f in frases) + ")"


def consultas_del_bono(bono, palabras_clave_extra=None):
    # Alias "fuertes" primero: reduce el ruido que Google devuelve con
    # terminos cortos (Costera, Pacifico 3). El filtro de pertinencia es la
    # red de seguridad; la consulta ya intenta no pedir basura.
    alias_busqueda = bono.get("fuertes") or bono.get("alias") or (bono.get("bono"),)
    proyecto = _frase_o(alias_busqueda)
    alias0 = (bono.get("alias") or (bono.get("bono"),) or ("",))[0]
    nombre = bono.get("nombre_calificacion") or bono.get("bono") or ""
    emisor = _frase_o((bono.get("emisor") or bono.get("bono"), alias0, bono.get("concesionaria") or bono.get("bono")))
    agencias = _frase_o((*(bono.get("agencias") or ("Fitch",)), "calificación crediticia", "rating watch"))
    consultas = {
        "Proyecto": proyecto,
        "Deuda y pagos": (f'{emisor} (bonos OR "pago de intereses" OR incumplimiento OR '
                          'reestructuración OR "notice to holders" OR waiver)'),
        "Contrato y recaudo": (f'{proyecto} ("vigencias futuras" OR recaudo OR peajes OR laudo OR '
                               'reversión OR "terminación anticipada")'),
        # Query estilo Google humano: "cambio de calificación Ruta al Mar Fitch"
        "Calificación": (f'("cambio de calificación" OR "baja calificación" OR downgrade OR '
                         f'"rating watch" OR "observación negativa") "{nombre}" '
                         f'({" OR ".join(bono.get("agencias") or ("Fitch",))})'),
        "Auditoría": (f'{emisor} ("revisor fiscal" OR "auditor externo" OR '
                      '"estados financieros" OR dictamen)'),
    }
    if bono.get("isin"):
        consultas["ISIN"] = f'"{bono["isin"]}"'
    if bono.get("consulta_adicional"):
        consultas["Corredor y eventos"] = bono["consulta_adicional"]
    for agencia in bono.get("agencias") or ():
        if agencia in DOMINIOS_CALIFICADORAS:
            # Titulares reales de Fitch/Moody's (ES + EN) + site:
            consultas[f"Calificación - {agencia}"] = (
                f'site:{DOMINIOS_CALIFICADORAS[agencia]} "{nombre}" '
                f'("Baja Calificación" OR Downgrades OR "Maintains" OR '
                f'"CC(col)" OR "CCC(col)" OR "BBB" OR Rating OR Notes)')
    # Palabras clave guardadas (globales + categoria + bono) → consulta propia.
    extras = []
    for k in (*(bono.get("palabras_clave") or ()), *(palabras_clave_extra or ())):
        k = (k or "").strip()
        if k and k not in extras:
            extras.append(k)
    if extras:
        consultas["Palabras clave"] = f"{proyecto} {_frase_o(extras)}"
    return consultas


def resolver_periodo(dias=7, inicio=None, fin=None, modo=None, fecha=None, anio=None, mes=None):
    """Calcula (inicio, fin) como date a partir del pedido de la UI."""
    hoy = datetime.now(COLOMBIA).date()
    modo = (modo or "").strip().lower()
    if inicio and fin:
        di = date.fromisoformat(str(inicio)[:10])
        df = date.fromisoformat(str(fin)[:10])
        if df < di:
            di, df = df, di
        return di, df
    if modo == "dia" and fecha:
        d = date.fromisoformat(str(fecha)[:10])
        return d, d
    if modo == "mes" and anio and mes:
        di = date(int(anio), int(mes), 1)
        if int(mes) == 12:
            df = date(int(anio) + 1, 1, 1) - timedelta(days=1)
        else:
            df = date(int(anio), int(mes) + 1, 1) - timedelta(days=1)
        if df > hoy:
            df = hoy
        return di, df
    if modo == "rango" and inicio and fin:
        return resolver_periodo(inicio=inicio, fin=fin)
    df = hoy
    di = df - timedelta(days=max(1, int(dias or 7)) - 1)
    return di, df


def normalizar(texto):
    letras = unicodedata.normalize("NFKD", (texto or "").casefold())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in letras if not unicodedata.combining(c))))


# ------------------------------------------------------------------ pertinencia (antes del LLM)
# Google afloja las comillas: "Pacifico 3" trae la Liga del Pacifico y
# "Ruta Costera" trae accidentes en Chile. Que el titular diga costa,
# pacifico o ruta NO vincula la noticia con la concesion. Este filtro
# determinista decide que llega al LLM y a la fase 2; lo descartado queda
# registrado en el Excel con su motivo, pero no contamina el analisis.
TEMAS_AJENOS = (
    "harry potter", "liga del pacifico", "mlb", "beisbol", "béisbol", "chiba lotte",
    "liga japonesa", "estreno de la temporada", "episodios de la primera temporada",
    "narcotrafico", "narcotráfico", "oceano pacifico", "océano pacífico", "huracan",
    "tour de francia", "netflix", "serie de television", "temporada de la serie",
    "videojuego", "partido de futbol", "copa america",
)
_PAISES_AJENOS = (" chile ", " mexico ", " méxico ", " ecuador ", " peru ", " perú ",
                  " argentina ", " brasil ", " brazil ", " venezuela ", " panama ",
                  " veracruz ", " huasco ", " caldera ", " allende ")
_SENALES_SECTOR = (" peaje ", " peajes ", " concesion vial ", " concesiones viales ",
                   " ani ", " agencia nacional de infraestructura ", " vigencias futuras ",
                   " infraestructura vial ", " peajes en colombia ")
# Co-señales de deuda/calificación: con el nombre del bono bastan para PERTINENTE
# (p. ej. "Fitch Downgrades Ruta al Mar Notes to CC").
_SENALES_DEUDA = (
    "fitch", "moody", "moodys", "brc", "s&p", "standard and poor",
    "rating", "downgrade", "upgrade", "calificacion", "calificación",
    "notes", "bonos", "bond", "tenedores", "holders", "isin",
    "reestructuracion", "reestructuración", "incumplimiento", "default",
    "waiver", "notice to holders", "servicio de la deuda", "cupon", "cupón",
    "patrimonio autonomo", "patrimonio autónomo", "fideicomiso", "concesion",
    "concesión", "concesionaria", "peaje", "ani",
)
# Identificadores ambiguos: la frase sola NO basta; hace falta co-señal del activo.
_AMBIGUOS = {
    "pacifico 3": ("concesion", "peaje", "via", "autopista", "ani", "irra", "virginia",
                   "pintada", "pacifico tres", "concesionaria", *_SENALES_DEUDA),
    "pacifico tres": ("concesion", "peaje", "via", "autopista", "ani", "irra", "virginia",
                      "pintada", "concesionaria", "accidente en via", *_SENALES_DEUDA),
    "ruta al mar": ("antioquia", "bolivar", "caucasia", "cruz del viso", "corumar",
                    "concesion", "peaje", "ani", "cartagena", "monteria", *_SENALES_DEUDA),
    "ruta costera": ("cartagena", "barranquilla", "papiros", "circunvalar", "prosperidad",
                     "concesion", "peaje", "ani", "atlantico", *_SENALES_DEUDA),
    "costera": ("cartagena", "barranquilla", "papiros", "circunvalar", "prosperidad",
                "concesion costera", "ruta costera", *_SENALES_DEUDA),
}
_MEDIOS_CALIFICADORAS = ("fitch", "moody", "brc ratings", "standard & poor", "s&p")


def _contiene_frase(texto_norm, frase_norm):
    """Match por frase completa con bordes de token (evita 'costa' ⊂ 'costera')."""
    if not frase_norm:
        return False
    return f" {frase_norm} " in f" {texto_norm} "


def _nombra_activo(t, bono):
    """Devuelve el identificador del bono encontrado en el texto normalizado, o None."""
    for campo in ("isin", "emisor", "concesionaria"):
        valor = bono.get(campo) or ""
        if valor and _contiene_frase(t, normalizar(valor)):
            return campo, valor
    for fuerte in bono.get("fuertes", ()):
        f = normalizar(fuerte)
        if f and _contiene_frase(t, f):
            return "fuerte", fuerte
    for alias in (*bono.get("alias_titular", ()), *bono.get("alias", ())):
        a = normalizar(alias)
        if len(a) >= 8 and _contiene_frase(t, a):
            return "alias", alias
    # Nombre del bono completo (p. ej. "Ruta al Mar", "Pacífico Tres").
    nombre = normalizar(bono.get("bono") or "")
    if len(nombre) >= 8 and _contiene_frase(t, nombre):
        return "nombre", bono.get("bono")
    return None


def _tiene_cosenal(t, medio, frase_norm, categoria=""):
    """True si junto al nombre ambiguo hay señal de deuda, calificadora o del activo."""
    extras = _AMBIGUOS.get(frase_norm) or ()
    if any(_contiene_frase(t, normalizar(e)) or normalizar(e) in f" {t} " for e in extras):
        return True
    if any(normalizar(s) in f" {t} " for s in _SENALES_DEUDA):
        return True
    medio_n = normalizar(medio or "")
    if any(m in medio_n for m in _MEDIOS_CALIFICADORAS):
        return True
    cat = (categoria or "").casefold()
    if cat.startswith("calific") or "deuda" in cat or "isin" in cat:
        return True
    return False


def pertinencia(titulo, medio, bono, categoria, cuerpo=""):
    """(decision, motivo): PERTINENTE | SECTORIAL | DESCARTADA.

    PERTINENTE: identificador del activo + (si es ambiguo) co-señal de deuda,
    calificadora, peaje/ANI o la propia categoria de consulta (Calificación…).
    SECTORIAL: contexto vial colombiano sin activo. El resto se descarta.
    """
    t = normalizar(f"{titulo} {cuerpo[:2500]}")
    t_pad = f" {t} "
    if any(_contiene_frase(t, normalizar(a)) or normalizar(a) in t for a in TEMAS_AJENOS):
        return "DESCARTADA", "Tema ajeno (entretenimiento, deporte, narco u otro contexto)."
    if any(p in t_pad for p in _PAISES_AJENOS):
        # Excepcion: si nombra el activo y viene de calificadora, no descartar por pais.
        hit = _nombra_activo(t, bono)
        if not (hit and _tiene_cosenal(t, medio, normalizar(hit[1]), categoria)):
            return "DESCARTADA", "Geografia ajena a las concesiones colombianas de la cartera."

    hit = _nombra_activo(t, bono)
    if hit:
        tipo, valor = hit
        frase = normalizar(valor)
        # Emisor / concesionaria / ISIN son siempre fuertes.
        if tipo in ("isin", "emisor", "concesionaria"):
            return "PERTINENTE", f"Nombra {tipo} del bono."
        # Alias/fuertes ambiguos requieren co-señal (deuda, Fitch, peaje…).
        if frase in _AMBIGUOS or len(frase.split()) <= 2:
            if _tiene_cosenal(t, medio, frase, categoria):
                return "PERTINENTE", f"Identificador '{valor}' con co-señal de deuda/calificación/sector."
            return "DESCARTADA", (f"'{valor}' sin co-señal del activo "
                                  f"(homónimo o coincidencia débil).")
        return "PERTINENTE", f"Identificador del activo: '{valor}'."

    if any(s in t_pad for s in _SENALES_SECTOR):
        return "SECTORIAL", "Contexto colombiano de peajes/concesiones, sin activo de la cartera."
    return "DESCARTADA", "Sin identificador del activo: costa/pacífico/ruta solos no bastan."

def _fecha_colombia(texto):
    try:
        f = parsedate_to_datetime(texto)
        if f.tzinfo is None:
            f = f.replace(tzinfo=timezone.utc)
        return f.astimezone(COLOMBIA)
    except (TypeError, ValueError, OverflowError):
        return None


def _clave_enlace(enlace):
    try:
        p = urlsplit(enlace)
        if p.scheme not in ("http", "https") or not p.hostname:
            return ""
    except ValueError:
        return ""
    if p.hostname == "news.google.com":
        ruta = p.path[4:] if p.path.startswith("/rss/") else p.path
        return p._replace(path=ruta.rstrip("/"), query="", fragment="").geturl()
    return p._replace(fragment="").geturl()


def _es_bloqueo(texto):
    """True solo ante pagina real de captcha/sorry (evitar falsos positivos)."""
    t = (texto or "")[:12000].casefold()
    if "google.com/sorry" in t or "/sorry/index" in t:
        return True
    fuerte = ("unusual traffic" in t or "tráfico inusual" in t or "automated queries" in t
              or "consultas automatizadas" in t)
    prueba = ("captcha" in t or "recaptcha" in t or "why did this happen" in t
              or "por qué se ha producido" in t or "no soy un robot" in t)
    return bool(fuerte and prueba)


class BloqueoGoogle(Exception):
    pass


# ------------------------------------------------------------------ Selenium
def _delay(mean=3.0, std=1.2):
    u1, u2 = random.random() or 1e-9, random.random()
    return max(0.5, math.sqrt(-2 * math.log(u1)) * math.cos(2 * math.pi * u2) * std + mean)


def _crear_driver():
    from selenium.webdriver.chrome.options import Options
    PERFIL_CHROME.mkdir(parents=True, exist_ok=True)
    options = Options()
    options.add_argument(f"--user-data-dir={PERFIL_CHROME}")
    options.add_argument("--window-size=1280,900")
    options.add_argument("--lang=es-CO")
    options.add_argument("--disable-notifications")
    options.page_load_strategy = "eager"
    driver = runtime_nube.crear_driver(options)
    driver.set_page_load_timeout(45)
    try:
        driver.set_script_timeout(30)
    except Exception:
        pass
    return driver


_FETCH_JS = """
const [url, done] = [arguments[0], arguments[arguments.length - 1]];
fetch(url, {credentials: 'include', headers: {'Accept': 'application/rss+xml, application/xml, text/xml'}})
  .then(async r => done({status: r.status, url: r.url, text: await r.text()}))
  .catch(e => done({status: 0, url: url, text: '', error: String(e)}));
"""


def _descargar_rss(driver, url):
    """RSS pedido desde dentro de Chrome (cookies/UA reales), no con urllib."""
    r = driver.execute_async_script(_FETCH_JS, url)
    texto = (r or {}).get("text") or ""
    if (r or {}).get("status") in (403, 429) or _es_bloqueo(r.get("url", "")) or _es_bloqueo(texto):
        raise BloqueoGoogle(f"Google bloqueo la consulta (HTTP {(r or {}).get('status')}). "
                            "Espera y reintenta mas tarde; no se insistio.")
    if (r or {}).get("status") != 200 or "<rss" not in texto[:2000].casefold():
        raise ValueError(f"Google no devolvio RSS valido (HTTP {(r or {}).get('status')}).")
    return texto.encode("utf-8", errors="ignore")


def _items_rss(contenido):
    raiz = ET.fromstring(contenido)
    canal = raiz.find("channel")
    if raiz.tag != "rss" or canal is None:
        raise ValueError("Google no devolvio un canal RSS valido.")
    return canal.findall("item")


_MESES = {
    "ene": 1, "enero": 1, "jan": 1, "january": 1,
    "feb": 2, "febrero": 2, "february": 2,
    "mar": 3, "marzo": 3, "march": 3,
    "abr": 4, "abril": 4, "apr": 4, "april": 4,
    "may": 5, "mayo": 5,
    "jun": 6, "junio": 6, "june": 6,
    "jul": 7, "julio": 7, "july": 7,
    "ago": 8, "agosto": 8, "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "septiembre": 9, "september": 9,
    "oct": 10, "octubre": 10, "october": 10,
    "nov": 11, "noviembre": 11, "november": 11,
    "dic": 12, "diciembre": 12, "dec": 12, "december": 12,
}


def _parsear_fecha_visible(texto, referencia=None):
    """Intenta leer fechas tipo '11 nov. 2026', 'Nov 11, 2026', 'Wed 20 May, 2026'."""
    if not texto:
        return None
    t = " ".join(str(texto).casefold().replace(".", " ").split())
    m = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", t)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            if a > 12:
                return date(y, b, a)
            if b > 12:
                return date(y, a, b)
            # Preferir día-mes-año (estilo Fitch/Latam) cuando ambos <= 12.
            return date(y, b, a)
        except ValueError:
            pass
    m = re.search(
        r"\b(\d{1,2})\s+(?:de\s+)?([a-záéíóú]{3,}),?\s+(?:de\s+)?(\d{4})\b"
        r"|\b([a-záéíóú]{3,})\s+(\d{1,2}),?\s+(\d{4})\b",
        t)
    if m:
        if m.group(1):
            dia, mes_txt, anio = int(m.group(1)), m.group(2), int(m.group(3))
        else:
            mes_txt, dia, anio = m.group(4), int(m.group(5)), int(m.group(6))
        mes = _MESES.get(mes_txt[:3]) or _MESES.get(mes_txt)
        if mes:
            try:
                return date(anio, mes, dia)
            except ValueError:
                pass
    return None


def _fecha_desde_slug_calificadora(url):
    """Fitch pone la fecha al final del slug: ...-to-ccc-...-20-05-2026."""
    if not url:
        return None
    path = urlsplit(url).path.casefold().rstrip("/")
    m = re.search(r"(?:^|/)(?:[^/]*-)?(\d{2})-(\d{2})-(\d{4})$", path)
    if not m:
        m = re.search(r"-(\d{2})-(\d{2})-(\d{4})(?:/|$)", path)
    if not m:
        return None
    d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def _parece_comunicado_calificadora(titulo, medio="", enlace=""):
    t = normalizar(f"{titulo} {medio}")
    host = (urlsplit(enlace).netloc or "").casefold()
    if any(x in host for x in ("fitchratings", "moodys", "spglobal", "brc")):
        return True
    return any(s in t for s in (
        "fitch", "moody", "downgrade", "upgrade", "baja calificacion",
        "calificacion", "rating watch", "cc(col)", "ccc(col)", "notes to",
    ))


def _resolver_fecha_calificadora(driver, enlace, titulo=""):
    """Sigue el enlace (p. ej. google/goto → Fitch) y lee la fecha real del comunicado."""
    if not enlace:
        return None, enlace
    fh = _fecha_desde_slug_calificadora(enlace)
    if fh and "fitchratings" in (urlsplit(enlace).netloc or "").casefold():
        return fh, enlace
    try:
        driver.get(enlace)
        time.sleep(_delay(1.6, 0.35))
    except Exception:
        return None, enlace
    final = driver.current_url or enlace
    fh = _fecha_desde_slug_calificadora(final)
    if fh:
        return fh, final
    try:
        texto = driver.execute_script(
            "return ((document.querySelector('time')||{}).innerText||'') + ' ' + "
            "((document.body&&document.body.innerText)||'').slice(0,1200);") or ""
    except Exception:
        texto = ""
    return _parsear_fecha_visible(texto), final

def _holgura_periodo(inicio, fin):
    """Dia exacto → 0. Rango/semana → 1 dia por husos horarios."""
    return 0 if inicio == fin else 1


def _fecha_en_periodo(fh_date, inicio, fin, holgura=None):
    if fh_date is None:
        return False
    if holgura is None:
        holgura = _holgura_periodo(inicio, fin)
    return (inicio - timedelta(days=holgura)) <= fh_date <= (fin + timedelta(days=holgura))


def _consulta_fecha_exacta(terminos, inicio, fin):
    """Operadores after/before inclusivos del rango pedido (before es exclusivo en Google)."""
    return f"{terminos} after:{inicio.isoformat()} before:{(fin + timedelta(days=1)).isoformat()}"


_JS_EXTRAER_NWS = """
const done = arguments[arguments.length - 1];
try {
  const out = [];
  const seen = new Set();
  const push = (titulo, medio, enlace, bloque) => {
    titulo = (titulo || '').trim().split('\\n')[0].trim();
    if (!titulo || titulo.length < 20 || seen.has(titulo)) return;
    if (!enlace || /google\\.com\\/search|accounts\\.google/i.test(enlace)) return;
    if (/^(más|more|guardar|acceder|ayuda|noticias)$/i.test(titulo)) return;
    seen.add(titulo);
    out.push({titulo, medio: (medio || '').trim(), enlace, bloque: (bloque || '').slice(0, 800)});
  };
  const main = document.querySelector('main') || document.body;
  // news.google.com: el titular va en el <a> (sin h3); la fecha suele estar en el bloque.
  for (const a of main.querySelectorAll('a[href]')) {
    const href = a.href || '';
    if (!(href.includes('/read/') || href.includes('/articles/') || href.includes('articles%'))) {
      // en google.com/search tbm=nws los enlaces son externos
      if (!/^https?:\\/\\//i.test(href) || /google\\./i.test(href)) continue;
    }
    const t = (a.innerText || '').trim();
    if (t.length < 25) continue;
    let root = a.parentElement;
    let bloque = t;
    for (let i = 0; i < 7 && root; i++) {
      const txt = (root.innerText || '').trim();
      if (txt.length > t.length && txt.length < 900) { bloque = txt; break; }
      root = root.parentElement;
    }
    let medio = '';
    for (const ln of bloque.split('\\n').map(s => s.trim()).filter(Boolean)) {
      if (ln !== t.split('\\n')[0] && ln.length < 60 && !/\\d{4}/.test(ln) && !/^\\d/.test(ln)
          && !/after:|before:|when:/i.test(ln)) { medio = ln; break; }
    }
    push(t, medio, href, bloque);
    if (out.length >= 40) break;
  }
  // Fallback google.com/search Noticias
  if (!out.length) {
    document.querySelectorAll('div.SoaBEf, div.WlydOe, g-card').forEach(root => {
      const a = root.querySelector('a[href^="http"]');
      if (!a) return;
      const h = root.querySelector('div[role="heading"], h3') || a;
      push(h.innerText || h.textContent || '', '', a.href, root.innerText || '');
    });
  }
  const body = document.body ? (document.body.innerText || '') : '';
  done({ok: true, items: out.slice(0, 40), vacio: /No se encontró ningún elemento/i.test(body),
        bloqueado: /unusual traffic|tráfico inusual|automated queries/i.test(body)
                   && /sorry|captcha|verificar/i.test(body)});
} catch (e) {
  done({ok: false, error: String(e), items: []});
}
"""


def _extraer_nws_de_pagina(driver, inicio, fin):
    try:
        driver.set_script_timeout(25)
    except Exception:
        pass
    data = driver.execute_async_script(_JS_EXTRAER_NWS)
    if not data or not data.get("ok"):
        raise ValueError(f"No se pudieron leer resultados HTML: {(data or {}).get('error', 'sin datos')}")
    if data.get("bloqueado"):
        raise BloqueoGoogle("Google mostro el aviso de trafico automatizado en la busqueda de Noticias.")
    holgura = _holgura_periodo(inicio, fin)
    hallados = []
    for it in data.get("items") or []:
        titulo = " ".join((it.get("titulo") or "").split())
        medio = " ".join((it.get("medio") or "").split())
        enlace = " ".join((it.get("enlace") or "").split())
        if not titulo or not enlace:
            continue
        fh = (_parsear_fecha_visible(it.get("bloque") or "")
              or _fecha_desde_slug_calificadora(enlace))
        if fh is None and inicio == fin:
            # Solo en dia exacto confiamos el filtro de Google Noticias.
            fh = inicio
        if fh is None or not _fecha_en_periodo(fh, inicio, fin, holgura=holgura):
            continue
        hallados.append({
            "titulo": titulo, "medio": medio, "enlace": enlace,
            "fecha": fh, "fuente": "nws_html",
        })
    return hallados


_JS_GOOGLE_WEB = """
const done = arguments[arguments.length - 1];
try {
  const items = [];
  const seen = new Set();
  for (const a of document.querySelectorAll('a[href]')) {
    const h = a.querySelector('h3');
    if (!h) continue;
    const titulo = (h.innerText || '').trim();
    if (!titulo || titulo.length < 15 || seen.has(titulo)) continue;
    seen.add(titulo);
    let root = a.closest('div.g') || a.closest('div[data-sokoban-container]') || a.parentElement;
    for (let i = 0; i < 5 && root && (!root.innerText || root.innerText.length < 40); i++) {
      root = root.parentElement;
    }
    const bloque = ((root && root.innerText) || '').slice(0, 700);
    let medio = '';
    const cite = (root && root.querySelector('cite, span[role="text"]')) || null;
    if (cite) medio = (cite.innerText || '').trim();
    items.push({titulo, medio, enlace: a.href, bloque});
    if (items.length >= 25) break;
  }
  const body = document.body ? (document.body.innerText || '') : '';
  done({ok: true, items,
        bloqueado: /unusual traffic|tráfico inusual|automated queries/i.test(body)
                   && /sorry|captcha|verificar/i.test(body)});
} catch (e) {
  done({ok: false, error: String(e), items: []});
}
"""


def _filtrar_hallazgos_periodo(crudos, inicio, fin, fuente="google_web", confiar_filtro_google=False):
    """Deja solo hallazgos del periodo.

    Dia exacto + operadores Google: si no hay fecha visible se acepta el dia pedido.
    Rangos o busqueda sin operadores: hace falta fecha real (snippet, slug o pagina).
    Nunca se inventa la fecha de inicio del rango.
    """
    holgura = _holgura_periodo(inicio, fin)
    dia_exacto = inicio == fin
    out = []
    for it in crudos:
        titulo = " ".join((it.get("titulo") or "").split())
        medio = " ".join((it.get("medio") or "").split())
        enlace = " ".join((it.get("enlace") or "").split())
        if not titulo or not enlace:
            continue
        fh = it.get("fecha")
        if not isinstance(fh, date):
            fh = (_parsear_fecha_visible(it.get("bloque") or "")
                  or _parsear_fecha_visible(titulo)
                  or _fecha_desde_slug_calificadora(enlace))
        if fh is None and confiar_filtro_google and dia_exacto:
            fh = inicio
        if fh is None or not _fecha_en_periodo(fh, inicio, fin, holgura=holgura):
            continue
        out.append({
            "titulo": titulo, "medio": medio or "Google", "enlace": enlace,
            "fecha": fh, "fuente": fuente,
            "sitio": urlsplit(enlace).netloc,
        })
    return out


def _enriquecer_fechas_calificadoras(driver, crudos, max_visitas=6):
    """Cuando Google no muestra fecha en el snippet, abre el comunicado y la lee."""
    visitas = 0
    out = []
    for it in crudos:
        item = dict(it)
        titulo = item.get("titulo") or ""
        enlace = item.get("enlace") or ""
        fh = (_parsear_fecha_visible(item.get("bloque") or "")
              or _parsear_fecha_visible(titulo)
              or _fecha_desde_slug_calificadora(enlace))
        if fh is None and visitas < max_visitas and _parece_comunicado_calificadora(
                titulo, item.get("medio") or "", enlace):
            fh, final = _resolver_fecha_calificadora(driver, enlace, titulo)
            visitas += 1
            if final:
                item["enlace"] = final
            if fh:
                print(f"        fecha Fitch/Moody: {fh} | {titulo[:70]}")
        if fh is not None:
            item["fecha"] = fh
        out.append(item)
    return out


def _buscar_google_web(driver, terminos, inicio, fin, con_operadores_fecha=True):
    """Busqueda web de Google (como la del usuario): encuentra Fitch/Moody's.

    news.google suele omitir comunicados de calificadoras; google.com/search si los trae.
    """
    q = _consulta_fecha_exacta(terminos, inicio, fin) if con_operadores_fecha else terminos
    tbs = (f"cdr:1,cd_min:{inicio.month}/{inicio.day}/{inicio.year},"
           f"cd_max:{fin.month}/{fin.day}/{fin.year}")
    params = {"q": q, "hl": "es-419", "gl": "CO", "num": "15"}
    if con_operadores_fecha:
        params["tbs"] = tbs
    url = f"https://www.google.com/search?{urlencode(params)}"
    driver.get(url)
    time.sleep(_delay(2.8, 0.6))
    # Solo URL /sorry/ cuenta como bloqueo duro aqui (el HTML de resultados
    # a veces menciona 'traffic' y daba falso positivo).
    if "sorry" in (driver.current_url or "").casefold() or _es_bloqueo(driver.current_url):
        raise BloqueoGoogle("Google mostro el aviso de trafico automatizado en la busqueda web.")
    try:
        driver.set_script_timeout(25)
    except Exception:
        pass
    data = driver.execute_async_script(_JS_GOOGLE_WEB)
    if not data or not data.get("ok"):
        raise ValueError(f"No se leyeron resultados web: {(data or {}).get('error', '')}")
    if data.get("bloqueado"):
        raise BloqueoGoogle("Google mostro el aviso de trafico automatizado en la busqueda web.")
    crudos = data.get("items") or []
    dia_exacto = inicio == fin
    # Dia exacto + operadores: confiar en Google. Rangos o sin operadores:
    # resolver fecha real (slug/pagina) porque el snippet casi nunca la trae.
    if not (con_operadores_fecha and dia_exacto):
        crudos = _enriquecer_fechas_calificadoras(driver, crudos)
    return _filtrar_hallazgos_periodo(
        crudos, inicio, fin, "google_web",
        confiar_filtro_google=con_operadores_fecha and dia_exacto), url


def _buscar_fecha_exacta(driver, terminos, inicio, fin):
    """Trae hallazgos SOLO del periodo pedido (dia exacto o rango).

    Orden (el que funciona para calificadoras como Fitch el 11-nov-2026):
    1) Google web con after/before + tbs=cdr
    2) Google web SIN operadores de fecha + filtro local por fecha del snippet
       (asi aparecen 'Fitch Baja Calificación… CC(col)' aunque news.google este vacio)
    3) news.google RSS/HTML con after/before
    """
    hallados = []
    vistos = set()
    url_usada = ""

    def _meter(lista):
        for h in lista:
            clave = (normalizar(h["titulo"]), str(h["fecha"]))
            if clave in vistos:
                continue
            vistos.add(clave)
            hallados.append(h)

    # 1) Google web con fecha en query + tbs
    print(f"    → Google web fecha exacta {inicio}..{fin}")
    try:
        lista, url_usada = _buscar_google_web(driver, terminos, inicio, fin, True)
        _meter(lista)
        print(f"      web+fecha: {len(lista)} (acum {len(hallados)})")
    except BloqueoGoogle as e:
        print(f"      web+fecha bloqueo suave: {e}")
    except Exception as e:
        print(f"      web+fecha fallo: {type(e).__name__}: {e}")

    # 2) Google web SIN after/before + filtro local por fecha del snippet.
    #    Es como busca una persona: "cambio de calificación Ruta al Mar".
    if len(hallados) < 2:
        print(f"    → Google web + filtro local de fecha {inicio}..{fin}")
        try:
            lista, url2 = _buscar_google_web(driver, terminos, inicio, fin, False)
            _meter(lista)
            if not url_usada:
                url_usada = url2
            print(f"      web+filtro: +{len(lista)} (acum {len(hallados)})")
        except BloqueoGoogle as e:
            print(f"      web+filtro bloqueo suave: {e}")
        except Exception as e:
            print(f"      web+filtro fallo: {type(e).__name__}: {e}")

    # 3) news.google (complemento)
    q = _consulta_fecha_exacta(terminos, inicio, fin)
    params = urlencode({"q": q, **EDICION_GOOGLE})
    print(f"    → news.google RSS/HTML {inicio}..{fin}")
    try:
        if "news.google.com" not in (driver.current_url or ""):
            driver.get(f"{BASE_GOOGLE}/?hl=es-419&gl=CO&ceid=CO:es-419")
            time.sleep(_delay(1.5, 0.4))
        try:
            items = _items_rss(_descargar_rss(driver, f"{BASE_GOOGLE}/rss/search?{params}"))
            _meter(_items_rss_a_hallazgos(items, inicio, fin))
        except Exception as e:
            print(f"      RSS: {type(e).__name__}")
        driver.get(f"{BASE_GOOGLE}/search?{params}")
        time.sleep(_delay(2.2, 0.5))
        if not (_es_bloqueo(driver.current_url) or _es_bloqueo(driver.page_source)):
            _meter(_extraer_nws_de_pagina(driver, inicio, fin))
        print(f"      news.google acum {len(hallados)}")
    except BloqueoGoogle as e:
        print(f"      news.google bloqueo suave: {e}")
    except Exception as e:
        print(f"      news.google fallo: {type(e).__name__}: {e}")

    return hallados, url_usada or f"https://www.google.com/search?q={urlencode({'q': terminos})}"


def _items_rss_a_hallazgos(items, inicio, fin):
    """Convierte items RSS a hallazgos; solo fechas del periodo pedido."""
    holgura = _holgura_periodo(inicio, fin)
    hallados = []
    for item in items:
        fh = _fecha_colombia(item.findtext("pubDate"))
        if fh is None or not _fecha_en_periodo(fh.date(), inicio, fin, holgura=holgura):
            continue
        titulo = " ".join((item.findtext("title") or "").split())
        medio = " ".join((item.findtext("source") or "").split())
        if medio and titulo.casefold().endswith(f" - {medio}".casefold()):
            titulo = titulo[: -len(f" - {medio}")].rstrip()
        enlace = " ".join((item.findtext("link") or "").split())
        if not titulo or not enlace:
            continue
        hallados.append({
            "titulo": titulo, "medio": medio, "enlace": enlace,
            "fecha": fh.date(), "fuente": "rss",
            "sitio": urlsplit((item.find("source").get("url", "") if item.find("source") is not None else "")).netloc,
        })
    return hallados


# ------------------------------------------------------------------ analisis LLM local
def modelo_bonos():
    """Modelo local exclusivo de bonos (BONOS_OLLAMA_MODEL en el .env).

    Por defecto ``bonos-viales``: un Ollama creado solo para esta cartera
    (modelos/financiero/bonos_viales.Modelfile), distinto del modelo general del motor.
    """
    try:
        for linea in (RAIZ / ".env").read_text(encoding="utf-8").splitlines():
            if linea.strip().startswith("BONOS_OLLAMA_MODEL="):
                return linea.split("=", 1)[1].strip().strip('"').strip("'") or "bonos-viales"
    except OSError:
        pass
    return os.getenv("BONOS_OLLAMA_MODEL", "bonos-viales")


PROMPT_BONO = """Analiza SOLO este bono. El scraper ya filtro homonimos: solo te
entrega noticias marcadas PERTINENTE (identifican este activo). Interpreta
titular y, si hay, CUERPO. No atribuyas al bono noticias de otros paises,
entretenimiento, deporte, oceano Pacifico, "costa" generica o peajes sin
nombrar ESTA concesion / peaje / ISIN / emisor.

Responde UNICAMENTE un JSON valido:
{{"nivel": "relevante|contexto|sin_evidencia",
  "que_cambio": "solo hechos acreditados sobre ESTE bono; si nada aplica di Sin evidencias pertinentes",
  "por_que_importa": "efecto (o no) sobre el pago a tenedores de ESTE bono",
  "evidencias": ["Hecho (titular|cuerpo, Medio, AAAA-MM-DD)"],
  "noticias_usadas": ["id o titular corto de las que SI usaste"],
  "noticias_ignoradas": ["titular corto · motivo por el que no aplica a este bono"],
  "proximo_hito": "proximo hito verificable o No consta",
  "preguntas": ["solo si un hecho material del activo quedo incompleto"]}}

Usa "relevante" solo si hay efecto material en recaudo, contrato, calificacion,
liquidez o servicio de la deuda DE ESTE bono. Usa "contexto" solo si el activo
esta identificado pero sin novedad crediticia. Si tras revisar nada aplica:
"sin_evidencia".

BONO: {codigo} - {bono} | emisor {emisor} | ISIN {isin} | vencimiento {vencimiento} | margen UVR {margen}%
IDENTIFICADORES VALIDOS: {identificadores}
PERIODO: {inicio} a {fin}
NOTICIAS PERTINENTES:
{titulares}
"""


def _resumen_deterministico(por_bono_noticias, inicio, fin):
    """Respaldo sin LLM: conteos y mencion en titular, sin interpretar."""
    por_bono, hay = [], False
    for codigo, filas in por_bono_noticias.items():
        en_titular = [f for f in filas if f["mencion_en_titular"] == "Sí"]
        nivel = "contexto" if en_titular else ("sin_evidencia" if not filas else "contexto")
        por_bono.append({
            "codigo": codigo, "nivel": nivel,
            "que_cambio": (f"{len(filas)} noticia(s) en el periodo, {len(en_titular)} con mencion en el titular."
                           if filas else "Sin noticias en el periodo."),
            "por_que_importa": "Revision pendiente: el modelo local no respondio; ver hoja Noticias_por_bono.",
            "evidencias": [f'{f["titulo"]} ({f["medio"]}, {f["fecha_publicacion"]})' for f in en_titular[:3]],
            "proximo_hito": "No consta",
        })
    return {"hay_relevancia": hay, "fuente": "deterministico_sin_llm",
            "resumen_ejecutivo": (f"Semana {inicio} a {fin}: se recolectaron noticias de los 6 bonos viales, "
                                  "pero el modelo local no respondio. Revisa el Excel adjunto antes de concluir."),
            "por_bono": por_bono, "preguntas_pendientes": []}


def analizar_con_llm(noticias_por_bono_filas, inicio, fin, bonos=None):
    """Analisis con el modelo exclusivo de bonos, UNA llamada por bono.

    Solo recibe noticias PERTINENTE (el filtro duro ya saco Harry Potter,
    Liga del Pacifico, Chile, etc.). SECTORIAL no se atribuye al bono.
    """
    bonos = bonos or cargar_bonos()
    modelo = modelo_bonos()
    por_bono, preguntas, fallos = [], [], 0
    for codigo, bono in bonos.items():
        todas = noticias_por_bono_filas.get(codigo, [])
        filas = [f for f in todas if f.get("pertinencia") == "PERTINENTE"]
        if not filas:
            por_bono.append({"codigo": codigo, "nivel": "sin_evidencia",
                             "que_cambio": "Sin noticias pertinentes del activo en el periodo.",
                             "por_que_importa": "Sin evidencia suficiente esta semana.",
                             "evidencias": [], "proximo_hito": "No consta",
                             "noticias_usadas": [], "noticias_ignoradas": []})
            continue
        bloques = []
        for f in filas[:25]:
            bloque = (f"- [{f['fecha_publicacion']}] {f['titulo']} | medio: {f['medio']} "
                      f"| pertinencia: {f.get('pertinencia')} ({f.get('pertinencia_motivo', '')}) "
                      f"| categorias: {f['categorias']} "
                      f"| contenido: {f.get('contenido_estado', 'NO CONSULTADO')}")
            if f.get("contenido_extracto"):
                bloque += f"\n  CUERPO: {f['contenido_extracto'][:1800]}"
            bloques.append(bloque)
        titulares = "\n".join(bloques)
        ids = ", ".join((*bono.get("fuertes", ()), bono["emisor"], bono["concesionaria"], bono["isin"]))
        prompt = PROMPT_BONO.format(codigo=codigo, bono=bono["bono"], emisor=bono["emisor"],
                                    isin=bono["isin"], vencimiento=bono["vencimiento"],
                                    margen=bono["margen_uvr_pct"], inicio=inicio, fin=fin,
                                    identificadores=ids, titulares=titulares)
        datos = None
        try:
            datos = ollama_client.generate_json(prompt, retries=1, temperature=0.0, modelo=modelo)
        except Exception as e:
            print(f"⚠ Modelo de bonos no respondio para {codigo} ({type(e).__name__}).")
        if not isinstance(datos, dict) or datos.get("nivel") not in ("relevante", "contexto", "sin_evidencia"):
            fallos += 1
            respaldo = _resumen_deterministico({codigo: filas}, inicio, fin)["por_bono"][0]
            por_bono.append(respaldo)
            continue
        datos["codigo"] = codigo
        datos.setdefault("evidencias", [])
        datos.setdefault("proximo_hito", "No consta")
        preguntas += [str(q) for q in (datos.pop("preguntas", None) or [])]
        por_bono.append(datos)
        print(f"  {codigo}: {datos['nivel']} ({len(filas)} noticia(s))")
    hay = any(p.get("nivel") == "relevante" for p in por_bono)
    relevantes = [p["codigo"] for p in por_bono if p.get("nivel") == "relevante"]
    total_noticias = sum(len(v) for v in noticias_por_bono_filas.values())
    if hay:
        resumen = (f"Semana {inicio} a {fin}: hay señales relevantes en {', '.join(relevantes)} "
                   f"para el pago a los tenedores. Se recolectaron {total_noticias} relaciones "
                   "noticia-bono en los 6 bonos viales; el detalle y las evidencias van por bono "
                   "en este correo y en el Excel adjunto.")
    else:
        resumen = (f"Semana {inicio} a {fin}: no se encontro nada relevante para los activos de la "
                   f"empresa. Se recolectaron {total_noticias} relaciones noticia-bono y ninguna "
                   "acredita un efecto en recaudo, contrato, calificacion, liquidez o servicio de "
                   "la deuda (contexto o sin evidencia). El detalle va en el Excel adjunto.")
    if fallos:
        resumen += f" Nota: {fallos} bono(s) quedaron con analisis de respaldo porque el modelo no respondio."
    return {"hay_relevancia": hay, "resumen_ejecutivo": resumen, "por_bono": por_bono,
            "preguntas_pendientes": preguntas[:6],
            "fuente": (f"llm_bonos:{modelo}" if fallos < len(bonos) else "deterministico_sin_llm")}


# ------------------------------------------------------------------ tablas / Excel (del notebook)
def _armar_tablas(noticias, relaciones, control, bonos_map, inicio, fin, analisis, descartadas=None):
    resumen = []
    if not isinstance(bonos_map, dict):
        bonos_map = {c: BONOS[c] for c in bonos_map if c in BONOS}
    for codigo, bono in bonos_map.items():
        rel = [r for r in relaciones.values() if r["codigo_bono"] == codigo]
        pertinentes = [r for r in rel if r.get("pertinencia") == "PERTINENTE"]
        cons = [c for c in control if c["codigo_bono"] == codigo]
        resumen.append({
            "codigo_bono": codigo, "bono": bono["bono"], "emisor": bono["emisor"],
            "isin_referencia": bono["isin"], "vencimiento": bono["vencimiento"],
            "margen_uvr_pct": bono["margen_uvr_pct"], "desde": str(inicio), "hasta": str(fin),
            "noticias_rss": len(rel) + sum(1 for d in (descartadas or []) if d.get("codigo_bono") == codigo),
            "noticias_pertinentes": len(pertinentes),
            "noticias_descartadas": sum(1 for d in (descartadas or []) if d.get("codigo_bono") == codigo),
            "menciones_en_titular": sum(1 for r in pertinentes if r["mencion_en_titular"] == "Sí"),
            "consultas_programadas": len(cons),
            "consultas_con_error": sum(1 for c in cons if c["estado"] == "ERROR"),
            "consultas_no_ejecutadas": sum(1 for c in cons if c["estado"] == "NO EJECUTADA"),
            "estado_ejecucion": "COMPLETA" if all(c["estado"] == "OK" for c in cons) else "REVISAR CONSULTAS",
            "nivel_llm": next((p.get("nivel", "") for p in analisis.get("por_bono", []) if p.get("codigo") == codigo), ""),
        })
    por_bono = sorted([r for r in relaciones.values() if r.get("pertinencia") == "PERTINENTE"],
                      key=lambda r: (r["codigo_bono"], r["fecha_publicacion"], r["titulo"]))
    unicas, vistas = [], {}
    for r in por_bono:
        if r["id_noticia"] in vistas:
            continue
        vistas[r["id_noticia"]] = True
        n = noticias[r["id_noticia"]]
        bonos_n = sorted({x["codigo_bono"] for x in por_bono if x["id_noticia"] == r["id_noticia"]})
        unicas.append({**n, "bonos_asociados": ", ".join(bonos_n),
                       "pertinencia": r.get("pertinencia", ""),
                       "pertinencia_motivo": r.get("pertinencia_motivo", "")})
    semanal = [{"campo": "periodo", "valor": f"{inicio} a {fin}"},
               {"campo": "hay_relevancia", "valor": str(analisis.get("hay_relevancia"))},
               {"campo": "fuente_analisis", "valor": analisis.get("fuente", "")},
               {"campo": "resumen_ejecutivo", "valor": analisis.get("resumen_ejecutivo", "")}]
    for p in analisis.get("por_bono", []):
        semanal.append({"campo": f'{p.get("codigo")} · {p.get("nivel")}',
                        "valor": f'Qué cambió: {p.get("que_cambio", "")} | Por qué importa: {p.get("por_que_importa", "")} '
                                 f'| Próximo hito: {p.get("proximo_hito", "")} | Evidencias: {"; ".join(p.get("evidencias") or [])}'})
    for q in analisis.get("preguntas_pendientes") or []:
        semanal.append({"campo": "pregunta_pendiente", "valor": q})
    return {"Resumen": resumen, "Noticias_por_bono": por_bono, "Noticias_unicas": unicas,
            "Descartadas": list(descartadas or []), "Consultas": control, "Resumen_semanal": semanal}


def exportar_excel(tablas, carpeta):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        import csv
        for nombre, filas in tablas.items():
            if not filas:
                continue
            with (carpeta / f"{nombre}.csv").open("w", encoding="utf-8-sig", newline="") as a:
                w = csv.DictWriter(a, fieldnames=list(filas[0].keys()), delimiter=";")
                w.writeheader(); w.writerows(filas)
        return carpeta / "Noticias_bonos_viales.csv"
    libro = Workbook(); libro.remove(libro.active)
    anchos = {"titulo": 74, "consulta": 62, "bono": 33, "emisor": 42, "valor": 110,
              "enlace_noticia": 48, "url_busqueda": 48, "categorias": 37}
    for nombre, filas in tablas.items():
        hoja = libro.create_sheet(nombre[:31])
        columnas = list(filas[0].keys()) if filas else ["sin_datos"]
        hoja.append(columnas); hoja.freeze_panes = "A2"
        for celda in hoja[1]:
            celda.fill = PatternFill("solid", fgColor="17365D")
            celda.font = Font(color="FFFFFF", bold=True)
            celda.alignment = Alignment(vertical="center", wrap_text=True)
        for i, col in enumerate(columnas, 1):
            hoja.column_dimensions[get_column_letter(i)].width = anchos.get(col, min(28, max(15, len(col) + 2)))
        for fila in filas:
            hoja.append([fila.get(c) for c in columnas])
        hoja.auto_filter.ref = hoja.dimensions
    ruta = carpeta / "Noticias_bonos_viales.xlsx"
    libro.save(ruta)
    return ruta


# ------------------------------------------------------------------ fase 2: abrir los articulos
_JS_TEXTO = """
const el = document.querySelector('article') || document.querySelector('main') || document.body;
let texto = (el ? el.innerText : '') || '';
const meta = document.querySelector('meta[name="description"]');
return {url: location.href, titulo: document.title,
        texto: texto.replace(/\\s+/g, ' ').trim(),
        meta: meta ? (meta.getAttribute('content') || '') : ''};
"""
_MARCAS_PAYWALL = ("suscríbete", "suscribete", "contenido exclusivo", "contenido para suscriptores",
                   "inicia sesión para leer", "inicia sesion para", "subscribe to read",
                   "this content is for subscribers", "crea tu cuenta gratis", "regístrate para leer")
_PRIORIDAD_CATEGORIA = {"Calificación": 0, "Deuda y pagos": 1, "Contrato y recaudo": 2,
                        "ISIN": 3, "Auditoría": 4, "Proyecto": 5}


def _priorizar_noticias(noticias, relaciones):
    """Solo PERTINENTE; primero las que mas pueden mover el credito."""
    ids_ok = {r["id_noticia"] for r in relaciones.values() if r.get("pertinencia") == "PERTINENTE"}

    def clave(item):
        id_n, _n = item
        rels = [r for r in relaciones.values() if r["id_noticia"] == id_n]
        mencion = 0 if any(r["mencion_en_titular"] == "Sí" for r in rels) else 1
        cat = min((_PRIORIDAD_CATEGORIA.get(c.strip(), 6)
                   for r in rels for c in r["categorias"].split(",")), default=6)
        return (mencion, cat)
    return [n for _id, n in sorted(noticias.items(), key=clave) if _id in ids_ok]


def abrir_articulos(driver, noticias, relaciones, max_articulos=20):
    """Fase 2: abre el link de cada noticia prioritaria con el mismo Chrome.

    El LLM no navega: aqui el scraper resuelve la redireccion de Google,
    extrae el texto principal y lo guarda en la noticia (auditable en el
    Excel). Paywall, bloqueo o texto insuficiente quedan PENDIENTE y el
    analisis trabajara solo con el titular, diciendolo.
    """
    candidatas = _priorizar_noticias(noticias, relaciones)[:max(0, int(max_articulos))]
    if not candidatas:
        return
    print(f"Fase 2: abriendo {len(candidatas)} articulo(s) prioritario(s)…")
    for n in candidatas:
        try:
            driver.get(n["enlace_noticia"])
            time.sleep(_delay(2.5, 0.8))
            datos = driver.execute_script(_JS_TEXTO) or {}
        except Exception as e:
            n.update(contenido_estado="PENDIENTE", contenido_extracto="",
                     url_final=n.get("url_final", ""))
            print(f"  {n['id_noticia']} PENDIENTE al abrir: {type(e).__name__}")
            continue
        texto = (datos.get("texto") or "").strip()
        n["url_final"] = datos.get("url") or ""
        n["contenido_caracteres"] = len(texto)
        bajo = texto[:6000].casefold()
        if _es_bloqueo(texto[:4000]) or _es_bloqueo(n["url_final"]):
            n["contenido_estado"] = "PENDIENTE (bloqueo del medio)"
        elif len(texto) < 400:
            n["contenido_estado"] = "PENDIENTE (sin texto suficiente)"
        elif any(m in bajo for m in _MARCAS_PAYWALL) and len(texto) < 2500:
            n["contenido_estado"] = "PENDIENTE (paywall)"
        else:
            n["contenido_estado"] = "OK"
        n["contenido_extracto"] = texto[:6000] if n["contenido_estado"] == "OK" else ""
        print(f"  {n['id_noticia']} {n['contenido_estado']} · {len(texto)} caracteres · {n['url_final'][:80]}")


# ------------------------------------------------------------------ orquestacion
ESPERAS_429 = (90, 240)  # segundos antes de reintentar una consulta bloqueada


def ejecutar(dias=7, limite_consultas=None, pausa_segundos=18.0, tarea=None, max_articulos=20,
             inicio=None, fin=None, modo=None, fecha=None, anio=None, mes=None, categoria_id=None):
    """Corrida de scraping. Acepta semana (dias), dia, mes o rango inicio/fin."""
    inicio, fin = resolver_periodo(dias=dias, inicio=inicio, fin=fin, modo=modo,
                                   fecha=fecha, anio=anio, mes=mes)
    bonos = cargar_bonos(categoria_id)
    if not bonos:
        raise ValueError("La categoria no tiene bonos. Agrega al menos uno antes de scrapear.")
    try:
        from app import bonos_catalogo
        kw_globales = bonos_catalogo.palabras_clave_efectivas(categoria_id or "viales")
    except Exception:
        kw_globales = []
    # Keywords del bono ya vienen en bono['palabras_clave']; las de categoria/globales van extra.
    cat_kw = []
    try:
        from app import bonos_catalogo as _bc
        cat = _bc.categoria(categoria_id or "viales") or {}
        cat_kw = list(cat.get("palabras_clave") or [])
        glob = list(_bc.leer().get("palabras_clave_globales") or [])
        extras_base = []
        for k in (*glob, *cat_kw):
            if k not in extras_base:
                extras_base.append(k)
    except Exception:
        extras_base = list(kw_globales)

    etiqueta = (categoria_id or "viales")
    print(f"Monitor de bonos ({etiqueta}) · {inicio} a {fin} · {len(bonos)} bono(s) · Chrome")
    noticias, relaciones, control, descartadas = {}, {}, [], []
    ids_enlace, ids_titular = {}, {}
    driver = _crear_driver()
    bloqueado = False
    try:
        driver.get(f"{BASE_GOOGLE}/?hl=es-419&gl=CO&ceid=CO:es-419")
        time.sleep(_delay(3, 1))
        if _es_bloqueo(driver.current_url) or _es_bloqueo(driver.page_source):
            raise BloqueoGoogle("Google mostro el aviso de trafico automatizado al abrir Noticias.")
        hechas = 0
        total_prog = sum(len(consultas_del_bono(b, extras_base)) for b in bonos.values())
        for codigo, bono in bonos.items():
            if bloqueado:
                break
            print(f"Consultando {bono['bono']}…")
            nombres = (*bono.get("fuertes", ()), *bono.get("alias_titular", ()),
                       bono.get("emisor") or "", bono.get("concesionaria") or "", bono.get("isin") or "")
            aliases = {a for a in map(normalizar, nombres) if a and len(a) >= 8}
            for categoria, terminos in consultas_del_bono(bono, extras_base).items():
                if limite_consultas and hechas >= int(limite_consultas):
                    bloqueado = True; break
                consulta = _consulta_fecha_exacta(terminos, inicio, fin)
                reg = {"id_consulta": f"C{len(control)+1:04d}", "codigo_bono": codigo, "categoria": categoria,
                       "desde": str(inicio), "hasta": str(fin), "estado": "OK", "resultados_rss": 0,
                       "en_periodo": 0, "detalle": "",
                       "consulta": consulta,
                       "url_busqueda": f"{BASE_GOOGLE}/search?{urlencode({'q': consulta, **EDICION_GOOGLE})}",
                       "consultada_en_colombia": datetime.now(COLOMBIA).isoformat(timespec="seconds"),
                       "metodo": "fecha_exacta"}
                control.append(reg)
                if hechas:
                    time.sleep(max(1.0, _delay(pausa_segundos, pausa_segundos * 0.3)))
                hechas += 1
                if tarea is not None:
                    tarea.avance(hechas, int(limite_consultas) if limite_consultas else total_prog)
                hallados = None
                for intento_429 in range(len(ESPERAS_429) + 1):
                    try:
                        hallados, url_usada = _buscar_fecha_exacta(driver, terminos, inicio, fin)
                        reg["url_busqueda"] = url_usada
                        reg["resultados_rss"] = len(hallados)
                        reg["detalle"] = f"Periodo estricto {inicio}..{fin}; {len(hallados)} hallazgo(s)"
                        break
                    except BloqueoGoogle as e:
                        if intento_429 < len(ESPERAS_429):
                            espera = ESPERAS_429[intento_429]
                            print(f"  ⏸ Google pidio pausa (429) en {reg['id_consulta']}: "
                                  f"espero {espera} s y reintento…")
                            time.sleep(espera)
                            continue
                        reg.update(estado="ERROR", detalle=str(e)); print(f"  ⛔ {e}"); bloqueado = True
                    except Exception as e:
                        reg.update(estado="ERROR", detalle=f"{type(e).__name__}: {e}")
                        print(f"  ⚠ {reg['id_consulta']} · {categoria} · {e}")
                        break
                if bloqueado:
                    break
                if hallados is None:
                    continue
                for halla in hallados:
                    titulo = halla["titulo"]
                    medio = halla.get("medio") or ""
                    enlace = halla["enlace"]
                    fh_date = halla["fecha"]
                    clave = _clave_enlace(enlace)
                    if not titulo or not clave:
                        continue
                    reg["en_periodo"] += 1
                    decision, motivo = pertinencia(titulo, medio, bono, categoria)
                    if decision != "PERTINENTE":
                        descartadas.append({
                            "codigo_bono": codigo, "categoria": categoria, "titulo": titulo,
                            "medio": medio, "fecha_publicacion": str(fh_date),
                            "enlace_noticia": enlace, "decision": decision, "motivo": motivo,
                            "id_consulta": reg["id_consulta"]})
                        continue
                    clave_tit = (normalizar(titulo), normalizar(medio), fh_date)
                    id_n = ids_enlace.get(clave) or ids_titular.get(clave_tit)
                    if not id_n:
                        id_n = f"N{len(noticias)+1:04d}"
                        noticias[id_n] = {"id_noticia": id_n, "fecha_publicacion": str(fh_date),
                                          "fecha_hora_colombia": datetime(
                                              fh_date.year, fh_date.month, fh_date.day,
                                              tzinfo=COLOMBIA).isoformat(timespec="seconds"),
                                          "titulo": titulo, "medio": medio, "enlace_noticia": enlace,
                                          "sitio_del_medio": halla.get("sitio") or urlsplit(enlace).netloc,
                                          "url_final": "", "contenido_estado": "NO CONSULTADO",
                                          "contenido_caracteres": 0, "contenido_extracto": ""}
                        ids_enlace[clave] = id_n; ids_titular[clave_tit] = id_n
                    mencion = "Sí" if any(_contiene_frase(normalizar(titulo), a) for a in aliases) else "No"
                    clave_rel = (codigo, id_n)
                    if clave_rel in relaciones:
                        if categoria not in relaciones[clave_rel]["categorias"]:
                            relaciones[clave_rel]["categorias"] += f", {categoria}"
                    else:
                        relaciones[clave_rel] = {
                            "codigo_bono": codigo, "bono": bono.get("bono", codigo),
                            "emisor": bono.get("emisor", ""),
                            "isin_referencia": bono.get("isin", ""),
                            "vencimiento": bono.get("vencimiento", ""),
                            "margen_uvr_pct": bono.get("margen_uvr_pct", 0), **noticias[id_n],
                            "mencion_en_titular": mencion, "categorias": categoria,
                            "ids_consulta": reg["id_consulta"],
                            "pertinencia": decision, "pertinencia_motivo": motivo}
            # fin consultas bono
        if noticias:
            abrir_articulos(driver, noticias, relaciones, max_articulos=max_articulos)
            # Revalidar con el cuerpo: un titular ambiguo puede caer tras leer el articulo.
            for clave_rel, r in list(relaciones.items()):
                n = noticias[r["id_noticia"]]
                r.update({k: n.get(k, "") for k in
                          ("url_final", "contenido_estado", "contenido_caracteres", "contenido_extracto")})
                decision, motivo = pertinencia(r["titulo"], r["medio"], bonos[r["codigo_bono"]],
                                               r["categorias"].split(",")[0].strip(),
                                               cuerpo=r.get("contenido_extracto") or "")
                if decision != "PERTINENTE":
                    descartadas.append({
                        "codigo_bono": r["codigo_bono"], "categoria": r["categorias"],
                        "titulo": r["titulo"], "medio": r["medio"],
                        "fecha_publicacion": r["fecha_publicacion"],
                        "enlace_noticia": r.get("url_final") or r["enlace_noticia"],
                        "decision": decision, "motivo": f"Tras leer cuerpo: {motivo}",
                        "id_consulta": r.get("ids_consulta", "")})
                    del relaciones[clave_rel]
                    print(f"  ✂ {r['id_noticia']} descartada tras cuerpo · {r['codigo_bono']}: {motivo}")
                else:
                    r["pertinencia"], r["pertinencia_motivo"] = decision, motivo
    finally:
        try:
            driver.quit()
        except Exception:
            pass

    por_bono_filas = defaultdict(list)
    for r in relaciones.values():
        por_bono_filas[r["codigo_bono"]].append(r)
    print(f"Pertinentes: {len(relaciones)} · Descartadas: {len(descartadas)} · "
          f"Noticias unicas abiertas: {len(noticias)}")
    print("Analizando con el modelo local…")
    analisis = analizar_con_llm(dict(por_bono_filas), inicio, fin, bonos=bonos)
    analisis["noticias_unicas"] = len({r["id_noticia"] for r in relaciones.values()})
    analisis["relaciones"] = len(relaciones)
    analisis["descartadas"] = len(descartadas)
    analisis["consultas"] = dict(Counter(c["estado"] for c in control))
    analisis["bloqueado_por_google"] = bool(bloqueado and analisis["consultas"].get("ERROR"))
    analisis["categoria_id"] = categoria_id or "viales"
    programadas = total_prog
    ok = analisis["consultas"].get("OK", 0)
    if ok < programadas and not limite_consultas:
        analisis["corrida_incompleta"] = True
        motivo = ("Google bloqueo las consultas (HTTP 429) incluso tras esperar y reintentar"
                  if analisis["bloqueado_por_google"] else "algunas consultas fallaron")
        analisis["resumen_ejecutivo"] = (
            f"ATENCION: corrida INCOMPLETA, solo {ok} de {programadas} consultas se ejecutaron "
            f"({motivo}). Las conclusiones de abajo no cubren toda la cartera; conviene repetir "
            "la corrida con el boton manual mas tarde; no significa que la semana no tuviera "
            "noticias. " + (analisis.get("resumen_ejecutivo") or ""))

    tablas = _armar_tablas(noticias, relaciones, control, bonos, inicio, fin, analisis, descartadas)
    sello = datetime.now(COLOMBIA).strftime("%Y%m%d_%H%M%S")
    carpeta = CARPETA_SALIDA / f"{inicio}_a_{fin}_{sello}"
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta_excel = exportar_excel(tablas, carpeta)
    resultado = {"inicio": str(inicio), "fin": str(fin), "excel": str(ruta_excel),
                 "carpeta": str(carpeta), "analisis": analisis,
                 "categoria_id": categoria_id or "viales",
                 "generado_en": datetime.now(COLOMBIA).isoformat(timespec="seconds")}
    (carpeta / "resumen_semanal.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    (CARPETA_SALIDA / "ultimo.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Excel: {ruta_excel}")
    return resultado


def leer_ultimo():
    ruta = CARPETA_SALIDA / "ultimo.json"
    if not ruta.is_file():
        return None
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return None
