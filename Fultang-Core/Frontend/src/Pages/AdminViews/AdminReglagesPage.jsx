import { useEffect, useMemo, useState } from 'react';
import { SlidersHorizontal, Save, RotateCcw, Info } from 'lucide-react';
import { Input, Modal, Spin, Tabs, message } from 'antd';
import { EtablissementLayout } from './EtablissementLayout.jsx';
import { getMesReglages, modifierMesReglages, getHistoriqueReglages } from '../../services/tenantConfigApi.js';
import { getAllServices } from '../../services/servicesApi';
import { getAllMedecins } from '../../services/medecinsApi.js';
import { formatApiError } from '../../Utils/formatApiError.js';
import { ReglagesFormulaire } from '../../GlobalComponents/Reglages/ReglagesFormulaire.jsx';
import { SurchargesEditeur } from '../../GlobalComponents/Reglages/SurchargesEditeur.jsx';
import { HistoriqueReglages } from '../../GlobalComponents/Reglages/HistoriqueReglages.jsx';
import { egal, valeurLisible } from '../../GlobalComponents/Reglages/reglagesOutils.js';

const liste = (data) => (Array.isArray(data) ? data : data?.results || data?.data || []);

/**
 * Réglages métier de l'établissement (document de l'Axe 1).
 *
 * Section 5.1 : l'administrateur de l'établissement les règle en exploitation, y compris
 * les valeurs propres à un service ou à un médecin ; le directeur les consulte avec leur
 * historique. Le serveur applique ces droits ; l'écran ne fait que les refléter.
 * Chaque enregistrement crée une nouvelle version : une visite déjà ouverte garde les
 * règles en vigueur à son ouverture.
 */
