import { AppHeader } from '../../GlobalComponents/AppHeader.jsx';

/** En-tête de l'espace RH : même barre que les autres rôles (mot de passe, déconnexion). */
export function RhNavBar() {
    return <AppHeader subtitle="Ressources humaines" title="Responsable RH" />;
}

export default RhNavBar;
