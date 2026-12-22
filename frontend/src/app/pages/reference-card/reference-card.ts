import { Component, OnDestroy, OnInit, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatSelectModule } from '@angular/material/select';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Api, DefectClass, Reference } from '../../services/api';
import { Auth } from '../../services/auth';

@Component({
  imports: [DatePipe, FormsModule, RouterLink, MatButtonModule, MatCardModule, MatFormFieldModule, MatSelectModule],
  selector: 'app-reference-card',
  styleUrl: './reference-card.scss',
  templateUrl: './reference-card.html',
})
export class ReferenceCard implements OnInit, OnDestroy {
  private api = inject(Api);
  auth = inject(Auth);
  private router = inject(Router);
  private route = inject(ActivatedRoute);

  id = Number(this.route.snapshot.paramMap.get('id'));
  item = signal<Reference | null>(null);
  classes = signal<DefectClass[]>([]);
  imageUrl = signal('');
  imageError = signal(false);
  error = signal('');
  sending = signal(false);
  defectClassId = 0;

  ngOnInit() {
    this.loadItem();
    this.loadImage();

    if (this.auth.isAdmin()) {
      this.api.getClasses().subscribe({
        next: (list) => this.classes.set(list),
        error: (err) => this.showError(err)
      });
    }
  }

  ngOnDestroy() {
    URL.revokeObjectURL(this.imageUrl());
  }

  loadItem() {
    this.api.getReference(this.id).subscribe({
      next: (item) => {
        this.defectClassId = item.defectClassId;
        this.item.set(item);
        this.sending.set(false);
      },
      error: (err) => this.showError(err)
    });
  }

  loadImage() {
    this.api.getReferenceImage(this.id).subscribe({
      next: (blob) => this.imageUrl.set(URL.createObjectURL(blob)),
      error: () => this.imageError.set(true)
    });
  }

  changeClass() {
    this.error.set('');
    this.sending.set(true);

    this.api.changeReferenceClass(this.id, this.defectClassId).subscribe({
      next: () => this.loadItem(),
      error: (err) => this.showError(err)
    });
  }

  deleteItem() {
    if (!window.confirm('Удалить эталон вместе со снимком?')) {
      return;
    }

    this.error.set('');
    this.sending.set(true);

    this.api.deleteReference(this.id).subscribe({
      next: () => this.router.navigateByUrl('/references'),
      error: (err) => this.showError(err)
    });
  }

  private showError(err: any) {
    this.error.set(this.api.handleError(err));
    this.sending.set(false);
  }
}
