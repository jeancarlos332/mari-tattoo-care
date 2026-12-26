import { Component } from '@angular/core';

import { installEvent } from '../core/install';

/** Botón para instalar en Android. En iPhone los pasos van en los recordatorios. */
@Component({
  selector: 'app-install-card',
  template: `
    @if (event()) {
      <div class="card">
        <span><strong>Instala la app</strong> y ábrela desde tu pantalla de inicio.</span>
        <button type="button" (click)="install()">Instalar</button>
      </div>
    }
  `,
  styles: `
    .card {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      margin-bottom: 18px;
      border: 1px solid #ecd3de;
      border-radius: 18px;
      padding: 14px 20px;
      background: #fff;
      color: #665c64;
      font-size: 0.9rem;
      line-height: 1.5;
    }
    button {
      flex-shrink: 0;
      min-height: 44px;
      border: 1px solid #a65377;
      border-radius: 11px;
      padding: 10px 16px;
      background: #fff;
      color: #8f4163;
      font-weight: 700;
    }
  `,
})
export class InstallCardComponent {
  readonly event = installEvent.asReadonly();

  install(): void {
    // El navegador solo permite usar cada aviso una vez.
    this.event()?.prompt();
    installEvent.set(null);
  }
}
