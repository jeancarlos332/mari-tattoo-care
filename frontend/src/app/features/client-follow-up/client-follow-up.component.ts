import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnDestroy, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';

import { formatDate, formatDay } from '../../core/format-date';
import { AccessService } from '../../core/services/access.service';
import { Alert, FollowUp, TattooSessionService } from '../../core/services/tattoo-session.service';
import { shrinkPhoto } from '../../core/shrink-photo';
import { InstallCardComponent } from '../../shared/install-card.component';
import { PrivatePhotoComponent } from '../../shared/private-photo.component';
import { RemindersCardComponent } from '../../shared/reminders-card.component';
import { ReportProblemComponent } from '../../shared/report-problem.component';
import { SavePhotosComponent } from '../../shared/save-photos.component';

@Component({
  selector: 'app-client-follow-up',
  standalone: true,
  imports: [
    FormsModule,
    RouterLink,
    InstallCardComponent,
    PrivatePhotoComponent,
    RemindersCardComponent,
    ReportProblemComponent,
    SavePhotosComponent,
  ],
  templateUrl: './client-follow-up.component.html',
  styleUrl: './client-follow-up.component.css',
})
export class ClientFollowUpComponent implements OnInit, OnDestroy {
  private readonly route = inject(ActivatedRoute);
  private readonly access = inject(AccessService);
  private readonly api = inject(TattooSessionService);

  readonly formatDate = formatDate;
  readonly formatDay = formatDay;

  readonly followUp = signal<FollowUp | null>(null);
  readonly loading = signal(true);
  readonly accessError = signal('');

  readonly preview = signal('');
  readonly preparing = signal(false);
  readonly saving = signal(false);
  readonly justSaved = signal(false);
  readonly photoError = signal('');
  readonly observation = signal('');

  readonly todayLog = computed(() => {
    const data = this.followUp();
    return data?.logs.find((log) => log.day_number === data.day_number) ?? null;
  });
  readonly previousLogs = computed(() => {
    const data = this.followUp();
    return data?.logs.filter((log) => log.day_number !== data.day_number) ?? [];
  });

  private photo: Blob | null = null;

  ngOnInit(): void {
    this.access.remember('client', this.route.snapshot.queryParamMap.get('token'));

    if (!this.access.get('client')) {
      this.loading.set(false);
      this.accessError.set('Escanea el QR o abre el enlace que te entregó Mari.');
      return;
    }

    this.api.getFollowUp().subscribe({
      next: (followUp) => {
        this.show(followUp);
        this.loading.set(false);
      },
      error: (error: HttpErrorResponse) => {
        if (error.status === 404) {
          this.access.forget('client');
          this.accessError.set(
            'Este enlace venció o ya no está disponible. Pídele a Mari uno nuevo.',
          );
        } else {
          this.accessError.set(
            'No pudimos cargar tu seguimiento. Comprueba tu conexión e inténtalo de nuevo.',
          );
        }
        this.loading.set(false);
      },
    });
  }

  async onPhotoSelected(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';

    if (!file) {
      return;
    }

    this.photoError.set('');
    this.justSaved.set(false);
    this.preparing.set(true);

    try {
      const photo = await shrinkPhoto(file);
      this.clearPhoto();
      this.photo = photo;
      this.preview.set(URL.createObjectURL(photo));
    } catch {
      this.photoError.set('No pudimos abrir esa imagen. Prueba con otra foto.');
    } finally {
      this.preparing.set(false);
    }
  }

  save(): void {
    if (!this.photo || this.saving()) {
      return;
    }

    this.saving.set(true);
    this.photoError.set('');

    this.api.saveToday(this.photo, this.observation()).subscribe({
      next: (followUp) => {
        this.clearPhoto();
        this.show(followUp);
        this.saving.set(false);
        this.justSaved.set(true);
      },
      error: (error: HttpErrorResponse) => {
        this.photoError.set(
          error.status === 404
            ? 'Tu enlace venció. Pídele a Mari uno nuevo.'
            : error.status === 409
              ? 'Este seguimiento ya terminó.'
              : error.status === 0
                ? 'No hubo conexión con el servidor. Espera un minuto e inténtalo de nuevo.'
                : `No se pudo guardar la foto (error ${error.status}). Inténtalo de nuevo y, si sigue, avísale a Mari.`,
        );
        this.saving.set(false);
      },
    });
  }

  ngOnDestroy(): void {
    this.clearPhoto();
  }

  setAlerts(alerts: Alert[]): void {
    this.followUp.update((data) => data && { ...data, alerts });
  }

  private show(followUp: FollowUp): void {
    this.followUp.set(followUp);
    this.observation.set(this.todayLog()?.observation ?? '');
  }

  clearPhoto(): void {
    if (this.preview()) {
      URL.revokeObjectURL(this.preview());
    }
    this.photo = null;
    this.preview.set('');
  }
}
