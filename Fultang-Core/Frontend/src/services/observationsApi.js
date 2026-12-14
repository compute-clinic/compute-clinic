import axiosInstance from '../Utils/axiosInstance';

import { ROUTES } from '../constants/apiRoutes';

export const createObservation = async (data) => {
    try {
        const response = await axiosInstance.post(ROUTES.medical.infirmierObservations, data);
        return response.data;
    } catch (error) {
        console.error('Error creating observation:', error);
        throw error;
    }
};

export const getObservationsBySession = async (sessionId) => {
    try {
        const response = await axiosInstance.get(ROUTES.medical.observationsMedicales, {
            params: { id_session: sessionId }
        });
        return response.data;
    } catch (error) {
        console.error('Error fetching observations:', error);
        throw error;
    }
};
