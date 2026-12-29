/**
 * API Service for Accountant Financial Module
 * Handles all API calls related to financial accounting
 */
import axiosInstanceCompta from '../Utils/axiosInstanceCompta';

import { ROUTES } from '../constants/apiRoutes';

/** Lit une liste en entier : le serveur l'envoie par pages, et un total calculé sur la première seule serait faux. */
export const lireTout = async (url, params = {}) => {
    const lignes = [];
    for (let page = 1; ; page += 1) {
        const { data } = await axiosInstanceCompta.get(url, { params: { ...params, page, page_size: 500 } });
        if (!Array.isArray(data)) return data;
        lignes.push(...data);
        if (!data.next) return lignes;
    }
};

// ==================== QUITTANCES ====================

/**
 * Get statistics for quittances
 * @returns {Promise} Statistics data
 */
export const getQuittancesStatistiques = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.quittancesStatistiques);
    return response.data;
};

/**
 * Get advanced statistics for financial reports
 * @param {string} periode - 'jour', 'semaine', 'mois', 'annee'
 * @returns {Promise} Advanced statistics with period comparison
 */
export const getStatistiquesAvancees = async (periode = 'mois') => {
    const response = await axiosInstanceCompta.get(`${ROUTES.comptaFinanciere.quittancesStatistiquesAvancees}?periode=${periode}`);
    return response.data;
};

/**
 * Get quittances pending validation
 * @returns {Promise} List of quittances to validate
 */
export const getQuittancesAValider = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.quittancesAValider);
    return response.data;
};

/**
 * Get validated quittances
 * @param {Object} filters - Optional filters (date_debut, date_fin, mode_paiement)
 * @returns {Promise} List of validated quittances
 */
export const getQuittancesValidees = async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.date_debut) params.append('date_debut', filters.date_debut);
    if (filters.date_fin) params.append('date_fin', filters.date_fin);
    if (filters.mode_paiement) params.append('mode_paiement', filters.mode_paiement);

    const response = await axiosInstanceCompta.get(`${ROUTES.comptaFinanciere.quittancesValidees}?${params.toString()}`);
    const data = response.data;
    if (Array.isArray(data)) return data;
    if (data?.quittances) return data.quittances;
    if (data?.results) return data.results;
    return [];
};

/**
 * Validate a quittance and optionally assign to an account
 * @param {number} id - Quittance ID
 * @param {number|null} compteComptableId - Optional account ID
 * @returns {Promise} Validation result
 */
export const validerQuittance = async (id, compteComptableId = null) => {
    const data = compteComptableId ? { compte_comptable_id: compteComptableId } : {};
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.quittancesValider(id), data);
    return response.data;
};

/**
 * Get journal de ventilation (distribution journal)
 * @param {Object} filters - Optional filters (date_debut, date_fin, compte_comptable_id)
 * @returns {Promise} Ventilation data
 */
export const getJournalVentilation = async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.date_debut) params.append('date_debut', filters.date_debut);
    if (filters.date_fin) params.append('date_fin', filters.date_fin);
    if (filters.compte_comptable_id) params.append('compte_comptable_id', filters.compte_comptable_id);

    const response = await axiosInstanceCompta.get(`${ROUTES.comptaFinanciere.quittancesJournalVentilation}?${params.toString()}`);
    return response.data;
};

/**
 * Get quittances for today
 * @returns {Promise} Today's quittances
 */
export const getQuittancesDuJour = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.quittancesDuJour);
    return response.data;
};

/**
 * Get quittances for this month
 * @returns {Promise} This month's quittances
 */
export const getQuittancesDuMois = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.quittancesDuMois);
    return response.data;
};

// ==================== COMPTES COMPTABLES ====================

/**
 * Get all accounting accounts
 * @returns {Promise} List of accounts
 */
export const getComptesComptables = async () => {
    return lireTout(ROUTES.comptaFinanciere.comptesComptables);
};

/**
 * Get product accounts (Class 7) for receipt allocation
 * @returns {Promise} List of product accounts
 */
export const getComptesProduits = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.comptesComptablesProduits);
    const data = response.data;
    if (Array.isArray(data)) {
        return data;
    }
    if (Array.isArray(data.comptes)) {
        return data.comptes;
    }
    if (Array.isArray(data.results)) {
        return data.results;
    }

    return [];
};

