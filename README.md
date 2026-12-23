# Mari Tattoo Care

Seguimiento de la cicatrización de tatuajes, sin cuentas ni contraseñas.

- **Mari** abre su panel con un enlace privado, registra cada tatuaje y entrega un QR al cliente.
- **El cliente** abre su enlace, sube una foto al día y cuenta cómo se siente.
- **Recordatorios:** el cliente recibe uno al día si aún no subió la foto. Mari recibe el aviso
  de revisar a cada cliente a los 3 días y, si sigue pendiente, al día siguiente.

Angular 20 · FastAPI · PostgreSQL (las fotos también se guardan en la base de datos).

## Ejecutar en tu computador

```bash
# 1. Backend
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
python -m app.generate_keys      # copia las tres claves en .env
uvicorn app.main:app --reload

# 2. Frontend, en otra terminal
cd frontend
npm ci
npm start                        # http://localhost:4200
```

Las tablas se crean solas. Al arrancar, el backend muestra el **enlace privado de Mari**.
Si ya tenías un `.env`, conserva tu `DATABASE_URL` y tu `TOKEN_ENCRYPTION_KEY` y agrega
`MARI_PANEL_KEY`, `VAPID_PRIVATE_KEY` y `VAPID_SUBJECT`.

`npm start` no incluye notificaciones. Para probarlas, compila con `npm run build`, pon
`FRONTEND_BASE_URL=http://localhost:8000` en `.env`, reinicia el backend y abre ese puerto.

## Publicar

Cada cambio en `main` se publica solo. Configura las variables **antes** del primer despliegue.

**Neon:** crea una base de datos aparte, por ejemplo `mari`. No uses la misma base de InkQuote:
las dos tienen una tabla llamada `artists`.

**Render** (raíz `backend`)

- Compilar: `pip install -r requirements.txt`
- Iniciar: `uvicorn app.main:app --host 0.0.0.0 --port $PORT` (un solo proceso)

| Variable | Valor |
|---|---|
| `DATABASE_URL` | conexión de Neon a la base `mari` |
| `FRONTEND_BASE_URL` | `https://TU-APP.vercel.app` |
| `ENVIRONMENT` | `production` |
| `TOKEN_ENCRYPTION_KEY` | de `python -m app.generate_keys` (conserva la actual si ya hay enlaces) |
| `MARI_PANEL_KEY` | de `python -m app.generate_keys` |
| `VAPID_PRIVATE_KEY` | de `python -m app.generate_keys` |
| `VAPID_SUBJECT` | `mailto:tu-correo` |

**Vercel** (raíz `frontend`): `API_BASE_URL=https://TU-API.onrender.com`. Sin ella no compila.
Deja vacíos los comandos en el panel: los define `vercel.json`.

El enlace de Mari es `https://TU-APP.vercel.app/mari?clave=MARI_PANEL_KEY`. Quien lo tenga ve el
panel: no lo compartas. Si se filtra, cambia `MARI_PANEL_KEY`.

**Servidor despierto:** el plan gratuito de Render se duerme sin visitas y dormido no envía
recordatorios. `.github/workflows/keep-awake.yml` lo visita cada 10 minutos, de 8 a. m. a 9 p. m.
Solo necesita la variable `BACKEND_URL=https://TU-API.onrender.com` en GitHub (Settings > Secrets
and variables > Actions > **Variables**). GitHub pausa esta tarea si el repositorio pasa 60 días
sin cambios: te avisa por correo y se reactiva desde la pestaña Actions.

En **iPhone** las notificaciones exigen iOS 16.4 o superior e instalar la app («Agregar a
inicio»); la propia app muestra los pasos.

## Pruebas

```bash
cd backend
pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql://... python -m pytest   # base vacía: las pruebas borran datos
```
