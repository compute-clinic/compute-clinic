/**
 * API Service for quittances (receipts)
 * 
 * Utilise axiosInstanceCompta pour communiquer avec le microservice
 * fultang-compta-financiere via la Gateway (port 8080, préfixe /compta-financiere).
 */
import axiosInstanceCompta from '../Utils/axiosInstanceCompta';

import { ROUTES } from '../constants/apiRoutes';

/**
 * Get all quittances for a specific patient
 * @param {number} patientId - Patient ID
 * @returns {Promise} - List of quittances
 */
export const getPatientQuittances = async (patientId) => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.caissierQuittances(patientId));
    return response.data;
};

/**
 * Create a new quittance
 * @param {object} quittanceData - Quittance data
 * @returns {Promise} - Created quittance
 */
export const createQuittance = async (quittanceData) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.quittances, quittanceData);
    return response.data;
};

/**
 * Valider une quittance (caissier)
 * @param {number|string} id - Quittance ID
 * @returns {Promise} - Quittance validée
 */
export const validerQuittance = async (id) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.quittancesValider(id), {});
    return response.data;
};
/**
 * Get receipts filtered by period
 * @param {string} filter - 'day', 'week', 'month'
 * @returns {Promise} - Filtered receipts and stats
 */
export const getFilteredQuittances = async (filter) => {
    let endpoint = '';
    switch (filter) {
        case 'day':
            endpoint = ROUTES.comptaFinanciere.quittancesDuJour;
            break;
        case 'week':
            endpoint = ROUTES.comptaFinanciere.quittancesDeLaSemaine;
            break;
        case 'month':
            endpoint = ROUTES.comptaFinanciere.quittancesDuMois;
            break;
        default:
            endpoint = ROUTES.comptaFinanciere.quittances;
    }
    const response = await axiosInstanceCompta.get(endpoint);
    return response.data;
};

/**
 * Get global financial statistics
 * @returns {Promise} - Global stats
 */
export const getFinancialStats = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.quittancesStatistiques);
    return response.data;
};
