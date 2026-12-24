/**
 * Service API pour la Comptabilité Matière
 * Se connecte au backend Fultang pour les opérations de gestion de stock
 */
import axios from "axios";
import { getGatewayBaseUrl } from "../Utils/gatewayUrls";

import { ROUTES, PREFIXES } from '../constants/apiRoutes';
// getGatewayBaseUrl() cible le hostname courant (résolution de tenant par
// sous-domaine) — une URL statique enverrait ces appels vers un hostname
// fixe au lieu du tenant réellement ouvert dans le navigateur.
const GATEWAY_URL = getGatewayBaseUrl();

// Instance Axios pour la comptabilité matière
const apiClient = axios.create({
    baseURL: `${GATEWAY_URL}${PREFIXES.comptaMatiere}`,
    headers: {
        'Content-Type': 'application/json',
    }
});

// Intercepteur pour ajouter le token si disponible
apiClient.interceptors.request.use(
    (config) => {
        const token = localStorage.getItem("token_key_fultang");
        if (token) {
            config.headers.Authorization = `Bearer ${token}`;
        }
        return config;
    },
    (error) => Promise.reject(error)
);

// Helper pour charger toutes les pages d'une API paginée
async function fetchAllPages(endpoint) {
    let allResults = [];
    let url = endpoint;

    while (url) {
        const response = await apiClient.get(url);
        const data = response.data;

        // Si c'est une réponse paginée
        if (data.results) {
            allResults = [...allResults, ...data.results];
            // Extraire le chemin relatif du next URL
            if (data.next) {
                const nextUrl = new URL(data.next);
                url = nextUrl.pathname + nextUrl.search;
            } else {
                url = null;
            }
        } else {
            // Si ce n'est pas paginé, retourner directement
            return data;
        }
    }

    return allResults;
}

// ============================================
// MATÉRIELS MÉDICAUX
// URL Backend: GET /api/materiels-medicaux/
// Opération: Récupération de la liste des consommables médicaux
// ============================================
export const materielMedicalApi = {
    getAll: async () => {
        // Charger toutes les pages
        return await fetchAllPages(ROUTES.comptaMatiere.materielsMedicaux);
    },
    getById: async (id) => {
        const response = await apiClient.get(ROUTES.comptaMatiere.materielsMedicauxParId(id));
        return response.data;
    },
    create: async (data) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.materielsMedicaux, data);
        return response.data;
    },
    update: async (id, data) => {
        const response = await apiClient.put(ROUTES.comptaMatiere.materielsMedicauxParId(id), data);
        return response.data;
    },
    patch: async (id, data) => {
        const response = await apiClient.patch(ROUTES.comptaMatiere.materielsMedicauxParId(id), data);
        return response.data;
    },
    delete: async (id) => {
        const response = await apiClient.delete(ROUTES.comptaMatiere.materielsMedicauxParId(id));
        return response.data;
    },
    deactivate: async (id) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.materielsMedicauxDesactiver(id));
        return response.data;
    },
    reactivate: async (id) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.materielsMedicauxReactiver(id));
        return response.data;
    }
};

// ============================================
// MATÉRIELS DURABLES
// URL Backend: GET /api/materiels-durables/
// Opération: Récupération de la liste des équipements (lits, machines...)
// ============================================
export const materielDurableApi = {
    getAll: async () => {
        const response = await apiClient.get(ROUTES.comptaMatiere.materielsDurables);
        return response.data;
    },
    getById: async (id) => {
        const response = await apiClient.get(ROUTES.comptaMatiere.materielsDurablesParId(id));
        return response.data;
    },
    create: async (data) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.materielsDurables, data);
        return response.data;
    },
    update: async (id, data) => {
        const response = await apiClient.put(ROUTES.comptaMatiere.materielsDurablesParId(id), data);
        return response.data;
    },
    patch: async (id, data) => {
        const response = await apiClient.patch(ROUTES.comptaMatiere.materielsDurablesParId(id), data);
        return response.data;
    },
    delete: async (id) => {
        const response = await apiClient.delete(ROUTES.comptaMatiere.materielsDurablesParId(id));
        return response.data;
    },
    deactivate: async (id) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.materielsDurablesDesactiver(id));
        return response.data;
    },
    reactivate: async (id) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.materielsDurablesReactiver(id));
        return response.data;
    }
};

