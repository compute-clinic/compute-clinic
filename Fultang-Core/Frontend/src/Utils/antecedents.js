/**
 * Libellé lisible d'un antécédent (RG-WP-008).
 *
 * L'intitulé saisi au triage est dans `nom` ; plusieurs écrans n'affichaient que
 * `description` (souvent vide) : l'asthme saisi par l'infirmière n'apparaissait pas.
 */
const TYPES = { MEDICAL: 'médical', CHIRURGICAL: 'chirurgical', FAMILIAL: 'familial' };

export const libelleAntecedent = (a) => {
    if (!a) return '';
    const titre = (a.nom || '').trim() || (a.description || '').trim() || 'Antécédent sans intitulé';
    const type = TYPES[a.type] ? ` (${TYPES[a.type]})` : '';
    const date = a.date ? `, ${new Date(a.date).toLocaleDateString('fr-FR')}` : '';
    const detail = a.nom && a.description ? ` — ${a.description}` : '';
    return `${titre}${type}${date}${detail}`;
};

export const listeAntecedents = (antecedents) =>
    (antecedents || []).map(libelleAntecedent).filter(Boolean).join(' ; ');
