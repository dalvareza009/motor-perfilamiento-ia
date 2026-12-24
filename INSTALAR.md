# Agente de Web Scraping · Global Seguros — instalación en otro computador

Instructivo para instalar y usar el **Agente de Web Scraping · Global Seguros** en otro computador con Windows. Incluye los cuatro scrapings: **Mercadeo**, **Financiero**, **Ciberseguridad** y **Jurídico**.

| | |
| --- | --- |
| Repositorio en GitHub | https://github.com/dalvareza009/motor-perfilamiento-ia |
| Rama principal | https://github.com/dalvareza009/motor-perfilamiento-ia/tree/main |
| Aplicación publicada | https://motor-perfilamiento-ia.vercel.app |
| Dirección en el computador | http://127.0.0.1:8000 |
| Paquete de instalación | `agente_web_scraping_global_seguros_equipo.zip` |

El paquete incluye todo lo que el agente usa en este momento para funcionar con sus cuatro scrapings:

- El código de Mercadeo, Financiero, Ciberseguridad y Jurídico, con las funcionalidades actuales.
- La interfaz web.
- El archivo `.env` con la configuración actual: base de datos local, clave de Firecrawl y las URL de los webhooks de n8n de Financiero, Ciberseguridad y Jurídico.
- La base de datos actual de Mercadeo, exportada el día en que se preparó el paquete, en `datos_iniciales/base_datos.sql`.
- La lista actual de perfiles autorizados, `data/perfiles_autorizados.json`, y las imágenes guardadas de las publicaciones, en `data/media_publicaciones/`.
- Los catálogos de Ciberseguridad y Jurídico.
- El catálogo de bonos, los destinatarios configurados, las agendas y los resultados de las ejecuciones de Financiero, Ciberseguridad y Jurídico.
- Las páginas del scraping de Ciberseguridad, incluida CVE.org, en `resultados_ciberseguridad/fuentes.json`.
- Los grupos de destinatarios de Ciberseguridad, en `resultados_ciberseguridad/destinatarios_grupos.json`.
- El historial de Jurídico, `resultados_juridico/historial_vistos.json`, para que las novedades ya reportadas no vuelvan a enviarse como nuevas.
- El Excel acumulativo de Ciberseguridad y el Excel de Vigilancia Normativa.
- Los archivos de cookies de las redes sociales.
- Los flujos de n8n y la definición del modelo local de análisis de bonos.

Las carpetas de sesión de Chrome, `chrome_*_profile`, no viajan en el paquete. En el computador nuevo se inicia sesión en cada red social desde la ventana de Chrome que abre el agente, igual que en la instalación anterior. El entorno `.venv` se crea durante la instalación en el computador nuevo.

---

## 1. Qué contiene el paquete

| Elemento | Para qué sirve |
| --- | --- |
| `INSTALAR.md` | Este instructivo. |
| `INSTALAR.bat` | Prepara el computador: crea el entorno de Python e instala las dependencias. |
| `ENCENDER_MOTOR.bat` | Inicia el agente y abre la página en el navegador. |
| `README.md` | Explicación del agente y de la estructura de cada área. |
| `README-ejecucion-local.md` | Uso local conectado con la aplicación publicada y la base de Neon. |
| `app/` | Lógica de los cuatro scrapings. |
| `frontend/` | Interfaz web. |
| `configuracion/` | Catálogos de Ciberseguridad y Jurídico. |
| `n8n/` | Flujos y guías para enviar los correos desde n8n. |
| `modelos/financiero/` | Definición del modelo local de análisis de noticias de bonos. |
| `datos_iniciales/base_datos.sql` | Copia actual de la base de datos de Mercadeo: clientes, perfiles, hechos, conocimiento y publicaciones. |
| `data/perfiles_autorizados.json` | Lista actual de perfiles autorizados para Mercadeo. |
| `data/perfiles_autorizados.ejemplo.json` | Formato de la lista de perfiles autorizados. |
| `data/media_publicaciones/` | Imágenes guardadas de las publicaciones. |
| `.env` | Configuración actual del agente, incluidos los webhooks de n8n. |
| `.env.example` | Plantilla de configuración. |
| `resultados_noticias_bonos/` | Catálogo de bonos, destinatarios, agenda y resultados de Financiero. |
| `resultados_ciberseguridad/` | Páginas del scraping, grupos de destinatarios, agenda, último resultado y Excel acumulativo de Ciberseguridad. |
| `resultados_juridico/` | Destinatarios de Alta Gerencia, historial de novedades, último resultado y Excel de Jurídico. |
| `*_cookies.json` | Cookies guardadas de LinkedIn, Facebook, Instagram, X y Substack. |

