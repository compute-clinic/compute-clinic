import { useCallback, useEffect, useState } from 'react';
import { Alert, Button, Card, Popconfirm, Spin, message } from 'antd';
import { DirectorDashBoard } from './Components/DirectorDashboard';
import { DirectorNavLink } from './DirectorNavLink';
import { DirectorNavBar } from './Components/DirectorNavBar';
import { Points, ResumeCloture } from '../Accountant/Exercices/ChangementExerciceModals';
import { donnerAccordCloture, getControleCloture, getExercices } from '../../services/accountantApi';

/** Accord du directeur avant la clôture : il voit les chiffres définitifs, le comptable clôture ensuite. */
export function DirectorClotureExercice() {
    const [controle, setControle] = useState(null);
    const [chargement, setChargement] = useState(true);
    const [enCours, setEnCours] = useState(false);

    const charger = useCallback(async () => {
        setChargement(true);
        try {
            const res = await getExercices();
            // Les exercices se clôturent dans l'ordre : le plus ancien encore ouvert.
            const [ancien] = (res?.results || res || []).filter((e) => e.statut === 'ouvert')
                .sort((a, b) => a.annee - b.annee);
            setControle(ancien ? await getControleCloture(ancien.id) : null);
        } catch (e) {
            message.error(e.response?.data?.error || 'Impossible de charger les chiffres de l’exercice.');
        } finally {
            setChargement(false);
        }
    }, []);

    useEffect(() => { charger(); }, [charger]);

    const accorder = async () => {
        setEnCours(true);
        try {
            await donnerAccordCloture(controle.exercice.id);
            message.success('Accord enregistré : le comptable peut clôturer l’exercice.');
        } catch (e) {
            message.error(e.response?.data?.error || 'Accord impossible.', 8);
        } finally {
            setEnCours(false);
            charger();
        }
    };

    const annee = controle?.exercice?.annee;
    const enSuspens = (controle?.bloquants || []).filter((b) => b.code !== 'ACCORD_DIRECTEUR');

    return (
        <DirectorDashBoard linkList={DirectorNavLink} requiredRole="directeur">
            <DirectorNavBar />
            <div className="p-6 max-w-3xl">
                <h1 className="text-2xl font-bold mb-1">Clôture d&apos;exercice</h1>
                <p className="text-gray-500 mb-5">
                    Vous approuvez les chiffres définitifs de l&apos;année ; le comptable financier clôture ensuite.
                </p>
                {chargement ? <Spin /> : !controle ? <Alert type="info" message="Aucun exercice à clôturer." /> : (
                    <Card title={`Exercice ${annee}`}>
                        <div className="space-y-4">
                            <ResumeCloture controle={controle} />
                            {controle.accord_valable && (
                                <Alert type="success" showIcon message="Accord donné"
                                    description={`Par ${controle.exercice.accord_par_nom || 'le directeur'}, le ${new Date(controle.exercice.accord_date).toLocaleString('fr-FR')}. Il devra être redonné si une écriture est ajoutée avant la clôture.`} />
                            )}
                            {enSuspens.length > 0 && (
                                <Alert type="warning" showIcon
                                    message="Chiffres provisoires : le comptable doit d’abord régler ces points"
                                    description={<Points points={enSuspens} />} />
                            )}
                            {controle.avertissements.length > 0 && (
                                <Alert type="info" showIcon message="À savoir"
                                    description={<Points points={controle.avertissements} />} />
                            )}
                            {!controle.accord_valable && (
                                <Popconfirm title={`Approuver les chiffres de ${annee} ?`} okText="Oui, j’approuve"
                                    cancelText="Annuler" onConfirm={accorder} disabled={!controle.accord_possible}>
                                    <Button type="primary" loading={enCours} disabled={!controle.accord_possible}>
                                        Donner mon accord pour la clôture
                                    </Button>
                                </Popconfirm>
                            )}
                        </div>
                    </Card>
                )}
            </div>
        </DirectorDashBoard>
    );
}
