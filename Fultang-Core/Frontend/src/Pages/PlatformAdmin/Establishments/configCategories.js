import { createElement } from "react";
import PropTypes from "prop-types";
import { Layers, Route, Wallet, Stethoscope, Ambulance, Handshake } from "lucide-react";
import { ServicesConfigSection } from "./ServicesConfigSection.jsx";
import { ReglagesConfigSection } from "./ReglagesConfigSection.jsx";

// Catégories des réglages métier (document de l'Axe 1, section 5.3), dans l'ordre du catalogue.
const reglages = (categorie) => {
    const Section = ({ tenantId }) => createElement(ReglagesConfigSection, { tenantId, categorie });
    Section.displayName = `Reglages-${categorie}`;
    Section.propTypes = { tenantId: PropTypes.string.isRequired };
    return Section;
};

/**
 * Registre des catégories de configuration d'un établissement.
 *
 * La couche "Configuration de l'établissement" (EstablishmentDetailPage)
 * est amenée à grandir fortement dans les phases futures : workflows,
 * formulaires, règles métier, réglages UX, etc. Ajouter une future
 * catégorie consiste UNIQUEMENT à ajouter une entrée ici — aucune autre
 * modification n'est nécessaire dans EstablishmentDetailPage.jsx, qui se
 * contente de parcourir ce tableau pour construire son sélecteur
 * d'onglets/sections.
 *
 * Chaque entrée :
 * - key         identifiant stable (utilisé comme clé d'onglet actif)
 * - label       libellé affiché dans le sélecteur
 * - description phrase courte affichée sous le libellé / en en-tête de section
 * - icon        composant icône lucide-react
 * - Component   composant de rendu, reçoit `{ tenantId }` en props
 */
export const establishmentConfigCategories = [
    {
        key: "services",
        label: "Services",
        description: "Fonctionnalités activées pour cet établissement",
        icon: Layers,
        Component: ServicesConfigSection,
    },
    { key: "circuit", label: "Circuit du patient", description: "Accueil, encaissement, paramètres, examens et résultats", icon: Route, Component: reglages("circuit") },
    { key: "paiement", label: "Paiement et tarifs", description: "Validité d'une consultation, examens, grilles de prix, assurance, remises", icon: Wallet, Component: reglages("paiement") },
    { key: "praticiens", label: "Praticiens et rendez-vous", description: "Jours de consultation, rendez-vous, praticiens visiteurs", icon: Stethoscope, Component: reglages("praticiens") },
    { key: "urgences", label: "Urgences et hospitalisation", description: "Urgences, maternité, hospitalisation, chirurgie", icon: Ambulance, Component: reglages("urgences") },
    { key: "cooperation", label: "Coopération", description: "Établissements liés, transferts, résultats extérieurs", icon: Handshake, Component: reglages("cooperation") },
];

export default establishmentConfigCategories;
