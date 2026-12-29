import { useEffect, useState } from 'react';
import dayjs from 'dayjs';
import { Alert, Button, Input, Modal, Segmented, Space, Table, Tag, message } from 'antd';
import { CalendarDays, Check, X } from 'lucide-react';
import { RhPageCadre } from './RhPageCadre.jsx';
import { COULEUR_STATUT_CONGE, deciderConge, getConges } from '../../services/rhApi.js';
import { formatApiError } from '../../Utils/formatApiError.js';

const jour = (d) => dayjs(d).format('DD/MM/YYYY');

/** Congés : demandes à décider, congés approuvés, historique. Le droit annuel est contrôlé à l'approbation. */
export function RhCongesPage() {
    const [conges, setConges] = useState([]);
    const [filtre, setFiltre] = useState('DEMANDE');
    const [chargement, setChargement] = useState(true);
    const [erreur, setErreur] = useState('');
    const [refus, setRefus] = useState(null);
    const [motif, setMotif] = useState('');

    const charger = async () => {
        setChargement(true);
        try {
            setConges(await getConges(filtre === 'TOUS' ? {} : { statut: filtre }));
            setErreur('');
        } catch (e) {
            setErreur(formatApiError(e, 'Impossible de charger les congés.'));
        } finally {
            setChargement(false);
        }
    };
    useEffect(() => { charger(); }, [filtre]);

    const decider = async (conge, action, commentaire) => {
        try {
            await deciderConge(conge.id, action, commentaire ? { commentaire } : {});
            message.success({ approuver: 'Congé approuvé.', refuser: 'Congé refusé.', annuler: 'Congé annulé.' }[action]);
            setRefus(null);
            setMotif('');
            charger();
        } catch (e) {
            message.error(formatApiError(e));
        }
    };

    return (
        <RhPageCadre titre="Congés" icone={CalendarDays}
            explication="Les agents demandent leurs congés depuis « Mon profil » ; vous pouvez aussi en saisir depuis le dossier RH d'un agent. Un congé annuel au-delà du droit de l'année est refusé à l'approbation.">
            {erreur && <Alert type="error" showIcon message={erreur} className="mb-4" />}
            <Segmented className="mb-4" value={filtre} onChange={setFiltre} options={[
                { label: 'À décider', value: 'DEMANDE' }, { label: 'Approuvés', value: 'APPROUVE' },
                { label: 'Refusés', value: 'REFUSE' }, { label: 'Tous', value: 'TOUS' }]} />
            <Table rowKey="id" loading={chargement} dataSource={conges} pagination={{ pageSize: 12 }} scroll={{ x: 'max-content' }}
                locale={{ emptyText: filtre === 'DEMANDE' ? 'Aucune demande en attente' : 'Aucun congé' }}
                columns={[
                    { title: 'Agent', render: (_, c) => <span className="font-medium">{c.agent ? `${c.agent.nom} ${c.agent.prenom}` : '—'}</span> },
                    { title: 'Service', render: (_, c) => c.agent?.service_nom || '—' },
                    { title: 'Type', dataIndex: 'type_conge_libelle' },
                    { title: 'Du', dataIndex: 'date_debut', render: jour },
                    { title: 'Au', dataIndex: 'date_fin', render: jour },
                    { title: 'Jours', dataIndex: 'nb_jours' },
                    { title: 'Motif', dataIndex: 'motif', ellipsis: true },
                    { title: 'Statut', render: (_, c) => (
                        <Tag color={COULEUR_STATUT_CONGE[c.statut]} title={c.commentaire_decision || ''}>{c.statut_libelle}</Tag>) },
                    { title: '', render: (_, c) => (
                        <Space>
                            {c.statut === 'DEMANDE' && <>
                                <Button size="small" type="primary" icon={<Check className="w-4 h-4" />} onClick={() => decider(c, 'approuver')}>Approuver</Button>
                                <Button size="small" danger icon={<X className="w-4 h-4" />} onClick={() => setRefus(c)}>Refuser</Button>
                            </>}
                            {c.statut === 'APPROUVE' && dayjs(c.date_debut).isAfter(dayjs(), 'day') && (
                                <Button size="small" onClick={() => decider(c, 'annuler')}>Annuler</Button>
                            )}
                        </Space>) },
                ]} />
            <Modal open={Boolean(refus)} title="Refuser la demande de congé" okText="Refuser" cancelText="Annuler"
                okButtonProps={{ danger: true, disabled: !motif.trim() }}
                onOk={() => decider(refus, 'refuser', motif.trim())} onCancel={() => { setRefus(null); setMotif(''); }}>
                <Input.TextArea rows={3} value={motif} onChange={(e) => setMotif(e.target.value)} placeholder="Motif du refus (obligatoire)" />
            </Modal>
        </RhPageCadre>
    );
}

export default RhCongesPage;
