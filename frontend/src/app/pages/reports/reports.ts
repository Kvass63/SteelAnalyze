import { Component, OnInit, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { forkJoin } from 'rxjs';
import { Api, DefectsByClassRow, OperatorActivityRow, ReferenceCoverageRow, VerdictsByDayRow } from '../../services/api';
import { Auth } from '../../services/auth';

@Component({
  imports: [DatePipe, FormsModule, MatButtonModule, MatCardModule, MatFormFieldModule, MatInputModule],
  selector: 'app-reports',
  styleUrl: './reports.scss',
  templateUrl: './reports.html',
})
export class Reports implements OnInit {
  private api = inject(Api);
  auth = inject(Auth);

  from = '';
  to = '';

  defects = signal<DefectsByClassRow[]>([]);
  days = signal<VerdictsByDayRow[]>([]);
  operators = signal<OperatorActivityRow[]>([]);
  coverage = signal<ReferenceCoverageRow[]>([]);
  totals = signal({ total: 0, rejected: 0, accepted: 0, awaiting: 0 });
  maxDefects = 0;
  maxDay = 0;
  error = signal('');
  loading = signal(true);

  ngOnInit() {
    this.load();

    if (this.auth.isAdmin()) {
      this.api.getReferenceCoverage().subscribe({
        next: (rows) => this.coverage.set(rows),
        error: (err) => this.error.set(this.api.handleError(err))
      });
    }
  }

  load() {
    this.error.set('');
    this.loading.set(true);

    forkJoin({
      defects: this.api.getDefectsByClass(this.from, this.to),
      days: this.api.getVerdictsByDay(this.from, this.to),
      operators: this.api.getOperatorActivity(this.from, this.to)
    }).subscribe({
      next: (result) => {
        this.maxDefects = Math.max(...result.defects.map(row => row.count));
        this.maxDay = Math.max(...result.days.map(row => row.total));
        this.countTotals(result.days);
        this.defects.set(result.defects);
        this.days.set(result.days);
        this.operators.set(result.operators);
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
    this.load();
  }

  private countTotals(days: VerdictsByDayRow[]) {
    const totals = { total: 0, rejected: 0, accepted: 0, awaiting: 0 };

    for (const day of days) {
      totals.total += day.total;
      totals.rejected += day.rejected;
      totals.accepted += day.acceptedWithRemark;
      totals.awaiting += day.awaitingReview;
    }

    this.totals.set(totals);
  }
}
