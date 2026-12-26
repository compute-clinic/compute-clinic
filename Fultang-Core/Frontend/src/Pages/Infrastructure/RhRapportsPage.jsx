import { useEffect, useState } from 'react';
import { Button, Modal, Table, Tag } from 'antd';
import { CustomDashboard } from '../../GlobalComponents/CustomDashboard.jsx';
import { infrastructureRhNavLink } from './infrastructureNavLink.js';
import { RhNavBar } from './RhNavBar.jsx';
import { rapportApi } from '../../services/comptabiliteMatiereApi';
import { getLoggedPersonnelId } from '../../Utils/personnelUtils';

/**
 * Rapports reçus par le responsable RH (CM-R9, CM-S1-03).
 *
 * Le comptable matière pouvait déjà adresser un rapport au RH, mais le RH
 * n'avait aucune page pour le lire. Lecture seule : liste, détail, « lu ».
 */
export function RhRapportsPage() {
    const [rapports, setRapports] = useState([]);
    const [loading, setLoading] = useState(true);
    const [erreur, setErreur] = useState('');
    const [ouvert, setOuvert] = useState(null);

    async function charger() {
        setLoading(true);
        setErreur('');
        try {
            const userId = getLoggedPersonnelId();
            if (!userId) {
                setErreur('Identifiant personnel introuvable. Veuillez vous reconnecter.');
                return;
            }
            const recus = await rapportApi.getReceivedBy(userId);
            setRapports(Array.isArray(recus) ? recus : (recus?.results || []));
        } catch (err) {
            setErreur(`Impossible de charger les rapports : ${err.message}`);
        } finally {
            setLoading(false);
        }
    }

    useEffect(() => { charger(); }, []);

    async function voir(rapport) {
        setOuvert(rapport);
        if (!rapport.est_lu) {
            try {
                await rapportApi.marquerLu(rapport.id);
                setRapports((liste) => liste.map((r) => (r.id === rapport.id ? { ...r, est_lu: true } : r)));
            } catch {
                // La lecture reste possible ; l'état « lu » sera repris au prochain chargement.
            }
        }
    }

    const columns = [
        {
            title: 'Date',
            dataIndex: 'date_envoi',
            render: (d) => (d ? new Date(d).toLocaleDateString('fr-FR') : ''),
        },
        { title: 'Objet', dataIndex: 'objet', render: (t) => <span className="font-semibold">{t}</span> },
        { title: 'Expéditeur', dataIndex: 'nom_expediteur', render: (t) => t || 'Non renseigné' },
        {
            title: 'État',
            dataIndex: 'est_lu',
            render: (lu) => (lu ? <Tag>Lu</Tag> : <Tag color="red">Nouveau</Tag>),
        },
        {
            title: '',
            key: 'voir',
            render: (_, r) => <Button size="small" onClick={() => voir(r)}>Voir</Button>,
        },
    ];

    return (
        <CustomDashboard linkList={infrastructureRhNavLink} requiredRole="rh">
            <RhNavBar />
            <div className="p-6 max-w-5xl mx-auto">
                <h1 className="text-2xl font-bold mb-1">Rapports reçus</h1>
                <p className="mb-4 text-sm text-gray-500">
                    Rapports que le comptable matière vous adresse (inventaires, matériel affecté au personnel, écarts
                    constatés). Ouvrir un rapport le marque comme lu.
                </p>
                {erreur && <p className="mb-4 text-red-600">{erreur}</p>}
                <Table
                    rowKey={(r) => String(r.id)}
                    loading={loading}
                    dataSource={rapports}
                    columns={columns}
                    pagination={false}
                    locale={{ emptyText: 'Aucun rapport reçu pour le moment' }}
                />
                <Modal
                    open={!!ouvert}
                    title={ouvert?.objet}
                    onCancel={() => setOuvert(null)}
                    footer={<Button onClick={() => setOuvert(null)}>Fermer</Button>}
                >
                    {ouvert && (
                        <div className="space-y-2">
                            <p><strong>Référence :</strong> {ouvert.code_rapport || 'Non renseignée'}</p>
                            <p><strong>Expéditeur :</strong> {ouvert.nom_expediteur || 'Non renseigné'}</p>
                            <p>
                                <strong>Envoyé le :</strong>{' '}
                                {ouvert.date_envoi ? new Date(ouvert.date_envoi).toLocaleString('fr-FR') : ''}
                            </p>
                            <p className="whitespace-pre-wrap pt-2">{ouvert.corps}</p>
                        </div>
                    )}
                </Modal>
            </div>
        </CustomDashboard>
    );
}

export default RhRapportsPage;
