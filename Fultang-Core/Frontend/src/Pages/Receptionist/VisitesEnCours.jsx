import { useState, useEffect, useCallback } from 'react';
import { DashBoard } from '../../GlobalComponents/DashBoard';
import { ReceptionistNavBar } from './ReceptionistNavBar';
import { receptionistNavLink } from './receptionistNavLink';
import { ClipboardList, Search, Clock, LogOut, AlertTriangle, RefreshCw, ArrowRightCircle } from 'lucide-react';
import { CreateVisitModal } from './CreateVisitModal.jsx';
import { Alert, Modal } from 'antd';
import dayjs from 'dayjs';
import axiosInstance from "../../Utils/axiosInstance.js";
import { formatApiError } from "../../Utils/formatApiError.js";
import { ROUTES } from "../../constants/apiRoutes";

/**
 * « Visites en cours » de l'accueil.
 *
 * - VIS-4 : une visite ouverte est retrouvable à l'accueil, avec l'étape où se trouve
 *   le patient (caisse, infirmier, médecin, sortie).
 * - RG-WP-005 et figure 3.9 du rapport du parcours patient : l'accueil enregistre la
 *   sortie du patient. Ce qui reste dû (consultation, examen réalisé, médicament
 *   délivré) est toujours annoncé ; le serveur refuse la sortie seulement si
 *   l'établissement l'exige (réglage « sortie.solde_exige »).
 *
 * La prise de rendez-vous reste dans « Rendez-vous ». Reprise de notre correction du 28/11.
 */
const ETAPES = {
    EN_ATTENTE_CAISSE: { label: 'À la caisse', css: 'bg-amber-50 text-amber-800 border-amber-200' },
    PAIEMENT_EXPIRE: { label: 'Paiement expiré — retour caisse', css: 'bg-red-50 text-red-700 border-red-200' },
    EN_ATTENTE_INFIRMIER: { label: "Chez l'infirmier", css: 'bg-sky-50 text-sky-800 border-sky-200' },
    EN_ATTENTE_MEDECIN: { label: 'Chez le médecin', css: 'bg-indigo-50 text-indigo-800 border-indigo-200' },
    EN_ATTENTE_SORTIE: { label: 'Consultation terminée — sortie à enregistrer', css: 'bg-emerald-50 text-emerald-800 border-emerald-200' },
};

