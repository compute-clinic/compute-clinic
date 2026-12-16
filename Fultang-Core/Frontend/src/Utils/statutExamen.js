/** Libellés des statuts d'un examen (EN_ATTENTE, PRELEVE, REALISE, VALIDE), quelle que soit la casse reçue. */
export const LIBELLES_STATUT_EXAMEN = {
    EN_ATTENTE: 'En attente du prélèvement',
    PRELEVE: 'Prélevé',
    REALISE: 'Résultat saisi',
    VALIDE: 'Validé',
};

export const libelleStatutExamen = (statut) =>
    LIBELLES_STATUT_EXAMEN[String(statut || '').toUpperCase()] || statut || '';
