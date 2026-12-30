/**
 * Grand livre : les mêmes écritures que les journaux, regroupées par compte, avec le solde de chacun.
 */
import { useState, useEffect } from 'react';
import { BookOpenCheck } from 'lucide-react';
import { message, Spin, Tag, DatePicker, Select, Table, Button, Card } from 'antd';
import { FaPrint } from 'react-icons/fa';
import AccountantLayout from '../AccountantLayout.jsx';
import AccountantPageHeader from '../AccountantPageHeader.jsx';
import { ACCOUNTANT_COLORS, accountantCardStyle, formatFcfa } from '../accountantTheme.js';
import { trouverExerciceActif } from '../Exercices/exerciceActif';
import { getComptesUtilises, getExercices, getGrandLivre, getGrandLivreGlobal } from '../../../services/accountantApi.js';
import { APP_NAME } from '../../../constants/branding.js';

const TOUS_LES_COMPTES = '__tous__';
const { RangePicker } = DatePicker;

export function GrandLivrePage() {
    const [exercices, setExercices] = useState([]);
    const [exerciceChoisi, setExerciceChoisi] = useState(undefined);
    const [grandLivreLoading, setGrandLivreLoading] = useState(false);
    const [selectedCompte, setSelectedCompte] = useState(null);
    const [comptes, setComptes] = useState([]);
    const [grandLivreData, setGrandLivreData] = useState([]);   // flat list for table
    const [grandLivreComptes, setGrandLivreComptes] = useState([]); // grouped by compte for print
    const [grandLivreDateRange, setGrandLivreDateRange] = useState(null);

    const loadComptes = async () => {
        try {
            // Only load accounts that have actual movements — not all 60 plan accounts
            const data = await getComptesUtilises();
            setComptes(Array.isArray(data) ? data : []);
        } catch (error) {
            console.error('Error loading comptes:', error);
        }
    };

    const loadGrandLivre = async () => {
        setGrandLivreLoading(true);
        try {
            const filters = { exercice: exerciceChoisi };
            if (grandLivreDateRange) {
                filters.date_debut = grandLivreDateRange[0].format('YYYY-MM-DD');
                filters.date_fin   = grandLivreDateRange[1].format('YYYY-MM-DD');
            }

            if (!selectedCompte) {
                // "Tous les comptes" — fetch all movements from all accounts
                const response = await getGrandLivreGlobal(filters);
                setGrandLivreData(response?.mouvements || []);
                setGrandLivreComptes(response?.comptes || []);
            } else {
                // Single account
                const response = await getGrandLivre(selectedCompte.id, filters);
                setGrandLivreData(response?.mouvements || []);
                // Build single-compte structure for print
                setGrandLivreComptes([{
                    numero_compte: selectedCompte.numero_compte,
                    libelle_compte: selectedCompte.libelle,
                    classe: selectedCompte.classe,
                    total_debit: response?.total_debit || 0,
                    total_credit: response?.total_credit || 0,
                    solde_final: response?.solde_final || 0,
                    mouvements: response?.mouvements || [],
                }]);
            }
        } catch (error) {
            console.error('Error loading grand livre:', error);
            message.error('Erreur lors du chargement du grand livre');
        } finally {
            setGrandLivreLoading(false);
        }
    };

    useEffect(() => {
        loadComptes();
        getExercices().then((res) => {
            const liste = res?.results || res || [];
            setExercices(liste);
            setExerciceChoisi(trouverExerciceActif(liste)?.id);
        }).catch(() => message.error('Impossible de charger les exercices.'));
    }, []);

    // Reload grand livre when selected compte or date range changes
    useEffect(() => {
        if (exerciceChoisi) loadGrandLivre();
    }, [selectedCompte, grandLivreDateRange, exerciceChoisi]);

    const formatCurrency = (v) => `${new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 }).format(v)} FCFA`;
    const formatDate = (d) => (d ? new Date(d).toLocaleDateString('fr-FR') : '—');

    // --- Print Grand Livre ---
    const printGrandLivre = () => {
        const titre = selectedCompte
            ? `${selectedCompte.numero_compte} — ${selectedCompte.libelle}`
            : 'Grand Livre Général — Tous les comptes';

        // Couleurs par classe SYSCOHADA
        const classeColors = {
            '1': { bg: '#1e3a5f', text: '#fff', label: 'Classe 1 — Capitaux' },
            '2': { bg: '#1a5276', text: '#fff', label: 'Classe 2 — Immobilisations' },
            '3': { bg: '#1a6b4a', text: '#fff', label: 'Classe 3 — Stocks' },
            '4': { bg: '#6e2f8a', text: '#fff', label: 'Classe 4 — Tiers' },
            '5': { bg: '#1a5276', text: '#fff', label: 'Classe 5 — Trésorerie' },
            '6': { bg: '#922b21', text: '#fff', label: 'Classe 6 — Charges' },
            '7': { bg: '#1e8449', text: '#fff', label: 'Classe 7 — Produits' },
        };

        const fmtNum = (v) => parseFloat(v || 0).toLocaleString('fr-FR', { minimumFractionDigits: 0 });
        const fmtDate = (d) => d ? new Date(d).toLocaleDateString('fr-FR') : '';

        let currentClasse = null;
        const sections = grandLivreComptes.map(c => {
            const color = classeColors[c.classe] || { bg: '#2c3e50', text: '#fff' };
            let classeHeader = '';
            if (c.classe !== currentClasse) {
                currentClasse = c.classe;
                classeHeader = `
                    <tr>
                        <td colspan="6" style="background:${color.bg};color:${color.text};font-weight:bold;font-size:13px;padding:10px 12px;letter-spacing:0.05em;text-transform:uppercase;">
                            ${color.label || `Classe ${c.classe}`}
                        </td>
                    </tr>`;
            }

            const compteHeader = `
                <tr style="background:#f0f4f8;border-left:4px solid ${color.bg};">
                    <td colspan="6" style="padding:8px 12px;font-weight:bold;color:${color.bg};font-size:12px;">
                        ${c.numero_compte} — ${c.libelle_compte}
                        &nbsp;&nbsp;|&nbsp;&nbsp;
                        Débit: <span style="color:#1a5276">${fmtNum(c.total_debit)} FCFA</span>
                        &nbsp;&nbsp;Crédit: <span style="color:#1e8449">${fmtNum(c.total_credit)} FCFA</span>
                        &nbsp;&nbsp;Solde: <span style="color:${parseFloat(c.solde_final) >= 0 ? '#1a5276' : '#922b21'};font-weight:bold">
                            ${fmtNum(Math.abs(c.solde_final))} FCFA ${parseFloat(c.solde_final) >= 0 ? 'D' : 'C'}
                        </span>
                    </td>
                </tr>`;

            let mouvRows = '';
            if (c.mouvements && c.mouvements.length > 0) {
                mouvRows = c.mouvements.map((m, i) => `
                    <tr style="background:${i % 2 === 0 ? '#fff' : '#f9fbfc'};">
                        <td style="padding:5px 10px;color:#555">${fmtDate(m.date)}</td>
                        <td style="padding:5px 10px;color:#1a5276;font-weight:500">${m.numero_ecriture || ''}</td>
                        <td style="padding:5px 10px;text-align:center"><span style="background:#e8f4fd;color:#1a5276;padding:2px 6px;border-radius:4px;font-size:11px">${m.journal || ''}</span></td>
                        <td style="padding:5px 10px;color:#333">${m.libelle || ''}</td>
                        <td style="padding:5px 10px;text-align:right;color:#1a5276;font-weight:bold">${parseFloat(m.debit || 0) > 0 ? fmtNum(m.debit) : ''}</td>
                        <td style="padding:5px 10px;text-align:right;color:#1e8449;font-weight:bold">${parseFloat(m.credit || 0) > 0 ? fmtNum(m.credit) : ''}</td>
                    </tr>`).join('');
            } else {
                mouvRows = `<tr><td colspan="6" style="padding:5px 10px;color:#aaa;font-style:italic;text-align:center">Aucun mouvement</td></tr>`;
            }

            const separateur = `<tr><td colspan="6" style="height:6px;background:#e8edf5;"></td></tr>`;

            return classeHeader + compteHeader + mouvRows + separateur;
        }).join('');

        const html = `<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Grand Livre — ${APP_NAME}</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: Arial, sans-serif; font-size: 11px; color: #333; padding: 20px; }
        .header { text-align: center; border-bottom: 3px double #1e3a5f; padding-bottom: 12px; margin-bottom: 16px; }
        .header h1 { font-size: 18px; color: #1e3a5f; text-transform: uppercase; letter-spacing: 0.1em; }
        .header h2 { font-size: 13px; color: #555; margin-top: 4px; }
        .header p { font-size: 11px; color: #888; margin-top: 4px; }
        table { width: 100%; border-collapse: collapse; }
        thead th { background: #2c3e50; color: #fff; padding: 7px 10px; text-align: left; font-size: 11px; }
        thead th:nth-child(5), thead th:nth-child(6) { text-align: right; }
        @media print { body { padding: 10px; } button { display: none; } }
    </style>
</head>
<body>
    <div class="header">
        <h1>${APP_NAME}</h1>
        <h2>GRAND LIVRE COMPTABLE — ${titre}</h2>
        <p>Édité le ${new Date().toLocaleDateString('fr-FR')} à ${new Date().toLocaleTimeString('fr-FR')}</p>
    </div>
    <table>
        <thead>
            <tr>
                <th style="width:90px">Date</th>
                <th style="width:120px">N° Écriture</th>
                <th style="width:60px">Journal</th>
                <th>Libellé</th>
                <th style="width:110px;text-align:right">Débit (FCFA)</th>
                <th style="width:110px;text-align:right">Crédit (FCFA)</th>
            </tr>
        </thead>
        <tbody>
            ${sections}
        </tbody>
    </table>
    <script>window.onload = () => setTimeout(() => window.print(), 500);</script>
</body>
</html>`;

        const w = window.open('', '_blank');
        w.document.write(html);
        w.document.close();
    };

    // Grand Livre totals — backend returns 'debit' and 'credit' fields
    const grandLivreTotalDebit = grandLivreData.reduce((sum, m) => sum + parseFloat(m.debit || 0), 0);
    const grandLivreTotalCredit = grandLivreData.reduce((sum, m) => sum + parseFloat(m.credit || 0), 0);

    // Grand Livre columns — add "Compte" column when showing all accounts
    const grandLivreColumns = [
        ...(selectedCompte ? [] : [{
            title: 'Compte',
            key: 'compte',
            width: 180,
            render: (_, record) => (
                <span className="font-bold text-indigo-700">
                    {record.numero_compte} — {record.libelle_compte}
                </span>
            ),
        }]),
        {
            title: 'Date',
            dataIndex: 'date',
            key: 'date',
            render: (date) => formatDate(date),
            width: 110,
        },
        {
            title: 'N° Écriture',
            dataIndex: 'numero_ecriture',
            key: 'numero_ecriture',
            render: (text) => <span className="font-medium text-indigo-600">{text}</span>,
        },
        {
            title: 'Journal',
            dataIndex: 'journal',
            key: 'journal',
            width: 70,
            render: (code) => <Tag color="blue">{code}</Tag>,
        },
        {
            title: 'Libellé',
            dataIndex: 'libelle',
            key: 'libelle',
            ellipsis: true,
        },
        {
            title: 'Débit',
            dataIndex: 'debit',
            key: 'debit',
            align: 'right',
            render: (amount) => (
                parseFloat(amount || 0) > 0
                    ? <span className="font-bold text-blue-600">{formatCurrency(parseFloat(amount))}</span>
                    : <span className="text-gray-300">—</span>
            ),
        },
        {
            title: 'Crédit',
            dataIndex: 'credit',
            key: 'credit',
            align: 'right',
            render: (amount) => (
                parseFloat(amount || 0) > 0
                    ? <span className="font-bold text-green-600">{formatCurrency(parseFloat(amount))}</span>
                    : <span className="text-gray-300">—</span>
            ),
        },
        {
            title: 'Solde Cumulé',
            dataIndex: 'solde_cumule',
            key: 'solde_cumule',
            align: 'right',
            render: (solde) => {
                const val = parseFloat(solde || 0);
                return (
                    <span className={`font-bold ${val >= 0 ? 'text-blue-700' : 'text-red-600'}`}>
                        {formatCurrency(Math.abs(val))} {val >= 0 ? 'D' : 'C'}
                    </span>
                );
            },
        },
    ];

    return (
        <AccountantLayout>
            <AccountantPageHeader
                title="Grand livre"
                subtitle="Les écritures des journaux regroupées par compte : tout ce qui est entré, sorti, et le solde"
                icon={BookOpenCheck}
            />
            <Card style={accountantCardStyle}>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center', marginBottom: 16 }}>
                    <Select
                        style={{ width: 150 }}
                        aria-label="Exercice"
                        value={exerciceChoisi}
                        onChange={setExerciceChoisi}
                        options={exercices.map((e) => ({ value: e.id, label: `Exercice ${e.annee}` }))}
                    />
                    <Select
                        showSearch
                        optionFilterProp="label"
                        style={{ width: 280 }}
                        value={selectedCompte?.id ?? TOUS_LES_COMPTES}
                        onChange={(valeur) => {
                            const compte = comptes.find(c => c.id === valeur);
                            setSelectedCompte(compte || null);
                        }}
                        options={[
                            { value: TOUS_LES_COMPTES, label: 'Tous les comptes' },
                            ...comptes.map(c => ({ value: c.id, label: `${c.numero_compte} – ${c.libelle}` }))
                        ]}
                    />
                    <RangePicker
                        onChange={(dates) => setGrandLivreDateRange(dates)}
                        format="DD/MM/YYYY"
                        placeholder={['Date début', 'Date fin']}
                    />
                    <span style={{ color: ACCOUNTANT_COLORS.slate500, fontSize: 13 }}>
                        {grandLivreData.length} mouvement(s)
                    </span>
                    <div style={{ marginLeft: 'auto' }}>
                        <Button icon={<FaPrint />} onClick={printGrandLivre}
                                disabled={grandLivreData.length === 0}>
                            Imprimer le grand livre
                        </Button>
                    </div>
                </div>
                {grandLivreLoading ? (
                    <div className="flex items-center justify-center h-[200px]">
                        <Spin size="large" />
                    </div>
                ) : (
                    <Table
                        columns={grandLivreColumns}
                        dataSource={grandLivreData}
                        rowKey={(r, i) => `${r.numero_ecriture}-${i}`}
                        size="middle"
                        scroll={{ x: 1000 }}
                        locale={{ emptyText: 'Aucun mouvement sur cette période' }}
                        pagination={false}
                        summary={() => (
                            <Table.Summary fixed>
                                <Table.Summary.Row style={{ fontWeight: 700, background: ACCOUNTANT_COLORS.background }}>
                                    <Table.Summary.Cell index={0} colSpan={grandLivreColumns.length - 3}>Totaux</Table.Summary.Cell>
                                    <Table.Summary.Cell index={grandLivreColumns.length - 3} align="right">{formatFcfa(grandLivreTotalDebit)}</Table.Summary.Cell>
                                    <Table.Summary.Cell index={grandLivreColumns.length - 2} align="right">{formatFcfa(grandLivreTotalCredit)}</Table.Summary.Cell>
                                    <Table.Summary.Cell index={grandLivreColumns.length - 1}></Table.Summary.Cell>
                                </Table.Summary.Row>
                            </Table.Summary>
                        )}
                    />
                )}
            </Card>
        </AccountantLayout>
    );
}

export default GrandLivrePage;
