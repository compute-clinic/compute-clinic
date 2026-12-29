const pad = (n) => String(n).padStart(2, '0');

/** Date locale AAAA-MM-JJ (toISOString donnerait la veille entre minuit et 1 h). */
export const dateDuJour = () => {
    const d = new Date();
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};

/**
 * Exercice de travail, même règle que le serveur : autour du 1er janvier, deux exercices sont
 * ouverts à la fois ; c'est celui qui couvre aujourd'hui, sinon le plus récent des ouverts.
 */
export const trouverExerciceActif = (exercices) => {
    const jour = dateDuJour();
    const ouverts = (exercices || [])
        .filter((e) => e.statut === 'ouvert')
        .sort((a, b) => b.annee - a.annee);
    return ouverts.find((e) => e.date_debut <= jour && jour <= e.date_fin) || ouverts[0];
};
