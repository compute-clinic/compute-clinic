import { useEffect, useMemo, useState } from 'react';
import { SlidersHorizontal, History, Save, RotateCcw, Info } from 'lucide-react';
import { Switch, Select, InputNumber, Input, Modal, Tag, Spin, message } from 'antd';
import { EtablissementLayout } from './EtablissementLayout.jsx';
import { useAuthentication } from '../../Utils/Provider.jsx';
import { getMesReglages, modifierMesReglages, getHistoriqueReglages } from '../../services/tenantConfigApi.js';
import { formatApiError } from '../../Utils/formatApiError.js';

/** Valeur lisible d'un réglage (Oui/Non, libellé du choix, nombre). */
function valeurLisible(entree, valeur) {
    if (!entree) return String(valeur);
    if (entree.type === 'booleen') return valeur ? 'Oui' : 'Non';
    if (entree.type === 'choix') return entree.libelles_choix?.[valeur] || String(valeur);
    return String(valeur);
}

function formaterDate(iso) {
    if (!iso) return '';
    return new Date(iso).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' });
}

/**
 * Réglages métier de l'établissement (catalogue du service des établissements).
 *
 * Chaque enregistrement crée une nouvelle version : une visite déjà ouverte garde
 * les règles en vigueur à son ouverture. Seuls l'administrateur et le directeur
 * peuvent modifier ; le serveur refuse les autres. Un réglage qu'aucun service
 * n'applique encore est affiché sans pouvoir être modifié.
 */
