import { signal } from '@angular/core';

import { apiUrl } from './api-url';

interface InstallEvent extends Event {
  prompt(): Promise<unknown>;
}

/** Aviso de instalación de Android y Chrome. En iPhone no existe. */
export const installEvent = signal<InstallEvent | null>(null);

/** Se llama antes de arrancar la app: el aviso puede llegar muy pronto. */
export function setUpInstall(): void {
  addEventListener('beforeinstallprompt', (event) => {
    event.preventDefault();
    installEvent.set(event as InstallEvent);
  });
  addEventListener('appinstalled', () => installEvent.set(null));

  const link = document.createElement('link');
  link.rel = 'manifest';
  link.href = `${apiUrl}/manifest?${privateLinkParams()}`;
  document.head.appendChild(link);
}

/** La app instalada debe abrir el enlace privado de esta persona. */
function privateLinkParams(): URLSearchParams {
  const query = new URLSearchParams(location.search);
  const isMari = location.pathname.startsWith('/mari');
  const [name, storageKey] = isMari ? ['clave', 'acceso-mari'] : ['token', 'acceso-client'];

  let value = query.get(name);
  try {
    value ||= localStorage.getItem(storageKey);
  } catch {
    // Sin almacenamiento: solo sirve el enlace de la dirección.
  }
  return new URLSearchParams(value ? { [name]: value } : {});
}
