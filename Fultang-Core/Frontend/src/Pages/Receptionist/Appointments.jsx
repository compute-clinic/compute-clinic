import { useState, useEffect } from 'react';
import { DashBoard } from '../../GlobalComponents/DashBoard';
import { ReceptionistNavBar } from './ReceptionistNavBar';
import { receptionistNavLink } from './receptionistNavLink';
import { Calendar, Search, Clock, User, LayoutGrid, List as ListIcon, UserCheck, Plus, Edit2, Trash2 } from 'lucide-react';
import { Alert, Modal } from 'antd';
import { ScheduleAppointmentModal } from './ScheduleAppointmentModal.jsx';
import axiosInstance from "../../Utils/axiosInstance.js";
import dayjs from 'dayjs';
import { ConvertRdvToVisitModal } from './ConvertRdvToVisitModal.jsx';
import { SuccessModal } from '../Modals/SuccessModal.jsx';

import { ROUTES, urlPasserelle } from '../../constants/apiRoutes';
export const Appointments = () => {
    const [appointments, setAppointments] = useState([]);
    const [isLoading, setIsLoading] = useState(true);
    const [error, setError] = useState(null);
    const [viewMode, setViewMode] = useState('list');
    const [searchQuery, setSearchQuery] = useState("");
    const [selectedRdv, setSelectedRdv] = useState(null);
    const [isConvertModalOpen, setIsConvertModalOpen] = useState(false);
    const [canOpenSuccessModal, setCanOpenSuccessModal] = useState(false);
    const [successMessage, setSuccessMessage] = useState('');
    // § 4.4.3 du rapport de Serena : le rendez-vous se prend à l'accueil (RDV-1).
    const [isScheduleOpen, setIsScheduleOpen] = useState(false);
    const [rdvAModifier, setRdvAModifier] = useState(null);

    const fetchAppointments = async () => {
        setIsLoading(true);
        setError(null);
        const patientNameCache = {};
        const doctorNameCache = {};

        try {
            const response = await axiosInstance.get(ROUTES.medical.patientRendezVous);
            const data = response.data;
            const rawList = Array.isArray(data) ? data : (data.results || []);
            // Tous les rendez-vous programmés, quel que soit leur auteur (accueil, médecin,
            // infirmier) : avant, ceux de l'accueil n'apparaissaient pas ici (RDV-1).
            const list = rawList
                .filter((apt) => apt.statut === 'PROGRAMME')
                .sort((a, b) => new Date(a.date_heure) - new Date(b.date_heure));

            const enriched = await Promise.all(list.map(async (apt) => {
                let patientLabel = "";
                if (apt.patient_details?.nom) {
                    patientLabel = `${apt.patient_details.nom} ${apt.patient_details.prenom || ''}`.trim();
                } else if (apt.patient_nom) {
                    patientLabel = apt.patient_nom;
                } else if (apt.patient) {
                    const key = String(apt.patient);
                    if (!patientNameCache[key]) {
                        try {
                            const r = await axiosInstance.get(ROUTES.medical.patientsParId(key));
                            patientNameCache[key] = `${r.data.nom} ${r.data.prenom || ''}`.trim();
                        } catch { patientNameCache[key] = `Patient #${key}`; }
                    }
                    patientLabel = patientNameCache[key];
                }

                let medecinLabel = "";
                const rawMedecin = apt.personnel_concerne;
                if (apt.medecin_details?.nom) {
                    medecinLabel = `${apt.medecin_details.nom} ${apt.medecin_details.prenom || ''}`.trim();
                } else if (rawMedecin) {
                    const isUUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(String(rawMedecin));
                    if (isUUID) {
                        const key = String(rawMedecin);
                        if (!doctorNameCache[key]) {
                            try {
                                const r = await axiosInstance.get(urlPasserelle('personnel', ROUTES.personnel.medecinsParId(key)));
                                doctorNameCache[key] = `${r.data.nom} ${r.data.prenom || ''}`.trim();
                            } catch { doctorNameCache[key] = `Dr. #${key.slice(0, 8)}`; }
                        }
                        medecinLabel = doctorNameCache[key];
                    } else {
                        medecinLabel = rawMedecin;
                    }
                } else {
                    medecinLabel = "N/A";
                }
                return { ...apt, _patientLabel: patientLabel, _medecinLabel: medecinLabel };
            }));

            setAppointments(enriched);
        } catch (err) {
            console.error("Erreur chargement rendez-vous:", err);
            setError("Impossible de charger le planning. Vérifiez que le serveur est démarré.");
        } finally {
            setIsLoading(false);
        }
    };

    useEffect(() => { fetchAppointments(); }, []);

    const getPatientNom = (apt) => apt._patientLabel || `Patient #${apt.patient}`;
    const getMedecinNom = (apt) => apt._medecinLabel || apt.personnel_concerne || "N/A";
    const getMotif = (apt) => apt.raison || apt.motif || "Consultation";

    const annuler = (apt) => {
        Modal.confirm({
            title: 'Annuler ce rendez-vous ?',
            content: `${getPatientNom(apt)} — ${dayjs(apt.date_heure).format('DD/MM/YYYY HH:mm')}`,
            okText: 'Oui, annuler',
            okType: 'danger',
            cancelText: 'Non',
            onOk: async () => {
                await axiosInstance.patch(ROUTES.medical.patientRendezVousParId(apt.id), { statut: 'ANNULE' });
                fetchAppointments();
            },
        });
    };

    const estAujourdhui = (apt) => dayjs(apt.date_heure).isSame(dayjs(), 'day');

    const actionsRdv = (apt, grand = false) => (
        <div className="flex items-center gap-2 shrink-0">
            <button type="button" title="Modifier / reporter"
                onClick={() => { setRdvAModifier(apt); setIsScheduleOpen(true); }}
                className="p-2.5 bg-gray-50 text-gray-500 hover:bg-primary-start hover:text-white rounded-xl">
                <Edit2 className="w-4 h-4" />
            </button>
            <button type="button" title="Annuler le rendez-vous" onClick={() => annuler(apt)}
                className="p-2.5 bg-gray-50 text-red-500 hover:bg-red-500 hover:text-white rounded-xl">
                <Trash2 className="w-4 h-4" />
            </button>
            {/* RG-WP-011 : le jour de l'arrivée, le rendez-vous devient une visite. */}
            {estAujourdhui(apt) && (
                <button
                    type="button"
                    onClick={() => { setSelectedRdv(apt); setIsConvertModalOpen(true); }}
                    className={`inline-flex items-center gap-2 ${grand ? 'px-5 py-2.5 text-sm' : 'px-4 py-2 text-xs'} bg-emerald-600 text-white rounded-xl font-bold hover:bg-emerald-700 shadow-sm`}
                >
                    <UserCheck className="w-4 h-4" />
                    Accueillir
                </button>
            )}
        </div>
    );

    const filteredAppointments = appointments.filter(apt =>
        getPatientNom(apt).toLowerCase().includes(searchQuery.toLowerCase()) ||
        getMedecinNom(apt).toLowerCase().includes(searchQuery.toLowerCase()) ||
        getMotif(apt).toLowerCase().includes(searchQuery.toLowerCase())
    );

    return (
        <DashBoard linkList={receptionistNavLink} requiredRole="RECEPTIONIST">
            <ReceptionistNavBar>
                <div className="p-8 pb-24">
                    <div className="flex justify-between items-center mb-6">
                        <div>
                            <h2 className="text-2xl font-bold text-gray-800 flex items-center">
                                <Calendar className="w-7 h-7 mr-2 text-primary-start" />
                                Rendez-vous
                            </h2>
                            <p className="text-sm text-gray-500 mt-1">
                                Prenez les rendez-vous ; le jour venu, « Accueillir » ouvre la visite et envoie le patient à la caisse
                            </p>
                        </div>
                        <div className="flex gap-3 items-center">
                        <button
                            type="button"
                            onClick={() => { setRdvAModifier(null); setIsScheduleOpen(true); }}
                            className="bg-gradient-to-r from-primary-start to-primary-end text-white px-6 py-3 rounded-2xl font-black shadow-lg uppercase text-xs tracking-widest flex items-center gap-2"
                        >
                            <Plus className="w-5 h-5" /> Nouveau rendez-vous
                        </button>
                        <div className="bg-white p-1 rounded-2xl shadow-sm border border-gray-100 flex gap-1">
                            <button type="button" onClick={() => setViewMode('table')} className={`p-2.5 rounded-xl transition-all ${viewMode === 'table' ? 'bg-primary-start text-white shadow-lg' : 'text-gray-400 hover:bg-gray-50'}`} title="Vue Tableau">
                                <LayoutGrid className="w-5 h-5" />
                            </button>
                            <button type="button" onClick={() => setViewMode('list')} className={`p-2.5 rounded-xl transition-all ${viewMode === 'list' ? 'bg-primary-start text-white shadow-lg' : 'text-gray-400 hover:bg-gray-50'}`} title="Vue Liste">
                                <ListIcon className="w-5 h-5" />
                            </button>
                        </div>
                        </div>
                    </div>

                    <div className="relative mb-8">
                        <Search className="absolute left-6 top-1/2 -translate-y-1/2 text-gray-400 w-5 h-5" />
                        <input
                            value={searchQuery}
                            onChange={(e) => setSearchQuery(e.target.value)}
                            className="w-full pl-16 pr-6 py-4 bg-white border border-gray-100 rounded-[2rem] shadow-sm outline-none focus:ring-4 focus:ring-primary-start/10 transition-all text-gray-700 font-bold placeholder:text-gray-300"
                            placeholder="Rechercher un rendez-vous (patient, médecin...)"
                        />
                    </div>

                    {isLoading && (
                        <div className="py-24 text-center">
                            <div className="w-12 h-12 border-4 border-primary-start border-t-transparent rounded-full animate-spin mx-auto mb-4"></div>
                            <p className="font-black text-gray-300 uppercase tracking-widest text-xs">Chargement du planning...</p>
                        </div>
                    )}

                    {!isLoading && error && <Alert message={error} type="error" showIcon className="mb-8 rounded-2xl p-4 shadow-sm" />}

                    {!isLoading && !error && filteredAppointments.length === 0 && (
                        <div className="py-24 text-center bg-white rounded-[3rem] border border-dashed border-gray-200">
                            <Calendar className="w-12 h-12 text-gray-100 mx-auto mb-4" />
                            <h3 className="font-black text-gray-200 uppercase tracking-widest">Aucun rendez-vous trouvé</h3>
                        </div>
                    )}

                    {!isLoading && !error && filteredAppointments.length > 0 && (
                        <div className="space-y-4">
                            {viewMode === 'table' ? (
                                <div className="bg-white rounded-[2.5rem] shadow-sm overflow-hidden border border-gray-50">
                                    <table className="w-full text-left">
                                        <thead className="bg-gray-50/50 text-[10px] font-black uppercase text-gray-400 tracking-[0.2em] border-b border-gray-50">
                                            <tr>
                                                <th className="px-8 py-5">Date & Heure</th>
                                                <th className="px-8 py-5">Patient</th>
                                                <th className="px-8 py-5">Médecin & Motif</th>
                                                <th className="px-8 py-5 text-right">Action</th>
                                            </tr>
                                        </thead>
                                        <tbody className="divide-y divide-gray-50">
                                            {filteredAppointments.map(apt => (
                                                <tr key={apt.id} className="hover:bg-gray-50/50 transition-all">
                                                    <td className="px-8 py-5">
                                                        <div className="flex items-center gap-3">
                                                            <div className="w-10 h-10 rounded-xl bg-primary-start/5 flex flex-col items-center justify-center border border-primary-start/10">
                                                                <span className="text-[8px] font-black text-primary-start uppercase">{dayjs(apt.date_heure).format('MMM')}</span>
                                                                <span className="text-sm font-black text-gray-900">{dayjs(apt.date_heure).format('DD')}</span>
                                                            </div>
                                                            <span className="text-sm font-black text-primary-end">{dayjs(apt.date_heure).format('HH:mm')}</span>
                                                        </div>
                                                    </td>
                                                    <td className="px-8 py-5 font-black text-gray-900">{getPatientNom(apt)}</td>
                                                    <td className="px-8 py-5">
                                                        <div className="flex items-center gap-2 text-sm font-bold text-gray-700">
                                                            <User className="w-3.5 h-3.5 text-primary-start" /> {getMedecinNom(apt)}
                                                        </div>
                                                        <div className="flex items-center gap-2 text-xs text-gray-400 mt-1">
                                                            <Clock className="w-3.5 h-3.5" /> {getMotif(apt)}
                                                        </div>
                                                    </td>
                                                    <td className="px-8 py-5 text-right">
                                                        <div className="flex justify-end">{actionsRdv(apt)}</div>
                                                    </td>
                                                </tr>
                                            ))}
                                        </tbody>
                                    </table>
                                </div>
                            ) : (
                                <div className="space-y-3">
                                    {filteredAppointments.map(apt => (
                                        <div key={apt.id} className="bg-white p-5 rounded-[2rem] border border-gray-100 shadow-sm flex flex-col md:flex-row items-center gap-6">
                                            <div className="flex flex-col items-center justify-center bg-gray-50 w-20 h-20 rounded-[1.2rem] border border-gray-100 shrink-0">
                                                <span className="text-[9px] font-black text-gray-300 uppercase">{dayjs(apt.date_heure).format('MMM')}</span>
                                                <span className="text-2xl font-black text-gray-900 leading-none">{dayjs(apt.date_heure).format('DD')}</span>
                                                <span className="text-[9px] font-black text-primary-start uppercase mt-0.5">{dayjs(apt.date_heure).format('HH:mm')}</span>
                                            </div>
                                            <div className="flex-1">
                                                <h3 className="font-black text-gray-900 text-lg mb-1">{getPatientNom(apt)}</h3>
                                                <div className="flex flex-wrap gap-4 text-xs font-bold text-gray-400 uppercase">
                                                    <span className="flex items-center gap-1.5 text-primary-start"><User className="w-3.5 h-3.5 opacity-50" />{getMedecinNom(apt)}</span>
                                                    <span className="flex items-center gap-1.5"><Clock className="w-3.5 h-3.5 opacity-50" />{getMotif(apt)}</span>
                                                </div>
                                            </div>
                                            {actionsRdv(apt, true)}
                                        </div>
                                    ))}
                                </div>
                            )}
                        </div>
                    )}
                </div>

                <ConvertRdvToVisitModal
                    isOpen={isConvertModalOpen}
                    onClose={() => { setIsConvertModalOpen(false); setSelectedRdv(null); }}
                    rdv={selectedRdv}
                    patientLabel={selectedRdv ? getPatientNom(selectedRdv) : ''}
                    setSuccessMessage={setSuccessMessage}
                    setCanOpenSuccessModal={setCanOpenSuccessModal}
                    onConverted={fetchAppointments}
                />
                <ScheduleAppointmentModal
                    isOpen={isScheduleOpen}
                    onClose={() => { setIsScheduleOpen(false); setRdvAModifier(null); }}
                    appointmentToEdit={rdvAModifier}
                    onAppointmentScheduled={fetchAppointments}
                />
                <SuccessModal
                    isOpen={canOpenSuccessModal}
                    canOpenSuccessModal={setCanOpenSuccessModal}
                    message={successMessage}
                />
            </ReceptionistNavBar>
        </DashBoard>
    );
};

export default Appointments;
