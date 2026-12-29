/**
 * Navigation Links for Accountant Module - Restructured
 * Removes: Saisie Écritures (auto-generated), Quittances Validées (merged in Comptabilisation)
 */
import { MdDashboard, MdHelpOutline, MdAccountBalanceWallet, MdReceiptLong, MdHistory, MdSend } from "react-icons/md";
import { HiOutlineDocumentReport } from "react-icons/hi";
import { FaBookOpen, FaFileAlt, FaBalanceScale, FaShoppingCart, FaUsers, FaCalendarAlt, FaBook, FaBookReader } from "react-icons/fa";
import { AppRoutesPaths as appRoutes } from "../../Router/appRouterPaths.js";

export const accountantNavLink = [
    {
        name: 'Tableau de bord',
        icon: MdDashboard,
        link: appRoutes.accountantHome,
    },
    {
        name: 'Comptabilisation',
        icon: MdReceiptLong,
        link: '/accountant/comptabilisation',
    },
    {
        name: 'Factures patients',
        icon: FaFileAlt,
        link: '/accountant/factures-patients',
    },
    {
        name: 'Journaux comptables',
        icon: FaBookReader,
        link: appRoutes.accountantEcritures,
    },
    {
        name: 'Grand livre',
        icon: FaBook,
        link: appRoutes.accountantGrandLivre,
    },
    {
        name: 'Balance générale',
        icon: FaBalanceScale,
        link: '/accountant/balance',
    },
    {
        name: 'Plan Comptable',
        icon: FaBookOpen,
        link: '/accountant/plan-comptable',
    },
    {
        name: 'Exercices Comptables',
        icon: FaCalendarAlt,
        link: '/accountant/exercices-budgets',
    },
    {
        name: 'Rapports Financiers',
        icon: HiOutlineDocumentReport,
        link: '/accountant/rapports',
    },
    {
        name: 'Achats & Sorties',
        icon: FaShoppingCart,
        link: '/accountant/achats',
    },
    {
        name: 'Décaissements',
        icon: MdSend,
        link: appRoutes.accountantDecaissements,
    },
    {
        name: 'Fournisseurs',
        icon: FaUsers,
        link: '/accountant/fournisseurs',
    },
    {
        name: 'Portefeuille Chèques',
        icon: MdAccountBalanceWallet,
        link: '/accountant/cheques',
    },
    {
        name: 'Piste d\'Audit',
        icon: MdHistory,
        link: '/accountant/audit',
    },
    {
        name: 'Help Center',
        icon: MdHelpOutline,
        link: appRoutes.helpCenterPage,
    }
];
