/**
 * Page des écritures comptables
 * Affiche toutes les écritures comptables avec filtrage par journal
 */
import { useState, useEffect } from "react";
import { trouverExerciceActif } from '../Exercices/exerciceActif';
import AccountantLayout from "../AccountantLayout.jsx";
import AccountantPageHeader from "../AccountantPageHeader.jsx";
import { BookOpen } from "lucide-react";
import { message, Spin, Tag, DatePicker, Select, Table, Modal, Tooltip, Tabs, Input, Alert, Button, Card } from "antd";
import { EyeOutlined, RollbackOutlined, ReloadOutlined, LockOutlined } from "@ant-design/icons";
import { ACCOUNTANT_COLORS, accountantCardStyle, formatFcfa } from "../accountantTheme.js";
import {
    getEcritures,
    getEcrituresStatistiques,
    getExercices,
    getJournaux,
    getGrandLivre,
    getGrandLivreGlobal,
    getComptesUtilises,
    contrePasserEcriture,
    getControleContinuite
} from "../../../services/accountantApi.js";
import {
    FaFileAlt,
    FaBook,
    FaFilter,
    FaBalanceScale,
    FaUndoAlt,
    FaListOl,
    FaCheckCircle,
    FaExclamationTriangle
} from "react-icons/fa";
import dayjs from 'dayjs';
import { FaPrint, FaFileCsv } from "react-icons/fa";
import { APP_NAME } from '../../../constants/branding.js';

const TOUS_LES_JOURNAUX = '__tous__';

// Plus récente d'abord : date comptable, puis heure de validation, puis ordre de création.
const plusRecenteDAbord = (a, b) =>
    (b.date_ecriture || '').localeCompare(a.date_ecriture || '')
    || (b.date_validation || '').localeCompare(a.date_validation || '')
    || (b.id || 0) - (a.id || 0);

const { RangePicker } = DatePicker;

