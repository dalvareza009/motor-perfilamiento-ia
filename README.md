# Agente de Web Scraping · Global Seguros

Aplicación interna de **Global Seguros** que consulta fuentes web y oficiales, organiza la información encontrada y la entrega a cada área en su propia vista y, cuando corresponde, por correo.

El agente reúne cuatro scrapings independientes:

| Área en la pantalla de entrada | Para qué sirve |
| --- | --- |
| **Scraping Mercadeo** | Perfilamiento comercial: segmentos, clientes, borradores de mensajes y lectura de perfiles públicos autorizados. |
| **Scraping Financiero** | Seguimiento de noticias que pueden afectar los bonos de la cartera, empezando por los bonos de concesiones viales. |
| **Scraping Ciberseguridad** | Vigilancia de vulnerabilidades publicadas que pueden afectar los recursos tecnológicos de la compañía. |
| **Scraping Jurídico** | Vigilancia de normas y proyectos normativos oficiales que pueden tener impacto en Global Seguros, CICOL y GICOL. |

Cada área tiene su propio acceso, sus fuentes, sus resultados y su entrega. La información de un scraping no se mezcla con la de otro.

| | |
| --- | --- |
| Código | https://github.com/dalvareza009/motor-perfilamiento-ia |
| Aplicación publicada | https://motor-perfilamiento-ia.vercel.app |
| Uso local | http://127.0.0.1:8000 |

## Cómo se entra

Al abrir el agente aparece el nombre **Agente-Web Scraping** y la indicación **«Elige a qué scraping quieres entrar»**.

1. Se elige el área: Mercadeo, Financiero, Ciberseguridad o Jurídico.
2. **Mercadeo** pide además el rol: Analista, Asesor o Administrador.
3. Financiero, Ciberseguridad y Jurídico entran directamente a su vista, sin roles.

---

## 1. Scraping Mercadeo

Sirve al equipo comercial para conocer mejor a los clientes y preparar comunicaciones con la información disponible.

### Qué hace

- **Panel y segmentos:** conteos por grupo y plantillas de mensaje. Para el rol Analista, los grupos con menos de 5 personas se ocultan.
- **Clientes:** ficha de cada cliente, hechos tomados de su perfil, perfil elaborado con IA y borradores por canal.
- **Asistente:** recibe preguntas en lenguaje natural, identifica la intención y consulta la base de datos o prepara mensajes.
- **Borradores:** revisión de los textos y control de estados: borrador, revisión, aprobado y enviado.
- **Conocimiento:** información de producto tomada del sitio web, aprobada por una persona antes de usarse.
- **Perfiles públicos:** lectura de perfiles autorizados en LinkedIn, Facebook, Instagram, X, Substack y Reddit.
- **Duplicados y auditoría:** revisión de registros repetidos y registro de las consultas realizadas.

Las cifras salen de la base de datos. El modelo interpreta preguntas y redacta textos, y no inventa coberturas ni datos personales. Los hechos obtenidos de redes sociales pasan por revisión humana antes de usarse en un mensaje.

### Roles de Mercadeo

| Rol | Alcance |
| --- | --- |
| Analista | Cifras agregadas, resúmenes y plantillas. |
| Asesor | Lo anterior, más fichas y borradores individuales o por lote. |
| Administrador | Lo anterior, más conocimiento, perfiles, duplicados, carga de información y auditoría. |

### Perfiles públicos

Solo se leen perfiles incluidos en `data/perfiles_autorizados.json` con la autorización marcada.

1. Entrar como Administrador y abrir **Perfiles públicos**.
2. Pegar la dirección del perfil.
3. Extraer. Chrome se abre para iniciar sesión en la red y confirmar la lectura.
4. Los hechos quedan pendientes de revisión. Los aprobados pueden usarse en los borradores.

Se recoge, cuando la persona lo publica, a quién sigue, sus intereses, publicaciones útiles para el acercamiento comercial, estado civil, familia, estudios, empresa y lugar de residencia. El rango salarial solo se toma si la persona lo publica y queda disponible para el asesor; nunca se incluye en el mensaje al cliente. Los memes, el clima y los textos propios de la interfaz se descartan.

