import { useEffect, useState } from 'react';
import PropTypes from 'prop-types';
import { Save, RotateCcw, Loader2 } from 'lucide-react';
import { Input } from 'antd';
import { getReglagesEtablissement, modifierReglagesEtablissement, getHistoriqueReglagesEtablissement } from '../../../services/platformAdminApi.js';
import { useFeedback } from '../../../contexts/FeedbackContext.jsx';
import { formatApiError } from '../../../Utils/formatApiError.js';
import { ReglagesFormulaire } from '../../../GlobalComponents/Reglages/ReglagesFormulaire.jsx';
import { HistoriqueReglages } from '../../../GlobalComponents/Reglages/HistoriqueReglages.jsx';
import { egal } from '../../../GlobalComponents/Reglages/reglagesOutils.js';

/**
 * Une catégorie de réglages métier sur la fiche d'un établissement (document de l'Axe 1,
 * section 5.3 : cinq catégories qui suivent les domaines du catalogue). L'administrateur
 * de la plateforme règle ici l'établissement ; les valeurs propres à un service ou à un
 * médecin restent l'affaire de l'administrateur de l'établissement.
 */
export function ReglagesConfigSection({ tenantId, categorie }) {
    const { showSuccess, showError } = useFeedback();
    const [donnees, setDonnees] = useState(null);
    const [brouillon, setBrouillon] = useState({});
    const [historique, setHistorique] = useState([]);
    const [motif, setMotif] = useState('');
    const [enregistrement, setEnregistrement] = useState(false);
    const [erreur, setErreur] = useState('');

    const charger = async () => {
        try {
            const [d, h] = await Promise.all([getReglagesEtablissement(tenantId), getHistoriqueReglagesEtablissement(tenantId)]);
            setDonnees(d);
            setBrouillon(d.valeurs);
            setHistorique(h);
            setErreur('');
        } catch (e) {
            setErreur(formatApiError(e, 'Impossible de charger les réglages de cet établissement.'));
        }
    };

    useEffect(() => {
        charger();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [tenantId]);

    if (erreur) return <p className="text-sm text-red-600">{erreur}</p>;
    if (!donnees) return <div className="flex justify-center py-8"><Loader2 className="w-6 h-6 animate-spin text-gray-400" /></div>;

    const cles = donnees.catalogue.filter((e) => e.categorie === categorie).map((e) => e.cle);
    const changes = cles.filter((c) => !egal(brouillon[c], donnees.valeurs[c]));

    const enregistrer = async () => {
        setEnregistrement(true);
        try {
            const r = await modifierReglagesEtablissement(tenantId, Object.fromEntries(changes.map((c) => [c, brouillon[c]])), motif.trim());
            showSuccess(`Réglages enregistrés : version ${r.version} en vigueur.`);
            setMotif('');
            await charger();
        } catch (e) {
            showError(formatApiError(e, 'Les réglages n\'ont pas pu être enregistrés.'));
        } finally {
            setEnregistrement(false);
        }
    };

    return (
        <div>
            <p className="text-sm text-gray-500 mb-3">
                {donnees.version > 0 ? `Version ${donnees.version} en vigueur.` : 'Valeurs par défaut en vigueur.'}
            </p>
            <ReglagesFormulaire catalogue={donnees.catalogue} valeurs={brouillon} reference={donnees.valeurs} categorie={categorie}
                etablissements={donnees.etablissements} onChange={(cle, v) => setBrouillon((b) => ({ ...b, [cle]: v }))} />
            <div className="bg-white rounded-xl border border-gray-100 p-4 mb-5">
                <Input.TextArea value={motif} onChange={(e) => setMotif(e.target.value)} rows={2} maxLength={500}
                    disabled={!changes.length} placeholder="Motif de la modification (obligatoire)" />
                <div className="flex gap-3 justify-end mt-3">
                    <button type="button" disabled={!changes.length} onClick={() => { setBrouillon(donnees.valeurs); setMotif(''); }}
                        className="flex items-center gap-2 px-4 py-2 rounded-lg border border-gray-300 text-gray-700 disabled:opacity-40">
                        <RotateCcw className="w-4 h-4" /> Annuler
                    </button>
                    <button type="button" disabled={!changes.length || !motif.trim() || enregistrement} onClick={enregistrer}
                        className="flex items-center gap-2 px-4 py-2 rounded-lg bg-gradient-to-r from-primary-start to-primary-end text-white disabled:opacity-40">
                        <Save className="w-4 h-4" /> Enregistrer {changes.length ? `(${changes.length})` : ''}
                    </button>
                </div>
            </div>
            <HistoriqueReglages historique={historique} catalogue={donnees.catalogue} etablissements={donnees.etablissements} />
        </div>
    );
}

ReglagesConfigSection.propTypes = {
    tenantId: PropTypes.string.isRequired,
    categorie: PropTypes.string.isRequired,
};

export default ReglagesConfigSection;
