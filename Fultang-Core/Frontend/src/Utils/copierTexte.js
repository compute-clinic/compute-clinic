/** Copie un texte, y compris hors contexte sécurisé (application ouverte par l'adresse IP du poste). */
export async function copierTexte(texte) {
    if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(texte);
        return;
    }
    const zone = document.createElement('textarea');
    zone.value = texte;
    zone.setAttribute('readonly', '');
    zone.style.position = 'fixed';
    zone.style.opacity = '0';
    document.body.appendChild(zone);
    zone.select();
    const ok = document.execCommand('copy');
    document.body.removeChild(zone);
    if (!ok) throw new Error('copie refusée');
}
