import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import dayjs from 'dayjs';
import { Alert, Button, Empty, Input, Modal, Skeleton, Tag, message } from 'antd';
import {
    ArrowRight, Briefcase, CalendarClock, CalendarDays, Check, FileWarning, UserMinus, Users, Wallet, X,
} from 'lucide-react';
import { CustomDashboard } from '../../GlobalComponents/CustomDashboard.jsx';
import { infrastructureRhNavLink } from './infrastructureNavLink.js';
import { RhNavBar } from './RhNavBar.jsx';
import { AppRoutesPaths } from '../../Router/appRouterPaths.js';
import { deciderConge, formaterFcfa, getTableauRh } from '../../services/rhApi.js';
import { formatApiError } from '../../Utils/formatApiError.js';
import { useAuthentication } from '../../Utils/Provider.jsx';

const conteneur = { hidden: { opacity: 0 }, visible: { opacity: 1, transition: { staggerChildren: 0.08 } } };
const element = { hidden: { opacity: 0, y: 20 }, visible: { opacity: 1, y: 0, transition: { duration: 0.45 } } };
const jour = (d) => dayjs(d).format('DD/MM');
const nomAgent = (a) => (a ? `${a.prenom || ''} ${a.nom || ''}`.trim() : 'Agent inconnu');