### Archivos de Mercadeo

| Ubicación | Contenido |
| --- | --- |
| `app/` | API, reglas de negocio, permisos, base de datos y conexión con el modelo. |
| `frontend/js/vistas/` | Pantallas de panel, segmentos, clientes, asistente, borradores, conocimiento, perfiles, duplicados y auditoría. |
| `*_activity_scraper.py` | Lectores de actividad de LinkedIn, Facebook, Instagram, X, Substack y Reddit. |
| `data/` | Lista de perfiles autorizados y su archivo de ejemplo. |
| `docs/cumplimiento/` | Privacidad y condiciones de los proveedores de extracción. |
| `docs/arquitectura/` | Diagrama del proceso de LinkedIn. |

---

## 2. Scraping Financiero

Sigue las noticias que pueden influir en los bonos que tiene la compañía. La categoría inicial es **Bonos viales**, con las concesiones Unión del Sur (UDS), Montes de María (MDM), Autopista Río Magdalena (ARM), Ruta al Mar (RAM), Costera (COS) y Pacífico Tres (P3). Desde la vista se pueden agregar otras categorías y otros bonos.

### Cómo funciona

1. Consulta Google Noticias desde Chrome, con pausas entre búsquedas.
2. Relaciona cada noticia con el bono correspondiente y descarta las que solo coinciden por palabras sueltas.
3. Lee el contenido del artículo cuando está disponible.
4. Analiza las noticias con el modelo local `bonos-viales`, dedicado a esta cartera. El análisis indica qué cambió, por qué importa para el pago a los tenedores y cuál es la evidencia. Si no hay información suficiente, lo indica así.
5. Genera el Excel con el resumen, las noticias por bono, las noticias únicas y las consultas realizadas.
6. Entrega el resultado al flujo de n8n de Financiero, que envía el correo con el resumen y el Excel adjunto.

El catálogo de bonos, las consultas y las palabras clave se editan desde la vista de Financiero. Los destinatarios del correo también se configuran allí.

### Archivos de Financiero

| Ubicación | Contenido |
| --- | --- |
| `app/bonos_noticias.py` | Consulta de noticias, filtro de pertinencia, lectura de artículos, análisis y Excel. |
| `app/bonos_catalogo.py` | Catálogo editable de categorías y bonos. |
| `app/bonos_agenda.py` | Programación de las ejecuciones. |
| `app/bonos_correo.py` | Destinatarios y preparación del correo. |
| `app/bonos_n8n.py` | Envío del resultado al flujo de n8n. |
| `frontend/js/vistas/bonos.js` | Vista de Financiero. |
| `modelos/financiero/bonos_viales.Modelfile` | Definición del modelo local de análisis de bonos. |
| `n8n/financiero/flujo_bonos_semanales.json` | Flujo de n8n que recibe el resultado y envía el correo. |
| `resultados_noticias_bonos/` | Resultados de cada ejecución. Se guarda solo en el equipo y no se sube al repositorio. |

Para crear el modelo local:

```powershell
ollama create bonos-viales -f modelos\financiero\bonos_viales.Modelfile
```

---

## 3. Scraping Ciberseguridad

Vigila las vulnerabilidades publicadas que pueden afectar los recursos tecnológicos usados por la compañía.

### Fuentes

Las páginas del scraping se ven siempre en la vista de Ciberseguridad, en **Páginas del scraping**. Allí se pueden editar, activar, apagar, eliminar o añadir. El cambio queda guardado para las ejecuciones siguientes.

- **NVD (NIST):** vulnerabilidades CVE publicadas en el periodo consultado.
- **CVE.org:** registro oficial de CVE recién publicados.
- **CISA KEV:** catálogo de vulnerabilidades que se sabe que están siendo explotadas.
- **Boletines de CISA:** avisos que mencionan los recursos vigilados.
- **Páginas de fabricante y ColCERT:** quedan en la lista como referencia editable del catálogo.

### Recursos vigilados

El catálogo se organiza por categorías y se puede editar desde la vista:

