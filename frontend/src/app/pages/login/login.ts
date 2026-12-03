import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatButtonModule } from '@angular/material/button';
import { Auth } from '../../services/auth';

@Component({
  imports: [FormsModule, MatCardModule, MatFormFieldModule, MatInputModule, MatButtonModule],
  selector: 'app-login',
  styleUrl: './login.scss',
  templateUrl: './login.html',
})
export class Login {
  private auth = inject(Auth);
  private router = inject(Router);
  
  username = '';
  password = '';
  error = signal('');
  loading = signal(false);

  async submit() {
    this.error.set('');
    this.loading.set(true);

    try {
      const user = await this.auth.login(this.username, this.password);
      this.auth.saveUser(user);
      this.router.navigateByUrl('/inspect');
    } catch (err: any) {
      this.loading.set(false);
      this.error.set(err.status === 401 ? 'Неверный логин или пароль' : 'Сервер недоступен');
    }
  }
}