export const VisitesEnCours = () => {
    const [visites, setVisites] = useState([]);
    const [isLoading, setIsLoading] = useState(true);
    const [error, setError] = useState(null);
    const [searchQuery, setSearchQuery] = useState('');

    const charger = useCallback(async () => {
        setIsLoading(true);
        setError(null);
        try {
            const response = await axiosInstance.get(ROUTES.medical.visites, { params: { statut: 'EN_COURS' } });
            const data = response.data;
            setVisites(Array.isArray(data) ? data : (data.results || []));
        } catch (err) {
            setError(formatApiError(err, 'Impossible de charger les visites en cours.'));
        } finally {
            setIsLoading(false);
        }
    }, []);

    // Orientations vers un spécialiste prescrites par les médecins, sans visite encore ouverte.
    const [orientations, setOrientations] = useState([]);
    const [orientationChoisie, setOrientationChoisie] = useState(null);
    const chargerOrientations = useCallback(async () => {
        try {
            const r = await axiosInstance.get(ROUTES.medical.orientations, { params: { a_organiser: 1 } });
            setOrientations(Array.isArray(r.data) ? r.data : (r.data.results || []));
        } catch {
            setOrientations([]);
        }
    }, []);

    useEffect(() => { charger(); chargerOrientations(); }, [charger, chargerOrientations]);

    const nomPatient = (v) => {
        const p = v.patient_info || {};
        return `${p.nom || ''} ${p.prenom || ''}`.trim() || 'Patient';
    };

    // CLO-2 : ce qui reste à payer est montré AVANT d'enregistrer la sortie.
    const enregistrerSortie = async (v) => {
        let reste = [];
        try {
            const { data } = await axiosInstance.get(ROUTES.medical.visitesResteDu(v.id));
            reste = data.reste_du || [];
            if (data.sortie_bloquee) {
                Modal.warning({
                    title: 'Sortie impossible pour le moment',
                    content: `${nomPatient(v)} doit encore payer : ${reste.join(', ')}. Envoyez le patient à la caisse.`,
                });
                return;
            }
        } catch (err) {
            Modal.warning({
                title: 'Sortie non enregistrée',
                content: formatApiError(err, "Impossible de vérifier ce qui reste à payer."),
            });
            return;
        }
        Modal.confirm({
            title: reste.length ? 'Il reste des frais à payer' : 'Enregistrer la sortie du patient ?',
            content: reste.length
                ? `${nomPatient(v)} doit encore payer : ${reste.join(', ')}. Orientez le patient vers la caisse avant de clôturer la visite.`
                : `${nomPatient(v)} — rien ne reste à payer. La visite sera clôturée.`,
            okText: reste.length ? 'Enregistrer la sortie quand même' : 'Enregistrer la sortie',
            okButtonProps: { danger: reste.length > 0 },
            cancelText: 'Annuler',
            onOk: async () => {
                try {
                    await axiosInstance.patch(ROUTES.medical.visitesParId(v.id), { statut: 'TERMINE' });
                    charger();
                } catch (err) {
                    Modal.warning({
                        title: 'Sortie impossible pour le moment',
                        content: formatApiError(err, "La sortie n'a pas pu être enregistrée."),
                    });
                }
            },
        });
    };

    const filtrees = visites.filter((v) => {
        const t = searchQuery.toLowerCase();
        return !t || nomPatient(v).toLowerCase().includes(t)
            || (v.patient_info?.matricule || '').toLowerCase().includes(t)
            || (v.motif_visite || '').toLowerCase().includes(t);
    });

    return (
        <DashBoard linkList={receptionistNavLink} requiredRole="RECEPTIONIST">
            <ReceptionistNavBar>
                <div className="p-8 pb-24">
                    <div className="flex justify-between items-center mb-6">
                        <div>
                            <h2 className="text-2xl font-bold text-gray-800 flex items-center">
                                <ClipboardList className="w-7 h-7 mr-2 text-primary-start" />
                                Visites en cours
                            </h2>
                            <p className="text-sm text-gray-500 mt-1">
                                Où en est chaque patient, et enregistrement de sa sortie
                            </p>
                        </div>
                        <button type="button" onClick={charger}
                            className="px-4 py-2.5 bg-white border border-gray-200 rounded-xl text-sm font-bold text-gray-600 flex items-center gap-2 hover:bg-gray-50">
                            <RefreshCw className="w-4 h-4" /> Actualiser
                        </button>
                    </div>

                    {orientations.length > 0 && (
                        <div className="mb-8 bg-white rounded-[2rem] border border-amber-200 p-5">
                            <h3 className="font-black text-gray-800 mb-3 flex items-center gap-2">
                                <ArrowRightCircle className="w-5 h-5 text-amber-600" />
                                Orientations vers un spécialiste à organiser ({orientations.length})
                            </h3>
                            <ul className="divide-y divide-gray-100">
                                {orientations.map((o) => (
                                    <li key={o.id} className="py-3 flex flex-col md:flex-row md:items-center gap-3">
                                        <div className="flex-1">
                                            <p className="font-bold text-gray-900">
                                                {o.patient_info?.nom} {o.patient_info?.prenom}
                                                <span className="ml-2 text-xs text-gray-400">{o.patient_info?.matricule}</span>
                                            </p>
                                            <p className="text-sm text-gray-600">
                                                {o.specialite} — {o.motif}
                                                {o.prescripteur ? ` · prescrit par ${o.prescripteur}` : ''}
                                                {' · '}{dayjs(o.date_heure).format('DD/MM HH:mm')}
                                            </p>
                                        </div>
                                        <button type="button" onClick={() => setOrientationChoisie(o)}
                                            className="px-4 py-2 rounded-xl text-sm font-bold bg-gray-900 text-white hover:bg-gray-700">
                                            Ouvrir la visite chez le spécialiste
                                        </button>
                                    </li>
                                ))}
                            </ul>
                        </div>
                    )}

                    <div className="relative mb-8">
                        <Search className="absolute left-6 top-1/2 -translate-y-1/2 text-gray-400 w-5 h-5" />
                        <input
                            value={searchQuery}
                            onChange={(e) => setSearchQuery(e.target.value)}
                            className="w-full pl-16 pr-6 py-4 bg-white border border-gray-100 rounded-[2rem] shadow-sm outline-none focus:ring-4 focus:ring-primary-start/10 text-gray-700 font-bold placeholder:text-gray-300"
                            placeholder="Rechercher une visite (patient, matricule, motif)"
                        />
                    </div>

                    {isLoading && <p className="py-16 text-center text-gray-400 font-bold">Chargement des visites…</p>}
                    {!isLoading && error && <Alert message={error} type="error" showIcon className="mb-8 rounded-2xl" />}
                    {!isLoading && !error && filtrees.length === 0 && (
                        <div className="py-24 text-center bg-white rounded-[3rem] border border-dashed border-gray-200">
                            <ClipboardList className="w-12 h-12 text-gray-200 mx-auto mb-4" />
                            <h3 className="font-black text-gray-300 uppercase tracking-widest">Aucune visite en cours</h3>
                        </div>
                    )}

                    {!isLoading && !error && filtrees.length > 0 && (
                        <div className="space-y-3">
                            {filtrees.map((v) => {
                                const etape = ETAPES[v.etape_parcours] || { label: v.etape_parcours, css: 'bg-gray-50 text-gray-600 border-gray-200' };
                                return (
                                    <div key={v.id} className="bg-white p-5 rounded-[2rem] border border-gray-100 shadow-sm flex flex-col md:flex-row items-center gap-6">
                                        <div className="flex flex-col items-center justify-center bg-gray-50 w-20 h-20 rounded-[1.2rem] border border-gray-100 shrink-0">
                                            <span className="text-[9px] font-black text-gray-300 uppercase">{dayjs(v.date_heure).format('MMM')}</span>
                                            <span className="text-2xl font-black text-gray-900 leading-none">{dayjs(v.date_heure).format('DD')}</span>
                                            <span className="text-[9px] font-black text-primary-start uppercase mt-0.5">{dayjs(v.date_heure).format('HH:mm')}</span>
                                        </div>
                                        <div className="flex-1">
                                            <div className="flex items-center gap-2 mb-1 flex-wrap">
                                                <h3 className="font-black text-gray-900 text-lg">{nomPatient(v)}</h3>
                                                <span className="text-xs text-gray-400 font-bold">{v.patient_info?.matricule}</span>
                                                {v.ticket_numero && (
                                                    <span className="px-3 py-1 rounded-full text-[11px] font-bold border border-gray-400 text-gray-800">
                                                        Ticket {v.ticket_numero}
                                                    </span>
                                                )}
                                                <span className={`px-3 py-1 rounded-full text-[11px] font-bold border ${etape.css}`}>{etape.label}</span>
                                                {v.mode_urgence && (
                                                    <span className="px-3 py-1 rounded-full text-[11px] font-bold border bg-red-50 text-red-700 border-red-200 flex items-center gap-1">
                                                        <AlertTriangle className="w-3 h-3" /> Urgence
                                                    </span>
                                                )}
                                            </div>
                                            <div className="flex flex-wrap gap-4 text-xs font-bold text-gray-400 uppercase">
                                                <span className="flex items-center gap-1.5"><Clock className="w-3.5 h-3.5 opacity-50" />{v.motif_visite}</span>
                                                {v.service_nom && <span>{v.service_nom}</span>}
                                            </div>
                                        </div>
                                        <button
                                            type="button"
                                            onClick={() => enregistrerSortie(v)}
                                            className={`inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-bold shadow-sm shrink-0 ${v.etape_parcours === 'EN_ATTENTE_SORTIE' ? 'bg-emerald-600 text-white hover:bg-emerald-700' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'}`}
                                        >
                                            <LogOut className="w-4 h-4" />
                                            Enregistrer la sortie
                                        </button>
                                    </div>
                                );
                            })}
                        </div>
                    )}
                </div>
            </ReceptionistNavBar>
            <CreateVisitModal
                isOpen={Boolean(orientationChoisie)}
                onClose={() => { setOrientationChoisie(null); charger(); chargerOrientations(); }}
                patient={orientationChoisie ? { ...orientationChoisie.patient_info } : null}
                orientation={orientationChoisie}
                setSuccessMessage={(m) => Modal.success({ title: 'Visite ouverte', content: <span style={{ whiteSpace: 'pre-line' }}>{m}</span> })}
                setCanOpenSuccessModal={() => {}}
            />
        </DashBoard>
    );
};

export default VisitesEnCours;
