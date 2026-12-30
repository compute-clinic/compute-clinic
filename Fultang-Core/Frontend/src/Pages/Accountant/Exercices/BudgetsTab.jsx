import { useCallback, useEffect, useState } from 'react';
import PropTypes from 'prop-types';
import { Alert, Button, Card, Form, Input, InputNumber, Modal, Popconfirm, Progress, Select, Space, Table, Tag, message } from 'antd';
import { DeleteOutlined, EditOutlined, PlusOutlined } from '@ant-design/icons';
import { createBudget, deleteBudget, getBudgets, getCategoriesSortie, updateBudget } from '../../../services/accountantApi';
import { trouverExerciceActif } from './exerciceActif';

const SERVICES = {
    maternite: 'Maternité & Gynécologie',
    pediatrie: 'Pédiatrie',
    chirurgie: 'Chirurgie Générale',
    laboratoire: "Laboratoire d'analyses",
    pharmacie: 'Pharmacie',
    neurologie: 'Neurologie',
};
const COMMUN = 'commun';
const nomService = (cle) => SERVICES[cle] || cle || 'Budget commun';
const fcfa = (n) => `${new Intl.NumberFormat('fr-FR').format(Number(n) || 0)} FCFA`;
const somme = (lignes, champ) => lignes.reduce((t, l) => t + (Number(l[champ]) || 0), 0);

/** Le premier message d'erreur du serveur, qu'il porte sur un champ ou sur toute la demande. */
const messageErreur = (e, defaut) => {
    const d = e.response?.data;
    if (!d || typeof d !== 'object') return defaut;
    return [d.error || d.detail || Object.values(d)[0]].flat()[0] || defaut;
};

const Consommation = ({ prevu, consomme }) => {
    const taux = prevu > 0 ? Math.round((consomme / prevu) * 100) : 0;
    return (
        <div>
            <Progress percent={Math.min(taux, 100)} size="small" showInfo={false}
                strokeColor={taux > 90 ? '#f43f5e' : taux > 75 ? '#eab308' : '#10b981'} />
            <div className="text-xs text-gray-500">{taux} % · reste {fcfa(prevu - consomme)}</div>
        </div>
    );
};
Consommation.propTypes = { prevu: PropTypes.number, consomme: PropTypes.number };