// ============================================
// ARCHIVES D'INVENTAIRE
// URL Backend: GET /api/archives-inventaire/
// Opération: Historique des inventaires réalisés
// ============================================
export const archiveInventaireApi = {
    getAll: async () => {
        return await fetchAllPages(ROUTES.comptaMatiere.archivesInventaire);
    },
    getById: async (id) => {
        const response = await apiClient.get(ROUTES.comptaMatiere.archivesInventaireParId(id));
        return response.data;
    },
    create: async (data) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.archivesInventaire, data);
        return response.data;
    },
    update: async (id, data) => {
        const response = await apiClient.put(ROUTES.comptaMatiere.archivesInventaireParId(id), data);
        return response.data;
    },
    patch: async (id, data) => {
        const response = await apiClient.patch(ROUTES.comptaMatiere.archivesInventaireParId(id), data);
        return response.data;
    },
    start: async (observations) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.archivesInventaireDemarrer, { observations });
        return response.data;
    },
    cancel: async (id) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.archivesInventaireAnnuler(id));
        return response.data;
    },
    submit: async (id) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.archivesInventaireSoumettre(id));
        return response.data;
    },
    approve: async (id, comment) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.archivesInventaireApprouver(id), { comment });
        return response.data;
    },
    reject: async (id, comment) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.archivesInventaireRejeter(id), { comment });
        return response.data;
    },
    terminer: async (id) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.archivesInventaireTerminer(id));
        return response.data;
    },
    delete: async (id) => {
        const response = await apiClient.delete(ROUTES.comptaMatiere.archivesInventaireParId(id));
        return response.data;
    }
};

// ============================================
// LIGNES D'ARCHIVE D'INVENTAIRE
// URL Backend: GET /api/lignes-archive/
// Opération: Détails des produits pour un inventaire donné
// ============================================
export const ligneArchiveApi = {
    getAll: async () => {
        return await fetchAllPages(ROUTES.comptaMatiere.lignesArchive);
    },
    getByArchive: async (archiveId) => {
        const response = await apiClient.get(`${ROUTES.comptaMatiere.lignesArchive}?archive=${archiveId}`);
        return response.data;
    },
    getById: async (id) => {
        const response = await apiClient.get(ROUTES.comptaMatiere.lignesArchiveParId(id));
        return response.data;
    },
    create: async (data) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.lignesArchive, data);
        return response.data;
    },
    saveCounts: async (updates) => {
        const response = await apiClient.put(ROUTES.comptaMatiere.lignesArchiveSaisieEnLot, { updates });
        return response.data;
    },
    update: async (id, data) => {
        const response = await apiClient.put(ROUTES.comptaMatiere.lignesArchiveParId(id), data);
        return response.data;
    },
    patch: async (id, data) => {
        const response = await apiClient.patch(ROUTES.comptaMatiere.lignesArchiveParId(id), data);
        return response.data;
    },
    delete: async (id) => {
        const response = await apiClient.delete(ROUTES.comptaMatiere.lignesArchiveParId(id));
        return response.data;
    }
};

// ============================================
// SORTIES
// URL Backend: GET /api/sorties/
// Opération: Gestion des sorties de stock vers les services
// ============================================
export const sortieApi = {
    getAll: async () => {
        return await fetchAllPages(ROUTES.comptaMatiere.sorties);
    },
    getById: async (id) => {
        const response = await apiClient.get(ROUTES.comptaMatiere.sortiesParId(id));
        return response.data;
    },
    create: async (data) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.sorties, data);
        return response.data;
    },
    // En-tête + lignes en une seule transaction côté serveur (CM-S1-02)
    enregistrer: async (data) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.sortiesEnregistrer, data);
        return response.data;
    },
    update: async (id, data) => {
        const response = await apiClient.put(ROUTES.comptaMatiere.sortiesParId(id), data);
        return response.data;
    },
    delete: async (id) => {
        const response = await apiClient.delete(ROUTES.comptaMatiere.sortiesParId(id));
        return response.data;
    }
};

// ============================================
// LIGNES DE SORTIE
// URL Backend: GET /api/lignes-sortie/
// Opération: Détail des produits contenus dans une sortie
// ============================================
export const ligneSortieApi = {
    getAll: async () => {
        return await fetchAllPages(ROUTES.comptaMatiere.lignesSortie);
    },
    getBySortie: async (sortieId) => {
        const response = await apiClient.get(`${ROUTES.comptaMatiere.lignesSortie}?sortie=${sortieId}`);
        return response.data;
    },
    create: async (data) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.lignesSortie, data);
        return response.data;
    },
    delete: async (id) => {
        const response = await apiClient.delete(ROUTES.comptaMatiere.lignesSortieParId(id));
        return response.data;
    }
};

