import { FileText } from 'lucide-react';
import AccountantLayout from '../AccountantLayout';
import AccountantPageHeader from '../AccountantPageHeader';
import FacturesPatients from '../../../GlobalComponents/FacturesPatients.jsx';

export function AccountantFacturesPatientsPage() {
    return (
        <AccountantLayout>
            <AccountantPageHeader icon={FileText} title="Factures patients"
                subtitle="Factures, règlements et avoirs. Annulez un reçu erroné ou émettez un avoir : l'écriture inverse est passée automatiquement." />
            <FacturesPatients peutCorriger />
        </AccountantLayout>
    );
}
