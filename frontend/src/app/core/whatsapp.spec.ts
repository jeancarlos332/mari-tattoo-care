import { whatsappUrl } from './whatsapp';

describe('whatsappUrl', () => {
  it('agrega el indicativo de Colombia', () => {
    const url = 'https://wa.me/573001234567?text=Hola%20Ana';
    expect(whatsappUrl('300 123 4567', 'Hola Ana')).toBe(url);
    expect(whatsappUrl('+57 (300) 123-4567', 'Hola Ana')).toBe(url);
  });

  it('respeta otros países y descarta números incompletos', () => {
    expect(whatsappUrl('+34 612 345 678', '')).toBe('https://wa.me/34612345678?text=');
    expect(whatsappUrl('12345', '')).toBeNull();
    expect(whatsappUrl(null, '')).toBeNull();
  });
});