/**
 * Get accounts statistics
 * @returns {Promise} Account statistics
 */
export const getComptesStatistiques = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.comptesComptablesStatistiques);
    return response.data;
};

/**
 * Get accounts by class
 * @param {string} classe - Class number (1-7)
 * @returns {Promise} Accounts in that class
 */
export const getComptesParClasse = async (classe) => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.comptesComptablesParClasseParId(classe));
    return response.data;
};

/**
 * Get accounts in tree structure
 * @returns {Promise} Account tree
 */
export const getComptesArborescence = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.comptesComptablesArborescence);
    return response.data;
};

/**
 * Create a new accounting account
 * @param {Object} data - Account data
 * @returns {Promise} Created account
 */
export const createCompteComptable = async (data) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.comptesComptables, data);
    return response.data;
};

/**
 * Update an accounting account
 * @param {number} id - Account ID
 * @param {Object} data - Updated data
 * @returns {Promise} Updated account
 */
export const updateCompteComptable = async (id, data) => {
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.comptesComptablesParId(id), data);
    return response.data;
};

/**
 * Delete an accounting account
 * @param {number} id - Account ID
 * @returns {Promise} Deletion result
 */
export const deleteCompteComptable = async (id) => {
    const response = await axiosInstanceCompta.delete(ROUTES.comptaFinanciere.comptesComptablesParId(id));
    return response.data;
};

// ==================== ÉCRITURES COMPTABLES ====================

/**
 * Get all accounting entries
 * @returns {Promise} List of entries
 */
export const getEcritures = async (exercice) => {
    return lireTout(ROUTES.comptaFinanciere.ecritures, { exercice });
};

/**
 * Create a manual accounting entry
 * @param {Object} data - Entry data with lines
 * @returns {Promise} Created entry
 */
export const createEcriture = async (data) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.ecritures, data);
    return response.data;
};

/**
 * Validate a draft accounting entry
 * @param {number} id - Entry ID
 * @returns {Promise} Validated entry
 */
export const validerEcriture = async (id) => {
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.ecrituresValider(id));
    return response.data;
};

/**
 * Contre-passer une écriture validée (écriture inverse, motif obligatoire)
 * @param {number} id - Entry ID
 * @param {string} motif - Reason for the reversal
 * @returns {Promise} The reversing entry
 */
export const contrePasserEcriture = async (id, motif) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.ecrituresContrePasser(id), { motif });
    return response.data;
};

/**
 * Contrôle de continuité de la numérotation des pièces
 * @param {Object} filters - { exercice, journal }
 * @returns {Promise} Séries, numéros manquants, conformité
 */
export const getControleContinuite = async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.exercice) params.append('exercice', filters.exercice);
    if (filters.journal) params.append('journal', filters.journal);
    const query = params.toString();
    const url = query
        ? `${ROUTES.comptaFinanciere.ecrituresControleContinuite}?${query}`
        : ROUTES.comptaFinanciere.ecrituresControleContinuite;
    const response = await axiosInstanceCompta.get(url);
    return response.data;
};


/**
 * Get écritures statistics
 * @returns {Promise} Statistics
 */
export const getEcrituresStatistiques = async (exercice) => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.ecrituresStatistiques, { params: { exercice } });
    return response.data;
};

/**
 * Get balance of accounts
 * @param {Object} filters - Optional filters (date_debut, date_fin, classe)
 * @returns {Promise} Balance data
 */
export const getBalance = async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.date_debut) params.append('date_debut', filters.date_debut);
    if (filters.date_fin) params.append('date_fin', filters.date_fin);
    if (filters.classe) params.append('classe', filters.classe);
    if (filters.exercice) params.append('exercice', filters.exercice);

    const response = await axiosInstanceCompta.get(`${ROUTES.comptaFinanciere.ecrituresBalance}?${params.toString()}`);
    return response.data;
};

/**
 * Get Grand Livre (movements for a specific account)
 * @param {number} compteId - Account ID
 * @param {Object} filters - Optional date filters
 * @returns {Promise} Grand Livre data
 */
