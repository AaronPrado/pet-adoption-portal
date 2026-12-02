# Plan de la fase de seguridad

**Estado:** aprobado (D-1 (a) y D-2 (a)) · **Fecha:** 2026-12-01 · **Base:** `main` en `cf2e162`

Plan para corregir los hallazgos de la auditoría de seguridad de esta fase
(sección 2). La auditoría fue de solo lectura y la hicieron dos
`ecc:security-reviewer`: uno, con Opus, revisó la autenticación, las sesiones,
el CSRF, el JWT, la API, los permisos y los límites de intentos; el otro, las
fotos, las cabeceras y la CSP, la configuración de producción, los logs y el
despliegue. Cada hallazgo se ha comprobado en el código, y los de
comportamiento, con una petición real contra `create_app`.

Lo que surja fuera de los criterios de aceptación se apunta para otra
iteración.

## 1. Resumen

| Fase | Bloques | PRs | Esfuerzo orientativo |
|---|---|---|---|
| 0 · Plan y ADR-0006 | S0.1 | 1 | 0,5 días |
| 1 · Cuentas y sesiones | S1.1–S1.4 | 4 | 3 días |
| 2 · Regla de adopción y API | S2.1, S2.2 | 2 | 1,5 días |
| 3 · Configuración y despliegue | S3.1–S3.3 | 3 | 1,5 días |
| 4 · Textos | S4.1 | 1 | 0,5 días |
| **Total** | **11 bloques** | **11 PRs** | **~7 días** |

**Severidad global:** no hay hallazgos críticos ni altos. Hay 4 medios
(S-01, S-02, S-04 y S-05) y el resto son bajos o informativos. Lo más serio
está en las cuentas: el registro no verifica el correo, y ni las sesiones ni
los tokens se pueden anular. Esto último es lo que hace que S-01 y S-02 no
se arreglen solo con cambiar la contraseña.

### Ejecución

- **Desarrollo:** un agente por bloque, en su propia rama y worktree aislado,
  con el pipeline indicado (`ecc:orch-*`) y TDD (`ecc:tdd-workflow`). Como
  máximo 3 bloques en paralelo, siguiendo las oleadas de la sección 9.
- **Modelos:**
  - bloques de riesgo alto (auth, permisos, API y `app/adopciones.py`): el
    desarrollo va con Opus;
  - bloques normales: con Sonnet.
- **Revisión** de cada bloque:
  - `ecc:code-reviewer` siempre; en los de riesgo alto, dos revisiones
    independientes, una de ellas con `model: "opus"`;
  - `ecc:security-reviewer` en todos los bloques de esta fase;
  - `ecc:a11y-architect` si cambia la interfaz (S4.1, y los avisos de S1.3).
- **Verificación:** la hace el organizador en cada rama, con ruff, pytest con
  cobertura y e2e.
- **Commits:** los hace el usuario. El organizador prepara el índice, lo
  verifica y deja el mensaje en un fichero, en Conventional Commits en
  español y sin atribución a IA.
- **Push, PR y merge:** los hace el usuario. El cuerpo de cada PR va en
  `.claude/borradores/pr/`.

**Comprobaciones en todos los PRs:**
- `ruff check .` limpio.
- `python -m pytest --cov=app --cov-branch` ≥ 95 %.
- `python -m pytest -m e2e` en verde.
- Cada hallazgo corregido tiene un test que falla sin el arreglo.
- Ningún POST pierde su `csrf_token`, ni ninguna ruta su `@login_required` o
  `@admin_required`.
- Los errores de la API siguen el formato `{"error": "…"}`. Los mensajes al
  usuario son genéricos y el detalle va al log, sin datos personales.
- Menos de ~400 líneas cambiadas en `app/`, sin contar los tests.
- La rama al día con `main` y sin conflictos.

## 2. Hallazgos

Los IDs de la auditoría (A-NN para auth y API, B-NN para infraestructura) se
unifican aquí como S-NN. Los seis hallazgos que ya se conocían están todos
confirmados.

