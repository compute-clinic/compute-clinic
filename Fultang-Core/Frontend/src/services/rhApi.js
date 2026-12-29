/**
 * Gestion RH (Sprint 2) : contrats, congés, planning, paie et chiffres de l'accueil RH.
 * Les erreurs remontent telles quelles : formatApiError les met en phrases.
 */
import axiosInstance from '../Utils/axiosInstance';
import { ROUTES, urlPasserelle } from '../constants/apiRoutes';

const R = ROUTES.personnel;
const url = (chemin) => urlPasserelle('personnel', chemin);
const donnees = (reponse) => reponse.data;

export const getTableauRh = () => axiosInstance.get(url(R.tableauRh)).then(donnees);

// Contrats
export const getContrats = (params = {}) => axiosInstance.get(url(R.contrats), { params }).then(donnees);
export const createContrat = (corps) => axiosInstance.post(url(R.contrats), corps).then(donnees);
export const updateContrat = (id, corps) => axiosInstance.patch(url(R.contratsParId(id)), corps).then(donnees);
export const terminerContrat = (id, corps) => axiosInstance.post(url(R.contratsTerminer(id)), corps).then(donnees);

// Congés
export const getConges = (params = {}) => axiosInstance.get(url(R.conges), { params }).then(donnees);
export const demanderConge = (corps) => axiosInstance.post(url(R.conges), corps).then(donnees);
export const deciderConge = (id, action, corps = {}) => axiosInstance.post(url(R.congesAction(id, action)), corps).then(donnees);
export const getSoldeConge = (params = {}) => axiosInstance.get(url(R.congesSolde), { params }).then(donnees);

// Planning
export const getPlanning = (params = {}) => axiosInstance.get(url(R.planning), { params }).then(donnees);
export const createCreneau = (corps) => axiosInstance.post(url(R.planning), corps).then(donnees);
export const deleteCreneau = (id) => axiosInstance.delete(url(R.planningParId(id))).then(donnees);

// Paie
export const getFichesPaie = (params = {}) => axiosInstance.get(url(R.paie), { params }).then(donnees);
export const calculerPaie = (periode) => axiosInstance.post(url(R.paieCalculer), { periode }).then(donnees);
export const validerFichePaie = (id) => axiosInstance.post(url(R.paieValider(id))).then(donnees);

// Chef de service (le directeur nomme)
export const nommerChefService = (serviceId, personnelId) =>
    axiosInstance.post(url(R.servicesNommerChef(serviceId)), { personnel_id: personnelId || null }).then(donnees);

export const TYPES_CONTRAT = [
    { value: 'CDI', label: 'CDI' },
    { value: 'CDD', label: 'CDD' },
    { value: 'STAGE', label: 'Stage' },
    { value: 'VACATION', label: 'Vacation' },
    { value: 'PRESTATION', label: 'Prestation de service' },
];

export const TYPES_CONGE = [
    { value: 'ANNUEL', label: 'Congé annuel' },
    { value: 'MALADIE', label: 'Congé maladie' },
    { value: 'MATERNITE', label: 'Congé de maternité' },
    { value: 'PATERNITE', label: 'Congé de paternité' },
    { value: 'EXCEPTIONNEL', label: 'Permission exceptionnelle' },
    { value: 'SANS_SOLDE', label: 'Congé sans solde' },
];

export const CRENEAUX = [
    { value: 'MATIN', label: 'Matin', heures: '7 h – 15 h', couleur: 'gold' },
    { value: 'SOIR', label: 'Soir', heures: '15 h – 23 h', couleur: 'orange' },
    { value: 'NUIT', label: 'Nuit', heures: '23 h – 7 h', couleur: 'geekblue' },
    { value: 'GARDE_24H', label: 'Garde 24 h', heures: '24 h', couleur: 'red' },
];

export const COULEUR_STATUT_CONGE = { DEMANDE: 'gold', APPROUVE: 'green', REFUSE: 'red', ANNULE: 'default' };
export const COULEUR_STATUT_CONTRAT = { EN_COURS: 'green', TERMINE: 'default', RESILIE: 'red' };

export const formaterFcfa = (montant) =>
    `${Number(montant || 0).toLocaleString('fr-FR', { maximumFractionDigits: 0 })} FCFA`;
