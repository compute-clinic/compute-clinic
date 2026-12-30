import { useEffect, useState } from 'react';
import PropTypes from 'prop-types';
import dayjs from 'dayjs';
import {
    Alert, Button, DatePicker, Descriptions, Empty, Form, Input, Modal, Select, Skeleton, Table, Tabs, Tag, message,
} from 'antd';
import { getPersonnelById } from '../services/personnelApi';
import { BACKEND_STATUTS } from '../constants/personnelPostes.js';
import {
    COULEUR_STATUT_CONGE, CRENEAUX, TYPES_CONGE, deciderConge, demanderConge, formaterFcfa, getConges, getContrats, getFichesPaie,
    getPlanning, getSoldeConge,
} from '../services/rhApi.js';
import { formatApiError } from '../Utils/formatApiError.js';

const jour = (d) => (d ? dayjs(d).format('DD/MM/YYYY') : '—');

/**
 * Fiche de l'agent connecté (bouton « Mon profil » de l'en-tête commun) : son dossier en lecture
 * seule, ses congés (il les demande ici), son planning et ses fiches de paie validées.
 */
export function MonProfilModal({ isOpen, onClose, userData }) {
    const [fiche, setFiche] = useState(null);
    const [chargement, setChargement] = useState(false);
    const [conges, setConges] = useState([]);
    const [solde, setSolde] = useState(null);
    const [planning, setPlanning] = useState([]);
    const [fiches, setFiches] = useState([]);
    const [sousContrat, setSousContrat] = useState(true);
    const [form] = Form.useForm();
    const id = userData?.id || userData?.idpersonnel;

    const chargerRh = () => {
        Promise.allSettled([
            getConges(), getSoldeConge(),
            getPlanning({ personnel_id: id, du: dayjs().format('YYYY-MM-DD'), au: dayjs().add(13, 'day').format('YYYY-MM-DD') }),
            getFichesPaie(), getContrats({ statut: 'EN_COURS' }),
        ]).then(([c, s, p, f, k]) => {
            setSousContrat(k.status === 'fulfilled' ? (k.value || []).length > 0 : true);
            setConges(c.status === 'fulfilled' ? c.value : []);
            setSolde(s.status === 'fulfilled' ? s.value : null);
            setPlanning(p.status === 'fulfilled' ? p.value : []);
            setFiches(f.status === 'fulfilled' ? f.value : []);
        });
    };

    useEffect(() => {
        if (!isOpen || !id) return;
        let annule = false;
        setChargement(true);
        getPersonnelById(id)
            .then((donnees) => { if (!annule) setFiche(donnees); })
            .catch(() => { if (!annule) setFiche(null); })
            .finally(() => { if (!annule) setChargement(false); });
        chargerRh();
        return () => { annule = true; };
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [isOpen, id]);

    const demander = async (valeurs) => {
        try {
            await demanderConge({
                type_conge: valeurs.type_conge,
                date_debut: valeurs.periode[0].format('YYYY-MM-DD'),
                date_fin: valeurs.periode[1].format('YYYY-MM-DD'),
                motif: valeurs.motif || '',
            });
            message.success('Demande envoyée au responsable RH.');
            form.resetFields();
            chargerRh();
        } catch (e) {
            message.error(formatApiError(e, "La demande n'a pas été envoyée."));
        }
    };
    const annuler = async (conge) => {
        try {
            await deciderConge(conge.id, 'annuler');
            message.success('Demande annulée.');
            chargerRh();
        } catch (e) {
            message.error(formatApiError(e));
        }
    };

    const f = fiche || {};
    const statut = BACKEND_STATUTS.find((s) => s.value === f.statut);
    const ongletFiche = chargement ? <Skeleton active /> : (
        <>
            <Descriptions column={1} size="small" bordered>
                <Descriptions.Item label="Nom">{`${f.prenom ?? userData?.prenom ?? ''} ${f.nom ?? userData?.nom ?? ''}`.trim() || '—'}</Descriptions.Item>
                <Descriptions.Item label="E-mail">{f.email || userData?.email || '—'}</Descriptions.Item>
                <Descriptions.Item label="Poste">{f.poste_libelle || f.poste || userData?.poste || '—'}</Descriptions.Item>
                <Descriptions.Item label="Service">{f.service_nom || userData?.service_nom || '—'}</Descriptions.Item>
                <Descriptions.Item label="Matricule">{f.matricule || '—'}</Descriptions.Item>
                <Descriptions.Item label="Date d'embauche">{f.date_embauche || '—'}</Descriptions.Item>
                <Descriptions.Item label="Téléphone">{f.contact || '—'}</Descriptions.Item>
                <Descriptions.Item label="Statut">{f.statut ? <Tag color={statut?.couleur || 'default'}>{f.statut}</Tag> : '—'}</Descriptions.Item>
            </Descriptions>
            <p className="mt-3 text-xs text-gray-500">
                Une information est fausse ? Adressez-vous au responsable RH. Le mot de passe se change avec le
                bouton en forme de clé.
            </p>
        </>
    );
    const ongletConges = (
        <div className="space-y-3">
            {solde && <Alert type="info" showIcon message={`Congé annuel ${solde.annee} : ${solde.restant} jour(s) ouvrable(s) restant(s) sur ${solde.droit}.`}
                description="Les dimanches et les jours fériés fixes ne sont pas décomptés." />}
            {!sousContrat && <Alert type="warning" showIcon message="Vous n'avez pas de contrat en cours : adressez-vous au responsable RH avant de demander un congé." />}
            {sousContrat && <Form form={form} layout="vertical" onFinish={demander} initialValues={{ type_conge: 'ANNUEL' }}>
                <div className="grid grid-cols-2 gap-x-3">
                    <Form.Item name="type_conge" label="Type" rules={[{ required: true }]}><Select options={TYPES_CONGE} /></Form.Item>
                    <Form.Item name="periode" label="Du … au …" rules={[{ required: true, message: 'Choisissez les dates' }]}>
                        <DatePicker.RangePicker format="DD/MM/YYYY" className="w-full"
                            disabledDate={(d) => d && d.isBefore(dayjs(), 'day')} />
                    </Form.Item>
                </div>
                <Form.Item name="motif" label="Motif"><Input /></Form.Item>
                <Button type="primary" htmlType="submit">Demander ce congé</Button>
            </Form>}
            <Table size="small" rowKey="id" dataSource={conges} pagination={{ pageSize: 4 }} locale={{ emptyText: 'Aucune demande' }}
                columns={[
                    { title: 'Type', dataIndex: 'type_conge_libelle' },
                    { title: 'Du', dataIndex: 'date_debut', render: jour },
                    { title: 'Au', dataIndex: 'date_fin', render: jour },
                    { title: 'Statut', render: (_, c) => <Tag color={COULEUR_STATUT_CONGE[c.statut]} title={c.commentaire_decision}>{c.statut_libelle}</Tag> },
                    { title: '', render: (_, c) => (c.statut === 'DEMANDE' || (c.statut === 'APPROUVE' && dayjs(c.date_debut).isAfter(dayjs(), 'day')))
                        && <Button size="small" onClick={() => annuler(c)}>Annuler</Button> },
                ]} />
        </div>
    );
    const ongletPlanning = planning.length === 0 ? <Empty description="Aucun créneau dans les deux prochaines semaines" /> : (
        <Table size="small" rowKey="id" dataSource={planning} pagination={false}
            columns={[
                { title: 'Jour', dataIndex: 'date', render: (d) => dayjs(d).format('dddd DD/MM') },
                { title: 'Créneau', dataIndex: 'creneau', render: (c) => { const def = CRENEAUX.find((x) => x.value === c); return <Tag color={def?.couleur}>{def?.label} · {def?.heures}</Tag>; } },
                { title: 'Service', dataIndex: 'service_nom' },
            ]} />
    );
    const ongletPaie = fiches.length === 0 ? <Empty description="Aucune fiche de paie validée" /> : (
        <Table size="small" rowKey="id" dataSource={fiches} pagination={{ pageSize: 6 }}
            expandable={{ expandedRowRender: (x) => (
                <ul className="text-sm">{(x.lignes || []).map((l) => (
                    <li key={l.libelle} className="flex justify-between py-1 border-b border-gray-100"><span>{l.libelle}</span><span>{formaterFcfa(l.montant)}</span></li>
                ))}</ul>) }}
            columns={[
                { title: 'Mois', dataIndex: 'periode' },
                { title: 'Brut', dataIndex: 'salaire_brut', render: formaterFcfa },
                { title: 'Net à payer', dataIndex: 'net_a_payer', render: (m) => <strong>{formaterFcfa(m)}</strong> },
            ]} />
    );

    return (
        <Modal open={isOpen} onCancel={onClose} footer={null} title="Mon profil" width={680} destroyOnClose>
            <Tabs items={[
                { key: 'fiche', label: 'Ma fiche', children: ongletFiche },
                { key: 'conges', label: 'Mes congés', children: ongletConges },
                { key: 'planning', label: 'Mon planning', children: ongletPlanning },
                { key: 'paie', label: 'Mes fiches de paie', children: ongletPaie },
            ]} />
        </Modal>
    );
}

MonProfilModal.propTypes = {
    isOpen: PropTypes.bool.isRequired,
    onClose: PropTypes.func.isRequired,
    userData: PropTypes.object,
};

export default MonProfilModal;