| ID | Hallazgo | Sev. | Dónde | Bloque |
|---|---|---|---|---|
| S-01 | **Robo de cuenta por pre-registro** (conocido 2). El atacante se registra con el correo de la víctima, que el registro no verifica. Cuando la víctima entra con Google, el callback enlaza la cuenta por correo y conserva la contraseña, la sesión y el JWT del atacante (comprobado). Google sí exige `email_verified`: el fallo está en lo que se conserva al enlazar | Media | `auth.py:161-179`, `:326-338` | S1.3 |
| S-02 | **`crear-admin` asciende una cuenta ajena sin cerrar sus sesiones.** Basta con registrar antes el correo que usará el refugio. El comando cambia la contraseña, pero la sesión abierta del atacante pasa a ser de admin (comprobado: 200 en `/mascotas/admin`) | Media (impacto crítico, probabilidad baja) | `cli.py:28-32` | S1.4 |
| S-03 | **Sesiones y tokens sin revocación.** Una cookie de sesión copiada sigue valiendo después del logout. La de «recordarme» (`id\|hmac`, 365 días por defecto) no se puede anular sin cambiar `SECRET_KEY`. El JWT dura 24 h. Es la base que necesitan los arreglos de S-01 y S-02 | Baja | `__init__.py:116-131`, `api/auth.py:36-72`, `config.py:120-125` | S1.2 |
| S-04 | **Parámetros SQL en los logs** (conocido 3). Falta `hide_parameters`: un `IntegrityError` en producción se registra con `[parameters: …]`, que incluye el correo, el `password_hash`, el teléfono, la dirección y el cuestionario. En desarrollo, `SQLALCHEMY_ECHO=True` vuelca todo | Media | `config.py:142-153`, `:178` | S3.1 |
| S-05 | **Faltan HSTS, `Permissions-Policy`, COOP y CORP.** Sin HSTS, el primer acceso por `http://` permite un *downgrade*, y `docs/DESPLIEGUE.md` no pide al proxy que lo añada | Media (HSTS) / baja (el resto) | `__init__.py:169-177` | S3.2 |
| S-06 | **Enumeración por tiempo en el login** (conocido 5). No hay hash falso: unos 72 ms si el correo existe frente a menos de 1 ms si no, en la web y en la API | Baja | `auth.py:237-244`, `api/auth.py:97-100` | S1.1 |
| S-07 | **El login web da 500 con una cuenta creada con Google.** `check_password_hash(None, …)` lanza `AttributeError`. Revela qué correos son de Google y llena el log | Baja | `models.py:161` | S1.1 |
| S-08 | **El admin aprueba su propia solicitud** (conocido 1). La crea por la API (201) y la aprueba en la web: queda `usuario_id == revisado_por` (comprobado). La API no tiene ruta de aprobación. El impacto es de integridad y auditoría | Baja | `api/solicitudes.py:95`, `adopciones.py:162-227` | S2.1 |
| S-09 | **Errores de `/api/` en HTML o en inglés** (conocido 4). `/api/noexiste`, `/api/` y `/api/mascotas/abc` dan el 404 HTML de Werkzeug, y un cuerpo que no es JSON da un 415 en inglés | Baja | `errores.py:69-71`, `:134-138`; `api/__init__.py:42-53` | S2.2 |
| S-10 | **El login de la API da 500** con un JSON que no es un objeto (`["x"]`) o con una contraseña que no es texto | Baja | `api/auth.py:91-102` | S1.1 |
| S-11 | **Otra identidad de Google con el mismo correo** entra en una cuenta ya vinculada a otro `sub`. Puede pasar si se reasigna un correo que no es de Gmail | Informativa | `auth.py:326-338` | S1.3 |
| S-12 | **El límite de intentos se multiplica.** Con el `memory://` por defecto, cada worker de gunicorn (2·CPU+1) cuenta por su lado, y la web y la API tienen contadores separados (10 intentos por minuto por IP en total). Está documentado, pero producción no avisa | Baja | `config.py:63`, `gunicorn.conf.py:15` | S1.1 (contador compartido) y S3.1 (aviso) |
| S-13 | **El registro revela si el correo existe** («Ese correo ya está registrado») (conocido 5). Lo frena el límite de 10 registros por hora | Baja | `auth.py:161-164` | Decisión D-2 |
| S-14 | **Workflows sin `permissions:` y acciones fijadas por tag.** El `GITHUB_TOKEN` hereda los permisos por defecto del repositorio | Baja | `.github/workflows/tests.yml` | S3.3 |
| S-15 | **El seed no tiene freno técnico.** Su `TRUNCATE` y el admin con contraseña conocida (`password123`) solo los frena un comentario | Baja | `scripts_bd/02_seed.sql:12-16` | S3.3 |
| S-16 | **ProxyFix acepta `X-Forwarded-Host`.** Si el proxy no lo reescribe, el cliente falsea el host de los `url_for(_external=True)`, entre ellos el `redirect_uri` de OAuth | Baja | `__init__.py:87` | S3.1 |
| S-17 | **El log de acceso de gunicorn guarda la query string**, por ejemplo el `?code=` del callback de OAuth (de un solo uso) | Informativa | `gunicorn.conf.py:20` | S3.1 |
| S-18 | **`img-src https:`.** El servidor nunca descarga la URL (no hay SSRF), pero el host de una foto externa ve la IP del visitante. Solo la pone un admin | Informativa | `__init__.py:50` | Fuera de alcance |
| S-19 | **Textos** (conocido 6): «Mis Solicitudes», «Cerrar Sesión» e «Iniciar Sesión» en `base.html:88,93,99` (P-42). El `login_message` dice «Por favor, inicia sesión para acceder a esta página.» (TXT-35) | — (no es de seguridad) | `base.html`, `__init__.py:99` | S4.1 |

