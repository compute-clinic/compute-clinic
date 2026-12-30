import { useEffect, useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import dayjs from 'dayjs';
import {
    Alert, Button, DatePicker, Empty, Form, Input, InputNumber, Modal, Popconfirm, Select, Space, Table, Tabs, Tag,
    Tooltip, message,
} from 'antd';
import {
    BedDouble, Building2, Check, Edit3, Layers, Plus, Power, RotateCcw, Search, Sparkles, Trash2, X,
} from 'lucide-react';
import { EtablissementLayout } from './EtablissementLayout.jsx';
import { createChambre, deleteChambre, getAllChambres, getTypesSalle, updateChambre } from '../../services/chambresApi';
import { getAllServices } from '../../services/servicesApi';
import {
    ETATS_LIT, STATUTS_BATIMENT, changerEtatLit, createBatiment, createEtage, deciderBatiment, deleteBatiment,
    deleteEtage, getAllBatiments, getAllEtages, getTypesBatiment, updateBatiment,
} from '../../services/infrastructureApi.js';
import { getServiceId } from '../../constants/personnelPostes.js';
import { formatApiError } from '../../Utils/formatApiError.js';
import { useAuthentication } from '../../Utils/Provider.jsx';
import { ArborescenceInfrastructures } from './Infrastructures/ArborescenceInfrastructures.jsx';

const liste = (r) => (Array.isArray(r) ? r : (r?.results || r?.data || []));
const libelleEtage = (n) => (n === 0 ? 'Rez-de-chaussée' : n === 1 ? '1er étage' : `${n}e étage`);

/**
 * Infrastructures de l'établissement (Sprint 2, refonte demandée à la recette du 29/12) :
 * - un bâtiment est une ressource critique : l'administrateur le demande, le directeur le valide ;
 * - les étages appartiennent à un bâtiment validé, un seul étage par numéro ;
 * - le numéro d'une salle se déduit de son étage (3e étage → 301, 302…) et porte le code du bâtiment (A-301) ;
 * - une salle a de vrais lits (libre, occupé, en nettoyage, hors service) ; elle se supprime si aucun n'est occupé.
 */
export function AdminChambresPage() {
    const { hasRole } = useAuthentication();
    const estDirecteur = hasRole('directeur');
    const [onglet, setOnglet] = useState('salles');
    const [salles, setSalles] = useState([]);
    const [batiments, setBatiments] = useState([]);
    const [etages, setEtages] = useState([]);
    const [services, setServices] = useState([]);
    const [typesSalle, setTypesSalle] = useState([]);
    const [typesBatiment, setTypesBatiment] = useState([]);
    const [chargement, setChargement] = useState(true);
    const [recherche, setRecherche] = useState('');
    const [filtreBatiment, setFiltreBatiment] = useState(null);
    const [erreur, setErreur] = useState('');
    const [versionArbre, setVersionArbre] = useState(0);

    const [salleOuverte, setSalleOuverte] = useState(null); // null fermé, {} ajout, salle = modification
    const [batimentOuvert, setBatimentOuvert] = useState(null);
    const [etageOuvert, setEtageOuvert] = useState(false);
    const [rejet, setRejet] = useState(null);
    const [motifRejet, setMotifRejet] = useState('');
    const [erreurFormulaire, setErreurFormulaire] = useState('');
    const [envoi, setEnvoi] = useState(false);
    const [formSalle] = Form.useForm();
    const [formBatiment] = Form.useForm();
    const [formEtage] = Form.useForm();
    const batimentDeLaSalle = Form.useWatch('batiment', formSalle);
    const typeDeLaSalle = Form.useWatch('type', formSalle);

    const charger = async () => {
        setChargement(true);
        try {
            const [s, b, e, sv, ts, tb] = await Promise.all([
                getAllChambres(), getAllBatiments(), getAllEtages(), getAllServices().catch(() => []),
                getTypesSalle().catch(() => []), getTypesBatiment().catch(() => []),
            ]);
            setSalles(liste(s));
            setBatiments(liste(b));
            setEtages(liste(e));
            setServices(liste(sv));
            setTypesSalle(liste(ts));
            setTypesBatiment(liste(tb));
            setErreur('');
            setVersionArbre((v) => v + 1);
        } catch (err) {
            setErreur(formatApiError(err, 'Impossible de charger les infrastructures.'));
        } finally {
            setChargement(false);
        }
    };
    useEffect(() => { charger(); }, []);

    const batimentsValides = batiments.filter((b) => b.statut === 'VALIDE');
    // Ce que la salle accueille dépend de son type : lits (chambre), places (attente…), ou une capacité libre.
    const typeChoisi = typesSalle.find((t) => t.id === typeDeLaSalle)
        || typesSalle.find((t) => t.nom === "Chambre d'hospitalisation");
    const accueil = typeChoisi?.accueil || 'LITS';
    const enAttente = batiments.filter((b) => b.statut === 'DEMANDE');
    const sallesFiltrees = useMemo(() => {
        const q = recherche.trim().toLowerCase();
        return salles.filter((s) => (!filtreBatiment || String(s.batiment) === String(filtreBatiment))
            && (!q || `${s.code} ${s.nom} ${s.service_nom} ${s.type_nom}`.toLowerCase().includes(q)));
    }, [salles, recherche, filtreBatiment]);

    // ------------------------------------------------------------------ salles
    const ouvrirSalle = (salle) => {
        setErreurFormulaire('');
        formSalle.resetFields();
        if (salle?.id) {
            formSalle.setFieldsValue({
                batiment: salle.batiment, etage: salle.etage, type: salle.type, nom: salle.nom,
                nb_places_total: salle.nb_places_total, nb_lits: salle.nb_lits, service: salle.service ?? undefined,
                unite_capacite: salle.unite_capacite || undefined,
                tarif_journalier: salle.tarif_journalier ? Number(salle.tarif_journalier) : undefined, statut: salle.statut,
            });
        } else if (batimentsValides.length === 1) {
            formSalle.setFieldsValue({ batiment: batimentsValides[0].id });
        }
        setSalleOuverte(salle || {});
    };

    const enregistrerSalle = async (v) => {
        setEnvoi(true);
        setErreurFormulaire('');
        const corps = {
            etage: v.etage, type: v.type ?? typeChoisi?.id, nom: v.nom || '', service: v.service ?? null,
            tarif_journalier: v.tarif_journalier ?? null, ...(v.statut ? { statut: v.statut } : {}),
            ...(accueil === 'LITS' ? { nb_lits: v.nb_lits } : { nb_places_total: v.nb_places_total ?? 0, nb_lits: 0 }),
            ...(accueil === 'AUCUN' ? { unite_capacite: v.unite_capacite || '' } : {}),
        };
        try {
            const salle = salleOuverte?.id ? await updateChambre(salleOuverte.id, corps) : await createChambre(corps);
            message.success(salleOuverte?.id ? `Salle ${salle.code} modifiée.`
                : `Salle ${salle.code} créée${salle.accueil === 'LITS' ? ` avec ${salle.nb_lits} lit(s)` : ''}.`);
            setSalleOuverte(null);
            charger();
        } catch (err) {
            setErreurFormulaire(formatApiError(err, "La salle n'a pas été enregistrée."));
        } finally {
            setEnvoi(false);
        }
    };

    const supprimerSalle = async (salle) => {
        try {
            await deleteChambre(salle.id);
            message.success(`Salle ${salle.code} supprimée.`);
            charger();
        } catch (err) {
            message.error(formatApiError(err, "La salle n'a pas été supprimée."));
        }
    };

    const etatLit = async (lit, action) => {
        try {
            await changerEtatLit(lit.id, action);
            message.success(`Lit ${lit.numero} : ${{ pret: 'libre', 'hors-service': 'hors service', 'remettre-en-service': 'remis en service' }[action]}.`);
            charger();
        } catch (err) {
            message.error(formatApiError(err));
        }
    };

    const colonnesSalles = [
        { title: 'Salle', key: 'code', width: 110, render: (_, s) => <span className="font-semibold text-gray-800">{s.code}</span> },
        { title: 'Nom', dataIndex: 'nom' },
        { title: 'Bâtiment · étage', render: (_, s) => <span className="text-gray-600 text-sm">{s.batiment_nom} · {s.etage_nom || libelleEtage(s.etage_numero)}</span> },
        { title: 'Type', dataIndex: 'type_nom' },
        { title: 'Service', dataIndex: 'service_nom', render: (n, s) => (s.service ? <Tag color="blue">{n}</Tag> : <Tag>Non affectée</Tag>) },
        { title: 'Lits ou places', render: (_, s) => (s.accueil && s.accueil !== 'LITS'
            ? <span className="text-sm text-gray-600">{s.accueil === 'PLACES' ? `${s.nb_places_total} place(s)` : (s.nb_places_total ? `${s.nb_places_total} ${s.unite_capacite || ''}` : '—')}</span>
            : (
            <Space size={2} wrap>
                {(s.lits || []).map((l) => (
                    <Tooltip key={l.id} title={`Lit ${l.numero} : ${ETATS_LIT[l.etat]?.libelle}`}>
                        <BedDouble className={`w-4 h-4 ${{ LIBRE: 'text-emerald-500', OCCUPE: 'text-rose-500', NETTOYAGE: 'text-amber-500', HORS_SERVICE: 'text-gray-300' }[l.etat]}`} />
                    </Tooltip>
                ))}
                <span className="text-xs text-gray-500 ml-1">{s.nb_lits_libres}/{s.nb_lits || 0} libre(s)</span>
            </Space>
        )) },
        { title: 'Statut', dataIndex: 'statut', render: (st) => <Tag color={{ DISPONIBLE: 'green', OCCUPEE: 'red', EN_MAINTENANCE: 'gold', HORS_SERVICE: 'default', RESERVEE: 'purple' }[st]}>{st?.replace('_', ' ').toLowerCase()}</Tag> },
        { title: 'Tarif / jour', dataIndex: 'tarif_journalier', render: (t) => (t ? `${Number(t).toLocaleString('fr-FR')} FCFA` : '—') },
        { title: '', key: 'actions', width: 100, render: (_, s) => (
            <div className="flex gap-1">
                <Tooltip title="Modifier">
                    <button type="button" onClick={() => ouvrirSalle(s)} className="p-2 rounded-lg bg-amber-50 text-amber-600 hover:bg-amber-100"><Edit3 className="w-4 h-4" /></button>
                </Tooltip>
                <Popconfirm title={`Supprimer la salle ${s.code} et ses ${s.nb_lits || 0} lit(s) ?`}
                    description="Refusé si un patient occupe un lit." okText="Supprimer" cancelText="Annuler"
                    okButtonProps={{ danger: true }} onConfirm={() => supprimerSalle(s)}>
                    <button type="button" className="p-2 rounded-lg bg-red-50 text-red-500 hover:bg-red-100" aria-label="Supprimer"><Trash2 className="w-4 h-4" /></button>
                </Popconfirm>
            </div>
        ) },
    ];

    const litsDeLaSalle = (s) => (
        <div className="flex flex-wrap gap-2">
            {(s.lits || []).length === 0 && <span className="text-gray-400 text-sm">Aucun lit dans cette salle.</span>}
            {(s.lits || []).map((l) => (
                <div key={l.id} className="flex items-center gap-2 border border-gray-200 rounded-lg px-3 py-1 bg-white">
                    <BedDouble className="w-4 h-4 text-gray-500" />
                    <span className="text-sm">Lit {l.numero}</span>
                    <Tag color={ETATS_LIT[l.etat]?.couleur} className="m-0">{ETATS_LIT[l.etat]?.libelle}</Tag>
                    {l.etat === 'NETTOYAGE' && <Button size="small" icon={<Sparkles className="w-3 h-3" />} onClick={() => etatLit(l, 'pret')}>Prêt</Button>}
                    {(l.etat === 'LIBRE' || l.etat === 'NETTOYAGE') && <Button size="small" icon={<Power className="w-3 h-3" />} onClick={() => etatLit(l, 'hors-service')}>Hors service</Button>}
                    {l.etat === 'HORS_SERVICE' && <Button size="small" icon={<RotateCcw className="w-3 h-3" />} onClick={() => etatLit(l, 'remettre-en-service')}>Remettre</Button>}
                </div>
            ))}
        </div>
    );

    // ------------------------------------------------------------------ bâtiments
    const ouvrirBatiment = (b) => {
        setErreurFormulaire('');
        formBatiment.resetFields();
        if (b?.id) formBatiment.setFieldsValue({ ...b, date_construction: b.date_construction ? dayjs(b.date_construction) : null });
        setBatimentOuvert(b || {});
    };
    const enregistrerBatiment = async (v) => {
        setEnvoi(true);
        setErreurFormulaire('');
        const corps = { nom: v.nom, code: v.code || '', type: v.type, nb_etages: v.nb_etages,
            date_construction: v.date_construction?.format('YYYY-MM-DD') };
        try {
            if (batimentOuvert?.id) {
                await updateBatiment(batimentOuvert.id, corps);
                message.success(batimentOuvert.statut === 'REJETE' ? 'Demande corrigée et renvoyée au directeur.' : 'Bâtiment modifié.');
            } else {
                await createBatiment(corps);
                message.success('Demande de bâtiment envoyée au directeur pour validation.');
            }
            setBatimentOuvert(null);
            charger();
        } catch (err) {
            setErreurFormulaire(formatApiError(err, "Le bâtiment n'a pas été enregistré."));
        } finally {
            setEnvoi(false);
        }
    };
    const decider = async (b, action, corps) => {
        try {
            await deciderBatiment(b.id, action, corps);
            message.success({ valider: `Bâtiment « ${b.nom} » validé : ses étages sont créés.`, rejeter: 'Demande rejetée.', 'hors-service': 'Bâtiment mis hors service.' }[action]);
            setRejet(null);
            setMotifRejet('');
            charger();
        } catch (err) {
            message.error(formatApiError(err));
        }
    };
    const supprimerBatiment = async (b) => {
        try {
            await deleteBatiment(b.id);
            message.success('Demande supprimée.');
            charger();
        } catch (err) {
            message.error(formatApiError(err));
        }
    };

    const colonnesBatiments = [
        { title: 'Code', dataIndex: 'code', width: 70, render: (c) => <span className="font-semibold">{c}</span> },
        { title: 'Nom', dataIndex: 'nom' },
        { title: 'Type', dataIndex: 'type_nom' },
        { title: 'Niveaux', render: (_, b) => `${b.nb_etages} (${b.nb_etages_crees} créé(s))` },
        { title: 'Construction', dataIndex: 'date_construction', render: (d) => (d ? dayjs(d).format('DD/MM/YYYY') : '—') },
        { title: 'Statut', render: (_, b) => (
            <Tooltip title={b.statut === 'REJETE' ? `Motif : ${b.motif_rejet}` : ''}>
                <Tag color={STATUTS_BATIMENT[b.statut]?.couleur}>{STATUTS_BATIMENT[b.statut]?.libelle}</Tag>
            </Tooltip>
        ) },
        { title: '', key: 'actions', render: (_, b) => (
            <Space>
                {estDirecteur && b.statut === 'DEMANDE' && <>
                    <Button size="small" type="primary" icon={<Check className="w-4 h-4" />} onClick={() => decider(b, 'valider')}>Valider</Button>
                    <Button size="small" danger icon={<X className="w-4 h-4" />} onClick={() => setRejet(b)}>Rejeter</Button>
                </>}
                {estDirecteur && b.statut === 'VALIDE' && (
                    <Popconfirm title={`Mettre « ${b.nom} » hors service ?`} description="Ses salles ferment ; refusé si un lit est occupé."
                        okText="Mettre hors service" cancelText="Annuler" okButtonProps={{ danger: true }} onConfirm={() => decider(b, 'hors-service')}>
                        <Button size="small" icon={<Power className="w-4 h-4" />}>Hors service</Button>
                    </Popconfirm>
                )}
                {b.statut !== 'HORS_SERVICE' && (
                    <Tooltip title={b.statut === 'REJETE' ? 'Corriger et renvoyer' : 'Modifier'}>
                        <button type="button" onClick={() => ouvrirBatiment(b)} className="p-2 rounded-lg bg-amber-50 text-amber-600 hover:bg-amber-100"><Edit3 className="w-4 h-4" /></button>
                    </Tooltip>
                )}
                {(b.statut === 'DEMANDE' || b.statut === 'REJETE') && (
                    <Popconfirm title="Supprimer cette demande ?" okText="Supprimer" cancelText="Annuler" okButtonProps={{ danger: true }} onConfirm={() => supprimerBatiment(b)}>
                        <button type="button" className="p-2 rounded-lg bg-red-50 text-red-500 hover:bg-red-100" aria-label="Supprimer"><Trash2 className="w-4 h-4" /></button>
                    </Popconfirm>
                )}
            </Space>
        ) },
    ];

    // ------------------------------------------------------------------ étages
    const enregistrerEtage = async (v) => {
        setEnvoi(true);
        setErreurFormulaire('');
        try {
            const etage = await createEtage({ batiment: v.batiment, numero: v.numero, nom: v.nom || '' });
            message.success(`${etage.nom} ajouté au bâtiment ${etage.batiment_nom}.`);
            setEtageOuvert(false);
            charger();
        } catch (err) {
            setErreurFormulaire(formatApiError(err, "L'étage n'a pas été ajouté."));
        } finally {
            setEnvoi(false);
        }
    };
    const supprimerEtage = async (e) => {
        try {
            await deleteEtage(e.id);
            message.success(`${e.nom} supprimé.`);
            charger();
        } catch (err) {
            message.error(formatApiError(err));
        }
    };

    const boutonPrincipal = {
        salles: { libelle: 'Ajouter une salle', action: () => ouvrirSalle(null), desactive: batimentsValides.length === 0 },
        batiments: { libelle: estDirecteur ? 'Enregistrer un bâtiment' : 'Demander un bâtiment', action: () => ouvrirBatiment(null) },
        etages: { libelle: 'Ajouter un étage', action: () => { formEtage.resetFields(); setErreurFormulaire(''); setEtageOuvert(true); }, desactive: batimentsValides.length === 0 },
    }[onglet];

    return (
        <EtablissementLayout requiredFunctionalService="GESTION_INFRASTRUCTURES">
            <div className="p-6 bg-gray-50 min-h-screen">
                <motion.div initial={{ opacity: 0, y: -20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }}
                    className="mb-6 flex flex-wrap items-center justify-between gap-4">
                    <div>
                        <h1 className="text-2xl font-bold text-gray-800 flex items-center gap-2">
                            <BedDouble className="w-7 h-7 text-primary-end" /> Infrastructures
                        </h1>
                        <p className="text-gray-500 mt-1">
                            Bâtiments validés par le directeur, étages, salles numérotées par étage et leurs lits.
                        </p>
                    </div>
                    {boutonPrincipal && (
                        <Tooltip title={boutonPrincipal.desactive ? "Aucun bâtiment validé : demandez-en un, le directeur le valide." : ''}>
                            <motion.button whileHover={{ scale: 1.05 }} whileTap={{ scale: 0.95 }} onClick={boutonPrincipal.action}
                                disabled={boutonPrincipal.desactive}
                                className="flex items-center gap-2 bg-gradient-to-r from-primary-start to-primary-end text-white px-5 py-3 rounded-xl shadow-lg font-medium disabled:opacity-50">
                                <Plus className="w-5 h-5" /> {boutonPrincipal.libelle}
                            </motion.button>
                        </Tooltip>
                    )}
                </motion.div>

                {erreur && <Alert type="error" showIcon message={erreur} className="mb-4" action={<Button size="small" onClick={charger}>Réessayer</Button>} />}
                {estDirecteur && enAttente.length > 0 && (
                    <Alert type="warning" showIcon className="mb-4"
                        message={`${enAttente.length} demande(s) de bâtiment attendent votre validation.`}
                        action={<Button size="small" onClick={() => setOnglet('batiments')}>Voir</Button>} />
                )}

                <Tabs activeKey={onglet} onChange={setOnglet} items={[
                    { key: 'ensemble', label: <span className="flex items-center gap-1"><Layers className="w-4 h-4" />Vue d&apos;ensemble</span>,
                      children: <ArborescenceInfrastructures key={versionArbre} /> },
                    { key: 'salles', label: <span className="flex items-center gap-1"><BedDouble className="w-4 h-4" />Salles et lits ({salles.length})</span>, children: (
                        <div className="bg-white rounded-xl shadow-md border border-gray-100 overflow-hidden">
                            <div className="p-4 border-b border-gray-100 flex flex-wrap gap-3">
                                <Input prefix={<Search className="w-4 h-4 text-gray-400" />} placeholder="Salle, service, type…" allowClear
                                    value={recherche} onChange={(e) => setRecherche(e.target.value)} className="max-w-xs" />
                                <Select allowClear placeholder="Tous les bâtiments" style={{ minWidth: 220 }} value={filtreBatiment}
                                    onChange={setFiltreBatiment} options={batiments.map((b) => ({ value: b.id, label: `${b.code} — ${b.nom}` }))} />
                            </div>
                            <Table rowKey="id" loading={chargement} dataSource={sallesFiltrees} columns={colonnesSalles}
                                expandable={{ expandedRowRender: litsDeLaSalle }} pagination={{ pageSize: 10, showTotal: (n) => `${n} salle(s)` }}
                                locale={{ emptyText: <Empty description={batimentsValides.length ? 'Aucune salle' : 'Aucun bâtiment validé : commencez par l\'onglet « Bâtiments ».'} /> }} />
                        </div>
                    ) },
                    { key: 'batiments', label: <span className="flex items-center gap-1"><Building2 className="w-4 h-4" />Bâtiments{enAttente.length ? ` (${enAttente.length} en attente)` : ''}</span>, children: (
                        <div className="bg-white rounded-xl shadow-md border border-gray-100 overflow-hidden">
                            <p className="p-4 text-sm text-gray-500 border-b border-gray-100">
                                Un bâtiment est demandé par l&apos;administrateur et validé par le directeur ; à la validation, ses étages
                                (du rez-de-chaussée au dernier niveau) sont créés. Un bâtiment validé ne se supprime pas : le directeur le met hors service.
                            </p>
                            <Table rowKey="id" loading={chargement} dataSource={batiments} columns={colonnesBatiments} pagination={false} />
                        </div>
                    ) },
                    { key: 'etages', label: <span className="flex items-center gap-1"><Layers className="w-4 h-4" />Étages</span>, children: (
                        <div className="space-y-4">
                            {batimentsValides.length === 0 && <Empty description="Aucun bâtiment validé" />}
                            {batimentsValides.map((b) => (
                                <div key={b.id} className="bg-white rounded-xl shadow-sm border border-gray-100 p-4">
                                    <h3 className="font-semibold text-gray-800 mb-3">{b.code} — {b.nom}</h3>
                                    <div className="flex flex-wrap gap-2">
                                        {etages.filter((e) => e.batiment === b.id).sort((x, y) => x.numero - y.numero).map((e) => (
                                            <div key={e.id} className="flex items-center gap-2 border border-gray-200 rounded-lg px-3 py-2">
                                                <span className="font-medium">{e.nom}</span>
                                                <Tag>{e.nb_salles} salle(s)</Tag>
                                                {e.nb_salles === 0 && (
                                                    <Popconfirm title={`Supprimer ${e.nom} ?`} okText="Supprimer" cancelText="Annuler" onConfirm={() => supprimerEtage(e)}>
                                                        <Trash2 className="w-4 h-4 text-red-400 cursor-pointer" />
                                                    </Popconfirm>
                                                )}
                                            </div>
                                        ))}
                                    </div>
                                </div>
                            ))}
                        </div>
                    ) },
                ]} />
            </div>

            <Modal open={Boolean(salleOuverte)} title={salleOuverte?.id ? `Modifier la salle ${salleOuverte.code}` : 'Ajouter une salle'}
                okText="Enregistrer" cancelText="Annuler" confirmLoading={envoi} onOk={() => formSalle.submit()}
                onCancel={() => setSalleOuverte(null)} width={640} destroyOnClose>
                {erreurFormulaire && <Alert type="error" showIcon message={erreurFormulaire} className="mb-3" />}
                <Form form={formSalle} layout="vertical" onFinish={enregistrerSalle} className="grid grid-cols-2 gap-x-4"
                    onValuesChange={(changes) => { if ('batiment' in changes) formSalle.setFieldValue('etage', undefined); }}>
                    <Form.Item name="batiment" label="Bâtiment" rules={[{ required: true, message: 'Choisissez le bâtiment' }]}>
                        <Select options={batimentsValides.map((b) => ({ value: b.id, label: `${b.code} — ${b.nom}` }))} placeholder="Bâtiment validé" />
                    </Form.Item>
                    <Form.Item name="etage" label="Étage" rules={[{ required: true, message: "Choisissez l'étage" }]}
                        extra={salleOuverte?.id ? `Numéro actuel : ${salleOuverte.code}` : 'Le numéro de la salle est attribué selon l\'étage (301, 302…).'}>
                        <Select disabled={!batimentDeLaSalle} placeholder="Étage du bâtiment"
                            options={etages.filter((e) => e.batiment === batimentDeLaSalle).sort((a, b) => a.numero - b.numero)
                                .map((e) => ({ value: e.id, label: e.nom || libelleEtage(e.numero) }))} />
                    </Form.Item>
                    <Form.Item name="type" label="Type de salle">
                        <Select allowClear placeholder="Chambre d'hospitalisation"
                            options={typesSalle.map((t) => ({ value: t.id, label: `${t.nom} — ${{ LITS: 'lits', PLACES: 'places', AUCUN: 'capacité libre' }[t.accueil] || ''}` }))} />
                    </Form.Item>
                    <Form.Item name="nom" label="Nom (facultatif)">
                        <Input placeholder="Par défaut : Salle 301" />
                    </Form.Item>
                    {accueil === 'LITS' && (
                        <Form.Item name="nb_lits" label="Nombre de lits" extra="Une chambre se compte en lits : sa capacité est son nombre de lits."
                            rules={[{ required: true, message: "Indiquez le nombre de lits de la chambre." },
                                { type: 'number', min: 1, message: 'Au moins un lit.' }]}>
                            <InputNumber className="w-full" min={1} />
                        </Form.Item>
                    )}
                    {accueil === 'PLACES' && (
                        <Form.Item name="nb_places_total" label="Nombre de places" extra="Salle sans lits (attente, consultation, soins…)."
                            rules={[{ required: true, message: 'Indiquez le nombre de places de la salle.' },
                                { type: 'number', min: 1, message: 'Au moins une place.' }]}>
                            <InputNumber className="w-full" min={1} />
                        </Form.Item>
                    )}
                    {accueil === 'AUCUN' && (
                        <div className="grid grid-cols-2 gap-2">
                            <Form.Item name="nb_places_total" label="Capacité (facultatif)">
                                <InputNumber className="w-full" min={0} />
                            </Form.Item>
                            <Form.Item name="unite_capacite" label="Unité">
                                <Input placeholder="m², palettes…" />
                            </Form.Item>
                        </div>
                    )}
                    <Form.Item name="service" label="Service">
                        <Select allowClear placeholder="Non affectée" showSearch optionFilterProp="label"
                            options={services.map((s) => ({ value: Number(getServiceId(s)), label: s.nom_service }))} />
                    </Form.Item>
                    <Form.Item name="tarif_journalier" label="Tarif journalier (FCFA)">
                        <InputNumber className="w-full" min={0} step={500} />
                    </Form.Item>
                    {salleOuverte?.id && (
                        <Form.Item name="statut" label="Statut" className="col-span-2"
                            extra={accueil === 'LITS' ? "« Occupée » est automatique quand tous les lits sont pris. Maintenance, hors service et réservée sont refusés tant qu'un patient occupe un lit." : ''}>
                            <Select options={[{ value: 'DISPONIBLE', label: 'Disponible' }, { value: 'EN_MAINTENANCE', label: 'En maintenance' },
                                { value: 'HORS_SERVICE', label: 'Hors service' }, { value: 'RESERVEE', label: 'Réservée (aucun nouveau patient)' },
                                ...(accueil === 'LITS' ? [] : [{ value: 'OCCUPEE', label: 'Occupée' }])]} />
                        </Form.Item>
                    )}
                </Form>
            </Modal>

            <Modal open={Boolean(batimentOuvert)} destroyOnClose confirmLoading={envoi} cancelText="Annuler"
                title={batimentOuvert?.id ? `Modifier « ${batimentOuvert.nom} »` : (estDirecteur ? 'Enregistrer un bâtiment' : 'Demander un bâtiment')}
                okText={batimentOuvert?.id ? 'Enregistrer' : 'Envoyer la demande'} onOk={() => formBatiment.submit()} onCancel={() => setBatimentOuvert(null)}>
                {erreurFormulaire && <Alert type="error" showIcon message={erreurFormulaire} className="mb-3" />}
                {batimentOuvert?.statut === 'REJETE' && <Alert type="warning" showIcon className="mb-3" message={`Rejetée : ${batimentOuvert.motif_rejet}`} description="Corrigez puis enregistrez : la demande repart chez le directeur." />}
                {!batimentOuvert?.id && <Alert type="info" showIcon className="mb-3" message="Le bâtiment sera utilisable après validation par le directeur." />}
                <Form form={formBatiment} layout="vertical" onFinish={enregistrerBatiment} className="grid grid-cols-2 gap-x-4">
                    <Form.Item name="nom" label="Nom" className="col-span-2" rules={[{ required: true, message: 'Nom obligatoire' }]}><Input /></Form.Item>
                    <Form.Item name="code" label="Code (facultatif)" extra="Préfixe des salles : A-301. Attribué sinon."><Input maxLength={10} placeholder="A, B, C…" /></Form.Item>
                    <Form.Item name="type" label="Type" rules={[{ required: true, message: 'Type obligatoire' }]}>
                        <Select options={typesBatiment.map((t) => ({ value: t.id, label: t.nom }))} />
                    </Form.Item>
                    <Form.Item name="nb_etages" label="Nombre de niveaux" rules={[{ required: true, message: 'Obligatoire' }]}
                        extra={batimentOuvert?.statut === 'VALIDE' ? (estDirecteur ? 'Les étages suivent ce nombre.' : 'Fixé par le directeur pour un bâtiment validé.') : 'Rez-de-chaussée compris'}>
                        <InputNumber className="w-full" min={1} max={60} disabled={batimentOuvert?.statut === 'VALIDE' && !estDirecteur} />
                    </Form.Item>
                    <Form.Item name="date_construction" label="Date de construction" rules={[{ required: true, message: 'Obligatoire' }]}>
                        <DatePicker className="w-full" format="DD/MM/YYYY" />
                    </Form.Item>
                </Form>
            </Modal>

            <Modal open={etageOuvert} title="Ajouter un étage" okText="Ajouter" cancelText="Annuler" confirmLoading={envoi}
                onOk={() => formEtage.submit()} onCancel={() => setEtageOuvert(false)} destroyOnClose>
                {erreurFormulaire && <Alert type="error" showIcon message={erreurFormulaire} className="mb-3" />}
                <Form form={formEtage} layout="vertical" onFinish={enregistrerEtage}>
                    <Form.Item name="batiment" label="Bâtiment validé" rules={[{ required: true, message: 'Choisissez le bâtiment' }]}>
                        <Select options={batimentsValides.map((b) => ({ value: b.id, label: `${b.code} — ${b.nom}` }))} />
                    </Form.Item>
                    <Form.Item name="numero" label="Numéro de niveau" rules={[{ required: true, message: 'Numéro obligatoire' }]}
                        extra="0 = rez-de-chaussée ; au plus le nombre de niveaux du bâtiment moins un. Un niveau de plus : le directeur modifie le bâtiment.">
                        <InputNumber className="w-full" min={0} max={60} />
                    </Form.Item>
                    <Form.Item name="nom" label="Nom (facultatif)"><Input placeholder="Par défaut : 2e étage" /></Form.Item>
                </Form>
            </Modal>

            <Modal open={Boolean(rejet)} title={`Rejeter « ${rejet?.nom} »`} okText="Rejeter" cancelText="Annuler"
                okButtonProps={{ danger: true, disabled: !motifRejet.trim() }}
                onOk={() => decider(rejet, 'rejeter', { motif: motifRejet.trim() })} onCancel={() => { setRejet(null); setMotifRejet(''); }}>
                <Input.TextArea rows={3} value={motifRejet} onChange={(e) => setMotifRejet(e.target.value)}
                    placeholder="Motif (obligatoire) : l'administrateur corrigera sa demande." />
            </Modal>
        </EtablissementLayout>
    );
}

export default AdminChambresPage;
