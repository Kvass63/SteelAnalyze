import { Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { Api, Inspection } from '../../services/api';

@Component({
  imports: [MatCardModule, MatButtonModule],
  selector: 'app-inspect',
  styleUrl: './inspect.scss',
  templateUrl: './inspect.html',
})
export class Inspect {
  private api = inject(Api);

  file: File | null = null;
  result = signal<Inspection | null>(null);
  error = signal('');
  sending = signal(false);

  onFileSelected(event: Event) {
    const input = event.target as HTMLInputElement;
    this.file = input.files?.[0] ?? null;
    this.result.set(null);
    this.error.set('');
  }

  send() {
    if (!this.file) {
      return;
    }

    this.error.set('');
    this.result.set(null);
    this.sending.set(true);

    this.api.inspect(this.file).subscribe({
      next: (item) => {
        this.result.set(item);
        this.sending.set(false);
      },
      error: (err) => {
        this.error.set(this.api.handleError(err));
        this.sending.set(false);
      }
    });
  }

  verdictText(verdict: string) {
    if (verdict === 'Rejected') {
      return 'Брак';
    }
    if (verdict === 'AcceptedWithRemark') {
      return 'Годен с замечанием';
    }
    return 'На ручную проверку';
  }

  zoneText(zone: string) {
    if (zone === 'Green') {
      return 'зелёная - сеть уверена';
    }
    if (zone === 'Yellow') {
      return 'жёлтая - есть сомнения';
    }
    return 'красная - сеть не уверена';
  }
}
