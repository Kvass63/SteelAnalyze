import { Service, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Router } from '@angular/router';
import { firstValueFrom } from 'rxjs';

export interface LoginResponse {
    token: string;
    username: string;
    role: string;
}

export interface PublicKeyResponse {
    key: string;
}

@Service()
export class Auth {
    private http = inject(HttpClient);
    private router = inject(Router);

    user = signal<LoginResponse | null>(this.loadUser());

    async login(username: string, password: string) {
        const response = await firstValueFrom(this.http.get<PublicKeyResponse>('/api/auth/public-key'));
        const encrypted = await this.encrypt(password, response.key);
        return firstValueFrom(this.http.post<LoginResponse>('/api/auth/login', {username, password: encrypted}));
    }

    saveUser(user: LoginResponse) {
        localStorage.setItem('user', JSON.stringify(user))
        this.user.set(user);
    }

    logout() {
        localStorage.removeItem('user');
        this.user.set(null);
        this.router.navigateByUrl('/login');
    }

    isAdmin() {
        return this.user()?.role === 'Admin';
    }
    
    private async encrypt(password: string, keyBase64: string) {
        const keyBytes = Uint8Array.from(atob(keyBase64), c => c.charCodeAt(0));
        const key = await crypto.subtle.importKey('spki', keyBytes, { name: 'RSA-OAEP', hash: 'SHA-256' }, false, ['encrypt']);
        const data = new TextEncoder().encode(password);
        const encrypted = await crypto.subtle.encrypt({ name: 'RSA-OAEP' }, key, data);
        return btoa(String.fromCharCode(...new Uint8Array(encrypted)));
    }

    private loadUser(): LoginResponse | null {
        const text = localStorage.getItem('user');
        return text ? JSON.parse(text) : null
    }
}