**Lo que está bien** y no se toca:
- Las redirecciones (`es_redireccion_segura`, y el `next` de Google se
  revalida).
- El CSRF: solo está exenta la API, que solo acepta `Bearer`, y el token se
  renueva en cada login y en el logout.
- Ningún GET cambia el estado.
- El JWT: algoritmo fijo, `exp`, secreto propio de al menos 32 bytes, y un
  usuario desactivado o borrado da 401.
- El IDOR: la API filtra por `usuario_id` y la web solo deja ver una solicitud
  al dueño o al admin.
- Todas las rutas de admin llevan `login_required` y `admin_required`.
- La asignación masiva: lista blanca en el formulario y rol fijo en el
  registro.
- Siempre se usa el ORM, y no hay `|safe` ni `render_template_string`.
- Swagger da 404 en producción.
- El procesado de fotos: tipo real, límite de píxeles antes de decodificar,
  sin EXIF y recodificado a WebP. Las claves se validan con `fullmatch`.
- La CSP: `'self'`, `object-src 'none'`, `base-uri 'none'` y
  `frame-ancestors 'none'`.
- El Dockerfile sin root, el docker-compose solo en `127.0.0.1`, y
  `pip-audit` en el CI.

## 3. Decisiones

**Decididas el 2026-12-01: D-1 (a) y D-2 (a).**

**D-1 · Qué pasa al vincular con Google una cuenta que tiene contraseña
(S-01).** No hay envío de correos, así que no se puede saber quién creó la
contraseña.
- **(a) Recomendada.** Google demuestra que el correo es de quien entra, así
  que se vincula y **se anulan la contraseña y todas las sesiones y tokens**.
  Un aviso lo explica («Por seguridad, la contraseña de esta cuenta ya no vale:
  entra con Google»). Coste: quien creó la cuenta con su propia contraseña y
  luego usa Google pierde el acceso por contraseña. Como no hay recuperación de
  contraseña, solo podrá entrar con Google.