---

## 2. Instalar los programas necesarios

Instala estos programas en el computador nuevo:

| Programa | Enlace | Cuándo se necesita |
| --- | --- | --- |
| Python 3.12 o superior | https://www.python.org/downloads/ | Siempre. Durante la instalación, marca **Add python.exe to PATH**. |
| Google Chrome | https://www.google.com/chrome/ | Siempre. Se usa para leer perfiles y noticias. Usa Chrome, no Edge. |
| PostgreSQL 18 | https://www.postgresql.org/download/windows/ | Si la base de datos de Mercadeo va a estar en este computador. La base incluida se exportó con PostgreSQL 18. Durante la instalación se define la contraseña del usuario `postgres`: usa la misma que aparece en `DB_PASSWORD` del archivo `.env` incluido. |
| Ollama | https://ollama.com/download | Para usar los modelos locales del asistente y del análisis de noticias de bonos. |
| Microsoft Outlook de escritorio | Incluido con Microsoft 365 | Solo como respaldo, si n8n no responde. |
| Git | https://git-scm.com/download/windows | Solo si vas a descargar el proyecto desde GitHub en lugar de usar el zip. |

Comprueba que Python quedó instalado. Abre PowerShell y ejecuta:

```powershell
python --version
```

Debe mostrar una versión 3.12 o superior.

Si instalaste Ollama, descarga los modelos:

```powershell
ollama pull qwen3:4b-instruct
ollama pull nomic-embed-text
```

---

## 3. Obtener el proyecto

### Opción A: usar el archivo zip

1. Copia `agente_web_scraping_global_seguros_equipo.zip` al computador nuevo.
2. Haz clic derecho sobre el archivo y elige **Extraer todo**.
3. Guarda la carpeta en una ubicación estable, por ejemplo:

   `C:\Users\TU_USUARIO\Documents\agente_web_scraping`

4. Abre la carpeta extraída. Dentro deben verse `INSTALAR.md`, `INSTALAR.bat`, `ENCENDER_MOTOR.bat`, `app` y `frontend`.

No dejes el proyecto en la carpeta Descargas ni lo ejecutes desde dentro del zip.

### Opción B: descargar desde GitHub

Repositorio: https://github.com/dalvareza009/motor-perfilamiento-ia

Con Git:

```powershell
git clone https://github.com/dalvareza009/motor-perfilamiento-ia.git
cd motor-perfilamiento-ia
```

También puedes abrir el repositorio, entrar en **Code** y elegir **Download ZIP**.

Para instalar el agente tal como funciona ahora, usa el paquete zip de la opción A.

La copia descargada desde GitHub no incluye la configuración privada ni los datos de trabajo, porque esos archivos no se publican en el repositorio: `.env`, `datos_iniciales/base_datos.sql`, `data/perfiles_autorizados.json`, `data/media_publicaciones/`, las cookies y las carpetas `resultados_noticias_bonos/`, `resultados_ciberseguridad/` y `resultados_juridico/`. Si descargas desde GitHub, copia esos archivos desde el paquete zip a las mismas carpetas.

---

## 4. Revisar el archivo `.env`

El paquete ya trae el archivo `.env` con la configuración que usa el agente en este computador. Al extraer el zip, ese archivo queda en la carpeta del proyecto. No hace falta crearlo de nuevo.

Abre `.env` con el Bloc de notas y comprueba que tenga la configuración de la base de datos y las URL de los tres webhooks.

Si el archivo `.env` no aparece, abre PowerShell dentro de la carpeta del proyecto y ejecuta:

```powershell
copy .env.example .env
```

### Opción recomendada en este proyecto: base de datos local

La configuración de la base de datos local tiene esta forma:

```env
DB_HOST=localhost
DB_PORT=5432
DB_NAME=base_datos
DB_USER=postgres
DB_PASSWORD=
K_MIN=0
SITIO_DOMINIO=globalseguroscolombia.com
FIRECRAWL_API_KEY=

DEMO_CLAVE=jefe-prueba-2026
SESION_SECRETA=jefe-prueba-2026

OLLAMA_URL=http://localhost:11434/api/chat
OLLAMA_MODEL=qwen3:4b-instruct
OLLAMA_EMBED_URL=http://localhost:11434/api/embed
EMBED_MODEL=nomic-embed-text
BONOS_OLLAMA_MODEL=bonos-viales

# Correo por SMTP, si se usa esta vía
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=
SMTP_TLS=1

# Flujos de n8n, uno por área
BONOS_N8N_WEBHOOK_URL=
BONOS_CORREO_VIA=n8n
CIBER_N8N_WEBHOOK_URL=
CIBER_CORREO_VIA=n8n
JURIDICO_N8N_WEBHOOK_URL=
JURIDICO_CORREO_VIA=n8n

TEAMS_CIBER_CHAT_ID=
TEAMS_CIBER_LINK=
```

Completa estos valores:

| Variable | Qué escribir |
| --- | --- |
| `DB_PASSWORD` | La contraseña del usuario `postgres`. Al instalar PostgreSQL en el computador nuevo, usa la misma contraseña que tiene `DB_PASSWORD` en el `.env` incluido. Si PostgreSQL ya estaba instalado con otra contraseña, escribe esa contraseña en `DB_PASSWORD`. |
| `FIRECRAWL_API_KEY` | La clave de Firecrawl, necesaria para cargar información del sitio de producto en Conocimiento. |
| `BONOS_N8N_WEBHOOK_URL` | La URL de producción del webhook del flujo de Financiero. |
| `CIBER_N8N_WEBHOOK_URL` | La URL de producción del webhook del flujo de Ciberseguridad. |
| `JURIDICO_N8N_WEBHOOK_URL` | La URL de producción del webhook del flujo de Jurídico. |
| `TEAMS_CIBER_CHAT_ID` | El identificador del grupo de Teams de Ciberseguridad, si se usan esos avisos. |

El archivo `.env` incluido ya contiene las claves y las URL de los webhooks. Consérvalo solo dentro de la carpeta del agente y no lo subas a GitHub.

Cada área usa su propio webhook. No copies la URL de un flujo en la variable de otro.

No agregues `SCRAPE_HEADLESS=1`. Chrome debe abrirse en pantalla para iniciar sesión en las redes sociales.

### Opción alternativa: usar la base de Neon compartida con la aplicación publicada

Si quieres usar la misma base de datos que https://motor-perfilamiento-ia.vercel.app, reemplaza las líneas `DB_*` por:

```env
DATABASE_URL=
LLM_BASE_URL=https://ai-gateway.vercel.sh/v1
LLM_MODEL=openai/gpt-4o-mini
LLM_API_KEY=
```

`DATABASE_URL` se obtiene en Neon, usando **DATABASE_URL_UNPOOLED**. `LLM_API_KEY` se obtiene en Vercel, en **Settings → Environment Variables**. Con esta opción no hace falta instalar PostgreSQL en el computador.

Los detalles de esta modalidad están en [README-ejecucion-local.md](README-ejecucion-local.md).

---

## 5. Preparar el computador

Haz doble clic en `INSTALAR.bat`.

