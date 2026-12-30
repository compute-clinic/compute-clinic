import { FaHome, FaFileAlt, FaHistory, FaClipboardCheck, FaPenFancy, FaHospital, FaBed, FaSlidersH, FaCalendarCheck, FaMoneyCheckAlt } from "react-icons/fa";
import { AppRoutesPaths } from "../../Router/appRouterPaths.js";

/**
 * Navigation du directeur : pilotage global (tableau de bord), gestion de
 * l'établissement (services, infrastructures — anciennement vue « Administrateur »)
 * et actes de direction (validations, demandes de service, rapports, audit).
 */
export const DirectorNavLink = [
    {
        name: "Tableau de bord",
        link: AppRoutesPaths.directorDashboard,
        icon: FaHome
    },
    {
        name: "Services",
        link: AppRoutesPaths.adminServicesPage,
        icon: FaHospital
    },
    {
        name: "Infrastructures",
        link: AppRoutesPaths.adminChambresPage,
        icon: FaBed
    },
    {
        name: "Réglages",
        link: AppRoutesPaths.adminReglagesPage,
        icon: FaSlidersH
    },
    {
        name: "Validations achats",
        link: AppRoutesPaths.directorApprovals,
        icon: FaClipboardCheck
    },
    {
        name: "Décaissements",
        link: AppRoutesPaths.directorDecaissements,
        icon: FaMoneyCheckAlt
    },
    {
        name: "Demandes de service",
        link: AppRoutesPaths.directorServiceRequests,
        icon: FaPenFancy
    },
    {
        name: "Clôture d'exercice",
        link: AppRoutesPaths.directorClotureExercice,
        icon: FaCalendarCheck
    },
    {
        name: "Rapports",
        link: AppRoutesPaths.directorReports,
        icon: FaFileAlt
    },
    {
        name: "Piste d'Audit",
        link: AppRoutesPaths.directorAudit,
        icon: FaHistory
    }
];
