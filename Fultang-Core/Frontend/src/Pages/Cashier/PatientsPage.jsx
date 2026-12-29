import { useCallback, useEffect, useState } from 'react';
import { Alert, Button, Input, Space, Table, message } from 'antd';
import { FilePlus, History, Users, Wallet } from 'lucide-react';
import { CashierLayout } from './components/CashierLayout.jsx';
import { CashierPageHeader } from './components/CashierPageHeader.jsx';
import NouvelleFactureModal from './NouvelleFactureModal.jsx';
import PatientInvoiceModal from './PatientInvoiceModal.jsx';
import { getPatients } from '../../services/caissierApi.js';
import { formatApiError } from '../../Utils/formatApiError.js';

const fcfa = (v) => `${new Intl.NumberFormat('fr-FR').format(Number(v) || 0)} FCFA`;

/** Tous les patients de l'établissement : recherche, facture, quittance, historique. */
export function CashierPatientsPage() {
    const [resultat, setResultat] = useState({ data: [], count: 0, complet: true });
    const [recherche, setRecherche] = useState('');
    const [page, setPage] = useState(1);
    const [chargement, setChargement] = useState(false);
    const [aFacturer, setAFacturer] = useState(null);
    const [encaissement, setEncaissement] = useState(null); // { patient, mode, factureId }

    const charger = useCallback(async () => {
        setChargement(true);
        try {
            setResultat(await getPatients({ q: recherche || undefined, page }));
        } catch (e) {
            message.error(formatApiError(e, 'La liste des patients n’a pas pu être chargée.'));
        } finally {
            setChargement(false);
        }
    }, [recherche, page]);

    useEffect(() => { charger(); }, [charger]);

    const colonnes = [
        { title: 'Matricule', dataIndex: 'matricule', render: (m) => m || '—' },
        { title: 'Patient', key: 'nom', render: (_, p) => <strong>{`${p.nom} ${p.prenom}`.trim()}</strong> },
        { title: 'Âge', dataIndex: 'age', render: (a) => (a == null ? '—' : `${a} ans`) },
        {
            title: 'Factures à régler', dataIndex: 'reste_du_factures', align: 'right',
            render: (reste, p) => (p.nb_factures_dues ? <span className="font-semibold text-red-700">{fcfa(reste)} ({p.nb_factures_dues})</span> : '—'),
        },
        {
            title: '', key: 'actions', align: 'right', fixed: 'right',
            render: (_, p) => (
                <Space>
                    <Button type="primary" icon={<Wallet size={16} />} onClick={() => setEncaissement({ patient: p, mode: 'facturer' })}>Quittance</Button>
                    <Button icon={<FilePlus size={16} />} onClick={() => setAFacturer(p)}>Facture</Button>
                    <Button icon={<History size={16} />} aria-label={`Historique de ${p.nom}`} title="Historique"
                        onClick={() => setEncaissement({ patient: p, mode: 'historique' })} />
                </Space>
            ),
        },
    ];

    return (
        <CashierLayout>
            <CashierPageHeader icon={Users} title="Patients"
                subtitle="Recherchez un patient pour enregistrer sa quittance ou créer sa facture." />
            <div className="bg-white rounded-xl border border-gray-200 p-4">
                <Input.Search placeholder="Nom, matricule ou téléphone…" allowClear enterButton className="mb-4" style={{ maxWidth: 420 }}
                    onSearch={(v) => { setPage(1); setRecherche(v.trim()); }} />
                {!resultat.complet && (
                    <Alert type="warning" showIcon className="mb-4"
                        message="Le suivi médical ne répond pas : seuls les patients déjà connus de la caisse sont affichés." />
                )}
                <Table rowKey="id" columns={colonnes} dataSource={resultat.data} loading={chargement} scroll={{ x: 'max-content' }}
                    locale={{ emptyText: 'Aucun patient trouvé' }}
                    pagination={{ current: page, total: resultat.count, pageSize: 20, showSizeChanger: false, onChange: setPage }} />
            </div>
            <NouvelleFactureModal open={!!aFacturer} patient={aFacturer} onClose={() => setAFacturer(null)}
                onCreee={(facture, patient, encaisser) => {
                    setAFacturer(null);
                    charger();
                    if (encaisser) setEncaissement({ patient, mode: 'facturer', factureId: facture.id });
                }} />
            <PatientInvoiceModal isOpen={!!encaissement} patient={encaissement?.patient} mode={encaissement?.mode}
                factureInitiale={encaissement?.factureId} onClose={() => setEncaissement(null)} onSuccess={charger} />
        </CashierLayout>
    );
}
