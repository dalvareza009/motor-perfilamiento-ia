# Flujo n8n — Scraping Ciberseguridad (APARTE del de Bonos)

> Este flujo es **independiente** del «Monitor semanal de bonos viales».
> No reutilices su webhook, su Code ni su credencial si no quieres mezclar
> corridas. Bonos usa `BONOS_N8N_WEBHOOK_URL` y el path `bonos-semanales`;
> Ciberseguridad debe usar su **propio** webhook y su propia variable.

Archivo importable listo: `n8n/ciberseguridad/flujo_vulnerabilidades.json`

---

## 0. Antes de empezar (estado actual)

- El motor de Ciberseguridad entrega el resultado a este flujo al terminar
  cada ejecución. n8n envía el correo con el Excel
  `Gestion_Vulnerabilidades_Boletines_Externos.xlsx` adjunto.
- El HTML del correo es el que prepara el agente (`html_correo`), con las
  tarjetas azules. El nodo **Condensar información** usa
  `html: d.html_correo || ...`.
- **Programación flexible (sin horario por defecto):** en el visual de
  Ciberseguridad se puede activar diario (una/varias horas), semanal
  (día(s) + hora) o cada X horas (intervalo). Viene apagada: si no la
  configuras, la ejecución solo sale a mano con «Ejecutar ahora».
- La variable del webhook es `CIBER_N8N_WEBHOOK_URL`, separada de
  `BONOS_N8N_WEBHOOK_URL`. **No** copies la URL de Bonos en la de Ciberseguridad.
- `CIBER_CORREO_VIA=n8n`. Outlook de escritorio queda solo como respaldo
  si n8n no responde.

## 1. Crear el flujo (importando el JSON)

1. En n8n: **Workflows → Import from File** (o Ctrl+O → Import).
2. Elige `flujo_vulnerabilidades.json`.
3. Se crea el flujo **«Ciberseguridad · Vulnerabilidades (NVD/KEV)»** con:

```
Webhook ciber ─┐
               ├→ Condensar información ─┬→ ¿Correo desde n8n? → ¿Hay destino? → ¿Hay Excel?
Correr prueba ─┘                         │        ├─ sí → Enviar correo (con Excel)
desde n8n                                │        └─ no → Enviar correo (sin Excel)
                                         └→ Preparar Teams → Avisar en Teams (opcional)
```

### Correrlo DESDE n8n (prueba sin el motor)

El **webhook solo no corre** con «Execute workflow»: queda esperando un
POST (es un disparador, no un botón). Para probar desde n8n usa el nodo
**«Correr prueba desde n8n»**:

1. Abre **Datos de prueba** y cambia `destino` por un correo real tuyo.
2. Ejecuta el flujo desde ese nodo manual: recorre todo y el correo de
   prueba llega **sin adjunto** (rama «sin Excel», no se cae).
3. Sin destino válido, el correo se omite sin tumbar la ejecución
   («Sin destino (correo omitido)») y Teams sigue su curso.

Si prefieres crearlo a mano, los nodos son esos tres, en ese orden.

## 2. Nodo 1 · «Webhook ciber» (entrada)

| Campo | Valor |
|---|---|
| HTTP Method | `POST` |
| Path | `ciber-vulnerabilidades` |
| Respond | Immediately / `onReceived` |
| Response code | `200` |

- Al activar el flujo (toggle **Active**), usa la **Production URL**, no la de prueba.
- Será algo como: `https://<tu-instancia>/webhook/ciber-vulnerabilidades`
- Este path **no** es `bonos-semanales`. Si ves ese, estás en el flujo equivocado.

### Payload que recibe (ejemplo)

```json
{
  "evento": "monitor_ciber_vulnerabilidades",
  "inicio": "2026-12-20",
  "fin": "2026-12-21",
  "destino": "correo1@empresa.com; correo2@empresa.com",
  "asunto_sugerido": "Ciberseguridad · 2026-12-20 a 2026-12-21 · EN PELIGRO posible · 2 nueva(s)",
  "hay_peligro": true,
  "en_peligro": 2,
  "nuevos": 5,
  "resumen_ejecutivo": "EN PELIGRO POSIBLE: 2 vulnerabilidad(es) crítica(s) o con explotación activa (KEV)…",
  "fuente_analisis": "NVD + CISA KEV + boletines CISA",
  "por_recurso": [
    {"nombre": "PHP", "categoria": "Lenguajes de programación", "nivel": "EN PELIGRO",
     "nuevos": 2, "criticas": 1, "kev": 1, "detalle": "Confirmar versión y parchear."},
    {"nombre": "Linux", "categoria": "Sistemas operativos", "nivel": "SIN NOVEDAD",
     "nuevos": 0, "criticas": 0, "kev": 0, "detalle": "Sin CVE nuevos en la ventana."}
  ],
  "metricas": {"boletines": 0, "agregados_excel": 5},
  "excel_nombre": "Gestion_Vulnerabilidades_Boletines_Externos.xlsx",
  "excel_base64": "<base64 del Excel acumulativo>"
}
```

