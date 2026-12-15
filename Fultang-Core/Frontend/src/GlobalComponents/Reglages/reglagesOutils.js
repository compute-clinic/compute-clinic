/**
 * Outils communs aux écrans des réglages métier (catalogue du document de l'Axe 1,
 * servi par le service des établissements).
 */

/** Égalité de deux valeurs de réglage (nombres, textes, listes, tableaux). */
export const egal = (a, b) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null);

/** Valeur lisible d'un réglage, pour l'historique et les récapitulatifs. */
export function valeurLisible(entree, valeur, etablissements = []) {
    if (!entree) return String(valeur ?? '');
    if (valeur === undefined || valeur === null || valeur === '') return '—';
    switch (entree.type) {
        case 'booleen':
            return valeur ? 'Oui' : 'Non';
        case 'choix':
            return entree.libelles_choix?.[valeur] || String(valeur);
        case 'liste':
            return valeur.length ? valeur.map((v) => entree.libelles_choix?.[v] || v).join(', ') : 'Aucune';
        case 'tableau':
            return valeur.length ? `${valeur.length} ligne(s)` : 'Vide';
        case 'etablissements': {
            if (!valeur.length) return 'Aucun';
            const noms = Object.fromEntries(etablissements.map((e) => [e.identifier, e.name]));
            return valeur.map((v) => noms[v] || v).join(', ');
        }
        case 'entier':
            if (!entree.unite) return String(valeur);
            // « 1 jour », « 0 jour », mais « 3 jours »
            return `${Number(valeur).toLocaleString('fr-FR')} ${entree.unite === 'jours' && Math.abs(valeur) < 2 ? 'jour' : entree.unite}`;
        default:
            return String(valeur);
    }
}

/** Valeur vide d'une ligne de tableau, selon ses colonnes. */
export function ligneVide(colonnes) {
    return Object.fromEntries(colonnes.map((c) => [c.cle, c.type === 'nombre' ? 0 : c.type === 'choix' ? c.choix[0] : '']));
}

/** Groupe les entrées du catalogue par domaine, dans l'ordre du catalogue. */
export function parDomaine(catalogue) {
    const ordre = [];
    const groupes = {};
    catalogue.forEach((e) => {
        if (!groupes[e.domaine_libelle]) {
            groupes[e.domaine_libelle] = [];
            ordre.push(e.domaine_libelle);
        }
        groupes[e.domaine_libelle].push(e);
    });
    return ordre.map((domaine) => ({ domaine, entrees: groupes[domaine] }));
}
