import { useCallback, useEffect, useState } from 'react';
import { Button, Card, Input, Modal, Popconfirm, Space, Table, message } from 'antd';
import { DirectorDashBoard } from './Components/DirectorDashboard';
import { DirectorNavLink } from './DirectorNavLink';
import { DirectorNavBar } from './Components/DirectorNavBar';
import { approuverOrdrePaiement, getOrdresPaiement, refuserOrdrePaiement } from '../../services/accountantApi';
import { formatApiError } from '../../Utils/formatApiError.js';

const fcfa = (v) => `${new Intl.NumberFormat('fr-FR').format(Number(v) || 0)} FCFA`;
const ORIGINES = { caisse: 'Caisse (espèces)', virement: 'Banque (virement)', cheque: 'Banque (chèque)' };

/** Accord du directeur sur les sorties d'argent préparées par le comptable, avant tout paiement. */
export function DirectorDecaissements() {
    const [ordres, setOrdres] = useState([]);
    const [chargement, setChargement] = useState(true);
    const [refus, setRefus] = useState(null);
    const [motif, setMotif] = useState('');

    const charger = useCallback(async () => {
        setChargement(true);
        try {
            const res = await getOrdresPaiement();
            setOrdres((res?.results || res || []).filter((o) => o.statut === 'valide_comptable'));
        } catch (e) {
            message.error(formatApiError(e, 'Impossible de charger les décaissements.'));
        } finally {
            setChargement(false);
        }
    }, []);
    useEffect(() => { charger(); }, [charger]);

    const decider = async (action, succes) => {
        setChargement(true);
        try {
            await action();
            message.success(succes);
            setRefus(null);
        } catch (e) {
            message.error(formatApiError(e, 'La décision n’a pas pu être enregistrée.'), 6);
        } finally {
            charger();
        }
    };

    const colonnes = [
        { title: 'N°', dataIndex: 'numero' },
        {
            title: 'Dépense', key: 'depense',
            render: (_, o) => (
                <div>
                    <strong>{o.motif || o.beneficiaire}</strong>
                    <div className="text-xs text-gray-500">
                        {[o.motif && o.beneficiaire, o.categorie_libelle, o.cree_par_nom && `préparé par ${o.cree_par_nom}`]
                            .filter(Boolean).join(' · ')}
                    </div>
                </div>
            ),
        },
        { title: 'Pièce', dataIndex: 'piece_justificative', render: (p, o) => p || (o.facture ? 'Facture fournisseur' : '—') },
        { title: 'Payé par', dataIndex: 'mode_paiement', render: (m) => ORIGINES[m] || m },
        { title: 'Montant', dataIndex: 'montant', align: 'right', render: (m) => <strong>{fcfa(m)}</strong> },
        {
            title: 'Décision', key: 'decision',
            render: (_, o) => (
                <Space>
                    <Popconfirm title={`Approuver ${fcfa(o.montant)} pour ${o.beneficiaire} ?`} okText="Oui, j’approuve"
                        cancelText="Annuler"
                        onConfirm={() => decider(() => approuverOrdrePaiement(o.id), 'Approuvé : le comptable peut payer.')}>
                        <Button type="primary">Approuver</Button>
                    </Popconfirm>
                    <Button danger onClick={() => { setMotif(''); setRefus(o); }}>Refuser</Button>
                </Space>
            ),
        },
    ];

    return (
        <DirectorDashBoard linkList={DirectorNavLink} requiredRole="directeur">
            <DirectorNavBar />
            <div className="p-6">
                <h1 className="text-2xl font-bold mb-1">Décaissements à approuver</h1>
                <p className="text-gray-500 mb-5">
                    Le comptable prépare la dépense ; aucun argent ne sort avant votre accord.
                </p>
                <Card>
                    <Table rowKey="id" columns={colonnes} dataSource={ordres} loading={chargement} scroll={{ x: 900 }}
                        locale={{ emptyText: 'Aucun décaissement en attente.' }} />
                </Card>
            </div>
            <Modal open={!!refus} title={`Refuser ${refus?.numero}`} okText="Refuser" cancelText="Annuler"
                okButtonProps={{ danger: true, disabled: motif.trim().length < 5 }} confirmLoading={chargement}
                onCancel={() => setRefus(null)}
                onOk={() => decider(() => refuserOrdrePaiement(refus.id, motif.trim()), 'Décaissement refusé.')}>
                <p className="mb-2">Motif du refus (le comptable le verra)</p>
                <Input.TextArea rows={3} maxLength={300} value={motif} onChange={(e) => setMotif(e.target.value)} />
            </Modal>
        </DirectorDashBoard>
    );
}