export const getGrandLivre = async (compteId, filters = {}) => {
    const params = new URLSearchParams();
    if (filters.date_debut) params.append('date_debut', filters.date_debut);
    if (filters.date_fin) params.append('date_fin', filters.date_fin);
    if (filters.exercice) params.append('exercice', filters.exercice);

    const response = await axiosInstanceCompta.get(`${ROUTES.comptaFinanciere.ecrituresGrandLivreParId(compteId)}?${params.toString()}`);
    return response.data;
};

/**
 * Get Grand Livre for ALL accounts that have movements
 * @param {Object} filters - Optional date filters
 * @returns {Promise} All movements grouped by account
 */
export const getGrandLivreGlobal = async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.date_debut) params.append('date_debut', filters.date_debut);
    if (filters.date_fin) params.append('date_fin', filters.date_fin);
    if (filters.exercice) params.append('exercice', filters.exercice);

    const response = await axiosInstanceCompta.get(`${ROUTES.comptaFinanciere.ecrituresGrandLivreGlobal}?${params.toString()}`);
    return response.data;
};

/**
 * Get only accounts that have been used in at least one validated entry
 * @param {Object} filters - Optional date filters
 * @returns {Promise} List of accounts with movements
 */
export const getComptesUtilises = async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.date_debut) params.append('date_debut', filters.date_debut);
    if (filters.date_fin) params.append('date_fin', filters.date_fin);

    const response = await axiosInstanceCompta.get(`${ROUTES.comptaFinanciere.ecrituresComptesUtilises}?${params.toString()}`);
    return response.data;
};

/**
 * Get all journals
 * @returns {Promise} List of journals
 */
export const getJournaux = async () => {
    return lireTout(ROUTES.comptaFinanciere.journaux);
};

/**
 * Get entries for a specific journal
 * @param {string} code - Journal code (JC, JB, JMM, JOD)
 * @param {Object} filters - Optional date filters
 * @returns {Promise} Journal entries
 */
export const getJournalEcritures = async (code, filters = {}) => {
    const params = new URLSearchParams();
    if (filters.date_debut) params.append('date_debut', filters.date_debut);
    if (filters.date_fin) params.append('date_fin', filters.date_fin);

    const response = await axiosInstanceCompta.get(`${ROUTES.comptaFinanciere.journauxEcritures(code)}?${params.toString()}`);
    return response.data;
};

// ==================== DASHBOARD DATA ====================

/**
 * Get financial KPIs and budget summary
 * @returns {Promise} Dashboard KPIs
 */
export const getTableauDeBordData = async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.date_debut) params.append('date_debut', filters.date_debut);
    if (filters.date_fin) params.append('date_fin', filters.date_fin);
    const query = params.toString();
    const url = query ? `${ROUTES.comptaFinanciere.tableauDeBordDashboard}?${query}` : ROUTES.comptaFinanciere.tableauDeBordDashboard;
    const response = await axiosInstanceCompta.get(url);
    return response.data;
};

/**
 * Get monthly evolution of revenue and expenses
 * @param {number} [annee] - Year to fetch data for
 * @returns {Promise} Monthly evolution list
 */
export const getEvolutionMensuelle = async (annee, exerciceId = null) => {
    const params = {};
    if (annee) params.annee = annee;
    if (exerciceId) params.exercice_id = exerciceId;
    const query = Object.keys(params).length
        ? `?${new URLSearchParams(params).toString()}`
        : '';
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.tableauDeBordEvolutionMensuelleParId(query));
    return response.data;
};


// ==================== EXPORT FUNCTIONS ====================

/**
 * Get quittance data for PDF generation
 * @param {number} id - Quittance ID
 * @returns {Promise} Quittance data for PDF
 */
export const getQuittanceExportPdf = async (id) => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.quittancesExportPdf(id));
    return response.data;
};

/**
 * Download validated quittances as CSV
 * @param {Object} filters - Optional filters (date_debut, date_fin)
 * @returns {Promise} CSV file blob
 */
export const downloadQuittancesCsv = async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.date_debut) params.append('date_debut', filters.date_debut);
    if (filters.date_fin) params.append('date_fin', filters.date_fin);

    const response = await axiosInstanceCompta.get(`${ROUTES.comptaFinanciere.quittancesExportCsv}?${params.toString()}`, {
        responseType: 'blob'
    });

    return response.data;
};

