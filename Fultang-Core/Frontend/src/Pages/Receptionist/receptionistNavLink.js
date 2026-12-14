import { Calendar, Users, BedDouble, ClipboardList } from "lucide-react";
import { AppRoutesPaths as appRoutes } from "../../Router/appRouterPaths.js";
import { FaQuestionCircle } from "react-icons/fa";

export const receptionistNavLink = [
    {
        name: 'Liste des Patients',
        icon: Users,
        link: appRoutes.receptionistPage,
    },
    {
        // VIS-4 et figure 3.9 : l'accueil suit les visites ouvertes et enregistre la sortie.
        name: 'Visites en cours',
        icon: ClipboardList,
        link: appRoutes.visitesEnCoursPage,
    },
    {
        name: 'Hospitalisations',
        icon: BedDouble,
        link: appRoutes.hospitalizedPatientsPage,
    },
    {
        name: 'Rendez-vous',
        icon: Calendar,
        link: appRoutes.appointmentsPage,
    },
    {
        name: 'Aide',
        icon: FaQuestionCircle,
        link: appRoutes.helpCenterPage,
    }
];
