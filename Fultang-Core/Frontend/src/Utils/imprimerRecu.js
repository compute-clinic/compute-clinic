import { APP_NAME } from '../constants/branding.js';
import { getRecu } from '../services/facturesPatientApi.js';

const echapper = (texte) => String(texte ?? '').replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
));
const fcfa = (v) => `${new Intl.NumberFormat('fr-FR').format(Number(v) || 0)} FCFA`;
const ligne = (libelle, valeur) => (valeur ? `<tr><th>${libelle}</th><td>${echapper(valeur)}</td></tr>` : '');

export const pageRecu = (r) => `<!DOCTYPE html><html lang="fr"><head><meta charset="UTF-8">
<title>${r.est_validee ? 'Reçu' : 'Quittance'} ${echapper(r.numero)}</title><style>
body{font-family:Arial,sans-serif;color:#222;padding:32px;max-width:720px;margin:auto}
h1{color:#1e40af;text-align:center;font-size:22px;margin:0}
h2{text-align:center;font-size:18px;border:1.5px solid #1e40af;background:#eff6ff;padding:10px;margin:18px 0}
table{width:100%;border-collapse:collapse;font-size:14px}th{text-align:left;color:#555;width:38%;font-weight:normal}
th,td{padding:7px 4px;border-bottom:1px solid #e5e7eb}td{font-weight:bold}
.montant{text-align:center;margin:24px 0;padding:16px;border:1px solid #d1d5db;border-radius:6px}
.chiffres{font-size:28px;font-weight:bold;color:#047857}.lettres{font-style:italic;margin-top:6px}
.annule{text-align:center;color:#b91c1c;border:2px solid #b91c1c;padding:8px;font-weight:bold;margin:12px 0}
.signatures{display:flex;justify-content:space-between;margin-top:56px;font-size:12px}
.signatures div{border-top:1px solid #333;width:40%;text-align:center;padding-top:8px}
</style></head><body>
<h1>${echapper(APP_NAME)}</h1>
<h2>${r.est_validee ? 'REÇU' : 'QUITTANCE NON VALIDÉE'} N° ${echapper(r.numero)}</h2>
${r.est_annulee ? `<div class="annule">REÇU ANNULÉ — ${echapper(r.motif_annulation)}</div>` : ''}
<table>
${ligne('Date', new Date(r.date).toLocaleString('fr-FR'))}
${ligne('Reçu de', r.payeur)}
${ligne('Motif', r.motif)}
${ligne('Mode de paiement', r.mode_paiement_libelle)}
${ligne('Facture', r.facture?.numero)}
${ligne('Montant de la facture', r.facture && fcfa(r.facture.montant_total))}
${ligne('Reste à payer', r.facture && fcfa(r.facture.reste_du))}
${ligne('Dont trop-perçu', Number(r.trop_percu) > 0 && fcfa(r.trop_percu))}
${ligne('Encaissé par', r.encaisse_par)}
</table>
<div class="montant"><div class="chiffres">${fcfa(r.montant)}</div>
<div class="lettres">Arrêté à la somme de : ${echapper(r.montant_en_lettres)}</div></div>
<div class="signatures"><div>Le payeur</div><div>La caisse</div></div>
</body></html>`;

/**
 * Imprime le reçu d'une quittance. Le contenu vient toujours du serveur : montant en
 * lettres, solde de la facture et mention « annulé » à jour.
 * La fenêtre s'ouvre avant l'appel : ouverte après, le navigateur la bloquerait.
 */
export async function imprimerRecu(quittanceId) {
    const fenetre = window.open('', '_blank');
    if (!fenetre) throw new Error("La fenêtre d'impression a été bloquée par le navigateur : autorisez-la pour ce site.");
    try {
        const recu = await getRecu(quittanceId);
        fenetre.document.write(pageRecu(recu));
        fenetre.document.close();
        fenetre.focus();
        setTimeout(() => fenetre.print(), 400);
    } catch (e) {
        fenetre.close();
        throw e;
    }
}
