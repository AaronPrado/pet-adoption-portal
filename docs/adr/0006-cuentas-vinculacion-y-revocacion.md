# ADR-0006: Vinculación con Google y revocación de sesiones por versión

**Fecha**: 2026-12-01
**Estado**: aceptada
**Decisores**: propietario del proyecto, tras la auditoría de seguridad (`docs/plan-seguridad.md`)

## Contexto

El registro con correo y contraseña no verifica el correo, porque el portal no
envía correos. Hoy pasa lo siguiente:

- Cuando alguien entra con Google, el callback busca una cuenta con ese
  correo, la enlaza y conserva su contraseña.
- Si esa cuenta la creó un atacante con el correo de la víctima, el atacante
  sigue entrando con su contraseña, su sesión y su JWT (S-01).
- `flask crear-admin` asciende una cuenta que ya existía y su sesión abierta
  pasa a ser de admin (S-02).

Ninguno de los dos se arregla cambiando la contraseña, porque no hay forma de
anular sesiones ni tokens (S-03):
- la sesión va en una cookie firmada que sigue valiendo tras el logout;
- la cookie de «recordarme» es `id|hmac`, sin fecha, y dura 365 días;
- el JWT dura 24 h.

## Decisión

**Revocación por versión.** `Usuario` tiene una columna `version_sesion`
(entera, empieza en 0):
- la sesión de Flask-Login guarda `"<id>:<versión>"` (`get_id`);
- el JWT lleva un claim `ver`;
- `load_user` y `jwt_required` rechazan cualquier versión distinta de la
  actual;
- subir la versión (`cerrar_todas_las_sesiones()`) anula a la vez las
  sesiones, las cookies de «recordarme» y los JWT de ese usuario;
- el logout no la sube: solo cierra la sesión de ese dispositivo;
- la cookie de «recordarme» pasa a durar 30 días.

**Vincular con Google.** Si Google verifica el correo y la cuenta local tiene
contraseña, Google prueba quién es el dueño del correo, así que la cuenta se
vincula y además:
- se anula la contraseña (`password_hash = NULL`);
- se suben las versiones de sesión;
- un aviso explica que a partir de ahora se entra con Google.

Una cuenta que ya está vinculada a otro `sub` de Google no se puede usar con
uno distinto.

**Ascender a admin.** `crear-admin` solo asciende una cuenta existente con
`--ascender` explícito, y al hacerlo cierra todas sus sesiones.

## Alternativas consideradas

### Sesiones en el servidor (tabla o Redis)
- **A favor**: cada sesión se puede anular por separado y se puede listar
  dónde está abierta la cuenta.
- **En contra**: necesita almacenamiento nuevo (Redis o una tabla con
  limpieza), toca cada petición y cambia Flask-Login y la API por separado.
- **Por qué no**: es mucho más coste del que necesita un refugio. La versión
  cubre los dos casos reales, vincular y ascender, con una columna.

### Lista de JWT revocados (`jti`)
- **A favor**: es lo habitual para tokens.
- **En contra**: solo cubre la API, la lista crece hasta que caducan los
  tokens y no resuelve las cookies de la web.
- **Por qué no**: haría falta además otro mecanismo para la web.

### No vincular si la cuenta tiene contraseña
- **A favor**: nadie pierde el acceso con contraseña sin haberlo pedido.
- **En contra**: el atacante que registró el correo de la víctima le impide
  usar su propio correo, y hace falta una pantalla nueva para vincular después
  de entrar con la contraseña.
- **Por qué no**: protege al atacante en vez de al dueño del correo.

## Consecuencias

### Positivas
- Se cierran S-01, S-02 y S-03, y queda la base para un futuro «cerrar sesión
  en todos los dispositivos» o un cambio de contraseña.
- Hay una sola regla para la web y la API.

### Negativas
- Al desplegar el cambio se cierran una vez todas las sesiones y todos los
  JWT sin `ver`.
- Quien creó su cuenta con su propia contraseña y después entra con Google
  pierde el acceso con contraseña, porque no hay recuperación. Sigue entrando
  con Google.
- Es una columna más y una migración (`0004`).

### Riesgos
- **El registro sigue revelando si un correo existe (S-13).** Se acepta: hay
  un límite de 10 registros por hora, y sin envío de correos un mensaje neutro
  deja a la persona sin saber qué ha pasado. Se cerrará con la verificación
  del correo cuando el portal envíe correos.
- **Una sesión robada sigue valiendo hasta que se sube la versión.**
  Mitigación: la cookie de «recordarme» vale como máximo 30 días, y la de
  sesión, una vez copiada, los 31 días de `PERMANENT_SESSION_LIFETIME`. Por
  ahora el usuario no puede anularla él mismo.
