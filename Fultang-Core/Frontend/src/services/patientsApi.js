import axiosInstance from '../Utils/axiosInstance';

import { ROUTES } from '../constants/apiRoutes';
/**
 * Service API pour les patients.
 */


/**
 * Recupere tous les patients.
 */
export const getAllPatients = async () => {
    try {
        const response = await axiosInstance.get(ROUTES.medical.patients);
        return response.data;
    } catch (error) {
        console.error('Error fetching patients:', error);
        throw error;
    }
};

/**
 * Recherche des patients par nom/prenom.
 */
export const searchPatients = async (query) => {
    try {
        const response = await axiosInstance.get(ROUTES.medical.patients, { params: { search: query } });
        return response.data;
    } catch (error) {
        console.error('Error searching patients:', error);
        throw error;
    }
};

/**
 * Recupere la liste des patients hospitalises.
 */
export const getHospitalizedPatients = async () => {
    try {
        const response = await axiosInstance.get(ROUTES.medical.patientsHospitalises);
        return response.data;
    } catch (error) {
        console.error('Error fetching hospitalized patients:', error);
        throw error;
    }
};

/**
 * Cree un nouveau patient.
 */
export const createPatient = async (patientData) => {
    try {
        const response = await axiosInstance.post(ROUTES.medical.patients, patientData);
        return response.data;
    } catch (error) {
        console.error('Error creating patient:', error);
        throw error;
    }
};

/**
 * Met a jour un patient.
 */
export const updatePatient = async (id, patientData) => {
    try {
        const response = await axiosInstance.patch(ROUTES.medical.patientsParId(id), patientData);
        return response.data;
    } catch (error) {
        console.error('Error updating patient:', error);
        throw error;
    }
};