También puedes ejecutar en PowerShell, dentro de la carpeta del proyecto:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\preparar-equipo.ps1
```

El proceso:

1. Comprueba que Python y Google Chrome estén instalados.
2. Crea la carpeta `.venv` con el entorno de Python.
3. Instala las dependencias de `requirements.txt`.
4. Crea `.env` a partir de `.env.example` si todavía no existe.
5. Crea `data/perfiles_autorizados.json` a partir del archivo de ejemplo si no existe.
6. Si usas la base local, crea la base `base_datos` y carga `datos_iniciales/base_datos.sql`, que contiene los datos actuales de Mercadeo.
7. Si Ollama está instalado, descarga `qwen3:4b-instruct` y `nomic-embed-text`.

Si el proceso indica que falta `DB_PASSWORD`, completa ese valor en `.env` y vuelve a ejecutar `INSTALAR.bat`.

### Crear el modelo de análisis de bonos

El Scraping Financiero usa el modelo local `bonos-viales`. Con Ollama instalado, ejecuta dentro de la carpeta del proyecto:

```powershell
ollama create bonos-viales -f modelos\financiero\bonos_viales.Modelfile
ollama list
```

En la lista debe aparecer `bonos-viales`.

---

## 6. Iniciar el agente

Haz doble clic en `ENCENDER_MOTOR.bat`.

También puedes usar:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\iniciar.ps1
```

Deja abierta la ventana negra mientras uses el agente. Si la cierras, el agente se detiene.

Abre Google Chrome en:

http://127.0.0.1:8000

---

## 7. Entrar al agente

La pantalla inicial muestra el logo de Global Seguros, el nombre **Agente-Web Scraping** y la indicación **«Elige a qué scraping quieres entrar»**.

1. Elige una de las cuatro opciones:
   - **Scraping Mercadeo**
   - **Scraping Financiero**
   - **Scraping Ciberseguridad**
   - **Scraping Jurídico**
2. En **Mercadeo**, elige el rol: **Analista**, **Asesor** o **Administrador**.
3. Si la pantalla pide clave, escribe el valor de `DEMO_CLAVE` del archivo `.env`. Con la configuración incluida, `DEMO_CLAVE` no está definida y la pantalla entra sin pedir clave.
4. Pulsa el botón de ingreso.

Financiero, Ciberseguridad y Jurídico entran directamente a su vista.

---

## 8. Cómo usar cada scraping

### 8.1 Scraping Mercadeo

Sirve para el perfilamiento comercial: segmentos, clientes, asistente, borradores, conocimiento y perfiles públicos.

| Rol | Qué puede hacer |
| --- | --- |
| Analista | Consultar cifras agregadas, resúmenes y plantillas. |
| Asesor | Además, consultar fichas y preparar borradores. |
| Administrador | Además, administrar conocimiento, perfiles, duplicados y auditoría. |

Para leer un perfil público:

1. Entra como **Administrador**.
2. Abre **Perfiles públicos**.
3. Pega la dirección de un perfil autorizado de LinkedIn, Facebook, Instagram, X, Substack o Reddit.
4. Inicia la extracción.
5. En la ventana de Chrome que se abre, inicia sesión en esa red social.
6. Cuando la página haya cargado, vuelve al agente y confirma.
7. Revisa los hechos encontrados. Los hechos aprobados pueden usarse en los borradores.

Las sesiones de las redes sociales se crean en el computador nuevo. No se copian desde otro equipo.

La lectura de perfiles se hace desde http://127.0.0.1:8000. El botón de extracción de la aplicación publicada no abre Chrome en este computador.

### 8.2 Scraping Financiero

Sigue las noticias relacionadas con los bonos de la cartera. La categoría inicial es **Bonos viales**.

1. Entra en **Scraping Financiero**.
2. Revisa el catálogo de bonos. Puedes agregar categorías, bonos y palabras clave.
3. En la sección de destinatarios, agrega los correos que recibirán el resultado y déjalos activos.
4. Elige el periodo que quieres consultar.
5. Ejecuta la consulta.
6. Revisa el resumen por bono y descarga el Excel si lo necesitas.

Al terminar, el resultado se envía al flujo de n8n de Financiero, que manda el correo con el resumen y el Excel adjunto.

También puedes programar la ejecución desde la agenda de la vista.

### 8.3 Scraping Ciberseguridad

Consulta las vulnerabilidades publicadas y las relaciona con los recursos tecnológicos vigilados. Las páginas consultadas se ven siempre en **Páginas del scraping**.

Las fuentes que se consultan en cada ejecución son:

- **NVD:** vulnerabilidades CVE del periodo.
- **CVE.org:** registro oficial de CVE recién publicados. El agente toma las publicaciones nuevas del periodo y lee la ficha de cada una.
- **CISA KEV:** vulnerabilidades con explotación confirmada.
- **Boletines de CISA:** avisos que mencionan los recursos vigilados.
- Cualquier página que se añada con un enlace de consulta.

