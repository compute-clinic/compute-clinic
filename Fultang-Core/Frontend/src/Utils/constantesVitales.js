/**
 * Contrôle des constantes vitales à l'écran du triage (rapport de Serena, § 4.4.6).
 *
 * Mêmes plages que le serveur (patient_informations/vital_thresholds.py) : une valeur
 * impossible est signalée avant la confirmation, au lieu d'apparaître dans le
 * récapitulatif comme si elle était normale (« 60 °C » sans alerte).
 */
export const PLAGES = {
    temperature: { min: 34, max: 42, unite: '°C', libelle: 'Température' },
    taux_oxygene: { min: 50, max: 100, unite: '%', libelle: 'Saturation en oxygène' },
    pouls: { min: 30, max: 220, unite: 'bpm', libelle: 'Pouls' },
    poids: { min: 0.5, max: 300, unite: 'kg', libelle: 'Poids' },
    taille: { min: 30, max: 250, unite: 'cm', libelle: 'Taille' },
    frequence_respiratoire: { min: 8, max: 60, unite: '/min', libelle: 'Fréquence respiratoire' },
    glycemie: { min: 0.3, max: 5, unite: 'g/L', libelle: 'Glycémie' },
};

const nombre = (v) => Number(String(v).replace(',', '.').trim());
const fr = (x) => String(x).replace('.', ',');

/** « 12/8 » (cmHg) devient « 120/80 » (mmHg), comme sur le serveur. */
export const normaliserTension = (valeur) => {
    const m = String(valeur || '').replace(/\s/g, '').match(/^(\d{1,3})\/(\d{1,3})$/);
    if (!m) return valeur;
    let [s, d] = [Number(m[1]), Number(m[2])];
    if (s < 30 && d < 30) { s *= 10; d *= 10; }
    return `${s}/${d}`;
};

/** Message d'erreur pour une constante, ou null si la valeur est vide ou plausible. */
export const verifierConstante = (nom, valeur) => {
    if (valeur === null || valeur === undefined || String(valeur).trim() === '') return null;
    if (nom === 'tension_arterielle') {
        const m = String(normaliserTension(valeur)).match(/^(\d{1,3})\/(\d{1,3})$/);
        if (!m) return 'Tension artérielle : écrivez-la « 120/80 » ou « 12/8 ».';
        const [s, d] = [Number(m[1]), Number(m[2])];
        if (s < 60 || s > 250 || d < 40 || d > 150) {
            return 'Tension artérielle impossible : entre 60/40 et 250/150 mmHg (6/4 à 25/15).';
        }
        if (s <= d) return 'Tension artérielle : le premier chiffre (systolique) doit être plus grand que le second.';
        return null;
    }
    const p = PLAGES[nom];
    if (!p) return null;
    const v = nombre(valeur);
    if (Number.isNaN(v)) return `${p.libelle} : écrivez un nombre.`;
    if (v < p.min || v > p.max) {
        return `${p.libelle} impossible : ${fr(v)} ${p.unite}. Vérifiez la mesure (valeurs admises : ${fr(p.min)} à ${fr(p.max)} ${p.unite}).`;
    }
    return null;
};

/** Toutes les erreurs d'un formulaire de triage, sous la forme { champ: message }. */
export const verifierConstantes = (parametres) => {
    const erreurs = {};
    [...Object.keys(PLAGES), 'tension_arterielle'].forEach((nom) => {
        const msg = verifierConstante(nom, parametres?.[nom]);
        if (msg) erreurs[nom] = msg;
    });
    return erreurs;
};
