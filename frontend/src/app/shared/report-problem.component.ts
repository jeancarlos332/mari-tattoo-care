import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, inject, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { formatDate } from '../core/format-date';
import { Alert, TattooSessionService } from '../core/services/tattoo-session.service';

/** «Algo no va bien»: el cliente avisa a Mari en el momento. */
@Component({
  selector: 'app-report-problem',
  imports: [FormsModule],
  template: `
    @if (result()) {
      <p class="result" role="status">{{ result() }}</p>
    } @else if (pending(); as alert) {
      <p class="result">Le avisaste a Mari el {{ formatDate(alert.created_at) }}.</p>
    }

    @if (open()) {
      <label for="problem">Cuéntale a Mari qué notas</label>
      <textarea
        id="problem"
        rows="3"
        maxlength="1000"
        placeholder="Ej.: Desde anoche está muy rojo y me duele más."
        [disabled]="sending()"
        [ngModel]="text()"
        (ngModelChange)="text.set($event)"
      ></textarea>
      <div class="actions">
        <button class="send" type="button" [disabled]="!valid() || sending()" (click)="send()">
          {{ sending() ? 'Avisando...' : 'Avisar a Mari' }}
        </button>
        <button type="button" [disabled]="sending()" (click)="open.set(false)">Cancelar</button>
      </div>
    } @else {
      <button type="button" (click)="start()">
        {{ pending() ? 'Enviar otro aviso' : 'Algo no va bien' }}
      </button>
    }

    @if (error()) {
      <p class="error" role="alert">{{ error() }}</p>
    }
  `,
  styles: `
    :host {
      display: block;
      margin-top: 16px;
      font-size: 0.95rem;
    }
    label {
      display: block;
      margin-bottom: 8px;
      font-weight: 700;
    }
    textarea {
      width: 100%;
      border: 1px solid #decbd3;
      border-radius: 11px;
      padding: 12px;
      background: #fff;
      color: inherit;
      font: inherit;
      resize: vertical;
    }
    button {
      min-height: 46px;
      border: 1px solid #b3403f;
      border-radius: 11px;
      padding: 11px 18px;
      background: #fff;
      color: #9b2f2e;
      font-weight: 700;
    }
    button.send {
      background: #b3403f;
      color: #fff;
    }
    button:disabled {
      opacity: 0.55;
    }
    .actions {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 10px;
    }
    p {
      margin: 0 0 12px;
      font-size: 0.95rem;
      line-height: 1.6;
    }
    .error {
      margin: 12px 0 0;
      color: #9b2f2e;
    }
  `,
})
export class ReportProblemComponent {
  private readonly api = inject(TattooSessionService);

  readonly formatDate = formatDate;
  readonly alerts = input.required<Alert[]>();
  readonly alertsChange = output<Alert[]>();

  readonly open = signal(false);
  readonly text = signal('');
  readonly sending = signal(false);
  readonly result = signal('');
  readonly error = signal('');

  readonly valid = computed(() => this.text().trim().length >= 3);
  readonly pending = computed(() => this.alerts().find((alert) => !alert.resolved_at) ?? null);

  start(): void {
    this.result.set('');
    this.error.set('');
    this.open.set(true);
  }

  send(): void {
    if (!this.valid() || this.sending()) {
      return;
    }

    this.sending.set(true);
    this.error.set('');

    this.api.reportProblem(this.text().trim()).subscribe({
      next: ({ mari_notified, alerts }) => {
        this.sending.set(false);
        this.open.set(false);
        this.text.set('');
        this.result.set(
          mari_notified
            ? 'Mari recibió tu aviso. Si empeora o tienes fiebre, ve al médico sin esperar su respuesta.'
            : 'Tu aviso quedó guardado, pero no pudimos notificar a Mari ahora. Escríbele o llámala, y si empeora ve al médico.',
        );
        this.alertsChange.emit(alerts);
      },
      error: (error: HttpErrorResponse) => {
        this.sending.set(false);
        this.error.set(
          error.status === 429
            ? 'Ya enviaste varios avisos hoy. Escríbele o llama a Mari, y si empeora ve al médico.'
            : 'No se pudo enviar el aviso. Escríbele o llama a Mari, o inténtalo de nuevo.',
        );
      },
    });
  }
}
