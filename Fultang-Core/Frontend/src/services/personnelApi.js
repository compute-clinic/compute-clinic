import axiosInstance from '../Utils/axiosInstance';

import { ROUTES, urlPasserelle } from '../constants/apiRoutes';
/**
 * Service API pour la gestion du personnel hospitalier.
 * Centralise tous les appels API lies au personnel.
 */

// getGatewayBaseUrl() cible le hostname courant (Phase 2.1 : résolution de
// tenant par sous-domaine) — voir Utils/gatewayUrls.js pour le détail.

/**
 * Recupere tous les personnels avec filtres optionnels.
 * 
 * @param {Object} filters - Filtres optionnels (poste, statut, service)
 * @returns {Promise} Liste des personnels
 */
export const getAllPersonnel = async (filters = {}) => {
    try {
        // Ajouter page_size pour recuperer tous les personnels (bypass pagination)
        const params = { page_size: 1000, ...filters };
        const response = await axiosInstance.get(urlPasserelle('personnel', ROUTES.personnel.personnel), { params });
        return response.data;
    } catch (error) {
        console.error('Error fetching personnel:', error);
        throw error;
    }
};

/**
 * Recupere un personnel par son ID.
 * 
 * @param {number} id - ID du personnel
 * @returns {Promise} Details du personnel
 */
export const getPersonnelById = async (id) => {
    try {
        const response = await axiosInstance.get(urlPasserelle('personnel', ROUTES.personnel.personnelParId(id)));
        return response.data;
    } catch (error) {
        console.error(`Error fetching personnel ${id}:`, error);
        throw error;
    }
};

/**
 * Cree un nouveau personnel.
 * Le mot de passe est auto-genere et envoye par email.
 * 
 * @param {Object} personnelData - Donnees du personnel
 * @returns {Promise} Personnel cree
 */
export const createPersonnel = async (personnelData) => {
    try {
        const response = await axiosInstance.post(urlPasserelle('personnel', ROUTES.personnel.personnel), personnelData);
        return response.data;
    } catch (error) {
        console.error('Error creating personnel:', error);
        throw error;
    }
};

/**
 * Met a jour un personnel existant.
 * 
 * @param {number} id - ID du personnel
 * @param {Object} personnelData - Donnees a mettre a jour
 * @returns {Promise} Personnel mis a jour
 */
export const updatePersonnel = async (id, personnelData) => {
    try {
        const response = await axiosInstance.patch(urlPasserelle('personnel', ROUTES.personnel.personnelParId(id)), personnelData);
        return response.data;
    } catch (error) {
        console.error(`Error updating personnel ${id}:`, error);
        throw error;
    }
};

/**
 * Supprime un personnel.
 * 
 * @param {number} id - ID du personnel a supprimer
 * @returns {Promise} Confirmation de suppression
 * @throws {Error} Erreur avec message explicite si suppression impossible
 */
export const deletePersonnel = async (id) => {
    try {
        const response = await axiosInstance.delete(urlPasserelle('personnel', ROUTES.personnel.personnelParId(id)));
        return response.data;
    } catch (error) {
        console.error(`Error deleting personnel ${id}:`, error);

        // Gestion de l'erreur ProtectedError (FK constraint)
        if (error.response?.status === 500) {
            const responseData = error.response?.data || '';
            const dataString = typeof responseData === 'string' ? responseData : JSON.stringify(responseData);

            if (dataString.includes('ProtectedError')) {
                const customError = new Error(
                    'Ce personnel ne peut pas etre supprime car il possede des enregistrements lies ' +
                    '(sessions, consultations, rendez-vous, etc.). ' +
                    'Veuillez d\'abord supprimer ou reassigner ces enregistrements.'
                );
                customError.isProtectedError = true;
                throw customError;
            }
        }

        throw error;
    }
};

/**
 * Reinitialise le mot de passe d'un personnel (admin).
 * Un nouveau mot de passe est genere et envoye par email.
 * 
 * @param {string} email - Email du personnel
 * @returns {Promise} Confirmation
 */
export const resetPersonnelPassword = async (email) => {
    try {
        const response = await axiosInstance.post(urlPasserelle('personnel', ROUTES.personnel.personnelResetPassword), { email });
        return response.data;
    } catch (error) {
        console.error('Error resetting password:', error);
        throw error;
    }
};

/**
 * Change le mot de passe de l'utilisateur connecte.
 * 
 * @param {Object} data - {old_password, new_password, confirm_password}
 * @returns {Promise} Confirmation
 */
export const changePassword = async (data) => {
    try {
        const response = await axiosInstance.post(urlPasserelle('personnel', ROUTES.personnel.personnelChangePassword), data);
        return response.data;
    } catch (error) {
        console.error('Error changing password:', error);
        throw error;
    }
};

/**
 * Recupere les dependances d'un personnel (objets lies).
 * Utilise pour afficher un avertissement detaille avant suppression en cascade.
 * 
 * @param {number} id - ID du personnel
 * @returns {Promise} Nombre d'objets lies par type
 */
export const TYPES_PAPIERS_RH = [
    { value: 'CNI', label: "Pièce d'identité" },
    { value: 'CV', label: 'Curriculum vitae' },
    { value: 'DIPLOME', label: 'Diplôme' },
    { value: 'CONTRAT', label: 'Contrat de travail' },
    { value: 'ATTESTATION', label: 'Attestation' },
    { value: 'PHOTO', label: "Photo d'identité" },
    { value: 'CERTIFICAT', label: 'Certificat médical' },
    { value: 'AUTRE', label: 'Autre' },
];

export const getPersonnelPapiers = async (personnelId) => {
    const response = await axiosInstance.get(urlPasserelle('personnel', ROUTES.personnel.personnelPapiers(personnelId)));
    return response.data;
};

export const uploadPersonnelPapier = async (personnelId, { fichier, type_document, libelle }) => {
    const form = new FormData();
    form.append('fichier', fichier);
    form.append('type_document', type_document || 'AUTRE');
    if (libelle) form.append('libelle', libelle);
    const response = await axiosInstance.post(urlPasserelle('personnel', ROUTES.personnel.personnelPapiers(personnelId)), form);
    return response.data;
};

export const downloadPersonnelPapier = async (personnelId, docId, nomFichier) => {
    const response = await axiosInstance.get(urlPasserelle('personnel', ROUTES.personnel.personnelPapiersParId(personnelId, docId)), {
        responseType: 'blob',
    });
    const url = window.URL.createObjectURL(response.data);
    const a = document.createElement('a');
    a.href = url;
    a.download = nomFichier || 'document';
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
};

export const deletePersonnelPapier = async (personnelId, docId) => {
    await axiosInstance.delete(urlPasserelle('personnel', ROUTES.personnel.personnelPapiersParId(personnelId, docId)));
};

export const getPersonnelDependencies = async (id) => {
    try {
        const response = await axiosInstance.get(urlPasserelle('personnel', ROUTES.personnel.personnelDependencies(id)));
        return response.data;
    } catch (error) {
        console.error(`Error fetching dependencies for personnel ${id}:`, error);
        throw error;
    }
};


/** Changer le poste d'un agent (promotion, erreur) : il garde son identifiant et tout son dossier. */
export const changerPostePersonnel = async (id, corps) => {
    const response = await axiosInstance.post(urlPasserelle('personnel', `/personnel/${id}/changer-poste/`), corps);
    return response.data;
};
