import { Activity, FileText, Clock, TestTube } from "lucide-react";

export const LaboratoryNavLink = [
    {
        name: "Réception",
        link: "/laboratory-assistant/reception",
        icon: TestTube
    },
    {
        name: "Analyse",
        link: "/laboratory-assistant/analyse",
        icon: Activity
    },
    {
        name: "Résultats",
        link: "/laboratory-assistant/results",
        icon: FileText
    },
    {
        name: "Historique",
        link: "/laboratory-assistant/history",
        icon: Clock
    }
];