Las páginas de fabricante y ColCERT aparecen en la misma lista como **Referencia** del catálogo. Se pueden editar, apagar o eliminar igual que las demás.

1. Entra en **Scraping Ciberseguridad**.
2. Revisa **Páginas del scraping**. La tabla muestra si la página está activa, su nombre, qué trae, el enlace y si se consulta o queda como referencia. Puedes editarla, apagarla, eliminarla o añadir otra con nombre, página, qué trae y enlace de consulta. El cambio queda guardado para las ejecuciones siguientes.
3. Revisa el catálogo de categorías y recursos: lenguajes, sistemas operativos, servidores, bases de datos, nube y aplicaciones.
4. En **Correo de la ejecución**, los grupos aparecen uno frente a otro. Pulsa **Ver destinatarios** para abrir la lista de un grupo. Puedes marcar una persona o el grupo completo, añadir una persona, editar su nombre y su correo, o quitarla. También puedes crear un grupo, renombrarlo o quitarlo. Los cambios se aplican al pulsar **Guardar destinatarios**. El paquete trae los grupos Infraestructura, Base de datos, Arquitectura, Soporte de aplicaciones, Desarrollo, Seguridad y Destinatarios anteriores.
5. Elige el periodo.
6. Ejecuta la consulta.
7. Revisa las vulnerabilidades encontradas y su nivel de peligro.
8. Descarga el Excel acumulativo `Gestion_Vulnerabilidades_Boletines_Externos.xlsx` si lo necesitas.

El flujo de n8n de Ciberseguridad envía el correo con las tarjetas azules y el Excel, y puede publicar un aviso en el grupo de Teams. El envío sale por n8n. Outlook de escritorio queda solo como respaldo si n8n no responde.

La ejecución puede ser manual o programada desde la agenda. La agenda incluida viene apagada.

### 8.4 Scraping Jurídico

Consulta normas y proyectos publicados por entidades oficiales y determina cuáles se relacionan con Global Seguros, CICOL y GICOL.

1. Entra en **Scraping Jurídico**.
2. Revisa las fuentes oficiales. Puedes agregar, editar, activar o desactivar fuentes.
3. En **Correo a Alta Gerencia**, agrega los destinatarios y déjalos activos. Guarda la lista.
4. Elige la franja de fechas que quieres consultar.
5. Ejecuta la vigilancia normativa.
6. Revisa la tabla **Todas las novedades encontradas**. Incluye la fecha de publicación, si la novedad es nueva o ya se había reportado, si se leyó su contenido y sus aspectos principales.
7. Las novedades sin relación con las compañías aparecen como **Sin impacto identificado** y quedan disponibles para revisión manual.

El correo a la Alta Gerencia incluye únicamente las novedades nuevas con impacto identificado. **Este correo no lleva archivos adjuntos.** El Excel de Vigilancia Normativa se descarga desde el agente.

La ejecución puede ser manual o programada desde la agenda.

---

## 9. Configurar los flujos de n8n para los correos

Los flujos están en la carpeta `n8n`, separados por área:

| Área | Archivo para importar | Guía | Variable en `.env` | Dirección del webhook |
| --- | --- | --- | --- | --- |
| Financiero | `n8n/financiero/flujo_bonos_semanales.json` | Incluida en las notas del flujo | `BONOS_N8N_WEBHOOK_URL` | `bonos-semanales` |
| Ciberseguridad | `n8n/ciberseguridad/flujo_vulnerabilidades.json` | `n8n/ciberseguridad/guia.md` | `CIBER_N8N_WEBHOOK_URL` | `ciber-vulnerabilidades` |
| Jurídico | `n8n/juridico/flujo_vigilancia_normativa.json` | `n8n/juridico/guia.md` | `JURIDICO_N8N_WEBHOOK_URL` | `juridico-vigilancia-normativa` |

Si los flujos ya existen en n8n, usa las URL de producción de esos flujos en el `.env` del computador nuevo.

Si necesitas crearlos:

