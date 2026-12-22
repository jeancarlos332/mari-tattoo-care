import { bootstrapApplication } from '@angular/platform-browser';
import { appConfig } from './app/app.config';
import { App } from './app/app';
import { apiUrl } from './app/core/api-url';

// La app instalada debe abrir el enlace privado de esta persona.
const manifest = document.createElement('link');
manifest.rel = 'manifest';
manifest.href = `${apiUrl}/manifest${location.search}`;
document.head.appendChild(manifest);

bootstrapApplication(App, appConfig)
  .catch((err) => console.error(err));
