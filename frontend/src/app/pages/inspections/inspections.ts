import { Component, OnInit, inject, signal } from '@angular/core';
import { Api, DefectClass, Inspection } from '../../services/api';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';

@Component({
  imports: [DatePipe, FormsModule, RouterLink, MatButtonModule, MatFormFieldModule, MatInputModule, MatSelectModule],
  selector: 'app-inspections',
  styleUrl: './inspections.scss',
  templateUrl: './inspections.html',
})
export class Inspections implements OnInit {
  api = inject(Api);

  inspections = signal<Inspection[]>([]);
  error = signal('');
  loading = signal(true);
  classes = signal<DefectClass[]>([]);

  from = '';
  to = '';
  defectClassId = '';
  verdict = '';

  ngOnInit() {
    this.load();

    this.api.getClasses().subscribe({
      next: (list) => this.classes.set(list.filter(item => item.code !== 'foreign')),
      error: (err) => this.error.set(this.api.handleError(err))
    });
  }

  load() {
    this.error.set('');
    this.loading.set(true);

    const filter = {
      from: this.from,
      to: this.to,
      defectClassId: this.defectClassId,
      verdict: this.verdict
    };

    this.api.getInspections(filter).subscribe({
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

  reset() {
    this.from = '';
    this.to = '';
    this.defectClassId = '';
    this.verdict = '';
    this.load();
  }
}
