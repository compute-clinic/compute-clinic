import { useState, useEffect } from 'react';
import {
    Card, Table, Button, Tag, Space, message, Tooltip, Statistic,
    Row, Col, Tabs, Alert, Badge, Modal, Form, Input, Divider
} from 'antd';
import {
    SendOutlined, CheckCircleOutlined, DollarOutlined, WalletOutlined,
    ClockCircleOutlined, HistoryOutlined, PlusOutlined, SyncOutlined, InfoCircleOutlined, LockOutlined, SafetyCertificateOutlined
} from '@ant-design/icons';
import AccountantLayout from '../AccountantLayout';
import AccountantPageHeader from '../AccountantPageHeader';
import { Send } from 'lucide-react';
import DepensesMenues from './DepensesMenues.jsx';
import NouveauDecaissementModal from './NouveauDecaissementModal.jsx';
import { getOrdresPaiement, executerOrdrePaiement } from '../../../services/accountantApi';

const { TabPane } = Tabs;

/**
 * Mapping du mode de paiement vers le compte de trésorerie (Classe 5)
 */
const MAPPING_TRESORERIE = {
    caisse:   { compte: '571', intitule: 'Caisse' },
    cheque:   { compte: '521', intitule: 'Banque' },
    virement: { compte: '521', intitule: 'Banque' },
};

