/** La reemplaza la compilación (ver vercel.json). Vacía: misma dirección que la app. */
declare const API_BASE_URL: string;

export const apiUrl = `${API_BASE_URL.replace(/\/+$/, '')}/api`;
