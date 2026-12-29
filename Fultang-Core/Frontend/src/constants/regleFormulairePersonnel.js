/**
 * Règle unique des fenêtres d'ajout et de modification d'un agent (recette du 29/12, P2) :
 * - la catégorie découle du poste ; quand tous les postes proposés sont d'une même catégorie,
 *   elle est figée (ex. comptes de direction → « Personnel administratif ») ;
 * - les comptes de direction (RH, administrateur, directeur) appartiennent au service
 *   « Administration » : le champ est figé sur ce service, jamais laissé vide ni libre.
 */
import { POSTE_CATEGORIES, getServiceId } from './personnelPostes';

export const POSTES_DIRECTION = ['rh', 'admin', 'directeur'];

export function categorieDuPoste(poste) {
    return Object.keys(POSTE_CATEGORIES).find((cle) => POSTE_CATEGORIES[cle].postes.includes(poste)) || '';
}

/** La catégorie commune à tous les postes proposés, ou '' s'ils sont de plusieurs catégories. */
export function categorieImposee(postesProposes) {
    const categories = new Set((postesProposes || []).map((p) => categorieDuPoste(p.value ?? p)));
    return categories.size === 1 ? [...categories][0] : '';
}

const normaliser = (texte) => String(texte || '').normalize('NFD').replace(/[̀-ͯ]/g, '').trim().toLowerCase();

/** Le service « Administration » de l'établissement, s'il existe. */
export function serviceAdministration(services) {
    return (services || []).find((s) => normaliser(s.nom_service || s.nom) === 'administration') || null;
}

/** Service imposé par le poste : { id, nom } pour un compte de direction, sinon null (choix libre). */
export function serviceImpose(poste, services) {
    if (!POSTES_DIRECTION.includes(poste)) return null;
    const admin = serviceAdministration(services);
    return admin ? { id: String(getServiceId(admin)), nom: admin.nom_service || admin.nom } : { id: '', nom: 'Administration (service à créer)' };
}
