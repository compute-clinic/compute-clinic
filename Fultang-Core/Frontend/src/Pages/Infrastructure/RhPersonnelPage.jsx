import { useState, useEffect } from 'react';
import { Table, Tag, Input, Select, message, Button, Tooltip, Badge, Modal } from 'antd';
import { UserPlus, Search, FileText, Edit3, Briefcase, Trash2 } from 'lucide-react';
import { formatApiError } from '../../Utils/formatApiError.js';
import { DossierRhModal } from './DossierRhModal.jsx';
import { CustomDashboard } from '../../GlobalComponents/CustomDashboard.jsx';
import { infrastructureRhNavLink } from './infrastructureNavLink.js';
import { RhNavBar } from './RhNavBar.jsx';
import { deletePersonnel, getAllPersonnel } from '../../services/personnelApi.js';
import { getAllServices } from '../../services/servicesApi.js';
import { AddPersonnelModal } from '../AdminViews/Personnel/AddPersonnelModal.jsx';
import { EditPersonnelModal } from '../AdminViews/Personnel/EditPersonnelModal.jsx';
import { PersonnelPapiersModal } from './PersonnelPapiersModal.jsx';
import { BACKEND_STATUTS, POSTES_RESERVES_RH, getServiceId } from '../../constants/personnelPostes.js';
import { getPersonnelPosteLabel } from '../../Utils/personnelUtils.js';

// Couleurs des statuts : la liste commune de l'interface (IP-S1-03).
const COULEURS_STATUT = Object.fromEntries(BACKEND_STATUTS.map((s) => [s.value, s.couleur]));