Notas:
- `destino`: destinatarios activos guardados en el visual (la misma lista
  persistente; si está vacía, no hay a quién enviar).
- `nivel` por recurso: `EN PELIGRO` (CVE crítica o en CISA KEV),
  `REVISAR` o `SIN NOVEDAD`. «EN PELIGRO» = confirmar la **versión
  instalada** ese mismo día; no es afectación confirmada.
- `excel_base64`: el Excel acumulativo completo (Registro + KPI), no solo
  lo de esta corrida.

## 3. Nodo 2 · «Condensar información» (Code)

Ya viene en el JSON importado. Hace tres cosas:

1. Desenvuelve el payload (`$json.body ?? $json`, porque n8n lo envuelve).
2. Arma `texto` (plano) y `html` y el `asunto`:
   usa `asunto_sugerido` si viene; si no, lo construye con
   `EN PELIGRO posible` / `hay novedades` / `sin novedades`.
   El HTML del correo debe ser el que prepara el agente:
   `html: d.html_correo || html`. Así el mensaje conserva las tarjetas
   azules. Si el nodo reconstruye una tabla, el correo llega con el diseño anterior.
3. Convierte `excel_base64` en el binario `excel` para adjuntarlo.

Si lo creas a mano: nodo **Code (Run Once for All Items)**, pega el
`jsCode` del JSON, y asegúrate de que la salida tenga
`{ json: { destino, asunto, texto, html }, binary: { excel } }`.

## 4. Nodo 3 · «Enviar correo»

| Campo | Valor |
|---|---|
| To | `={{ $json.destino }}` |
| Subject | `={{ $json.asunto }}` |
| Format | HTML (con `={{ $json.html }}` y texto `={{ $json.texto }}`) |
| Adjunto | binario `excel` (Attachments → `excel`) |
| Attribution | desactivada |

**Credencial (una sola vez):**
- Recomendado: nodo/credencial **Microsoft Outlook (OAuth2)** de la cuenta
  que enviará las alertas, **o**
- **SMTP** `smtp.office365.com:587` STARTTLS, solo si TI habilitó SMTP AUTH.
- Si quieres aislamiento total, crea una credencial llamada
  `Correo Ciberseguridad` y no uses la de Bonos.

## 5. (Opcional) Rama de urgencia

Si quieres un segundo correo o aviso solo cuando haya peligro:

1. Después de «Condensar información» agrega un nodo **IF**:
   condición `{{ $json.hay_peligro }}` = `true` (en el Code ya sale ese campo… si
   usas el JSON importado, expón `hay_peligro` en la salida del Code).
2. Rama TRUE → otro «Enviar correo» con asunto prefijo `🚨 URGENTE ·`
   hacia el grupo de guardia.
3. Rama FALSE → nada (o el correo normal).

## 6. Conexión motor → este flujo (YA integrada)

El motor ya dispara este flujo al terminar **cada** corrida de Ciber
(manual o programada), desde `app/ciber_n8n.py`:

1. Activa el flujo y copia su **Production URL**.
2. En el `.env` del motor (sin tocar la de Bonos):

```env
CIBER_N8N_WEBHOOK_URL=https://<tu-instancia>/webhook/ciber-vulnerabilidades
CIBER_CORREO_VIA=n8n
```

3. Vías de correo (`CIBER_CORREO_VIA`):
   - `n8n` (recomendada): el correo con el Excel sale desde n8n y el
     aviso de Teams también. Si el POST a n8n falla, el motor manda el
     correo directo por Outlook/SMTP de respaldo.
   - `outlook`: el correo sale del motor; el payload va con
     `enviar_correo_desde_n8n=false` y el nodo IF del flujo salta el
     correo de n8n (solo publica en Teams). Sin duplicados.
4. El payload guardado de cada corrida queda en
   `resultados_ciberseguridad/<corrida>/entrega_n8n_ciber.json`.

## 7. Probar sin esperar a la corrida

1. En el Webhook: **Listen for test event**.
2. Envía un POST de prueba con el JSON del paso 2 (Postman/curl):

