const formatter = new Intl.DateTimeFormat('es-CO', {
  dateStyle: 'medium',
  timeZone: 'America/Bogota',
});

export function formatDate(date: string): string {
  return formatter.format(new Date(date));
}
