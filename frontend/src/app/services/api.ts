import { Service, inject } from '@angular/core';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Auth } from './auth';

export interface DefectClass {
    id: number;
    code: string;
    name: string;
    description: string;
    severityLevel: number;
}

export interface DefectClassInput {
    code: string;
    name: string;
    description: string;
    severityLevel: number;
}

export interface Neighbor {
    rank: number;
    defectClassName: string;
    similarity: number;
}

export interface Inspection {
    id: number;
    originalFileName: string;
    inspectedAt: string;
    operator: string;
    predictedClassCode: string;
    predictedClassName: string;
    severityLevel: number;
    similarity: number;
    neighborVotes: number;
    zone: string;
    verdict: string;
    finalVerdict: string | null;
    awaitsReview: boolean;
    reviewedBy: string | null;
    reviewComment: string | null;
    neighbors: Neighbor[];
}

export interface InspectionFilter {
    from: string;
    to: string;
    defectClassId: string;
    verdict: string;
}

export interface DefectsByClassRow {
    defectClassId: number;
    name: string;
    count: number;
    share: number;
}

export interface VerdictsByDayRow {
    date: string;
    total: number;
    rejected: number;
    acceptedWithRemark: number;
    awaitingReview: number;
}

export interface OperatorActivityRow {
    userId: number;
    username: string;
    total: number;
    rejected: number;
    awaitingReview: number;
    criticalDefects: number;
}

export interface ReferenceCoverageRow {
    defectClassId: number;
    name: string;
    referenceCount: number;
    inspectionCount: number;
    averageSimilarity: number | null;
}

@Service()
export class Api {
    private http = inject(HttpClient);
    private auth = inject(Auth);

    getClasses() {
        return this.http.get<DefectClass[]>('/api/defect-classes', this.options());
    }

    createClass(input: DefectClassInput) {
        return this.http.post<DefectClass>('/api/defect-classes', input, this.options())
    }

    getClass(id: number) {
        return this.http.get<DefectClass>('/api/defect-classes/' + id, this.options())
    }

    updateClass(id: number, input: DefectClassInput) {
        return this.http.put('/api/defect-classes/' + id, input, this.options())
    }

    deleteClass(id: number) {
        return this.http.delete<void>('/api/defect-classes/' + id, this.options());
    }

    inspect(file: File) {
        const form = new FormData();
        form.append('image', file);
        return this.http.post<Inspection>('/api/inspections', form, this.options());
    }

    getInspections(filter: InspectionFilter) {
        const params = this.periodParams(filter.from, filter.to);

        if (filter.defectClassId) {
            params['defectClassId'] = filter.defectClassId;
        }
        if (filter.verdict) {
            params['verdict'] = filter.verdict;
        }

        return this.http.get<Inspection[]>('/api/inspections', { ...this.options(), params: params });
    }

    getInspection(id: number) {
        return this.http.get<Inspection>('/api/inspections/' + id, this.options());
    }

    getInspectionImage(id: number) {
        return this.http.get('/api/inspections/' + id + '/image', { ...this.options(), responseType: 'blob' });
    }

    reviewInspection(id: number, finalVerdict: string, comment: string) {
        const input = { finalVerdict: finalVerdict, comment: comment };
        return this.http.put<void>('/api/inspections/' + id + '/review', input, this.options());
    }

    deleteInspection(id: number) {
        return this.http.delete<void>('/api/inspections/' + id, this.options());
    }

    getDefectsByClass(from: string, to: string) {
        const params = this.periodParams(from, to);
        return this.http.get<DefectsByClassRow[]>('/api/analytics/defects-by-class', { ...this.options(), params: params });
    }

    getVerdictsByDay(from: string, to: string) {
        const params = this.periodParams(from, to);
        params['utcOffsetMinutes'] = String(-new Date().getTimezoneOffset());
        return this.http.get<VerdictsByDayRow[]>('/api/analytics/verdicts-by-day', { ...this.options(), params: params });
    }

    getOperatorActivity(from: string, to: string) {
        const params = this.periodParams(from, to);
        return this.http.get<OperatorActivityRow[]>('/api/analytics/operators', { ...this.options(), params: params });
    }

    getReferenceCoverage() {
        return this.http.get<ReferenceCoverageRow[]>('/api/analytics/reference-coverage', this.options());
    }

    verdictText(verdict: string) {
        if (verdict === 'Rejected') {
            return 'Брак';
        }
        if (verdict === 'AcceptedWithRemark') {
            return 'Годен с замечанием';
        }
        return 'На ручную проверку';
    }

    zoneText(zone: string) {
        if (zone === 'Green') {
            return 'зелёная — сеть уверена';
        }
        if (zone === 'Yellow') {
            return 'жёлтая — есть сомнения';
        }
        return 'красная — сеть не уверена';
    }

    handleError(err: HttpErrorResponse): string {
        if (err.status === 401) {
            this.auth.logout();
            return 'Сеанс истёк, войдите заново';
        }

        if (err.status === 403) {
            return 'Недостаточно прав';
        }

        return err.error?.message ?? 'Не удалось выполнить запрос (код ' + err.status + ')';
    }

    private periodParams(from: string, to: string) {
        const params: Record<string, string> = {};

        if (from) {
            params['from'] = new Date(from + 'T00:00:00').toISOString();
        }
        if (to) {
            params['to'] = new Date(to + 'T23:59:59.999').toISOString();
        }

        return params;
    }

    private options() {
        return { headers: { Authorization: 'Bearer ' + this.auth.user()?.token } }
    }
}