/** Accueil du responsable RH : ce qui demande une action aujourd'hui (recette du 29/12, R2). */
export function RhHomePage() {
    const navigate = useNavigate();
    const { userData } = useAuthentication();
    const [tableau, setTableau] = useState(null);
    const [erreur, setErreur] = useState('');
    const [refus, setRefus] = useState(null);
    const [motifRefus, setMotifRefus] = useState('');

    const charger = () => {
        setErreur('');
        getTableauRh().then(setTableau).catch((e) => setErreur(formatApiError(e, "Impossible de charger l'accueil RH.")));
    };
    useEffect(charger, []);

    const decider = async (conge, action, commentaire) => {
        try {
            await deciderConge(conge.id, action, commentaire ? { commentaire } : {});
            message.success(action === 'approuver' ? 'Congé approuvé.' : 'Congé refusé.');
            setRefus(null);
            setMotifRefus('');
            charger();
        } catch (e) {
            message.error(formatApiError(e));
        }
    };

    const actifs = tableau?.par_statut?.Actif || 0;
    const cartes = [
        { titre: 'Agents actifs', valeur: actifs, detail: `${tableau?.effectif_total || 0} au total`, icone: Users,
          couleur: 'from-emerald-500 to-emerald-700', lien: AppRoutesPaths.infrastructureRhPersonnel },
        { titre: 'En congé aujourd\'hui', valeur: tableau?.en_conge_aujourd_hui?.length || 0,
          detail: `${tableau?.nb_demandes_conge || 0} demande(s) à traiter`, icone: CalendarDays,
          couleur: 'from-amber-400 to-amber-600', lien: AppRoutesPaths.infrastructureRhConges },
        { titre: 'Sans contrat en cours', valeur: tableau?.sans_contrat || 0, detail: 'hors de la paie',
          icone: FileWarning, couleur: 'from-rose-500 to-rose-700', lien: AppRoutesPaths.infrastructureRhContrats },
        { titre: `Paie ${tableau?.paie?.periode || ''}`, valeur: formaterFcfa(tableau?.paie?.masse_salariale_nette),
          detail: `${tableau?.paie?.validees || 0} / ${tableau?.paie?.fiches || 0} fiche(s) validée(s)`, icone: Wallet,
          couleur: 'from-indigo-500 to-indigo-700', lien: AppRoutesPaths.infrastructureRhPaie },
    ];
    const accesRapides = [
        { titre: 'Recruter et affecter', desc: 'Nouvel agent, papiers, service', icone: Users, lien: AppRoutesPaths.infrastructureRhPersonnel },
        { titre: 'Planning de la semaine', desc: `${tableau?.creneaux_aujourd_hui ?? 0} créneau(x) aujourd'hui`, icone: CalendarClock, lien: AppRoutesPaths.infrastructureRhPlanning },
        { titre: 'Contrats', desc: 'Saisie, échéances, fin de contrat', icone: Briefcase, lien: AppRoutesPaths.infrastructureRhContrats },
    ];

    return (
        <CustomDashboard linkList={infrastructureRhNavLink} requiredRole="rh">
            <RhNavBar />
            <div className="p-6 bg-gray-50 min-h-screen">
                <motion.div initial={{ opacity: 0, y: -20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6 }}
                    className="mb-8 bg-gradient-to-r from-primary-start to-primary-end rounded-2xl p-8 text-white shadow-lg">
                    <h1 className="text-3xl font-bold">Bonjour {userData?.prenom || ''}</h1>
                    <p className="text-white/80 text-lg mt-1">
                        Ressources humaines : effectifs, contrats, congés, planning et paie de l&apos;établissement.
                    </p>
                </motion.div>

                {erreur && <Alert type="error" showIcon message={erreur} className="mb-6"
                    action={<Button size="small" onClick={charger}>Réessayer</Button>} />}

                <motion.div variants={conteneur} initial="hidden" animate="visible"
                    className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-6 mb-8">
                    {cartes.map((carte) => (
                        <motion.div key={carte.titre} variants={element} whileHover={{ scale: 1.03, y: -4 }}
                            onClick={() => navigate(carte.lien)}
                            className="bg-white rounded-xl shadow-md p-6 cursor-pointer border border-gray-100 hover:shadow-xl transition-shadow">
                            <div className="flex items-center justify-between">
                                <div>
                                    <p className="text-sm text-gray-500 font-medium">{carte.titre}</p>
                                    <p className="text-3xl font-bold text-gray-800 mt-2">
                                        {tableau ? carte.valeur : <span className="inline-block w-12 h-8 bg-gray-200 rounded animate-pulse" />}
                                    </p>
                                    <p className="text-xs text-gray-400 mt-1">{tableau ? carte.detail : ''}</p>
                                </div>
                                <div className={`p-4 rounded-2xl bg-gradient-to-br ${carte.couleur} shadow-lg`}>
                                    <carte.icone className="w-7 h-7 text-white" />
                                </div>
                            </div>
                        </motion.div>
                    ))}
                </motion.div>

                <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
                    <motion.div variants={element} initial="hidden" animate="visible"
                        className="xl:col-span-2 bg-white rounded-xl shadow-md p-6 border border-gray-100">
                        <div className="flex items-center justify-between mb-4">
                            <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2">
                                <CalendarDays className="w-5 h-5 text-primary-end" /> Demandes de congé à traiter
                            </h2>
                            <Button type="link" onClick={() => navigate(AppRoutesPaths.infrastructureRhConges)}>Tout voir</Button>
                        </div>
                        {!tableau ? <Skeleton active /> : tableau.demandes_conge.length === 0 ? (
                            <Empty description="Aucune demande en attente" image={Empty.PRESENTED_IMAGE_SIMPLE} />
                        ) : (
                            <ul className="divide-y divide-gray-100">
                                {tableau.demandes_conge.map((c) => (
                                    <li key={c.id} className="py-3 flex items-center gap-3">
                                        <div className="flex-1">
                                            <p className="font-medium text-gray-800">{nomAgent(c.agent)}
                                                <span className="text-gray-400 font-normal"> · {c.agent?.service_nom || 'sans service'}</span></p>
                                            <p className="text-sm text-gray-500">
                                                {c.type_conge_libelle} du {jour(c.date_debut)} au {jour(c.date_fin)} ({c.nb_jours} j)
                                                {c.motif ? ` — ${c.motif}` : ''}
                                            </p>
                                        </div>
                                        <Button size="small" type="primary" icon={<Check className="w-4 h-4" />}
                                            onClick={() => decider(c, 'approuver')}>Approuver</Button>
                                        <Button size="small" danger icon={<X className="w-4 h-4" />}
                                            onClick={() => setRefus(c)}>Refuser</Button>
                                    </li>
                                ))}
                            </ul>
                        )}
                    </motion.div>

                    <motion.div variants={element} initial="hidden" animate="visible"
                        className="bg-white rounded-xl shadow-md p-6 border border-gray-100">
                        <h2 className="text-lg font-semibold text-gray-800 mb-4">Accès rapides</h2>
                        <div className="space-y-3">
                            {accesRapides.map((acces) => (
                                <motion.div key={acces.titre} whileHover={{ x: 6 }} onClick={() => navigate(acces.lien)}
                                    className="flex items-center gap-4 p-4 rounded-xl border border-gray-100 hover:border-primary-end/30 hover:shadow-md cursor-pointer transition-all group">
                                    <div className="p-3 rounded-xl bg-gradient-to-br from-primary-start to-primary-end shadow-md">
                                        <acces.icone className="w-5 h-5 text-white" />
                                    </div>
                                    <div className="flex-1">
                                        <h3 className="font-semibold text-gray-800 group-hover:text-primary-end transition-colors">{acces.titre}</h3>
                                        <p className="text-sm text-gray-500">{acces.desc}</p>
                                    </div>
                                    <ArrowRight className="w-5 h-5 text-gray-300 group-hover:text-primary-end transition-colors" />
                                </motion.div>
                            ))}
                        </div>
                    </motion.div>

                    <motion.div variants={element} initial="hidden" animate="visible"
                        className="bg-white rounded-xl shadow-md p-6 border border-gray-100">
                        <h2 className="text-lg font-semibold text-gray-800 mb-4 flex items-center gap-2">
                            <FileWarning className="w-5 h-5 text-rose-500" /> Contrats à échéance (30 jours)
                        </h2>
                        {!tableau ? <Skeleton active /> : tableau.contrats_echeance.length === 0 ? (
                            <Empty description="Aucun contrat n'arrive à échéance" image={Empty.PRESENTED_IMAGE_SIMPLE} />
                        ) : tableau.contrats_echeance.map((c) => (
                            <div key={c.id} className="flex justify-between py-2 border-b border-gray-100 text-sm">
                                <span>{nomAgent(c.agent)} <Tag>{c.type_contrat}</Tag></span>
                                <span className="text-rose-600 font-medium">{dayjs(c.date_fin).format('DD/MM/YYYY')}</span>
                            </div>
                        ))}
                    </motion.div>

                    <motion.div variants={element} initial="hidden" animate="visible"
                        className="xl:col-span-2 bg-white rounded-xl shadow-md p-6 border border-gray-100">
                        <h2 className="text-lg font-semibold text-gray-800 mb-4 flex items-center gap-2">
                            <UserMinus className="w-5 h-5 text-amber-500" /> Absents aujourd&apos;hui
                        </h2>
                        {!tableau ? <Skeleton active /> : tableau.en_conge_aujourd_hui.length === 0 ? (
                            <Empty description="Personne n'est en congé aujourd'hui" image={Empty.PRESENTED_IMAGE_SIMPLE} />
                        ) : (
                            <div className="flex flex-wrap gap-2">
                                {tableau.en_conge_aujourd_hui.map((c) => (
                                    <Tag key={c.id} color="gold" className="py-1 px-2">
                                        {nomAgent(c.agent)} · {c.type_conge_libelle} jusqu&apos;au {jour(c.date_fin)}
                                    </Tag>
                                ))}
                            </div>
                        )}
                    </motion.div>
                </div>

                <Modal open={Boolean(refus)} title="Refuser la demande de congé" okText="Refuser" cancelText="Annuler"
                    okButtonProps={{ danger: true, disabled: !motifRefus.trim() }}
                    onOk={() => decider(refus, 'refuser', motifRefus.trim())}
                    onCancel={() => { setRefus(null); setMotifRefus(''); }}>
                    <p className="mb-2 text-sm text-gray-600">{nomAgent(refus?.agent)} saura pourquoi.</p>
                    <Input.TextArea rows={3} value={motifRefus} onChange={(e) => setMotifRefus(e.target.value)}
                        placeholder="Motif du refus (obligatoire)" />
                </Modal>
            </div>
        </CustomDashboard>
    );
}

export default RhHomePage;
