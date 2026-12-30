import { useCallback, useEffect, useState } from 'react';
import PropTypes from 'prop-types';
import { Alert, Button, Descriptions, Input, InputNumber, Modal, Select, Space, Table, Tag, Tooltip, message } from 'antd';
import { Ban, History, Printer, RefreshCw, Undo2, Wallet } from 'lucide-react';
import {
    annulerRecu, creerAvoir, getFacturesPatient, getHistoriqueFacture,
} from '../services/facturesPatientApi.js';
import { imprimerRecu } from '../Utils/imprimerRecu.js';
import { formatApiError } from '../Utils/formatApiError.js';

const fcfa = (v) => `${new Intl.NumberFormat('fr-FR').format(Number(v) || 0)} FCFA`;
const COULEURS = { non_reglee: 'red', partiellement_reglee: 'orange', soldee: 'green' };
const TYPES = { facture: 'Facture', reglement: 'Règlement', annulation: 'Reçu annulé', avoir: 'Avoir' };

const RENSEIGNEMENTS = [
    ['motif', 'Motif'], ['date_facture', 'Date'], ['date_echeance', 'Échéance'], ['service', 'Service'],
    ['prescripteur', 'Prescripteur'], ['payeur', 'Payeur'], ['payeur_telephone', 'Téléphone du payeur'],
    ['assureur', 'Assureur ou société'], ['numero_police', 'N° de police'], ['observations', 'Observations'],
    ['cree_par_nom', 'Créée par'],
];
const COLONNES_LIGNES = [
    { title: 'Acte', dataIndex: 'libelle' },
    { title: 'Quantité', dataIndex: 'quantite', align: 'right', render: (q) => q ?? 1 },
    { title: 'Prix unitaire', dataIndex: 'prix_unitaire', align: 'right', render: (p, l) => fcfa(p ?? l.montant) },
    { title: 'Montant', dataIndex: 'montant', align: 'right', render: fcfa },
];

/**
 * Factures des patients : solde, règlements et avoirs.
 * `onEncaisser(facture)` : bouton « Encaisser » sur les factures avec un reste dû (caisse).
 * `rafraichir` : change de valeur pour recharger la liste.
 * `peutCorriger` : annuler un reçu ou émettre un avoir (comptable ; le serveur le vérifie aussi).
 */
