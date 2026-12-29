import { useEffect, useState } from 'react';
import dayjs from 'dayjs';
import { Alert, Button, DatePicker, Popconfirm, Space, Statistic, Table, Tag, message } from 'antd';
import { Calculator, CheckCircle2, Wallet } from 'lucide-react';
import { RhPageCadre } from './RhPageCadre.jsx';
import { calculerPaie, formaterFcfa, getFichesPaie, validerFichePaie } from '../../services/rhApi.js';
import { formatApiError } from '../../Utils/formatApiError.js';
import { getPersonnelPosteLabel } from '../../Utils/personnelUtils.js';

/** Paie du mois : calcul depuis les contrats, primes et congés sans solde ; validation fiche par fiche. */
export function RhPaiePage() {
    const [mois, setMois] = useState(dayjs());
    const [fiches, setFiches] = useState([]);
    const [chargement, setChargement] = useState(false);
    const [erreur, setErreur] = useState('');
    const periode = mois.format('YYYY-MM');

    const charger = async () => {
        setChargement(true);
        try {
            setFiches(await getFichesPaie({ periode }));
            setErreur('');
        } catch (e) {
            setErreur(formatApiError(e, 'Impossible de charger la paie.'));
        } finally {
            setChargement(false);
        }
    };
    useEffect(() => { charger(); }, [periode]);

    const calculer = async () => {
        setChargement(true);
        try {
            const r = await calculerPaie(periode);
            message.success(`Paie de ${mois.format('MMMM YYYY')} : ${r.creees} fiche(s) créée(s), ${r.recalculees} recalculée(s), ${r.deja_validees} déjà validée(s).`);
            setFiches(r.fiches || []);
        } catch (e) {
            message.error(formatApiError(e, "La paie n'a pas été calculée."));
        } finally {
            setChargement(false);
        }
    };
    const valider = async (fiche) => {
        try {
            await validerFichePaie(fiche.id);
            message.success(`Fiche de ${fiche.agent?.prenom || ''} ${fiche.agent?.nom || ''} validée.`);
            charger();
        } catch (e) {
            message.error(formatApiError(e));
        }
    };
    const total = (champ) => fiches.reduce((s, f) => s + Number(f[champ] || 0), 0);

    return (
        <RhPageCadre titre="Paie" icone={Wallet}
            explication="Le calcul prend le salaire de base du contrat (au prorata des jours sous contrat), ajoute les primes du mois, retient les congés sans solde et la cotisation sociale salariale (4,2 %, plafonnée). Une fiche validée ne se recalcule plus. L'impôt sur le revenu et l'envoi à la comptabilité financière restent à faire."
            actions={(
                <Space>
                    <DatePicker picker="month" value={mois} onChange={(v) => v && setMois(v)} format="MMMM YYYY" allowClear={false} />
                    <Popconfirm title={`Calculer la paie de ${mois.format('MMMM YYYY')} ?`} description="Les brouillons sont recalculés, les fiches validées ne changent pas."
                        okText="Calculer" cancelText="Annuler" onConfirm={calculer}>
                        <Button type="primary" icon={<Calculator className="w-4 h-4" />}>Calculer la paie</Button>
                    </Popconfirm>
                </Space>
            )}>
            {erreur && <Alert type="error" showIcon message={erreur} className="mb-4" />}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
                {[['Fiches', fiches.length], ['Masse brute', formaterFcfa(total('salaire_brut'))],
                    ['Cotisations', formaterFcfa(total('cotisation_sociale'))], ['Net à payer', formaterFcfa(total('net_a_payer'))]]
                    .map(([titre, valeur]) => (
                        <div key={titre} className="bg-white rounded-xl shadow-sm p-4 border border-gray-100">
                            <Statistic title={titre} value={valeur} />
                        </div>
                    ))}
            </div>
            <Table rowKey="id" loading={chargement} dataSource={fiches} pagination={{ pageSize: 15 }}
                locale={{ emptyText: 'Aucune fiche pour ce mois : cliquez sur « Calculer la paie ».' }}
                expandable={{ expandedRowRender: (f) => (
                    <ul className="text-sm max-w-xl">
                        {(f.lignes || []).map((l) => (
                            <li key={l.libelle} className="flex justify-between border-b border-gray-100 py-1">
                                <span>{l.libelle}</span><span>{formaterFcfa(l.montant)}</span>
                            </li>
                        ))}
                    </ul>
                ) }}
                columns={[
                    { title: 'Agent', render: (_, f) => <span className="font-medium">{f.agent ? `${f.agent.nom} ${f.agent.prenom}` : '—'}</span> },
                    { title: 'Poste', render: (_, f) => getPersonnelPosteLabel(f.agent?.poste) },
                    { title: 'Base', dataIndex: 'salaire_base', render: formaterFcfa },
                    { title: 'Primes', dataIndex: 'total_primes', render: formaterFcfa },
                    { title: 'Retenues', render: (_, f) => formaterFcfa(Number(f.retenue_absences) + Number(f.cotisation_sociale)) },
                    { title: 'Net à payer', dataIndex: 'net_a_payer', render: (m) => <strong>{formaterFcfa(m)}</strong> },
                    { title: 'Statut', render: (_, f) => <Tag color={f.statut === 'VALIDEE' ? 'green' : 'gold'}>{f.statut_libelle}</Tag> },
                    { title: '', render: (_, f) => f.statut === 'BROUILLON' && (
                        <Button size="small" icon={<CheckCircle2 className="w-4 h-4" />} onClick={() => valider(f)}>Valider</Button>) },
                ]} />
        </RhPageCadre>
    );
}

export default RhPaiePage;
