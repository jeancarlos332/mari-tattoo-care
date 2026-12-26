# Mari Tattoo Care

Seguimiento de la cicatrización de tatuajes, sin cuentas ni contraseñas.

- **Mari** abre su panel con un enlace privado, registra cada tatuaje y entrega un QR al cliente.
- **El cliente** abre su enlace, sube una foto al día y cuenta cómo se siente.
- **Mensajes:** al revisar, Mari puede escribirle al cliente, que recibe una notificación.
- **Algo no va bien:** el cliente avisa de un problema y a Mari le llega en el momento.
- **Al terminar:** el cliente tiene 15 días más para guardar sus fotos. A los 30 días de terminar
  las fotos se borran solas; las observaciones y los mensajes se conservan.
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

Neon (base de datos) → Render (backend) → Vercel (app y despertador). Después, cada
cambio en `main` se publica solo.

### 1. Claves

En `backend`, con el entorno de Python activado: `python -m app.generate_keys`. Guarda las tres en
un lugar seguro. Si ya creaste enlaces con esta base, conserva tu `TOKEN_ENCRYPTION_KEY` anterior.

### 2. Neon

Copia la conexión (**Connect**) de la base de Mari. No uses la de InkQuote: las dos tienen una
tabla `artists`. Las tablas se crean solas.

### 3. Render

**New > Blueprint**, elige este repositorio y completa lo que pide `render.yaml`:

| Variable | Valor |
|---|---|
| `DATABASE_URL` | conexión de Neon |
| `FRONTEND_BASE_URL` | `https://mari-tattoo-care.vercel.app` (se corrige en el paso 4) |
| `TOKEN_ENCRYPTION_KEY`, `MARI_PANEL_KEY`, `VAPID_PRIVATE_KEY` | las del paso 1 |
| `VAPID_SUBJECT` | `mailto:tu-correo` |

Copia la dirección que asigna Render y comprueba que `/health/database` responda `connected`.

### 4. Vercel

**Add New > Project**, elige este repositorio y, antes de desplegar:

- Nombre: `mari-tattoo-care`
- Root Directory: `frontend`. No cambies los comandos: los define `vercel.json`.
- Variable `API_BASE_URL`: la dirección de Render. Sin ella no compila.

Si Vercel asigna otra dirección, corrige `FRONTEND_BASE_URL` en Render.

### 5. Servidor despierto

No requiere configuración. El plan gratuito de Render se duerme sin visitas y dormido no envía
recordatorios. El cron de Vercel lo despierta entre 8 y 9 a. m. (con un segundo intento a las 10)
y el servidor se visita a sí mismo cada 10 minutos hasta las 9 p. m. De noche duerme, para no
agotar las 750 horas gratis al mes que comparten todos tus servicios.

### 6. En el celular

El enlace de Mari es `https://TU-APP.vercel.app/mari?clave=MARI_PANEL_KEY`. Quien lo tenga ve el
panel: no lo compartas. Si se filtra, cambia `MARI_PANEL_KEY`.

- **Android (Chrome):** toca «Instalar» y activa las notificaciones.
- **iPhone (Safari, iOS 16.4 o superior):** Compartir > «Agregar a inicio», abre la app desde el
  ícono y activa las notificaciones.

## Pruebas

```bash
cd backend
pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql://... python -m pytest   # base vacía: las pruebas borran datos
```
