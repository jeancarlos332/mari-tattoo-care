import { Injectable } from '@angular/core';

type AccessKind = 'mari' | 'client';

/** Recuerda en este dispositivo el enlace privado con el que se entró. */
@Injectable({ providedIn: 'root' })
export class AccessService {
  private readonly values: Record<AccessKind, string> = {
    mari: this.read('mari'),
    client: this.read('client'),
  };

  get(kind: AccessKind): string {
    return this.values[kind];
  }

  /** Usa el valor del enlace, si trae uno, y devuelve el vigente. */
  remember(kind: AccessKind, value: string | null): string {
    if (value) {
      this.values[kind] = value;
      try {
        localStorage.setItem(`acceso-${kind}`, value);
      } catch {
        // Sin almacenamiento: el enlace funciona igual en esta visita.
      }
    }
    return this.values[kind];
  }

  forget(kind: AccessKind): void {
    this.values[kind] = '';
    try {
      localStorage.removeItem(`acceso-${kind}`);
    } catch {
      // Nada que borrar.
    }
  }

  private read(kind: AccessKind): string {
    try {
      return localStorage.getItem(`acceso-${kind}`) ?? '';
    } catch {
      return '';
    }
  }
}