// ============================================
// RAPPORTS
// URL Backend: GET /api/rapports/
// Opération: Rapports générés par le système ou les utilisateurs
// ============================================
export const rapportApi = {
    getAll: async () => {
        return await fetchAllPages(ROUTES.comptaMatiere.rapports);
    },
    // Récupérer les rapports envoyés par un utilisateur
    getSentBy: async (userId) => {
        const response = await apiClient.get(ROUTES.comptaMatiere.rapportsSent, { params: { user_id: userId } });
        return response.data;
    },
    // Récupérer les rapports reçus par un utilisateur
    getReceivedBy: async (userId) => {
        const response = await apiClient.get(ROUTES.comptaMatiere.rapportsReceived, { params: { user_id: userId } });
        return response.data;
    },
    // Récupérer tous les rapports d'un utilisateur (envoyés + reçus)
    getByUser: async (userId) => {
        const [sentRes, receivedRes] = await Promise.all([
            apiClient.get(ROUTES.comptaMatiere.rapportsSent, { params: { user_id: userId } }),
            apiClient.get(ROUTES.comptaMatiere.rapportsReceived, { params: { user_id: userId } }),
        ]);
        const sent = sentRes.data;
        const received = receivedRes.data;
        return {
            sent: Array.isArray(sent) ? sent : (sent?.results || []),
            received: Array.isArray(received) ? received : (received?.results || []),
        };
    },
    getById: async (id) => {
        const response = await apiClient.get(ROUTES.comptaMatiere.rapportsParId(id));
        return response.data;
    },
    create: async (data) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.rapports, data);
        return response.data;
    },
    update: async (id, data) => {
        const response = await apiClient.put(ROUTES.comptaMatiere.rapportsParId(id), data);
        return response.data;
    },
    patch: async (id, data) => {
        const response = await apiClient.patch(ROUTES.comptaMatiere.rapportsParId(id), data);
        return response.data;
    },
    marquerLu: async (id) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.rapportsMarkRead(id));
        return response.data;
    },
    delete: async (id) => {
        const response = await apiClient.delete(ROUTES.comptaMatiere.rapportsParId(id));
        return response.data;
    }
};

export function getPersonnelId() {
    return localStorage.getItem("personnel_id") || "";
}

export const besoinApi = {
    getAll: async () => {
        return await fetchAllPages(ROUTES.comptaMatiere.besoins);
    },
    getById: async (id) => {
        const response = await apiClient.get(ROUTES.comptaMatiere.besoinsParId(id));
        return response.data;
    },
    create: async (data) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.besoins, data);
        return response.data;
    },
    update: async (id, data) => {
        const response = await apiClient.put(ROUTES.comptaMatiere.besoinsParId(id), data);
        return response.data;
    },
    patch: async (id, data) => {
        const response = await apiClient.patch(ROUTES.comptaMatiere.besoinsParId(id), data);
        return response.data;
    },
    valider: async (id, data = {}) => {
        const response = await apiClient.patch(ROUTES.comptaMatiere.besoinsParId(id), { ...data, statut: "EN_COURS" });
        return response.data;
    },
    rejeter: async (id, commentaire) => {
        const response = await apiClient.patch(ROUTES.comptaMatiere.besoinsParId(id), {
            statut: "REJETE",
            commentaire_directeur: commentaire
        });
        return response.data;
    },
    // Circuit contrôlé par le serveur (Sprint 2) : un rejet exige son motif
    changerStatut: async (id, statut, commentaire = "") => {
        const response = await apiClient.post(ROUTES.comptaMatiere.besoinsChangerStatut(id), { statut, commentaire });
        return response.data;
    },
    // Évaluation sur le stock réel, calculée par le serveur (EVA-2)
    evaluation: async (id) => {
        const response = await apiClient.get(ROUTES.comptaMatiere.besoinsEvaluation(id));
        return response.data;
    },
    traiter: async (id, data = {}) => {
        const response = await apiClient.patch(ROUTES.comptaMatiere.besoinsParId(id), { ...data, statut: "TRAITE" });
        return response.data;
    },
    delete: async (id) => {
        const response = await apiClient.delete(ROUTES.comptaMatiere.besoinsParId(id));
        return response.data;
    }
};

// ============================================
// LIGNES DE BESOIN
// ============================================
export const ligneBesoinApi = {
    getAll: async () => {
        const response = await apiClient.get(ROUTES.comptaMatiere.lignesBesoin);
        return response.data;
    },
    getByBesoin: async (besoinId) => {
        const response = await apiClient.get(`${ROUTES.comptaMatiere.lignesBesoin}?besoin=${besoinId}`);
        return response.data;
    },
    create: async (data) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.lignesBesoin, data);
        return response.data;
    },
    delete: async (id) => {
        const response = await apiClient.delete(ROUTES.comptaMatiere.lignesBesoinParId(id));
        return response.data;
    }
};

