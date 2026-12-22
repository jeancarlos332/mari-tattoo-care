import { Component, OnDestroy, OnInit, inject, input, signal } from '@angular/core';
import { Subscription } from 'rxjs';

import { TattooSessionService } from '../core/services/tattoo-session.service';

/** Foto privada: se descarga con la clave del enlace, no tiene URL pública. */
@Component({
  selector: 'app-private-photo',
  template: `
    @if (url()) {
      <img [src]="url()" [alt]="alt()" />
    } @else {
      <span>{{ failed() ? 'No se pudo cargar la foto' : 'Cargando foto...' }}</span>
    }
  `,
  styles: `
    :host {
      display: grid;
      min-height: 160px;
      place-items: center;
      overflow: hidden;
      border-radius: 14px;
      background: #f8f1f4;
      color: #756b73;
      font-size: 0.85rem;
    }
    img {
      display: block;
      width: 100%;
      max-height: 480px;
      object-fit: contain;
    }
  `,
})
export class PrivatePhotoComponent implements OnInit, OnDestroy {
  private readonly api = inject(TattooSessionService);
  private request?: Subscription;

  readonly photoId = input.required<string>();
  readonly sessionId = input<string>();
  readonly alt = input('Foto del tatuaje');

  readonly url = signal('');
  readonly failed = signal(false);

  ngOnInit(): void {
    this.request = this.api.getPhoto(this.photoId(), this.sessionId()).subscribe({
      next: (blob) => this.url.set(URL.createObjectURL(blob)),
      error: () => this.failed.set(true),
    });
  }

  ngOnDestroy(): void {
    this.request?.unsubscribe();
    if (this.url()) {
      URL.revokeObjectURL(this.url());
    }
  }
}