1. Entra en n8n.
2. Abre **Workflows** y elige **Import from File**.
3. Selecciona el archivo JSON del área.
4. En el nodo **Enviar correo**, asigna la credencial de correo de la cuenta que enviará los mensajes.
5. Activa el flujo con el interruptor **Active**.
6. Copia la **Production URL** del webhook.
7. Pega esa URL en la variable correspondiente del archivo `.env`.
8. Reinicia el agente para que lea la nueva configuración.

El correo de Jurídico se envía sin adjuntos. Los correos de Financiero y Ciberseguridad incluyen su Excel.

Los tres flujos incluidos en este paquete usan el HTML que prepara el agente, en el campo `html_correo`. En el nodo **Condensar información** esa línea es `html: d.html_correo || ...`. Así el correo conserva las tarjetas azules. Si en n8n ya existe un flujo publicado de una versión anterior, vuelve a importar el JSON de este paquete o comprueba que ese nodo use `html_correo`.

El envío de Financiero, Ciberseguridad y Jurídico está configurado por n8n (`BONOS_CORREO_VIA=n8n`, `CIBER_CORREO_VIA=n8n` y `JURIDICO_CORREO_VIA=n8n`). En el nodo **Enviar correo**, usa la credencial de Outlook que ya está ligada en n8n para esos flujos. Outlook de escritorio solo entra si n8n no responde.

Si falta un destinatario activo en la vista del área, el correo no tiene a quién enviarse. Configura los destinatarios antes de ejecutar.

---

## 10. Dónde quedan los resultados

Los resultados se guardan dentro de la carpeta del proyecto, en el computador donde se ejecuta el agente:

| Área | Carpeta |
| --- | --- |
| Financiero | `resultados_noticias_bonos/` |
| Ciberseguridad | `resultados_ciberseguridad/` |
| Jurídico | `resultados_juridico/` |

Estas carpetas se crean al ejecutar cada scraping.

---

## 11. Comprobar que la instalación quedó bien

- [ ] Python muestra la versión 3.12 o superior.
- [ ] Google Chrome está instalado.
- [ ] `INSTALAR.bat` terminó sin errores.
- [ ] El archivo `.env` incluido está en la carpeta del proyecto y tiene la configuración de la base de datos.
- [ ] `data/perfiles_autorizados.json` está en la carpeta `data`.
- [ ] En Mercadeo, **Perfiles públicos** muestra las personas autorizadas.
- [ ] `ENCENDER_MOTOR.bat` abre el agente.
- [ ] http://127.0.0.1:8000 muestra las cuatro opciones de scraping.
- [ ] Se puede entrar a Mercadeo, Financiero, Ciberseguridad y Jurídico.
- [ ] Ollama muestra `qwen3:4b-instruct`, `nomic-embed-text` y `bonos-viales`, si se usan modelos locales.
- [ ] Las URL de los webhooks de n8n están en `.env`, si se envían correos por n8n.
- [ ] Financiero, Ciberseguridad y Jurídico muestran los destinatarios incluidos en el paquete.
- [ ] Ciberseguridad muestra **Páginas del scraping**, con CVE.org en la lista.
- [ ] Ciberseguridad muestra los grupos de destinatarios incluidos en el paquete.
- [ ] Jurídico conserva el historial de novedades ya revisadas.

---

## 12. Si algo falla