// ============================================
// LIVRAISONS
// ============================================
export const livraisonApi = {
    getAll: async () => {
        return await fetchAllPages(ROUTES.comptaMatiere.livraisons);
    },
    getById: async (id) => {
        const response = await apiClient.get(ROUTES.comptaMatiere.livraisonsParId(id));
        return response.data;
    },
    create: async (data) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.livraisons, data);
        return response.data;
    },
    // En-tête + nouveaux articles + lignes en une seule transaction côté serveur (CM-S3-02)
    registerComplete: async (data) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.livraisonsEnregistrer, data);
        return response.data;
    },
    update: async (id, data) => {
        const response = await apiClient.put(ROUTES.comptaMatiere.livraisonsParId(id), data);
        return response.data;
    },
    delete: async (id) => {
        const response = await apiClient.delete(ROUTES.comptaMatiere.livraisonsParId(id));
        return response.data;
    }
};

// ============================================
// LIGNES DE LIVRAISON
// ============================================
export const ligneLivraisonApi = {
    getAll: async () => {
        return await fetchAllPages(ROUTES.comptaMatiere.lignesLivraison);
    },
    getByLivraison: async (livraisonId) => {
        const response = await apiClient.get(`${ROUTES.comptaMatiere.lignesLivraison}?livraison=${livraisonId}`);
        return response.data;
    },
    create: async (data) => {
        const response = await apiClient.post(ROUTES.comptaMatiere.lignesLivraison, data);
        return response.data;
    },
    delete: async (id) => {
        const response = await apiClient.delete(ROUTES.comptaMatiere.lignesLivraisonParId(id));
        return response.data;
    }
};

// ============================================
// FONCTIONS HELPERS POUR DASHBOARD
// ============================================

/**
 * Récupère les statistiques du dashboard pharmacien
 */
export async function getPharmacistDashboardStats() {
    try {
        // Récupérer les matériels médicaux
        const medications = await materielMedicalApi.getAll();
        const medsArray = Array.isArray(medications) ? medications : (medications.results || []);

        // Récupérer les sorties du jour (ventes)
        const sorties = await sortieApi.getAll();
        const sortiesArray = Array.isArray(sorties) ? sorties : (sorties.results || []);

        const today = new Date().toISOString().split('T')[0];
        const todaySales = sortiesArray.filter(s =>
            s.date_sortie?.startsWith(today) && s.motif_sortie === 'VENTE'
        );

        // Calculer les statistiques
        const lowStock = medsArray.filter(m => (m.quantite_stock || 0) <= (m.seuil_alerte || 20));

        return {
            medications: medsArray,
            todaySales: todaySales,
            totalMedications: medsArray.length,
            lowStock: lowStock.length,
            salesCount: todaySales.length
        };
    } catch (error) {
        console.error("Erreur lors de la récupération des stats pharmacien:", error);
        throw error;
    }
}

// Client personnel (service Personnel via gateway, pas compta matière)
const personnelClient = axios.create({
    baseURL: `${GATEWAY_URL}${PREFIXES.personnel}`,
    headers: { 'Content-Type': 'application/json' },
});

personnelClient.interceptors.request.use(
    (config) => {
        const token = localStorage.getItem("token_key_fultang");
        if (token) {
            config.headers.Authorization = `Bearer ${token}`;
        }
        return config;
    },
    (error) => Promise.reject(error)
);

// ============================================
// PERSONNEL (service Personnel /personnel/personnel/)
// ============================================
export const personnelApi = {
    getAll: async () => {
        const response = await personnelClient.get(ROUTES.personnel.personnel, { params: { page_size: 1000 } });
        return response.data.results || response.data;
    },
    getById: async (id) => {
        const response = await personnelClient.get(ROUTES.personnel.personnelParId(id));
        return response.data;
    }
};

// Alias utilisés par PharmacyNeeds.jsx et pages legacy
export const getAllBesoins = (...args) => besoinApi.getAll(...args);
export const createBesoin = (...args) => besoinApi.create(...args);
export const createLigneBesoin = (...args) => ligneBesoinApi.create(...args);
export const getAllMateriels = (...args) => materielMedicalApi.getAll(...args);
export const getLignesBesoin = (besoinId) => ligneBesoinApi.getByBesoin(besoinId);

export default apiClient;