| Categoría | Recursos |
| --- | --- |
| Lenguajes de programación | PHP, Python, Java / OpenJDK, R, Angular |
| Sistemas operativos | Linux, Windows Server |
| Servidores y plataformas | NGINX, IIS, VMware, GlassFish |
| Bases de datos | SQL Server, Sybase |
| Nube y aplicaciones | AWS, Azure, Bizagi, WordPress |

Cada vulnerabilidad se cruza con los recursos del catálogo. Cuando no se conoce la versión instalada, el resultado pide confirmar la versión antes de concluir que la compañía está afectada. El nivel de peligro tiene en cuenta si la vulnerabilidad está en el catálogo KEV y su puntaje CVSS.

El resultado actualiza el Excel acumulativo `Gestion_Vulnerabilidades_Boletines_Externos.xlsx`, con el registro de vulnerabilidades y los tiempos de atención según la criticidad, sin repetir CVE. El flujo de n8n de Ciberseguridad envía el correo con ese Excel y puede publicar el aviso en el grupo de Teams de Ciberseguridad.

La ejecución se puede lanzar a mano o programar por día, por semana o cada cierto número de horas. Los destinatarios del correo se organizan por grupos.

### Archivos de Ciberseguridad

| Ubicación | Contenido |
| --- | --- |
| `app/ciber_vuln.py` | Consulta de NVD, CVE.org y CISA, cruce con los recursos, nivel de peligro y Excel. |
| `app/ciber_fuentes.py` | Lista editable de las páginas del scraping. |
| `app/ciber_catalogo.py` | Catálogo editable de categorías, recursos y palabras clave. |
| `app/ciber_destinatarios.py` | Grupos y destinatarios del correo de Ciberseguridad. |
| `app/ciber_agenda.py` | Programación de las ejecuciones. |
| `app/ciber_n8n.py` | Envío del resultado al flujo de n8n. |
| `frontend/js/vistas/ciber.js` | Vista de Ciberseguridad. |
| `configuracion/ciberseguridad/catalogo.json` | Categorías y recursos vigilados. |
| `n8n/ciberseguridad/flujo_vulnerabilidades.json` | Flujo de n8n para el correo y el aviso en Teams. |
| `n8n/ciberseguridad/guia.md` | Pasos para importar y activar ese flujo. |
| `resultados_ciberseguridad/` | Páginas, grupos, resultados de cada ejecución y Excel acumulativo. Se guardan en el equipo. |

---

## 4. Scraping Jurídico

Hace la vigilancia normativa para **Global Seguros**, **CICOL** y **GICOL**. Consulta las publicaciones de entidades oficiales, lee el contenido de cada norma y determina si su objeto corresponde a los temas que interesan a estas compañías.

### Fuentes oficiales

- Superintendencia Financiera de Colombia
- Superintendencia de Sociedades
- Superintendencia de Industria y Comercio
- Presidencia de la República
- DIAN
- Senado de la República y Cámara de Representantes
- Ministerio de Comercio, Industria y Turismo
- Ministerio de Educación Nacional
- Ministerio de Hacienda y Crédito Público
- Ministerio de Salud y Protección Social
- Ministerio TIC
- Ministerio del Trabajo

Las fuentes se pueden agregar, editar o desactivar desde la vista de Jurídico.

### Qué información se considera relevante

La clasificación se basa en el objeto de la norma: su título, sus aspectos principales y a quién va dirigida. Se comparan palabras y frases completas. El nombre de la entidad que publica la norma no basta para asignarla a una compañía.

| Compañía | Temas que le corresponden |
| --- | --- |
| **Global Seguros** | Actividad aseguradora y pólizas; seguro educativo y educación superior; seguros obligatorios, como el SOAT, el seguro de desempleo y el seguro agropecuario; obligaciones tributarias; propiedad intelectual; asuntos laborales; inteligencia artificial y protección de datos personales. |
| **CICOL** | Normas dirigidas a sociedades vigiladas por la Superintendencia de Sociedades; SAGRILAFT; ética y transparencia empresarial; beneficiario final; colocación de crédito. |
| **GICOL** | Asuntos inmobiliarios: vivienda, arrendamiento, propiedad horizontal, licencias urbanísticas y bienes inmuebles. |

