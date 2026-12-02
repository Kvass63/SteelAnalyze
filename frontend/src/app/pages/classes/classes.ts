import { Component, OnInit, inject, signal } from '@angular/core';
import { MatSortModule, Sort } from '@angular/material/sort';
import { Api, DefectClass  } from '../../services/api'
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { FormsModule } from '@angular/forms';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { RouterLink } from '@angular/router';
import { Auth } from '../../services/auth';

@Component({
  imports: [RouterLink, MatSortModule, MatButtonModule, MatCardModule, FormsModule, MatFormFieldModule, MatInputModule, MatCheckboxModule],
  selector: 'app-classes',
  styleUrl: './classes.scss',
  templateUrl: './classes.html',
})
export class Classes implements OnInit {
  private api = inject(Api);
  auth = inject(Auth);
  
  all: DefectClass[] = [];
  classes = signal<DefectClass[]>([]);
  error = signal('');
  deleting = signal(false);
  view = 'table';
  search = '';
  onlyCritical = false;


  ngOnInit() {
    this.api.getClasses().subscribe({
      next: (list) => {
        this.all = list;
        this.applyFilter();
      },
      error: (err) => this.error.set(this.api.handleError(err))
    });
  }

  applyFilter() {
    const text = this.search.trim().toLowerCase();

    const list = this.all.filter(item => {
      const found = item.name.toLowerCase().includes(text) || item.code.toLowerCase().includes(text);
      const criticalOk = !this.onlyCritical || item.severityLevel >= 8;
      return found && criticalOk;
    });

    this.classes.set(list);
  }

  deleteClass(item: DefectClass) {
    if (this.deleting() || !window.confirm('Удалить класс "' + item.name + '"?')) {
      return;
    }

    this.error.set('');
    this.deleting.set(true);

    this.api.deleteClass(item.id).subscribe({
      next: () => {
        this.all = this.all.filter(row => row.id !== item.id);
        this.applyFilter();
        this.deleting.set(false);
      },
      error: (err) => {
        this.error.set(this.api.handleError(err));
        this.deleting.set(false);
      }
    });
  }

  onSort(sort: Sort) {
    const list = [...this.all];
    if (sort.active === 'name') {
      list.sort((a, b) => a.name.localeCompare(b.name))
    }

    if (sort.active === 'code') {
      list.sort((a, b) => a.code.localeCompare(b.code));
    }

    if (sort.active === 'severityLevel') {
      list.sort((a, b) => a.severityLevel - b.severityLevel);
    }

    if (sort.direction === 'desc') {
      list.reverse();
    }

    this.all = list;
    this.applyFilter();
  }
}
