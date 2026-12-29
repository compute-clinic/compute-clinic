import { FaHome } from 'react-icons/fa';
import { Users, Building2, Inbox, FileSignature, CalendarDays, CalendarClock, Wallet } from 'lucide-react';
import { AppRoutesPaths } from '../../Router/appRouterPaths.js';

/** Navigation module Infrastructures & RH (établissement). */
export const infrastructureRhNavLink = [
    { name: 'Accueil RH', link: AppRoutesPaths.infrastructureRhHome, icon: FaHome },
    { name: 'Personnel', link: AppRoutesPaths.infrastructureRhPersonnel, icon: Users },
    { name: 'Services', link: AppRoutesPaths.infrastructureRhServices, icon: Building2 },
    { name: 'Contrats', link: AppRoutesPaths.infrastructureRhContrats, icon: FileSignature },
    { name: 'Congés', link: AppRoutesPaths.infrastructureRhConges, icon: CalendarDays },
    { name: 'Planning', link: AppRoutesPaths.infrastructureRhPlanning, icon: CalendarClock },
    { name: 'Paie', link: AppRoutesPaths.infrastructureRhPaie, icon: Wallet },
    { name: 'Rapports reçus', link: AppRoutesPaths.infrastructureRhRapports, icon: Inbox },
];
