import { useEffect, useMemo, useState } from 'react';
import dayjs from 'dayjs';
import { Alert, Input, Segmented, Select, Table, Tag } from 'antd';
import { Briefcase, FileSignature } from 'lucide-react';
import { RhPageCadre } from './RhPageCadre.jsx';
import { DossierRhModal } from './DossierRhModal.jsx';
import { getAllPersonnel } from '../../services/personnelApi.js';
import { COULEUR_STATUT_CONTRAT, TYPES_CONTRAT, formaterFcfa, getContrats } from '../../services/rhApi.js';
import { formatApiError } from '../../Utils/formatApiError.js';
import { getPersonnelPosteLabel } from '../../Utils/personnelUtils.js';

/** Contrats : chaque agent avec son contrat en cours, ceux qui n'en ont pas, les échéances. */
export function RhContratsPage() {
    const [agents, setAgents] = useState([]);
    const [contrats, setContrats] = useState([]);
    const [chargement, setChargement] = useState(true);
    const [erreur, setErreur] = useState('');
    const [vue, setVue] = useState('tous');
    const [recherche, setRecherche] = useState('');
    const [typeContrat, setTypeContrat] = useState(null);
    const [dossier, setDossier] = useState(null);

    const charger = async () => {
        setChargement(true);
        try {
            const [p, c] = await Promise.all([getAllPersonnel(), getContrats({ statut: 'EN_COURS' })]);
            setAgents((p.results || p.data || p || []).filter((a) => !['admin', 'directeur'].includes(a.poste)));
            setContrats(c || []);
            setErreur('');
        } catch (e) {
            setErreur(formatApiError(e, 'Impossible de charger les contrats.'));
        } finally {
            setChargement(false);
        }
    };
    useEffect(() => { charger(); }, []);

    const lignes = useMemo(() => {
        const parAgent = new Map(contrats.map((c) => [String(c.personnel_id), c]));
        const dans30Jours = dayjs().add(30, 'day');
        let liste = agents.map((a) => ({ ...a, contrat: parAgent.get(String(a.id)) || null }));
        if (vue === 'sans') liste = liste.filter((a) => !a.contrat);
        if (typeContrat) liste = liste.filter((a) => a.contrat?.type_contrat === typeContrat);
        if (vue === 'echeance') liste = liste.filter((a) => a.contrat?.date_fin && dayjs(a.contrat.date_fin).isBefore(dans30Jours));
        const q = recherche.trim().toLowerCase();
        if (q) liste = liste.filter((a) => `${a.nom} ${a.prenom} ${a.matricule}`.toLowerCase().includes(q));
        return liste.sort((x, y) => Number(Boolean(x.contrat)) - Number(Boolean(y.contrat))
            || `${x.nom}`.localeCompare(`${y.nom}`, 'fr'));
    }, [agents, contrats, vue, recherche, typeContrat]);

    const sansContrat = agents.filter((a) => !contrats.some((c) => String(c.personnel_id) === String(a.id))).length;

    return (
        <RhPageCadre titre="Contrats" icone={FileSignature}
            explication="Un agent sans contrat en cours n'entre pas dans la paie. Ouvrez son dossier RH pour saisir, terminer ou résilier un contrat.">
            {erreur && <Alert type="error" showIcon message={erreur} className="mb-4" />}
            {sansContrat > 0 && !erreur && (
                <Alert type="warning" showIcon className="mb-4"
                    message={`${sansContrat} agent(s) sans contrat en cours.`} />
            )}
            <div className="flex flex-wrap gap-3 mb-4">
                <Segmented value={vue} onChange={setVue} options={[
                    { label: 'Tous', value: 'tous' }, { label: 'Sans contrat', value: 'sans' },
                    { label: 'Échéance sous 30 jours', value: 'echeance' }]} />
                <Select allowClear placeholder="Tous les types de contrat" style={{ minWidth: 220 }} value={typeContrat}
                    onChange={setTypeContrat} options={TYPES_CONTRAT} />
                <Input.Search allowClear placeholder="Nom, prénom ou matricule" style={{ maxWidth: 280 }}
                    onChange={(e) => setRecherche(e.target.value)} />
            </div>
            <Table rowKey="id" loading={chargement} dataSource={lignes} pagination={{ pageSize: 12 }}
                onRow={(a) => ({ onClick: () => setDossier(a), className: 'cursor-pointer' })}
                columns={[
                    { title: 'Agent', render: (_, a) => <span className="font-medium">{a.nom} {a.prenom}</span> },
                    { title: 'Poste', render: (_, a) => getPersonnelPosteLabel(a.poste) },
                    { title: 'Service', dataIndex: 'service_nom', render: (s) => s || <Tag>Sans service</Tag> },
                    { title: 'Contrat', render: (_, a) => (a.contrat
                        ? <Tag color={COULEUR_STATUT_CONTRAT[a.contrat.statut]}>{a.contrat.type_contrat}</Tag>
                        : <Tag color="red">Aucun</Tag>) },
                    { title: 'Depuis', render: (_, a) => (a.contrat ? dayjs(a.contrat.date_debut).format('DD/MM/YYYY') : '—') },
                    { title: 'Jusqu\'au', render: (_, a) => (a.contrat ? (a.contrat.date_fin ? dayjs(a.contrat.date_fin).format('DD/MM/YYYY') : 'Indéterminé') : '—') },
                    { title: 'Salaire de base', render: (_, a) => (a.contrat ? formaterFcfa(a.contrat.salaire_base) : '—') },
                    { title: '', render: () => <Briefcase className="w-4 h-4 text-blue-500" /> },
                ]} />
            {dossier && (
                <DossierRhModal isOpen agent={dossier} onClose={() => { setDossier(null); charger(); }} />
            )}
        </RhPageCadre>
    );
}

export default RhContratsPage;
