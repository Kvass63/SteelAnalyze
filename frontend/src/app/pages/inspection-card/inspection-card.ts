import { Component, OnDestroy, OnInit, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Api, Inspection } from '../../services/api';
import { Auth } from '../../services/auth';

@Component({
  imports: [DatePipe, FormsModule, RouterLink, MatButtonModule, MatCardModule, MatFormFieldModule, MatInputModule],
  selector: 'app-inspection-card',
  styleUrl: './inspection-card.scss',
  templateUrl: './inspection-card.html',
})
export class InspectionCard implements OnInit, OnDestroy {
  api = inject(Api);
  auth = inject(Auth);
  private router = inject(Router);
  private route = inject(ActivatedRoute);

  id = Number(this.route.snapshot.paramMap.get('id'));
  item = signal<Inspection | null>(null);
  imageUrl = signal('');
  imageError = signal(false);
  error = signal('');
  sending = signal(false);
  comment = '';

  ngOnInit() {
    this.loadItem();
    this.loadImage();
  }

  ngOnDestroy() {
    URL.revokeObjectURL(this.imageUrl());
  }

  loadItem() {
    this.api.getInspection(this.id).subscribe({
      next: (item) => {
        this.item.set(item);
        this.sending.set(false);
      },
      error: (err) => this.showError(err)
    });
  }

  loadImage() {
    this.api.getInspectionImage(this.id).subscribe({
      next: (blob) => this.imageUrl.set(URL.createObjectURL(blob)),
      error: () => this.imageError.set(true)
    });
  }

  review(finalVerdict: string) {
    this.error.set('');
    this.sending.set(true);

    this.api.reviewInspection(this.id, finalVerdict, this.comment.trim()).subscribe({
      next: () => this.loadItem(),
      error: (err) => this.showError(err)
    });
  }

  deleteItem() {
    if (!window.confirm('Удалить запись вместе со снимком?')) {
      return;
    }

    this.error.set('');
    this.sending.set(true);

    this.api.deleteInspection(this.id).subscribe({
      next: () => this.router.navigateByUrl('/inspections'),
      error: (err) => this.showError(err)
    });
  }

  private showError(err: any) {
    this.error.set(this.api.handleError(err));
    this.sending.set(false);
  }
}