export const DecaissementsPage = () => {
    const [loading, setLoading] = useState(false);
    const [ordresApprouves, setOrdresApprouves] = useState([]);
    const [ordresExecutes, setOrdresExecutes] = useState([]);
    const [ordresEnAccord, setOrdresEnAccord] = useState([]);
    const [nouveauOuvert, setNouveauOuvert] = useState(false);
    const [stats, setStats] = useState({ count: 0, total: 0 });

    // Security Authorization Modal states
    const [authModalVisible, setAuthModalVisible] = useState(false);
    const [selectedOP, setSelectedOP] = useState(null);
    const [confirmForm] = Form.useForm();
    const [authLoading, setAuthLoading] = useState(false);

    const fetchData = async () => {
        setLoading(true);
        try {
            const res = await getOrdresPaiement();
            const all = res || [];

            const approuves = all.filter(o => o.statut === 'approuve_directeur');
            setOrdresApprouves(approuves);
            setOrdresEnAccord(all.filter(o => ['valide_comptable', 'refuse'].includes(o.statut)));

            const executes = all.filter(o => o.statut === 'execute' || o.statut === 'comptabilise');
            setOrdresExecutes(executes);

            const totalAPayer = approuves.reduce((acc, o) => acc + parseFloat(o.montant || 0), 0);
            setStats({ count: approuves.length, total: totalAPayer });
        } catch (error) {
            console.error('Error loading decaissements data:', error);
            message.error('Erreur de récupération des ordres de règlement.');
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => { fetchData(); }, []);

    // Initiates the secure prompt
    const triggerConfirmOP = (record) => {
        setSelectedOP(record);
        setAuthModalVisible(true);
        confirmForm.resetFields();
    };

    const handleAuthAndExecuteOP = async (values) => {
        if (!selectedOP) return;

        setAuthLoading(true);
        try {
            // Le serveur vérifie le mot de passe : incorrect, le décaissement est refusé.
            await executerOrdrePaiement(selectedOP.id, values.password);

            message.success('Décaissement signé et exécuté.');
            setAuthModalVisible(false);
            fetchData();
        } catch (error) {
            confirmForm.resetFields();
            message.error(error.response?.data?.error || "Impossible de procéder au décaissement.");
        } finally {
            setAuthLoading(false);
        }
    };

    const formatFCFA = (v) => `${new Intl.NumberFormat('fr-FR').format(v ?? 0)} FCFA`;

    const opColumns = [
        {
            title: 'N° Ordre', dataIndex: 'numero', key: 'numero',
            render: n => <strong style={{ color: '#1890ff' }}>{n}</strong>
        },
        { title: 'Bénéficiaire', dataIndex: 'beneficiaire', key: 'beneficiaire' },
        {
            title: 'Montant', dataIndex: 'montant', key: 'montant',
            render: m => <strong style={{ color: '#f5222d', fontSize: 15 }}>{formatFCFA(m)}</strong>
        },
        {
            title: 'Mode Paiement', dataIndex: 'mode_paiement', key: 'mode',
            render: mode => {
                const safeMode = mode || 'caisse';
                const tresor = MAPPING_TRESORERIE[safeMode] || MAPPING_TRESORERIE.caisse;
                return (
                    <Tooltip title={`Sortie sur compte : ${tresor.compte} — ${tresor.intitule}`}>
                        <Tag color="blue">{safeMode.replace('_', ' ').toUpperCase()}</Tag>
                    </Tooltip>
                );
            }
        },
        {
            title: 'Compte de Sortie', key: 'compte',
            render: (_, record) => {
                const safeMode = record.mode_paiement || 'caisse';
                const tresor = MAPPING_TRESORERIE[safeMode] || MAPPING_TRESORERIE.caisse;
                return <Tag color="purple">{tresor.compte} — {tresor.intitule}</Tag>;
            }
        },
        {
            title: 'Action', key: 'action',
            render: (_, record) => (
                <Button
                    type="primary"
                    icon={<DollarOutlined />}
                    onClick={() => triggerConfirmOP(record)}
                    loading={loading}
                >
                    Payer & Décaisser
                </Button>
            )
        }
    ];

    const accordColumns = [
        opColumns[0],
        {
            title: 'Dépense', key: 'depense',
            render: (_, o) => (
                <div>
                    <strong>{o.motif || o.beneficiaire}</strong>
                    <div style={{ fontSize: 12, color: '#666' }}>
                        {[o.motif && o.beneficiaire, o.categorie_libelle, o.piece_justificative && `Pièce ${o.piece_justificative}`]
                            .filter(Boolean).join(' · ')}
                    </div>
                </div>
            )
        },
        opColumns[2], opColumns[3],
        {
            title: 'État', key: 'etat',
            render: (_, o) => o.statut === 'refuse'
                ? <div><Tag color="red">Refusé</Tag><div style={{ fontSize: 12 }}>{o.motif_refus}</div></div>
                : <Tag color="gold">En attente du directeur</Tag>
        },
    ];

    const historiqueColumns = [
        { title: 'N° Ordre', dataIndex: 'numero', key: 'numero' },
        { title: 'Bénéficiaire', dataIndex: 'beneficiaire', key: 'beneficiaire' },
        {
            title: 'Montant', dataIndex: 'montant', key: 'montant',
            render: m => formatFCFA(m)
        },
        {
            title: 'Mode Paiement', dataIndex: 'mode_paiement', key: 'mode',
            render: mode => {
                const safeMode = mode || 'caisse';
                const tresor = MAPPING_TRESORERIE[safeMode] || MAPPING_TRESORERIE.caisse;
                return <Tag color="purple">{tresor.compte} — {tresor.intitule}</Tag>;
            }
        },
        {
            title: 'Date Exécution', dataIndex: 'date_execution', key: 'date',
            render: d => d ? new Date(d).toLocaleString('fr-FR') : '—'
        },
        {
            title: 'Statut', dataIndex: 'statut', key: 'statut',
            render: s => (
                <Tag color={s === 'comptabilise' ? 'green' : 'cyan'}>
                    {s === 'comptabilise' ? 'COMPTABILISÉ' : 'DÉCAISSÉ'}
                </Tag>
            )
        }
    ];

    return (
        <AccountantLayout>
                <AccountantPageHeader
                    icon={Send}
                    title="Décaissements"
                    subtitle="Préparer une sortie d’argent, puis la payer une fois approuvée par le directeur."
                    actions={(
                        <Space>
                            <Button icon={<SyncOutlined />} onClick={fetchData} loading={loading}>
                                Actualiser
                            </Button>
                            <Button type="primary" icon={<PlusOutlined />} onClick={() => setNouveauOuvert(true)}>
                                Nouveau décaissement
                            </Button>
                        </Space>
                    )}
                />

                {/* Info Banner */}
                <Alert
                    type="info"
                    showIcon
                    icon={<InfoCircleOutlined />}
                    message="1. Vous préparez le décaissement. 2. Le directeur l’approuve ou le refuse. 3. Vous payez en signant avec votre mot de passe : l’argent sort de la caisse ou de la banque et l’écriture est créée."
                    style={{ marginBottom: 24, borderRadius: 8 }}
                />

                {/* KPI Cards */}
                <Row gutter={16} style={{ marginBottom: 24 }}>
                    <Col span={8}>
                        <Card style={{ borderRadius: 10, boxShadow: '0 2px 8px rgba(0,0,0,0.06)' }}>
                            <Statistic
                                title="Ordres en attente de décaissement"
                                value={stats.count}
                                prefix={<SendOutlined style={{ color: '#1890ff' }} />}
                                valueStyle={{ color: stats.count > 0 ? '#fa8c16' : '#52c41a', fontWeight: 700 }}
                            />
                            {stats.count === 0 && (
                                <div style={{ marginTop: 8 }}>
                                    <Tag color="green" icon={<CheckCircleOutlined />}>Aucun paiement en attente</Tag>
                                </div>
                            )}
                        </Card>
                    </Col>
                    <Col span={8}>
                        <Card style={{ borderRadius: 10, boxShadow: '0 2px 8px rgba(0,0,0,0.06)' }}>
                            <Statistic
                                title="Volume total à décaisser"
                                value={stats.total}
                                precision={0}
                                suffix="FCFA"
                                valueStyle={{ color: '#f5222d', fontWeight: 700 }}
                                prefix={<WalletOutlined />}
                            />
                        </Card>
                    </Col>
                    <Col span={8}>
                        <Card style={{ borderRadius: 10, boxShadow: '0 2px 8px rgba(0,0,0,0.06)' }}>
                            <Statistic
                                title="Décaissements effectués (historique)"
                                value={ordresExecutes.length}
                                prefix={<HistoryOutlined style={{ color: '#52c41a' }} />}
                                valueStyle={{ color: '#52c41a', fontWeight: 700 }}
                            />
                        </Card>
                    </Col>
                </Row>

                {/* Tabs */}
                <Tabs defaultActiveKey="pending" size="large">
                    <TabPane
                        tab={
                            <span>
                                <SendOutlined />
                                Ordres à Décaisser
                                {stats.count > 0 && (
                                    <Badge count={stats.count} style={{ marginLeft: 8 }} />
                                )}
                            </span>
                        }
                        key="pending"
                    >
                        {stats.count > 0 && (
                            <Alert
                                type="warning"
                                showIcon
                                message={`${stats.count} ordre(s) en attente — Total : ${formatFCFA(stats.total)}`}
                                style={{ marginBottom: 16 }}
                            />
                        )}
                        <Card style={{ borderRadius: 8, boxShadow: '0 2px 8px rgba(0,0,0,0.04)' }}>
                            <Table
                                dataSource={ordresApprouves}
                                columns={opColumns}
                                rowKey="id"
                                loading={loading}
                                locale={{ emptyText: '✅ Aucun ordre de paiement en attente de décaissement.' }}
                                scroll={{ x: 900 }}
                            />
                        </Card>
                    </TabPane>

                    <TabPane
                        tab={<span><ClockCircleOutlined /> En attente du directeur ({ordresEnAccord.filter(o => o.statut !== 'refuse').length})</span>}
                        key="accord"
                    >
                        <Card style={{ borderRadius: 8, boxShadow: '0 2px 8px rgba(0,0,0,0.04)' }}>
                            <Table
                                dataSource={ordresEnAccord}
                                columns={accordColumns}
                                rowKey="id"
                                loading={loading}
                                locale={{ emptyText: 'Aucun décaissement en attente de l’accord du directeur.' }}
                                scroll={{ x: 900 }}
                            />
                        </Card>
                    </TabPane>

                    <TabPane
                        tab={<span><HistoryOutlined /> Historique des Décaissements</span>}
                        key="history"
                    >
                        <Card style={{ borderRadius: 8, boxShadow: '0 2px 8px rgba(0,0,0,0.04)' }}>
                            <Table
                                dataSource={ordresExecutes}
                                columns={historiqueColumns}
                                rowKey="id"
                                loading={loading}
                                locale={{ emptyText: 'Aucun décaissement dans l\'historique.' }}
                                scroll={{ x: 900 }}
                            />
                        </Card>
                    </TabPane>

                    <TabPane tab={<span><WalletOutlined /> Dépenses menues</span>} key="depenses">
                        <DepensesMenues />
                    </TabPane>
                </Tabs>

                <NouveauDecaissementModal ouvert={nouveauOuvert} onFermer={() => setNouveauOuvert(false)} onCree={fetchData} />

                {/* MODAL: Safe Transaction Authorization Password Prompt */}
                <Modal
                    title={
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: '#d46b08' }}>
                            <SafetyCertificateOutlined style={{ fontSize: '20px' }} />
                            <span>Double Signature : Autorisation de Décaissement</span>
                        </div>
                    }
                    open={authModalVisible}
                    onCancel={() => setAuthModalVisible(false)}
                    footer={null}
                    width={480}
                >
                    {selectedOP && (
                        <div>
                            <Alert
                                type="warning"
                                message={
                                    <span>
                                        Vous vous apprêtez à décaisser physiquement la somme de :
                                        <br />
                                        <strong style={{ fontSize: '18px', color: '#be123c' }}>
                                            {formatFCFA(selectedOP.montant)}
                                        </strong>
                                    </span>
                                }
                                description={
                                    <div style={{ marginTop: 8, fontSize: '12px' }}>
                                        <div><strong>N° Ordre :</strong> {selectedOP.numero}</div>
                                        <div><strong>Bénéficiaire :</strong> {selectedOP.beneficiaire}</div>
                                        <div><strong>Mode de paiement :</strong> {selectedOP.mode_paiement?.toUpperCase()}</div>
                                    </div>
                                }
                                showIcon
                                style={{ marginBottom: 20 }}
                            />
                            <Divider style={{ margin: '12px 0' }} />
                            <Form form={confirmForm} layout="vertical" onFinish={handleAuthAndExecuteOP}>
                                <Form.Item
                                    name="password"
                                    label="Votre mot de passe"
                                    rules={[{ required: true, message: "Veuillez entrer votre mot de passe de connexion pour signer." }]}
                                    extra="Pour des raisons de sécurité, cette action est signée avec vos identifiants pour éviter qu'un tiers n'exécute ce paiement à votre insu."
                                >
                                    <Input.Password
                                        prefix={<LockOutlined style={{ color: '#aaa' }} />}
                                        placeholder="Entrez votre mot de passe"
                                        autoFocus
                                    />
                                </Form.Item>
                                <Form.Item style={{ textAlign: 'right', marginBottom: 0 }}>
                                    <Space>
                                        <Button onClick={() => setAuthModalVisible(false)}>
                                            Annuler
                                        </Button>
                                        <Button type="primary" danger htmlType="submit" loading={authLoading}>
                                            Signer et Décaisser
                                        </Button>
                                    </Space>
                                </Form.Item>
                            </Form>
                        </div>
                    )}
                </Modal>
        </AccountantLayout>
    );
};

export default DecaissementsPage;