| Problema | Qué revisar |
| --- | --- |
| `python` no se reconoce | Reinstala Python y marca **Add python.exe to PATH**. Cierra y vuelve a abrir PowerShell. |
| Error al conectar con la base de datos | Comprueba que el servicio de PostgreSQL esté iniciado y que `DB_PASSWORD` coincida con la contraseña de PostgreSQL. |
| Falta `datos_iniciales/base_datos.sql` | Copia ese archivo desde el paquete zip, o usa `DATABASE_URL` de Neon. |
| El puerto 8000 está ocupado | `ENCENDER_MOTOR.bat` libera el puerto antes de iniciar. Cierra otras ventanas del agente y vuelve a ejecutarlo. |
| Una red social pide iniciar sesión | Inicia sesión en la ventana de Google Chrome que abrió el agente. |
| No se generan borradores ni recomendaciones | Instala Ollama con `qwen3:4b-instruct`, o configura `LLM_API_KEY`. |
| El análisis de bonos no usa su modelo | Ejecuta `ollama create bonos-viales -f modelos\financiero\bonos_viales.Modelfile`. |
| No llega el correo | Revisa los destinatarios activos, la URL del webhook del área y que el flujo de n8n esté activo. |
| El correo llega con el diseño anterior | En n8n, el nodo Condensar información debe usar `html_correo`. Vuelve a importar el JSON de este paquete. |
| CVE.org no aparece en Ciberseguridad | Comprueba que exista `resultados_ciberseguridad/fuentes.json` y que la página esté activa en **Páginas del scraping**. |
| No carga información del sitio de producto | Falta `FIRECRAWL_API_KEY`. |
| Un documento escaneado de Jurídico no muestra texto | Comprueba que Windows tenga instalado el reconocimiento de texto en español. |

---

## 13. Configuración y datos que vienen incluidos

El paquete conserva la configuración y los datos con los que trabaja el agente actualmente:

| Archivo o carpeta | Qué conserva |
| --- | --- |
| `.env` | Conexión a la base local, clave de Firecrawl, dominio del sitio y URL de los webhooks de Financiero, Ciberseguridad y Jurídico. |
| `datos_iniciales/base_datos.sql` | Base de datos actual de Mercadeo, exportada el 24 de diciembre de 2026. |
| `data/perfiles_autorizados.json` | Personas autorizadas que aparecen en Perfiles públicos. |
| `data/media_publicaciones/` | Imágenes de las publicaciones guardadas. |
| `resultados_noticias_bonos/catalogo_bonos.json` | Catálogo de bonos y palabras clave de Financiero. |
| `resultados_noticias_bonos/destinatarios.json` | Destinatarios del correo de Financiero. |
| `resultados_ciberseguridad/destinatarios_grupos.json` | Grupos y destinatarios del correo de Ciberseguridad. |
| `resultados_ciberseguridad/fuentes.json` | Páginas del scraping de Ciberseguridad, incluida CVE.org. |
| `resultados_noticias_bonos/agenda.json` | Programación de Financiero. Está activa para el miércoles a las 11:14, con envío de correo. |
| `resultados_ciberseguridad/agenda_ciber.json` | Programación de Ciberseguridad. |
| `resultados_ciberseguridad/Gestion_Vulnerabilidades_Boletines_Externos.xlsx` | Excel acumulativo de vulnerabilidades. |
| `resultados_juridico/destinatarios.json` | Destinatarios del correo de Jurídico a la Alta Gerencia. |
| `resultados_juridico/historial_vistos.json` | Novedades de Jurídico ya revisadas, para distinguir las nuevas de las ya reportadas. |
| `resultados_juridico/Vigilancia_Normativa.xlsx` | Excel de Vigilancia Normativa. |
| Carpetas de ejecuciones dentro de las tres carpetas de resultados | Resúmenes y archivos generados en las ejecuciones anteriores. |

La agenda de Financiero seguirá programada en el computador nuevo mientras el agente esté encendido. Si el agente también permanece encendido en el computador anterior con la misma agenda, cada computador puede enviar el correo programado. Deja encendido únicamente el computador que deba hacer ese envío.

### Sesiones de las redes sociales

Las carpetas `chrome_linkedin_profile`, `chrome_facebook_profile`, `chrome_instagram_profile`, `chrome_x_profile`, `chrome_substack_profile` y `chrome_noticias_profile` se quedan en el computador de origen. Las sesiones de Chrome están ligadas a ese computador.

En el computador nuevo, la primera vez que uses una red social:

1. Inicia la extracción desde el agente en http://127.0.0.1:8000.
2. En la ventana de Google Chrome que se abre, inicia sesión en esa red social.
3. Cuando la página haya cargado, confirma en el agente.

El agente crea entonces la carpeta de sesión de esa red en el computador nuevo y la reutiliza en las siguientes consultas.

El paquete contiene la configuración privada del agente. Úsalo para la instalación en el otro computador y no lo subas a GitHub.

Repositorio del proyecto: https://github.com/dalvareza009/motor-perfilamiento-ia
