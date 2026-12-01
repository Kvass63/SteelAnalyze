import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Api } from '../../services/api';

@Component({
  imports: [FormsModule, RouterLink, MatCardModule, MatFormFieldModule, MatInputModule, MatButtonModule],
  selector: 'app-class-form',
  styleUrl: './class-form.scss',
  templateUrl: './class-form.html',
})
export class ClassForm implements OnInit {
  private api = inject(Api);
  private router = inject(Router);
  private route = inject(ActivatedRoute);

  id = Number(this.route.snapshot.paramMap.get('id'));
  code = '';
  name = '';
  description = '';
  severityLevel = 5;
  error = signal('');
  saving = signal(false);
  loading = signal(false);

  ngOnInit() {
    if (this.id) {
      this.loading.set(true);
      this.api.getClass(this.id).subscribe({
        next: (item) => {
          this.code = item.code;
          this.name = item.name;
          this.description = item.description;
          this.severityLevel = item.severityLevel;
          this.loading.set(false);
        },
        error: (err) => {
          this.loading.set(false);
          this.error.set(this.api.handleError(err));
        }
      })
    }
  }

  save() {
    this.error.set('');
    this.saving.set(true);

    const input = {
      code: this.code,
      name: this.name,
      description: this.description,
      severityLevel: this.severityLevel
    };

    const request = this.id
    ? this.api.updateClass(this.id, input)
    : this.api.createClass(input);

    request.subscribe({
      next: () => this.router.navigateByUrl('/classes'),
      error: (err) => {
        this.saving.set(false);
        this.error.set(this.api.handleError(err));
      }
    });
  }
}