- **(b)** No vincular si la cuenta tiene contraseña, y pedir que primero se
  entre con ella. Así el atacante bloquea el correo de la víctima, y hace
  falta una pantalla nueva de vinculación.

**D-2 · Mensaje del registro con un correo ya registrado (S-13).**
- **(a) Recomendada.** Aceptar el riesgo y documentarlo, porque ya está el
  límite de 10 registros por hora. Un mensaje neutro, sin poder enviar un
  correo, deja a la persona sin saber qué ha pasado. Se cierra de verdad con la
  verificación del correo, que está fuera de alcance.
- **(b)** Mensaje neutro («Si el correo es válido, ya puedes iniciar
  sesión») y redirección al login.

Las demás decisiones las tomo yo y quedan en cada bloque:
- HSTS sin `includeSubDomains` por defecto;
- el aviso, sin bloqueo, de `memory://`;
- el admin no puede aprobar ni rechazar su propia solicitud.

## 4. Fase 0 · Plan y ADR

### S0.1 · `docs/plan-seguridad`

**Archivos:**
- `docs/plan-seguridad.md` (este documento).
- `docs/adr/0006-cuentas-vinculacion-y-revocacion.md`, con su fila en el
  índice. Decide la revisión por versión de sesión (S1.2) frente a sesiones
  en el servidor o a una lista de JWT revocados, y la política de vinculación
  con Google (D-1).

**Aceptación:** la ADR-0006 recoge D-1 (a), y todos los enlaces del índice de
ADR resuelven.

## 5. Fase 1 · Cuentas y sesiones (riesgo alto)

### S1.1 · Login con tiempo constante y sin 500 (S-06, S-07, S-10, S-12 en parte)

**Rama:** `fix/login-tiempo-constante` · **Pipeline:** `orch-fix-defect` ·
**Riesgo:** alto (auth) · **Depende de:** S0.1

**Archivos:**
- `app/models.py`: `Usuario.check_password` devuelve `False` si no hay hash, y
  nuevo `Usuario.autenticar(email, password)`, que compara con un hash falso
  precalculado (mismo método y coste que `generate_password_hash`) cuando el
  correo no existe o no tiene contraseña.
- `app/routes/auth.py` (login) y `app/routes/api/auth.py`: los dos usan
  `autenticar`. La API valida que el cuerpo sea un objeto y que `email` y
  `password` sean texto.
- Un `shared_limit` común para el login web y el de la API.

**Criterios de aceptación:**
- Login web con el correo de una cuenta de Google: 400 con el mensaje común,
  no 500.
- Login de la API con `["x"]` o con `{"password": 123}`: 400
  `{"error": …}`.
- `check_password_hash` se llama también cuando el correo no existe (test con
  *mock*, no con tiempos).
- «Cuenta desactivada» sigue saliendo solo con la contraseña correcta.
- Los intentos por la web y por la API suman en el mismo contador.

### S1.2 · Versión de sesión: revocar sesiones y tokens (S-03)

**Rama:** `feat/version-sesion` · **Pipeline:** `orch-add-feature` ·
**Riesgo:** alto (auth, migración) · **Depende de:** S1.1 y S3.1 (comparten
`models.py`, `api/auth.py` y `config.py`)

**Archivos:**
- `app/models.py`: columna `Usuario.version_sesion` (entera, no nula, con
  `server_default` 0). `get_id()` devuelve `"<id>:<versión>"`, y un método
  `cerrar_todas_las_sesiones()` sube la versión.
- `migrations/versions/0004_version_sesion.py`, generada contra PostgreSQL.
- `app/__init__.py` (`load_user`): rechaza una versión distinta o un formato
  antiguo.
- `app/routes/api/auth.py`: claim `ver` en el JWT, comprobado en
  `jwt_required`.
- `config.py`: `REMEMBER_COOKIE_DURATION` de 30 días.
- `docs/ARQUITECTURA.md`, `docs/DESPLIEGUE.md` y ADR-0006.

