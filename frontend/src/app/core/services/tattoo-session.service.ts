import { HttpClient, HttpHeaders } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { apiUrl } from '../api-url';
import { AccessService } from './access.service';

export interface TattooSession {
  session_id: string;
  client_name: string;
  client_phone: string | null;
  tattoo_description: string | null;
  tattooed_at: string;
  follow_up_days: number;
  day_number: number;
  finished: boolean;
  photo_count: number;
  last_photo_at: string | null;
  last_reviewed_at: string | null;
  review_due: boolean;
  needs_attention: boolean;
  photos_deleted_on: string;
}

export interface TattooSessionCreate {
  client_name: string;
  client_phone: string | null;
  tattoo_description: string | null;
  tattooed_at: string;
  follow_up_days: number;
}

export interface AccessLink {
  session_id: string;
  client_name: string;
  access_url: string;
  access_expires_at: string;
}

export interface DailyLog {
  day_number: number;
  observation: string | null;
  recorded_at: string;
  photo_id: string | null;
}

export interface Message {
  id: string;
  body: string;
  created_at: string;
}

export interface Alert extends Message {
  resolved_at: string | null;
}

export interface FollowUp {
  client_name: string;
  artist_name: string;
  tattoo_description: string | null;
  tattooed_at: string;
  follow_up_days: number;
  day_number: number;
  finished: boolean;
  logs: DailyLog[];
  messages: Message[];
  alerts: Alert[];
  photos_until: string;
}

@Injectable({ providedIn: 'root' })
export class TattooSessionService {
  private readonly http = inject(HttpClient);
  private readonly access = inject(AccessService);

  private readonly panelUrl = `${apiUrl}/tattoo-sessions`;
  private readonly clientUrl = `${apiUrl}/follow-up`;

  // Panel de Mari

  getSessions(): Observable<TattooSession[]> {
    return this.http.get<TattooSession[]>(this.panelUrl, this.mari());
  }

  createSession(payload: TattooSessionCreate): Observable<AccessLink> {
    return this.http.post<AccessLink>(this.panelUrl, payload, this.mari());
  }

  getAccessLink(sessionId: string): Observable<AccessLink> {
    return this.http.get<AccessLink>(`${this.panelUrl}/${sessionId}/access-link`, this.mari());
  }

  regenerateAccessLink(sessionId: string): Observable<AccessLink> {
    return this.http.post<AccessLink>(
      `${this.panelUrl}/${sessionId}/access-link/regenerate`,
      null,
      this.mari(),
    );
  }

  getLogs(sessionId: string): Observable<DailyLog[]> {
    return this.http.get<DailyLog[]>(`${this.panelUrl}/${sessionId}/logs`, this.mari());
  }

  getMessages(sessionId: string): Observable<Message[]> {
    return this.http.get<Message[]>(`${this.panelUrl}/${sessionId}/messages`, this.mari());
  }

  getAlerts(sessionId: string): Observable<Alert[]> {
    return this.http.get<Alert[]>(`${this.panelUrl}/${sessionId}/alerts`, this.mari());
  }

  /** `client_notified` es null si la revisión no lleva mensaje. */
  markReviewed(
    sessionId: string,
    message: string,
  ): Observable<{ client_notified: boolean | null }> {
    return this.http.post<{ client_notified: boolean | null }>(
      `${this.panelUrl}/${sessionId}/review`,
      { message },
      this.mari(),
    );
  }

  deleteSession(sessionId: string): Observable<void> {
    return this.http.delete<void>(`${this.panelUrl}/${sessionId}`, this.mari());
  }

  sendTestNotification(): Observable<void> {
    return this.http.post<void>(`${this.panelUrl}/test-notification`, null, this.mari());
  }

  // Página del cliente

  getFollowUp(): Observable<FollowUp> {
    return this.http.get<FollowUp>(this.clientUrl, this.client());
  }

  saveToday(photo: Blob, observation: string): Observable<FollowUp> {
    const form = new FormData();
    form.append('photo', photo, 'foto.jpg');
    form.append('observation', observation);
    return this.http.put<FollowUp>(`${this.clientUrl}/today`, form, this.client());
  }

  reportProblem(message: string): Observable<{ mari_notified: boolean; alerts: Alert[] }> {
    return this.http.post<{ mari_notified: boolean; alerts: Alert[] }>(
      `${this.clientUrl}/alert`,
      { message },
      this.client(),
    );
  }

  // Compartido

  /** Con `sessionId` la pide Mari; sin él, el cliente dueño de la foto. */
  getPhoto(photoId: string, sessionId?: string): Observable<Blob> {
    const [url, options] = sessionId
      ? [`${this.panelUrl}/${sessionId}/photos/${photoId}`, this.mari()]
      : [`${this.clientUrl}/photos/${photoId}`, this.client()];
    return this.http.get(url, { ...options, responseType: 'blob' });
  }

  getPushKey(): Observable<{ public_key: string }> {
    return this.http.get<{ public_key: string }>(`${apiUrl}/push/public-key`);
  }

  saveSubscription(
    audience: 'mari' | 'client',
    subscription: PushSubscriptionJSON,
  ): Observable<void> {
    return audience === 'mari'
      ? this.http.post<void>(`${this.panelUrl}/push-subscription`, subscription, this.mari())
      : this.http.post<void>(`${this.clientUrl}/push-subscription`, subscription, this.client());
  }

  private mari(): { headers: HttpHeaders } {
    return { headers: new HttpHeaders({ 'X-Panel-Key': this.access.get('mari') }) };
  }

  private client(): { headers: HttpHeaders } {
    return { headers: new HttpHeaders({ 'X-Follow-Up-Token': this.access.get('client') }) };
  }
}