export function EcrituresComptablesPage({ defaultTab = "journal" }) {
    const [isLoading, setIsLoading] = useState(true);
    const [ecritures, setEcritures] = useState([]);
    const [journaux, setJournaux] = useState([]);
    const [stats, setStats] = useState(null);
    // Autour du 1er janvier, les écritures de l'exercice écoulé restent à finir avant sa clôture.
    const [exercices, setExercices] = useState([]);
    const [exerciceChoisi, setExerciceChoisi] = useState(undefined);
    const [selectedJournal, setSelectedJournal] = useState(null);
    const [dateRange, setDateRange] = useState(null);

    // Grand Livre state
    const [grandLivreLoading, setGrandLivreLoading] = useState(false);
    const [selectedCompte, setSelectedCompte] = useState(null);
    const [comptes, setComptes] = useState([]);
    const [grandLivreData, setGrandLivreData] = useState([]);   // flat list for table
    const [grandLivreComptes, setGrandLivreComptes] = useState([]); // grouped by compte for print
    const [grandLivreDateRange, setGrandLivreDateRange] = useState(null);

    // Modal state
    const [isModalVisible, setIsModalVisible] = useState(false);
    const [selectedEcriture, setSelectedEcriture] = useState(null);

    // Contre-passation (feuille de route 1.4) : écriture visée, motif saisi
    const [contrePassationCible, setContrePassationCible] = useState(null);
    const [motifContrePassation, setMotifContrePassation] = useState('');
    const [contrePassationEnCours, setContrePassationEnCours] = useState(false);
    const [erreurContrePassation, setErreurContrePassation] = useState(null);

    // Contrôle de continuité de la numérotation (feuille de route 1.3)
    const [continuite, setContinuite] = useState(null);
    const [continuiteLoading, setContinuiteLoading] = useState(false);

    const LONGUEUR_MIN_MOTIF = 5;

    const loadData = async () => {
        setIsLoading(true);
        try {
            const [ecrituresData, journauxData, statsData] = await Promise.all([
                getEcritures(exerciceChoisi),
                getJournaux(),
                getEcrituresStatistiques(exerciceChoisi)
            ]);

            setEcritures(ecrituresData.results || ecrituresData || []);
            setJournaux(journauxData.results || journauxData || []);
            setStats(statsData);
        } catch (error) {
            console.error('Error loading data:', error);
            message.error('Erreur lors du chargement des données');
        } finally {
            setIsLoading(false);
        }
        loadContinuite();
    };

    const loadContinuite = async () => {
        setContinuiteLoading(true);
        try {
            setContinuite(await getControleContinuite());
        } catch (error) {
            console.error('Error loading continuité:', error);
            message.error('Erreur lors du contrôle de continuité');
        } finally {
            setContinuiteLoading(false);
        }
    };

    // Une écriture se contre-passe si elle est validée, pas encore annulée,
    // et n'est pas elle-même une contre-passation.
    const peutEtreContrePassee = (e) =>
        e && e.statut === 'validee' && !e.est_contre_passee && !e.contre_passation_de;

    const ouvrirContrePassation = (ecriture) => {
        setContrePassationCible(ecriture);
        setMotifContrePassation('');
        setErreurContrePassation(null);
    };

    const fermerContrePassation = () => {
        if (contrePassationEnCours) return;
        setContrePassationCible(null);
        setErreurContrePassation(null);
    };

    const confirmerContrePassation = async () => {
        if (motifContrePassation.trim().length < LONGUEUR_MIN_MOTIF) {
            setErreurContrePassation(`Le motif est obligatoire (${LONGUEUR_MIN_MOTIF} caractères au moins).`);
            return;
        }
        setContrePassationEnCours(true);
        setErreurContrePassation(null);
        try {
            const inverse = await contrePasserEcriture(contrePassationCible.id, motifContrePassation.trim());
            message.success(
                `Écriture ${contrePassationCible.reference} contre-passée par ${inverse.reference}.`
            );
            setContrePassationCible(null);
            setIsModalVisible(false);
            await loadData();
        } catch (error) {
            setErreurContrePassation(
                error?.response?.data?.error || "La contre-passation n'a pas pu être enregistrée."
            );
        } finally {
            setContrePassationEnCours(false);
        }
    };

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
            const filters = {};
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

    // Load comptes on mount
    useEffect(() => {
        loadComptes();
        getExercices().then((res) => {
            const liste = res?.results || res || [];
            setExercices(liste);
            setExerciceChoisi((choix) => choix ?? trouverExerciceActif(liste)?.id);
        }).catch(() => setExercices([]));
    }, []);

    useEffect(() => {
        loadData();
    }, [exerciceChoisi]);

    // Reload grand livre when selected compte or date range changes
    useEffect(() => {
        loadGrandLivre();
    }, [selectedCompte, grandLivreDateRange]);    const formatCurrency = (amount) => {
        return new Intl.NumberFormat('fr-FR', {
            minimumFractionDigits: 0,
            maximumFractionDigits: 0
        }).format(amount) + ' FCFA';
    };

    const formatDate = (dateString) => {
        if (!dateString) return 'N/A';
        return new Date(dateString).toLocaleDateString('fr-FR', {
            day: '2-digit',
            month: '2-digit',
            year: 'numeric'
        });
    };

    const openDetailsModal = (ecriture) => {
        setSelectedEcriture(ecriture);
        setIsModalVisible(true);
    };

    // --- CSV Export ---
    const exportJournalCSV = () => {
        const rows = [
            ['N° Écriture', 'Date', 'Journal', 'Libellé', 'Pièce', 'Débit', 'Crédit', 'Équilibré']
        ];
        filteredEcritures.forEach(e => {
            const eq = e.is_equilibree ?? (Math.abs(parseFloat(e.total_debit||0) - parseFloat(e.total_credit||0)) < 0.01);
            rows.push([
                e.numero_ecriture, formatDate(e.date_ecriture),
                e.journal_libelle || e.journal, e.libelle,
                e.piece_justificative || '',
                parseFloat(e.total_debit||0).toFixed(0),
                parseFloat(e.total_credit||0).toFixed(0),
                eq ? 'Oui' : 'Non'
            ]);
        });
        const csv = rows.map(r => r.map(v => `"${String(v).replace(/"/g,'""')}"`).join(';')).join('\n');
        const blob = new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8;' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a'); a.href = url;
        a.download = `journal_comptable_${dayjs().format('YYYY-MM-DD')}.csv`;
        a.click(); URL.revokeObjectURL(url);
    };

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

    // Filter écritures
    const filteredEcritures = ecritures.filter(e => {
        // La liste porte le code du journal (journal_code), le filtre aussi.
        if (selectedJournal && (e.journal_code || e.journal) !== selectedJournal) return false;
        if (dateRange) {
            const ecritureDate = dayjs(e.date_ecriture);
            if (ecritureDate.isBefore(dateRange[0], 'day') || ecritureDate.isAfter(dateRange[1], 'day')) {
                return false;
            }
        }
        return true;
    }).sort(plusRecenteDAbord);

    // Calculate totals
    const totalDebit = filteredEcritures.reduce((sum, e) => sum + parseFloat(e.total_debit || 0), 0);
    const totalCredit = filteredEcritures.reduce((sum, e) => sum + parseFloat(e.total_credit || 0), 0);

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

    // Table columns
    const columns = [
        {
            // Numéro de l'écriture dans son journal (F2) : distinct du justificatif (quittance…).
            title: (
                <Tooltip title="Numéro de l’écriture dans son journal : continu par journal et par exercice, attribué à la validation">
                    N° de pièce
                </Tooltip>
            ),
            dataIndex: 'numero_piece',
            key: 'numero_piece',
            width: 150,
            render: (numero, record) => numero ? (
                <span style={{ fontWeight: 600, color: ACCOUNTANT_COLORS.brandNavy, whiteSpace: 'nowrap' }}>
                    {numero}
                </span>
            ) : (
                <Tag>{record.statut === 'brouillon' ? 'Brouillon' : '—'}</Tag>
            )
        },
        {
            title: 'Date',
            dataIndex: 'date_ecriture',
            key: 'date_ecriture',
            width: 100,
            render: (date) => formatDate(date)
        },
        {
            title: 'Journal',
            dataIndex: 'journal_code',
            key: 'journal',
            width: 80,
            align: 'center',
            render: (code, record) => {
                const value = code || record.journal_detail?.code || record.journal;
                if (!value) return <span className="text-gray-300">—</span>;
                return (
                <Tag color={
                    value === 'JC' ? 'green' :
                        value === 'JB' ? 'blue' :
                            value === 'JMM' ? 'purple' :
                                value === 'JOD' ? 'orange' : 'gray'
                }>
                    {value}
                </Tag>
                );
            }
        },
        {
            title: 'Libellé',
            dataIndex: 'libelle',
            key: 'libelle',
            ellipsis: { showTitle: false },
            render: (libelle, record) => (
                <Tooltip placement="topLeft" title={libelle}>
                    {record.est_contre_passee && <Tag color="red">Contre-passée</Tag>}
                    {record.contre_passation_de && <Tag color="orange">Contre-passation</Tag>}
                    {libelle}
                </Tooltip>
            ),
        },
        {
            // Document d'origine de l'écriture (quittance QT-…, facture, ordre de paiement…).
            title: (
                <Tooltip title="Document d’origine de l’écriture : quittance, facture, ordre de paiement…">
                    Justificatif
                </Tooltip>
            ),
            dataIndex: 'piece_justificative',
            key: 'piece_justificative',
            width: 140,
            render: (piece) => piece
                ? <span style={{ color: ACCOUNTANT_COLORS.slate500, whiteSpace: 'nowrap' }}>{piece}</span>
                : <span className="text-gray-300">—</span>
        },
        {
            title: 'Débit',
            dataIndex: 'total_debit',
            key: 'total_debit',
            width: 125,
            align: 'right',
            render: (amount) => (
                <span style={{ fontWeight: 600, whiteSpace: 'nowrap' }}>{formatFcfa(parseFloat(amount || 0))}</span>
            ),
        },
        {
            title: 'Crédit',
            dataIndex: 'total_credit',
            key: 'total_credit',
            width: 125,
            align: 'right',
            render: (amount) => (
                <span style={{ fontWeight: 600, whiteSpace: 'nowrap' }}>{formatFcfa(parseFloat(amount || 0))}</span>
            ),
        },
        {
            title: 'Actions',
            key: 'actions',
            width: 90,
            align: 'center',
            render: (_, record) => (
                <div style={{ display: 'flex', gap: 6, justifyContent: 'center' }}>
                    <Tooltip title="Voir le détail">
                        <Button size="small" icon={<EyeOutlined />} onClick={() => openDetailsModal(record)} />
                    </Tooltip>
                    {peutEtreContrePassee(record) && (
                        <Tooltip title="Contre-passer (annuler par une écriture inverse)">
                            <Button size="small" danger icon={<RollbackOutlined />}
                                    onClick={() => ouvrirContrePassation(record)} />
                        </Tooltip>
                    )}
                </div>
            ),
        }
    ];

    // Contrôle de continuité : une ligne par série (journal, exercice)
    const continuiteColumns = [
        {
            title: 'Journal',
            key: 'journal',
            render: (_, s) => <span><Tag>{s.journal_code}</Tag>{s.journal_libelle}</span>
        },
        { title: 'Exercice', dataIndex: 'exercice', key: 'exercice', align: 'center' },
        {
            title: 'Série',
            key: 'serie',
            render: (_, s) => s.premier_numero
                ? <span className="whitespace-nowrap">{s.premier_numero} → {s.dernier_numero}</span>
                : '—'
        },
        { title: 'Numéros attribués', dataIndex: 'nombre_attribues', key: 'nombre_attribues', align: 'center' },
        { title: 'Pièces présentes', dataIndex: 'nombre_presents', key: 'nombre_presents', align: 'center' },
        {
            title: 'Résultat',
            key: 'resultat',
            render: (_, s) => s.conforme
                ? <Tag color="green"><FaCheckCircle className="inline mr-1" />Aucune rupture</Tag>
                : (
                    <div>
                        <Tag color="red"><FaExclamationTriangle className="inline mr-1" />
                            {s.manquants.length} numéro(s) manquant(s)
                        </Tag>
                        <div className="mt-1 text-red-700 text-sm font-medium">{s.manquants.join(', ')}</div>
                    </div>
                )
        },
    ];

    // Une carte de statistique, au style des autres pages du comptable.
    const Indicateur = ({ titre, valeur, couleur }) => (
        <Card style={accountantCardStyle} styles={{ body: { padding: '14px 18px' } }}>
            <div style={{ fontSize: 12, color: ACCOUNTANT_COLORS.slate500 }}>{titre}</div>
            <div style={{ fontSize: 22, fontWeight: 700, color: couleur || ACCOUNTANT_COLORS.brandNavy }}>{valeur}</div>
        </Card>
    );

    const barreFiltres = (contenu, actions) => (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center',
                      justifyContent: 'space-between', marginBottom: 16 }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center' }}>{contenu}</div>
            <div style={{ display: 'flex', gap: 8 }}>{actions}</div>
        </div>
    );

    return (
        <AccountantLayout>
            <div>
                <AccountantPageHeader
                    title="Journaux & Écritures"
                    subtitle="Journal des écritures comptables en partie double, grand livre et contrôle de la numérotation"
                    icon={BookOpen}
                />

                {/* Indicateurs */}
                <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-5">
                    <Indicateur titre="Écritures de l’exercice" valeur={stats?.total ?? 0} />
                    <Indicateur titre="Validées" valeur={stats?.validees ?? 0} couleur={ACCOUNTANT_COLORS.accentGreen} />
                    <Indicateur titre="Total débit (sélection)" valeur={formatFcfa(totalDebit)} />
                    <Indicateur titre="Total crédit (sélection)" valeur={formatFcfa(totalCredit)} />
                </div>

                <Card style={accountantCardStyle} styles={{ body: { padding: '8px 20px 20px' } }}>
                    <Tabs
                        defaultActiveKey={defaultTab}
                        items={[
                            {
                                key: 'journal',
                                label: <span className="flex items-center gap-2"><FaBook /> Journal comptable</span>,
                                children: (
                                    <>
                                        {barreFiltres(
                                            <>
                                                <FaFilter style={{ color: ACCOUNTANT_COLORS.slate500 }} />
                                                <Select
                                                    style={{ width: 150 }}
                                                    aria-label="Exercice"
                                                    value={exerciceChoisi}
                                                    onChange={setExerciceChoisi}
                                                    options={exercices.map(e => ({ value: e.id, label: `Exercice ${e.annee}` }))}
                                                />
                                                <Select
                                                    style={{ width: 240 }}
                                                    value={selectedJournal ?? TOUS_LES_JOURNAUX}
                                                    onChange={(valeur) =>
                                                        setSelectedJournal(valeur === TOUS_LES_JOURNAUX ? null : valeur)}
                                                    options={[
                                                        { value: TOUS_LES_JOURNAUX, label: 'Tous les journaux' },
                                                        ...journaux.map(j => ({ value: j.code, label: `${j.code} – ${j.libelle}` }))
                                                    ]}
                                                />
                                                <RangePicker
                                                    onChange={(dates) => setDateRange(dates)}
                                                    format="DD/MM/YYYY"
                                                    placeholder={['Date début', 'Date fin']}
                                                />
                                                <span style={{ color: ACCOUNTANT_COLORS.slate500, fontSize: 13 }}>
                                                    {filteredEcritures.length} écriture(s)
                                                </span>
                                            </>,
                                            <Button icon={<FaFileCsv />} onClick={exportJournalCSV}>Exporter CSV</Button>
                                        )}
                                        <Table
                                            columns={columns}
                                            dataSource={filteredEcritures}
                                            rowKey="id"
                                            loading={isLoading}
                                            size="middle"
                                            tableLayout="fixed"
                                            scroll={{ x: 900 }}
                                            pagination={{
                                                pageSize: 10,
                                                showTotal: (total, range) => `${range[0]}-${range[1]} sur ${total} écritures`
                                            }}
                                            summary={() => (
                                                <Table.Summary fixed>
                                                    <Table.Summary.Row style={{ fontWeight: 700, background: ACCOUNTANT_COLORS.background }}>
                                                        <Table.Summary.Cell index={0} colSpan={5}>Totaux</Table.Summary.Cell>
                                                        <Table.Summary.Cell index={5} align="right">{formatFcfa(totalDebit)}</Table.Summary.Cell>
                                                        <Table.Summary.Cell index={6} align="right">{formatFcfa(totalCredit)}</Table.Summary.Cell>
                                                        <Table.Summary.Cell index={7}></Table.Summary.Cell>
                                                    </Table.Summary.Row>
                                                </Table.Summary>
                                            )}
                                        />
                                    </>
                                )
                            },
                            {
                                key: 'grand_livre',
                                label: <span className="flex items-center gap-2"><FaBalanceScale /> Grand livre</span>,
                                children: (
                                    <>
                                        {barreFiltres(
                                            <>
                                                <Select
                                                    showSearch
                                                    optionFilterProp="label"
                                                    style={{ width: 280 }}
                                                    value={selectedCompte?.id ?? TOUS_LES_JOURNAUX}
                                                    onChange={(valeur) => {
                                                        const compte = comptes.find(c => c.id === valeur);
                                                        setSelectedCompte(compte || null);
                                                    }}
                                                    options={[
                                                        { value: TOUS_LES_JOURNAUX, label: 'Tous les comptes' },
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
                                            </>,
                                            <Button icon={<FaPrint />} onClick={printGrandLivre}
                                                    disabled={grandLivreData.length === 0}>
                                                Imprimer le grand livre
                                            </Button>
                                        )}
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
                                    </>
                                )
                            },
                            {
                                key: 'continuite',
                                label: (
                                    <span className="flex items-center gap-2">
                                        <FaListOl /> Contrôle de continuité
                                        {continuite && !continuite.conforme && (
                                            <Tag color="red" style={{ marginInlineEnd: 0 }}>{continuite.nombre_ruptures}</Tag>
                                        )}
                                    </span>
                                ),
                                children: (
                                    <>
                                        {barreFiltres(
                                            <span style={{ color: ACCOUNTANT_COLORS.slate500, fontSize: 13, maxWidth: 640 }}>
                                                Chaque journal numérote ses écritures sans trou ni doublon ; la série repart
                                                à 1 à chaque exercice. Un numéro manquant signale une pièce disparue.
                                            </span>,
                                            <Button icon={<ReloadOutlined />} onClick={loadContinuite} loading={continuiteLoading}>
                                                Relancer le contrôle
                                            </Button>
                                        )}
                                        {continuite && (
                                            <Alert
                                                style={{ marginBottom: 16 }}
                                                showIcon
                                                type={continuite.conforme ? 'success' : 'error'}
                                                message={continuite.conforme
                                                    ? 'Numérotation conforme : aucune rupture de séquence.'
                                                    : `Rupture de séquence : ${continuite.nombre_ruptures} numéro(s) manquant(s).`}
                                                description={continuite.ecritures_validees_sans_numero > 0
                                                    ? `${continuite.ecritures_validees_sans_numero} écriture(s) validée(s) sans numéro de pièce.`
                                                    : undefined}
                                            />
                                        )}
                                        <Table
                                            columns={continuiteColumns}
                                            dataSource={continuite?.series || []}
                                            rowKey={(s) => `${s.journal_code}-${s.exercice}`}
                                            loading={continuiteLoading}
                                            size="middle"
                                            scroll={{ x: 900 }}
                                            pagination={false}
                                            locale={{ emptyText: 'Aucune pièce numérotée pour le moment' }}
                                        />
                                    </>
                                )
                            }
                        ]}
                    />
                </Card>

                {/* Details Modal */}
                <Modal
                    title={
                        <div className="flex items-center gap-2">
                            <FaFileAlt className="text-indigo-500" />
                            <span>Détails de l'écriture</span>
                        </div>
                    }
                    open={isModalVisible}
                    onCancel={() => setIsModalVisible(false)}
                    footer={null}
                    width={700}
                >
                    {selectedEcriture && (
                        <div className="space-y-4">
                            {/* Header */}
                            <div className="text-white p-4 rounded-xl" style={{ background: ACCOUNTANT_COLORS.brandNavy }}>
                                <div className="flex justify-between items-center">
                                    <div>
                                        <p className="text-sm opacity-80">N° de pièce</p>
                                        <p className="text-xl font-bold">
                                            {selectedEcriture.numero_piece || 'Brouillon (sans numéro)'}
                                        </p>
                                        <p className="text-xs opacity-70">Référence interne : {selectedEcriture.numero_ecriture}</p>
                                    </div>
                                    <div className="text-right">
                                        <p className="text-sm opacity-80">Date</p>
                                        <p className="text-lg font-bold">{formatDate(selectedEcriture.date_ecriture)}</p>
                                    </div>
                                </div>
                            </div>

                            {/* Info */}
                            <div className="bg-gray-50 p-4 rounded-lg">
                                <div className="grid grid-cols-2 gap-4 text-sm">
                                    <div>
                                        <span className="text-gray-500">Journal:</span>
                                        <span className="ml-2 font-medium">
                                            {selectedEcriture.journal_libelle
                                                || (selectedEcriture.journal_detail
                                                    ? `${selectedEcriture.journal_detail.code} — ${selectedEcriture.journal_detail.libelle}`
                                                    : selectedEcriture.journal_code)
                                                || '—'}
                                        </span>
                                    </div>
                                    <div>
                                        <span className="text-gray-500">Justificatif :</span>
                                        <span className="ml-2 font-medium">{selectedEcriture.piece_justificative || '-'}</span>
                                    </div>
                                    <div className="col-span-2">
                                        <span className="text-gray-500">Libellé:</span>
                                        <span className="ml-2 font-medium">{selectedEcriture.libelle}</span>
                                    </div>
                                    {selectedEcriture.quittance_numero && (
                                        <div className="col-span-2">
                                            <span className="text-gray-500">Quittance:</span>
                                            <Tag color="blue" className="ml-2">{selectedEcriture.quittance_numero}</Tag>
                                        </div>
                                    )}
                                    <div>
                                        <span className="text-gray-500">Comptable:</span>
                                        <span className="ml-2 font-medium">{selectedEcriture.comptable_nom || selectedEcriture.created_by_nom || '—'}</span>
                                    </div>
                                    <div>
                                        <span className="text-gray-500">Statut:</span>
                                        <span className="ml-2">
                                            {selectedEcriture.statut === 'validee'
                                                ? <Tag color="green" icon={<LockOutlined />}>Validée — intangible</Tag>
                                                : <Tag color="gold">{selectedEcriture.statut}</Tag>}
                                        </span>
                                    </div>
                                    {selectedEcriture.date_validation && (
                                        <div className="col-span-2">
                                            <span className="text-gray-500">Validée le:</span>
                                            <span className="ml-2 font-medium">
                                                {new Date(selectedEcriture.date_validation).toLocaleString('fr-FR')}
                                                {selectedEcriture.valide_par_nom ? ` par ${selectedEcriture.valide_par_nom}` : ''}
                                            </span>
                                        </div>
                                    )}
                                </div>
                            </div>

                            {/* Contre-passation : lien entre l'erreur et son annulation */}
                            {selectedEcriture.contre_passation_de && (
                                <Alert
                                    type="warning"
                                    showIcon
                                    message={`Cette écriture annule ${selectedEcriture.contre_passation_de_reference}`}
                                    description={`Motif : ${selectedEcriture.motif_contre_passation || '—'}`}
                                />
                            )}
                            {selectedEcriture.est_contre_passee && selectedEcriture.contre_passation && (
                                <Alert
                                    type="error"
                                    showIcon
                                    message={`Écriture annulée par la contre-passation ${selectedEcriture.contre_passation.reference}`}
                                    description={`Motif : ${selectedEcriture.contre_passation.motif || '—'}${
                                        selectedEcriture.contre_passation.valide_par_nom
                                            ? ` — par ${selectedEcriture.contre_passation.valide_par_nom}` : ''}`}
                                />
                            )}

                            {/* Lignes */}
                            <div>
                                <h4 className="font-bold text-gray-700 mb-3">Lignes de l'écriture</h4>
                                <table className="w-full border-collapse">
                                    <thead>
                                        <tr className="bg-gray-100">
                                            <th className="p-2 text-left border">Compte</th>
                                            <th className="p-2 text-left border">Libellé</th>
                                            <th className="p-2 text-right border">Débit</th>
                                            <th className="p-2 text-right border">Crédit</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {selectedEcriture.lignes?.map((ligne, index) => (
                                            <tr key={index} className="hover:bg-gray-50">
                                                <td className="p-2 border">
                                                    <span className="font-medium">{ligne.compte_numero}</span>
                                                    <span className="text-gray-500 text-sm ml-2">{ligne.compte_libelle}</span>
                                                </td>
                                                <td className="p-2 border text-sm">{ligne.libelle}</td>
                                                <td className="p-2 border text-right font-bold text-blue-600">
                                                    {parseFloat(ligne.montant_debit) > 0 ? formatCurrency(parseFloat(ligne.montant_debit)) : ''}
                                                </td>
                                                <td className="p-2 border text-right font-bold text-green-600">
                                                    {parseFloat(ligne.montant_credit) > 0 ? formatCurrency(parseFloat(ligne.montant_credit)) : ''}
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                    <tfoot>
                                        <tr className="bg-gray-100 font-bold">
                                            <td colSpan="2" className="p-2 border">TOTAL</td>
                                            <td className="p-2 border text-right text-blue-600">
                                                {formatCurrency(parseFloat(selectedEcriture.total_debit))}
                                            </td>
                                            <td className="p-2 border text-right text-green-600">
                                                {formatCurrency(parseFloat(selectedEcriture.total_credit))}
                                            </td>
                                        </tr>
                                    </tfoot>
                                </table>
                            </div>

                            {/* Équilibre */}
                            {(() => {
                                const eq = selectedEcriture.is_equilibree ??
                                    (Math.abs(parseFloat(selectedEcriture.total_debit||0) - parseFloat(selectedEcriture.total_credit||0)) < 0.01);
                                return (
                                    <div className={`p-3 rounded-lg text-center ${eq ? 'bg-green-100' : 'bg-red-100'}`}>
                                        {eq ? (
                                            <span className="text-green-700 font-semibold">✓ Écriture équilibrée (Débit = Crédit)</span>
                                        ) : (
                                            <span className="text-red-700 font-semibold">✗ Écriture NON équilibrée</span>
                                        )}
                                    </div>
                                );
                            })()}

                            {peutEtreContrePassee(selectedEcriture) && (
                                <div className="flex justify-end">
                                    <Button danger icon={<RollbackOutlined />}
                                            onClick={() => ouvrirContrePassation(selectedEcriture)}>
                                        Contre-passer cette écriture
                                    </Button>
                                </div>
                            )}
                        </div>
                    )}
                </Modal>

                {/* Contre-passation : saisie du motif obligatoire */}
                <Modal
                    title={
                        <div className="flex items-center gap-2">
                            <FaUndoAlt className="text-orange-500" />
                            <span>Contre-passer l’écriture {contrePassationCible?.reference}</span>
                        </div>
                    }
                    open={!!contrePassationCible}
                    onCancel={fermerContrePassation}
                    onOk={confirmerContrePassation}
                    okText="Contre-passer"
                    cancelText="Annuler"
                    confirmLoading={contrePassationEnCours}
                    okButtonProps={{ danger: true }}
                    width={600}
                    destroyOnClose
                >
                    {contrePassationCible && (
                        <div className="space-y-4">
                            <p className="text-gray-700">
                                Une écriture validée ne se modifie pas. Le système va enregistrer
                                l’<strong>écriture inverse</strong> (débits et crédits échangés) au journal des
                                opérations diverses, datée du {formatDate(contrePassationCible.date_ecriture)}.
                                Les deux écritures resteront visibles et liées.
                            </p>
                            <div className="bg-gray-50 p-3 rounded-lg text-sm">
                                <div><span className="text-gray-500">Écriture :</span> <strong>{contrePassationCible.libelle}</strong></div>
                                <div>
                                    <span className="text-gray-500">Montant :</span>{' '}
                                    <strong>{formatCurrency(parseFloat(contrePassationCible.total_debit || 0))}</strong>
                                </div>
                            </div>
                            <div style={{ marginBottom: 20 }}>
                                <label className="block font-medium text-gray-700 mb-1">
                                    Motif de la contre-passation <span className="text-red-600">*</span>
                                </label>
                                <Input.TextArea
                                    rows={3}
                                    maxLength={500}
                                    showCount
                                    value={motifContrePassation}
                                    onChange={(e) => setMotifContrePassation(e.target.value)}
                                    placeholder="Exemple : consultation enregistrée sur le mauvais compte de produit"
                                    autoFocus
                                />
                            </div>
                            {erreurContrePassation && (
                                <Alert type="error" showIcon message={erreurContrePassation} />
                            )}
                        </div>
                    )}
                </Modal>
            </div>
        </AccountantLayout>
    );
}

export default EcrituresComptablesPage;
