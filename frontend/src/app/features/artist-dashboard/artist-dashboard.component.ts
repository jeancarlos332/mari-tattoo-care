import { CommonModule } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute } from '@angular/router';
import QRCode from 'qrcode';
import { forkJoin } from 'rxjs';

import { formatDate, formatDay } from '../../core/format-date';
import { AccessService } from '../../core/services/access.service';
import { whatsappUrl } from '../../core/whatsapp';
import {
  AccessLink,
  Alert,
  DailyLog,
  Message,
  TattooSession,
  TattooSessionService,
} from '../../core/services/tattoo-session.service';
import { InstallCardComponent } from '../../shared/install-card.component';
import { PrivatePhotoComponent } from '../../shared/private-photo.component';
import { RemindersCardComponent } from '../../shared/reminders-card.component';
import { SavePhotosComponent } from '../../shared/save-photos.component';

@Component({
  selector: 'app-artist-dashboard',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    InstallCardComponent,
    PrivatePhotoComponent,
    RemindersCardComponent,
    SavePhotosComponent,
  ],
  templateUrl: './artist-dashboard.component.html',
  styleUrl: './artist-dashboard.component.css',
})
export class ArtistDashboardComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly access = inject(AccessService);
  private readonly api = inject(TattooSessionService);

  readonly formatDate = formatDate;
  readonly formatDay = formatDay;

  readonly hasAccess = signal(true);
  readonly sessions = signal<TattooSession[]>([]);
  readonly loading = signal(true);
  readonly errorMessage = signal('');
  readonly successMessage = signal('');
  readonly actionError = signal('');

  readonly activeCount = computed(() => this.sessions().filter((item) => !item.finished).length);
  readonly reviewCount = computed(
    () => this.sessions().filter((item) => item.review_due || item.needs_attention).length,
  );
  /** Primero quien pidió ayuda y luego los clientes por revisar. */
  readonly orderedSessions = computed(() =>
    [...this.sessions()].sort(
      (a, b) =>
        Number(b.needs_attention) - Number(a.needs_attention) ||
        Number(b.review_due) - Number(a.review_due),
    ),
  );

  // Registrar tatuaje
  readonly showCreateModal = signal(false);
  readonly saving = signal(false);
  readonly saveErrorMessage = signal('');
  today = '';
  clientName = '';
  clientPhone = '';
  tattooDescription = '';
  tattooedAt = '';

  // Evolución
  readonly openedSession = signal<TattooSession | null>(null);
  readonly logs = signal<DailyLog[]>([]);
  readonly messages = signal<Message[]>([]);
  readonly alerts = signal<Alert[]>([]);
  readonly reviewMessage = signal('');
  readonly loadingLogs = signal(false);
  readonly reviewing = signal(false);
  readonly logsError = signal('');

  // QR
  readonly link = signal<AccessLink | null>(null);
  readonly qrCode = signal('');
  readonly qrBusy = signal<string | null>(null);
  readonly qrErrorMessage = signal('');
  readonly copyMessage = signal('');

  // Eliminar
  readonly sessionToDelete = signal<TattooSession | null>(null);
  readonly deleting = signal(false);
  readonly deleteErrorMessage = signal('');

  ngOnInit(): void {
    const params = this.route.snapshot.queryParamMap;
    this.access.remember('mari', params.get('clave'));

    if (!this.access.get('mari')) {
      this.hasAccess.set(false);
      return;
    }

    this.loadSessions(params.get('sesion'));
  }

  /** `openId`: seguimiento que se abre al llegar desde una notificación. */
  loadSessions(openId: string | null = null): void {
    this.loading.set(true);
    this.errorMessage.set('');

    this.api.getSessions().subscribe({
      next: (sessions) => {
        this.sessions.set(sessions);
        this.loading.set(false);

        const target = sessions.find((item) => item.session_id === openId);
        if (target) {
          this.openLogs(target);
        }
      },
      error: (error: HttpErrorResponse) => {
        if (error.status === 401) {
          this.access.forget('mari');
          this.hasAccess.set(false);
        } else {
          this.errorMessage.set(
            'No fue posible cargar los seguimientos. Revisa la conexión e inténtalo nuevamente.',
          );
        }
        this.loading.set(false);
      },
    });
  }

  // Registrar tatuaje

  openCreateModal(): void {
    // Formato AAAA-MM-DD en la hora de Mari.
    this.today = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Bogota' }).format();
    this.clientName = '';
    this.clientPhone = '';
    this.tattooDescription = '';
    this.tattooedAt = this.today;
    this.saveErrorMessage.set('');
    this.showCreateModal.set(true);
  }

  closeCreateModal(): void {
    if (!this.saving()) {
      this.showCreateModal.set(false);
    }
  }

  createSession(): void {
    const name = this.clientName.trim();

    if (this.saving()) {
      return;
    }
    if (name.length < 2 || !this.tattooedAt || this.tattooedAt > this.today) {
      this.saveErrorMessage.set('Revisa el nombre y la fecha: no puede ser una fecha futura.');
      return;
    }

    this.saving.set(true);
    this.saveErrorMessage.set('');
    this.successMessage.set('');

    this.api
      .createSession({
        client_name: name,
        client_phone: this.clientPhone.trim() || null,
        tattoo_description: this.tattooDescription.trim() || null,
        tattooed_at: `${this.tattooedAt}T12:00:00-05:00`,
        follow_up_days: 30,
      })
      .subscribe({
        next: (link) => {
          this.saving.set(false);
          this.showCreateModal.set(false);
          this.successMessage.set('Tatuaje registrado correctamente.');
          this.showQr(link);
          this.loadSessions();
        },
        error: () => {
          this.saving.set(false);
          this.saveErrorMessage.set(
            'No fue posible guardar el tatuaje. Revisa la conexión e inténtalo nuevamente.',
          );
        },
      });
  }

  // Evolución

  openLogs(session: TattooSession): void {
    this.openedSession.set(session);
    this.logs.set([]);
    this.messages.set([]);
    this.alerts.set([]);
    this.reviewMessage.set('');
    this.logsError.set('');
    this.loadingLogs.set(true);

    forkJoin({
      logs: this.api.getLogs(session.session_id),
      messages: this.api.getMessages(session.session_id),
      alerts: this.api.getAlerts(session.session_id),
    }).subscribe({
      next: ({ logs, messages, alerts }) => {
        if (this.openedSession() === session) {
          this.logs.set(logs);
          this.messages.set(messages);
          this.alerts.set(alerts);
          this.loadingLogs.set(false);
        }
      },
      error: () => {
        if (this.openedSession() === session) {
          this.logsError.set('No fue posible cargar las fotos. Inténtalo nuevamente.');
          this.loadingLogs.set(false);
        }
      },
    });
  }

  chatUrl(session: TattooSession): string | null {
    return whatsappUrl(session.client_phone, `Hola, ${session.client_name}. Soy Mari.`);
  }

  /** Chat con el enlace del cliente ya escrito. */
  shareLinkUrl(link: AccessLink): string | null {
    const session = this.sessions().find((item) => item.session_id === link.session_id);
    return whatsappUrl(
      session?.client_phone ?? null,
      `Hola, ${link.client_name}. Soy Mari. Este es tu enlace privado para el seguimiento de tu tatuaje: ${link.access_url}`,
    );
  }

  closeLogs(): void {
    if (!this.reviewing()) {
      this.openedSession.set(null);
    }
  }

  markReviewed(session: TattooSession): void {
    if (this.reviewing()) {
      return;
    }

    this.reviewing.set(true);
    this.logsError.set('');

    this.api.markReviewed(session.session_id, this.reviewMessage().trim()).subscribe({
      next: ({ client_notified }) => {
        this.reviewing.set(false);
        this.closeLogs();
        this.successMessage.set(
          client_notified === null
            ? `Revisaste el tatuaje de ${session.client_name}.`
            : client_notified
              ? `Tu mensaje llegó como notificación a ${session.client_name}.`
              : `Tu mensaje quedó guardado, pero ${session.client_name} no tiene notificaciones activas. Lo verá al abrir la app.`,
        );
        this.loadSessions();
      },
      error: () => {
        this.reviewing.set(false);
        this.logsError.set('No se pudo guardar la revisión. Inténtalo nuevamente.');
      },
    });
  }

  // QR

  openSessionQr(session: TattooSession): void {
    this.requestLink(session.session_id, false);
  }

  regenerateLink(): void {
    const link = this.link();

    if (
      link &&
      window.confirm(
        `¿Crear un enlace nuevo para ${link.client_name}? El anterior dejará de funcionar y tendrá que activar de nuevo sus recordatorios.`,
      )
    ) {
      this.requestLink(link.session_id, true);
    }
  }

  closeQrModal(): void {
    this.link.set(null);
  }

  async copyAccessLink(): Promise<void> {
    try {
      await navigator.clipboard.writeText(this.link()!.access_url);
      this.copyMessage.set('Enlace copiado correctamente.');
    } catch {
      this.copyMessage.set('No se pudo copiar. Selecciona el enlace y cópialo manualmente.');
    }
  }

  private requestLink(sessionId: string, regenerate: boolean): void {
    if (this.qrBusy()) {
      return;
    }

    this.qrBusy.set(sessionId);
    this.actionError.set('');
    this.qrErrorMessage.set('');

    const request = regenerate
      ? this.api.regenerateAccessLink(sessionId)
      : this.api.getAccessLink(sessionId);

    request.subscribe({
      next: (link) => {
        this.qrBusy.set(null);
        this.showQr(link);
      },
      error: () => {
        this.qrBusy.set(null);
        const message = 'No fue posible obtener el enlace. Inténtalo nuevamente.';
        if (regenerate) {
          this.qrErrorMessage.set(message);
        } else {
          this.actionError.set(message);
        }
      },
    });
  }

  private async showQr(link: AccessLink): Promise<void> {
    this.link.set(link);
    this.qrCode.set('');
    this.qrErrorMessage.set('');
    this.copyMessage.set('');

    try {
      const image = await QRCode.toDataURL(link.access_url, { width: 300, margin: 2 });
      if (this.link() === link) {
        this.qrCode.set(image);
      }
    } catch {
      this.qrErrorMessage.set('No fue posible generar el QR. Puedes copiar el enlace.');
    }
  }

  // Eliminar

  requestDeleteSession(session: TattooSession): void {
    this.deleteErrorMessage.set('');
    this.sessionToDelete.set(session);
  }

  cancelDeleteSession(): void {
    if (!this.deleting()) {
      this.sessionToDelete.set(null);
    }
  }

  confirmDeleteSession(): void {
    const session = this.sessionToDelete();

    if (!session || this.deleting()) {
      return;
    }

    this.deleting.set(true);
    this.deleteErrorMessage.set('');

    this.api.deleteSession(session.session_id).subscribe({
      next: () => {
        this.sessions.update((items) =>
          items.filter((item) => item.session_id !== session.session_id),
        );
        this.deleting.set(false);
        this.sessionToDelete.set(null);
        this.successMessage.set('Seguimiento eliminado correctamente.');
      },
      error: () => {
        this.deleting.set(false);
        this.deleteErrorMessage.set(
          'No fue posible eliminar el seguimiento. Inténtalo nuevamente.',
        );
      },
    });
  }
}
