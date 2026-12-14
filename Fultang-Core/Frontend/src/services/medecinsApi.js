import axiosInstance from '../Utils/axiosInstance';

import { ROUTES, urlPasserelle } from '../constants/apiRoutes';
/**
 * Service API pour les fonctionnalités médecin
 */

/**
 * Récupère la liste des patients en attente pour un service (médecin)
 * @param {string} serviceName - Nom du service
 */
export const getPatientsEnAttente = async (serviceName) => {
    const response = await axiosInstance.get(ROUTES.medical.medecinPatientsEnAttente, {
        params: { service: serviceName }
    });
    return response.data;
};

// getGatewayBaseUrl() cible le hostname courant (résolution de tenant par
// sous-domaine) — un env var statique enverrait ces deux appels vers un
// hostname fixe au lieu du tenant réellement ouvert dans le navigateur.

/**
 * Récupère la liste de tous les médecins
 */
export const getAllMedecins = async () => {
    const response = await axiosInstance.get(urlPasserelle('personnel', ROUTES.personnel.personnel), {
        params: { poste: 'medecin' }
    });
    return response.data;
};

/**
 * Crée un nouveau médecin
 * @param {Object} data - Données du médecin (nom, prenom, email, specialite, etc.)
 */
export const createMedecin = async (data) => {
    const response = await axiosInstance.post(urlPasserelle('personnel', ROUTES.personnel.personnel), data);
    return response.data;
};

/**
 * Sélectionner un patient de la liste d'attente
 * @param {number} sessionId - ID de la session
 */
export const selectionnerPatient = async (sessionId) => {
    const response = await axiosInstance.post(ROUTES.medical.medecinSelectionnerPatient, {
        id_session: sessionId
    });
    return response.data;
};

/**
 * Consulter le dossier complet d'un patient
 * @param {number} patientId - ID du patient
 */
export const consulterDossierPatient = async (patientId) => {
    const response = await axiosInstance.get(ROUTES.medical.medecinConsulterDossierParId(patientId));
    return response.data;
};

/**
 * Enregistrer une observation médicale
 * @param {Object} data - {id_personnel, observation, id_session}
 */
export const enregistrerObservation = async (data) => {
    const response = await axiosInstance.post(ROUTES.medical.medecinObservations, data);
    return response.data;
};

/**
 * Récupérer les observations d'une session
 * @param {number} sessionId - ID de la session
 */
export const getObservationsSession = async (sessionId) => {
    const response = await axiosInstance.get(ROUTES.medical.observationsMedicales, {
        params: { id_session: sessionId }
    });
    return response.data;
};

/**
 * Enregistrer une prescription de médicaments
 * @param {Object} data - {id_medecin, liste_medicaments, id_session}
 */
export const prescriptionMedicaments = async (data) => {
    const response = await axiosInstance.post(ROUTES.medical.prescriptionsMedicaments, data);
    return response.data;
};

/**
 * Enregistrer une prescription d'examen
 * @param {Object} data - {id_medecin, nom_examen, id_session}
 */
export const prescriptionExamen = async (data) => {
    const response = await axiosInstance.post(ROUTES.medical.prescriptionsExamens, data);
    return response.data;
};

/**
 * Enregistrer un résultat d'examen
 * @param {Object} data - {id_medecin, resultat, id_prescription}
 */
export const enregistrerResultatExamen = async (data) => {
    const response = await axiosInstance.post(ROUTES.medical.resultatsExamens, data);
    return response.data;
};

/**
 * Hospitaliser un patient
 * @param {Object} data - {id_session, id_chambre, id_medecin}
 */
export const hospitaliserPatient = async (data) => {
    const response = await axiosInstance.post(ROUTES.medical.hospitalisations, data);
    return response.data;
};

/**
 * Récupérer les chambres disponibles
 * @param {number|null} serviceId - ID du service pour filtrer (optionnel)
 */
export const getChambresDisponibles = async (serviceId = null) => {
    const params = { places_disponibles: 'true' };
    if (serviceId) {
        params.service = serviceId;
    }
    const response = await axiosInstance.get(urlPasserelle('infrastructure', ROUTES.infrastructure.salles), { params });
    return response.data;
};