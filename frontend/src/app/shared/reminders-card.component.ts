import { Component, OnInit, inject, input, signal } from '@angular/core';
import { SwPush } from '@angular/service-worker';
import { firstValueFrom } from 'rxjs';

import { TattooSessionService } from '../core/services/tattoo-session.service';

type State = 'checking' | 'off' | 'on' | 'blocked' | 'install' | 'unsupported';

/** Activa las notificaciones en este dispositivo. */
@Component({
  selector: 'app-reminders-card',
  template: `
    @switch (state()) {
      @case ('on') {
        <p class="active" role="status">
          ✓ {{ audience() === 'mari' ? 'Avisos activados' : 'Recordatorio diario activado' }} en
          este dispositivo.
          @if (audience() === 'mari') {
            <button class="link" type="button" (click)="test()">Enviar una prueba</button>
          }
        </p>
      }
      @case ('checking') {}
      @default {
        <div class="card">
          <strong>{{
            audience() === 'mari' ? 'Recibe los avisos de revisión' : 'Te recordamos tu foto diaria'
          }}</strong>

          @switch (state()) {
            @case ('off') {
              <p>
                {{
                  audience() === 'mari'
                    ? 'Te avisaremos cuando debas revisar a un cliente.'
                    : 'Recibirás un aviso al día, solo si aún no has subido la foto.'
                }}
              </p>
              <button class="activate" type="button" [disabled]="busy()" (click)="activate()">
                {{ busy() ? 'Activando...' : 'Activar notificaciones' }}
              </button>
            }
            @case ('install') {
              <p>En iPhone primero debes instalar la app:</p>
              <ol>
                <li>Abre este enlace en Safari y toca el botón Compartir.</li>
                <li>Elige «Agregar a inicio».</li>
                <li>Abre la app desde el ícono nuevo y activa las notificaciones.</li>
              </ol>
            }
            @case ('blocked') {
              <p>
                Las notificaciones están bloqueadas. Actívalas para esta app en los ajustes de tu
                navegador o celular y vuelve a abrirla.
              </p>
            }
            @case ('unsupported') {
              <p>
                Este navegador no permite notificaciones. Abre el enlace en Chrome (Android) o en
                Safari (iPhone).
              </p>
            }
          }
        </div>
      }
    }
    @if (message()) {
      <p class="message" role="status">{{ message() }}</p>
    }
  `,
  styles: `
    :host {
      display: block;
      margin-bottom: 18px;
      font-size: 0.9rem;
      line-height: 1.6;
    }
    .card {
      border: 1px solid #ecd3de;
      border-radius: 18px;
      padding: 20px;
      background: #faf1f5;
    }
    p,
    ol {
      margin: 6px 0 0;
      color: #665c64;
    }
    ol {
      padding-left: 20px;
    }
    .active {
      margin: 0;
      color: #27643b;
    }
    .activate {
      min-height: 44px;
      margin-top: 14px;
      border: 0;
      border-radius: 11px;
      padding: 11px 18px;
      background: #a65377;
      color: #fff;
      font-weight: 700;
    }
    .activate:disabled {
      opacity: 0.55;
    }
    .link {
      border: 0;
      padding: 4px;
      background: none;
      color: #8f4163;
      font-weight: 700;
      text-decoration: underline;
    }
  `,
})
export class RemindersCardComponent implements OnInit {
  private readonly push = inject(SwPush);
  private readonly api = inject(TattooSessionService);

  readonly audience = input.required<'mari' | 'client'>();
  readonly state = signal<State>('checking');
  readonly busy = signal(false);
  readonly message = signal('');

  async ngOnInit(): Promise<void> {
    const isApple = /iPhone|iPad|iPod/.test(navigator.userAgent) || this.isIpad();
    const installed = matchMedia('(display-mode: standalone)').matches;

    if (isApple && !installed) {
      this.state.set('install');
    } else if (!this.push.isEnabled || !('PushManager' in window)) {
      this.state.set('unsupported');
    } else if (Notification.permission === 'denied') {
      this.state.set('blocked');
    } else if (Notification.permission === 'granted') {
      // Ya dio permiso: se renueva la suscripción por si cambió el enlace.
      try {
        await this.subscribe();
        this.state.set('on');
      } catch {
        this.state.set('off');
      }
    } else {
      this.state.set('off');
    }
  }

  async activate(): Promise<void> {
    this.busy.set(true);
    this.message.set('');

    try {
      await this.subscribe();
      this.state.set('on');
    } catch (error) {
      console.error('No se pudieron activar las notificaciones:', error);
      if (Notification.permission === 'denied') {
        this.state.set('blocked');
      } else {
        this.message.set('No se pudieron activar. Revisa tu conexión e inténtalo de nuevo.');
      }
    } finally {
      this.busy.set(false);
    }
  }

  test(): void {
    this.message.set('');
    this.api.sendTestNotification().subscribe({
      next: () => this.message.set('Aviso enviado. Debe aparecer en unos segundos.'),
      error: () => this.message.set('No se pudo enviar el aviso de prueba.'),
    });
  }

  private async subscribe(): Promise<void> {
    const { public_key: serverPublicKey } = await firstValueFrom(this.api.getPushKey());
    let subscription: PushSubscription;

    try {
      subscription = await this.push.requestSubscription({ serverPublicKey });
    } catch (error) {
      if (!(error instanceof DOMException && error.name === 'InvalidStateError')) {
        throw error;
      }
      // El dispositivo estaba suscrito con una clave anterior del servidor.
      await this.push.unsubscribe();
      subscription = await this.push.requestSubscription({ serverPublicKey });
    }

    await firstValueFrom(this.api.saveSubscription(this.audience(), subscription.toJSON()));
  }

  /** El iPad se identifica como un Mac, pero con pantalla táctil. */
  private isIpad(): boolean {
    return navigator.userAgent.includes('Macintosh') && navigator.maxTouchPoints > 1;
  }
}
