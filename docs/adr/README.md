# Registro de decisiones de arquitectura (ADR)

Cada decisión con varias alternativas válidas se registra aquí con el formato
de Michael Nygard: contexto, decisión, alternativas y consecuencias. Una ADR
no se edita una vez aceptada: si la decisión cambia, se escribe otra que la
sustituye y se marca la antigua como `sustituida por ADR-NNNN`.

Plantilla: [template.md](template.md).

| ADR | Título | Estado | Fecha |
|-----|--------|--------|-------|
| [0001](0001-frontend-ssr-sin-bootstrap.md) | Frontend renderizado en servidor con CSS propio, sin Bootstrap, migrado por fases | aceptada | 2026-11-15 |
| [0002](0002-sistema-de-diseno-tokens-y-macros.md) | Sistema de diseño propio: tokens CSS, macros Jinja e identidad neutra personalizable | aceptada | 2026-11-15 |
| [0003](0003-almacenamiento-de-fotos.md) | Almacenamiento de fotos con backend local en desarrollo y S3 en producción | aceptada | 2026-11-15 |
| [0004](0004-solicitudes-en-paralelo.md) | Solicitudes en paralelo y estados de la mascota derivados del flujo | aceptada | 2026-11-15 |
| [0005](0005-priorizacion-iteracion-frontend.md) | Priorización de la iteración de mejora del frontend | aceptada | 2026-11-15 |
| [0006](0006-cuentas-vinculacion-y-revocacion.md) | Vinculación con Google y revocación de sesiones por versión | aceptada | 2026-12-01 |
