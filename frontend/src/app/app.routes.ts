import { Routes } from '@angular/router';
import { Login } from './pages/login/login';
import { Inspect } from './pages/inspect/inspect';
import { Inspections } from './pages/inspections/inspections';
import { InspectionCard } from './pages/inspection-card/inspection-card';
import { Reports } from './pages/reports/reports';
import { References } from './pages/references/references';
import { ReferenceAdd } from './pages/reference-add/reference-add';
import { ReferenceCard } from './pages/reference-card/reference-card';
import { Classes } from './pages/classes/classes';
import { ClassForm } from './pages/class-form/class-form';
import { NotFound } from './pages/not-found/not-found';
import { authGuard } from './services/auth-guard';

export const routes: Routes = [
    { path: '', redirectTo: 'inspect', pathMatch: 'full' },
    { path: 'login', component: Login },
    { path: 'inspect', component: Inspect, canActivate: [authGuard] },
    { path: 'inspections', component: Inspections, canActivate: [authGuard] },
    { path: 'inspections/:id', component: InspectionCard, canActivate: [authGuard] },
    { path: 'reports', component: Reports, canActivate: [authGuard] },
    { path: 'references', component: References, canActivate: [authGuard] },
    { path: 'references/new', component: ReferenceAdd, canActivate: [authGuard] },
    { path: 'references/:id', component: ReferenceCard, canActivate: [authGuard] },
    { path: 'classes', component: Classes, canActivate: [authGuard] },
    { path: 'classes/new', component: ClassForm, canActivate: [authGuard] },
    { path: 'classes/:id/edit', component: ClassForm, canActivate: [authGuard] },
    { path: '**', component: NotFound },
];
