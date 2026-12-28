import React, { useState, useEffect, useCallback } from 'react';
import { allergiesEnConflit } from "../../Utils/allergies.js";
import { listeAntecedents } from "../../Utils/antecedents.js";
import { useSearchParams, useNavigate } from 'react-router-dom';
import { CustomDashboard } from "../../GlobalComponents/CustomDashboard.jsx";
import { doctorNavLink } from "./lib/doctorNavLink.js";
import { DoctorNavBar } from "./DoctorComponents/DoctorNavBar.jsx";
import { Loading } from "../../GlobalComponents/Loading.jsx";
import { doctorApi } from "../../services/doctorApi.js";
import { 
    Stethoscope, User, Activity, FileText, Pill, FlaskConical, 
    Save, Plus, AlertCircle, Heart, Thermometer, Droplets, CheckCircle,
    HeartPulse, Weight, Ruler, Download
} from 'lucide-react';
import { downloadPatientDossierPdf } from '../../Utils/exportPatientDossierPdf.js';
import { AppRoutesPaths } from "../../Router/appRouterPaths.js";
import axiosInstance from "../../Utils/axiosInstance.js";
import { getVisiteById } from "../../services/visiteApi.js";
import { getExamPrestations } from "../../services/prestationsApi.js";
import { getAllServices } from "../../services/servicesApi.js";
import { getServiceId } from "../../constants/personnelPostes.js";

import { ROUTES, urlPasserelle } from '../../constants/apiRoutes';
import { Modal, message } from 'antd';
import { notifier } from "../../Utils/notifier.js";

