import { Component, computed, inject, input, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { isAppleMobile } from '../core/platform';
import { DailyLog, TattooSessionService } from '../core/services/tattoo-session.service';

/** Guarda en el dispositivo todas las fotos del seguimiento. */
@Component({
  selector: 'app-save-photos',
  template: `
    @if (saved().length) {
      <button type="button" [disabled]="loading()" (click)="files().length ? share() : prepare()">
        @if (loading()) {
          Preparando {{ progress() }} de {{ saved().length }}...
        } @else if (files().length) {
          Listo: toca para guardarlas
        } @else {
          Guardar todas las fotos ({{ saved().length }})
        }
      </button>
      @if (message()) {
        <p role="status">{{ message() }}</p>
      }
    }
  `,
  styles: `
    :host {
      display: block;
    }
    button {
      width: 100%;
      min-height: 46px;
      border: 1px solid #a65377;
      border-radius: 11px;
      padding: 11px 16px;
      background: #fff;
      color: #8f4163;
      font-weight: 700;
    }
    button:disabled {
      opacity: 0.6;
    }
    p {
      margin: 8px 0 0;
      color: #665c64;
      font-size: 0.88rem;
    }
  `,
})
export class SavePhotosComponent {
  private readonly api = inject(TattooSessionService);

  readonly logs = input.required<DailyLog[]>();
  readonly sessionId = input<string>();

  readonly saved = computed(() => this.logs().filter((log) => log.photo_id));
  readonly loading = signal(false);
  readonly progress = signal(0);
  readonly files = signal<File[]>([]);
  readonly message = signal('');

  async prepare(): Promise<void> {
    this.loading.set(true);
    this.message.set('');
    this.progress.set(0);

    try {
      const files: File[] = [];
      for (const log of this.saved()) {
        this.progress.update((value) => value + 1);
        const blob = await firstValueFrom(this.api.getPhoto(log.photo_id!, this.sessionId()));
        const day = String(log.day_number).padStart(2, '0');
        const extension =
          blob.type === 'image/png' ? 'png' : blob.type === 'image/webp' ? 'webp' : 'jpg';
        files.push(new File([blob], `tatuaje-dia-${day}.${extension}`, { type: blob.type }));
      }

      // El iPhone solo guarda en Fotos desde su menú, y exige otro toque para abrirlo.
      if (isAppleMobile && navigator.canShare?.({ files })) {
        this.files.set(files);
      } else {
        await this.download(files);
        this.message.set(
          'Fotos descargadas. Si el navegador pregunta, permite descargar varios archivos.',
        );
      }
    } catch {
      this.message.set(
        'No se pudieron preparar las fotos. Revisa tu conexión e inténtalo de nuevo.',
      );
    } finally {
      this.loading.set(false);
    }
  }

  async share(): Promise<void> {
    try {
      await navigator.share({ files: this.files() });
      this.files.set([]);
    } catch (error) {
      // Cerrar el menú sin elegir nada no es un fallo.
      if (!(error instanceof DOMException && error.name === 'AbortError')) {
        this.message.set('No se pudo abrir el menú para guardarlas. Inténtalo de nuevo.');
      }
    }
  }

  private async download(files: File[]): Promise<void> {
    for (const file of files) {
      const url = URL.createObjectURL(file);
      const link = document.createElement('a');
      link.href = url;
      link.download = file.name;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
      // Sin pausa, el navegador descarta algunas descargas.
      await new Promise((resolve) => setTimeout(resolve, 300));
    }
  }
}