```bash
curl -X POST "https://<tu-instancia>/webhook-test/ciber-vulnerabilidades" \
  -H "Content-Type: application/json" \
  -d @payload_ciber_ejemplo.json
```

3. Verifica: Code genera `texto/html`, el correo llega al `destino` y el
   Excel adjunto abre con las hojas Registro/KPI.
4. Activa el flujo y repite contra la **Production URL**.

## 7b. Enviar también a Microsoft Teams (grupo de Ciber)

Grupo destino indicado por la usuaria (chat de grupo, no canal):

- Chat ID: `19:8585099d3aa643b9bc573350e8f25b68@thread.v2`
- Enlace: https://teams.microsoft.com/l/chat/19%3A8585099d3aa643b9bc573350e8f25b68%40thread.v2/conversations?context=%7B%22contextType%22%3A%22chat%22%7D

El motor ya envía en cada payload: `teams_chat_id`, `teams_link` y
`mensaje_teams` — el resumen de la corrida (nivel por recurso, nuevas,
en peligro) que **cierra invitando a abrir el correo**, donde va el
Excel acumulativo adjunto. En Teams no va adjunto.

El flujo importado trae la rama **desactivada** para no romper el correo:

```
Condensar información ─┬→ ¿Correo desde n8n? → Enviar correo
                       └→ Preparar Teams → Avisar en Teams (opcional) [Disabled]
```

**Puente hacia ese chat de grupo (falta solo esto, requiere tu cuenta/TI):**

Ruta recomendada — **Power Automate**:

1. Power Automate → Crear → Flujo de nube instantáneo →
   **«Cuando se recibe una solicitud HTTP»**.
2. Acción de Teams: **«Publicar mensaje en un chat o canal»** →
   Publicar como *Flow bot*, *Chat con Flow bot*, elige **este grupo**.
   En Mensaje usa la expresión del disparador: `mensaje_teams`.
3. Guarda y copia la **URL HTTP** del disparador.
4. En n8n, nodo **Avisar en Teams (opcional)**: pega esa URL, ajusta el
   body a `mensaje_teams` + `teams_chat_id`, quita el **Disabled** y guarda.

Alternativa: nodo **Microsoft Teams** de n8n (OAuth2 de Microsoft 365,
lo habilita TI) enviando el texto `mensaje_teams` al Chat ID de arriba.

> ¿Por qué no directo con el enlace? Ese enlace solo **abre** el chat;
> ningún sistema externo puede publicar en un chat de grupo de Teams
> sin una credencial de Microsoft (Power Automate con tu sesión, o una
> app/OAuth aprobada por TI). El enlace/ID ya quedan guardados en el
> motor (`.env`: `TEAMS_CIBER_CHAT_ID`, `TEAMS_CIBER_LINK`).

**Si un día lo mueven a un CANAL:** canal → **… → Workflows** →
«Post to a channel when a webhook request is received», pegas esa URL
en el mismo nodo y dejas el body como `teams_payload` (tarjeta
adaptable que arma «Preparar Teams»).

## 8. Reglas para que nunca se mezcle con Bonos

- Nombre del flujo: **Ciberseguridad · Vulnerabilidades (NVD/KEV)**.
- Webhook path: **`ciber-vulnerabilidades`** (Bonos: `bonos-semanales`).
- Variable en el motor: **`CIBER_N8N_WEBHOOK_URL`** (Bonos:
  `BONOS_N8N_WEBHOOK_URL`). Nunca pongas la URL de uno en la del otro.
- Asunto siempre empieza con **«Ciberseguridad ·»** (Bonos: «Monitor
  semanal de bonos viales ·»).
- Adjunto: `Gestion_Vulnerabilidades_Boletines_Externos.xlsx`
  (Bonos: `Noticias_bonos_viales.xlsx`).
- Si duplicas el flujo de Bonos para partir de él, cambia **path,
  asunto y el Code** (campos `por_recurso/nivel/en_peligro`, no
  `por_bono/nivel relevante`).

## 9. Problemas típicos

| Síntoma | Causa probable |
|---|---|
| 404 en el webhook | Flujo inactivo o usaste la URL de prueba en producción |
| Correo sin adjunto | El Code no generó el binario `excel` o el nodo no lo adjunta |
| Llega dos veces | Motor por Outlook **y** n8n activos a la vez |
| `destino` vacío | No hay destinatarios activos guardados en el visual |
| Se mezcló con Bonos | Pegaste la URL/path de `bonos-semanales` en Ciber |

Repositorio en GitHub: https://github.com/dalvareza009/motor-perfilamiento-ia