const STATUTS_HOSPITALISATION = {
    EN_ATTENTE_LIT: 'En attente du lit',
    EN_COURS: 'Hospitalisé',
    EN_SORTIE: 'En cours de sortie',
    TERMINE: 'Terminée',
    REFUSEE: "Pas d'hospitalisation",
};
export const ConsultationPage = () => {
    const [searchParams] = useSearchParams();
    const patientId = searchParams.get('patient');
    const visiteId = searchParams.get('visite');
    const navigate = useNavigate();

    const [activeTab, setActiveTab] = useState('dossier');
    const [isLoading, setIsLoading] = useState(true);
    const [isSaving, setIsSaving] = useState(false);
    const [isExportingDossier, setIsExportingDossier] = useState(false);
    
    const [patientData, setPatientData] = useState(null);
    const [donneesCliniques, setDonneesCliniques] = useState(null);
    const [consultationId, setConsultationId] = useState(null);

    // States for forms
    const [symptomes, setSymptomes] = useState([]);
    const [newSymptome, setNewSymptome] = useState({ nom: '', description: '', date_apparition: '' });

    const [diagnostics, setDiagnostics] = useState([]);
    const [newDiagnostic, setNewDiagnostic] = useState({ libelle: '', description: '', type_diagnostic: 'ETIOLOGIQUE' });
    const [orientations, setOrientations] = useState([]);
    const [newOrientation, setNewOrientation] = useState({ specialite: '', motif: '' });
    const [examenPhysique, setExamenPhysique] = useState('');
    const [examenPhysiqueEnregistre, setExamenPhysiqueEnregistre] = useState('');

    const [prescriptions, setPrescriptions] = useState([]);
    const [newPrescription, setNewPrescription] = useState({ medicament: '', posologie: '', duree: '' });

    const [examens, setExamens] = useState([]);
    const [newExamen, setNewExamen] = useState({ nom_examen: '', motif: '', categorie: 'BIOLOGIE', prestation_id: '' });
    const [examPrestations, setExamPrestations] = useState([]);

    const [hospitalisation, setHospitalisation] = useState({ service: '', service_id: '', motif: '', urgence: false });
    const [servicesHosp, setServicesHosp] = useState([]);
    const [demandesHosp, setDemandesHosp] = useState([]);

    useEffect(() => {
        getExamPrestations().then(setExamPrestations).catch(() => setExamPrestations([]));
        // On n'hospitalise que dans un service qui a des lits (salles de l'infrastructure) ;
        // salles illisibles : tous les services restent proposés.
        Promise.all([
            getAllServices(),
            axiosInstance.get(urlPasserelle('infrastructure', ROUTES.infrastructure.salles)).then((r) => r.data).catch(() => null),
        ]).then(([res, salles]) => {
            const list = res?.results || res?.data || res || [];
            const tous = Array.isArray(list) ? list : [];
            const listeSalles = Array.isArray(salles) ? salles : (salles?.results || null);
            if (!listeSalles) { setServicesHosp(tous); return; }
            const avecLits = new Set(listeSalles.filter((x) => (x.nb_places_total ?? x.nb_lits ?? x.capacite ?? 0) > 0)
                .map((x) => String(x.service_id ?? x.service)));
            const filtres = tous.filter((s) => avecLits.has(String(getServiceId(s))));
            setServicesHosp(filtres.length ? filtres : tous);
        }).catch(() => setServicesHosp([]));
    }, []);

    useEffect(() => {
        if (!patientId || !visiteId) {
            navigate(AppRoutesPaths.doctorPage);
            return;
        }
        initConsultation();
    }, [patientId, visiteId]);

    useEffect(() => {
        if (activeTab !== 'examens' || !consultationId || !visiteId) return;
        doctorApi.getConsultationByVisite(visiteId).then((c) => {
            if (c?.examens) setExamens(c.examens);
        }).catch(() => {});
    }, [activeTab, consultationId, visiteId]);

    const initConsultation = useCallback(async () => {
        try {
            setIsLoading(true);

            const visite = await getVisiteById(visiteId);
            if (visite.acces_soins_autorise === false) {
                const msg = visite.paiement_valide
                    ? "Le délai de validité du paiement est expiré — le patient doit repasser à la caisse."
                    : "Ce patient a été envoyé à la caisse : le dossier n'est visible qu'après règlement.";
                notifier.avertir(msg);
                navigate(AppRoutesPaths.doctorPage);
                return;
            }
            
            // Reset COMPLET — empêche les données de la consultation précédente de rester
            setSymptomes([]);
            setDiagnostics([]);
            setPrescriptions([]);
            setExamens([]);
            setPatientData(null);
            setDonneesCliniques(null);
            setConsultationId(null);
            setHospitalisation({ service: '', service_id: '', motif: '', urgence: false });
            setNewSymptome({ nom: '', description: '', date_apparition: '' });
            setNewDiagnostic({ libelle: '', description: '', type_diagnostic: 'ETIOLOGIQUE' });
            setNewPrescription({ medicament: '', posologie: '', duree: '' });
            setOrientations([]);
            setNewOrientation({ specialite: '', motif: '' });
            setNewExamen({ nom_examen: '', motif: '', categorie: 'BIOLOGIE', prestation_id: '' });
            setActiveTab('dossier');
            
            // 1. Fetch Patient Dossier
            const dossier = await doctorApi.getPatientDossier(patientId);
            setPatientData(dossier);
            setDonneesCliniques(dossier.donnees_cliniques || null);

            let waitingPatients = [];
            try {
                waitingPatients = await doctorApi.getWaitingPatients();
            } catch {
                waitingPatients = [];
            }
            const currentVisite = waitingPatients.find(v => v.id === visiteId);
            if (!dossier.donnees_cliniques && currentVisite?.donnees_cliniques) {
                setDonneesCliniques(currentVisite.donnees_cliniques);
            }

            // 2. Chercher une consultation existante pour cette visite (filtre backend + comparaison UUID)
            const consultationForThisVisite = await doctorApi.getConsultationByVisite(visiteId);

            if (consultationForThisVisite) {
                setConsultationId(consultationForThisVisite.id);
                // Ne charger que si des données existent réellement pour cette visite
                if (consultationForThisVisite.symptomes?.length > 0) setSymptomes(consultationForThisVisite.symptomes);
                if (consultationForThisVisite.diagnostics?.length > 0) setDiagnostics(consultationForThisVisite.diagnostics);
                if (consultationForThisVisite.prescriptions?.length > 0) setPrescriptions(consultationForThisVisite.prescriptions);
                if (consultationForThisVisite.examens?.length > 0) setExamens(consultationForThisVisite.examens);
                if (consultationForThisVisite.orientations?.length > 0) setOrientations(consultationForThisVisite.orientations);
                const savedExamen = consultationForThisVisite.examen_physique || '';
                setExamenPhysiqueEnregistre(savedExamen);
                setExamenPhysique('');
            } else {
                // Aucune consultation pour cette visite → on en crée une nouvelle, vierge
                const newConsult = await doctorApi.createConsultation(visiteId, {
                    motif: currentVisite?.motif_visite || "Consultation générale",
                    patient: patientId
                });
                setConsultationId(newConsult.id);
            }

            try {
                const hosps = await doctorApi.getHospitalisations({ visite: visiteId });
                setDemandesHosp(Array.isArray(hosps) ? hosps : []);
            } catch {
                setDemandesHosp([]);
            }

        } catch (error) {
            console.error("Failed to init consultation", error);
        } finally {
            setIsLoading(false);
        }
    }, [patientId, visiteId]);

    const handleDownloadDossier = async () => {
        if (!patientId || !patientData) return;
        try {
            setIsExportingDossier(true);
            const patientVisites = await doctorApi.getPatientVisites(patientId);
            downloadPatientDossierPdf(patientData, patientVisites);
        } catch {
            notifier.erreur('Impossible de générer le dossier PDF.');
        } finally {
            setIsExportingDossier(false);
        }
    };

    const handleAddSymptome = async (e) => {
        e.preventDefault();
        if(!newSymptome.nom) return;
        try {
            setIsSaving(true);
            const added = await doctorApi.addSymptome(consultationId, newSymptome);
            setSymptomes([...symptomes, added]);
            setNewSymptome({ nom: '', description: '', date_apparition: '' });
        } catch (error) {
            notifier.erreur("Erreur lors de l'ajout du symptôme", error);
        } finally {
            setIsSaving(false);
        }
    };

    const handleSaveExamenPhysique = async (e) => {
        e.preventDefault();
        if (!consultationId) return;
        if (!examenPhysique.trim()) return;
        try {
            setIsSaving(true);
            const updated = await doctorApi.updateConsultation(consultationId, {
                examen_physique: examenPhysique.trim(),
            });
            setExamenPhysiqueEnregistre(updated.examen_physique || examenPhysique.trim());
            setExamenPhysique('');
        } catch (error) {
            notifier.erreur('Erreur lors de l\'enregistrement de l\'examen physique.', error);
        } finally {
            setIsSaving(false);
        }
    };

    const handleAddDiagnostic = async (e) => {
        e.preventDefault();
        if(!newDiagnostic.libelle) return;
        if (!examenPhysiqueEnregistre.trim()) {
            message.warning("Enregistrez d'abord l'examen physique (onglet « Examen physique ») : le diagnostic s'appuie sur lui.");
            setActiveTab('examen_physique');
            return;
        }
        try {
            setIsSaving(true);
            const added = await doctorApi.addDiagnostic(consultationId, newDiagnostic);
            setDiagnostics([...diagnostics, added]);
            setNewDiagnostic({ libelle: '', description: '', type_diagnostic: 'ETIOLOGIQUE' });
        } catch (error) {
            notifier.erreur("Erreur lors de l'ajout du diagnostic", error);
        } finally {
            setIsSaving(false);
        }
    };

    const handleAddPrescription = async (e) => {
        e.preventDefault();
        if(!newPrescription.medicament) return;
        try {
            setIsSaving(true);
            
            // Le backend attend : nom, quantite, type_medicament, posologie
            const payload = {
                nom: newPrescription.medicament,
                quantite: newPrescription.duree || "Quantité non précisée",
                type_medicament: "Générique", // Valeur par défaut
                posologie: newPrescription.posologie
            };
            
            // CON-3 : le serveur contrôle l'allergie ; null = le médecin a renoncé après l'alerte.
            const added = await doctorApi.addPrescription(consultationId, payload);
            if (!added) return;
            setPrescriptions([...prescriptions, added]); 
            setNewPrescription({ medicament: '', posologie: '', duree: '' });
        } catch (error) {
            notifier.erreur("Erreur lors de la prescription", error);
        } finally {
            setIsSaving(false);
        }
    };

    const handleAddExamen = async (e) => {
        e.preventDefault();
        if (!newExamen.nom_examen?.trim()) {
            notifier.avertir("Le nom de l'examen est obligatoire.");
            return;
        }
        try {
            setIsSaving(true);
            
            // Le backend attend "nom" et non "nom_examen"
            const payload = {
                nom: newExamen.nom_examen.trim(),
                motif: newExamen.motif?.trim() || '',
                categorie: newExamen.categorie,
            };
            
            const added = await doctorApi.prescribeExam(consultationId, payload);
            setExamens([...examens, added]);
            setNewExamen({ nom_examen: '', motif: '', categorie: 'BIOLOGIE', prestation_id: '' });
        } catch (error) {
            notifier.erreur("Erreur lors de la prescription d'examen", error);
        } finally {
            setIsSaving(false);
        }
    };

    const handleAddOrientation = async (e) => {
        e.preventDefault();
        if (!newOrientation.specialite?.trim() || !newOrientation.motif?.trim()) return;
        try {
            setIsSaving(true);
            const added = await doctorApi.addOrientation(consultationId, {
                specialite: newOrientation.specialite.trim(),
                motif: newOrientation.motif.trim(),
            });
            setOrientations([...orientations, added]);
            setNewOrientation({ specialite: '', motif: '' });
        } catch (error) {
            notifier.erreur("Erreur lors de l'orientation spécialiste.", error);
        } finally {
            setIsSaving(false);
        }
    };

    const handleHospitaliser = async (e) => {
        e.preventDefault();
        if(!hospitalisation.service || !hospitalisation.motif) return;
        try {
            setIsSaving(true);
            await doctorApi.createHospitalisation(visiteId, {
                service: hospitalisation.service,
                service_id: hospitalisation.service_id || undefined,
                motif: hospitalisation.motif,
                urgence: hospitalisation.urgence,
            });
            notifier.succes("Demande envoyée à l'infirmier du service. Il confirmera si le patient est effectivement hospitalisé.");
            setHospitalisation({ service: '', service_id: '', motif: '', urgence: false });
            const hosps = await doctorApi.getHospitalisations({ visite: visiteId });
            setDemandesHosp(Array.isArray(hosps) ? hosps : []);
        } catch (error) {
            notifier.erreur("Erreur lors de la demande d'hospitalisation.", error);
        } finally {
            setIsSaving(false);
        }
    };

    const handleTerminerConsultation = async () => {
        // Une consultation se conclut par un diagnostic : on le rappelle avant de terminer sans.
        const texte = "Terminer la consultation ? Le patient passera ensuite à la caisse pour les examens et médicaments prescrits ; sa sortie sera enregistrée à l'accueil.";
        const confirme = await new Promise((resolve) => Modal.confirm({
            title: diagnostics.length === 0 ? 'Aucun diagnostic enregistré' : 'Terminer la consultation',
            content: diagnostics.length === 0
                ? "Aucun diagnostic n'est enregistré pour cette consultation. " + texte
                : texte,
            okText: 'Terminer la consultation',
            cancelText: 'Revenir à la consultation',
            okButtonProps: diagnostics.length === 0 ? { danger: true } : undefined,
            onOk: () => resolve(true),
            onCancel: () => resolve(false),
        }));
        if (confirme) {
            try {
                // Le médecin termine ses soins ; la sortie (clôture de la visite) se fait
                // à l'accueil après règlement de tous les frais (RG-WP-005).
                await doctorApi.terminerSoins(visiteId);
                // Chercher et mettre à jour le RDV correspondant
                try {
                    const rdvResponse = await axiosInstance.get(ROUTES.medical.patientRendezVous, {
                        params: { patient: patientId }
                    });
                    const rdvs = rdvResponse.data.results || rdvResponse.data;
                    const matchingRdv = rdvs.find(r => 
                        r.statut === 'PROGRAMME' && 
                        r.patient === patientId
                    );
                    if (matchingRdv) {
                        await axiosInstance.patch(ROUTES.medical.patientRendezVousParId(matchingRdv.id), { statut: 'TERMINE' });
                    }
                } catch (e) {
                    console.warn("RDV non mis à jour:", e);
                }
                navigate(AppRoutesPaths.doctorPage);
            } catch (error) {
                const msg = error.response?.data?.error
                    || (error.response?.status === 402
                        ? "Clôture impossible : aucun règlement n'est enregistré à la caisse."
                        : "Erreur lors de la clôture.");
                notifier.erreur(msg);
            }
        }
    };

    const tabs = [
        { id: 'dossier', label: 'Dossier & Constantes', icon: User },
        { id: 'symptomes', label: 'Symptômes', icon: AlertCircle, count: symptomes.length },
        { id: 'examen_physique', label: 'Examen physique', icon: HeartPulse },
        { id: 'diagnostic', label: 'Diagnostic', icon: Stethoscope, count: diagnostics.length },
        { id: 'ordonnance', label: 'Ordonnance', icon: Pill, count: prescriptions.length },
        { id: 'examens', label: 'Examens', icon: FlaskConical, count: examens.length },
        { id: 'orientation', label: 'Orientation', icon: Stethoscope, count: orientations.length },
        { id: 'hospitalisation', label: 'Hospitalisation', icon: Activity },
    ];

    if (isLoading) {
        return (
            <CustomDashboard linkList={doctorNavLink} requiredRole="medecin">
                <DoctorNavBar>
                    <div className="flex justify-center items-center h-full"><Loading /></div>
                </DoctorNavBar>
            </CustomDashboard>
        );
    }

    return (
        <CustomDashboard linkList={doctorNavLink} requiredRole="medecin">
            <DoctorNavBar>
                <div className="p-6 h-[calc(100vh-100px)] flex flex-col bg-gray-50/50">
                    
                    {/* Header */}
                    <div className="flex justify-between items-center mb-6 bg-white p-4 rounded-xl shadow-sm border border-gray-200">
                        <div className="flex items-center gap-4">
                            <div className="w-14 h-14 bg-primary-start/10 rounded-full flex justify-center items-center text-primary-start font-bold text-xl">
                                {patientData?.nom?.charAt(0)}{patientData?.prenom?.charAt(0)}
                            </div>
                            <div>
                                <h2 className="text-xl font-bold text-gray-800">
                                    {patientData?.nom} {patientData?.prenom}
                                </h2>
                                <p className="text-sm text-gray-500">
                                    {patientData?.age ? `${patientData.age} ans` : 'Âge inconnu'} • {patientData?.sexe} • {patientData?.matricule || "ID: "+patientData?.id.substring(0,8)}
                                </p>
                            </div>
                        </div>
                        <div>
                            <button 
                                onClick={handleTerminerConsultation}
                                className="flex items-center px-6 py-2.5 bg-gradient-to-r from-green-500 to-green-600 text-white font-bold rounded-lg shadow-md hover:opacity-90 transition-all"
                            >
                                <CheckCircle className="w-5 h-5 mr-2" />
                                Terminer la consultation
                            </button>
                        </div>
                    </div>

                    {/* Main Content Area */}
                    <div className="flex flex-1 gap-6 overflow-hidden">
                        
                        {/* Sidebar Tabs */}
                        <div className="w-64 flex flex-col gap-2">
                            {tabs.map((tab) => {
                                const Icon = tab.icon;
                                const isActive = activeTab === tab.id;
                                return (
                                    <button
                                        key={tab.id}
                                        onClick={() => setActiveTab(tab.id)}
                                        className={`flex items-center justify-between p-4 rounded-xl font-medium transition-all ${
                                            isActive 
                                                ? 'bg-gradient-to-r from-primary-start to-primary-end text-white shadow-md' 
                                                : 'bg-white text-gray-600 hover:bg-gray-100 border border-gray-200'
                                        }`}
                                    >
                                        <div className="flex items-center">
                                            <Icon className={`w-5 h-5 mr-3 ${isActive ? 'text-white' : 'text-gray-400'}`} />
                                            {tab.label}
                                        </div>
                                        {tab.count !== undefined && tab.count > 0 && (
                                            <span className={`px-2 py-0.5 rounded-full text-xs ${isActive ? 'bg-white/20 text-white' : 'bg-gray-100 text-gray-500'}`}>
                                                {tab.count}
                                            </span>
                                        )}
                                    </button>
                                );
                            })}
                        </div>

                        {/* Content Area */}
                        <div className="flex-1 bg-white rounded-xl shadow-sm border border-gray-200 overflow-y-auto p-6 scrollbar">
                            
                            {/* TAB: DOSSIER & CONSTANTES */}
                            {activeTab === 'dossier' && (
                                <div className="animate-fade-in-up">
                                    <div className="flex items-center justify-between mb-4 border-b pb-2">
                                        <h3 className="text-lg font-bold text-gray-800">Dossier patient</h3>
                                        <button
                                            type="button"
                                            onClick={handleDownloadDossier}
                                            disabled={isExportingDossier || !patientData}
                                            className="px-3 py-1.5 text-sm bg-primary-start text-white rounded-lg font-bold flex items-center gap-1.5 disabled:opacity-50"
                                        >
                                            <Download className="w-4 h-4" />
                                            {isExportingDossier ? 'Génération…' : 'Télécharger'}
                                        </button>
                                    </div>
                                    <h3 className="text-lg font-bold text-gray-800 mb-4 border-b pb-2">Constantes Vitales (Prises par l'infirmier)</h3>
                                     {donneesCliniques ? (
                                         <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
                                             <div className="bg-red-50 p-4 rounded-xl border border-red-100 flex items-center">
                                                 <Heart className="w-8 h-8 text-red-500 mr-4" />
                                                 <div>
                                                     <p className="text-xs text-red-600 uppercase font-bold">Tension</p>
                                                     <p className="text-lg font-bold text-red-700">{donneesCliniques.tension_arterielle || "—"} mmHg</p>
                                                 </div>
                                             </div>
                                             <div className="bg-orange-50 p-4 rounded-xl border border-orange-100 flex items-center">
                                                 <Thermometer className="w-8 h-8 text-orange-500 mr-4" />
                                                 <div>
                                                     <p className="text-xs text-orange-600 uppercase font-bold">Température</p>
                                                     <p className="text-lg font-bold text-orange-700">{donneesCliniques.temperature || "—"} °C</p>
                                                 </div>
                                             </div>
                                             <div className="bg-blue-50 p-4 rounded-xl border border-blue-100 flex items-center">
                                                 <Weight className="w-8 h-8 text-blue-500 mr-4" />
                                                 <div>
                                                     <p className="text-xs text-blue-600 uppercase font-bold">Poids</p>
                                                     <p className="text-lg font-bold text-blue-700">{donneesCliniques.poids || "—"} kg</p>
                                                 </div>
                                             </div>
                                             <div className="bg-indigo-50 p-4 rounded-xl border border-indigo-100 flex items-center">
                                                 <Ruler className="w-8 h-8 text-indigo-500 mr-4" />
                                                 <div>
                                                     <p className="text-xs text-indigo-600 uppercase font-bold">Taille</p>
                                                     <p className="text-lg font-bold text-indigo-700">{donneesCliniques.taille || "—"} cm</p>
                                                 </div>
                                             </div>
                                             <div className="bg-rose-50 p-4 rounded-xl border border-rose-100 flex items-center">
                                                 <HeartPulse className="w-8 h-8 text-rose-500 mr-4" />
                                                 <div>
                                                     <p className="text-xs text-rose-600 uppercase font-bold">Pouls</p>
                                                     <p className="text-lg font-bold text-rose-700">{donneesCliniques.pouls || "—"} bpm</p>
                                                 </div>
                                             </div>
                                             <div className="bg-teal-50 p-4 rounded-xl border border-teal-100 flex items-center">
                                                 <Activity className="w-8 h-8 text-teal-500 mr-4" />
                                                 <div>
                                                     <p className="text-xs text-teal-600 uppercase font-bold">Saturation SpO₂</p>
                                                     <p className="text-lg font-bold text-teal-700">{donneesCliniques.taux_oxygene || "—"} %</p>
                                                 </div>
                                             </div>
                                             <div className="bg-purple-50 p-4 rounded-xl border border-purple-100 flex items-center col-span-2">
                                                 <FlaskConical className="w-8 h-8 text-purple-500 mr-4" />
                                                 <div>
                                                     <p className="text-xs text-purple-600 uppercase font-bold">Groupe & Électrophorèse Hb</p>
                                                     <p className="text-base font-bold text-purple-700">
                                                         {donneesCliniques.groupe_sanguin
                                                             ? `${donneesCliniques.groupe_sanguin}${donneesCliniques.facteur_rhesus === 'POSITIF' ? '+' : donneesCliniques.facteur_rhesus === 'NEGATIF' ? '-' : ''}`
                                                             : '—'} 
                                                         {donneesCliniques.electrophorese_hb ? ` • ${donneesCliniques.electrophorese_hb}` : ''}
                                                     </p>
                                                 </div>
                                             </div>
                                         </div>
                                    ) : (
                                        <div className="bg-gray-50 text-gray-500 p-6 rounded-xl text-center italic mb-8">
                                            Aucune constante vitale enregistrée pour cette visite.
                                        </div>
                                    )}

                                    <h3 className="text-lg font-bold text-gray-800 mb-4 border-b pb-2">Historique Médical</h3>
                                    <div className="space-y-4">
                                        <div className="bg-gray-50 p-4 rounded-lg">
                                            <p className="text-sm font-bold text-gray-500 mb-1">Allergies connues</p>
                                            <p className="text-gray-800">{patientData?.allergies?.length > 0 ? patientData.allergies.map(a => a.declencheur).join(', ') : 'Aucune allergie signalée'}</p>
                                        </div>
                                        <div className="bg-gray-50 p-4 rounded-lg">
                                            <p className="text-sm font-bold text-gray-500 mb-1">Antécédents</p>
                                            <p className="text-gray-800">{patientData?.antecedents?.length > 0 ? listeAntecedents(patientData.antecedents) : 'Aucun antécédent'}</p>
                                        </div>
                                    </div>
                                </div>
                            )}

                            {/* TAB: SYMPTÔMES */}
                            {activeTab === 'symptomes' && (
                                <div className="animate-fade-in-up">
                                    <h3 className="text-lg font-bold text-gray-800 mb-4 border-b pb-2">Symptômes Déclarés</h3>
                                    
                                    <form onSubmit={handleAddSymptome} className="bg-gray-50 p-4 rounded-xl border border-gray-200 mb-6 flex items-end gap-4">
                                        <div className="flex-1">
                                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Symptôme</label>
                                            <input type="text" value={newSymptome.nom} onChange={e => setNewSymptome({...newSymptome, nom: e.target.value})} className="w-full px-3 py-2 border rounded-lg focus:ring-2 outline-none" placeholder="Ex: Maux de tête" required />
                                        </div>
                                        <div className="flex-1">
                                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Description / Durée</label>
                                            <input type="text" value={newSymptome.description} onChange={e => setNewSymptome({...newSymptome, description: e.target.value})} className="w-full px-3 py-2 border rounded-lg focus:ring-2 outline-none" placeholder="Ex: Depuis 3 jours, intense" />
                                        </div>
                                        <button type="submit" disabled={isSaving} className="px-4 py-2 bg-primary-start text-white rounded-lg font-bold flex items-center shadow-md">
                                            <Plus className="w-4 h-4 mr-1" /> {isSaving ? '...' : 'Ajouter'}
                                        </button>
                                    </form>

                                    <ul className="space-y-3">
                                        {symptomes.length === 0 ? <p className="text-gray-400 italic">Aucun symptôme renseigné.</p> : symptomes.map((s, i) => (
                                            <li key={s.id || i} className="p-4 bg-amber-50 border border-amber-100 rounded-lg shadow-sm">
                                                <p className="font-bold text-amber-800">{s.nom || s.symptome || s.libelle || "—"}</p>
                                                {(s.description || s.duree) && (
                                                    <p className="text-sm text-amber-600 mt-1">{s.description || s.duree}</p>
                                                )}
                                            </li>
                                        ))}
                                    </ul>
                                </div>
                            )}

                            {/* TAB: DIAGNOSTIC */}
                            {activeTab === 'examen_physique' && (
                                <div className="animate-fade-in-up">
                                    <h3 className="text-lg font-bold text-gray-800 mb-4 border-b pb-2 flex items-center gap-2">
                                        <HeartPulse className="w-5 h-5 text-primary-start" /> Examen physique <span className="text-red-500 text-sm">*</span>
                                    </h3>

                                    <form onSubmit={handleSaveExamenPhysique} className="bg-gray-50 p-4 rounded-xl border border-gray-200 mb-6 flex flex-col gap-4">
                                        <div>
                                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Observations cliniques</label>
                                            <textarea
                                                value={examenPhysique}
                                                onChange={(e) => setExamenPhysique(e.target.value)}
                                                className="w-full px-3 py-2 border rounded-lg focus:ring-2 outline-none min-h-[120px]"
                                                placeholder="Inspection, palpation, auscultation, signes cliniques…"
                                                required
                                            />
                                        </div>
                                        <div className="flex justify-end">
                                            <button type="submit" disabled={isSaving || isLoading || !consultationId} className="px-6 py-2 bg-primary-start text-white rounded-lg font-bold flex items-center shadow-md disabled:opacity-50">
                                                <Save className="w-4 h-4 mr-2" /> {isSaving ? 'Enregistrement...' : 'Enregistrer l\'examen physique'}
                                            </button>
                                        </div>
                                    </form>

                                    <ul className="space-y-3">
                                        {!examenPhysiqueEnregistre.trim() ? (
                                            <p className="text-gray-400 italic">Aucun examen physique enregistré.</p>
                                        ) : (
                                            <li className="p-4 bg-emerald-50 border border-emerald-100 rounded-lg shadow-sm">
                                                <p className="text-[10px] font-bold uppercase text-emerald-600 mb-1">Examen physique</p>
                                                <p className="text-gray-800 whitespace-pre-wrap">{examenPhysiqueEnregistre}</p>
                                            </li>
                                        )}
                                    </ul>
                                </div>
                            )}

                            {activeTab === 'diagnostic' && (
                                <div className="animate-fade-in-up">
                                    <h3 className="text-lg font-bold text-gray-800 mb-4 border-b pb-2">Diagnostics</h3>
                                    
                                    <form onSubmit={handleAddDiagnostic} className="bg-gray-50 p-4 rounded-xl border border-gray-200 mb-6 flex flex-col gap-4">
                                        <div>
                                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Type</label>
                                            <select value={newDiagnostic.type_diagnostic} onChange={e => setNewDiagnostic({...newDiagnostic, type_diagnostic: e.target.value})} className="w-full px-3 py-2 border rounded-lg">
                                                <option value="ETIOLOGIQUE">Diagnostic étiologique retenu</option>
                                                <option value="DIFFERENTIEL">Hypothèse différentielle</option>
                                            </select>
                                        </div>
                                        <div>
                                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Diagnostic</label>
                                            <input type="text" value={newDiagnostic.libelle} onChange={e => setNewDiagnostic({...newDiagnostic, libelle: e.target.value})} className="w-full px-3 py-2 border rounded-lg focus:ring-2 outline-none" placeholder="Ex: Paludisme sévère" required />
                                        </div>
                                        <div>
                                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Détails</label>
                                            <textarea value={newDiagnostic.description} onChange={e => setNewDiagnostic({...newDiagnostic, description: e.target.value})} className="w-full px-3 py-2 border rounded-lg focus:ring-2 outline-none" rows="2" placeholder="Observations cliniques..."></textarea>
                                        </div>
                                        <div className="flex justify-end">
                                            <button type="submit" disabled={isSaving} className="px-6 py-2 bg-primary-start text-white rounded-lg font-bold flex items-center shadow-md">
                                                <Save className="w-4 h-4 mr-2" /> {isSaving ? 'Enregistrement...' : 'Enregistrer le diagnostic'}
                                            </button>
                                        </div>
                                    </form>

                                    <ul className="space-y-3">
                                        {diagnostics.length === 0 ? <p className="text-gray-400 italic">Aucun diagnostic enregistré.</p> : diagnostics.map((d, i) => (
                                            <li key={i} className="p-4 bg-blue-50 border border-blue-100 rounded-lg shadow-sm">
                                                <span className="text-[10px] font-bold uppercase text-blue-500">
                                                    {d.type_diagnostic === 'DIFFERENTIEL' ? 'Différentiel' : 'Étiologique'}
                                                </span>
                                                <p className="font-bold text-blue-800">{d.libelle}</p>
                                                <p className="text-sm text-blue-600 mt-1">{d.description}</p>
                                            </li>
                                        ))}
                                    </ul>
                                </div>
                            )}

                            {/* TAB: ORDONNANCE */}
                            {activeTab === 'ordonnance' && (
                                <div className="animate-fade-in-up">
                                    <h3 className="text-lg font-bold text-gray-800 mb-4 border-b pb-2">Prescription Médicamenteuse</h3>
                                    
                                    <form onSubmit={handleAddPrescription} className="bg-gray-50 p-4 rounded-xl border border-gray-200 mb-6 flex items-end gap-4">
                                        <div className="flex-1">
                                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Médicament</label>
                                            <input type="text" value={newPrescription.medicament} onChange={e => setNewPrescription({...newPrescription, medicament: e.target.value})} className="w-full px-3 py-2 border rounded-lg focus:ring-2 outline-none" placeholder="Ex: Paracétamol 1000mg" required />
                                            {allergiesEnConflit(newPrescription.medicament, patientData?.allergies).length > 0 && (
                                                <p className="mt-1 text-xs font-bold text-red-700">
                                                    Patient allergique : {allergiesEnConflit(newPrescription.medicament, patientData?.allergies).map(a => a.declencheur).join(', ')}
                                                </p>
                                            )}
                                        </div>
                                        <div className="flex-1">
                                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Posologie / Durée</label>
                                            <input type="text" value={newPrescription.posologie} onChange={e => setNewPrescription({...newPrescription, posologie: e.target.value})} className="w-full px-3 py-2 border rounded-lg focus:ring-2 outline-none" placeholder="Ex: 1 cp matin et soir (5 jrs)" required />
                                        </div>
                                        <button type="submit" disabled={isSaving} className="px-4 py-2 bg-primary-start text-white rounded-lg font-bold flex items-center shadow-md">
                                            <Plus className="w-4 h-4 mr-1" /> {isSaving ? '...' : 'Prescrire'}
                                        </button>
                                    </form>

                                    <div className="bg-white border rounded-xl overflow-hidden shadow-sm">
                                        <table className="w-full text-left border-collapse">
                                            <thead className="bg-gray-50 text-gray-500 text-xs uppercase">
                                                <tr>
                                                    <th className="p-3 pl-4">Médicament</th>
                                                    <th className="p-3">Posologie</th>
                                                </tr>
                                            </thead>
                                            <tbody className="divide-y divide-gray-100">
                                                {prescriptions.length === 0 ? (
                                                    <tr><td colSpan="2" className="p-4 text-center text-gray-400 italic">Ordonnance vide</td></tr>
                                                ) : prescriptions.map((p, i) => (
                                                    <tr key={i}>
                                                        <td className="p-3 pl-4 font-medium text-gray-800">{p.nom || p.medicament || p.nom_medicament}</td>
                                                        <td className="p-3 text-gray-600">{p.posologie}</td>
                                                    </tr>
                                                ))}
                                            </tbody>
                                        </table>
                                    </div>
                                </div>
                            )}

                            {/* TAB: EXAMENS */}
                            {activeTab === 'examens' && (
                                <div className="animate-fade-in-up">
                                    <h3 className="text-lg font-bold text-gray-800 mb-4 border-b pb-2">Demande d'examens (Labo / Imagerie)</h3>
                                    
                                    <form onSubmit={handleAddExamen} className="bg-gray-50 p-4 rounded-xl border border-gray-200 mb-6 flex flex-col gap-4">
                                        <div>
                                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Catégorie</label>
                                            <select value={newExamen.categorie} onChange={e => setNewExamen({...newExamen, categorie: e.target.value})} className="w-full px-3 py-2 border rounded-lg" required>
                                                <option value="BIOLOGIE">Biologie</option>
                                                <option value="IMAGERIE">Imagerie</option>
                                                <option value="HISTOLOGIE">Histologie</option>
                                            </select>
                                        </div>
                                        <div className="flex items-end gap-4">
                                        <div>
                                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Examen (catalogue)</label>
                                            <select
                                                value={newExamen.prestation_id}
                                                onChange={(e) => {
                                                    const p = examPrestations.find((x) => String(x.id) === e.target.value);
                                                    const catMap = { laboratoire: 'BIOLOGIE', imagerie: 'IMAGERIE' };
                                                    setNewExamen({
                                                        ...newExamen,
                                                        prestation_id: e.target.value,
                                                        nom_examen: p?.libelle || '',
                                                        categorie: catMap[p?.type_prestation] || newExamen.categorie,
                                                    });
                                                }}
                                                className="w-full px-3 py-2 border rounded-lg mb-2"
                                            >
                                                <option value="">— Choisir dans le catalogue —</option>
                                                {examPrestations
                                                    .filter((p) => {
                                                        if (newExamen.categorie === 'IMAGERIE') return p.type_prestation === 'imagerie';
                                                        if (newExamen.categorie === 'HISTOLOGIE') return p.type_prestation === 'laboratoire';
                                                        return p.type_prestation === 'laboratoire';
                                                    })
                                                    .map((p) => (
                                                        <option key={p.id} value={p.id}>{p.libelle} ({p.tarif} FCFA)</option>
                                                    ))}
                                            </select>
                                            <input type="text" value={newExamen.nom_examen} onChange={e => setNewExamen({...newExamen, nom_examen: e.target.value})} className="w-full px-3 py-2 border rounded-lg focus:ring-2 outline-none" placeholder="Ou saisie libre…" required />
                                        </div>
                                        <div className="flex-1">
                                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Motif / Indications</label>
                                            <input type="text" value={newExamen.motif} onChange={e => setNewExamen({...newExamen, motif: e.target.value})} className="w-full px-3 py-2 border rounded-lg focus:ring-2 outline-none" placeholder="Ex: Suspicion paludisme (facultatif)" />
                                        </div>
                                        <button type="submit" disabled={isSaving} className="px-4 py-2 bg-primary-start text-white rounded-lg font-bold flex items-center shadow-md">
                                            <Plus className="w-4 h-4 mr-1" /> {isSaving ? '...' : 'Demander'}
                                        </button>
                                        </div>
                                    </form>

                                    <ul className="space-y-3">
                                        {examens.length === 0 ? <p className="text-gray-400 italic">Aucun examen demandé.</p> : examens.map((e, i) => {
                                            const statut = e.statut || 'EN_ATTENTE';
                                            const realise = ['REALISE', 'VALIDE'].includes(statut) || Boolean(e.resultat);
                                            const badge = realise
                                                ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                                                : statut === 'PRELEVE'
                                                    ? 'bg-blue-50 text-blue-800 border-blue-200'
                                                    : 'bg-yellow-50 text-yellow-700 border-yellow-200';
                                            const label = statut === 'REALISE' ? 'Résultat saisi'
                                                : statut === 'VALIDE' ? 'Validé'
                                                : statut === 'PRELEVE' ? 'Prélevé'
                                                : 'En attente';
                                            return (
                                            <li key={e.id || i} className="p-3 bg-white border rounded-lg shadow-sm">
                                                <div className="flex justify-between items-start gap-3">
                                                    <div>
                                                        <p className="font-bold text-gray-800">{e.nom || e.nom_examen || e.examen}</p>
                                                        <p className="text-sm text-gray-500">{e.categorie ? `${e.categorie} — ` : ''}{e.motif || "Sans indication"}</p>
                                                    </div>
                                                    <span className={`px-2 py-1 text-xs font-bold rounded-full border ${badge}`}>
                                                        {label}
                                                    </span>
                                                </div>
                                                {e.resultat && (
                                                    <div className="mt-2 text-sm text-gray-700 bg-emerald-50/60 border border-emerald-100 rounded-lg p-2">
                                                        <p><span className="font-semibold">Résultat :</span> {e.resultat.resultats || '—'}</p>
                                                        {e.resultat.observations ? <p className="text-gray-600 mt-1">Observations : {e.resultat.observations}</p> : null}
                                                        {e.resultat.interpretation ? <p className="text-gray-600 mt-1 italic">{e.resultat.interpretation}</p> : null}
                                                    </div>
                                                )}
                                            </li>
                                            );
                                        })}
                                    </ul>
                                </div>
                            )}

                            {/* TAB: ORIENTATION SPÉCIALISTE */}
                            {activeTab === 'orientation' && (
                                <div className="animate-fade-in-up">
                                    <h3 className="text-lg font-bold text-gray-800 mb-4 border-b pb-2">Orientation spécialiste (prescription)</h3>
                                    <form onSubmit={handleAddOrientation} className="bg-gray-50 p-4 rounded-xl border border-gray-200 mb-6 flex flex-col gap-4">
                                        <div>
                                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Spécialité / service</label>
                                            <input type="text" value={newOrientation.specialite} onChange={e => setNewOrientation({...newOrientation, specialite: e.target.value})} className="w-full px-3 py-2 border rounded-lg" placeholder="Ex: Cardiologie, Pédiatrie…" required />
                                        </div>
                                        <div>
                                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Motif de l'orientation</label>
                                            <textarea value={newOrientation.motif} onChange={e => setNewOrientation({...newOrientation, motif: e.target.value})} className="w-full px-3 py-2 border rounded-lg" rows={2} required />
                                        </div>
                                        <div className="flex justify-end">
                                            <button type="submit" disabled={isSaving} className="px-6 py-2 bg-primary-start text-white rounded-lg font-bold">
                                                Prescrire l'orientation
                                            </button>
                                        </div>
                                    </form>
                                    <ul className="space-y-3">
                                        {orientations.length === 0 ? (
                                            <p className="text-gray-400 italic">Aucune orientation enregistrée.</p>
                                        ) : orientations.map((o) => (
                                            <li key={o.id} className="p-4 bg-purple-50 border border-purple-100 rounded-lg">
                                                <p className="font-bold text-purple-900">{o.specialite}</p>
                                                <p className="text-sm text-purple-700 mt-1">{o.motif}</p>
                                            </li>
                                        ))}
                                    </ul>
                                </div>
                            )}

                            {/* TAB: HOSPITALISATION */}
                            {activeTab === 'hospitalisation' && (
                                <div className="animate-fade-in-up">
                                    <h3 className="text-lg font-bold text-gray-800 mb-4 border-b pb-2">Demande d'Hospitalisation</h3>
                                    <p className="text-sm text-gray-500 mb-4">L&apos;infirmier du service reçoit la demande et confirme si le patient a bien été hospitalisé — ou indique qu&apos;il ne l&apos;a pas été.</p>
                                    
                                    <form onSubmit={handleHospitaliser} className="bg-gray-50 p-4 rounded-xl border border-gray-200 mb-6 flex flex-col gap-4">
                                        <div>
                                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Service d&apos;accueil</label>
                                            <select
                                                value={hospitalisation.service_id}
                                                onChange={(e) => {
                                                    const svc = servicesHosp.find((s) => String(getServiceId(s)) === e.target.value);
                                                    setHospitalisation({
                                                        ...hospitalisation,
                                                        service_id: e.target.value,
                                                        service: svc?.nom_service || svc?.nom || '',
                                                    });
                                                }}
                                                className="w-full px-3 py-2 border rounded-lg focus:ring-2 outline-none bg-white"
                                                required
                                            >
                                                <option value="">Choisir le service…</option>
                                                {servicesHosp.map((s) => (
                                                    <option key={getServiceId(s)} value={String(getServiceId(s))}>
                                                        {s.nom_service || s.nom}
                                                    </option>
                                                ))}
                                            </select>
                                        </div>
                                        <div>
                                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Motif d'hospitalisation</label>
                                            <textarea value={hospitalisation.motif} onChange={e => setHospitalisation({...hospitalisation, motif: e.target.value})} className="w-full px-3 py-2 border rounded-lg focus:ring-2 outline-none" rows="2" placeholder="Justification clinique..." required></textarea>
                                        </div>
                                        <div className="flex items-center gap-2 mt-2">
                                            <input type="checkbox" id="urgence" checked={hospitalisation.urgence} onChange={e => setHospitalisation({...hospitalisation, urgence: e.target.checked})} className="w-4 h-4 text-red-600 rounded" />
                                            <label htmlFor="urgence" className="text-sm font-bold text-red-600">Marquer comme urgence absolue</label>
                                        </div>
                                        <div className="flex justify-end mt-2">
                                            <button type="submit" disabled={isSaving} className="px-6 py-2 bg-red-500 hover:bg-red-600 text-white rounded-lg font-bold flex items-center shadow-md transition-colors">
                                                <Activity className="w-4 h-4 mr-2" /> {isSaving ? 'Envoi...' : 'Demander l\'hospitalisation'}
                                            </button>
                                        </div>
                                    </form>
                                    {demandesHosp.length > 0 && (
                                        <div className="space-y-2 mb-4">
                                            <p className="text-xs font-bold text-gray-500 uppercase">Demandes de cette visite</p>
                                            {demandesHosp.map((h) => (
                                                <div key={h.id} className="p-3 rounded-lg border bg-white text-sm">
                                                    <p className="font-semibold">
                                                        {h.service || 'Service'}{' '}
                                                        — {STATUTS_HOSPITALISATION[h.statut] || h.statut}
                                                    </p>
                                                    <p className="text-gray-500">{h.motif}</p>
                                                    {h.statut === 'REFUSEE' && (
                                                        <p className="text-slate-800 mt-1 font-medium">
                                                            Motif transmis par l&apos;infirmier : {h.motif_refus || '—'}
                                                        </p>
                                                    )}
                                                    {h.statut === 'EN_COURS' && (
                                                        <p className="text-emerald-700 mt-1">Confirmé par l&apos;infirmier{h.numero_lit ? ` — lit ${h.numero_lit}` : ''}</p>
                                                    )}
                                                    {h.statut === 'EN_ATTENTE_LIT' && (
                                                        <p className="text-amber-700 mt-1">En attente de validation infirmier</p>
                                                    )}
                                                </div>
                                            ))}
                                        </div>
                                    )}
                                    <div className="p-4 bg-blue-50 border border-blue-100 rounded-lg text-sm text-blue-800">
                                        <p className="font-bold flex items-center"><AlertCircle className="w-4 h-4 mr-2"/> Note</p>
                                        <p className="mt-1">Seul l&apos;infirmier du service choisi voit cette demande. Les autres services n&apos;y ont pas accès.</p>
                                    </div>
                                </div>
                            )}

                        </div>
                    </div>
                </div>
            </DoctorNavBar>
        </CustomDashboard>
    );
};

export default ConsultationPage;