export function RhPersonnelPage() {
    const [personnel, setPersonnel] = useState([]);
    const [filtered, setFiltered] = useState([]);
    const [services, setServices] = useState([]);
    const [loading, setLoading] = useState(true);
    const [search, setSearch] = useState('');
    const [filterService, setFilterService] = useState('');
    const [addOpen, setAddOpen] = useState(false);
    const [editOpen, setEditOpen] = useState(false);
    const [papiersOpen, setPapiersOpen] = useState(false);
    const [dossierOpen, setDossierOpen] = useState(false);
    const [selected, setSelected] = useState(null);

    const [ouvrirDossierDe, setOuvrirDossierDe] = useState(null);

    // Après l'ajout d'un agent, « Continuer : saisir le contrat » ouvre son dossier RH (recette du 29/12).
    useEffect(() => {
        if (!ouvrirDossierDe) return;
        const agent = personnel.find((p) => String(p.id) === String(ouvrirDossierDe));
        if (agent) {
            setSelected(agent);
            setDossierOpen(true);
            setOuvrirDossierDe(null);
        }
    }, [ouvrirDossierDe, personnel]);

    const supprimer = (agent) => {
        Modal.confirm({
            title: `Supprimer le compte de ${agent.prenom} ${agent.nom} ?`,
            content: "Le compte, ses contrats, congés, créneaux et primes disparaissent. Un agent qui a des fiches de paie validées ne se supprime pas : changez plutôt son statut (Licencié, Retraité).",
            okText: 'Supprimer', okButtonProps: { danger: true }, cancelText: 'Annuler',
            onOk: async () => {
                try {
                    await deletePersonnel(agent.id);
                    message.success(`Compte de ${agent.prenom} ${agent.nom} supprimé.`);
                    load();
                } catch (e) {
                    message.error(formatApiError(e, "Le compte n'a pas été supprimé."));
                }
            },
        });
    };

    const load = async () => {
        setLoading(true);
        try {
            const [pRes, sRes] = await Promise.all([getAllPersonnel(), getAllServices()]);
            const plist = pRes.results || pRes.data || pRes || [];
            const slist = sRes.results || sRes.data || sRes || [];
            const list = (Array.isArray(plist) ? plist : []).filter(
                (p) => !POSTES_RESERVES_RH.includes(p.poste),
            );
            setPersonnel(list);
            setFiltered(list);
            setServices(Array.isArray(slist) ? slist : []);
        } catch (e) {
            message.error('Impossible de charger le personnel.');
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        load();
    }, []);

    useEffect(() => {
        let rows = [...personnel];
        if (search.trim()) {
            const q = search.toLowerCase();
            rows = rows.filter(
                (p) =>
                    (p.nom || '').toLowerCase().includes(q)
                    || (p.prenom || '').toLowerCase().includes(q)
                    || (p.email || '').toLowerCase().includes(q),
            );
        }
        if (filterService) {
            rows = rows.filter((p) => String(p.service) === String(filterService));
        }
        setFiltered(rows);
    }, [search, filterService, personnel]);

    const columns = [
        {
            title: 'Agent',
            key: 'name',
            render: (_, r) => (
                <div>
                    <p className="font-semibold">{r.nom} {r.prenom}</p>
                    <p className="text-xs text-gray-400">{r.email}</p>
                </div>
            ),
        },
        {
            title: 'Poste',
            dataIndex: 'poste',
            render: (p) => <Tag>{getPersonnelPosteLabel(p)}</Tag>,
        },
        {
            title: 'Service',
            dataIndex: 'service_nom',
            render: (v) => v || '—',
        },
        {
            title: 'Statut',
            dataIndex: 'statut',
            render: (s) => <Tag color={COULEURS_STATUT[s] || 'default'}>{s}</Tag>,
        },
        {
            title: '',
            key: 'act',
            render: (_, r) => (
                // Boutons à icône, comme ailleurs dans l'application (recette du 29/12, C1).
                <div className="flex items-center gap-1">
                    <Tooltip title="Dossier RH : contrat, congés, paie">
                        <button type="button" onClick={() => { setSelected(r); setDossierOpen(true); }}
                            className="p-2 rounded-lg bg-blue-50 text-blue-600 hover:bg-blue-100 transition-colors"
                            aria-label="Dossier RH">
                            <Briefcase className="w-4 h-4" />
                        </button>
                    </Tooltip>
                    <Tooltip title={`Papiers${typeof r.nb_papiers === 'number' ? ` (${r.nb_papiers})` : ''}`}>
                        <Badge count={r.nb_papiers || 0} size="small" color="#6366f1" offset={[-4, 4]}>
                            <button type="button" onClick={() => { setSelected(r); setPapiersOpen(true); }}
                                className="p-2 rounded-lg bg-indigo-50 text-indigo-600 hover:bg-indigo-100 transition-colors"
                                aria-label="Papiers">
                                <FileText className="w-4 h-4" />
                            </button>
                        </Badge>
                    </Tooltip>
                    <Tooltip title="Modifier la fiche ou l'affectation">
                        <button type="button" onClick={() => { setSelected(r); setEditOpen(true); }}
                            className="p-2 rounded-lg bg-amber-50 text-amber-600 hover:bg-amber-100 transition-colors"
                            aria-label="Modifier">
                            <Edit3 className="w-4 h-4" />
                        </button>
                    </Tooltip>
                    <Tooltip title="Supprimer le compte">
                        <button type="button" onClick={() => supprimer(r)}
                            className="p-2 rounded-lg bg-red-50 text-red-500 hover:bg-red-100 transition-colors"
                            aria-label="Supprimer">
                            <Trash2 className="w-4 h-4" />
                        </button>
                    </Tooltip>
                </div>
            ),
        },
    ];

    return (
        <CustomDashboard linkList={infrastructureRhNavLink} requiredRole="rh">
            <RhNavBar />
            <div className="p-6 max-w-6xl mx-auto">
                <div className="flex flex-wrap justify-between items-center gap-4 mb-6">
                    <div>
                        <h1 className="text-2xl font-bold text-gray-800">Personnel</h1>
                        <p className="text-sm text-gray-500">Recrutement, dossier (papiers) et affectation aux services</p>
                    </div>
                    <button
                        type="button"
                        onClick={() => setAddOpen(true)}
                        className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-primary-start text-white text-sm font-semibold"
                    >
                        <UserPlus className="w-4 h-4" />
                        Nouveau personnel
                    </button>
                </div>

                <div className="flex flex-wrap gap-3 mb-4">
                    <Input
                        prefix={<Search className="w-4 h-4 text-gray-400" />}
                        placeholder="Rechercher…"
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        className="max-w-xs"
                    />
                    <Select
                        allowClear
                        placeholder="Service"
                        style={{ minWidth: 200 }}
                        value={filterService || undefined}
                        onChange={(v) => setFilterService(v || '')}
                        options={services.map((s) => ({
                            value: String(getServiceId(s)),
                            label: s.nom_service || s.nom,
                        }))}
                    />
                </div>

                <Table rowKey="id" loading={loading} dataSource={filtered} columns={columns} pagination={{ pageSize: 12 }} />

                <AddPersonnelModal
                    isOpen={addOpen}
                    onClose={() => setAddOpen(false)}
                    onSuccess={() => { setAddOpen(false); load(); }}
                    excludePostes={POSTES_RESERVES_RH}
                    enablePapiers
                    onContinuerVersContrat={(id) => { load(); setOuvrirDossierDe(id); }}
                />
                {selected && (
                    <EditPersonnelModal
                        isOpen={editOpen}
                        onClose={() => { setEditOpen(false); setSelected(null); }}
                        personnel={selected}
                        onSuccess={() => { setEditOpen(false); load(); }}
                    />
                )}
                {selected && dossierOpen && (
                    <DossierRhModal
                        isOpen={dossierOpen}
                        agent={selected}
                        onClose={() => { setDossierOpen(false); setSelected(null); }}
                    />
                )}
                {selected && (
                    <PersonnelPapiersModal
                        open={papiersOpen}
                        personnel={selected}
                        onClose={() => { setPapiersOpen(false); setSelected(null); }}
                        onChanged={load}
                    />
                )}
            </div>
        </CustomDashboard>
    );
}

export default RhPersonnelPage;
