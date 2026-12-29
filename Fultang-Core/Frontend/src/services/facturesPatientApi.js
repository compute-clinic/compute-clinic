/** Factures patient, reçus et avoirs (comptabilité financière, package 2). */
import axiosInstanceCompta from '../Utils/axiosInstanceCompta';
import { ROUTES } from '../constants/apiRoutes';

const R = ROUTES.comptaFinanciere;
const donnees = (promesse) => promesse.then((r) => r.data);

export const getFacturesPatient = (params = {}) => donnees(axiosInstanceCompta.get(R.facturesPatient, { params }));
/** `encaissement` (facultatif) : facture et reçu sont créés ensemble, ou pas du tout. */
export const facturerPatient = (corps) => donnees(axiosInstanceCompta.post(R.facturesPatient, corps));
/** Tarifs actifs de l'établissement, pour remplir une ligne de facture. */
export const chercherTarifs = (search) => donnees(axiosInstanceCompta.get(R.prestationsDeService, { params: { search, actif: true } }));
export const encaisserFacture = (id, corps) => donnees(axiosInstanceCompta.post(R.facturesPatientEncaisser(id), corps));
export const creerAvoir = (id, corps) => donnees(axiosInstanceCompta.post(R.facturesPatientAvoir(id), corps));
export const getHistoriqueFacture = (id) => donnees(axiosInstanceCompta.get(R.facturesPatientHistorique(id)));
export const getRecu = (id) => donnees(axiosInstanceCompta.get(R.quittancesRecu(id)));
export const annulerRecu = (id, motif) => donnees(axiosInstanceCompta.post(R.quittancesAnnuler(id), { motif }));