/** Budget d'une année : il se définit ici, ligne par ligne, et n'est jamais repris de l'année d'avant. */
const BudgetsTab = ({ exercices }) => {
    const [choix, setChoix] = useState(undefined);
    const [budgets, setBudgets] = useState([]);
    const [categories, setCategories] = useState([]);
    const [chargement, setChargement] = useState(false);
    const [enCours, setEnCours] = useState(false);
    const [edition, setEdition] = useState(null); // null : fermé ; {} : nouvelle ligne ; budget : modification
    const [form] = Form.useForm();

    const exercice = exercices.find((e) => e.id === choix) || trouverExerciceActif(exercices);
    const modifiable = exercice?.statut === 'ouvert';

    const charger = useCallback(async () => {
        if (!exercice?.id) return;
        setChargement(true);
        try {
            const res = await getBudgets({ exercice: exercice.id });
            setBudgets(res?.results || res || []);
        } catch (e) {
            setBudgets([]);
            message.error(messageErreur(e, 'Impossible de charger le budget.'));
        } finally {
            setChargement(false);
        }
    }, [exercice?.id]);

    useEffect(() => { charger(); }, [charger]);
    useEffect(() => {
        getCategoriesSortie().then((res) => setCategories(res?.results || res || [])).catch(() => setCategories([]));
    }, []);

    const ouvrir = (budget) => {
        setEdition(budget);
        form.resetFields();
        if (budget.id) {
            form.setFieldsValue({
                service: budget.service_hospitalier || COMMUN, categorie: budget.categorie,
                montant_prevu: Number(budget.montant_prevu), libelle: budget.libelle, priorite: budget.priorite,
            });
        }
    };

    const enregistrer = async ({ service, ...valeurs }) => {
        const categorie = categories.find((c) => c.id === valeurs.categorie);
        const donnees = {
            ...valeurs,
            service_hospitalier: service === COMMUN ? null : service,
            libelle: valeurs.libelle?.trim() || `${categorie?.libelle || 'Budget'} — ${nomService(service === COMMUN ? '' : service)}`,
        };
        setEnCours(true);
        try {
            if (edition.id) await updateBudget(edition.id, donnees);
            else await createBudget({ ...donnees, exercice: exercice.id });
            message.success(`Budget ${exercice.annee} enregistré.`);
            setEdition(null);
            charger();
        } catch (e) {
            message.error(messageErreur(e, "Le budget n'a pas pu être enregistré."), 6);
        } finally {
            setEnCours(false);
        }
    };

    const supprimer = async (budget) => {
        try {
            await deleteBudget(budget.id);
            message.success('Ligne de budget supprimée.');
        } catch (e) {
            message.error(messageErreur(e, 'Suppression impossible.'), 6);
        }
        charger();
    };

    const services = [...new Set(budgets.map((b) => b.service_hospitalier || ''))].map((cle) => {
        const lignes = budgets.filter((b) => (b.service_hospitalier || '') === cle);
        return { cle, prevu: somme(lignes, 'montant_prevu'), consomme: somme(lignes, 'montant_consomme') };
    });
    const total = { prevu: somme(budgets, 'montant_prevu'), consomme: somme(budgets, 'montant_consomme') };

    const colonnes = [
        { title: 'Service', dataIndex: 'service_hospitalier', render: nomService },
        { title: 'Catégorie', dataIndex: 'categorie_libelle' },
        { title: 'Budget', dataIndex: 'montant_prevu', align: 'right', render: (m) => <strong>{fcfa(m)}</strong> },
        { title: 'Dépensé', dataIndex: 'montant_consomme', align: 'right', render: fcfa },
        { title: 'Consommation', key: 'taux', width: 190,
            render: (_, b) => <Consommation prevu={Number(b.montant_prevu)} consomme={Number(b.montant_consomme)} /> },
        ...(modifiable ? [{
            title: 'Actions', key: 'actions', align: 'right',
            render: (_, b) => (
                <Space>
                    <Button size="small" icon={<EditOutlined />} aria-label="Modifier" onClick={() => ouvrir(b)} />
                    <Popconfirm title="Supprimer cette ligne de budget ?" okText="Supprimer" cancelText="Annuler"
                        onConfirm={() => supprimer(b)} disabled={Number(b.montant_consomme) > 0}>
                        <Button size="small" danger icon={<DeleteOutlined />} aria-label="Supprimer"
                            disabled={Number(b.montant_consomme) > 0} />
                    </Popconfirm>
                </Space>
            ),
        }] : []),
    ];

    return (
        <div className="space-y-5 mt-5">
            <Card>
                <div className="flex flex-wrap items-center justify-between gap-4">
                    <Space>
                        <span className="font-semibold">Budget de l&apos;année</span>
                        <Select style={{ width: 170 }} aria-label="Année du budget" value={exercice?.id} onChange={setChoix}
                            options={exercices.map((e) => ({
                                value: e.id, label: `${e.annee}${e.statut === 'ouvert' ? '' : ' (clôturé)'}`,
                            }))} />
                        {!modifiable && exercice && <Tag>Lecture seule</Tag>}
                    </Space>
                    <div className="flex flex-wrap gap-6">
                        {[['Défini', total.prevu], ['Dépensé', total.consomme], ['Reste', total.prevu - total.consomme]].map(([titre, m]) => (
                            <div key={titre}>
                                <div className="text-xs text-gray-500">{titre}</div>
                                <div className="font-bold">{fcfa(m)}</div>
                            </div>
                        ))}
                    </div>
                    {modifiable && (
                        <Button type="primary" icon={<PlusOutlined />} onClick={() => ouvrir({})}>
                            Ajouter une ligne au budget
                        </Button>
                    )}
                </div>
            </Card>

            {modifiable && !chargement && budgets.length === 0 && (
                <Alert type="warning" showIcon message={`Le budget ${exercice.annee} n'est pas encore défini`}
                    description="Ajoutez une ligne par service et par catégorie de dépense. Sans budget, les demandes d’achat n’ont pas d’enveloppe disponible." />
            )}

            <Card title={`Lignes du budget ${exercice?.annee ?? ''}`}>
                <Table dataSource={budgets} columns={colonnes} rowKey="id" loading={chargement} size="middle"
                    scroll={{ x: 800 }} pagination={{ pageSize: 10, hideOnSinglePage: true }}
                    locale={{ emptyText: 'Aucune ligne de budget' }} />
            </Card>

            {services.length > 0 && (
                <Card title="Par service">
                    <Table dataSource={services} rowKey="cle" size="small" pagination={false} columns={[
                        { title: 'Service', dataIndex: 'cle', render: nomService },
                        { title: 'Budget', dataIndex: 'prevu', align: 'right', render: fcfa },
                        { title: 'Dépensé', dataIndex: 'consomme', align: 'right', render: fcfa },
                        { title: 'Consommation', key: 'taux', width: 190, render: (_, s) => <Consommation {...s} /> },
                    ]} />
                </Card>
            )}

            <p className="text-xs text-gray-500">
                Le budget fixe un plafond de dépenses, il ne crée pas d&apos;argent. Il est consommé quand un ordre de
                paiement est exécuté ou qu&apos;une dépense menue est enregistrée.
            </p>

            <Modal title={edition?.id ? `Modifier le budget ${exercice?.annee}` : `Ajouter une ligne au budget ${exercice?.annee ?? ''}`}
                open={!!edition} onCancel={() => setEdition(null)} onOk={form.submit}
                okText="Enregistrer" cancelText="Annuler" confirmLoading={enCours} forceRender>
                <Form form={form} layout="vertical" onFinish={enregistrer} initialValues={{ priorite: 'normale' }}>
                    <Form.Item name="service" label="Service" rules={[{ required: true, message: 'Choisissez un service' }]}>
                        <Select placeholder="Choisir" options={[
                            { value: COMMUN, label: 'Budget commun à tout l’établissement' },
                            ...Object.entries(SERVICES).map(([value, label]) => ({ value, label })),
                        ]} />
                    </Form.Item>
                    <Form.Item name="categorie" label="Catégorie de dépense"
                        rules={[{ required: true, message: 'Choisissez une catégorie' }]}>
                        <Select placeholder="Choisir" showSearch optionFilterProp="label"
                            options={categories.map((c) => ({ value: c.id, label: `${c.code} — ${c.libelle}` }))} />
                    </Form.Item>
                    <Form.Item name="montant_prevu" label="Montant pour l’année"
                        rules={[{ required: true, message: 'Indiquez le montant' }]}>
                        <InputNumber style={{ width: '100%' }} min={1} precision={0} addonAfter="FCFA"
                            formatter={(v) => `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ' ')}
                            parser={(v) => v.replace(/\s/g, '')} />
                    </Form.Item>
                    <Form.Item name="priorite" label="Priorité">
                        <Select options={[
                            { value: 'normale', label: 'Normale' }, { value: 'haute', label: 'Haute' },
                            { value: 'critique', label: 'Critique' },
                        ]} />
                    </Form.Item>
                    <Form.Item name="libelle" label="Libellé (facultatif)">
                        <Input maxLength={200} />
                    </Form.Item>
                </Form>
            </Modal>
        </div>
    );
};
BudgetsTab.propTypes = {
    exercices: PropTypes.arrayOf(PropTypes.shape({
        id: PropTypes.number, annee: PropTypes.number, statut: PropTypes.string,
    })).isRequired,
};

export default BudgetsTab;
