import axiosInstance from '../Utils/axiosInstance';

import { ROUTES, urlPasserelle } from '../constants/apiRoutes';

export const getDemandesService = async (params = {}) => {
    const response = await axiosInstance.get(urlPasserelle('personnel', ROUTES.personnel.demandesServices), { params });
    return response.data;
};

export const createDemandeService = async (payload) => {
    const response = await axiosInstance.post(urlPasserelle('personnel', ROUTES.personnel.demandesServices), payload);
    return response.data;
};

export const signerDemandeDirecteur = async (id, commentaire_directeur = '') => {
    const response = await axiosInstance.post(urlPasserelle('personnel', ROUTES.personnel.demandesServicesSignerDirecteur(id)), { commentaire_directeur });
    return response.data;
};

export const envoyerDemandePlateforme = async (id) => {
    const response = await axiosInstance.post(urlPasserelle('personnel', ROUTES.personnel.demandesServicesEnvoyerPlateforme(id)));
    return response.data;
};

export const approuverDemandePlateforme = async (id) => {
    const response = await axiosInstance.post(urlPasserelle('personnel', ROUTES.personnel.demandesServicesApprouver(id)));
    return response.data;
};

export const rejeterDemandeService = async (id, motif_rejet = '') => {
    const response = await axiosInstance.post(urlPasserelle('personnel', ROUTES.personnel.demandesServicesRejeter(id)), { motif_rejet });
    return response.data;
};

export const STATUT_DEMANDE_LABELS = {
    SOUMISE: 'En attente signature directeur',
    SIGNEE_DIRECTEUR: 'Signée — à envoyer à CompuClinic',
    ENVOYEE_PLATEFORME: 'Chez CompuClinic (plateforme)',
    APPROUVEE: 'Service créé',
    REJETEE: 'Rejetée',
};