Las normas sobre temas ajenos, como aranceles y aduanas de productos agropecuarios, asuntos internos de personal de una entidad o registros sanitarios de medicamentos, quedan como **«Sin impacto identificado»**. Siguen visibles en el listado del agente para revisión manual y no se incluyen en el correo.

### Información de cada novedad

- Título de la norma y si es un proyecto para comentarios o una norma expedida.
- Compañías y sectores relacionados.
- Aspectos principales tomados del contenido de la norma.
- Fecha de publicación.
- Alcance, cambios frente a la norma anterior y entrada en vigencia, cuando la fuente los indica.
- Procesos que puede afectar.
- Enlace a la fuente oficial.
- Indicación de si el contenido se pudo leer, incluido el reconocimiento de texto de documentos escaneados.

Las novedades que ya se informaron en una ejecución anterior se marcan como ya reportadas y no se repiten en el correo. Las que tienen una fecha de publicación fuera del periodo consultado se descartan.

El correo a la Alta Gerencia presenta cada novedad con impacto en una tarjeta e incluye el enlace a la fuente. **Este correo no lleva archivos adjuntos.** El Excel de Vigilancia Normativa queda disponible como descarga dentro del agente.

### Archivos de Jurídico

| Ubicación | Contenido |
| --- | --- |
| `app/juridico_normas.py` | Consulta de fuentes, lectura de documentos, fechas, clasificación por compañía y registro de novedades ya vistas. |
| `app/juridico_ocr.ps1` | Lectura de texto en documentos escaneados. |
| `app/juridico_catalogo.py` | Catálogo editable de fuentes y palabras clave. |
| `app/juridico_agenda.py` | Programación de las ejecuciones. |
| `app/juridico_correo.py` | Formato del correo y destinatarios de Alta Gerencia. |
| `app/juridico_n8n.py` | Envío del resultado al flujo de n8n. |
| `frontend/js/vistas/juridico.js` | Vista de Jurídico. |
| `configuracion/juridico/catalogo.json` | Fuentes oficiales consultadas y palabras clave. |
| `n8n/juridico/flujo_vigilancia_normativa.json` | Flujo de n8n que envía el correo sin adjuntos. |
| `n8n/juridico/guia.md` | Pasos para importar y activar ese flujo. |
| `resultados_juridico/` | Resultados de cada ejecución, Excel de Vigilancia Normativa, destinatarios e historial de novedades. Se guardan en el equipo. |

---

## Estructura del repositorio

```
app/                         Lógica de los cuatro scrapings y API
  bonos_*.py                 Scraping Financiero
  ciber_*.py                 Scraping Ciberseguridad
  juridico_*.py              Scraping Jurídico
  juridico_ocr.ps1           Lectura de documentos escaneados de Jurídico
frontend/                    Interfaz web
  css/                       Estilos con la paleta de Global Seguros
  img/                       Logo de Global Seguros
  js/vistas/                 Pantallas de cada área
configuracion/
  ciberseguridad/            Catálogo de recursos vigilados
  juridico/                  Fuentes oficiales y palabras clave
n8n/
  financiero/                Flujo del correo de bonos
  ciberseguridad/            Flujo y guía del correo de vulnerabilidades
  juridico/                  Flujo y guía del correo de vigilancia normativa
modelos/
  financiero/                Modelo local de análisis de bonos
docs/
  cumplimiento/              Privacidad y proveedores de extracción
  arquitectura/              Diagramas
data/                        Perfiles autorizados de Mercadeo
scripts/                     Arranque local, despliegue y utilidades
tests/                       Pruebas
*_activity_scraper.py        Lectores de actividad de las redes sociales
```

Los nombres de las carpetas indican el área o el tipo de contenido que guardan.

Los resultados de las ejecuciones se guardan en el equipo, en `resultados_noticias_bonos/`, `resultados_ciberseguridad/` y `resultados_juridico/`.

## Envío de resultados con n8n

Financiero, Ciberseguridad y Jurídico entregan su resultado a un flujo propio de n8n. Cada flujo tiene su webhook y su variable de configuración, para que los correos no se crucen.

