import axiosInstance from '../Utils/axiosInstance.js';

import { ROUTES } from '../constants/apiRoutes';
/**
 * Visite patient (Medical-Monitoring) — paiement RG-CF-001 / RG-WP-005.
 */

export const getVisitesPatient = async (patientId, filters = {}) => {
    const response = await axiosInstance.get(ROUTES.medical.visites, {
        params: { patient: patientId, ...filters },
    });
    const raw = response.data;
    return raw?.results || raw || [];
};

/** Visite EN_COURS non encore payée ou paiement expiré. */
export const getVisiteEnCoursNonPayee = async (patientId) => {
    const visites = await getVisitesPatient(patientId, { statut: 'EN_COURS' });
    return visites.find((v) =>
        v.paiement_requis !== false && (!v.paiement_valide || v.paiement_actif === false)
    ) || null;
};

export const confirmVisitePaiement = async (visiteId, quittanceId = null) => {
    const response = await axiosInstance.post(
        ROUTES.medical.visitesConfirmerPaiement(visiteId),
        quittanceId ? { quittance_id: String(quittanceId) } : {},
    );
    return response.data;
};

export const prendreVisiteEnCharge = async (visiteId) => {
    const response = await axiosInstance.post(ROUTES.medical.visitesPrendreEnCharge(visiteId));
    return response.data;
};

export const confirmerParametresVisite = async (visiteId) => {
    const response = await axiosInstance.post(ROUTES.medical.visitesConfirmerParametres(visiteId));
    return response.data;
};

export const getVisiteById = async (visiteId) => {
    const response = await axiosInstance.get(ROUTES.medical.visitesParId(visiteId));
    return response.data;
};

/**
 * Convertit un RDV en visite concrète (accueil réception) puis clôt le RDV.
 */
export const convertRdvToVisite = async ({
    patientId,
    rdvId,
    motif,
    medecinOrienteId = null,
    modeUrgence = false,
    paiementRequis = true,
    serviceId = null,
    serviceNom = '',
}) => {
    const payload = {
        patient: patientId,
        motif_visite: motif,
        mode_urgence: modeUrgence,
        paiement_requis: paiementRequis,
    };
    if (medecinOrienteId) {
        payload.medecin_oriente_id = medecinOrienteId;
    }
    if (serviceId) payload.service_id = serviceId;
    if (serviceNom) payload.service_nom = serviceNom;
    const visiteResponse = await axiosInstance.post(ROUTES.medical.visites, payload);
    if (rdvId) {
        try {
            await axiosInstance.patch(ROUTES.medical.patientRendezVousParId(rdvId), { statut: 'TERMINE' });
        } catch (e) {
            console.warn('RDV non clôturé après conversion:', e);
        }
    }
    return visiteResponse.data;
};
