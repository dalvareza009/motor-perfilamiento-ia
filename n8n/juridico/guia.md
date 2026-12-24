# Flujo n8n — Scraping Jurídico · Vigilancia Normativa (APARTE de Bonos y Ciber)

> Este flujo es **independiente** de «Monitor semanal de bonos viales» y de
> «Ciberseguridad · Vulnerabilidades (NVD/KEV)». No reutilices sus webhooks
> ni sus variables: Bonos usa `BONOS_N8N_WEBHOOK_URL` (path
> `bonos-semanales`), Ciber usa `CIBER_N8N_WEBHOOK_URL` (path
> `ciber-vulnerabilidades`) y Jurídico usa `JURIDICO_N8N_WEBHOOK_URL`
> (path `juridico-vigilancia-normativa`).

Archivo importable listo: `n8n/juridico/flujo_vigilancia_normativa.json`

---

## 0. Qué necesitas (resumen)

1. **El flujo importado** en tu n8n Cloud (paso 1).
2. **Una credencial de correo** en n8n (Outlook OAuth2 o SMTP) asignada a
   los DOS nodos «Enviar correo» (paso 4).
3. **La Production URL** del webhook pegada en el `.env` del motor como
   `JURIDICO_N8N_WEBHOOK_URL`, más `JURIDICO_CORREO_VIA=n8n` (paso 6).
4. **Al menos un destinatario activo** en el visual Jurídico → «Correo a
   Alta Gerencia». Sin eso, n8n recibe el aviso pero **no hay a quién
   enviar** y el correo no sale (el flujo lo omite sin caerse).
5. El **motor encendido** (`ENCENDER_MOTOR.bat`) cuando corra Jurídico.

El motor ya está integrado: al terminar cada corrida de Jurídico (manual
o de la agenda) hace POST al webhook desde `app/juridico_n8n.py`, con
respaldo automático por Outlook/SMTP si n8n no responde.

## 1. Crear el flujo (importando el JSON)

1. En n8n: **Workflows → Import from File** (o Ctrl+O → Import).
2. Elige `flujo_vigilancia_normativa.json`.
3. Se crea el flujo **«Jurídico · Vigilancia Normativa (Alta Gerencia)»**:

```
Webhook jurídico ─┐
                  ├→ Condensar información → ¿Correo desde n8n? → ¿Hay destino? → Enviar correo
Correr prueba ────┘
```

### Correrlo DESDE n8n (prueba sin el motor)

El **webhook solo no corre** con «Execute workflow»: queda esperando un
POST (es un disparador, no un botón). Para probar desde n8n usa el nodo
**«Correr prueba desde n8n»**:

1. Abre **Datos de prueba** y cambia `destino` por un correo real tuyo.
2. Ejecuta el flujo desde ese nodo manual: recorre todo y el correo de
   prueba te llega con la estética real del correo (tarjetas azules).
3. Sin destino válido, el correo se omite sin tumbar la ejecución
   («Sin destino (correo omitido)»).

## 2. Nodo 1 · «Webhook jurídico» (entrada)

| Campo | Valor |
|---|---|
| HTTP Method | `POST` |
| Path | `juridico-vigilancia-normativa` |
| Respond | Immediately / `onReceived` |
| Response code | `200` |

- Al activar el flujo (toggle **Active**), usa la **Production URL**, no la de prueba.
- Será algo como: `https://<tu-instancia>/webhook/juridico-vigilancia-normativa`
- Este path **no** es `bonos-semanales` ni `ciber-vulnerabilidades`. Si ves alguno de esos, estás en el flujo equivocado.

### Payload que recibe (ejemplo resumido)

```json
{
  "evento": "vigilancia_normativa_juridico",
  "inicio": "2026-12-14",
  "fin": "2026-12-21",
  "desde": "2026-12-14T08:00-05:00",
  "hasta": "2026-12-21T08:00-05:00",
  "fecha_scraping": "2026-12-21T08:00-05:00",
  "destino": "gerencia@empresa.com; juridico@empresa.com",
  "asunto_sugerido": "[Vigilancia Normativa] 3 novedad(es) - 2026-12-14 a 2026-12-21",
  "resumen_ejecutivo": "Se identificaron 3 novedad(es) normativa(s) con impacto potencial…",
  "total": 39, "con_impacto": 3, "proyectos": 1, "expedidas": 2,
  "novedades": [
    {"titulo": "Circular Externa …", "companias": ["Global Seguros"],
     "sectores": ["Asegurador"], "impacto": "Impacto potencial en: …",
     "entidad": "Superintendencia Financiera", "enlace": "https://…"}
  ],
  "fuentes_consultadas": [{"fuente": "Circulares externas 2026", "estado": "OK"}],
  "html_correo": "<div>…tarjetas azules por novedad…</div>",
  "texto_correo": "Vigilancia Normativa — …",
  "enviar_correo_desde_n8n": true
}
```

Notas:
- `destino`: destinatarios activos de Alta Gerencia guardados en el visual (si está vacío, no hay a quién enviar).
- `novedades`: solo las **con impacto** (las que van en el correo).
- `html_correo` ya trae el formato de tarjetas azules; el nodo Code lo usa tal cual.
- **Sin adjuntos:** este flujo nunca envía Excel.

