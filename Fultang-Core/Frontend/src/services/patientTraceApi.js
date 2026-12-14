import axiosInstance from '../Utils/axiosInstance';

import { ROUTES } from '../constants/apiRoutes';
/**
 * Journal de traçabilité des accès dossier patient (Medical Monitoring).
 */
export async function getPatientAccessLogs(params = {}) {
    const search = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== null && v !== '') search.set(k, v);
    });
    const qs = search.toString();
    const url = qs ? `${ROUTES.medical.patientAccessLogs}?${qs}` : ROUTES.medical.patientAccessLogs;
    const response = await axiosInstance.get(url);
    return response.data.results ?? response.data;
}
