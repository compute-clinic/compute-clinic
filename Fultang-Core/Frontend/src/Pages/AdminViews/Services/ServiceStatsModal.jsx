import { useEffect, useMemo, useState } from 'react';
import PropTypes from 'prop-types';
import { Alert, Button, Modal, Select, Space, Table, Tag, message } from 'antd';
import { useTranslation } from 'react-i18next';
import { Building2, Crown, Stethoscope, Users } from 'lucide-react';
import { getServicePersonnel } from '../../../services/servicesApi';
import { nommerChefService } from '../../../services/rhApi.js';
import { formatApiError } from '../../../Utils/formatApiError.js';
import { getPersonnelPosteLabel } from '../../../Utils/personnelUtils.js';
import { BACKEND_STATUTS } from '../../../constants/personnelPostes.js';
import StatCard from '../../../GlobalComponents/StatCard';

/**
 * Détail d'un service : effectif, chef, agents. Le directeur y nomme le chef de service parmi
 * les agents actifs du service (le RH affecte les agents, le directeur nomme : Sprint 2).
 * Avant : les compteurs restaient à 0, la réponse de l'API (déjà une liste) était relue en « .data ».
 */
export function ServiceStatsModal({ isOpen, onClose, service, peutNommerChef = false, onChanged }) {
    const { t } = useTranslation();
    const [chargement, setChargement] = useState(false);
    const [agents, setAgents] = useState([]);
    const [erreur, setErreur] = useState('');
    const [choixChef, setChoixChef] = useState(null);
    const [chef, setChef] = useState(null);
    const [enCours, setEnCours] = useState(false);

    useEffect(() => {
        if (!service || !isOpen) return;
        setChef(service.chef_service_details || null);
        setChoixChef(service.chef_service_id || null);
        setChargement(true);
        setErreur('');
        getServicePersonnel(service.id ?? service.id_service)
            .then((reponse) => setAgents(Array.isArray(reponse) ? reponse : (reponse?.results || reponse?.data || [])))
            .catch((e) => { setAgents([]); setErreur(formatApiError(e, 'Impossible de lire le personnel du service.')); })
            .finally(() => setChargement(false));
    }, [service, isOpen]);

    const medecins = useMemo(() => agents.filter((a) => a.poste === 'medecin'), [agents]);
    const actifs = useMemo(() => agents.filter((a) => a.statut === 'Actif'), [agents]);
    const parPoste = useMemo(() => {
        const compte = {};
        agents.forEach((a) => { compte[a.poste] = (compte[a.poste] || 0) + 1; });
        return Object.entries(compte);
    }, [agents]);

    const nommer = async (personnelId) => {
        setEnCours(true);
        try {
            const maj = await nommerChefService(service.id ?? service.id_service, personnelId);
            setChef(maj.chef_service_details || null);
            message.success(personnelId ? `Chef du service ${service.nom_service} nommé.` : 'Le service n\'a plus de chef.');
            onChanged?.();
        } catch (e) {
            message.error(formatApiError(e, "La nomination n'a pas été enregistrée."));
        } finally {
            setEnCours(false);
        }
    };

    const colonnes = [
        { title: t('services.lastName'), render: (_, a) => (
            <span className="font-medium">{a.nom} {a.prenom}{chef?.id === a.id && <Crown className="inline w-4 h-4 ml-1 text-amber-500" />}</span>) },
        { title: t('services.position'), render: (_, a) => getPersonnelPosteLabel(a.poste) },
        { title: t('services.email'), dataIndex: 'email' },
        { title: 'Statut', dataIndex: 'statut', render: (s) => <Tag color={BACKEND_STATUTS.find((x) => x.value === s)?.couleur}>{s}</Tag> },
    ];

    return (
        <Modal open={isOpen} onCancel={onClose} footer={null} width={900}
            title={(
                <div className="flex items-center gap-2">
                    <Building2 className="w-5 h-5 text-primary-end" />
                    <span>{t('services.stats.serviceDetails')} - {service?.nom_service}</span>
                </div>
            )}>
            <div className="space-y-6 py-4">
                {erreur && <Alert type="error" showIcon message={erreur} />}
                <div className="bg-gray-50 rounded-lg p-4">
                    <p className="text-gray-600 text-sm">{service?.desc_service || '—'}</p>
                    <p className="text-sm mt-2 flex items-center gap-2">
                        <Crown className="w-4 h-4 text-amber-500" />
                        <span className="font-medium">{t('services.chefService')} :</span>
                        {chef ? `${chef.nom} ${chef.prenom || ''}` : <Tag color="orange">Aucun chef nommé</Tag>}
                    </p>
                    {peutNommerChef ? (
                        <Space className="mt-3" wrap>
                            <Select style={{ minWidth: 300 }} value={choixChef} onChange={setChoixChef} allowClear
                                placeholder={actifs.length ? 'Choisir un agent actif du service' : 'Aucun agent actif dans ce service'}
                                options={actifs.map((a) => ({ value: a.id, label: `${a.nom} ${a.prenom} — ${getPersonnelPosteLabel(a.poste)}` }))} />
                            <Button type="primary" icon={<Crown className="w-4 h-4" />} loading={enCours}
                                disabled={!choixChef || choixChef === chef?.id} onClick={() => nommer(choixChef)}>
                                Nommer chef de service
                            </Button>
                            {chef && <Button loading={enCours} onClick={() => { setChoixChef(null); nommer(null); }}>Retirer le chef</Button>}
                        </Space>
                    ) : (
                        <p className="text-xs text-gray-500 mt-2">Le chef de service est nommé par le directeur, parmi les agents que le RH a affectés au service.</p>
                    )}
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <StatCard icon={Users} title={t('services.stats.totalPersonnel')} value={agents.length}
                        description={`${actifs.length} actif(s)`} color="bg-blue-500" />
                    <StatCard icon={Stethoscope} title={t('services.stats.totalDoctors')} value={medecins.length}
                        description={t('services.positions.medecin')} color="bg-green-500" />
                    <div className="bg-white rounded-xl border border-gray-100 p-4">
                        <p className="text-sm text-gray-500 mb-2">Effectif par poste</p>
                        <div className="flex flex-wrap gap-1">
                            {parPoste.length === 0 ? <span className="text-gray-400 text-sm">—</span>
                                : parPoste.map(([poste, n]) => <Tag key={poste}>{getPersonnelPosteLabel(poste)} : {n}</Tag>)}
                        </div>
                    </div>
                </div>

                <Table columns={colonnes} dataSource={agents} rowKey="id" loading={chargement} pagination={{ pageSize: 6 }}
                    size="small" locale={{ emptyText: t('services.stats.noPersonnel') }} />
            </div>
        </Modal>
    );
}

ServiceStatsModal.propTypes = {
    isOpen: PropTypes.bool.isRequired,
    onClose: PropTypes.func.isRequired,
    service: PropTypes.object,
    peutNommerChef: PropTypes.bool,
    onChanged: PropTypes.func,
};