/**
 * Generate and download PDF for a single quittance
 * Uses browser print functionality as a simple PDF solution
 * @param {number} id - Quittance ID
 */
export const downloadQuittancePdf = async (id) => {
    const data = await getQuittanceExportPdf(id);

    if (!data.success) {
        throw new Error('Failed to fetch quittance data');
    }

    // Create printable HTML
    const quittance = data.quittance;
    const patient = data.patient;
    const hopital = data.hopital;

    const printContent = `
        <!DOCTYPE html>
        <html>
        <head>
            <title>Quittance ${quittance.numero}</title>
            <style>
                body { font-family: Arial, sans-serif; padding: 20px; }
                .header { text-align: center; border-bottom: 2px solid #333; padding-bottom: 20px; }
                .header h1 { margin: 0; color: #333; }
                .header p { margin: 5px 0; color: #666; }
                .content { margin: 20px 0; }
                .row { display: flex; justify-content: space-between; padding: 10px 0; border-bottom: 1px solid #eee; }
                .label { font-weight: bold; color: #555; }
                .value { color: #333; }
                .amount { font-size: 24px; font-weight: bold; color: #2e7d32; text-align: center; margin: 20px 0; }
                .footer { margin-top: 30px; text-align: center; font-size: 12px; color: #999; }
                .validated { background: #e8f5e9; padding: 10px; border-radius: 5px; text-align: center; }
                @media print { 
                    body { print-color-adjust: exact; -webkit-print-color-adjust: exact; }
                }
            </style>
        </head>
        <body>
            <div class="header">
                <h1>${hopital.nom}</h1>
                <p>${hopital.adresse}</p>
                <p>Tél: ${hopital.telephone}</p>
            </div>
            
            <h2 style="text-align: center; margin-top: 30px;">QUITTANCE DE PAIEMENT</h2>
            <p style="text-align: center; font-size: 14px; color: #666;">N° ${quittance.numero}</p>
            
            <div class="content">
                <div class="row">
                    <span class="label">Date de paiement:</span>
                    <span class="value">${new Date(quittance.date_paiement).toLocaleString('fr-FR')}</span>
                </div>
                ${patient ? `
                <div class="row">
                    <span class="label">Patient:</span>
                    <span class="value">${patient.full_name} (${patient.matricule})</span>
                </div>
                ` : ''}
                <div class="row">
                    <span class="label">Motif:</span>
                    <span class="value">${quittance.motif}</span>
                </div>
                <div class="row">
                    <span class="label">Type de recette:</span>
                    <span class="value">${quittance.type_recette}</span>
                </div>
                <div class="row">
                    <span class="label">Mode de paiement:</span>
                    <span class="value">${quittance.mode_paiement}</span>
                </div>
            </div>
            
            <div class="amount">
                ${new Intl.NumberFormat('fr-FR').format(quittance.montant)} FCFA
            </div>
            <p style="text-align: center; font-style: italic; color: #666;">
                ${quittance.montant_lettres}
            </p>
            
            ${quittance.validee ? `
            <div class="validated">
                ✓ Quittance validée le ${quittance.date_validation ? new Date(quittance.date_validation).toLocaleDateString('fr-FR') : 'N/A'}
            </div>
            ` : ''}
            
            <div class="footer">
                <p>Document généré le ${new Date().toLocaleString('fr-FR')}</p>
                <p>${hopital.nom} - Système de Gestion Hospitalière</p>
            </div>
        </body>
        </html>
    `;

    // Open print dialog
    const printWindow = window.open('', '_blank');
    printWindow.document.write(printContent);
    printWindow.document.close();
    printWindow.focus();
    setTimeout(() => {
        printWindow.print();
    }, 500);

    return { success: true };
};

// ==================== ÉTATS FINANCIERS ====================

/**
 * Get Bilan Comptable
 * @param {Object} filters - Optional date filters
 * @returns {Promise} Bilan data
 */
