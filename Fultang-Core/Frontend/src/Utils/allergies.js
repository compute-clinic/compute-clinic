/**
 * Sécurité du patient : un médicament prescrit correspond-il à une allergie connue ?
 *
 * CON-3 : la pénicilline était prescrite à un patient allergique à la pénicilline
 * sans aucune alerte. Contrôle simple sur le nom (déclencheur saisi au triage) et
 * sur quelques familles courantes ; il ne remplace pas la vigilance du soignant.
 */
const normaliser = (t) => String(t || '')
    .normalize('NFKD').replace(/[̀-ͯ]/g, '')
    .toLowerCase().trim();

// Familles : une allergie à la pénicilline concerne aussi l'amoxicilline, etc.
const FAMILLES = {
    penicilline: ['penicilline', 'amoxicilline', 'ampicilline', 'oxacilline', 'cloxacilline', 'augmentin', 'extencilline'],
    sulfamide: ['sulfamide', 'sulfamethoxazole', 'cotrimoxazole', 'bactrim'],
    aspirine: ['aspirine', 'acide acetylsalicylique', 'ains', 'ibuprofene', 'diclofenac'],
    quinine: ['quinine'],
};

const motsDe = (declencheur) => {
    const d = normaliser(declencheur);
    if (!d) return [];
    for (const [famille, membres] of Object.entries(FAMILLES)) {
        if (d.includes(famille) || membres.some((m) => d.includes(m))) return [d, ...membres];
    }
    return [d];
};

/** Allergies du patient qui concernent ce médicament (liste vide si aucune). */
export const allergiesEnConflit = (nomMedicament, allergies) => {
    const med = normaliser(nomMedicament);
    if (!med || !Array.isArray(allergies)) return [];
    return allergies.filter((a) => motsDe(a.declencheur || a.nom).some((mot) => mot && med.includes(mot)));
};
