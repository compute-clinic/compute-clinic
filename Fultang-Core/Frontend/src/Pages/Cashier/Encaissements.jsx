import { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, Button, Input, Segmented, Space, Table, Tag, message } from 'antd';
import { History, Plus, Wallet } from 'lucide-react';
import { CashierLayout } from './components/CashierLayout.jsx';
import { CashierPageHeader } from './components/CashierPageHeader.jsx';
import NouvelEncaissementModal from './NouvelEncaissementModal.jsx';
import PatientInvoiceModal from './PatientInvoiceModal.jsx';
import { getPatients, getPatientsAEncaisser } from '../../services/caissierApi.js';
import { useAutoRefresh, deepEqual } from '../../hooks/usePolling';
import { formatApiError } from '../../Utils/formatApiError.js';

const fcfa = (v) => `${new Intl.NumberFormat('fr-FR').format(Number(v) || 0)} FCFA`;
const nomComplet = (p) => `${p.nom || ''} ${p.prenom || ''}`.trim();
const contient = (p, texte) => `${nomComplet(p)} ${p.prenom || ''} ${p.nom || ''} ${p.matricule || ''}`.toLowerCase().includes(texte.toLowerCase());

/** Page unique du guichet : les patients qui ont quelque chose à payer, ou tous les patients. */
export function Encaissements() {
    const [vue, setVue] = useState('a_encaisser');
    const [recherche, setRecherche] = useState('');
    const [aEncaisser, setAEncaisser] = useState(null); // null : pas encore chargé
    const [tous, setTous] = useState({ data: [], count: 0, complet: true });
    const [page, setPage] = useState(1);
    const [chargement, setChargement] = useState(false);
    const [saisie, setSaisie] = useState(false);
    const [encaissement, setEncaissement] = useState(null); // { patient, mode, detail }
    const demande = useRef(0);

    const chargerAEncaisser = useCallback(async (silencieux = false) => {
        try {
            const r = await getPatientsAEncaisser();
            setAEncaisser((avant) => (avant && deepEqual(avant, r.data) ? avant : r.data || []));
        } catch (e) {
            if (!silencieux) message.error(formatApiError(e, 'Les patients à encaisser n’ont pas pu être chargés.'));
        }
    }, []);

    const chargerTous = useCallback(async () => {
        const numero = ++demande.current;
        setChargement(true);
        try {
            const r = await getPatients({ q: recherche || undefined, page });
            if (numero === demande.current) setTous(r);
        } catch (e) {
            message.error(formatApiError(e, 'La liste des patients n’a pas pu être chargée.'));
        } finally {
            if (numero === demande.current) setChargement(false);
        }
    }, [recherche, page]);

    useEffect(() => { chargerAEncaisser(); }, [chargerAEncaisser]);
    useEffect(() => { if (vue === 'tous') chargerTous(); }, [vue, chargerTous]);
    useAutoRefresh(() => chargerAEncaisser(true), 5000, false);

    const recharger = () => {
        chargerAEncaisser(true);
        if (vue === 'tous') chargerTous();
    };

    const enAttente = new Map((aEncaisser || []).map((p) => [p.id, p]));
    const resteDu = (p) => Number(enAttente.get(p.id)?.montant_restant_total ?? p.reste_du_factures ?? 0);
    const lignes = vue === 'tous' ? tous.data : (aEncaisser || []).filter((p) => contient(p, recherche));

    const colonnes = [
        {
            title: 'Patient', key: 'nom',
            render: (_, p) => {
                const ticket = enAttente.get(p.id)?.ticket_numero;
                return (
                    <>
                        {ticket && <Tag color="blue">Ticket {ticket}</Tag>}
                        <strong>{nomComplet(p) || '—'}</strong>
                    </>
                );
            },
        },
        { title: 'Matricule', dataIndex: 'matricule', render: (m) => m || '—' },
        { title: 'Âge', dataIndex: 'age', render: (a) => (a == null ? '—' : `${a} ans`) },
        {
            title: 'Actes à payer', key: 'actes',
            render: (_, p) => {
                const actes = enAttente.get(p.id)?.prestations_a_payer || [];
                if (!actes.length) return resteDu(p) > 0 ? 'Reste dû' : '—';
                return `${actes.slice(0, 2).map((a) => a.libelle).join(', ')}${actes.length > 2 ? ` et ${actes.length - 2} autre(s)` : ''}`;
            },
        },
        {
            title: 'À payer', key: 'reste', align: 'right',
            render: (_, p) => (resteDu(p) > 0 ? <span className="font-semibold text-red-700">{fcfa(resteDu(p))}</span> : '—'),
        },
        {
            title: '', key: 'actions', align: 'right', fixed: 'right',
            render: (_, p) => (
                <Space>
                    <Button type="primary" icon={<Wallet size={16} />}
                        onClick={() => setEncaissement({ patient: enAttente.get(p.id) || p, mode: 'facturer' })}>Encaisser</Button>
                    <Button icon={<History size={16} />} aria-label={`Historique de ${nomComplet(p)}`} title="Historique"
                        onClick={() => setEncaissement({ patient: p, mode: 'historique' })} />
                </Space>
            ),
        },
    ];

    return (
        <CashierLayout>
            <CashierPageHeader icon={Wallet} title="Encaissements"
                subtitle="Choisissez un patient et encaissez : la quittance est émise tout de suite."
                actions={<Button type="primary" icon={<Plus size={16} />} onClick={() => setSaisie(true)}>Nouvel encaissement</Button>} />
            <div className="bg-white rounded-xl border border-gray-200 p-4">
                <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
                    <Segmented value={vue} onChange={(v) => { setVue(v); setPage(1); }} options={[
                        { value: 'a_encaisser', label: `À encaisser${aEncaisser ? ` (${aEncaisser.length})` : ''}` },
                        { value: 'tous', label: 'Tous les patients' },
                    ]} />
                    <Input.Search placeholder={vue === 'tous' ? 'Nom, matricule ou téléphone…' : 'Nom ou matricule…'} allowClear enterButton
                        style={{ maxWidth: 420 }} onSearch={(v) => { setPage(1); setRecherche(v.trim()); }} />
                </div>
                {vue === 'tous' && !tous.complet && (
                    <Alert type="warning" showIcon className="mb-4"
                        message="Le suivi médical ne répond pas : seuls les patients déjà connus de la caisse sont affichés." />
                )}
                <Table rowKey="id" columns={colonnes} dataSource={lignes} scroll={{ x: 'max-content' }}
                    loading={vue === 'tous' ? chargement : aEncaisser === null}
                    locale={{
                        emptyText: vue === 'tous' ? 'Aucun patient trouvé' : (
                            <div className="py-4">
                                <p>{recherche ? 'Ce patient n’a rien à payer.' : 'Aucun patient n’a de paiement en attente.'}</p>
                                <Button onClick={() => { setPage(1); setVue('tous'); }}>Chercher dans tous les patients</Button>
                            </div>
                        ),
                    }}
                    pagination={vue === 'tous'
                        ? { current: page, total: tous.count, pageSize: 20, showSizeChanger: false, onChange: setPage }
                        : { pageSize: 20, showSizeChanger: false, hideOnSinglePage: true }} />
            </div>
            <NouvelEncaissementModal open={saisie} onClose={() => setSaisie(false)}
                onSuite={(patient, detail) => { setSaisie(false); setEncaissement({ patient, mode: 'facturer', detail }); }} />
            <PatientInvoiceModal quittanceSeule isOpen={!!encaissement} patient={encaissement?.patient} mode={encaissement?.mode}
                detail={encaissement?.detail} onClose={() => setEncaissement(null)} onSuccess={recharger} />
        </CashierLayout>
    );
}
