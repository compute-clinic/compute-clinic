/** Messages d'erreur API en français (CORR-A4-013). */

const FIELD_LABELS = {
    nom: 'Nom',
    prenom: 'Prénom',
    contact: 'Téléphone',
    email: 'E-mail',
    date_naissance: 'Date de naissance',
    date_heure: 'Date et heure',
    date_embauche: "Date d'embauche",
    profession: 'Profession',
    numero_securite_sociale: 'N° sécurité sociale',
    code_identifiant: 'Code identifiant',
    pays: 'Pays',
    ville: 'Ville',
    quartier: 'Quartier',
    poste: 'Poste',
    service: 'Service',
    nb_places_total: 'Capacité',
    nb_lits: 'Lits',
    nb_etages: 'Niveaux',
    etage: 'Étage',
    batiment: 'Bâtiment',
    numero: 'Numéro',
    code: 'Code',
    personnel_id: 'Agent',
    type_contrat: 'Type de contrat',
    salaire_base: 'Salaire de base',
    date_debut: 'Date de début',
    date_fin: 'Date de fin',
    creneau: 'Créneau',
    date: 'Date',
    periode: 'Période',
    commentaire: 'Commentaire',
    type_conge: 'Type de congé',
    patient: 'Patient',
    motif: 'Motif',
    detail: 'Détail',
    non_field_errors: 'Erreur',
};

// Messages généraux : affichés tels quels, sans libellé technique devant
// (avant : « non_field_errors: temperature hors plage… » à l'écran du triage).
const MESSAGES_GENERAUX = new Set(['detail', 'error', 'non_field_errors', 'message']);
// Clés techniques renvoyées avec certaines erreurs : jamais montrées à l'utilisateur.
const CLES_TECHNIQUES = new Set(['code', 'status', 'visite_id', 'paiement_expire_le']);

// Messages par défaut de Django REST Framework, en anglais : jamais montrés tels quels.
const MESSAGES_DRF_ANGLAIS = new Set([
    'You do not have permission to perform this action.',
    'Authentication credentials were not provided.',
    'Given token not valid for any token type',
]);

const formatFieldErrors = (data) => {
    if (!data || typeof data !== 'object') return null;
    const parts = [];
    Object.entries(data).forEach(([key, val]) => {
        // Un identifiant technique (« visite_id ») ne se montre pas ; un refus portant sur un
        // champ « …_id » (liste de messages, ex. personnel_id) se montre, avec son libellé.
        if (CLES_TECHNIQUES.has(key) || (key.endsWith('_id') && !Array.isArray(val))) return;
        const label = FIELD_LABELS[key] || key.replace(/_/g, ' ');
        const msg = Array.isArray(val) ? val.join(' ') : String(val);
        if (MESSAGES_GENERAUX.has(key)) parts.unshift(msg);
        else parts.push(`${label} : ${msg}`);
    });
    return parts.length ? parts.join(' — ') : null;
};

export const formatApiError = (error, fallback = "Une erreur est survenue. Réessayez ou contactez l'administrateur.") => {
    if (!error) return fallback;
    if (typeof error === 'string') return error;
    const status = error.response?.status;
    const data = error.response?.data;

    if (status === 401) return 'Session expirée — veuillez vous reconnecter.';
    // Refus d'une règle de l'établissement (résultats remis au médecin seulement, caisse…) :
    // le serveur en donne la raison, en français ; on la montre au lieu d'un message général.
    const raison = typeof data?.detail === 'string' && !MESSAGES_DRF_ANGLAIS.has(data.detail) ? data.detail : null;
    if (status === 403) return raison || "Vous n'avez pas les droits pour cette action.";
    if (status === 404) return 'Ressource introuvable.';
    if (status === 402) return data?.error || raison || 'Paiement requis avant cette action.';
    if (status >= 500) return 'Le serveur est indisponible — réessayez dans quelques instants.';

    const formatted = formatFieldErrors(data);
    if (formatted) return formatted;
    if (error.message && !error.message.startsWith('Request failed')) return error.message;
    return fallback;
};
