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

/**
 * Demande au médecin de confirmer une prescription malgré une allergie connue, dans une fenêtre
 * de l'application (et non une fenêtre du navigateur). Renvoie une promesse : true = prescrire.
 */
export const confirmerMalgreAllergie = async (nomMedicament, conflits) => {
    const { Modal } = await import('antd');
    const allergenes = conflits.map((a) => a.declencheur || a.nom).join(', ');
    const manifestation = conflits[0]?.manifestation ? ` (${conflits[0].manifestation})` : '';
    return new Promise((resolve) => {
        Modal.confirm({
            title: 'Alerte allergie',
            content: `Ce patient est allergique à ${allergenes}${manifestation}. Prescrire « ${nomMedicament} » quand même ?`,
            okText: 'Prescrire quand même',
            cancelText: 'Ne pas prescrire',
            okButtonProps: { danger: true },
            onOk: () => resolve(true),
            onCancel: () => resolve(false),
        });
    });
};
