import { confirmerMalgreAllergie } from "../Utils/allergies.js";
import axiosInstance from "../Utils/axiosInstance.js";

import { ROUTES } from '../constants/apiRoutes';
// ============================================================
// Fonctions utilitaires internes
// ============================================================

/**
 * Calcule l'âge à partir d'une date de naissance.
 */
const calculateAge = (dateNaissance) => {
    if (!dateNaissance) return null;
    const birth = new Date(dateNaissance);
    if (birth.getFullYear() <= 1900) return null; // date fictive des anciens dossiers d'urgence
    const today = new Date();
    let age = today.getFullYear() - birth.getFullYear();
    const m = today.getMonth() - birth.getMonth();
    if (m < 0 || (m === 0 && today.getDate() < birth.getDate())) age--;
    return age;
};

/**
 * Récupère les détails d'un patient par son UUID.
 */
const fetchPatientById = async (patientId) => {
    const response = await axiosInstance.get(ROUTES.medical.patientsParId(patientId));
    const patient = response.data;
    return {
        ...patient,
        age: calculateAge(patient.date_naissance)
    };
};

/**
 * Cache simple en mémoire pour éviter de refetcher le même patient.
 */
const patientCache = new Map();

const fetchPatientCached = async (patientId) => {
    if (patientCache.has(patientId)) {
        return patientCache.get(patientId);
    }
    const patient = await fetchPatientById(patientId);
    patientCache.set(patientId, patient);
    return patient;
};

const clearPatientCache = () => {
    patientCache.clear();
};

// Un médecin peut consulter le planning d'un rendez-vous avant qu'une visite
// soit ouverte, alors que le dossier patient complet reste isolé par service.
// Le rendez-vous fournit donc l'identité minimale à afficher si ce dossier
// n'est pas encore accessible.
const patientFromAppointment = (rdv) => {
    const details = rdv.patient_details || {};
    return {
        id: rdv.patient,
        nom: details.nom || rdv.patient_nom || 'Inconnu',
        prenom: details.prenom || '',
        sexe: details.sexe || '-',
        age: calculateAge(details.date_naissance),
        matricule: details.matricule,
    };
};

/**
 * Rendez-vous actifs (statut PROGRAMME) créés par les rôles donnés, mis en forme
 * comme des entrées de salle d'attente. Côté médecin : réception + infirmier arrivent.
 */
const fetchRendezVousWaiting = async (roles) => {
    try {
        const response = await axiosInstance.get(ROUTES.medical.patientRendezVous);
        const allRdv = response.data.results || response.data || [];
        const actifs = allRdv.filter(
            r => r.statut === 'PROGRAMME' && roles.includes(r.cree_par_role || 'RECEPTIONNISTE')
        );
        return await Promise.all(actifs.map(async (rdv) => {
            let patient;
            try {
                const p = await fetchPatientCached(rdv.patient);
                patient = { id: p.id, nom: p.nom, prenom: p.prenom, sexe: p.sexe, age: p.age, matricule: p.matricule };
            } catch {
                patient = patientFromAppointment(rdv);
            }
            return {
                id: `rdv-${rdv.id}`,
                rdvId: rdv.id,
                source: 'rdv',
                statut: rdv.statut,
                cree_par_role: rdv.cree_par_role,
                personnel_concerne: rdv.personnel_concerne,
                motif_visite: rdv.motif,
                date_heure: rdv.date_heure,
                donnees_cliniques: null,
                patient,
            };
        }));
    } catch (error) {
        console.warn('RDV non chargés pour la salle d\'attente médecin:', error);
        return [];
    }
};

// ============================================================
// Service API Médecin
// ============================================================

/**
 * Service pour gérer les requêtes API du médecin.
 * Tous les appels passent par axiosInstance (JWT, baseURL configurés).
 */
