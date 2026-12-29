import axiosInstance from '../Utils/axiosInstance';

import { ROUTES, urlPasserelle } from '../constants/apiRoutes';

export const getAllBatiments = async () => {
    const response = await axiosInstance.get(urlPasserelle('infrastructure', ROUTES.infrastructure.batiments));
    return response.data;
};

export const createBatiment = async (data) => {
    const response = await axiosInstance.post(urlPasserelle('infrastructure', ROUTES.infrastructure.batiments), data);
    return response.data;
};

export const getAllEtages = async (batimentId) => {
    const params = batimentId ? { batiment: batimentId } : {};
    const response = await axiosInstance.get(urlPasserelle('infrastructure', ROUTES.infrastructure.etages), { params });
    return response.data;
};

export const createEtage = async (data) => {
    const response = await axiosInstance.post(urlPasserelle('infrastructure', ROUTES.infrastructure.etages), data);
    return response.data;
};

export const getTypesBatiment = async () => {
    const response = await axiosInstance.get(urlPasserelle('infrastructure', ROUTES.infrastructure.typesBatiment));
    return response.data;
};

/** Bâtiments → étages → salles en une réponse, avec le nom réel des services (IP-S1-06). */
export const getArborescence = async () => {
    const response = await axiosInstance.get(urlPasserelle('infrastructure', ROUTES.infrastructure.arborescence));
    return response.data;
};

// --- Sprint 2 : circuit des bâtiments, étages, lits réels ---
const I = ROUTES.infrastructure;
const infra = (chemin) => urlPasserelle('infrastructure', chemin);

export const updateBatiment = (id, data) => axiosInstance.patch(infra(I.batimentsParId(id)), data).then((r) => r.data);
export const deleteBatiment = (id) => axiosInstance.delete(infra(I.batimentsParId(id))).then((r) => r.data);
/** action : « valider », « rejeter » (corps { motif }) ou « hors-service » — réservées au directeur. */
export const deciderBatiment = (id, action, corps = {}) =>
    axiosInstance.post(infra(I.batimentsAction(id, action)), corps).then((r) => r.data);
export const deleteEtage = (id) => axiosInstance.delete(infra(I.etagesParId(id))).then((r) => r.data);

/** Lits réels : filtres salle, service, etat (LIBRE, OCCUPE, NETTOYAGE, HORS_SERVICE). */
export const getLits = (params = {}) => axiosInstance.get(infra(I.lits), { params }).then((r) => r.data);
/** action : « pret » (nettoyage fini), « hors-service », « remettre-en-service ». */
export const changerEtatLit = (id, action) => axiosInstance.post(infra(I.litsAction(id, action))).then((r) => r.data);

export const STATUTS_BATIMENT = {
    DEMANDE: { libelle: 'Demandé', couleur: 'gold' },
    VALIDE: { libelle: 'Validé', couleur: 'green' },
    REJETE: { libelle: 'Rejeté', couleur: 'red' },
    HORS_SERVICE: { libelle: 'Hors service', couleur: 'default' },
};

export const ETATS_LIT = {
    LIBRE: { libelle: 'Libre', couleur: 'green' },
    OCCUPE: { libelle: 'Occupé', couleur: 'red' },
    NETTOYAGE: { libelle: 'En nettoyage', couleur: 'gold' },
    HORS_SERVICE: { libelle: 'Hors service', couleur: 'default' },
};
