import React, { useState, useEffect } from 'react';
import { Table, Tag, Card, Row, Col, Input, DatePicker, Select, Button, Space, Tabs, Tooltip } from 'antd';
import {
  Search,
  FileSpreadsheet,
  Printer,
  Calendar,
  CreditCard,
  RefreshCw,
  TrendingUp,
  SlidersHorizontal,
  FileText
} from 'lucide-react';
import { CashierLayout } from './components/CashierLayout.jsx';
import { CashierPageHeader } from './components/CashierPageHeader.jsx';
import { getQuittancesValidees, getJournalVentilation, downloadQuittancesCsv } from '../../services/accountantApi';
import { useFeedback } from '../../contexts/FeedbackContext';
import { saveAs } from 'file-saver';
import { imprimerRecu } from '../../Utils/imprimerRecu.js';
import { formatApiError } from '../../Utils/formatApiError.js';

const { RangePicker } = DatePicker;
const { Option } = Select;

export function QuittancesValideesPage() {
  const [activeTab, setActiveTab] = useState('journal');
  const [quittances, setQuittances] = useState([]);
  const [ventilation, setVentilation] = useState([]);
  const [loading, setLoading] = useState(true);

  // Search & Filters
  const [searchTerm, setSearchTerm] = useState('');
  const [dateRange, setDateRange] = useState(null);
  const [paymentMode, setPaymentMode] = useState('all');

  const { showSuccess, showError, showInfo } = useFeedback();

  useEffect(() => {
    if (activeTab === 'journal') {
      loadQuittances();
    } else {
      loadVentilation();
    }
  }, [activeTab]);

  const loadQuittances = async () => {
    setLoading(true);
    try {
      const filters = {};
      if (dateRange) {
        filters.date_debut = dateRange[0].format('YYYY-MM-DD');
        filters.date_fin = dateRange[1].format('YYYY-MM-DD');
      }
      if (paymentMode && paymentMode !== 'all') {
        filters.mode_paiement = paymentMode;
      }
      const data = await getQuittancesValidees(filters);
      setQuittances(data || []);
    } catch (err) {
      console.error('Error fetching quittances:', err);
      showError('Impossible de charger les quittances validées.', 'Erreur API');
    } finally {
      setLoading(false);
    }
  };

  const loadVentilation = async () => {
    setLoading(true);
    try {
      const filters = {};
      if (dateRange) {
        filters.date_debut = dateRange[0].format('YYYY-MM-DD');
        filters.date_fin = dateRange[1].format('YYYY-MM-DD');
      }
      const data = await getJournalVentilation(filters);
      setVentilation(data || []);
    } catch (err) {
      console.error('Error fetching ventilation:', err);
      showError('Impossible de charger le journal de ventilation.', 'Erreur API');
    } finally {
      setLoading(false);
    }
  };

  const handleExportCsv = async () => {
    showInfo('Préparation de l\'export CSV...', 'Exportation');
    try {
      const filters = {};
      if (dateRange) {
        filters.date_debut = dateRange[0].format('YYYY-MM-DD');
        filters.date_fin = dateRange[1].format('YYYY-MM-DD');
      }
      if (paymentMode && paymentMode !== 'all') {
        filters.mode_paiement = paymentMode;
      }
      const blob = await downloadQuittancesCsv(filters);
      saveAs(blob, `quittances_validees_${new Date().toISOString().split('T')[0]}.csv`);
      showSuccess('Le fichier CSV a été téléchargé avec succès.', 'Export réussi');
    } catch (err) {
      console.error('Error exporting CSV:', err);
      showError('Erreur lors du téléchargement du fichier CSV.', 'Export échoué');
    }
  };

  const handlePrintQuittance = (quittance) => {
    imprimerRecu(quittance.id).catch((e) => showError(formatApiError(e, 'Le reçu n’a pas pu être imprimé.'), 'Impression'));
  };

  const formatFCFA = (val) => {
    return new Intl.NumberFormat('fr-FR', { style: 'currency', currency: 'XAF', maximumFractionDigits: 0 }).format(val || 0).replace('XAF', 'FCFA');
  };

  // Filtered data logic
  const filteredQuittances = quittances.filter(q => {
    const num = q.numero || q.numero_quittance || '';
    const motif = q.motif || q.Motif || '';
    const patient = q.patient_nom || '';

    const matchesSearch =
      num.toLowerCase().includes(searchTerm.toLowerCase()) ||
      motif.toLowerCase().includes(searchTerm.toLowerCase()) ||
      patient.toLowerCase().includes(searchTerm.toLowerCase());

    const matchesMode = paymentMode === 'all' || q.mode_paiement === paymentMode;

    let matchesDate = true;
    if (dateRange) {
      const qDate = new Date(q.date_creation || q.date_paiement);
      matchesDate = qDate >= dateRange[0].toDate() && qDate <= dateRange[1].toDate();
    }

    return matchesSearch && matchesMode && matchesDate;
  });

  const columnsJournal = [
    {
      title: 'N° Reçu',
      key: 'numero',
      render: (_, r) => (
        <span className="font-semibold text-primary-end">
          {r.numero || r.numero_quittance}
          {r.est_annulee && <Tooltip title={r.motif_annulation}><Tag color="red" className="ml-2">Annulé</Tag></Tooltip>}
        </span>
      )
    },
    {
      title: 'Patient',
      key: 'patient',
      render: (_, r) => <span className="font-medium text-gray-700">{r.patient_nom || `Patient #${r.patient_id || '—'}`}</span>
    },
    {
      title: 'Date Paiement',
      key: 'date',
      render: (_, r) => new Date(r.date_creation || r.date_paiement).toLocaleString('fr-FR')
    },
    {
      title: 'Motif',
      key: 'motif',
      ellipsis: true,
      render: (_, r) => r.motif || r.Motif || '—'
    },
    {
      title: 'Mode',
      dataIndex: 'mode_paiement',
      key: 'mode_paiement',
      render: (mode) => {
        let color = 'blue';
        if (mode === 'especes') color = 'green';
        if (mode === 'cheque') color = 'orange';
        if (mode === 'virement') color = 'purple';
        return <Tag color={color} className="font-semibold capitalize">{mode?.replace('_', ' ')}</Tag>;
      }
    },
    {
      title: 'Montant',
      key: 'montant',
      align: 'right',
      render: (_, r) => <span className="font-extrabold text-emerald-600">{formatFCFA(r.montant || r.Montant_paye)}</span>
    },
    {
      title: 'Actions',
      key: 'actions',
      align: 'center',
      render: (_, record) => (
        <Tooltip title="Imprimer le reçu">
          <Button
            type="text"
            icon={<Printer className="w-4 h-4 text-gray-500 hover:text-blue-600" />}
            onClick={() => handlePrintQuittance(record)}
          />
        </Tooltip>
      )
    }
  ];

  const columnsVentilation = [
    {
      title: 'N° Compte',
      dataIndex: 'compte_numero',
      key: 'compte_numero',
      render: (text) => <span className="font-bold text-gray-800">{text}</span>
    },
    {
      title: 'Intitulé du Compte',
      dataIndex: 'compte_libelle',
      key: 'compte_libelle',
    },
    {
      title: 'Type',
      dataIndex: 'type_flux',
      key: 'type_flux',
      render: (text) => (
        <Tag color={text === 'credit' ? 'green' : 'blue'}>
          {text === 'credit' ? 'CRÉDIT (Produit/Recette)' : 'DÉBIT (Encaissement)'}
        </Tag>
      )
    },
    {
      title: 'Montant Total',
      dataIndex: 'montant_total',
      key: 'montant_total',
      align: 'right',
      render: (val) => <span className="font-extrabold text-emerald-600">{formatFCFA(val)}</span>
    }
  ];

  return (
    <CashierLayout>
        <CashierPageHeader
          icon={FileText}
          title="Quittances validées"
          subtitle="Consultation, ventilation comptable et export des encaissements de caisse."
          actions={(
            <Space>
              <Button
                type="primary"
                className="bg-emerald-600 hover:bg-emerald-500 flex items-center gap-2 h-10 rounded-lg shadow-sm"
                icon={<FileSpreadsheet className="w-4 h-4" />}
                onClick={handleExportCsv}
              >
                Export CSV
              </Button>
              <Button
                icon={<RefreshCw className="w-4 h-4" />}
                onClick={activeTab === 'journal' ? loadQuittances : loadVentilation}
                className="h-10 flex items-center gap-2 rounded-lg"
              >
                Actualiser
              </Button>
            </Space>
          )}
        />

        {/* Tab Selector */}
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          className="bg-white p-4 rounded-xl shadow-sm border border-gray-100"
          items={[
            {
              key: 'journal',
              label: (
                <span className="flex items-center gap-2 text-sm font-semibold">
                  <FileText className="w-4 h-4" />
                  Journal des Encaissements
                </span>
              ),
              children: (
                <div className="space-y-4 pt-2">
                  {/* Filters bar */}
                  <Row gutter={[12, 12]} align="middle">
                    <Col xs={24} sm={8}>
                      <Input
                        prefix={<Search className="w-4 h-4 text-gray-400 mr-1" />}
                        placeholder="Rechercher par N°, motif, patient..."
                        value={searchTerm}
                        onChange={(e) => setSearchTerm(e.target.value)}
                        className="h-10 rounded-lg"
                        allowClear
                      />
                    </Col>
                    <Col xs={24} sm={8}>
                      <RangePicker
                        className="w-full h-10 rounded-lg"
                        placeholder={['Date début', 'Date fin']}
                        onChange={setDateRange}
                      />
                    </Col>
                    <Col xs={24} sm={8}>
                      <Select
                        value={paymentMode}
                        onChange={setPaymentMode}
                        className="w-full h-10"
                        placeholder="Mode de paiement"
                      >
                        <Option value="all">Tous les modes de paiement</Option>
                        <Option value="especes">Espèces</Option>
                        <Option value="mobile_money">Mobile Money</Option>
                        <Option value="virement">Virement Bancaire</Option>
                        <Option value="cheque">Chèque</Option>
                        <Option value="carte">Carte Bancaire</Option>
                      </Select>
                    </Col>
                  </Row>

                  {/* Table */}
                  <Table
                    columns={columnsJournal}
                    dataSource={filteredQuittances}
                    rowKey={(r) => r.id || r.idQuittance || r.numero}
                    loading={loading}
                    pagination={{ pageSize: 10 }}
                    size="middle"
                    className="border border-gray-100 rounded-lg"
                    locale={{ emptyText: 'Aucune quittance correspondante' }}
                  />
                </div>
              )
            },
            {
              key: 'ventilation',
              label: (
                <span className="flex items-center gap-2 text-sm font-semibold">
                  <SlidersHorizontal className="w-4 h-4" />
                  Journal de Ventilation (Vues SYSCOHADA)
                </span>
              ),
              children: (
                <div className="space-y-4 pt-2">
                  <div className="flex justify-between items-center bg-gray-50 p-4 rounded-lg border">
                    <div>
                      <h4 className="font-semibold text-gray-800">Ventilation par imputation comptable</h4>
                      <p className="text-xs text-gray-500">Mappage automatique des encaissements sur les comptes de tiers (classe 4) et de trésorerie (classe 5)</p>
                    </div>
                    {dateRange && (
                      <Tag color="blue" className="text-xs font-semibold">
                        Période : {dateRange[0].format('DD/MM/YYYY')} - {dateRange[1].format('DD/MM/YYYY')}
                      </Tag>
                    )}
                  </div>

                  <Table
                    columns={columnsVentilation}
                    dataSource={ventilation}
                    rowKey={(record) => `${record.compte_numero}-${record.type_flux}`}
                    loading={loading}
                    pagination={false}
                    size="middle"
                    className="border border-gray-100 rounded-lg"
                    locale={{ emptyText: 'Aucune écriture de ventilation à afficher' }}
                  />
                </div>
              )
            }
          ]}
        />
    </CashierLayout>
  );
}

export default QuittancesValideesPage;