export const getBilan = async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.date) params.append('date', filters.date);
    if (filters.exercice) params.append('exercice', filters.exercice);

    const response = await axiosInstanceCompta.get(`${ROUTES.comptaFinanciere.etatsFinanciersBilan}?${params.toString()}`);
    return response.data;
};

/**
 * Get Compte de Résultat
 * @param {Object} filters - Optional date filters
 * @returns {Promise} Compte de résultat data
 */
export const getCompteResultat = async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.date_debut) params.append('date_debut', filters.date_debut);
    if (filters.date_fin) params.append('date_fin', filters.date_fin);
    if (filters.exercice) params.append('exercice', filters.exercice);

    const response = await axiosInstanceCompta.get(`${ROUTES.comptaFinanciere.etatsFinanciersCompteResultat}?${params.toString()}`);
    return response.data;
};

/**
 * Get Tableau des Flux de Trésorerie
 * @param {Object} filters - Optional date filters
 * @returns {Promise} Flux de trésorerie data
 */
export const getFluxTresorerie = async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.date_debut) params.append('date_debut', filters.date_debut);
    if (filters.date_fin) params.append('date_fin', filters.date_fin);
    if (filters.exercice) params.append('exercice', filters.exercice);

    const response = await axiosInstanceCompta.get(`${ROUTES.comptaFinanciere.etatsFinanciersFluxTresorerie}?${params.toString()}`);
    return response.data;
};

// ==================== EXERCICES COMPTABLES ====================

export const getExercices = async () => {
    return lireTout(ROUTES.comptaFinanciere.exercices);
};

export const getExerciceCourant = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.exercicesCourant);
    return response.data;
};

export const getExerciceComparatif = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.exercicesComparatif);
    return response.data;
};

export const getExerciceSyntheseHistorique = async (exerciceId) => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.exercicesSyntheseHistorique(exerciceId));
    return response.data;
};

export const createExercice = async (data) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.exercices, data);
    return response.data;
};

/** Ce qui empêche la clôture, ce qu'il faut savoir avant, et l'état du transfert des soldes. */
export const getControleCloture = async (id) => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.exercicesControleCloture(id));
    return response.data;
};

/** Accord du directeur sur les chiffres définitifs : le comptable peut ensuite clôturer. */
export const donnerAccordCloture = async (id) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.exercicesAccordCloture(id));
    return response.data;
};

/** Aligne le compte de caisse sur l'argent du tiroir ; le montant est calculé par le serveur. */
export const regulariserCaisse = async (id, data) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.exercicesRegulariserCaisse(id), data);
    return response.data;
};

export const cloturerExercice = async (id) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.exercicesCloturer(id));
    return response.data;
};

export const genererReportNouveau = async (id) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.exercicesReportNouveau(id));
    return response.data;
};

// ==================== BUDGETS PRÉVISIONNELS ====================

export const getBudgets = async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.exercice) params.append('exercice', filters.exercice);
    if (filters.service_hospitalier) params.append('service_hospitalier', filters.service_hospitalier);
    const response = await axiosInstanceCompta.get(`${ROUTES.comptaFinanciere.budgets}?${params.toString()}`);
    return response.data;
};

export const createBudget = async (data) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.budgets, data);
    return response.data;
};

export const updateBudget = async (id, data) => {
    const response = await axiosInstanceCompta.patch(`${ROUTES.comptaFinanciere.budgets}${id}/`, data);
    return response.data;
};

export const deleteBudget = async (id) => {
    await axiosInstanceCompta.delete(`${ROUTES.comptaFinanciere.budgets}${id}/`);
};

export const getEvaluationBudget = async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.exercice) params.append('exercice', filters.exercice);
    const response = await axiosInstanceCompta.get(`${ROUTES.comptaFinanciere.budgetsEvaluation}?${params.toString()}`);
    return response.data;
};

// ==================== COMPTABILISATION DE LA CAISSE ====================

export const getQuittancesAComptabiliser = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.quittancesAComptabiliser);
    return response.data;
};

export const getQuittancesComptabilisees = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.quittancesComptabilisees);
    return response.data?.quittances || [];
};

export const comptabiliserQuittance = async (id, compteProduitId) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.quittancesGenererEcriture(id), {
        compte_produit_id: compteProduitId
    });
    return response.data;
};

