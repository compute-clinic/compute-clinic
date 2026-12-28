import { useState, useEffect } from 'react';
import { Modal, AutoComplete, Input } from 'antd';
import { DollarSign, X, Printer, History, Wallet, AlertTriangle } from 'lucide-react';
import PropTypes from 'prop-types';
import { getPatientQuittances } from '../../services/quittancesApi';
import { encaisserFacture, facturerPatient } from '../../services/facturesPatientApi';
import { getFicheEncaissement, getCaisseOuverte } from '../../services/caissierApi';
import PatientBillingPanel from './PatientBillingPanel.jsx';
import { useFeedback } from '../../contexts/FeedbackContext.jsx';
import Loader from '../../GlobalComponents/Loader';
import { MOTIFS_QUITTANCE } from '../../constants/motifsCaisse.js';
import { confirmVisitePaiement } from '../../services/visiteApi.js';
import { formatApiError } from '../../Utils/formatApiError.js';
import { imprimerRecu } from '../../Utils/imprimerRecu.js';
import { getMesReglages } from '../../services/tenantConfigApi.js';

const formatFcfa = (value) =>
    new Intl.NumberFormat('fr-FR').format(Number(value) || 0);


export default function PatientInvoiceModal({
    isOpen,
    onClose,
    patient,
    mode = 'facturer',
    onSuccess,
}) {
    PatientInvoiceModal.propTypes = {
        isOpen: PropTypes.bool.isRequired,
        onClose: PropTypes.func.isRequired,
        patient: PropTypes.object,
        mode: PropTypes.oneOf(['facturer', 'historique']),
        onSuccess: PropTypes.func,
    };

    const [quittances, setQuittances] = useState([]);
    const [loading, setLoading] = useState(false);
    const [submitting, setSubmitting] = useState(false);
    // Décoché : la facture est enregistrée, le patient paiera plus tard.
    const [encaisserMaintenant, setEncaisserMaintenant] = useState(true);
    // Facture déjà émise dont on encaisse le solde ; null : nouvelle facture.
    const [factureId, setFactureId] = useState(null);
    const [showPrintConfirm, setShowPrintConfirm] = useState(false);
    const [resultat, setResultat] = useState(null); // { facture, recu }
    const { showSuccess, showError, showWarning } = useFeedback();

    const [fiche, setFiche] = useState(null);
    const [ficheLoading, setFicheLoading] = useState(false);
    const [caisseOuverte, setCaisseOuverte] = useState(null);
    const [caisseLoading, setCaisseLoading] = useState(false);
    // Actes que cette quittance va payer (cochés par défaut). Entretiens de terrain :
    // le patient peut payer la consultation, l'examen ou les médicaments séparément.
    const [selection, setSelection] = useState([]);

    const prestations = fiche?.prestations_a_payer || patient?.prestations_a_payer || [];
    const choisies = prestations.filter((p) => selection.includes(p.id));
    const montantSuggere = choisies.reduce((s, p) => s + (Number(p.montant) || 0), 0);
    const facturesEnCours = fiche?.factures_en_cours || [];
    const factureChoisie = facturesEnCours.find((f) => f.id === factureId) || null;
    const basculer = (id) => setSelection((prev) => (
        prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    ));

    const [formData, setFormData] = useState({
        montant: '', // montant de la facture
        montant_recu: '', // argent remis par le payeur, au plus le solde dû
        payeur: '',
        motif: '',
        mode_paiement: 'especes',
        cheque_numero: '',
        cheque_banque: '',
        cheque_titulaire: '',
        mobile_numero: '',
        mobile_operateur: 'orange',
        mobile_reference: '',
        carte_numero: '',
        carte_reference: '',
        virement_banque: '',
        virement_reference: '',
        virement_date: new Date().toISOString().slice(0, 10),
        taux_couverture: '80',
    });

    const isFacturerMode = mode === 'facturer';

    const loadFiche = async () => {
        if (!patient?.id) return;
        setFicheLoading(true);
        try {
            const res = await getFicheEncaissement(patient.id);
            if (res.success) setFiche(res.data);
        } catch (err) {
            console.error('Fiche encaissement:', err);
        } finally {
            setFicheLoading(false);
        }
    };

    const loadCaisse = async () => {
        setCaisseLoading(true);
        try {
            const res = await getCaisseOuverte();
            setCaisseOuverte(res?.ouverte ? res.caisse : null);
        } catch {
            setCaisseOuverte(null);
        } finally {
            setCaisseLoading(false);
        }
    };

    // Réglage « assurance.active » de l'établissement : sans assurance, ce mode de paiement
    // n'est pas proposé (le serveur le refuse de toute façon). Réglages illisibles : proposé.
    const [assuranceActive, setAssuranceActive] = useState(true);
    // Réglage « caisse.excedent_autorise » : recevoir plus que le solde dû, après confirmation.
    const [excedentPermis, setExcedentPermis] = useState(false);
    const [excedentConfirme, setExcedentConfirme] = useState(false);
    useEffect(() => {
        if (!isOpen) return;
        getMesReglages()
            .then((r) => {
                setAssuranceActive(r?.valeurs?.['assurance.active'] !== false);
                setExcedentPermis(r?.valeurs?.['caisse.excedent_autorise'] === true);
            })
            .catch(() => { setAssuranceActive(true); setExcedentPermis(false); });
    }, [isOpen]);

    useEffect(() => {
        if (isOpen && patient) {
            loadQuittances();
            loadFiche();
            if (mode === 'facturer') loadCaisse();
            const prest = patient.prestations_a_payer || [];
            setSelection(prest.map((p) => p.id));
            const montant =
                patient.montant_restant_total ??
                patient.montant_restant ??
                patient.montant_total_suggere ??
                prest.reduce((s, p) => s + (Number(p.montant) || 0), 0);
            const motif =
                patient.motif_caisse ||
                prest.map((p) => p.libelle).join(' ; ') ||
                'Paiement prestations médicales';
            setFormData((prev) => ({
                ...prev,
                montant: montant ? String(montant) : '',
                montant_recu: montant ? String(montant) : '',
                payeur: `${patient.prenom || ''} ${patient.nom || ''}`.trim(),
                motif,
                mode_paiement: 'especes',
            }));
            setEncaisserMaintenant(true);
            setExcedentConfirme(false);
            setFactureId(null);
            setResultat(null);
        }
    }, [isOpen, patient?.id]);

    useEffect(() => {
        if (fiche && isFacturerMode) {
            const aPayer = fiche.prestations_a_payer || [];
            setSelection(aPayer.map((p) => p.id));
            // Plus rien à facturer mais un solde dû : on propose directement de l'encaisser.
            setFactureId(aPayer.length === 0 ? (fiche.factures_en_cours?.[0]?.id ?? null) : null);
        }
    }, [fiche, mode, isFacturerMode]);

    // Montant et motif suivent les actes cochés.
    useEffect(() => {
        if (!isFacturerMode) return;
        setExcedentConfirme(false);
        if (factureChoisie) {
            const reste = String(factureChoisie.reste_du);
            setFormData((prev) => ({ ...prev, montant: reste, montant_recu: reste, motif: factureChoisie.motif }));
        } else if (prestations.length > 0) {
            const montant = montantSuggere ? String(montantSuggere) : '';
            setFormData((prev) => ({
                ...prev, montant, montant_recu: montant,
                motif: (choisies.map((p) => p.libelle).join(' ; ') || prev.motif).slice(0, 300),
            }));
        }
    }, [selection.join('|'), fiche, factureId]);

    const du = Number(formData.montant) || 0;
    const estAssurance = formData.mode_paiement === 'assurance';
    const partAssurance = Math.round((du * (Number(formData.taux_couverture) || 0)) / 100);
    const recuSaisi = estAssurance ? partAssurance : Number(formData.montant_recu) || 0;
    const excedent = Math.max(0, recuSaisi - du);
    const encaisse = encaisserMaintenant || !!factureChoisie;

    const loadQuittances = async () => {
        if (!patient?.id) return;
        setLoading(true);
        try {
            const response = await getPatientQuittances(patient.id);
            if (response.success) {
                setQuittances(response.data || []);
            }
        } catch (error) {
            console.error('Error loading quittances:', error);
            showError('Erreur lors du chargement des quittances.', 'Échec');
        } finally {
            setLoading(false);
        }
    };

    const handleInputChange = (e) => {
        const { name, value } = e.target;
        if (name === 'mobile_numero') {
            setFormData((prev) => ({
                ...prev,
                [name]: value.replace(/\D/g, '').slice(0, 9),
            }));
            return;
        }
        if (name === 'carte_numero') {
            setFormData((prev) => ({
                ...prev,
                [name]: value.replace(/\D/g, '').slice(0, 4),
            }));
            return;
        }
        setFormData((prev) => ({ ...prev, [name]: value }));
    };

    const handleSubmit = async (e) => {
        e.preventDefault();

        if (encaisse && !caisseOuverte) {
            showError(
                'Aucune caisse ouverte actuellement. Ouvrez la caisse journalière avant d\'encaisser.',
                'Caisse fermée',
            );
            return;
        }
        if (!du || !formData.motif) {
            showWarning('Veuillez remplir le montant et le motif.', 'Champs requis');
            return;
        }
        if (!factureChoisie && prestations.length > 0 && choisies.length === 0) {
            showWarning('Cochez au moins un acte à facturer.', 'Aucun acte choisi');
            return;
        }
        if (encaisse) {
            if (recuSaisi <= 0) {
                showWarning('Indiquez le montant reçu.', 'Montant');
                return;
            }
            if (excedent && !(excedentPermis && excedentConfirme && !estAssurance)) {
                showWarning(
                    excedentPermis
                        ? `Confirmez le trop-perçu de ${formatFcfa(excedent)} FCFA avant d'encaisser.`
                        : `Le montant reçu dépasse le solde dû (${formatFcfa(du)} FCFA).`,
                    'Montant',
                );
                return;
            }
            if (formData.mode_paiement === 'mobile_money' && formData.mobile_numero.length !== 9) {
                showWarning('Le numéro Mobile Money doit contenir 9 chiffres.', 'Validation');
                return;
            }
            if (formData.mode_paiement === 'carte' && formData.carte_numero.length !== 4) {
                showWarning('Les 4 derniers chiffres de la carte sont requis.', 'Validation');
                return;
            }
        }

        setSubmitting(true);
        try {
            const encaissement = {
                // Assurance : base prise en charge, le serveur calcule la part de l'assureur.
                montant: estAssurance ? du : recuSaisi,
                mode_paiement: formData.mode_paiement,
                payeur: formData.payeur,
                autoriser_excedent: excedent > 0 && excedentConfirme,
                cheque_numero: formData.cheque_numero,
                cheque_banque: formData.cheque_banque,
                cheque_titulaire: formData.cheque_titulaire,
                mobile_numero: formData.mobile_numero,
                mobile_operateur: formData.mobile_operateur,
                mobile_reference: formData.mobile_reference,
                carte_numero: formData.carte_numero,
                carte_reference: formData.carte_reference,
                virement_banque: formData.virement_banque,
                virement_reference: formData.virement_reference,
                virement_date: formData.virement_date,
                ...(estAssurance ? { taux_couverture: Number(formData.taux_couverture) || 0 } : {}),
            };
            const visites = choisies.map((p) => String(p.id)).filter((id) => id.startsWith('visite-')).map((id) => id.slice(7));
            const reponse = factureChoisie
                ? await encaisserFacture(factureChoisie.id, encaissement)
                : await facturerPatient({
                    patient_id: String(patient.id),
                    patient_nom: `${patient.prenom || ''} ${patient.nom || ''}`.trim(),
                    visite_id: visites[0] || '',
                    motif: formData.motif,
                    // Actes facturés : quand la facture est soldée, le serveur les marque payés au
                    // suivi médical (laboratoire, pharmacie, infirmier).
                    lignes: choisies.length > 0
                        ? choisies.map((p) => ({
                            prestation: p.id, libelle: p.libelle, montant: p.montant, type_recette: p.type_recette || 'autre',
                        }))
                        : [{ libelle: formData.motif, montant: du, type_recette: 'autre' }],
                    ...(encaisse ? { encaissement } : {}),
                });

            const reste = Number(reponse.facture.reste_du);
            if (!reponse.recu) { // sinon, la fenêtre du reçu donne le numéro et le reste dû
                showSuccess(`Facture ${reponse.facture.numero} enregistrée : ${formatFcfa(reste)} FCFA à payer.`, 'Facture');
            }

            // Ancienne voie, gardée pour la transition : seulement si le serveur ne
            // confirme pas lui-même les paiements (CONFIRMATION_PAIEMENT_SERVEUR=0).
            if (reponse.confirmation_visite === 'interface' && reponse.recu && reste === 0) {
                const payees = reponse.facture.lignes.map((l) => l.prestation || '').filter((id) => id.startsWith('visite-'));
                for (const id of payees) {
                    try {
                        await confirmVisitePaiement(id.slice(7), reponse.recu.id);
                    } catch (payErr) {
                        console.warn('Confirmation paiement visite:', payErr);
                        showWarning(
                            'Reçu enregistré, mais la visite n\'a pas pu être marquée payée. Réessayez ou contactez l\'administrateur.',
                            'Synchronisation visite',
                        );
                    }
                }
            }
            await loadFiche();
            if (reponse.recu) {
                setResultat(reponse);
                setShowPrintConfirm(true);
            }
            await loadQuittances();
            if (onSuccess) onSuccess();
        } catch (error) {
            console.error('Encaissement:', error);
            showError(formatApiError(error, "L'encaissement n'a pas pu être enregistré."), 'Échec');
        } finally {
            setSubmitting(false);
        }
    };

    const imprimer = (id) => imprimerRecu(id)
        .catch((err) => showError(formatApiError(err, 'Le reçu n\'a pas pu être imprimé.'), 'Impression'));

    const fermerConfirmation = () => {
        setShowPrintConfirm(false);
        setResultat(null);
    };

    const handleClose = () => {
        fermerConfirmation();
        onClose();
    };

    const title = isFacturerMode ? 'Encaissement' : 'Historique des reçus';

    return (
        <>
            <Modal
                open={showPrintConfirm}
                onCancel={fermerConfirmation}
                footer={null}
                width={420}
                centered
            >
                <div className="p-4 text-center">
                    <Printer className="w-10 h-10 text-green-600 mx-auto mb-3" />
                    <h3 className="text-lg font-bold mb-4">Reçu {resultat?.recu?.numero}</h3>
                    {resultat?.recu && (
                        <div className="mb-4">
                            <p className="text-2xl font-bold text-green-600">{formatFcfa(resultat.recu.montant)} FCFA</p>
                            <p className="text-sm italic text-gray-600">{resultat.recu.montant_en_lettres}</p>
                            <p className="text-sm mt-2">
                                {Number(resultat.facture.reste_du) > 0
                                    ? `Reste dû sur ${resultat.facture.numero} : ${formatFcfa(resultat.facture.reste_du)} FCFA`
                                    : `Facture ${resultat.facture.numero} soldée`}
                                {Number(resultat.facture.trop_percu) > 0 && ` — trop-perçu : ${formatFcfa(resultat.facture.trop_percu)} FCFA`}
                            </p>
                        </div>
                    )}
                    <div className="flex gap-2 justify-center">
                        <button
                            type="button"
                            onClick={fermerConfirmation}
                            className="px-4 py-2 border rounded-lg"
                        >
                            Fermer
                        </button>
                        <button
                            type="button"
                            onClick={() => {
                                imprimer(resultat.recu.id);
                                fermerConfirmation();
                            }}
                            className="px-4 py-2 bg-blue-600 text-white rounded-lg flex items-center gap-2"
                        >
                            <Printer className="w-4 h-4" /> Imprimer
                        </button>
                    </div>
                </div>
            </Modal>

            <Modal
                open={isOpen}
                onCancel={handleClose}
                footer={null}
                width={920}
                title={null}
            >
                <div className="p-2">
                    <div className="mb-5 pb-4 border-b">
                        <h2 className="text-2xl font-bold text-gray-800 flex items-center gap-2">
                            {isFacturerMode ? (
                                <Wallet className="w-7 h-7 text-green-600" />
                            ) : (
                                <History className="w-7 h-7 text-blue-600" />
                            )}
                            {title}
                        </h2>
                        {patient && (
                            <p className="text-gray-600 mt-2">
                                <strong>{patient.prenom} {patient.nom}</strong>
                                {' — '}{patient.matricule}
                            </p>
                        )}
                    </div>

                    {(isFacturerMode || mode === 'historique') && (
                        <div className="mb-5">
                            <PatientBillingPanel fiche={fiche} loading={ficheLoading} />
                        </div>
                    )}

                    {isFacturerMode && facturesEnCours.length > 0 && (
                        <div className="mb-5">
                            <label className="block text-sm font-semibold mb-1" htmlFor="facture_a_regler">Que paie le patient ?</label>
                            <select id="facture_a_regler" value={factureId ?? ''} className="w-full px-3 py-2 border rounded-lg"
                                onChange={(e) => setFactureId(e.target.value ? Number(e.target.value) : null)}>
                                <option value="">Une nouvelle facture</option>
                                {facturesEnCours.map((f) => (
                                    <option key={f.id} value={f.id}>
                                        Le solde de {f.numero} — {formatFcfa(f.reste_du)} FCFA ({f.motif.slice(0, 60)})
                                    </option>
                                ))}
                            </select>
                        </div>
                    )}

                    {/* Prestations */}
                    {prestations.length > 0 && !factureChoisie && (
                        <div className="mb-5 bg-blue-50 border border-blue-200 rounded-lg p-4">
                            <h3 className="font-bold text-gray-800 mb-3">
                                Prestations à facturer
                            </h3>
                            <ul className="space-y-2">
                                {prestations.map((p) => (
                                    <li
                                        key={p.id || p.libelle}
                                        className="flex justify-between text-sm"
                                    >
                                        <label className="flex items-center gap-2 cursor-pointer">
                                            {isFacturerMode && (
                                                <input
                                                    type="checkbox"
                                                    checked={selection.includes(p.id)}
                                                    onChange={() => basculer(p.id)}
                                                />
                                            )}
                                            <span>{p.libelle}{p.motif ? ` — ${p.motif}` : ''}</span>
                                        </label>
                                        <span className="font-semibold">
                                            {formatFcfa(p.montant)} FCFA
                                        </span>
                                    </li>
                                ))}
                            </ul>
                            <div className="flex justify-between mt-3 pt-3 border-t border-blue-200 font-bold">
                                <span>Total des actes cochés</span>
                                <span className="text-primary-end">
                                    {formatFcfa(montantSuggere)} FCFA
                                </span>
                            </div>
                        </div>
                    )}

                    {/* Formulaire facturation */}
                    {isFacturerMode && (
                        <form
                            onSubmit={handleSubmit}
                            className="bg-green-50 border border-green-200 rounded-lg p-5 mb-5"
                        >
                            <h3 className="font-bold text-gray-800 mb-4 flex items-center gap-2">
                                <DollarSign className="w-5 h-5 text-green-600" />
                                {factureChoisie ? `Règlement de la facture ${factureChoisie.numero}` : 'Nouvelle facture'}
                            </h3>
                            {caisseLoading ? (
                                <p className="text-sm text-gray-500 mb-4">Vérification de la caisse…</p>
                            ) : !caisseOuverte ? (
                                <div className="mb-4 rounded-lg border border-red-300 bg-red-50 px-4 py-3 text-red-800 text-sm flex items-start gap-2">
                                    <AlertTriangle className="w-5 h-5 shrink-0 mt-0.5" />
                                    <span>
                                        <strong>Aucune caisse ouverte.</strong> Ouvrez la caisse journalière
                                        avant d&apos;enregistrer un encaissement.
                                    </span>
                                </div>
                            ) : caisseOuverte?.perimee ? (
                                <div className="mb-4 rounded-lg border border-red-300 bg-red-50 px-4 py-3 text-red-800 text-sm flex items-start gap-2">
                                    <AlertTriangle className="w-5 h-5 shrink-0 mt-0.5" />
                                    <span>
                                        <strong>Caisse du {new Date(caisseOuverte.date).toLocaleDateString('fr-FR')} non clôturée.</strong>{' '}
                                        Clôturez-la, puis ouvrez la caisse du jour avant d&apos;encaisser.
                                    </span>
                                </div>
                            ) : (
                                <div className="mb-4 rounded-lg border border-green-300 bg-green-100/60 px-4 py-2 text-green-900 text-sm">
                                    Caisse ouverte — {caisseOuverte.libelle_periode || 'Période active'}
                                </div>
                            )}
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                                <div>
                                    <label className="block text-sm font-semibold mb-1">
                                        {factureChoisie ? 'Solde dû (FCFA)' : 'Montant de la facture (FCFA) *'}
                                    </label>
                                    <input
                                        type="number"
                                        name="montant"
                                        value={formData.montant}
                                        onChange={(e) => setFormData((prev) => ({
                                            ...prev, montant: e.target.value, montant_recu: e.target.value,
                                        }))}
                                        readOnly={prestations.length > 0 || !!factureChoisie}
                                        title={prestations.length > 0 && !factureChoisie ? 'Somme des actes cochés' : undefined}
                                        min="0"
                                        step="1"
                                        required
                                        className="w-full px-3 py-2 border rounded-lg focus:ring-2 focus:ring-green-500"
                                    />
                                </div>
                                {encaisse && !estAssurance && (
                                    <div>
                                        <label className="block text-sm font-semibold mb-1" htmlFor="montant_recu">Montant reçu (FCFA) *</label>
                                        <input id="montant_recu" type="number" name="montant_recu" min="1" step="1" required
                                            value={formData.montant_recu} onChange={handleInputChange}
                                            className="w-full px-3 py-2 border rounded-lg focus:ring-2 focus:ring-green-500" />
                                        {recuSaisi > 0 && recuSaisi < du && (
                                            <p className="text-xs text-orange-700 mt-1">Règlement partiel : il restera {formatFcfa(du - recuSaisi)} FCFA à payer.</p>
                                        )}
                                        {excedent > 0 && (excedentPermis ? (
                                            <label className="flex items-center gap-2 text-xs text-purple-800 mt-1">
                                                <input type="checkbox" checked={excedentConfirme} onChange={(e) => setExcedentConfirme(e.target.checked)} />
                                                J&apos;encaisse {formatFcfa(excedent)} FCFA de trop-perçu
                                            </label>
                                        ) : (
                                            <p className="text-xs text-red-700 mt-1">Le montant reçu dépasse le solde dû.</p>
                                        ))}
                                    </div>
                                )}
                                {encaisse && (
                                    <div>
                                        <label className="block text-sm font-semibold mb-1" htmlFor="payeur">Payeur</label>
                                        <input id="payeur" name="payeur" maxLength={200} value={formData.payeur} onChange={handleInputChange}
                                            className="w-full px-3 py-2 border rounded-lg" />
                                    </div>
                                )}
                                <div>
                                    <label className="block text-sm font-semibold mb-1">
                                        Mode de paiement
                                    </label>
                                    <select
                                        name="mode_paiement"
                                        disabled={!encaisse}
                                        value={formData.mode_paiement}
                                        onChange={handleInputChange}
                                        className="w-full px-3 py-2 border rounded-lg"
                                    >
                                        <option value="especes">Espèces</option>
                                        <option value="mobile_money">Mobile Money</option>
                                        <option value="cheque">Chèque</option>
                                        <option value="carte">Carte bancaire</option>
                                        <option value="virement">Virement</option>
                                        {assuranceActive && <option value="assurance">Assurance</option>}
                                    </select>
                                </div>
                            </div>
                            <div className="mb-4">
                                <label className="block text-sm font-semibold mb-1">
                                    Motif *
                                </label>
                                <AutoComplete
                                    value={formData.motif}
                                    options={MOTIFS_QUITTANCE.map((m) => ({ value: m }))}
                                    onChange={(value) =>
                                        setFormData((prev) => ({ ...prev, motif: value }))
                                    }
                                    filterOption={(input, option) =>
                                        (option?.value || '')
                                            .toLowerCase()
                                            .includes((input || '').toLowerCase())
                                    }
                                    placeholder="Rechercher ou sélectionner un motif…"
                                    className="w-full"
                                    allowClear
                                >
                                    <Input className="py-2" required />
                                </AutoComplete>
                                <p className="text-xs text-gray-400 mt-1">
                                    Tapez pour filtrer la liste, ou choisissez un motif dans le menu.
                                </p>
                            </div>

                            {encaisse && formData.mode_paiement === 'cheque' && (
                                <div className="grid grid-cols-3 gap-3 mb-4">
                                    <input name="cheque_numero" placeholder="N° chèque" value={formData.cheque_numero} onChange={handleInputChange} className="px-3 py-2 border rounded-lg text-sm" required />
                                    <input name="cheque_banque" placeholder="Banque" value={formData.cheque_banque} onChange={handleInputChange} className="px-3 py-2 border rounded-lg text-sm" required />
                                    <input name="cheque_titulaire" placeholder="Titulaire" value={formData.cheque_titulaire} onChange={handleInputChange} className="px-3 py-2 border rounded-lg text-sm" required />
                                </div>
                            )}

                            {encaisse && formData.mode_paiement === 'mobile_money' && (
                                <div className="grid grid-cols-3 gap-3 mb-4">
                                    <input name="mobile_numero" placeholder="N° (9 chiffres)" value={formData.mobile_numero} onChange={handleInputChange} className="px-3 py-2 border rounded-lg text-sm" required />
                                    <select name="mobile_operateur" value={formData.mobile_operateur} onChange={handleInputChange} className="px-3 py-2 border rounded-lg text-sm">
                                        <option value="orange">Orange</option>
                                        <option value="mtn">MTN</option>
                                    </select>
                                    <input name="mobile_reference" placeholder="Réf. transaction" value={formData.mobile_reference} onChange={handleInputChange} className="px-3 py-2 border rounded-lg text-sm" />
                                </div>
                            )}

                            {encaisse && formData.mode_paiement === 'carte' && (
                                <div className="grid grid-cols-2 gap-3 mb-4">
                                    <input name="carte_numero" placeholder="4 derniers chiffres" value={formData.carte_numero} onChange={handleInputChange} className="px-3 py-2 border rounded-lg text-sm" required />
                                    <input name="carte_reference" placeholder="Réf. transaction" value={formData.carte_reference} onChange={handleInputChange} className="px-3 py-2 border rounded-lg text-sm" />
                                </div>
                            )}

                            {encaisse && formData.mode_paiement === 'virement' && (
                                <div className="grid grid-cols-3 gap-3 mb-4">
                                    <input name="virement_banque" placeholder="Banque émettrice" value={formData.virement_banque} onChange={handleInputChange} className="px-3 py-2 border rounded-lg text-sm" required />
                                    <input name="virement_reference" placeholder="Référence virement" value={formData.virement_reference} onChange={handleInputChange} className="px-3 py-2 border rounded-lg text-sm" required />
                                    <input type="date" name="virement_date" value={formData.virement_date} onChange={handleInputChange} className="px-3 py-2 border rounded-lg text-sm" required />
                                </div>
                            )}

                            {encaisse && formData.mode_paiement === 'assurance' && (
                                <div className="grid grid-cols-2 gap-3 mb-4 p-3 bg-blue-50 rounded-lg border border-blue-200">
                                    <div>
                                        <label className="text-xs font-semibold text-gray-600">Taux couverture (%)</label>
                                        <input type="number" name="taux_couverture" min="0" max="100" value={formData.taux_couverture} onChange={handleInputChange} className="w-full px-3 py-2 border rounded-lg text-sm mt-1" />
                                    </div>
                                    <div className="text-sm text-gray-700 flex flex-col justify-end">
                                        {formData.montant && formData.taux_couverture && (
                                            <>
                                                <span>Part réglée par l&apos;assurance : {formatFcfa(partAssurance)} FCFA</span>
                                                <span>Reste dû par le patient : {formatFcfa(du - partAssurance)} FCFA</span>
                                            </>
                                        )}
                                    </div>
                                </div>
                            )}


                            {!factureChoisie && (
                                <label className="flex items-center gap-2 mb-4 cursor-pointer">
                                    <input
                                        type="checkbox"
                                        checked={encaisserMaintenant}
                                        onChange={(e) => setEncaisserMaintenant(e.target.checked)}
                                        className="w-4 h-4"
                                    />
                                    <span className="text-sm font-medium text-gray-700">
                                        Encaisser maintenant (sinon la facture reste à payer)
                                    </span>
                                </label>
                            )}

                            <div className="flex justify-end gap-2">
                                <button
                                    type="button"
                                    onClick={handleClose}
                                    className="px-4 py-2 border rounded-lg text-gray-700"
                                >
                                    Annuler
                                </button>
                                <button
                                    type="submit"
                                    disabled={submitting || du <= 0 || (encaisse && recuSaisi <= 0)}
                                    className="px-5 py-2 bg-green-600 text-white rounded-lg font-semibold disabled:opacity-50 flex items-center gap-2"
                                >
                                    {submitting ? 'Enregistrement…' : (encaisse ? 'Encaisser et émettre le reçu' : 'Enregistrer la facture')}
                                </button>
                            </div>
                        </form>
                    )}

                    {/* Historique quittances */}
                    <div>
                        <h3 className="font-bold text-gray-800 mb-3">
                            Historique complet — reçus ({quittances.length})
                        </h3>
                        {!loading && quittances.length > 0 && (
                            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 mb-4">
                                <div className="bg-blue-50 border border-blue-100 rounded-lg p-3 text-center">
                                    <p className="text-xs text-gray-500 uppercase font-bold">Total</p>
                                    <p className="text-lg font-bold text-blue-800">
                                        {formatFcfa(
                                            quittances.filter((q) => !q.est_annulee).reduce(
                                                (s, q) => s + Number(q.montant || q.Montant_paye || 0),
                                                0
                                            )
                                        )}{' '}
                                        FCFA
                                    </p>
                                </div>
                                <div className="bg-green-50 border border-green-100 rounded-lg p-3 text-center">
                                    <p className="text-xs text-gray-500 uppercase font-bold">Validées</p>
                                    <p className="text-lg font-bold text-green-800">
                                        {quittances.filter((q) => q.est_validee && !q.est_annulee).length}
                                    </p>
                                </div>
                                <div className="bg-amber-50 border border-amber-100 rounded-lg p-3 text-center col-span-2 sm:col-span-1">
                                    <p className="text-xs text-gray-500 uppercase font-bold">Encaissé (validées)</p>
                                    <p className="text-lg font-bold text-amber-800">
                                        {formatFcfa(
                                            quittances
                                                .filter((q) => q.est_validee && !q.est_annulee)
                                                .reduce(
                                                    (s, q) => s + Number(q.montant || q.Montant_paye || 0),
                                                    0
                                                )
                                        )}{' '}
                                        FCFA
                                    </p>
                                </div>
                            </div>
                        )}
                        {loading ? (
                            <div className="flex justify-center py-8">
                                <Loader size="medium" color="primary-end" />
                            </div>
                        ) : quittances.length === 0 ? (
                            <p className="text-gray-500 text-center py-6 bg-gray-50 rounded-lg">
                                Aucun reçu enregistré pour ce patient.
                            </p>
                        ) : (
                            <div className="space-y-2 max-h-80 overflow-y-auto">
                                {quittances.map((q) => (
                                    <div
                                        key={q.id || q.idQuittance}
                                        className="flex justify-between items-center bg-white border rounded-lg p-3"
                                    >
                                        <div>
                                            <span className="font-bold text-primary-end mr-2">
                                                {q.numero || q.numero_quittance}
                                            </span>
                                            <span className="text-green-700 font-semibold">
                                                {formatFcfa(q.montant || q.Montant_paye)} FCFA
                                            </span>
                                            <p className="text-sm text-gray-600 mt-0.5">
                                                {q.motif || q.Motif}
                                            </p>
                                            {q.mode_paiement_detail && (
                                                <p className="text-xs text-blue-600">{q.mode_paiement_detail}</p>
                                            )}
                                            {q.est_annulee && (
                                                <span className="text-xs px-2 py-0.5 rounded-full bg-red-100 text-red-700" title={q.motif_annulation}>Annulé</span>
                                            )}
                                            {q.est_validee != null && !q.est_annulee && (
                                                <span className={`text-xs px-2 py-0.5 rounded-full ${q.est_validee ? 'bg-green-100 text-green-700' : 'bg-amber-100 text-amber-700'}`}>
                                                    {q.est_validee ? 'Validée' : 'À valider'}
                                                </span>
                                            )}
                                        </div>
                                        <button
                                            type="button"
                                            onClick={() => imprimer(q.id)}
                                            className="p-2 text-blue-600 hover:bg-blue-50 rounded-lg"
                                            title="Imprimer"
                                        >
                                            <Printer className="w-4 h-4" />
                                        </button>
                                    </div>
                                ))}
                            </div>
                        )}
                    </div>

                    <div className="mt-5 flex justify-end">
                        <button
                            type="button"
                            onClick={handleClose}
                            className="px-5 py-2 bg-gray-200 rounded-lg flex items-center gap-2"
                        >
                            <X className="w-4 h-4" /> Fermer
                        </button>
                    </div>
                </div>
            </Modal>
        </>
    );
}
