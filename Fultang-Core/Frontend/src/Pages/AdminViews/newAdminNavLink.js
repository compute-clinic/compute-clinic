import { FaHome } from "react-icons/fa";
import { AppRoutesPaths as appRoutes } from "../../Router/appRouterPaths.js";
import { Building2, Stethoscope, FilePlus2, SlidersHorizontal, Users } from "lucide-react";

/**
 * Configuration de la navigation pour le dashboard administrateur.
 * Definit les liens de la sidebar avec leurs icones et routes.
 */
export const newAdminNavLink = [
    {
        name: "Dashboard",
        link: appRoutes.adminHomePage,
        icon: FaHome,
    },
    {
        name: "Demandes de service",
        icon: FilePlus2,
        link: appRoutes.adminServiceRequestsPage,
    },
    {
        name: "Services (consultation)",
        icon: Building2,
        link: appRoutes.adminServicesPage,
    },
    {
        name: "Personnel",
        icon: Users,
        link: appRoutes.adminPersonnelPage,
    },
    {
        name: "Infrastructures",
        icon: Stethoscope,
        link: appRoutes.adminChambresPage,
    },
    {
        name: "Réglages",
        icon: SlidersHorizontal,
        link: appRoutes.adminReglagesPage,
    },
];
