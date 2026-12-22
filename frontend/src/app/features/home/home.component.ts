import { Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';

import { AccessService } from '../../core/services/access.service';

@Component({
  selector: 'app-home',
  standalone: true,
  imports: [RouterLink],
  templateUrl: './home.component.html',
})
export class HomeComponent {
  private readonly access = inject(AccessService);

  readonly isClient = !!this.access.get('client');
  readonly isMari = !!this.access.get('mari');
}