// ==================== CHEQUES ====================

export const getCheques = async (filters = {}) => {
    const params = new URLSearchParams();
    if (filters.est_encaisse !== undefined) params.append('est_encaisse', filters.est_encaisse);
    return lireTout(ROUTES.comptaFinanciere.cheques, Object.fromEntries(params));
};

export const encaisserCheque = async (id) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.chequesEncaisser(id));
    return response.data;
};

// ==================== CAISSE JOURNALIERE ====================

export const getCaissesJournalieres = async () => {
    return lireTout(ROUTES.comptaFinanciere.caisseJournaliere);
};

/**
 * Solde de report autoritaire pour la prochaine ouverture (source de vérité backend).
 * Renvoie { solde_ouverture, source, has_report, ... }.
 */
export const getDernierSoldeCaisse = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.caisseJournaliereDernierSolde);
    return response.data;
};

export const ouvrirCaisse = async (data) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.caisseJournaliereOuvrir, data);
    return response.data;
};

export const fermerCaisse = async (id, data) => {
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.caisseJournaliereFermer(id), data);
    return response.data;
};

// ==================== DEPENSES MENUES ====================

export const getDepensesMenues = async () => {
    return lireTout(ROUTES.comptaFinanciere.depensesMenues);
};

export const createDepenseMenue = async (data) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.depensesMenues, data);
    return response.data;
};

// ==================== INVENTAIRE CAISSE ====================

export const getInventairesCaisse = async () => {
    return lireTout(ROUTES.comptaFinanciere.inventairesCaisse);
};

export const createInventaireCaisse = async (data) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.inventairesCaisse, data);
    return response.data;
};

export const cloreInventaire = async (id, data) => {
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.inventairesCaisseClore(id), data);
    return response.data;
};

// ==================== SORTIES / ACHATS ====================

export const getDemandesAchat = async () => {
    return lireTout(ROUTES.comptaFinanciere.demandesAchat);
};

export const evaluerDemandeAchat = async (id, data) => {
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.demandesAchatEvaluer(id), data);
    return response.data;
};

export const getArbitrageDemandes = async (reserveRatio) => {
    const params = reserveRatio != null ? `?reserve_ratio=${reserveRatio}` : '';
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.demandesAchatArbitrageParId(params));
    return response.data;
};

export const getBonsCommande = async () => {
    return lireTout(ROUTES.comptaFinanciere.bonsCommande);
};

export const createBonCommande = async (data) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.bonsCommande, data);
    return response.data;
};

export const validerBonCommande = async (id) => {
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.bonsCommandeValider(id));
    return response.data;
};

export const approuverBonCommande = async (id) => {
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.bonsCommandeApprouver(id));
    return response.data;
};

export const getFactures = async () => {
    return lireTout(ROUTES.comptaFinanciere.facturesFournisseur);
};

export const getFacturesImpayees = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.facturesFournisseurImpayees);
    return response.data;
};

export const createFacture = async (data) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.facturesFournisseur, data);
    return response.data;
};

export const comptabiliserFacture = async (id, compteChargeId) => {
    const body = compteChargeId ? { compte_charge_id: compteChargeId } : {};
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.facturesFournisseurComptabiliser(id), body);
    return response.data;
};

export const getOrdresPaiement = async () => {
    return lireTout(ROUTES.comptaFinanciere.ordresPaiement);
};

export const createOrdrePaiement = async (data) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.ordresPaiement, data);
    return response.data;
};

export const validerOrdrePaiement = async (id) => {
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.ordresPaiementValider(id));
    return response.data;
};

export const approuverOrdrePaiement = async (id) => {
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.ordresPaiementApprouver(id));
    return response.data;
};

export const refuserOrdrePaiement = async (id, motif) => {
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.ordresPaiementRefuser(id), { motif });
    return response.data;
};

export const executerOrdrePaiement = async (id, motDePasse) => {
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.ordresPaiementExecuter(id), { mot_de_passe: motDePasse });
    return response.data;
};

export const comptabiliserOrdrePaiement = async (id) => {
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.ordresPaiementComptabiliser(id));
    return response.data;
};

// ==================== PISTE D'AUDIT ====================

