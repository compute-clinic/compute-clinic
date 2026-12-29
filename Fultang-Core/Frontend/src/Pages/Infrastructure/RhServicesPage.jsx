import { useEffect, useMemo, useState } from 'react';
import { Alert, Button, Collapse, Empty, Input, Modal, Select, Skeleton, Table, Tag, message } from 'antd';
import { Building2, Search, UserCheck, UserX, Users } from 'lucide-react';
import { CustomDashboard } from '../../GlobalComponents/CustomDashboard.jsx';
import { infrastructureRhNavLink } from './infrastructureNavLink.js';
import { RhNavBar } from './RhNavBar.jsx';
import { BACKEND_STATUTS } from '../../constants/personnelPostes.js';
import { getAllServices } from '../../services/servicesApi.js';
import { getAllPersonnel, updatePersonnel } from '../../services/personnelApi.js';
import { formatApiError } from '../../Utils/formatApiError.js';

// Comptes de direction : rattachés à l'établissement, jamais à un service.
const POSTES_DIRECTION = ['rh', 'admin', 'directeur'];
// Couleurs des statuts : la liste commune de l'interface (IP-S1-03).
const COULEURS_STATUT = Object.fromEntries(BACKEND_STATUTS.map((s) => [s.value, s.couleur]));

const idDuService = (s) => s.id_service ?? s.id;

/**
 * Services de l'établissement, vus par le responsable RH (IP-S1-08) : pour chaque service, son chef,
 * son effectif par poste, ses agents, et l'affectation ou la mutation d'un agent. L'ouverture d'un
 * service reste au circuit administrateur → directeur → CompuClinic (RG-PI-04).
 */
