/**
 * API Service pour le caissier — BFF compta-financiere /caissier/*
 */
import axiosInstanceCompta from '../Utils/axiosInstanceCompta';

import { ROUTES } from '../constants/apiRoutes';

export const getPatientsEnAttente = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.caissierPatientsEnAttente);
    return response.data;
};

/** Patients qui ont quelque chose à payer : actes en attente ou reste dû. */
export const getPatientsAEncaisser = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.caissierPatientsEnAttente, { params: { avec_restes_dus: 1 } });
    return response.data;
};

/** Tous les patients, page par page ; `q` : nom, matricule ou téléphone. */
export const getPatients = async (params = {}) => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.caissierPatients, { params });
    return response.data;
};

export const searchPatientsForHistory = async (query) => {
    const response = await axiosInstanceCompta.get(
        ROUTES.comptaFinanciere.caissierRechercherPatients,
        { params: { q: query } },
    );
    return response.data;
};

export const getFicheEncaissement = async (patientId, date) => {
    const params = date ? { date } : {};
    const response = await axiosInstanceCompta.get(
        ROUTES.comptaFinanciere.caissierFicheEncaissement(patientId),
        { params },
    );
    return response.data;
};

export const getCaisseOuverte = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.caisseJournaliereOuverte);
    return response.data;
};

export const getHistoriqueFlux = async (filters = {}) => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.caissierHistoriqueFlux, { params: filters });
    return response.data;
};

export const getRapportCaisse = async (filters = {}) => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.caissierRapportCaisse, { params: filters });
    return response.data;
};
