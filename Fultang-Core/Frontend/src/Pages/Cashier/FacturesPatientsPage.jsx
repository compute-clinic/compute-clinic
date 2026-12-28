import { FileText } from 'lucide-react';
import { CashierLayout } from './components/CashierLayout.jsx';
import { CashierPageHeader } from './components/CashierPageHeader.jsx';
import FacturesPatients from '../../GlobalComponents/FacturesPatients.jsx';

export function CashierFacturesPatientsPage() {
    return (
        <CashierLayout>
            <CashierPageHeader icon={FileText} title="Factures patients"
                subtitle="Solde de chaque facture, règlements et reçus. Une erreur se corrige avec le comptable (annulation de reçu ou avoir)." />
            <FacturesPatients />
        </CashierLayout>
    );
}
