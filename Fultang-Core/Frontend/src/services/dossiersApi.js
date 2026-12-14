import axiosInstance from '../Utils/axiosInstance';

import { ROUTES } from '../constants/apiRoutes';

export const getDossierByPatientId = async (patientId) => {
    try {
        const response = await axiosInstance.get(ROUTES.medical.dossiersPatients, {
            params: { id_patient: patientId }
        });
        return response.data;
    } catch (error) {
        console.error('Error fetching dossier patient:', error);
        throw error;
    }
};

export const getDossierById = async (dossierId) => {
    try {
        const response = await axiosInstance.get(ROUTES.medical.dossiersPatientsParId(dossierId));
        return response.data;
    } catch (error) {
        console.error('Error fetching dossier:', error);
        throw error;
    }
};

export const createDossier = async (data) => {
    try {
        const response = await axiosInstance.post(ROUTES.medical.dossiersPatients, data);
        return response.data;
    } catch (error) {
        console.error('Error creating dossier:', error);
        throw error;
    }
};

export const updateDossier = async (dossierId, data) => {
    try {
        const response = await axiosInstance.patch(ROUTES.medical.dossiersPatientsParId(dossierId), data);
        return response.data;
    } catch (error) {
        console.error('Error updating dossier:', error);
        throw error;
    }
};