| Área | Flujo para importar | Variable en `.env` | Adjunto en el correo |
| --- | --- | --- | --- |
| Financiero | `n8n/financiero/flujo_bonos_semanales.json` | `BONOS_N8N_WEBHOOK_URL` | Excel de noticias |
| Ciberseguridad | `n8n/ciberseguridad/flujo_vulnerabilidades.json` | `CIBER_N8N_WEBHOOK_URL` | Excel de vulnerabilidades |
| Jurídico | `n8n/juridico/flujo_vigilancia_normativa.json` | `JURIDICO_N8N_WEBHOOK_URL` | Sin adjuntos |

Las guías de importación están en `n8n/ciberseguridad/guia.md` y `n8n/juridico/guia.md`. El envío sale por n8n. Cada flujo usa el HTML que prepara el agente, con las tarjetas azules del correo.

## Requisitos

- Python 3.12 o superior
- Google Chrome
- PostgreSQL 18 local o Neon (`DATABASE_URL`), para Mercadeo
- Ollama local (`qwen3:4b-instruct`, `nomic-embed-text` y `bonos-viales`) o una API compatible (`LLM_*`)

## Instalación y arranque

Para instalarlo en otro computador, sigue **[INSTALAR.md](INSTALAR.md)** o ejecuta `INSTALAR.bat`.

```powershell
copy .env.example .env
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.api
```

También se puede iniciar con doble clic en `ENCENDER_MOTOR.bat`.

Abrir http://127.0.0.1:8000 y elegir el scraping.

Guía adicional para trabajar junto con la aplicación publicada: [README-ejecucion-local.md](README-ejecucion-local.md).

## Variables de entorno

El detalle está en `.env.example`. El archivo `.env` no se sube al repositorio.

| Variable | Uso |
| --- | --- |
| `DATABASE_URL` | Base de datos Postgres o Neon de Mercadeo |
| `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Postgres local |
| `DEMO_CLAVE` | Clave de entrada de Mercadeo, si se configura |
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | Modelo en la nube |
| `OLLAMA_*`, `EMBED_MODEL` | Modelo local |
| `FIRECRAWL_API_KEY`, `SITIO_DOMINIO` | Lectura del sitio de producto para Conocimiento |
| `SMTP_*` | Envío de correo por SMTP |
| `BONOS_N8N_WEBHOOK_URL` | Webhook del flujo de Financiero |
| `CIBER_N8N_WEBHOOK_URL`, `CIBER_CORREO_VIA` | Webhook y vía de envío de Ciberseguridad |
| `TEAMS_CIBER_CHAT_ID`, `TEAMS_CIBER_LINK` | Grupo de Teams para los avisos de Ciberseguridad |
| `JURIDICO_N8N_WEBHOOK_URL`, `JURIDICO_CORREO_VIA` | Webhook y vía de envío de Jurídico |

## Cumplimiento en la lectura de perfiles

| Vía | Uso | Dónde queda el contenido |
| --- | --- | --- |
| **Selenium + Chrome** | Lectura de perfiles con la sesión de quien opera | En el equipo de Global Seguros |
| **Firecrawl Cloud** | Lectura del sitio de producto | En la infraestructura de Firecrawl |

- Que una información sea pública en internet no basta: se requiere autorización o una base legal.
- Los hechos de perfiles se aprueban mediante revisión humana.
- Más información: [docs/cumplimiento/guia.md](docs/cumplimiento/guia.md), [docs/cumplimiento/proveedores-extraccion.pdf](docs/cumplimiento/proveedores-extraccion.pdf), [docs/cumplimiento/fuentes-oficiales.pdf](docs/cumplimiento/fuentes-oficiales.pdf) y [docs/cumplimiento/enlaces.md](docs/cumplimiento/enlaces.md).

## Pruebas

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
```

## Seguridad

- No subir `.env`, cookies ni carpetas `chrome_*_profile`.
- No publicar listados de personas ni destinatarios de correo.
- La lectura de perfiles que requiere iniciar sesión se hace en el equipo local, en http://127.0.0.1:8000.