**Criterios de aceptación:**
- Después de `cerrar_todas_las_sesiones()`, una cookie de sesión anterior,
  una de «recordarme» y un JWT anterior dan 302 al login o 401.
- Desactivar la cuenta sigue cortando las sesiones.
- El logout no sube la versión: solo cierra la sesión del dispositivo.
- `flask db check` está limpio, y `test_migraciones.py` cubre el upgrade y
  el downgrade de 0004.
- **Documentado:** al desplegar, todas las sesiones y los JWT sin `ver` se
  cierran una vez.

### S1.3 · Vinculación segura con Google (S-01, S-11)

**Rama:** `fix/vinculacion-google` · **Pipeline:** `orch-fix-defect` ·
**Riesgo:** alto (auth) · **Depende de:** S1.2 y D-1

**Archivos:**
- `app/models.py`: `Usuario.vincular_google(sub)`.
- `app/routes/auth.py` (`google_callback`).

**Criterios de aceptación** (con D-1 (a)):
- Al vincular una cuenta con contraseña, `password_hash` pasa a `NULL`, se
  sube la versión de sesión y se muestra el aviso.
- La contraseña anterior da 400, la sesión anterior va al login y el JWT
  anterior da 401. Es el escenario completo de S-01 como test de regresión.
- Una cuenta con `oauth_id` distinto del `sub` recibido no inicia sesión y
  muestra un mensaje genérico (S-11).
- Una cuenta ya vinculada con el mismo `sub` entra igual que hoy.

### S1.4 · `crear-admin` sin ascensos a ciegas (S-02)

**Rama:** `fix/crear-admin-ascenso` · **Pipeline:** `orch-fix-defect` ·
**Riesgo:** alto (permisos) · **Depende de:** S1.2

**Archivos:** `app/cli.py`, `README.md` y `docs/DESPLIEGUE.md`.

**Criterios de aceptación:**
- Con un correo que ya existe, sin `--ascender` el comando falla (código 1) y
  muestra la fecha de alta, el nombre y el número de solicitudes de la cuenta.
- Con `--ascender`, la asciende, cambia la contraseña y cierra todas sus
  sesiones. Una sesión abierta antes del ascenso recibe 302 al login en
  `/mascotas/admin` (test de regresión de S-02).
- Crear un admin nuevo funciona igual que hoy.

## 6. Fase 2 · Regla de adopción y API

### S2.1 · El admin no solicita ni revisa lo suyo (S-08)

**Rama:** `fix/admin-solicitud-propia` · **Pipeline:** `orch-fix-defect` ·
**Riesgo:** alto (`adopciones.py`, API) · **Depende de:** S0.1

**Archivos:**
- `app/adopciones.py` (ADR-0004: la regla vive aquí):
  - `crear_solicitud` lanza `AdminNoPuedeSolicitar` si el usuario es admin;
  - `aprobar` y `rechazar` lanzan `SolicitudPropia` si
    `solicitud.usuario_id == admin_id`. Eso cubre también a un adoptante
    ascendido después.
- `app/routes/api/solicitudes.py`: responde 403 `{"error": …}`.
- `app/routes/solicitudes.py`: el 403 de `nueva` pasa a salir de la
  excepción, y la revisión de una solicitud propia muestra el aviso y no
  cambia nada.
- `docs/ARQUITECTURA.md` (tabla de la regla).

**Criterios de aceptación:**
- La API devuelve 403 al admin y no crea nada.
- Aprobar o rechazar una solicitud propia, por cualquier vía, no cambia la
  solicitud, ni la mascota, ni las demás pendientes.
- Las comprobaciones se hacen tras el bloqueo `FOR UPDATE`, igual que las
  demás.
- La web sigue dando el 403 propio en `solicitudes.nueva`.

### S2.2 · Errores JSON en todo `/api/` (S-09)

**Rama:** `fix/errores-api-json` · **Pipeline:** `orch-fix-defect` ·
**Riesgo:** alto (API) · **Depende de:** S0.1