export const doctorApi = {

    // --------------------------------------------------------
    // SALLE D'ATTENTE
    // --------------------------------------------------------

    /**
     * Récupérer la liste des patients dans la salle d'attente.
     * - GET /visites/ → filtre client-side sur statut EN_COURS
     * - Pour chaque visite, enrichit avec les détails patient
     * - Récupère également les dernières données cliniques du patient
     */
    getWaitingPatients: async () => {
        try {
            clearPatientCache();
            const response = await axiosInstance.get(ROUTES.medical.visites, {
                params: { statut: 'EN_COURS', parametres_complets: true },
            });
            const payload = response.data?.results ?? response.data;
            const allVisites = Array.isArray(payload) ? payload : [];

            // Après triage infirmier ; caisse requise pour le médecin sauf urgence ou « passer »
            const visitesEnCours = allVisites.filter((v) => {
                if (v.statut !== 'EN_COURS') return false;
                if (v.soins_termines) return false; // consultation finie : attend la sortie à l'accueil
                if (!v.parametres_complets) return false;
                if (v.acces_soins_autorise === false) return false;
                if (v.mode_urgence || v.paiement_requis === false) return true;
                return v.paiement_actif === true || v.paiement_valide === true;
            });

            // Enrichir chaque visite avec les détails du patient et les données cliniques
            const enriched = await Promise.all(
                visitesEnCours.map(async (visite) => {
                    try {
                        const patient = await fetchPatientCached(visite.patient);

                        // Récupérer les données cliniques du patient (paramètres vitaux)
                        let donneesCliniques = null;
                        try {
                            const cliniqueResponse = await axiosInstance.get(ROUTES.medical.patientClinique);
                            const allCliniques = cliniqueResponse.data.results || cliniqueResponse.data;
                            donneesCliniques = allCliniques.find(c => c.patient === visite.patient) || null;
                        } catch (e) {
                            // pas grave, les paramètres ne sont pas encore pris
                        }

                        return {
                            ...visite,
                            patient: {
                                id: patient.id,
                                nom: patient.nom,
                                prenom: patient.prenom,
                                sexe: patient.sexe,
                                age: patient.age,
                                matricule: patient.matricule
                            },
                            donnees_cliniques: donneesCliniques
                        };
                    } catch {
                        return {
                            ...visite,
                            patient: {
                                id: visite.patient,
                                nom: "Inconnu",
                                prenom: "",
                                sexe: "-",
                                age: null
                            },
                            donnees_cliniques: null
                        };
                    }
                })
            );

            return enriched;
        } catch (error) {
            console.error("Erreur lors de la récupération de la salle d'attente (médecin):", error);
            const status = error.response?.status;
            if (status === 401 || status === 403) {
                const err = new Error('Session expirée — reconnectez-vous pour voir la salle d\'attente médecin.');
                err.code = 'AUTH';
                throw err;
            }
            if (!error.response) {
                const err = new Error(
                    'Service medical indisponible — vérifiez Docker (gateway 8080, fultang-medical-backend).',
                );
                err.code = 'NETWORK';
                throw err;
            }
            throw error;
        }
    },

    // --------------------------------------------------------
    // PATIENTS
    // --------------------------------------------------------

    /**
     * Récupérer la liste de tous les patients.
     */
    getPatients: async (search = "") => {
        try {
            const params = {};
            if (search) params.search = search;
            const response = await axiosInstance.get(ROUTES.medical.patients, { params });
            const patients = response.data.results || response.data;
            return patients.map(p => ({
                ...p,
                id: p.id,
                telephone: p.contact_principal || p.contacts?.[0]?.numero || "—",
                derniere_visite: p.updated_at
                    ? new Date(p.updated_at).toLocaleDateString('fr-FR')
                    : "—"
            }));
        } catch (error) {
            console.error("Erreur récupération patients:", error);
            throw error;
        }
    },

    /**
     * Récupérer le dossier médical complet d'un patient.
     */
    getPatientDossier: async (patientId) => {
        try {
            const response = await axiosInstance.get(ROUTES.medical.patientsDossier(patientId));
            const dossier = response.data;
            return {
                ...dossier,
                age: calculateAge(dossier.date_naissance)
            };
        } catch (error) {
            console.error("Erreur récupération dossier patient:", error);
            throw error;
        }
    },

    // --------------------------------------------------------
    // CONSULTATIONS
    // --------------------------------------------------------

    /**
     * Récupérer les consultations (avec filtres optionnels).
     */
    getConsultationByVisite: async (visiteId) => {
        if (!visiteId) return null;
        try {
            const response = await axiosInstance.get(ROUTES.medical.consultations, {
                params: { visite: visiteId },
            });
            const consultations = response.data.results || response.data;
            if (!Array.isArray(consultations) || consultations.length === 0) return null;
            const vid = String(visiteId);
            const matches = consultations.filter((c) => String(c.visite) === vid);
            if (matches.length === 0) return null;
            return matches.sort(
                (a, b) => new Date(b.date_heure || 0) - new Date(a.date_heure || 0)
            )[0];
        } catch (error) {
            console.error('Erreur consultation par visite:', error);
            throw error;
        }
    },

    getConsultations: async (params = {}) => {
        try {
            clearPatientCache();
            const response = await axiosInstance.get(ROUTES.medical.consultations, { params });
            const consultations = response.data.results || response.data;

            // Enrichir avec les données patient et la date
            const enriched = await Promise.all(
                consultations.map(async (consultation) => {
                    let patientData = { id: null, nom: "Inconnu", prenom: "" };
                    let dateHeure = consultation.date_heure || null;

                    try {
                        if (consultation.patient) {
                            const patient = await fetchPatientCached(consultation.patient);
                            patientData = {
                                id: patient.id,
                                nom: patient.nom,
                                prenom: patient.prenom,
                                sexe: patient.sexe,
                                age: patient.age
                            };
                        } else if (consultation.visite) {
                            // Récupérer la visite pour obtenir le patient ET la date
                            try {
                                const visiteResp = await axiosInstance.get(ROUTES.medical.visitesParId(consultation.visite));
                                const visiteData = visiteResp.data;
                                if (!dateHeure) dateHeure = visiteData.date_heure;
                                const visitePatientId = visiteData.patient;
                                if (visitePatientId) {
                                    const patient = await fetchPatientCached(visitePatientId);
                                    patientData = {
                                        id: patient.id,
                                        nom: patient.nom,
                                        prenom: patient.prenom,
                                        sexe: patient.sexe,
                                        age: patient.age
                                    };
                                }
                            } catch (e) {
                                console.warn("Impossible de récupérer patient via visite", consultation.visite, e);
                            }
                        }
                    } catch (e) {
                        console.warn("Impossible de récupérer le patient pour la consultation", consultation.id, e);
                    }
                    return {
                        ...consultation,
                        date_heure: dateHeure,
                        patientDetails: patientData
                    };
                })
            );
            return enriched;
        } catch (error) {
            console.error("Erreur récupération consultations:", error);
            throw error;
        }
    },

    /**
     * Récupérer les détails d'une consultation.
     */
    getConsultationDetail: async (consultationId) => {
        try {
            const response = await axiosInstance.get(ROUTES.medical.consultationsParId(consultationId));
            return response.data;
        } catch (error) {
            console.error("Erreur détail consultation:", error);
            throw error;
        }
    },

    /**
     * Créer une visite (patient physiquement présent). Sert à convertir un
     * RDV en visite concrète au moment où le médecin démarre la consultation.
     */
    createVisite: async (patientId, motif = "Consultation") => {
        const response = await axiosInstance.post(ROUTES.medical.visites, {
            patient: patientId,
            motif_visite: motif,
        });
        return response.data;
    },

    /**
     * Clôturer un rendez-vous (statut TERMINE) — après conversion en visite,
     * pour éviter qu'il reste dans les salles d'attente.
     */
    terminerRendezVous: async (rdvId) => {
        try {
            await axiosInstance.patch(ROUTES.medical.patientRendezVousParId(rdvId), { statut: 'TERMINE' });
        } catch (error) {
            console.warn("Impossible de clôturer le RDV:", error);
        }
    },

    /**
     * Créer une consultation pour une visite.
     */
    createConsultation: async (visiteId, data) => {
        try {
            const response = await axiosInstance.post(ROUTES.medical.visitesConsultations(visiteId), data);
            return response.data;
        } catch (error) {
            console.error("Erreur création consultation:", error);
            throw error;
        }
    },

    // --------------------------------------------------------
    // SYMPTÔMES / DIAGNOSTICS / PRESCRIPTIONS / EXAMENS
    // --------------------------------------------------------

    addSymptome: async (consultationId, data) => {
        try {
            const response = await axiosInstance.post(ROUTES.medical.consultationsSymptomes(consultationId), data);
            return response.data;
        } catch (error) {
            console.error("Erreur ajout symptôme:", error);
            throw error;
        }
    },

    updateConsultation: async (consultationId, data) => {
        const response = await axiosInstance.patch(ROUTES.medical.consultationsParId(consultationId), data);
        return response.data;
    },

    addDiagnostic: async (consultationId, data) => {
        try {
            const response = await axiosInstance.post(ROUTES.medical.consultationsDiagnostics(consultationId), data);
            return response.data;
        } catch (error) {
            console.error("Erreur ajout diagnostic:", error);
            throw error;
        }
    },

    /**
     * Prescrit un médicament. Si le serveur signale une allergie connue, le médecin confirme
     * ou renonce ; renvoie null s'il renonce.
     */
    addPrescription: async (consultationId, data) => {
        const url = ROUTES.medical.consultationsPrescriptions(consultationId);
        try {
            return (await axiosInstance.post(url, data)).data;
        } catch (error) {
            const refus = error.response?.data;
            if (refus?.code !== 'ALLERGIE_CONNUE') {
                console.error("Erreur ajout prescription:", error);
                throw error;
            }
            if (!(await confirmerMalgreAllergie(data.nom, refus.allergies || []))) return null;
            return (await axiosInstance.post(url, { ...data, confirmer_allergie: true })).data;
        }
    },

    prescribeExam: async (consultationId, data) => {
        try {
            const response = await axiosInstance.post(ROUTES.medical.consultationsExamens(consultationId), data);
            return response.data;
        } catch (error) {
            console.error("Erreur prescription examen:", error);
            throw error;
        }
    },

    addOrientation: async (consultationId, data) => {
        const response = await axiosInstance.post(ROUTES.medical.consultationsOrientations(consultationId), data);
        return response.data;
    },

    saveExamResult: async (examenId, { resultats, observations = '', interpretation = '', doctor_id }) => {
        const response = await axiosInstance.post(ROUTES.medical.examensResultat(examenId), {
            resultats,
            observations,
            interpretation,
            doctor_id: doctor_id || '00000000-0000-0000-0000-000000000001',
        });
        return response.data;
    },

    // --------------------------------------------------------
    // EXAMENS (liste globale)
    // --------------------------------------------------------

    getExamens: async (params = {}) => {
        try {
            clearPatientCache();
            const response = await axiosInstance.get(ROUTES.medical.examens, { params });
            const payload = response.data?.results ?? response.data;
            const examens = Array.isArray(payload) ? payload : [];

            const enriched = await Promise.all(
                examens.map(async (examen) => {
                    let patientData = examen.patient_info
                        ? {
                            id: examen.patient_info.id,
                            nom: examen.patient_info.nom,
                            prenom: examen.patient_info.prenom,
                        }
                        : { id: examen.patient || null, nom: '', prenom: '' };
                    let datePrescription = examen.date_prescription || null;

                    if (!patientData.nom && examen.consultation) {
                        try {
                            const consResponse = await axiosInstance.get(ROUTES.medical.consultationsParId(examen.consultation));
                            const consultation = consResponse.data;
                            datePrescription = datePrescription || consultation.date_heure;

                            if (consultation.patient) {
                                const patient = await fetchPatientCached(consultation.patient);
                                patientData = {
                                    id: patient.id,
                                    nom: patient.nom,
                                    prenom: patient.prenom
                                };
                            }
                        } catch (e) {
                            console.warn("Impossible de récupérer le patient pour l'examen", examen.id, e);
                        }
                    }

                    return {
                        ...examen,
                        patient: patientData,
                        date_prescription: datePrescription
                    };
                })
            );
            return enriched;
        } catch (error) {
            console.error("Erreur récupération examens:", error);
            throw error;
        }
    },

    // --------------------------------------------------------
    // HOSPITALISATIONS
    // --------------------------------------------------------

    getHospitalisations: async (params = {}) => {
        try {
            clearPatientCache();
            const response = await axiosInstance.get(ROUTES.medical.hospitalisations, { params });
            const hosps = response.data.results || response.data;

            const enriched = await Promise.all(
                hosps.map(async (hosp) => {
                    try {
                        const patient = await fetchPatientCached(hosp.patient);
                        return {
                            ...hosp,
                            patient: {
                                id: patient.id,
                                nom: patient.nom,
                                prenom: patient.prenom,
                                sexe: patient.sexe,
                                age: patient.age
                            }
                        };
                    } catch {
                        return {
                            ...hosp,
                            patient: {
                                id: hosp.patient,
                                nom: "Inconnu",
                                prenom: "",
                                sexe: "-",
                                age: null
                            }
                        };
                    }
                })
            );
            return enriched;
        } catch (error) {
            console.error("Erreur récupération hospitalisations:", error);
            throw error;
        }
    },

    createHospitalisation: async (visiteId, data) => {
        try {
            const response = await axiosInstance.post(ROUTES.medical.visitesHospitalisations(visiteId), data);
            return response.data;
        } catch (error) {
            console.error("Erreur création hospitalisation:", error);
            throw error;
        }
    },

    // --------------------------------------------------------
    // RENDEZ-VOUS
    // --------------------------------------------------------

    getAppointments: async () => {
        try {
            clearPatientCache();
            const response = await axiosInstance.get(ROUTES.medical.patientRendezVous);
            const rdvs = response.data.results || response.data;

            const enriched = await Promise.all(
                rdvs.map(async (rdv) => {
                    try {
                        const patient = await fetchPatientCached(rdv.patient);
                        return {
                            ...rdv,
                            patient: {
                                id: patient.id,
                                nom: patient.nom,
                                prenom: patient.prenom
                            }
                        };
                    } catch {
                        // Sans visite ouverte dans son service, le médecin n'a pas encore
                        // accès au dossier complet (404) : on affiche l'identité fournie
                        // avec le rendez-vous, au lieu d'« Inconnu » (RDV-A1).
                        const p = patientFromAppointment(rdv);
                        return {
                            ...rdv,
                            patient: { id: p.id, nom: p.nom, prenom: p.prenom }
                        };
                    }
                })
            );
            return enriched;
        } catch (error) {
            console.error("Erreur récupération rendez-vous:", error);
            throw error;
        }
    },

    // --------------------------------------------------------
    // VISITES
    // --------------------------------------------------------

    /**
     * Récupérer l'historique des visites d'un patient.
     */
    getPatientVisites: async (patientId) => {
        try {
            // Filtre côté serveur : la liste complète est paginée, et les visites du
            // patient au-delà de la première page manquaient à l'historique (CLO-3).
            const response = await axiosInstance.get(ROUTES.medical.visites, { params: { patient: patientId } });
            const allVisites = response.data.results || response.data;
            const patientVisites = allVisites.filter(v => String(v.patient) === String(patientId));

            // Le médecin voit aussi les soins donnés par l'infirmier (DOS-A1).
            let tousSoins = [];
            try {
                const soinsResponse = await axiosInstance.get(ROUTES.medical.patientsSoins(patientId));
                tousSoins = soinsResponse.data.results || soinsResponse.data;
            } catch (e) {
                console.warn("Impossible de charger les soins du patient", e);
            }

            const enriched = await Promise.all(
                patientVisites.map(async (visite) => {
                    let consultations = [];
                    try {
                        const consResponse = await axiosInstance.get(ROUTES.medical.consultations, {
                            params: { visite: visite.id }
                        });
                        consultations = consResponse.data.results || consResponse.data;
                        consultations = consultations.filter(c => c.visite === visite.id);
                    } catch (e) {
                        console.warn("Impossible de charger les consultations pour la visite", visite.id, e);
                    }

                    const examens = consultations.flatMap(c => c.examens || []);

                    return {
                        ...visite,
                        consultations,
                        examens,
                        soins: tousSoins.filter(s => s.visite === visite.id)
                    };
                })
            );

            return enriched.sort((a, b) => new Date(b.date_heure) - new Date(a.date_heure));
        } catch (error) {
            console.error("Erreur récupération visites patient:", error);
            throw error;
        }
    },

    /**
     * Mettre à jour le statut d'une visite (ex: terminer la consultation).
     */
    /**
     * Le médecin a fini : la visite quitte sa salle d'attente et attend la sortie,
     * enregistrée par l'accueil une fois tout payé (RG-WP-005, fig. 3.9 de Serena).
     */
    terminerSoins: async (visiteId) => {
        const response = await axiosInstance.post(ROUTES.medical.visitesTerminerSoins(visiteId));
        return response.data;
    },

    updateVisiteStatus: async (visiteId, statut) => {
        try {
            const response = await axiosInstance.patch(ROUTES.medical.visitesParId(visiteId), { statut });
            return response.data;
        } catch (error) {
            console.error("Erreur mise à jour statut visite:", error);
            throw error;
        }
    },
};