export const getAuditLogs = async () => {
    const data = await lireTout(ROUTES.comptaFinanciere.auditLog);
    return Array.isArray(data) ? data : (data.results || []);
};

// ==================== ENDPOINTS SPÉCIFIQUES SUPPLÉMENTAIRES ====================

/**
 * Obtenir les statistiques par journal comptable
 */
export const getJournalStatistiques = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.journauxStatistiques);
    return response.data;
};

/**
 * Obtenir toutes les prestations de service enregistrées
 */
export const getPrestationsDeService = async () => {
    return lireTout(ROUTES.comptaFinanciere.prestationsDeService);
};

/**
 * Obtenir les prestations de service spécifiques à un service hospitalier
 */
export const getPrestationsDeServiceByService = async (serviceId) => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.prestationsDeServiceByServiceParId(serviceId));
    return response.data;
};

/**
 * Obtenir les catégories de sorties (dépenses)
 */
export const getCategoriesSortie = async () => {
    return lireTout(ROUTES.comptaFinanciere.categoriesSortie);
};

/**
 * Obtenir le résultat financier ventilé par service hospitalier
 */
export const getResultatParService = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.etatsFinanciersResultatParService);
    return response.data;
};

// ==================== FOURNISSEURS ====================

/**
 * Obtenir la liste de tous les fournisseurs
 */
export const getFournisseurs = async () => {
    return lireTout(ROUTES.comptaFinanciere.fournisseurs);
};

/**
 * Créer un nouveau fournisseur
 * @param {Object} data - { raison_sociale, niu, adresse, telephone, email, actif }
 */
export const createFournisseur = async (data) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.fournisseurs, data);
    return response.data;
};

/**
 * Mettre à jour un fournisseur
 */
export const updateFournisseur = async (id, data) => {
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.fournisseursParId(id), data);
    return response.data;
};

/**
 * Supprimer un fournisseur
 */
export const deleteFournisseur = async (id) => {
    const response = await axiosInstanceCompta.delete(ROUTES.comptaFinanciere.fournisseursParId(id));
    return response.data;
};

/**
 * Obtenir l'historique des commandes d'un fournisseur
 */
export const getFournisseurHistorique = async (id) => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.fournisseursHistorique(id));
    return response.data;
};

// ==================== DEMANDES D'ACHAT ====================

/**
 * Créer une nouvelle demande d'achat
 */
export const createDemandeAchat = async (data) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.demandesAchat, data);
    return response.data;
};

/**
 * Approuver une demande d'achat (Directeur)
 */
export const approuverDemandeAchat = async (id) => {
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.demandesAchatApprouver(id));
    return response.data;
};

export const rejeterDemandeAchat = async (id, data = {}) => {
    const response = await axiosInstanceCompta.patch(ROUTES.comptaFinanciere.demandesAchatRejeter(id), data);
    return response.data;
};

// ==================== CHÈQUES (COMPLÉMENTS) ====================

/**
 * Obtenir les chèques non encaissés
 */
export const getChequesNonEncaisses = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.chequesNonEncaisses);
    return response.data;
};

/**
 * Obtenir les chèques encaissés
 */
export const getChequesEncaisses = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.chequesEncaisses);
    return response.data;
};

/**
 * Créer un chèque (lié à une quittance)
 */
export const createCheque = async (data) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.cheques, data);
    return response.data;
};

// ==================== COMPLÉMENTS DIVERS ====================

/**
 * Obtenir les logs d'audit d'un utilisateur spécifique
 */
export const getAuditLogParUtilisateur = async (userId) => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.auditLogParUtilisateurParId(userId));
    return response.data;
};

/**
 * Obtenir les budgets d'un service hospitalier spécifique
 */
export const getBudgetParService = async (serviceId) => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.budgetsParServiceParId(serviceId));
    return response.data;
};

/**
 * Obtenir les quittances de la semaine
 */
export const getQuittancesDeLaSemaine = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.quittancesDeLaSemaine);
    return response.data;
};

/**
 * Créer une catégorie de sortie
 */
export const createCategorieSortie = async (data) => {
    const response = await axiosInstanceCompta.post(ROUTES.comptaFinanciere.categoriesSortie, data);
    return response.data;
};
