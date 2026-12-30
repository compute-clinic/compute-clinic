import { useEffect, useState } from 'react';
import PropTypes from 'prop-types';
import dayjs from 'dayjs';
import {
    Alert, Button, DatePicker, Descriptions, Empty, Form, Input, InputNumber, Modal, Popconfirm, Select, Space,
    Table, Tabs, Tag, message,
} from 'antd';
import { useTranslation } from 'react-i18next';
import { Briefcase, CalendarDays, FileSignature, Gift, Wallet } from 'lucide-react';
import { buildPostesOptions } from '../../constants/personnelPostes.js';
import { POSTES_DIRECTION } from '../../constants/regleFormulairePersonnel.js';
import { createPrime, deletePrime, getPrimes, updatePrime } from '../../services/primesApi.js';
import {
    COULEUR_STATUT_CONGE, COULEUR_STATUT_CONTRAT, TYPES_CONGE, TYPES_CONTRAT, createContrat, deciderConge,
    demanderConge, formaterFcfa, getConges, getContrats, getFichesPaie, getSoldeConge, terminerContrat,
} from '../../services/rhApi.js';
import { formatApiError } from '../../Utils/formatApiError.js';
import { getPersonnelPosteLabel } from '../../Utils/personnelUtils.js';

const jour = (d) => (d ? dayjs(d).format('DD/MM/YYYY') : '—');

