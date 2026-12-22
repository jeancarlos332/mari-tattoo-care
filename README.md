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

El backend también sirve la app web: basta **un solo servicio** con HTTPS.

- Compilar: `cd frontend && npm ci && npm run build && cd ../backend && pip install -r requirements.txt`
- Iniciar: `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Variables: las de `backend/.env.example`, con `ENVIRONMENT=production` y
  `FRONTEND_BASE_URL` con la dirección pública.

El enlace de Mari es `https://TU-DOMINIO/mari?clave=MARI_PANEL_KEY`. Quien lo tenga ve el panel:
no lo compartas. Si se filtra, cambia `MARI_PANEL_KEY`.

**El servidor debe estar despierto para enviar recordatorios.** Si tu plan lo duerme por
inactividad, usa un monitor que visite `https://TU-DOMINIO/health` cada 10 minutos.

En **iPhone** las notificaciones exigen iOS 16.4 o superior e instalar la app («Agregar a
inicio»); la propia app muestra los pasos.

## Pruebas

```bash
cd backend
pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql://... python -m pytest   # base vacía: las pruebas borran datos
```
