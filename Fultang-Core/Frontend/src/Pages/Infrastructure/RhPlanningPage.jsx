import { useEffect, useMemo, useState } from 'react';
import dayjs from 'dayjs';
import { Alert, Button, Empty, Modal, Popconfirm, Select, Space, Tag, Tooltip, message } from 'antd';
import { CalendarClock, ChevronLeft, ChevronRight, Plus } from 'lucide-react';
import { RhPageCadre } from './RhPageCadre.jsx';
import { getAllPersonnel } from '../../services/personnelApi.js';
import { getAllServices } from '../../services/servicesApi.js';
import { CRENEAUX, createCreneau, deleteCreneau, getConges, getPlanning } from '../../services/rhApi.js';
import { formatApiError } from '../../Utils/formatApiError.js';
import { getServiceId } from '../../constants/personnelPostes.js';
import { getPersonnelPosteLabel } from '../../Utils/personnelUtils.js';

const JOURS = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'];
const lundiDe = (d) => { const j = dayjs(d); return j.subtract((j.day() + 6) % 7, 'day').startOf('day'); };

/** Planning hebdomadaire d'un service : un agent par ligne, un jour par colonne, ses créneaux dans la case. */
export function RhPlanningPage() {
    const [services, setServices] = useState([]);
    const [service, setService] = useState(null);
    const [agents, setAgents] = useState([]);
    const [creneaux, setCreneaux] = useState([]);
    const [conges, setConges] = useState([]);
    const [lundi, setLundi] = useState(lundiDe(dayjs()));
    const [erreur, setErreur] = useState('');
    const [ajout, setAjout] = useState(null);
    const [choix, setChoix] = useState('MATIN');

    const jours = useMemo(() => Array.from({ length: 7 }, (_, i) => lundi.add(i, 'day')), [lundi]);

    useEffect(() => {
        Promise.all([getAllServices(), getAllPersonnel()]).then(([s, p]) => {
            const liste = (s.results || s.data || s || []).filter((x) => (x.nom_service || '').toLowerCase() !== 'administration');
            setServices(liste);
            setAgents(p.results || p.data || p || []);
            if (liste.length) setService(String(getServiceId(liste[0])));
        }).catch((e) => setErreur(formatApiError(e)));
    }, []);

    const charger = async () => {
        if (!service) return;
        try {
            const [c, g] = await Promise.all([
                getPlanning({ ...(service === 'TOUS' ? {} : { service }), du: jours[0].format('YYYY-MM-DD'), au: jours[6].format('YYYY-MM-DD') }),
                getConges({ statut: 'APPROUVE' }),
            ]);
            setCreneaux(c || []);
            setConges(g || []);
            setErreur('');
        } catch (e) {
            setErreur(formatApiError(e, 'Impossible de charger le planning.'));
        }
    };
    useEffect(() => { charger(); }, [service, lundi]);

    // « Tous les services » : chaque agent actif affecté, rangé par service (recette du 29/12, L1).
    const agentsDuService = agents.filter((a) => (service === 'TOUS' ? Boolean(a.service) : String(a.service) === String(service))
        && (a.statut === 'Actif' || a.statut === 'Congé')
        && services.some((s) => String(getServiceId(s)) === String(a.service)))
        .sort((x, y) => `${x.service_nom} ${x.nom}`.localeCompare(`${y.service_nom} ${y.nom}`, 'fr'));
    const enConge = (agent, date) => conges.find((c) => String(c.personnel_id) === String(agent.id)
        && !date.isBefore(dayjs(c.date_debut), 'day') && !date.isAfter(dayjs(c.date_fin), 'day'));

    const ajouter = async () => {
        try {
            await createCreneau({ personnel_id: ajout.agent.id, service: Number(service === 'TOUS' ? ajout.agent.service : service),
                date: ajout.date.format('YYYY-MM-DD'), creneau: choix });
            message.success(`${CRENEAUX.find((c) => c.value === choix).label} ajouté pour ${ajout.agent.prenom} ${ajout.agent.nom}.`);
            setAjout(null);
            charger();
        } catch (e) {
            message.error(formatApiError(e, "Le créneau n'a pas été ajouté."));
        }
    };
    const retirer = async (creneau) => {
        try {
            await deleteCreneau(creneau.id);
            message.success('Créneau retiré.');
            charger();
        } catch (e) {
            message.error(formatApiError(e));
        }
    };

    return (
        <RhPageCadre titre="Planning" icone={CalendarClock}
            explication="Cliquez sur une case pour ajouter un créneau ; sur un créneau pour le retirer. Un agent en congé approuvé ou non actif ne peut pas être planifié, ni avoir deux fois le même créneau, ni un autre créneau un jour de garde 24 h."
            actions={(
                <Space>
                    <Select style={{ minWidth: 220 }} value={service} onChange={setService}
                        options={[{ value: 'TOUS', label: 'Tous les services' },
                            ...services.map((s) => ({ value: String(getServiceId(s)), label: s.nom_service }))]} />
                    <Button icon={<ChevronLeft className="w-4 h-4" />} onClick={() => setLundi(lundi.subtract(7, 'day'))} />
                    <span className="font-medium">Semaine du {jours[0].format('DD/MM')} au {jours[6].format('DD/MM/YYYY')}</span>
                    <Button icon={<ChevronRight className="w-4 h-4" />} onClick={() => setLundi(lundi.add(7, 'day'))} />
                    <Button onClick={() => setLundi(lundiDe(dayjs()))}>Cette semaine</Button>
                </Space>
            )}>
            {erreur && <Alert type="error" showIcon message={erreur} className="mb-4" />}
            <div className="flex flex-wrap gap-2 mb-3">
                {CRENEAUX.map((c) => <Tag key={c.value} color={c.couleur}>{c.label} · {c.heures}</Tag>)}
                <Tag color="default">Congé</Tag>
            </div>
            {agentsDuService.length === 0 ? (
                <Empty description="Aucun agent actif dans ce service : affectez-en depuis la page « Services »." />
            ) : (
                <div className="overflow-x-auto bg-white rounded-xl shadow-sm border border-gray-100">
                    <table className="w-full text-sm">
                        <thead>
                            <tr className="bg-gray-50">
                                <th className="text-left p-3 w-56">Agent</th>
                                {jours.map((d, i) => (
                                    <th key={d.format()} className={`p-3 text-center ${d.isSame(dayjs(), 'day') ? 'text-primary-end' : ''}`}>
                                        {JOURS[i]} {d.format('DD/MM')}
                                    </th>
                                ))}
                            </tr>
                        </thead>
                        <tbody>
                            {agentsDuService.map((agent) => (
                                <tr key={agent.id} className="border-t border-gray-100">
                                    <td className="p-3">
                                        <p className="font-medium">{agent.nom} {agent.prenom}</p>
                                        <p className="text-xs text-gray-400">{getPersonnelPosteLabel(agent.poste)}{service === 'TOUS' ? ` · ${agent.service_nom}` : ''}</p>
                                    </td>
                                    {jours.map((d) => {
                                        const conge = enConge(agent, d);
                                        const ici = creneaux.filter((c) => String(c.personnel_id) === String(agent.id)
                                            && c.date === d.format('YYYY-MM-DD'));
                                        return (
                                            <td key={d.format()} className={`p-2 align-top text-center ${conge ? 'bg-gray-100' : 'hover:bg-blue-50 cursor-pointer'}`}
                                                onClick={() => !conge && setAjout({ agent, date: d })}>
                                                {conge ? <Tag>{conge.type_conge_libelle}</Tag> : (
                                                    <div className="flex flex-col gap-1 items-center min-h-[2rem]">
                                                        {ici.map((c) => {
                                                            const def = CRENEAUX.find((x) => x.value === c.creneau);
                                                            return (
                                                                <Popconfirm key={c.id} title="Retirer ce créneau ?" okText="Retirer" cancelText="Garder"
                                                                    onConfirm={(e) => { e?.stopPropagation(); retirer(c); }}
                                                                    onCancel={(e) => e?.stopPropagation()}>
                                                                    <Tag color={def?.couleur} onClick={(e) => e.stopPropagation()} className="cursor-pointer m-0">
                                                                        {def?.label}
                                                                    </Tag>
                                                                </Popconfirm>
                                                            );
                                                        })}
                                                        {ici.length === 0 && <Tooltip title="Ajouter un créneau"><Plus className="w-4 h-4 text-gray-300" /></Tooltip>}
                                                    </div>
                                                )}
                                            </td>
                                        );
                                    })}
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}
            <Modal open={Boolean(ajout)} title={ajout ? `${ajout.agent.prenom} ${ajout.agent.nom} — ${ajout.date.format('dddd DD/MM')}` : ''}
                okText="Ajouter" cancelText="Annuler" onOk={ajouter} onCancel={() => setAjout(null)}>
                <Select className="w-full" value={choix} onChange={setChoix}
                    options={CRENEAUX.map((c) => ({ value: c.value, label: `${c.label} (${c.heures})` }))} />
            </Modal>
        </RhPageCadre>
    );
}

export default RhPlanningPage;