export default function FacturesPatients({ peutCorriger = false, onEncaisser = null, rafraichir = 0 }) {
    const [factures, setFactures] = useState([]);
    const [total, setTotal] = useState(0);
    const [page, setPage] = useState(1);
    const [chargement, setChargement] = useState(false);
    const [recherche, setRecherche] = useState('');
    const [statut, setStatut] = useState('');
    const [detail, setDetail] = useState(null); // { facture, historique }
    const [correction, setCorrection] = useState(null); // { type: 'avoir' | 'recu', facture, recu }
    const [motif, setMotif] = useState('');
    const [montant, setMontant] = useState(null);
    const [envoi, setEnvoi] = useState(false);

    const charger = useCallback(async () => {
        setChargement(true);
        try {
            const r = await getFacturesPatient({ search: recherche || undefined, statut: statut || undefined, page });
            setFactures(r); // tableau de la page ; axiosInstanceCompta y ajoute « count »
            setTotal(r.count ?? r.length);
        } catch (e) {
            message.error(formatApiError(e, 'Les factures n’ont pas pu être chargées.'));
        } finally {
            setChargement(false);
        }
    }, [recherche, statut, page]);

    useEffect(() => { charger(); }, [charger, rafraichir]);

    const ouvrirDetail = async (facture) => {
        try {
            setDetail(await getHistoriqueFacture(facture.id));
        } catch (e) {
            message.error(formatApiError(e, 'L’historique n’a pas pu être chargé.'));
        }
    };

    const imprimer = (id) => imprimerRecu(id).catch((e) => message.error(formatApiError(e, 'Impression impossible.')));

    const corriger = (type, facture, recu = null) => {
        setMotif('');
        setMontant(null);
        setCorrection({ type, facture, recu });
    };

    const annulable = correction ? Number(correction.facture.montant_total) - Number(correction.facture.total_avoirs) : 0;

    const confirmer = async () => {
        setEnvoi(true);
        try {
            if (correction.type === 'avoir') {
                const r = await creerAvoir(correction.facture.id, { motif, montant: montant || undefined });
                message.success(`Avoir ${r.avoir.numero} de ${fcfa(r.avoir.montant)} enregistré.`);
            } else {
                await annulerRecu(correction.recu.id, motif);
                message.success(`Reçu ${correction.recu.numero} annulé.`);
            }
            const { facture } = correction;
            setCorrection(null);
            await charger();
            if (detail) await ouvrirDetail(facture);
        } catch (e) {
            message.error(formatApiError(e, 'La correction a été refusée.'), 6);
        } finally {
            setEnvoi(false);
        }
    };

    const colonnes = [
        { title: 'Facture', dataIndex: 'numero', render: (n) => <strong>{n}</strong> },
        { title: 'Date', dataIndex: 'date_facture', render: (d) => new Date(d).toLocaleDateString('fr-FR') },
        { title: 'Patient', dataIndex: 'patient_nom', render: (n) => n || '—' },
        { title: 'Montant', dataIndex: 'montant_total', align: 'right', render: fcfa },
        { title: 'Réglé', dataIndex: 'total_regle', align: 'right', render: fcfa },
        { title: 'Avoirs', dataIndex: 'total_avoirs', align: 'right', render: (v) => (Number(v) ? fcfa(v) : '—') },
        {
            title: 'Reste dû', dataIndex: 'reste_du', align: 'right',
            render: (v, f) => (Number(f.trop_percu) > 0
                ? <Tag color="purple">Trop-perçu {fcfa(f.trop_percu)}</Tag> : <strong>{fcfa(v)}</strong>),
        },
        {
            title: 'Statut', dataIndex: 'statut_libelle',
            render: (s, f) => (f.est_annulee ? <Tag>Annulée par avoir</Tag> : <Tag color={COULEURS[f.statut]}>{s}</Tag>),
        },
        {
            title: '', key: 'actions', align: 'right', fixed: 'right',
            render: (_, f) => (
                <Space>
                    {onEncaisser && Number(f.reste_du) > 0 && (
                        <Tooltip title="Encaisser"><Button type="primary" aria-label={`Encaisser ${f.numero}`} icon={<Wallet size={16} />} onClick={() => onEncaisser(f)} /></Tooltip>
                    )}
                    <Tooltip title="Historique"><Button aria-label={`Historique de ${f.numero}`} icon={<History size={16} />} onClick={() => ouvrirDetail(f)} /></Tooltip>
                    {peutCorriger && !f.est_annulee && (
                        <Tooltip title="Émettre un avoir"><Button aria-label={`Avoir sur ${f.numero}`} icon={<Undo2 size={16} />} onClick={() => corriger('avoir', f)} /></Tooltip>
                    )}
                </Space>
            ),
        },
    ];

    const colonnesHistorique = [
        { title: 'Date', dataIndex: 'date', render: (d) => new Date(d).toLocaleString('fr-FR') },
        {
            title: 'Opération', dataIndex: 'type',
            render: (t, l) => <Tag color={{ avoir: 'orange', annulation: 'red', reglement: 'green' }[t]}>{TYPES[t]}{t === 'reglement' && l.est_annulee ? ' (annulé)' : ''}</Tag>,
        },
        { title: 'Numéro', dataIndex: 'numero' },
        { title: 'Détail', dataIndex: 'libelle' },
        { title: 'Montant', dataIndex: 'effet', align: 'right', render: (v) => `${Number(v) > 0 ? '+' : ''}${fcfa(v)}` },
        { title: 'Solde après', dataIndex: 'solde_apres', align: 'right', render: (v) => <strong>{fcfa(v)}</strong> },
        { title: 'Par', dataIndex: 'par' },
        {
            title: '', key: 'actions', fixed: 'right',
            render: (_, l) => l.type === 'reglement' && (
                <Space>
                    <Tooltip title="Imprimer le reçu"><Button size="small" aria-label={`Imprimer ${l.numero}`} icon={<Printer size={14} />} onClick={() => imprimer(l.id)} /></Tooltip>
                    {peutCorriger && !l.est_annulee && (
                        <Tooltip title="Annuler le reçu"><Button size="small" danger aria-label={`Annuler ${l.numero}`} icon={<Ban size={14} />} onClick={() => corriger('recu', detail.facture, l)} /></Tooltip>
                    )}
                </Space>
            ),
        },
    ];

    return (
        <div className="bg-white rounded-xl border border-gray-200 p-4">
            <Space wrap className="mb-4">
                <Input.Search placeholder="N° de facture, patient, motif…" allowClear style={{ width: 280 }}
                    onSearch={(v) => { setPage(1); setRecherche(v.trim()); }} />
                <Select value={statut} style={{ width: 210 }} onChange={(v) => { setPage(1); setStatut(v); }} options={[
                    { value: '', label: 'Tous les statuts' }, { value: 'non_reglee', label: 'Non réglées' },
                    { value: 'partiellement_reglee', label: 'Partiellement réglées' }, { value: 'soldee', label: 'Soldées' },
                ]} />
                <Button icon={<RefreshCw size={16} />} onClick={charger}>Actualiser</Button>
            </Space>
            <Table rowKey="id" columns={colonnes} dataSource={factures} loading={chargement} scroll={{ x: 'max-content' }}
                locale={{ emptyText: 'Aucune facture' }}
                pagination={{ current: page, total, pageSize: 20, showSizeChanger: false, onChange: setPage }} />

            <Modal open={!!detail} onCancel={() => setDetail(null)} footer={null} width={1000}
                title={detail && `Facture ${detail.facture.numero} — ${detail.facture.patient_nom || 'patient'}`}>
                {detail && (
                    <>
                        <Descriptions size="small" column={2} className="mb-4"
                            items={RENSEIGNEMENTS.filter(([champ]) => detail.facture[champ]).map(([champ, label]) => ({
                                key: champ, label,
                                children: champ.startsWith('date_') ? new Date(detail.facture[champ]).toLocaleDateString('fr-FR') : detail.facture[champ],
                            }))} />
                        <Table rowKey={(l) => `${l.prestation}-${l.libelle}-${l.montant}`} size="small" pagination={false} className="mb-4"
                            columns={COLONNES_LIGNES} dataSource={detail.facture.lignes} />
                        <Table rowKey={(l) => `${l.type}-${l.numero}`} size="small" pagination={false} scroll={{ x: 'max-content' }}
                            columns={colonnesHistorique} dataSource={detail.historique} />
                    </>
                )}
            </Modal>

            <Modal open={!!correction} onCancel={() => setCorrection(null)} onOk={confirmer} confirmLoading={envoi}
                okText={correction?.type === 'avoir' ? 'Émettre l’avoir' : 'Annuler le reçu'} cancelText="Retour"
                okButtonProps={{ danger: true, disabled: motif.trim().length < 5 }}
                title={correction?.type === 'avoir' ? `Avoir sur la facture ${correction.facture.numero}` : `Annuler le reçu ${correction?.recu?.numero || ''}`}>
                {correction?.type === 'avoir' ? (
                    <label className="block mb-3">
                        <span className="block text-sm font-semibold mb-1">Montant de l’avoir (vide : annuler toute la facture)</span>
                        <InputNumber value={montant} onChange={setMontant} min={1} max={annulable} precision={0} addonAfter="FCFA" className="w-full"
                            placeholder={String(annulable)} />
                    </label>
                ) : (
                    <Alert className="mb-3" type="warning" showIcon
                        message="Le reçu garde son numéro avec la mention « annulé » et la facture redevient due. Un paiement en espèces est rendu par la caisse ouverte." />
                )}
                <label className="block">
                    <span className="block text-sm font-semibold mb-1">Motif *</span>
                    <Input.TextArea rows={2} maxLength={300} value={motif} onChange={(e) => setMotif(e.target.value)} />
                </label>
            </Modal>
        </div>
    );
}

FacturesPatients.propTypes = {
    peutCorriger: PropTypes.bool,
    onEncaisser: PropTypes.func,
    rafraichir: PropTypes.number,
};