## 3. Nodo 2 · «Condensar información» (Code)

Ya viene en el JSON importado. Hace tres cosas:

1. Desenvuelve el payload (`$json.body ?? $json`, porque n8n lo envuelve).
2. Toma `html_correo`/`texto_correo` del motor (o arma uno simple desde `novedades` si no vinieran) y el `asunto` desde `asunto_sugerido`.
3. Marca las banderas `hay_destino` / `enviar_correo_desde_n8n` que usan los nodos IF. No genera ningún adjunto.

## 4. Nodo 3 · «Enviar correo»

| Campo | Valor |
|---|---|
| To | `={{ $json.destino }}` |
| Subject | `={{ $json.asunto }}` |
| Format | HTML (con `={{ $json.html }}` y texto `={{ $json.texto }}`) |
| Attribution | desactivada |

Sin adjuntos: no configures ningún Attachment en este nodo.

**Credencial (una sola vez):**
- Recomendado: **Microsoft Outlook (OAuth2)** de la cuenta que enviará el correo a Alta Gerencia, **o**
- **SMTP** `smtp.office365.com:587` STARTTLS, solo si TI habilitó SMTP AUTH.
- Para aislamiento total, crea una credencial llamada `Correo Jurídico` y no uses la de Bonos ni la de Ciber.

## 5. Destinatarios (Alta Gerencia)

En el visual **Jurídico → «Correo a Alta Gerencia»** agrega los correos y
déjalos **activos**, luego «Guardar destinatarios». Esa lista persiste en
`resultados_juridico/destinatarios.json` y el motor la manda en cada
payload como `destino`. **Sin destinatarios activos el correo NO sale**,
aunque n8n responda 200 (ese 200 solo confirma que el webhook recibió).

## 6. Conexión motor → este flujo (YA integrada)

El motor dispara este flujo al terminar **cada** corrida de Jurídico
(manual o programada), desde `app/juridico_n8n.py`:

1. Activa el flujo y copia su **Production URL**.
2. En el `.env` del motor (sin tocar las de Bonos/Ciber):

```env
JURIDICO_N8N_WEBHOOK_URL=https://<tu-instancia>/webhook/juridico-vigilancia-normativa
JURIDICO_CORREO_VIA=n8n
```

3. Vías de correo (`JURIDICO_CORREO_VIA`):
   - `n8n` (recomendada): el correo (sin adjuntos) sale desde n8n. Si el POST a n8n falla, el motor manda el correo directo por Outlook/SMTP de respaldo.
   - `outlook`: el correo sale del motor; el payload va con `enviar_correo_desde_n8n=false` y el nodo IF del flujo salta el correo de n8n (sin duplicados).
   - Sin variable: si hay webhook configurado se asume `n8n`; si no, `outlook`.
4. El payload guardado de cada corrida queda en `resultados_juridico/<corrida>/entrega_n8n_juridico.json`.
5. Reinicia el motor tras tocar el `.env`.

## 7. Probar sin esperar a la corrida

1. En el Webhook: **Listen for test event**.
2. Envía un POST de prueba con el JSON del paso 2 (Postman/curl):

```bash
curl -X POST "https://<tu-instancia>/webhook-test/juridico-vigilancia-normativa" \
  -H "Content-Type: application/json" \
  -d @payload_juridico_ejemplo.json
```

3. Verifica: el Code genera `texto/html` y el correo llega al `destino` con las tarjetas azules y sin adjuntos.
4. Activa el flujo y repite contra la **Production URL**.

## 8. Reglas para que nunca se mezcle con los otros

- Nombre del flujo: **Jurídico · Vigilancia Normativa (Alta Gerencia)**.
- Webhook path: **`juridico-vigilancia-normativa`** (Bonos: `bonos-semanales`; Ciber: `ciber-vulnerabilidades`).
- Variable en el motor: **`JURIDICO_N8N_WEBHOOK_URL`** (nunca pongas la URL de uno en la del otro).
- Asunto siempre empieza con **«[Vigilancia Normativa]»**.
- Adjunto: **ninguno** (Bonos y Ciber sí adjuntan sus Excel; Jurídico no).
- Destinatarios: solo los de Jurídico → «Correo a Alta Gerencia».

## 9. Problemas típicos

| Síntoma | Causa probable |
|---|---|
| 404 en el webhook | Flujo inactivo o usaste la URL de prueba en producción |
| Llega dos veces | Motor por Outlook **y** n8n activos a la vez (revisa `JURIDICO_CORREO_VIA`) |
| `destino` vacío | No hay destinatarios activos en Jurídico → «Correo a Alta Gerencia» |
| Se mezcló con otro scraping | Pegaste la URL/path de `bonos-semanales` o `ciber-vulnerabilidades` |
| n8n responde 200 pero no llega correo | El nodo de correo falló (credencial/destino): revisa la ejecución en n8n; el 200 solo confirma recepción del webhook |

Repositorio en GitHub: https://github.com/dalvareza009/motor-perfilamiento-ia
