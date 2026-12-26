// La llama el cron de vercel.json: despierta cada mañana el servidor de Render.
export async function GET() {
  const url = `${process.env.API_BASE_URL.replace(/\/+$/, '')}/health`;

  // Dormido puede tardar cerca de un minuto en responder.
  try {
    const response = await fetch(url, { signal: AbortSignal.timeout(55_000) });
    return Response.json({ awake: response.ok }, { status: response.ok ? 200 : 502 });
  } catch {
    return Response.json({ awake: false }, { status: 504 });
  }
}