export function RhServicesPage() {
    const [services, setServices] = useState([]);
    const [personnel, setPersonnel] = useState([]);
    const [chargement, setChargement] = useState(true);
    const [erreur, setErreur] = useState('');
    const [recherche, setRecherche] = useState('');
    const [enCours, setEnCours] = useState(null);

    async function charger() {
        setChargement(true);
        setErreur('');
        try {
            const [s, p] = await Promise.all([getAllServices(), getAllPersonnel()]);
            const sl = s.results || s.data || s || [];
            const pl = p.results || p.data || p || [];
            setServices(Array.isArray(sl) ? sl : []);
            setPersonnel(Array.isArray(pl) ? pl : []);
        } catch (error) {
            setErreur(formatApiError(error, 'Impossible de charger les services et le personnel.'));
        } finally {
            setChargement(false);
        }
    }

    useEffect(() => { charger(); }, []);

    const agentsAffectables = useMemo(
        () => personnel.filter((a) => !POSTES_DIRECTION.includes(a.poste)),
        [personnel],
    );
    const sansService = agentsAffectables.filter((a) => !a.service);

    // Changer d'affectation se confirme d'abord, puis un message dit ce qui a été fait (recette du 29/12, P6).
    function confirmerAffectation(agent, serviceId) {
        const nom = services.find((s) => String(idDuService(s)) === String(serviceId))?.nom_service;
        Modal.confirm({
            title: serviceId ? `Affecter ${agent.prenom} ${agent.nom} à ${nom} ?` : `Retirer ${agent.prenom} ${agent.nom} de son service ?`,
            content: agent.service_nom ? `Service actuel : ${agent.service_nom}.` : "L'agent n'a pas encore de service.",
            okText: serviceId ? 'Affecter' : 'Retirer',
            cancelText: 'Annuler',
            onOk: () => affecter(agent, serviceId),
        });
    }

    async function affecter(agent, serviceId) {
        setEnCours(agent.id);
        try {
            await updatePersonnel(agent.id, { service: serviceId ?? null });
            const nom = services.find((s) => String(idDuService(s)) === String(serviceId))?.nom_service;
            message.success(serviceId ? `${agent.prenom} ${agent.nom} affecté(e) à ${nom}` : `${agent.prenom} ${agent.nom} retiré(e) de son service`);
            setPersonnel((liste) => liste.map((a) => (a.id === agent.id
                ? { ...a, service: serviceId ?? null, service_nom: nom || null } : a)));
        } catch (error) {
            message.error(formatApiError(error, "L'affectation a échoué."));
        } finally {
            setEnCours(null);
        }
    }

    const optionsServices = services.map((s) => ({ value: idDuService(s), label: s.nom_service }));

    const colonnesAgents = [
        { title: 'Agent', key: 'nom', render: (_, a) => <span className="font-medium">{a.prenom} {a.nom}</span> },
        { title: 'Poste', dataIndex: 'poste_libelle', render: (p, a) => p || a.poste },
        { title: 'Statut', dataIndex: 'statut', render: (s) => <Tag color={COULEURS_STATUT[s] || 'default'}>{s}</Tag> },
        {
            title: 'Affectation',
            key: 'affectation',
            width: 260,
            render: (_, a) => (
                <Select
                    size="small"
                    className="w-full"
                    value={a.service ?? undefined}
                    placeholder="Choisir un service"
                    options={optionsServices}
                    allowClear
                    loading={enCours === a.id}
                    disabled={enCours === a.id}
                    onChange={(valeur) => confirmerAffectation(a, valeur)}
                />
            ),
        },
    ];

    const filtre = recherche.trim().toLowerCase();
    const servicesAffiches = services.filter((s) => !filtre
        || (s.nom_service || '').toLowerCase().includes(filtre)
        || (s.code_analytique || '').toLowerCase().includes(filtre));

    const panneaux = servicesAffiches.map((service) => {
        const id = idDuService(service);
        const agents = agentsAffectables.filter((a) => String(a.service) === String(id));
        const actifs = agents.filter((a) => a.statut === 'Actif').length;
        const parPoste = agents.reduce((acc, a) => {
            const cle = a.poste_libelle || a.poste;
            acc[cle] = (acc[cle] || 0) + 1;
            return acc;
        }, {});
        const chef = service.chef_service_details;
        return {
            key: String(id),
            label: (
                <div className="flex flex-wrap items-center gap-3">
                    <span className="font-semibold text-gray-800">{service.nom_service}</span>
                    <span className="text-xs text-gray-400">{service.code_analytique}</span>
                    <Tag color="blue">{agents.length} agent(s)</Tag>
                    {agents.length > 0 && actifs < agents.length && <Tag color="orange">{agents.length - actifs} non actif(s)</Tag>}
                    {chef
                        ? <span className="text-xs text-gray-500 inline-flex items-center gap-1"><UserCheck className="w-3 h-3" />Chef : {chef.prenom} {chef.nom}</span>
                        : <span className="text-xs text-amber-600 inline-flex items-center gap-1"><UserX className="w-3 h-3" />Aucun chef nommé</span>}
                </div>
            ),
            children: (
                <div className="space-y-3">
                    {service.desc_service && <p className="text-sm text-gray-500">{service.desc_service}</p>}
                    <div className="flex flex-wrap gap-2">
                        {Object.entries(parPoste).map(([poste, n]) => <Tag key={poste}>{poste} : {n}</Tag>)}
                        {agents.length === 0 && <span className="text-sm text-gray-400">Aucun agent affecté.</span>}
                    </div>
                    {agents.length > 0 && (
                        <Table rowKey="id" size="small" pagination={false} dataSource={agents} columns={colonnesAgents} />
                    )}
                </div>
            ),
        };
    });

    return (
        <CustomDashboard linkList={infrastructureRhNavLink} requiredRole="rh">
            <RhNavBar />
            <div className="p-6 bg-gray-50 min-h-screen max-w-6xl mx-auto">
                <h1 className="text-2xl font-bold text-gray-800 mb-1 flex items-center gap-2">
                    <Building2 className="w-6 h-6 text-primary-end" />
                    Services de l&apos;établissement
                </h1>
                <p className="text-gray-500 mb-6 text-sm">
                    Effectif de chaque service et affectation des agents. L&apos;ouverture d&apos;un nouveau service est
                    demandée par l&apos;administrateur et signée par le directeur. Vous affectez les agents ; le directeur nomme le chef de service parmi
                    les agents actifs que vous avez affectés.
                </p>

                {chargement && <Skeleton active paragraph={{ rows: 6 }} />}
                {!chargement && erreur && (
                    <Alert type="error" showIcon message="Chargement impossible" description={erreur}
                        action={<Button onClick={charger}>Réessayer</Button>} />
                )}
                {!chargement && !erreur && (
                    <div className="space-y-6">
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                            <div className="bg-white rounded-xl border border-gray-100 p-4">
                                <p className="text-xs text-gray-500">Services</p>
                                <p className="text-2xl font-bold">{services.length}</p>
                            </div>
                            <div className="bg-white rounded-xl border border-gray-100 p-4">
                                <p className="text-xs text-gray-500">Agents affectés</p>
                                <p className="text-2xl font-bold">{agentsAffectables.length - sansService.length}</p>
                            </div>
                            <div className="bg-white rounded-xl border border-gray-100 p-4">
                                <p className="text-xs text-gray-500">Agents sans service</p>
                                <p className={`text-2xl font-bold ${sansService.length ? 'text-amber-600' : ''}`}>{sansService.length}</p>
                            </div>
                        </div>

                        {sansService.length > 0 && (
                            <div className="bg-white rounded-xl border border-amber-200 p-4">
                                <h2 className="font-semibold text-gray-800 mb-2 flex items-center gap-2">
                                    <Users className="w-4 h-4 text-amber-600" />
                                    À affecter
                                </h2>
                                <Table rowKey="id" size="small" pagination={false} dataSource={sansService} columns={colonnesAgents} />
                            </div>
                        )}

                        <Input allowClear prefix={<Search className="w-4 h-4 text-gray-400" />} placeholder="Rechercher un service"
                            value={recherche} onChange={(e) => setRecherche(e.target.value)} className="max-w-sm" />
                        {panneaux.length === 0
                            ? <Empty description="Aucun service" />
                            : <Collapse items={panneaux} className="bg-white" />}
                    </div>
                )}
            </div>
        </CustomDashboard>
    );
}

export default RhServicesPage;
