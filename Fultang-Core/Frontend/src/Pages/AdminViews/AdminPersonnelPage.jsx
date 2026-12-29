import { useState, useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { motion } from 'framer-motion';
import { Users, Plus, Search, Edit3, Trash2, Eye, KeyRound, AlertTriangle, X, Copy, Info } from 'lucide-react';
import { Table, message, Modal as AntModal, Tag, Input, Select } from 'antd';
import { EtablissementLayout } from './EtablissementLayout.jsx';
import { copierTexte } from '../../Utils/copierTexte.js';
import { getAllPersonnel, deletePersonnel, resetPersonnelPassword, getPersonnelDependencies } from '../../services/personnelApi';
import { getAllServices } from '../../services/servicesApi';
import { getMyFunctionalServices } from '../../services/tenantConfigApi';
import { useAuthentication } from '../../Utils/Provider.jsx';
import { AddPersonnelModal } from './Personnel/AddPersonnelModal.jsx';
import { EditPersonnelModal } from './Personnel/EditPersonnelModal.jsx';
import { PersonnelDetailsModal } from './Personnel/PersonnelDetailsModal.jsx';
import { PersonnelPrimesModal } from './Personnel/PersonnelPrimesModal.jsx';
import { buildPostesOptions, BACKEND_STATUTS, POSTE_CATEGORIES, POSTE_TO_FUNCTIONAL_SERVICE, getServiceId } from '../../constants/personnelPostes.js';

/**
 * Page de gestion du personnel hospitalier.
 * Liste complète avec filtres, recherche, et actions CRUD.
 */
// Comptes que la direction gère elle-même ; les autres agents relèvent du RH (IP-S1-04, IP-S1-08).
const POSTES_DIRECTION = ['rh', 'admin', 'directeur'];

export function AdminPersonnelPage() {
    const { t } = useTranslation();
    const { userData } = useAuthentication();
    const [personnel, setPersonnel] = useState([]);
    const [filteredPersonnel, setFilteredPersonnel] = useState([]);
    const [loading, setLoading] = useState(true);
    const [searchText, setSearchText] = useState('');
    const [filterPoste, setFilterPoste] = useState('');
    const [filterStatut, setFilterStatut] = useState('');
    const [filterCategorie, setFilterCategorie] = useState('');
    const [filterService, setFilterService] = useState('');
    const [services, setServices] = useState([]);
    const [disabledFunctionalServices, setDisabledFunctionalServices] = useState(new Set());

    const [addModalOpen, setAddModalOpen] = useState(false);
    const [editModalOpen, setEditModalOpen] = useState(false);
    const [detailsModalOpen, setDetailsModalOpen] = useState(false);
    const [primesModalOpen, setPrimesModalOpen] = useState(false);
    const [selectedPersonnel, setSelectedPersonnel] = useState(null);
    const [motDePasseReinitialise, setMotDePasseReinitialise] = useState(null);

    const POSTES = buildPostesOptions(t);

    useEffect(() => {
        fetchPersonnel();
        fetchServicesList();
        fetchFunctionalServices();
    }, []);

    const fetchServicesList = async () => {
        try {
            const response = await getAllServices();
            const data = response.results || response.data || response || [];
            setServices(Array.isArray(data) ? data : []);
        } catch {
            setServices([]);
        }
    };

    // Statut « Inactif » affiché quand le FunctionalService associé au
    // poste d'un personnel est désactivé (voir getStatusTag) — même
    // source de vérité que le filtrage à la création (AddPersonnelModal).
    // Purement un affichage : ne modifie jamais `statut` en base, ne
    // supprime aucun compte, ne touche pas à un éventuel User.is_active.
    const fetchFunctionalServices = async () => {
        try {
            const data = await getMyFunctionalServices();
            const disabled = new Set((Array.isArray(data) ? data : []).filter((s) => !s.enabled).map((s) => s.code));
            setDisabledFunctionalServices(disabled);
        } catch (error) {
            console.error('Erreur de chargement de la configuration des services fonctionnels:', error);
            setDisabledFunctionalServices(new Set());
        }
    };

    useEffect(() => {
        let result = [...personnel];

        if (searchText.trim()) {
            const lower = searchText.toLowerCase();
            result = result.filter(p =>
                (p.nom || '').toLowerCase().includes(lower) ||
                (p.prenom || '').toLowerCase().includes(lower) ||
                (p.email || '').toLowerCase().includes(lower) ||
                (p.matricule || '').toLowerCase().includes(lower)
            );
        }

        if (filterPoste) {
            result = result.filter(p => p.poste === filterPoste);
        }

        if (filterStatut) {
            result = result.filter(p => p.statut === filterStatut);
        }
        if (filterCategorie) {
            const allowed = POSTE_CATEGORIES[filterCategorie]?.postes || [];
            result = result.filter(p => allowed.includes(p.poste));
        }
        if (filterService) {
            result = result.filter(p => String(p.service) === String(filterService));
        }

        setFilteredPersonnel(result);
    }, [searchText, filterPoste, filterStatut, filterCategorie, filterService, personnel]);

    const fetchPersonnel = async () => {
        setLoading(true);
        try {
            const response = await getAllPersonnel();
            const data = response.results || response.data || response || [];
            const list = Array.isArray(data) ? data : [];
            // Exclure l'admin connecté de la liste
            const currentId = String(userData?.id || userData?.idpersonnel || '');
            const filtered = currentId
                ? list.filter(p => String(p.id) !== currentId)
                : list;
            // Comptes de direction d'abord (ceux que cette page gère), puis par nom : un compte RH
            // créé par la commande n'est plus perdu en dernière page (recette du 29/12, E7).
            const rang = (p) => (POSTES_DIRECTION.includes(p.poste) ? 0 : 1);
            filtered.sort((a, b) => rang(a) - rang(b)
                || `${a.nom} ${a.prenom}`.localeCompare(`${b.nom} ${b.prenom}`, 'fr'));
            setPersonnel(filtered);
        } catch (error) {
            console.error('Error fetching personnel:', error);
            message.error('Erreur lors du chargement du personnel');
        } finally {
            setLoading(false);
        }
    };

    const handleDelete = (person) => {
        AntModal.confirm({
            title: t('personnel.confirmDelete'),
            icon: <AlertTriangle className="w-5 h-5 text-red-500 mr-2 inline" />,
            content: (
                <div>
                    <p className="font-medium">{person.nom} {person.prenom || ''}</p>
                    <p className="text-sm text-gray-500 mt-1">
                        {person.poste} — {person.email}
                    </p>
                </div>
            ),
            okText: t('common.delete'),
            cancelText: t('common.cancel'),
            okButtonProps: { danger: true },
            onOk: async () => {
                try {
                    await deletePersonnel(person.id);
                    message.success(t('personnel.deleteSuccess'));
                    fetchPersonnel();
                } catch (error) {
                    console.error('Error deleting personnel:', error);
                    if (error.isProtectedError) {
                        message.error(error.message);
                    } else {
                        const msg = error.response?.data?.detail || 'Erreur lors de la suppression';
                        message.error(msg);
                    }
                }
            }
        });
    };

    const handleResetPassword = (person) => {
        AntModal.confirm({
            title: t('personnel.resetPassword'),
            content: (
                <div>
                    <p>{t('personnel.resetPasswordConfirm')}</p>
                    <p className="font-medium mt-2">{person.nom} {person.prenom || ''} ({person.email})</p>
                </div>
            ),
            okText: t('common.confirm'),
            cancelText: t('common.cancel'),
            onOk: async () => {
                try {
                    const reponse = await resetPersonnelPassword(person.email);
                    // Aucun e-mail n'est envoyé : le nouveau mot de passe est montré une fois,
                    // pour être transmis à l'agent, qui devra le changer à sa connexion.
                    setMotDePasseReinitialise({ email: person.email, nom: `${person.prenom || ''} ${person.nom || ''}`.trim(), motDePasse: reponse?.new_password });
                } catch (error) {
                    console.error('Error resetting password:', error);
                    const msg = error.response?.data?.detail || 'Erreur lors de la réinitialisation';
                    message.error(msg);
                }
            }
        });
    };

    const getStatusTag = (statut, poste) => {
        // Le service fonctionnel du poste est désactivé pour ce tenant :
        // affiché comme Inactif quel que soit le `statut` RH réel — le
        // compte, ses données et son `statut` d'origine restent intacts,
        // ce badge est purement visuel (voir fetchFunctionalServices).
        const serviceCode = POSTE_TO_FUNCTIONAL_SERVICE[poste];
        if (serviceCode && disabledFunctionalServices.has(serviceCode)) {
            return (
                <Tag color="default" title="Service désactivé pour cet établissement">
                    {t('personnel.statuses.inactifService', { defaultValue: 'Inactif (service désactivé)' })}
                </Tag>
            );
        }
        const connu = BACKEND_STATUTS.find((s) => s.value === statut);
        return <Tag color={connu?.couleur || 'default'}>{connu ? t(connu.labelKey, { defaultValue: statut }) : statut}</Tag>;
    };

    const getPosteTag = (poste) => {
        const colors = {
            medecin: 'blue',
            infirmier: 'cyan',
            receptioniste: 'purple',
            caissier: 'orange',
            laborantin: 'green',
            pharmacien: 'magenta',
            comptable: 'gold',
            comptable_matiere: 'lime',
            directeur: 'red',
            admin: 'volcano',
        };
        const label = POSTES.find(p => p.value === poste)?.label || poste;
        return <Tag color={colors[poste] || 'default'}>{label}</Tag>;
    };

    const columns = [
        {
            title: '#',
            key: 'index',
            width: 50,
            render: (_, __, index) => <span className="text-gray-400 font-medium">{index + 1}</span>
        },
        {
            title: t('personnel.lastName'),
            key: 'fullname',
            render: (_, record) => (
                <div className="flex items-center gap-3">
                    <div className="w-9 h-9 rounded-full bg-gradient-to-br from-primary-start to-primary-end flex items-center justify-center text-white text-sm font-bold shadow-sm">
                        {(record.nom?.[0] || '?').toUpperCase()}
                    </div>
                    <div>
                        <p className="font-semibold text-gray-800">{record.nom} {record.prenom || ''}</p>
                        <p className="text-xs text-gray-400">{record.matricule || record.email}</p>
                    </div>
                </div>
            )
        },
        {
            title: t('personnel.position'),
            dataIndex: 'poste',
            key: 'poste',
            render: (poste) => getPosteTag(poste)
        },
        {
            title: t('personnel.email'),
            dataIndex: 'email',
            key: 'email',
            ellipsis: true,
            render: (text) => <span className="text-gray-500">{text}</span>
        },
        {
            title: t('personnel.service'),
            dataIndex: 'service_nom',
            key: 'service_nom',
            render: (text) => <span className="text-gray-600">{text || '—'}</span>
        },
        {
            title: t('personnel.status'),
            dataIndex: 'statut',
            key: 'statut',
            width: 100,
            render: (statut, record) => getStatusTag(statut, record.poste)
        },
        {
            title: t('services.actions'),
            key: 'actions',
            width: 200,
            render: (_, record) => (
                <div className="flex items-center gap-1">
                    <button
                        onClick={() => { setSelectedPersonnel(record); setDetailsModalOpen(true); }}
                        className="p-2 rounded-lg bg-blue-50 text-blue-600 hover:bg-blue-100 transition-colors"
                        title={t('personnel.viewDetails')}
                    >
                        <Eye className="w-4 h-4" />
                    </button>
                    {POSTES_DIRECTION.includes(record.poste) && (
                    <button
                        onClick={() => { setSelectedPersonnel(record); setEditModalOpen(true); }}
                        className="p-2 rounded-lg bg-amber-50 text-amber-600 hover:bg-amber-100 transition-colors"
                        title={t('common.edit')}
                    >
                        <Edit3 className="w-4 h-4" />
                    </button>
                    )}
                    <button
                        onClick={() => handleResetPassword(record)}
                        className="p-2 rounded-lg bg-purple-50 text-purple-600 hover:bg-purple-100 transition-colors"
                        title={t('personnel.resetPassword')}
                    >
                        <KeyRound className="w-4 h-4" />
                    </button>
                    {POSTES_DIRECTION.includes(record.poste) && (
                    <button
                        onClick={() => handleDelete(record)}
                        className="p-2 rounded-lg bg-red-50 text-red-500 hover:bg-red-100 transition-colors"
                        title={t('common.delete')}
                    >
                        <Trash2 className="w-4 h-4" />
                    </button>
                    )}
                </div>
            )
        }
    ];

    return (
        <EtablissementLayout>
            <div className="p-6 bg-gray-50 min-h-screen">
                {/* Header */}
                <motion.div
                    initial={{ opacity: 0, y: -20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.5 }}
                    className="mb-6"
                >
                    <div className="flex items-center justify-between">
                        <div>
                            <h1 className="text-2xl font-bold text-gray-800 flex items-center gap-2">
                                <Users className="w-7 h-7 text-primary-end" />
                                {t('personnel.title')}
                            </h1>
                            <p className="text-gray-500 mt-1">{t('admin.manageHospitalPersonnel')}</p>
                            <p className="mt-2 flex items-start gap-2 text-sm text-gray-500 max-w-2xl">
                                <Info className="w-4 h-4 mt-0.5 shrink-0 text-primary-end" />
                                Médecins, infirmières et autres agents sont recrutés et modifiés par le responsable RH.
                                Ici, la direction consulte tout le personnel, réinitialise les mots de passe et gère les
                                comptes de direction (responsable RH, administrateur, directeur).
                            </p>
                        </div>
                        <motion.button
                            whileHover={{ scale: 1.05 }}
                            whileTap={{ scale: 0.95 }}
                            onClick={() => setAddModalOpen(true)}
                            className="flex items-center gap-2 bg-gradient-to-r from-primary-start to-primary-end text-white px-5 py-3 rounded-xl shadow-lg hover:shadow-xl transition-shadow font-medium"
                        >
                            <Plus className="w-5 h-5" />
                            Ajouter un compte de direction
                        </motion.button>
                    </div>
                </motion.div>

                {/* Filters & Table */}
                <motion.div
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.5, delay: 0.1 }}
                    className="bg-white rounded-xl shadow-md border border-gray-100 overflow-hidden"
                >
                    {/* Search and Filters Bar */}
                    <div className="p-4 border-b border-gray-100">
                        <div className="flex flex-wrap items-center gap-3">
                            <Input
                                prefix={<Search className="w-4 h-4 text-gray-400" />}
                                placeholder={t('common.search') + ' (nom, email, matricule)...'}
                                value={searchText}
                                onChange={(e) => setSearchText(e.target.value)}
                                className="max-w-xs"
                                allowClear
                            />
                            <Select
                                placeholder={t('personnel.position')}
                                value={filterPoste || undefined}
                                onChange={(val) => setFilterPoste(val || '')}
                                allowClear
                                className="min-w-[160px]"
                                options={POSTES}
                            />
                            <Select
                                placeholder={t('personnel.status')}
                                value={filterStatut || undefined}
                                onChange={(val) => setFilterStatut(val || '')}
                                allowClear
                                className="min-w-[140px]"
                                options={BACKEND_STATUTS.map(s => ({
                                    value: s.value,
                                    label: t(s.labelKey, { defaultValue: s.value }),
                                }))}
                            />
                            <Select
                                placeholder="Catégorie"
                                value={filterCategorie || undefined}
                                onChange={(val) => setFilterCategorie(val || '')}
                                allowClear
                                className="min-w-[160px]"
                                options={[
                                    { value: 'medical', label: POSTE_CATEGORIES.medical.label },
                                    { value: 'admin', label: POSTE_CATEGORIES.admin.label },
                                ]}
                            />
                            <Select
                                placeholder={t('personnel.service')}
                                value={filterService || undefined}
                                onChange={(val) => setFilterService(val || '')}
                                allowClear
                                className="min-w-[160px]"
                                options={services.map(s => ({
                                    value: String(getServiceId(s)),
                                    label: s.nom_service,
                                }))}
                            />
                            {(searchText || filterPoste || filterStatut || filterCategorie || filterService) && (
                                <button
                                    type="button"
                                    onClick={() => {
                                        setSearchText('');
                                        setFilterPoste('');
                                        setFilterStatut('');
                                        setFilterCategorie('');
                                        setFilterService('');
                                    }}
                                    className="inline-flex items-center gap-1 rounded-lg border border-gray-200 px-3 py-1.5 text-sm text-gray-600 hover:bg-gray-50 hover:text-gray-800 transition-colors"
                                    title={t('common.clearFilters')}
                                >
                                    <X className="w-4 h-4" />
                                    {t('common.clearFilters')}
                                </button>
                            )}
                            <span className="ml-auto text-sm text-gray-400">
                                {filteredPersonnel.length} {t('personnel.membersFound')}
                            </span>
                        </div>
                    </div>

                    <Table
                        columns={columns}
                        dataSource={filteredPersonnel}
                        rowKey="id"
                        loading={loading}
                        pagination={{
                            pageSize: 10,
                            showTotal: (total) => `Total: ${total} membre(s)`,
                            showSizeChanger: { showSearch: false },
                            pageSizeOptions: ['5', '10', '20', '50']
                        }}
                        locale={{ emptyText: t('personnel.noPersonnel') }}
                        rowClassName="hover:bg-gray-50 transition-colors"
                        scroll={{ x: 900 }}
                    />
                </motion.div>
            </div>

            {/* Modals */}
            <AddPersonnelModal
                isOpen={addModalOpen}
                onClose={() => setAddModalOpen(false)}
                onSuccess={fetchPersonnel}
                includeOnlyPostes={POSTES_DIRECTION}
            />
            <AntModal
                open={Boolean(motDePasseReinitialise)}
                title="Mot de passe réinitialisé"
                onOk={() => setMotDePasseReinitialise(null)}
                onCancel={() => setMotDePasseReinitialise(null)}
                okText="J'ai transmis ce mot de passe"
                cancelButtonProps={{ style: { display: 'none' } }}
            >
                {motDePasseReinitialise && (
                    <div className="space-y-3">
                        <p className="text-sm text-gray-600">
                            Transmettez-le vous-même à {motDePasseReinitialise.nom || 'l\'agent'} : il ne sera plus affiché,
                            et l&apos;agent devra le changer à sa prochaine connexion.
                        </p>
                        <div className="rounded-lg bg-gray-50 border border-gray-200 p-4 font-mono text-sm space-y-1">
                            <p><span className="text-gray-500">Email :</span> {motDePasseReinitialise.email}</p>
                            <p><span className="text-gray-500">Nouveau mot de passe :</span> {motDePasseReinitialise.motDePasse}</p>
                        </div>
                        <button
                            type="button"
                            onClick={async () => {
                                try {
                                    await copierTexte(`Email : ${motDePasseReinitialise.email}\nMot de passe temporaire : ${motDePasseReinitialise.motDePasse}`);
                                    message.success('Identifiants copiés');
                                } catch {
                                    message.error('Copie impossible : sélectionnez le texte et copiez-le à la main');
                                }
                            }}
                            className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-gray-300 text-sm font-medium text-gray-700 hover:bg-gray-100 transition-colors"
                        >
                            <Copy className="w-4 h-4" />
                            Copier les identifiants
                        </button>
                    </div>
                )}
            </AntModal>
            <EditPersonnelModal
                isOpen={editModalOpen}
                onClose={() => { setEditModalOpen(false); setSelectedPersonnel(null); }}
                onSuccess={fetchPersonnel}
                personnel={selectedPersonnel}
            />
            <PersonnelDetailsModal
                isOpen={detailsModalOpen}
                onClose={() => { setDetailsModalOpen(false); setSelectedPersonnel(null); }}
                personnel={selectedPersonnel}
                onManagePrimes={(p) => { setDetailsModalOpen(false); setSelectedPersonnel(p); setPrimesModalOpen(true); }}
            />
            <PersonnelPrimesModal
                isOpen={primesModalOpen}
                onClose={() => { setPrimesModalOpen(false); setSelectedPersonnel(null); }}
                personnel={selectedPersonnel}
                services={services}
            />
        </EtablissementLayout>
    );
}

export default AdminPersonnelPage;