**Archivos:** `app/errores.py` y `app/routes/api/__init__.py`, con un mapa
de mensajes compartido para 400, 404, 405, 413, 415, 429 y 500.

**Criterios de aceptación:**
- `GET /api/noexiste`, `/api/` y `/api/mascotas/abc` responden 404 con
  `{"error": "Recurso no encontrado"}` y `Content-Type: application/json`.
- Un cuerpo que no es JSON da 415 con un mensaje en español.
- El 405 conserva la cabecera `Allow` y el 429 conserva `Retry-After`.
- Las páginas de error de la web no cambian (`test_errores*.py` en verde).

## 7. Fase 3 · Configuración y despliegue (riesgo normal)

### S3.1 · Logs sin datos personales y producción más estricta (S-04, S-12, S-16, S-17)

**Rama:** `fix/logs-y-produccion` · **Pipeline:** `orch-fix-defect` ·
**Riesgo:** normal · **Depende de:** S0.1

**Archivos:** `config.py`, `gunicorn.conf.py` y `docs/DESPLIEGUE.md`.

**Criterios de aceptación:**
- `hide_parameters=True` en todos los entornos, fuera del `if postgresql`.
  Un `IntegrityError` forzado con un correo reconocible no deja ese correo en
  el log (`caplog`).
- `ProductionConfig` registra un `WARNING` al arrancar si
  `RATELIMIT_STORAGE_URI` es `memory://`.
- `PREFERRED_URL_SCHEME = 'https'` en producción, y `DESPLIEGUE.md` dice que
  el proxy debe reescribir `X-Forwarded-Host` y `X-Forwarded-Proto`.
- El log de acceso de gunicorn no incluye la query string.

### S3.2 · Cabeceras de seguridad (S-05)

**Rama:** `feat/cabeceras-seguridad` · **Pipeline:** `orch-add-feature` ·
**Riesgo:** normal · **Depende de:** S1.2 y S3.1 (comparten `app/__init__.py`
y `config.py`)

**Archivos:** `app/__init__.py` (`cabeceras_seguridad`), `config.py`
(`HSTS_MAX_AGE`) y `docs/DESPLIEGUE.md`.

**Criterios de aceptación:**
- En producción, y solo si la petición es HTTPS, se envía
  `Strict-Transport-Security: max-age=31536000`, sin `includeSubDomains` por
  defecto.
- `Permissions-Policy` (cámara, micrófono, geolocalización y pago vacíos),
  `Cross-Origin-Opener-Policy: same-origin` y
  `Cross-Origin-Resource-Policy: same-origin` en todas las respuestas,
  incluidas `/fotos`, la API y las páginas de error.
- Los e2e (fotos, vista previa y menús) siguen en verde con el fixture
  `errores_js`.

### S3.3 · CI con permisos mínimos y seed con freno (S-14, S-15)

**Rama:** `chore/ci-permisos-y-seed` · **Pipeline:** `orch-refine-code` ·
**Riesgo:** normal · **Depende de:** S0.1

**Archivos:**
- `.github/workflows/*.yml`: `permissions: contents: read` y las acciones
  fijadas a un SHA, con un comentario de la versión.
- `.github/dependabot.yml`, para `github-actions`.
- `scripts_bd/02_seed.sql`, con un bloque `DO $$` que aborta si `usuarios`
  ya tiene filas.
- `tests/test_seed.py`.

**Criterios de aceptación:**
- Los cuatro checks que exige el ruleset (`test`, `migraciones`, `imagen` y
  `e2e`) **conservan su nombre** y pasan.
- El seed aborta sobre una base con usuarios y funciona sobre una vacía, como
  en el CI y en B0.1.
- **No se toca** la configuración del repositorio en GitHub.

## 8. Fase 4 · Textos

### S4.1 · Navegación y aviso de `login_required` (S-19: P-42, TXT-35)

