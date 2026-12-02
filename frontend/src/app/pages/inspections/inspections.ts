import { Component, OnInit, inject, signal } from '@angular/core';
import { Api, Inspection } from '../../services/api';
import { DatePipe } from '@angular/common';

@Component({
  imports: [DatePipe],
  selector: 'app-inspections',
  styleUrl: './inspections.scss',
  templateUrl: './inspections.html',
})
export class Inspections {
  api = inject(Api);

  inspections = signal<Inspection[]>([]);
  error = signal('');
  loading = signal(true);

  ngOnInit() {
    this.api.getInspections().subscribe({
      next: (list) => {
        this.inspections.set(list);
        this.loading.set(false);
      },
      error: (err) => {
        this.error.set(this.api.handleError(err));
        this.loading.set(false);
      }
    });
  }
}
