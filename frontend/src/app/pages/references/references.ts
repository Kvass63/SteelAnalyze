import { Component, OnInit, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatSelectModule } from '@angular/material/select';
import { Api, DefectClass, Reference } from '../../services/api';
import { Auth } from '../../services/auth';

@Component({
  imports: [DatePipe, FormsModule, RouterLink, MatButtonModule, MatFormFieldModule, MatSelectModule],
  selector: 'app-references',
  styleUrl: './references.scss',
  templateUrl: './references.html',
})
export class References implements OnInit {
  private api = inject(Api);
  auth = inject(Auth);

  references = signal<Reference[]>([]);
  classes = signal<DefectClass[]>([]);
  error = signal('');
  loading = signal(true);
  shown = signal(50);
  defectClassId = '';

  ngOnInit() {
    this.load();

    this.api.getClasses().subscribe({
      next: (list) => this.classes.set(list),
      error: (err) => this.error.set(this.api.handleError(err))
    });
  }

  load() {
    this.error.set('');
    this.loading.set(true);
    this.shown.set(50);

    this.api.getReferences(this.defectClassId).subscribe({
      next: (list) => {
        this.references.set(list.reverse());
        this.loading.set(false);
      },
      error: (err) => {
        this.references.set([]);
        this.error.set(this.api.handleError(err));
        this.loading.set(false);
      }
    });
  }

  showMore() {
    this.shown.set(this.shown() + 50);
  }
}
