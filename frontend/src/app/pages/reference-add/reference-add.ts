import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { Router, RouterLink } from '@angular/router';
import { Api, DefectClass, ReferenceImportResult } from '../../services/api';

@Component({
  imports: [FormsModule, RouterLink, MatButtonModule, MatCardModule, MatFormFieldModule, MatInputModule, MatSelectModule],
  selector: 'app-reference-add',
  styleUrl: './reference-add.scss',
  templateUrl: './reference-add.html',
})
export class ReferenceAdd implements OnInit {
  private api = inject(Api);
  private router = inject(Router);

  classes = signal<DefectClass[]>([]);

  file: File | null = null;
  defectClassId = 0;
  sending = signal(false);
  error = signal('');

  folder = '';
  importing = signal(false);
  importError = signal('');
  importResult = signal<ReferenceImportResult | null>(null);

  ngOnInit() {
    this.api.getClasses().subscribe({
      next: (list) => this.classes.set(list),
      error: (err) => this.error.set(this.api.handleError(err))
    });
  }

  onFileSelected(event: Event) {
    const input = event.target as HTMLInputElement;
    this.file = input.files?.[0] ?? null;
    this.error.set('');
  }

  send() {
    if (!this.file) {
      return;
    }

    this.error.set('');
    this.sending.set(true);

    this.api.createReference(this.file, this.defectClassId).subscribe({
      next: (item) => this.router.navigateByUrl('/references/' + item.id),
      error: (err) => {
        this.error.set(this.api.handleError(err));
        this.sending.set(false);
      }
    });
  }

  importFolder() {
    this.importError.set('');
    this.importResult.set(null);
    this.importing.set(true);

    this.api.importReferences(this.folder.trim()).subscribe({
      next: (result) => {
        this.importResult.set(result);
        this.importing.set(false);
      },
      error: (err) => {
        this.importError.set(this.api.handleError(err));
        this.importing.set(false);
      }
    });
  }
}
