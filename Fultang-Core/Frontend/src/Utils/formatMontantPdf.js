/**
 * Montant pour un PDF jsPDF : « 150 000 ».
 *
 * Intl.NumberFormat('fr-FR') sépare les milliers par une espace fine insécable
 * (U+202F) que la police standard de jsPDF ne sait pas dessiner : le PDF
 * affichait « 1 / 5 0 0 » au lieu de « 1 500 » (CM-R7, CM-S1-05).
 * On garde le format français mais avec une espace ordinaire.
 */
export function formatMontantPdf(valeur) {
    const nombre = Number(valeur);
    if (!Number.isFinite(nombre)) return "0";
    return new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 })
        .format(nombre)
        .replace(/[\u202F\u00A0]/g, " ");
}
