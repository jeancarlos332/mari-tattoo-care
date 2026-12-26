const formatter = new Intl.DateTimeFormat('es-CO', {
  dateStyle: 'medium',
  timeZone: 'America/Bogota',
});

export function formatDate(date: string): string {
  return formatter.format(new Date(date));
}

/** Fecha sin hora (AAAA-MM-DD). */
export function formatDay(day: string): string {
  return formatDate(`${day}T12:00:00-05:00`);
}