**Rama:** `fix/textos-navegacion` · **Pipeline:** `orch-fix-defect` ·
**Riesgo:** normal · **Depende de:** S3.2 (comparten `app/__init__.py`)

**Archivos:**
- `app/templates/base.html`: «Mis solicitudes», «Cerrar sesión» e «Iniciar
  sesión».
- `app/__init__.py:99`: «Inicia sesión para continuar.»
- Los tests que fijan los textos antiguos: `test_base.py`, `test_auth.py`,
  `test_mascotas.py` y `tests/e2e/test_solicitud.py`.

**Criterios de aceptación:** ningún texto de la navegación en Title Case, y
`test_accesibilidad.py` y los e2e de navegación en verde.

## 9. Grafo de dependencias y oleadas

```
S0.1 ─┬─ S1.1 ─┐
      ├─ S3.1 ─┴─ S1.2 ─┬─ S1.3
      │                 ├─ S1.4
      │                 └─ S3.2 ── S4.1
      ├─ S2.1
      ├─ S2.2
      └─ S3.3
```

| Oleada | En paralelo (máx. 3) | Motivo de la separación |
|---|---|---|
| 0 | S0.1 | Decisiones D-1 y D-2 |
| 1 | S1.1, S2.1, S3.1 | Sin archivos en común |
| 2 | S1.2, S2.2, S3.3 | S1.2 comparte `models.py` y `api/auth.py` con S1.1, y `config.py` con S3.1 |
| 3 | S1.3, S1.4, S3.2 | Los tres usan la versión de sesión o tocan `app/__init__.py` después de S1.2 |
| 4 | S4.1 | `app/__init__.py` después de S3.2 |

**Estrategia de PRs:** todos salen de `main`, y un bloque empieza cuando su
dependencia está fusionada. Si hay que apilar para adelantar trabajo, se
avisa: al fusionar el de abajo hay que cerrar y reabrir el PR siguiente.

**Orden de merge:** el de las oleadas y, dentro de cada una, de menor a mayor
riesgo. Se fusiona con `gh pr merge <n> --merge`.

**Base de datos local:** S1.2 es el único bloque con migración. Lo genera
contra la PostgreSQL compartida y la deja en el seed y en la revisión de
`main`. Tras fusionarlo, se repite B0.1 (`docs/plan-frontend.md`).

## 10. Fuera de alcance

- Verificar el correo y recuperar la contraseña: hace falta un servicio de
  envío. Es lo que cerraría S-01 y S-13 de raíz.
- Cambiar la contraseña, el MFA, y un «cerrar sesión en todos los
  dispositivos» visible para el usuario (S1.2 deja la base).
- Restringir `img-src` (S-18).
- Fijar la imagen de Docker por digest.
- Límite de intentos por cuenta, además de por IP.
- Adecuación al RGPD.

## 11. Riesgos y reversión

| Bloque | Riesgo | Mitigación | Reversión |
|---|---|---|---|
| S1.2 | Al desplegar se cierran todas las sesiones y los JWT | Documentado en el PR y en `DESPLIEGUE.md`; es un efecto único | `db downgrade 0003` y revertir el PR |
| S1.2 | La migración 0004 en una tabla con datos | `server_default` 0, sin reescritura; test de upgrade y downgrade | `db downgrade 0003` |
| S1.3 | Un usuario legítimo pierde el acceso con contraseña (D-1 (a)) | Aviso explícito; sigue entrando con Google | Revertir el PR |
| S2.1 | Cambia el contrato de la API (403 nuevo) | Documentado en `ARQUITECTURA.md` y en el PR | Revertir el PR |
| S3.2 | HSTS mal configurado deja el dominio sin `http` durante un año | Solo en producción, solo sobre HTTPS, sin `includeSubDomains` y con `HSTS_MAX_AGE` configurable | `HSTS_MAX_AGE=0` y desplegar |
| S3.3 | Cambiar los workflows rompe un check que exige el ruleset | Mismos nombres de job; se comprueba en el PR antes del merge | Revertir el PR |
