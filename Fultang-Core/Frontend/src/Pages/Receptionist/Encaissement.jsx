import { useCallback, useEffect, useState } from 'react';
import { Wallet, RefreshCw, Lock, Unlock } from 'lucide-react';
import { Button, Input, InputNumber, Modal, message } from 'antd';
import { DashBoard } from '../../GlobalComponents/DashBoard';
import { receptionistNavLink } from './receptionistNavLink.js';
import PatientsList from '../Cashier/PatientsList.jsx';
import { getPatientsEnAttente, getCaisseOuverte } from '../../services/caissierApi.js';
import { ouvrirCaisse, fermerCaisse } from '../../services/accountantApi.js';
import { getMesReglages } from '../../services/tenantConfigApi.js';
import { useAutoRefresh, deepEqual } from '../../hooks/usePolling';
import { formatApiError } from '../../Utils/formatApiError.js';

/**
 * Encaissement à l'accueil (réglage « accueil.encaissement » du document de l'Axe 1).
 *
 * Dans les petits établissements, l'accueil encaisse lui-même : il ouvre sa caisse du jour,
 * encaisse les patients (même fenêtre que la caisse) et la clôture. Le serveur refuse
 * l'encaissement par l'accueil quand l'établissement a une caisse distincte.
 */
export function Encaissement() {
    const [mode, setMode] = useState(null); // 'accueil' | 'caisse'
    const [caisse, setCaisse] = useState(undefined);
    const [patients, setPatients] = useState([]);
    const [premierChargement, setPremierChargement] = useState(true);
    const [action, setAction] = useState(false);

    const chargerCaisse = useCallback(async () => {
        try {
            const r = await getCaisseOuverte();
            setCaisse(r?.ouverte ? r.caisse : null);
        } catch {
            setCaisse(null);
        }
    }, []);

    const chargerPatients = useCallback(async () => {
        try {
            const r = await getPatientsEnAttente();
            if (r.success) {
                const data = r.data || [];
                setPatients((prev) => (deepEqual(prev, data) ? prev : data));
                setPremierChargement(false);
            }
        } catch (e) {
            console.error('Encaissement : patients en attente', e);
        }
    }, []);

    useEffect(() => {
        getMesReglages()
            .then((r) => setMode(r?.valeurs?.['accueil.encaissement'] || 'caisse'))
            .catch(() => setMode('accueil'));
        chargerCaisse();
        chargerPatients();
    }, [chargerCaisse, chargerPatients]);

    useAutoRefresh(() => chargerPatients(), 5000, false);

    const ouvrir = async () => {
        setAction(true);
        try {
            await ouvrirCaisse({ solde_ouverture: 0 });
            message.success('Caisse du jour ouverte.');
            await chargerCaisse();
        } catch (e) {
            message.error(formatApiError(e, "La caisse n'a pas pu être ouverte."));
        } finally {
            setAction(false);
        }
    };

    const cloturer = () => {
        let solde = Number(caisse?.solde_theorique || 0);
        let motif = '';
        Modal.confirm({
            title: 'Clôturer la caisse du jour ?',
            content: (
                <div className="mt-2">
                    <p className="text-sm text-gray-600 mb-2">
                        Montant compté dans la caisse (FCFA). Montant attendu : {Number(caisse?.solde_theorique || 0).toLocaleString('fr-FR')}.
                    </p>
                    <InputNumber defaultValue={solde} min={0} className="w-full" onChange={(v) => { solde = v; }} />
                    <p className="text-sm text-gray-600 mt-3 mb-2">Motif de l&apos;écart, si le montant compté est différent :</p>
                    <Input.TextArea rows={2} maxLength={300} onChange={(e) => { motif = e.target.value; }} />
                </div>
            ),
            okText: 'Clôturer', cancelText: 'Annuler',
            onOk: async () => {
                try {
                    await fermerCaisse(caisse.id, { solde_physique: solde, motif_ecart: motif });
                    message.success('Caisse clôturée.');
                    await chargerCaisse();
                } catch (e) {
                    message.error(formatApiError(e, "La caisse n'a pas pu être clôturée."), 6);
                    throw e; // la fenêtre reste ouverte : le motif demandé peut être saisi
                }
            },
        });
    };

    const aEncaisser = patients.filter((p) => Number(p.montant_restant_total ?? p.montant_restant ?? 0) > 0);

    return (
        <DashBoard linkList={receptionistNavLink} requiredRole="RECEPTIONIST" requiredFunctionalService="CAISSE">
            <div className="p-6 bg-gray-50 min-h-screen">
                <div className="flex items-center justify-between mb-4 gap-3 flex-wrap">
                    <h1 className="text-2xl font-bold text-gray-800 flex items-center gap-2">
                        <Wallet className="w-7 h-7 text-primary-end" /> Encaissement
                    </h1>
                    <Button icon={<RefreshCw className="w-4 h-4" />} onClick={() => { chargerCaisse(); chargerPatients(); }}>
                        Actualiser
                    </Button>
                </div>

                {mode === 'caisse' ? (
                    <p className="bg-white rounded-xl border border-gray-200 p-5 text-gray-600">
                        Dans cet établissement, les patients paient à la caisse : l&apos;accueil n&apos;encaisse pas.
                    </p>
                ) : (
                    <>
                        <div className="bg-white rounded-xl border border-gray-200 p-5 mb-5 flex items-center justify-between gap-3 flex-wrap">
                            {caisse === undefined ? (
                                <span className="text-gray-500">Vérification de la caisse…</span>
                            ) : caisse ? (
                                <span className="text-gray-700">
                                    Caisse ouverte {caisse.perimee ? '(de la veille : à clôturer avant d’encaisser)' : 'pour aujourd’hui'}
                                    {' '}— encaissé : {Number(caisse.solde_theorique || 0).toLocaleString('fr-FR')} FCFA
                                </span>
                            ) : (
                                <span className="text-gray-700">Aucune caisse ouverte : ouvrez la caisse du jour pour encaisser.</span>
                            )}
                            {caisse ? (
                                <Button icon={<Lock className="w-4 h-4" />} onClick={cloturer} disabled={action}>Clôturer la caisse</Button>
                            ) : caisse === null ? (
                                <Button type="primary" icon={<Unlock className="w-4 h-4" />} onClick={ouvrir} loading={action}>
                                    Ouvrir la caisse du jour
                                </Button>
                            ) : null}
                        </div>
                        <PatientsList patientsList={aEncaisser} chargement={premierChargement}
                            onRefresh={() => { chargerCaisse(); chargerPatients(); }} />
                    </>
                )}
            </div>
        </DashBoard>
    );
}

export default Encaissement;
