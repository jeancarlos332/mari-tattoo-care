/** Enlace a un chat de WhatsApp, o null si el número no sirve. */
export function whatsappUrl(phone: string | null, text: string): string | null {
  let digits = (phone ?? '').replace(/\D/g, '').replace(/^00/, '');

  // Celular de Colombia escrito sin el indicativo.
  if (/^3\d{9}$/.test(digits)) {
    digits = `57${digits}`;
  }

  return /^\d{11,15}$/.test(digits)
    ? `https://wa.me/${digits}?text=${encodeURIComponent(text)}`
    : null;
}
