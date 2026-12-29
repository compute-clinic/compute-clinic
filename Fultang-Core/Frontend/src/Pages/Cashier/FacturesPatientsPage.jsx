import { useState } from 'react';
import { Button } from 'antd';
import { FileText, Plus } from 'lucide-react';
import { CashierLayout } from './components/CashierLayout.jsx';
import { CashierPageHeader } from './components/CashierPageHeader.jsx';
import FacturesPatients from '../../GlobalComponents/FacturesPatients.jsx';
import NouvelleFactureModal from './NouvelleFactureModal.jsx';
import PatientInvoiceModal from './PatientInvoiceModal.jsx';

export function CashierFacturesPatientsPage() {
    const [creation, setCreation] = useState(false);
    const [reglement, setReglement] = useState(null); // { patient, factureId }
    const [version, setVersion] = useState(0);
    const recharger = () => setVersion((v) => v + 1);

    return (
        <CashierLayout>
            <CashierPageHeader icon={FileText} title="Factures patients"
                subtitle="Créez une facture, encaissez-la et suivez son solde. Une erreur se corrige avec le comptable (annulation de reçu ou avoir)."
                actions={<Button type="primary" icon={<Plus size={16} />} onClick={() => setCreation(true)}>Nouvelle facture</Button>} />
            <FacturesPatients rafraichir={version}
                onEncaisser={(f) => setReglement({ patient: { id: f.patient_id, nom: f.patient_nom }, factureId: f.id })} />
            <NouvelleFactureModal open={creation} onClose={() => setCreation(false)}
                onCreee={(facture, patient, encaisser) => {
                    setCreation(false);
                    recharger();
                    if (encaisser) setReglement({ patient, factureId: facture.id });
                }} />
            <PatientInvoiceModal isOpen={!!reglement} patient={reglement?.patient} factureInitiale={reglement?.factureId}
                onClose={() => setReglement(null)} onSuccess={recharger} />
        </CashierLayout>
    );
}