export function AdminReglagesPage() {
    const [chargement, setChargement] = useState(true);
    const [donnees, setDonnees] = useState(null);
    const [brouillon, setBrouillon] = useState({});
    const [surcharges, setSurcharges] = useState({});
    const [motif, setMotif] = useState('');
    const [historique, setHistorique] = useState([]);
    const [cibles, setCibles] = useState({ service: [], praticien: [] });
    const [confirmation, setConfirmation] = useState(false);
    const [enregistrement, setEnregistrement] = useState(false);
    const [onglet, setOnglet] = useState('circuit');

    const peutModifier = Boolean(donnees?.peut_modifier);
    const catalogue = useMemo(() => donnees?.catalogue || [], [donnees]);
    const parCle = useMemo(() => Object.fromEntries(catalogue.map((e) => [e.cle, e])), [catalogue]);

    const charger = async () => {
        setChargement(true);
        try {
            const d = await getMesReglages();
            setDonnees(d);
            setBrouillon(d.valeurs || {});
            setSurcharges(d.surcharges || {});
            try {
                setHistorique(await getHistoriqueReglages());
            } catch {
                setHistorique([]);
            }
            if (d.peut_modifier) {
                const [services, medecins] = await Promise.all([
                    getAllServices().catch(() => []), getAllMedecins().catch(() => []),
                ]);
                setCibles({
                    service: liste(services).map((s) => ({ id: String(s.id ?? s.id_service), libelle: s.nom_service })),
                    praticien: liste(medecins).map((m) => ({
                        id: String(m.id_personnel ?? m.id), libelle: `Dr ${[m.nom, m.prenom].filter(Boolean).join(' ')}`,
                    })),
                });
            }
        } catch (erreur) {
            message.error(formatApiError(erreur, 'Impossible de charger les réglages de l\'établissement.'));
        } finally {
            setChargement(false);
        }
    };

    useEffect(() => {
        charger();
    }, []);

    const changements = catalogue
        .filter((e) => !egal(brouillon[e.cle], donnees?.valeurs?.[e.cle]))
        .map((e) => ({ cle: e.cle, avant: donnees.valeurs[e.cle], apres: brouillon[e.cle] }));
    const surchargesModifiees = donnees ? !egal(surcharges, donnees.surcharges || {}) : false;
    const aEnregistrer = changements.length > 0 || surchargesModifiees;

    const annuler = () => {
        setBrouillon(donnees.valeurs);
        setSurcharges(donnees.surcharges || {});
        setMotif('');
    };

    const enregistrer = async () => {
        setEnregistrement(true);
        try {
            const valeurs = Object.fromEntries(changements.map((c) => [c.cle, c.apres]));
            const resultat = await modifierMesReglages(valeurs, motif.trim(), surchargesModifiees ? surcharges : undefined);
            message.success(`Réglages enregistrés : version ${resultat.version} en vigueur.`);
            setConfirmation(false);
            setMotif('');
            await charger();
        } catch (erreur) {
            message.error(formatApiError(erreur, 'Les réglages n\'ont pas pu être enregistrés.'));
        } finally {
            setEnregistrement(false);
        }
    };

    const formulaire = (categorie) => (
        <ReglagesFormulaire catalogue={catalogue} valeurs={brouillon} reference={donnees?.valeurs} categorie={categorie}
            lectureSeule={!peutModifier} etablissements={donnees?.etablissements || []}
            onChange={(cle, v) => setBrouillon((b) => ({ ...b, [cle]: v }))} />
    );

    const onglets = [
        ...(donnees?.categories || []).map((c) => ({ key: c.cle, label: c.libelle, children: formulaire(c.cle) })),
        {
            key: 'niveaux', label: 'Par service ou médecin',
            children: (
                <SurchargesEditeur catalogue={catalogue} valeursEtablissement={brouillon} surcharges={surcharges}
                    onChange={setSurcharges} lectureSeule={!peutModifier} cibles={cibles} />
            ),
        },
        {
            key: 'historique', label: 'Historique',
            children: <HistoriqueReglages historique={historique} catalogue={catalogue} etablissements={donnees?.etablissements || []} />,
        },
    ];

    return (
        <EtablissementLayout>
            <div className="p-6 bg-gray-50 min-h-screen">
                <div className="mb-4">
                    <h1 className="text-2xl font-bold text-gray-800 flex items-center gap-2">
                        <SlidersHorizontal className="w-7 h-7 text-primary-end" />
                        Réglages de l&apos;établissement
                    </h1>
                    <p className="text-gray-500 mt-1">
                        {donnees?.version > 0
                            ? `Version ${donnees.version} en vigueur.`
                            : 'Valeurs par défaut en vigueur (aucune modification enregistrée).'}
                        {!peutModifier && donnees ? ' Consultation seule : l’administrateur de l’établissement modifie les réglages.' : ''}
                    </p>
                    <p className="text-gray-500 text-sm mt-2 flex items-start gap-2">
                        <Info className="w-4 h-4 mt-0.5 shrink-0" />
                        Chaque enregistrement crée une nouvelle version. Une visite déjà ouverte garde les règles en vigueur
                        à son ouverture ; les nouvelles règles s&apos;appliquent aux visites ouvertes ensuite.
                    </p>
                </div>

                {chargement || !donnees ? (
                    <div className="flex justify-center py-16"><Spin /></div>
                ) : (
                    <>
                        <Tabs activeKey={onglet} onChange={setOnglet} items={onglets} />

                        {peutModifier && (
                            <div className="sticky bottom-0 bg-white rounded-xl shadow-md border border-gray-100 p-5 mt-4">
                                <p className="font-medium text-gray-700 mb-2">
                                    {!aEnregistrer
                                        ? 'Aucune modification en cours.'
                                        : `${changements.length} réglage(s) modifié(s)${surchargesModifiees ? ', valeurs par service ou médecin modifiées' : ''}.`}
                                </p>
                                <Input.TextArea value={motif} onChange={(e) => setMotif(e.target.value)} maxLength={500} rows={2}
                                    placeholder="Motif de la modification (obligatoire) : décision, note de service…" disabled={!aEnregistrer} />
                                <div className="flex gap-3 justify-end mt-3">
                                    <button type="button" onClick={annuler} disabled={!aEnregistrer}
                                        className="flex items-center gap-2 px-4 py-2 rounded-lg border border-gray-300 text-gray-700 disabled:opacity-40">
                                        <RotateCcw className="w-4 h-4" /> Annuler les modifications
                                    </button>
                                    <button type="button" onClick={() => setConfirmation(true)} disabled={!aEnregistrer || !motif.trim()}
                                        className="flex items-center gap-2 px-4 py-2 rounded-lg bg-gradient-to-r from-primary-start to-primary-end text-white disabled:opacity-40">
                                        <Save className="w-4 h-4" /> Enregistrer
                                    </button>
                                </div>
                            </div>
                        )}
                    </>
                )}
            </div>

            <Modal open={confirmation} title="Enregistrer une nouvelle version des réglages ?" okText="Enregistrer" cancelText="Revenir"
                confirmLoading={enregistrement} onOk={enregistrer} onCancel={() => setConfirmation(false)}>
                <ul className="list-disc pl-5 text-sm text-gray-700">
                    {changements.map((c) => (
                        <li key={c.cle}>
                            {parCle[c.cle]?.libelle} : {valeurLisible(parCle[c.cle], c.avant, donnees?.etablissements)}
                            {' → '}{valeurLisible(parCle[c.cle], c.apres, donnees?.etablissements)}
                        </li>
                    ))}
                    {surchargesModifiees && <li>Valeurs propres à un service ou à un médecin</li>}
                </ul>
                <p className="text-sm text-gray-500 mt-3">Motif : {motif.trim()}</p>
                <p className="text-sm text-gray-500 mt-2">Les visites déjà ouvertes gardent les règles actuelles.</p>
            </Modal>
        </EtablissementLayout>
    );
}

export default AdminReglagesPage;