/** Dossier RH d'un agent : contrat, congés et fiches de paie, depuis la liste du personnel. */
export function DossierRhModal({ isOpen, agent, onClose, ongletInitial = 'contrat' }) {
    const { t } = useTranslation();
    const postes = buildPostesOptions(t).filter((p) => !POSTES_DIRECTION.includes(p.value));
    const libellePoste = postes.find((p) => p.value === agent?.poste)?.label || getPersonnelPosteLabel(agent?.poste);
    const embauche = agent?.date_embauche ? dayjs(agent.date_embauche) : null;
    const [onglet, setOnglet] = useState(ongletInitial);
    const [primes, setPrimes] = useState([]);
    const [formPrime] = Form.useForm();
    const [contrats, setContrats] = useState([]);
    const [conges, setConges] = useState([]);
    const [fiches, setFiches] = useState([]);
    const [solde, setSolde] = useState(null);
    const [chargement, setChargement] = useState(false);
    const [erreur, setErreur] = useState('');
    const [formContrat] = Form.useForm();
    const [formConge] = Form.useForm();
    const typeContrat = Form.useWatch('type_contrat', formContrat);

    const charger = async () => {
        if (!agent) return;
        setChargement(true);
        setErreur('');
        try {
            const [c, g, f, s, p] = await Promise.all([
                getContrats({ personnel_id: agent.id }),
                getConges({ personnel_id: agent.id }),
                getFichesPaie({ personnel_id: agent.id }),
                getSoldeConge({ personnel_id: agent.id }),
                getPrimes({ personnel_id: agent.id }),
            ]);
            setPrimes(Array.isArray(p) ? p : (p?.results || []));
            setContrats(c || []);
            setConges(g || []);
            setFiches(f || []);
            setSolde(s);
        } catch (e) {
            setErreur(formatApiError(e, 'Impossible de charger le dossier RH.'));
        } finally {
            setChargement(false);
        }
    };

    useEffect(() => {
        if (isOpen) {
            formContrat.resetFields();
            formConge.resetFields();
            formPrime.resetFields();
            setOnglet(ongletInitial);
            charger();
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [isOpen, agent?.id]);

    const enCours = contrats.find((c) => c.statut === 'EN_COURS');

    const enregistrerContrat = async (valeurs) => {
        try {
            await createContrat({
                personnel_id: agent.id,
                type_contrat: valeurs.type_contrat,
                poste_occupe: valeurs.poste_occupe || libellePoste,
                date_debut: valeurs.periode?.[0]?.format('YYYY-MM-DD') || valeurs.date_debut?.format('YYYY-MM-DD'),
                date_fin: valeurs.type_contrat === 'CDI' ? null : valeurs.date_fin?.format('YYYY-MM-DD'),
                salaire_base: valeurs.salaire_base,
                observations: valeurs.observations || '',
            });
            message.success('Contrat enregistré.');
            formContrat.resetFields();
            charger();
        } catch (e) {
            message.error(formatApiError(e, "Le contrat n'a pas été enregistré."));
        }
    };

    const terminer = async (contrat, statut) => {
        try {
            await terminerContrat(contrat.id, { statut, date_fin: dayjs().format('YYYY-MM-DD') });
            message.success(statut === 'RESILIE' ? 'Contrat résilié.' : 'Contrat terminé.');
            charger();
        } catch (e) {
            message.error(formatApiError(e));
        }
    };

    const enregistrerConge = async (valeurs) => {
        try {
            const conge = await demanderConge({
                personnel_id: agent.id,
                type_conge: valeurs.type_conge,
                date_debut: valeurs.periode[0].format('YYYY-MM-DD'),
                date_fin: valeurs.periode[1].format('YYYY-MM-DD'),
                motif: valeurs.motif || '',
            });
            if (valeurs.approuver) await deciderConge(conge.id, 'approuver');
            message.success(valeurs.approuver ? 'Congé enregistré et approuvé.' : 'Demande de congé enregistrée.');
            formConge.resetFields();
            charger();
        } catch (e) {
            message.error(formatApiError(e, "Le congé n'a pas été enregistré."));
            charger();
        }
    };

    const ongletContrat = (
        <div className="space-y-4">
            {enCours ? (
                <Descriptions bordered size="small" column={2} title="Contrat en cours"
                    extra={(
                        <Space>
                            <Popconfirm title="Terminer ce contrat aujourd'hui ?" okText="Terminer" cancelText="Annuler"
                                onConfirm={() => terminer(enCours, 'TERMINE')}>
                                <Button size="small">Terminer</Button>
                            </Popconfirm>
                            <Popconfirm title="Résilier ce contrat aujourd'hui ?" okText="Résilier" cancelText="Annuler"
                                okButtonProps={{ danger: true }} onConfirm={() => terminer(enCours, 'RESILIE')}>
                                <Button size="small" danger>Résilier</Button>
                            </Popconfirm>
                        </Space>
                    )}>
                    <Descriptions.Item label="Type">{enCours.type_contrat_libelle}</Descriptions.Item>
                    <Descriptions.Item label="Poste">{enCours.poste_occupe || '—'}</Descriptions.Item>
                    <Descriptions.Item label="Début">{jour(enCours.date_debut)}</Descriptions.Item>
                    <Descriptions.Item label="Fin">{enCours.date_fin ? jour(enCours.date_fin) : 'Indéterminée'}</Descriptions.Item>
                    <Descriptions.Item label="Salaire de base" span={2}>{formaterFcfa(enCours.salaire_base)}</Descriptions.Item>
                </Descriptions>
            ) : (
                <>
                    <Alert type="warning" showIcon message="Aucun contrat en cours : cet agent n'entre pas dans la paie." />
                    <Form form={formContrat} layout="vertical" onFinish={enregistrerContrat}
                        initialValues={{ type_contrat: 'CDI' }} className="grid grid-cols-2 gap-x-4">
                        <Form.Item name="type_contrat" label="Type de contrat" rules={[{ required: true }]}>
                            <Select options={TYPES_CONTRAT} />
                        </Form.Item>
                        <Form.Item name="poste_occupe" label="Poste occupé" initialValue={libellePoste}
                            extra="Pour un autre poste (promotion), changez d'abord le poste de l'agent : « Modifier »."
                            rules={[{ required: true, message: 'Poste obligatoire' }]}>
                            <Select options={postes.map((p) => ({ value: p.label, label: p.label }))} />
                        </Form.Item>
                        <Form.Item name="date_debut" label="Date de début" rules={[{ required: true, message: 'Date de début obligatoire' }]}
                            extra={embauche ? `Au plus tôt le ${embauche.format('DD/MM/YYYY')} (embauche).` : ''}>
                            <DatePicker format="DD/MM/YYYY" className="w-full"
                                disabledDate={(d) => Boolean(embauche) && d && d.isBefore(embauche, 'day')} />
                        </Form.Item>
                        <Form.Item name="date_fin" label="Date de fin"
                            rules={[{ required: typeContrat !== 'CDI', message: 'Obligatoire hors CDI' }]}>
                            <DatePicker format="DD/MM/YYYY" className="w-full" disabled={typeContrat === 'CDI'}
                                placeholder={typeContrat === 'CDI' ? 'Sans fin (CDI)' : 'Date de fin'} />
                        </Form.Item>
                        <Form.Item name="salaire_base" label="Salaire mensuel de base (FCFA)"
                            rules={[{ required: true, message: 'Salaire obligatoire' }]}>
                            <InputNumber min={1} step={5000} className="w-full"
                                formatter={(v) => `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ' ')}
                                parser={(v) => v.replace(/\s/g, '')} />
                        </Form.Item>
                        <Form.Item name="observations" label="Observations">
                            <Input />
                        </Form.Item>
                        <Button type="primary" htmlType="submit" icon={<FileSignature className="w-4 h-4" />}>
                            Enregistrer le contrat
                        </Button>
                    </Form>
                </>
            )}
            <Table size="small" rowKey="id" dataSource={contrats} pagination={false} loading={chargement}
                locale={{ emptyText: 'Aucun contrat' }}
                columns={[
                    { title: 'Type', dataIndex: 'type_contrat_libelle' },
                    { title: 'Début', dataIndex: 'date_debut', render: jour },
                    { title: 'Fin', dataIndex: 'date_fin', render: (d) => (d ? jour(d) : '—') },
                    { title: 'Salaire', dataIndex: 'salaire_base', render: formaterFcfa },
                    { title: 'Statut', dataIndex: 'statut', render: (s, r) => <Tag color={COULEUR_STATUT_CONTRAT[s]}>{r.statut_libelle}</Tag> },
                ]} />
        </div>
    );

    const ongletConges = (
        <div className="space-y-4">
            {solde && (
                <Alert type="info" showIcon message={`Congé annuel ${solde.annee} : ${solde.pris} jour(s) ouvrable(s) pris sur ${solde.droit}, ${solde.restant} restant(s).`}
                    description="Jours ouvrables : les dimanches et les jours fériés fixes ne comptent pas." />
            )}
            {!enCours && <Alert type="warning" showIcon message="Pas de congé hors contrat : saisissez d'abord le contrat de l'agent." />}
            {enCours && <Form form={formConge} layout="vertical" onFinish={enregistrerConge} initialValues={{ type_conge: 'ANNUEL' }}
                className="grid grid-cols-2 gap-x-4">
                <Form.Item name="type_conge" label="Type" rules={[{ required: true }]}>
                    <Select options={TYPES_CONGE} />
                </Form.Item>
                <Form.Item name="periode" label="Du … au …" rules={[{ required: true, message: 'Choisissez les dates' }]}>
                    <DatePicker.RangePicker format="DD/MM/YYYY" className="w-full" />
                </Form.Item>
                <Form.Item name="motif" label="Motif" className="col-span-2">
                    <Input />
                </Form.Item>
                <Space>
                    <Button htmlType="submit" icon={<CalendarDays className="w-4 h-4" />}>Enregistrer la demande</Button>
                    <Button type="primary" onClick={() => { formConge.setFieldValue('approuver', true); formConge.submit(); }}>
                        Enregistrer et approuver
                    </Button>
                </Space>
                <Form.Item name="approuver" hidden><Input /></Form.Item>
            </Form>}
            <Table size="small" rowKey="id" dataSource={conges} pagination={{ pageSize: 5 }} loading={chargement}
                locale={{ emptyText: 'Aucun congé' }}
                columns={[
                    { title: 'Type', dataIndex: 'type_conge_libelle' },
                    { title: 'Du', dataIndex: 'date_debut', render: jour },
                    { title: 'Au', dataIndex: 'date_fin', render: jour },
                    { title: 'Jours ouvrables', dataIndex: 'nb_jours' },
                    { title: 'Statut', dataIndex: 'statut', render: (s, r) => <Tag color={COULEUR_STATUT_CONGE[s]}>{r.statut_libelle}</Tag> },
                ]} />
        </div>
    );

    const enregistrerPrime = async (v) => {
        try {
            await createPrime({
                personnel_id: agent.id, service: v.service, montant_fcfa: v.montant_fcfa, motif: v.motif || '',
                date_debut: v.periode[0].format('YYYY-MM-DD'),
                date_fin: v.periode[1] ? v.periode[1].format('YYYY-MM-DD') : null,
            });
            message.success('Prime enregistrée : elle entre dans la paie de chaque mois de sa période.');
            formPrime.resetFields();
            charger();
        } catch (e) {
            message.error(formatApiError(e, "La prime n'a pas été enregistrée."));
        }
    };
    const arreterPrime = async (prime) => {
        try {
            await updatePrime(prime.id_prime, { date_fin: dayjs().format('YYYY-MM-DD') });
            message.success('Prime arrêtée à la date du jour.');
            charger();
        } catch (e) {
            message.error(formatApiError(e));
        }
    };
    const supprimerPrime = async (prime) => {
        try {
            await deletePrime(prime.id_prime);
            message.success('Prime supprimée.');
            charger();
        } catch (e) {
            message.error(formatApiError(e));
        }
    };
    const ongletPrimes = (
        <div className="space-y-4">
            <Alert type="info" showIcon message="Une prime est un montant mensuel : elle s'ajoute à la paie de chaque mois compris dans sa période (sans date de fin : jusqu'à son arrêt)." />
            <Form form={formPrime} layout="vertical" onFinish={enregistrerPrime} className="grid grid-cols-2 gap-x-4"
                initialValues={{ service: agent?.service || undefined }}>
                <Form.Item name="motif" label="Motif" rules={[{ required: true, message: 'Motif obligatoire (garde, responsabilité…)' }]}>
                    <Input placeholder="Prime de garde, de responsabilité…" />
                </Form.Item>
                <Form.Item name="montant_fcfa" label="Montant mensuel (FCFA)" rules={[{ required: true, message: 'Montant obligatoire' }]}>
                    <InputNumber min={1} step={5000} className="w-full" />
                </Form.Item>
                <Form.Item name="periode" label="Du … au … (fin facultative)" rules={[{ required: true, message: 'Date de début obligatoire' }]}>
                    <DatePicker.RangePicker format="DD/MM/YYYY" className="w-full" allowEmpty={[false, true]} />
                </Form.Item>
                <Form.Item name="service" label="Service payeur" rules={[{ required: true, message: "L'agent doit être affecté à un service" }]}
                    extra={agent?.service_nom ? `Service de l'agent : ${agent.service_nom}` : "L'agent n'a pas de service : affectez-le d'abord."}>
                    <Select disabled options={agent?.service ? [{ value: agent.service, label: agent.service_nom }] : []} />
                </Form.Item>
                <Button type="primary" htmlType="submit" icon={<Gift className="w-4 h-4" />} disabled={!agent?.service}>Ajouter la prime</Button>
            </Form>
            <Table size="small" rowKey="id_prime" dataSource={primes} pagination={false} locale={{ emptyText: 'Aucune prime' }}
                columns={[
                    { title: 'Motif', dataIndex: 'motif' },
                    { title: 'Montant / mois', dataIndex: 'montant_fcfa', render: formaterFcfa },
                    { title: 'Du', dataIndex: 'date_debut', render: jour },
                    { title: 'Au', dataIndex: 'date_fin', render: (d) => (d ? jour(d) : 'Sans fin') },
                    { title: '', render: (_, p) => (
                        <Space>
                            {(!p.date_fin || dayjs(p.date_fin).isAfter(dayjs(), 'day')) && (
                                <Popconfirm title="Arrêter cette prime aujourd'hui ?" okText="Arrêter" cancelText="Annuler" onConfirm={() => arreterPrime(p)}>
                                    <Button size="small">Arrêter</Button>
                                </Popconfirm>
                            )}
                            <Popconfirm title="Supprimer cette prime ?" description="Les fiches de paie déjà validées ne changent pas."
                                okText="Supprimer" cancelText="Annuler" okButtonProps={{ danger: true }} onConfirm={() => supprimerPrime(p)}>
                                <Button size="small" danger>Supprimer</Button>
                            </Popconfirm>
                        </Space>) },
                ]} />
        </div>
    );

    const ongletPaie = fiches.length === 0 ? (
        <Empty description="Aucune fiche de paie : calculez la paie du mois depuis la page « Paie »." />
    ) : (
        <Table size="small" rowKey="id" dataSource={fiches} pagination={{ pageSize: 6 }}
            expandable={{
                expandedRowRender: (f) => (
                    <ul className="text-sm">
                        {(f.lignes || []).map((l) => (
                            <li key={l.libelle} className="flex justify-between border-b border-gray-100 py-1">
                                <span>{l.libelle}</span><span>{formaterFcfa(l.montant)}</span>
                            </li>
                        ))}
                    </ul>
                ),
            }}
            columns={[
                { title: 'Mois', dataIndex: 'periode' },
                { title: 'Brut', dataIndex: 'salaire_brut', render: formaterFcfa },
                { title: 'Cotisation', dataIndex: 'cotisation_sociale', render: formaterFcfa },
                { title: 'Net à payer', dataIndex: 'net_a_payer', render: (m) => <strong>{formaterFcfa(m)}</strong> },
                { title: 'Statut', dataIndex: 'statut', render: (s, r) => <Tag color={s === 'VALIDEE' ? 'green' : 'gold'}>{r.statut_libelle}</Tag> },
            ]} />
    );

    return (
        <Modal open={isOpen} onCancel={onClose} footer={null} width={860} destroyOnClose
            title={(
                <div className="flex items-center gap-2">
                    <Briefcase className="w-5 h-5 text-primary-end" />
                    <span>Dossier RH — {agent?.prenom} {agent?.nom}</span>
                    <Tag>{getPersonnelPosteLabel(agent?.poste)}</Tag>
                    {agent?.service_nom && <Tag color="blue">{agent.service_nom}</Tag>}
                </div>
            )}>
            {erreur && <Alert type="error" showIcon message={erreur} className="mb-3" />}
            <Tabs activeKey={onglet} onChange={setOnglet} items={[
                { key: 'contrat', label: <span className="flex items-center gap-1"><FileSignature className="w-4 h-4" />Contrat</span>, children: ongletContrat },
                { key: 'conges', label: <span className="flex items-center gap-1"><CalendarDays className="w-4 h-4" />Congés</span>, children: ongletConges },
                { key: 'primes', label: <span className="flex items-center gap-1"><Gift className="w-4 h-4" />Primes ({primes.length})</span>, children: ongletPrimes },
                { key: 'paie', label: <span className="flex items-center gap-1"><Wallet className="w-4 h-4" />Paie</span>, children: ongletPaie },
            ]} />
        </Modal>
    );
}

DossierRhModal.propTypes = {
    isOpen: PropTypes.bool.isRequired,
    agent: PropTypes.object,
    onClose: PropTypes.func.isRequired,
    ongletInitial: PropTypes.string,
};
