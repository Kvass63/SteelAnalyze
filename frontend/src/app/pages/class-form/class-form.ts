import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { Router, RouterLink } from '@angular/router';
import { Api } from '../../services/api';

@Component({
  imports: [FormsModule, RouterLink, MatCardModule, MatFormFieldModule, MatInputModule, MatButtonModule],
  selector: 'app-class-form',
  styleUrl: './class-form.scss',
  templateUrl: './class-form.html',
})
export class ClassForm {
  private api = inject(Api);
  private router = inject(Router);

  code = '';
  name = '';
  description = '';
  severityLevel = 5;
  error = signal('');
  saving = signal(false);

  save() {
    this.error.set('');
    this.saving.set(true);

    const input = {
      code: this.code,
      name: this.name,
      description: this.description,
      severityLevel: this.severityLevel
    };

    this.api.createClass(input).subscribe({
      next: () => this.router.navigateByUrl('/classes'),
      error: (err) => {
        this.saving.set(false);
        this.error.set(this.api.handleError(err));
      }
    });
  }
}