export function AdminReglagesPage() {
    const { hasRole } = useAuthentication();
    const peutModifier = hasRole('admin') || hasRole('directeur');

    const [chargement, setChargement] = useState(true);
    const [enVigueur, setEnVigueur] = useState({ version: 0, valeurs: {} });
    const [catalogue, setCatalogue] = useState([]);
    const [brouillon, setBrouillon] = useState({});
    const [motif, setMotif] = useState('');
    const [historique, setHistorique] = useState([]);
    const [confirmation, setConfirmation] = useState(false);
    const [enregistrement, setEnregistrement] = useState(false);

    const parCle = useMemo(() => Object.fromEntries(catalogue.map((e) => [e.cle, e])), [catalogue]);

    const charger = async () => {
        setChargement(true);
        try {
            const donnees = await getMesReglages();
            setEnVigueur({ version: donnees.version, valeurs: donnees.valeurs || {} });
            setCatalogue(donnees.catalogue || []);
            setBrouillon(donnees.valeurs || {});
            if (peutModifier) {
                setHistorique(await getHistoriqueReglages());
            }
        } catch (erreur) {
            message.error(formatApiError(erreur, 'Impossible de charger les réglages de l\'établissement.'));
        } finally {
            setChargement(false);
        }
    };

    useEffect(() => {
        charger();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const changements = catalogue
        .filter((e) => e.applique && brouillon[e.cle] !== enVigueur.valeurs[e.cle])
        .map((e) => ({ cle: e.cle, avant: enVigueur.valeurs[e.cle], apres: brouillon[e.cle] }));

    const groupes = useMemo(() => {
        const ordre = [];
        const parDomaine = {};
        catalogue.forEach((e) => {
            if (!parDomaine[e.domaine]) {
                parDomaine[e.domaine] = [];
                ordre.push(e.domaine);
            }
            parDomaine[e.domaine].push(e);
        });
        return ordre.map((domaine) => ({ domaine, entrees: parDomaine[domaine] }));
    }, [catalogue]);

    const modifier = (cle, valeur) => setBrouillon((b) => ({ ...b, [cle]: valeur }));

    const annuler = () => {
        setBrouillon(enVigueur.valeurs);
        setMotif('');
    };

    const enregistrer = async () => {
        setEnregistrement(true);
        try {
            const valeurs = Object.fromEntries(changements.map((c) => [c.cle, c.apres]));
            const resultat = await modifierMesReglages(valeurs, motif.trim());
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

    const controle = (entree) => {
        const valeur = brouillon[entree.cle];
        const inactif = !peutModifier || !entree.applique;
        if (entree.type === 'booleen') {
            return (
                <Switch
                    checked={Boolean(valeur)}
                    disabled={inactif}
                    checkedChildren="Oui"
                    unCheckedChildren="Non"
                    onChange={(v) => modifier(entree.cle, v)}
                />
            );
        }
        if (entree.type === 'choix') {
            return (
                <Select
                    value={valeur}
                    disabled={inactif}
                    className="min-w-[260px]"
                    onChange={(v) => modifier(entree.cle, v)}
                    options={entree.choix.map((c) => ({ value: c, label: entree.libelles_choix?.[c] || c }))}
                />
            );
        }
        return (
            <InputNumber
                value={valeur}
                disabled={inactif}
                min={entree.minimum}
                max={entree.maximum}
                precision={0}
                className="w-40"
                onChange={(v) => modifier(entree.cle, v === null ? entree.minimum ?? 0 : v)}
            />
        );
    };

    return (
        <EtablissementLayout>
            <div className="p-6 bg-gray-50 min-h-screen">
                <div className="mb-6">
                    <h1 className="text-2xl font-bold text-gray-800 flex items-center gap-2">
                        <SlidersHorizontal className="w-7 h-7 text-primary-end" />
                        Réglages de l&apos;établissement
                    </h1>
                    <p className="text-gray-500 mt-1">
                        {enVigueur.version > 0
                            ? `Version ${enVigueur.version} en vigueur.`
                            : 'Valeurs par défaut en vigueur (aucune modification enregistrée).'}
                    </p>
                    <p className="text-gray-500 text-sm mt-2 flex items-start gap-2">
                        <Info className="w-4 h-4 mt-0.5 shrink-0" />
                        Chaque enregistrement crée une nouvelle version. Une visite déjà ouverte garde les
                        règles en vigueur à son ouverture ; les nouvelles règles s&apos;appliquent aux visites
                        ouvertes ensuite.
                    </p>
                </div>

                {chargement ? (
                    <div className="flex justify-center py-16"><Spin /></div>
                ) : (
                    <>
                        {groupes.map(({ domaine, entrees }) => (
                            <section key={domaine} className="bg-white rounded-xl shadow-md border border-gray-100 mb-5">
                                <h2 className="px-5 py-3 border-b border-gray-100 font-semibold text-gray-700">{domaine}</h2>
                                <ul className="divide-y divide-gray-100">
                                    {entrees.map((entree) => {
                                        const modifie = entree.applique && brouillon[entree.cle] !== enVigueur.valeurs[entree.cle];
                                        return (
                                            <li key={entree.cle} className={`px-5 py-4 flex flex-col md:flex-row md:items-center gap-3 ${entree.applique ? '' : 'opacity-60'}`}>
                                                <div className="flex-1">
                                                    <p className="font-medium text-gray-800 flex items-center gap-2 flex-wrap">
                                                        {entree.libelle}
                                                        {modifie && <Tag color="gold">Modifié</Tag>}
                                                        {!entree.applique && <Tag>Pas encore pris en compte</Tag>}
                                                    </p>
                                                    <p className="text-sm text-gray-500 mt-1">{entree.description}</p>
                                                    <p className="text-xs text-gray-400 mt-1">
                                                        Par défaut : {valeurLisible(entree, entree.defaut)}
                                                    </p>
                                                </div>
                                                <div className="md:w-[300px] md:flex md:justify-end">{controle(entree)}</div>
                                            </li>
                                        );
                                    })}
                                </ul>
                            </section>
                        ))}

                        {peutModifier && (
                            <div className="bg-white rounded-xl shadow-md border border-gray-100 p-5 mb-8">
                                <p className="font-medium text-gray-700 mb-2">
                                    {changements.length === 0
                                        ? 'Aucune modification en cours.'
                                        : `${changements.length} réglage(s) modifié(s).`}
                                </p>
                                <Input.TextArea
                                    value={motif}
                                    onChange={(e) => setMotif(e.target.value)}
                                    maxLength={500}
                                    rows={2}
                                    placeholder="Motif de la modification (obligatoire) : décision, note de service…"
                                    disabled={changements.length === 0}
                                />
                                <div className="flex gap-3 justify-end mt-3">
                                    <button
                                        type="button"
                                        onClick={annuler}
                                        disabled={changements.length === 0}
                                        className="flex items-center gap-2 px-4 py-2 rounded-lg border border-gray-300 text-gray-700 disabled:opacity-40"
                                    >
                                        <RotateCcw className="w-4 h-4" /> Annuler les modifications
                                    </button>
                                    <button
                                        type="button"
                                        onClick={() => setConfirmation(true)}
                                        disabled={changements.length === 0 || !motif.trim()}
                                        className="flex items-center gap-2 px-4 py-2 rounded-lg bg-gradient-to-r from-primary-start to-primary-end text-white disabled:opacity-40"
                                    >
                                        <Save className="w-4 h-4" /> Enregistrer
                                    </button>
                                </div>
                            </div>
                        )}

                        {peutModifier && (
                            <section className="bg-white rounded-xl shadow-md border border-gray-100">
                                <h2 className="px-5 py-3 border-b border-gray-100 font-semibold text-gray-700 flex items-center gap-2">
                                    <History className="w-5 h-5" /> Historique des versions
                                </h2>
                                {historique.length === 0 ? (
                                    <p className="px-5 py-4 text-gray-500 text-sm">
                                        Aucune version enregistrée : l&apos;établissement suit les valeurs par défaut.
                                    </p>
                                ) : (
                                    <ul className="divide-y divide-gray-100">
                                        {historique.map((v) => (
                                            <li key={v.version} className="px-5 py-4">
                                                <p className="font-medium text-gray-800">
                                                    Version {v.version}
                                                    <span className="text-gray-500 font-normal">
                                                        {' '}· {formaterDate(v.cree_le)}{v.cree_par ? ` · ${v.cree_par}` : ''}
                                                    </span>
                                                </p>
                                                {v.motif && <p className="text-sm text-gray-600 mt-1">Motif : {v.motif}</p>}
                                                <ul className="mt-1 text-sm text-gray-600 list-disc pl-5">
                                                    {v.changements.map((c) => (
                                                        <li key={c.cle}>
                                                            {parCle[c.cle]?.libelle || c.cle} :{' '}
                                                            {valeurLisible(parCle[c.cle], c.avant)} → {valeurLisible(parCle[c.cle], c.apres)}
                                                        </li>
                                                    ))}
                                                </ul>
                                            </li>
                                        ))}
                                    </ul>
                                )}
                            </section>
                        )}
                    </>
                )}
            </div>

            <Modal
                open={confirmation}
                title="Enregistrer une nouvelle version des réglages ?"
                okText="Enregistrer"
                cancelText="Revenir"
                confirmLoading={enregistrement}
                onOk={enregistrer}
                onCancel={() => setConfirmation(false)}
            >
                <ul className="list-disc pl-5 text-sm text-gray-700">
                    {changements.map((c) => (
                        <li key={c.cle}>
                            {parCle[c.cle]?.libelle} : {valeurLisible(parCle[c.cle], c.avant)} → {valeurLisible(parCle[c.cle], c.apres)}
                        </li>
                    ))}
                </ul>
                <p className="text-sm text-gray-500 mt-3">Motif : {motif.trim()}</p>
                <p className="text-sm text-gray-500 mt-2">
                    Les visites déjà ouvertes gardent les règles actuelles.
                </p>
            </Modal>
        </EtablissementLayout>
    );
}

export default AdminReglagesPage;
