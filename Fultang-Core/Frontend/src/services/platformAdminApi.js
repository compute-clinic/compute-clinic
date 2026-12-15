import axiosInstance from '../Utils/axiosInstance';

import { ROUTES, urlPasserelle } from '../constants/apiRoutes';
/**
 * Service API pour le back-office Platform Admin.
 * Centralise les appels vers le Tenant Registry (tenant-service), via la
 * Gateway (préfixe /tenants/**), réservés au rôle PLATFORM_ADMIN côté
 * backend (voir tenant-service/tenants/permissions.py::IsPlatformAdmin).
 */


/**
 * Liste tous les tenants du registre.
 * @returns {Promise<Array>} Liste des tenants {id, name, identifier, status, created_at}
 */
export const getAllTenants = async () => {
    const response = await axiosInstance.get(urlPasserelle('tenants', ROUTES.tenants.tenants));
    return response.data;
};

/**
 * Liste tous les services du catalogue plateforme.
 * @returns {Promise<Array>} Liste des services {code, name, status, created_at}
 */
export const getAllPlatformServices = async () => {
    const response = await axiosInstance.get(urlPasserelle('tenants', ROUTES.tenants.platformServices));
    return response.data;
};

/**
 * Crée un nouveau tenant.
 * @param {Object} payload {name, identifier, address?, phone?, email?, logo_url?, allow_clinical_agent_export?}
 * @returns {Promise<Object>} Le tenant créé
 */
export const createTenant = async (payload) => {
    const response = await axiosInstance.post(urlPasserelle('tenants', ROUTES.tenants.tenants), payload);
    return response.data;
};

/**
 * Récupère un tenant par son id.
 * @param {string} id
 * @returns {Promise<Object>} Le tenant
 */
export const getTenant = async (id) => {
    const response = await axiosInstance.get(urlPasserelle('tenants', ROUTES.tenants.tenantsParId(id)));
    return response.data;
};

/**
 * Met à jour partiellement un tenant (profil et/ou configuration technique).
 * @param {string} id
 * @param {Object} payload champs à modifier
 * @returns {Promise<Object>} Le tenant mis à jour
 */
export const updateTenant = async (id, payload) => {
    const response = await axiosInstance.patch(urlPasserelle('tenants', ROUTES.tenants.tenantsParId(id)), payload);
    return response.data;
};

/**
 * Suspend ou réactive un établissement (Cycle de vie du tenant, Phase 3).
 *
 * `confirmation` (double confirmation renforcée) : requis par le backend
 * UNIQUEMENT pour une suspension (`newStatus === "INACTIVE"`) — doit être
 * le nom exact du tenant, revérifié côté serveur (jamais une confiance
 * dans la seule saisie frontend).
 * @param {string} id
 * @param {"ACTIVE"|"INACTIVE"} newStatus
 * @param {string} [confirmation]
 * @returns {Promise<Object>} Le tenant mis à jour
 */
export const updateTenantStatus = async (id, newStatus, confirmation) => {
    const response = await axiosInstance.patch(urlPasserelle('tenants', ROUTES.tenants.tenantsStatus(id)), {
        status: newStatus,
        ...(confirmation ? { confirmation } : {}),
    });
    return response.data;
};

/**
 * Provisionne les bases de données d'un tenant pour les services plateforme donnés.
 * @param {string} id
 * @param {string[]} serviceCodes ex. ["PERSONNEL","MEDICAL","COMPTA","COMPTA_MATIERE","INFRASTRUCTURE"]
 * @returns {Promise<Object>} {tenant, results: [{service, status, database_name, detail}, ...]}
 */
export const provisionTenant = async (id, serviceCodes) => {
    const response = await axiosInstance.post(urlPasserelle('tenants', ROUTES.tenants.tenantsProvision(id)), { services: serviceCodes });
    return response.data;
};

/**
 * Liste le catalogue complet des services fonctionnels (ordonné par display_order).
 * @returns {Promise<Array>} [{code, name, status, display_order, created_at}, ...]
 */
export const getFunctionalServiceCatalog = async () => {
    const response = await axiosInstance.get(urlPasserelle('tenants', ROUTES.tenants.functionalServices));
    return response.data;
};

/**
 * Liste la configuration des services fonctionnels d'un tenant donné (fusionnée
 * avec le catalogue : chaque entrée du catalogue apparaît toujours).
 * @param {string} id
 * @returns {Promise<Array>} [{code, name, display_order, enabled}, ...]
 */
export const getTenantFunctionalServices = async (id) => {
    const response = await axiosInstance.get(urlPasserelle('tenants', ROUTES.tenants.tenantsFunctionalServices(id)));
    return response.data;
};

/**
 * Définit en une fois l'état (activé/désactivé) de plusieurs services
 * fonctionnels pour un tenant. Tout ou rien côté backend.
 * @param {string} id
 * @param {Array<{code:string, enabled:boolean}>} services
 * @returns {Promise<Array>} Liste complète mise à jour (même forme que getTenantFunctionalServices)
 */
export const bulkSetTenantFunctionalServices = async (id, services) => {
    const response = await axiosInstance.post(urlPasserelle('tenants', ROUTES.tenants.tenantsFunctionalServicesBulk(id)), { services });
    return response.data;
};

/**
 * Même opération que `bulkSetTenantFunctionalServices`, mais pour un
 * établissement DÉJÀ EN PRODUCTION (fiche d'un tenant existant) — double
 * confirmation renforcée : requiert `confirmation` dès qu'au moins un
 * service est désactivé (codes désactivés triés, joints par une virgule),
 * revérifié côté backend. Ne remplace PAS `bulkSetTenantFunctionalServices`,
 * toujours utilisé tel quel par l'étape 3 du wizard de création (aucune
 * confirmation exigée là, mission §5.2).
 * @param {string} id
 * @param {Array<{code:string, enabled:boolean}>} services
 * @param {string} [confirmation]
 * @returns {Promise<Array>}
 */
export const bulkSetTenantFunctionalServicesConfirmed = async (id, services, confirmation) => {
    const response = await axiosInstance.post(urlPasserelle('tenants', ROUTES.tenants.tenantsFunctionalServicesBulkConfirmed(id)), {
        services,
        ...(confirmation ? { confirmation } : {}),
    });
    return response.data;
};

/**
 * Active/désactive un unique service fonctionnel pour un tenant.
 * @param {string} id
 * @param {string} code
 * @param {boolean} enabled
 * @returns {Promise<Array>} Liste complète mise à jour (même forme que getTenantFunctionalServices)
 */
export const toggleTenantFunctionalService = async (id, code, enabled) => {
    const response = await axiosInstance.patch(urlPasserelle('tenants', ROUTES.tenants.tenantsFunctionalServicesParId(id, code)), { enabled });
    return response.data;
};

/**
 * Crée le compte administrateur initial d'un tenant (service-personnel) et
 * lui envoie un email de bienvenue avec des identifiants temporaires.
 * @param {string} id
 * @param {Object} payload {nom, prenom?, email}
 * @returns {Promise<Object>} {tenant, admin_created, admin_detail, email_sent, email_detail}
 */
export const provisionTenantAdmin = async (id, payload) => {
    const response = await axiosInstance.post(urlPasserelle('tenants', ROUTES.tenants.tenantsProvisionAdmin(id)), payload);
    return response.data;
};

export const getPrimaryTenantAdmin = async (id) => {
    const response = await axiosInstance.get(urlPasserelle('tenants', ROUTES.tenants.tenantsPrimaryAdmin(id)));
    return response.data.admin;
};

export const updatePrimaryTenantAdmin = async (id, payload) => {
    const response = await axiosInstance.patch(urlPasserelle('tenants', ROUTES.tenants.tenantsPrimaryAdmin(id)), payload);
    return response.data.admin;
};

export const resendTenantAdminActivation = async (id, email) => {
    const response = await axiosInstance.post(urlPasserelle('tenants', ROUTES.tenants.tenantsResendAdminActivation(id)), email ? { email } : {});
    return response.data;
};

/**
 * Envoie (remplace) le logo d'un tenant.
 * @param {string} id
 * @param {File} file image, 2 Mo max
 * @returns {Promise<Object>} Le tenant mis à jour (avec logo_display_url)
 */
export const uploadTenantLogo = async (id, file) => {
    const formData = new FormData();
    formData.append("file", file);
    const response = await axiosInstance.post(urlPasserelle('tenants', ROUTES.tenants.tenantsLogo(id)), formData, {
        headers: { "Content-Type": "multipart/form-data" },
    });
    return response.data;
};

/**
 * Supprime le logo (téléversé) d'un tenant.
 * @param {string} id
 * @returns {Promise<Object>} Le tenant mis à jour
 */
export const deleteTenantLogo = async (id) => {
    const response = await axiosInstance.delete(urlPasserelle('tenants', ROUTES.tenants.tenantsLogo(id)));
    return response.data;
};

/**
 * Liste les bases de données (par service plateforme) d'un tenant.
 * @param {string} id
 * @returns {Promise<Array>} [{id, tenant, service, database_name, host, port, status, secret_reference, created_at, updated_at}, ...]
 */
export const getTenantDatabases = async (id) => {
    const response = await axiosInstance.get(urlPasserelle('tenants', ROUTES.tenants.tenantDatabases), { params: { tenant: id } });
    return response.data;
};

/**
 * Supprime DÉFINITIVEMENT un tenant (Cycle de vie du tenant, Phase 4) :
 * archive puis efface irréversiblement ses 5 bases de données et son
 * entrée du registre. Différent de `updateTenantStatus(id, "INACTIVE")`
 * (suspension, réversible, tout est conservé) — voir MULTITENANT_ARCHITECTURE.md.
 *
 * `confirmation` (double confirmation renforcée) : requis par le backend,
 * doit être le nom exact du tenant — revérifié côté serveur.
 * @param {string} id
 * @param {string} confirmation
 * @returns {Promise<Object>} {deletion_record_id, tenant_id, tenant_identifier, status, archive_reference, completed_at}
 */
export const deleteTenantPermanently = async (id, confirmation) => {
    const response = await axiosInstance.post(urlPasserelle('tenants', ROUTES.tenants.tenantsDelete(id)), { confirmation });
    return response.data;
};

/**
 * Liste le journal des actions d'administration (audit trail).
 * @param {Object} [params] {tenant?, actor?, action?, date_from?, date_to?}
 * @returns {Promise<Array>} [{id, actor_id, actor_email, action, target_tenant_id, target_tenant_identifier, description, metadata, created_at}, ...]
 */
export const getAdminLogs = async (params = {}) => {
    const response = await axiosInstance.get(urlPasserelle('tenants', ROUTES.tenants.adminLogs), { params });
    return response.data;
};

// ---------------------------------------------------------------- réglages métier (document de l'Axe 1)

/** Catalogue des réglages, catégories et réglages demandés à la création (sans établissement). */
export const getCatalogueReglages = async () => {
    const response = await axiosInstance.get(urlPasserelle('tenants', ROUTES.tenants.modelesEtablissementCatalogue));
    return response.data;
};

/** Réglages d'un établissement : version en vigueur, catalogue, catégories. */
export const getReglagesEtablissement = async (id) => {
    const response = await axiosInstance.get(urlPasserelle('tenants', ROUTES.tenants.tenantsParametres(id)));
    return response.data;
};

/** Nouvelle version des réglages d'un établissement. */
export const modifierReglagesEtablissement = async (id, valeurs, motif) => {
    const response = await axiosInstance.patch(urlPasserelle('tenants', ROUTES.tenants.tenantsParametres(id)), { valeurs, motif });
    return response.data;
};

export const getHistoriqueReglagesEtablissement = async (id) => {
    const response = await axiosInstance.get(urlPasserelle('tenants', ROUTES.tenants.tenantsParametresHistorique(id)));
    return response.data;
};

/** Étape « Fonctionnement » de la création : première version préremplie par un modèle. */
export const initialiserReglagesEtablissement = async (id, modele, valeurs) => {
    const response = await axiosInstance.post(urlPasserelle('tenants', ROUTES.tenants.tenantsParametresInitialiser(id)), { modele, valeurs });
    return response.data;
};

const _liste = (data) => (Array.isArray(data) ? data : data?.results || []);

export const getModelesEtablissement = async () => {
    const response = await axiosInstance.get(urlPasserelle('tenants', ROUTES.tenants.modelesEtablissement));
    return _liste(response.data);
};

export const modifierModeleEtablissement = async (id, donnees) => {
    const response = await axiosInstance.patch(urlPasserelle('tenants', ROUTES.tenants.modelesEtablissementParId(id)), donnees);
    return response.data;
};

export const dupliquerModeleEtablissement = async (id, nom) => {
    const response = await axiosInstance.post(urlPasserelle('tenants', ROUTES.tenants.modelesEtablissementDupliquer(id)), { nom });
    return response.data;
};

export const supprimerModeleEtablissement = async (id) => {
    await axiosInstance.delete(urlPasserelle('tenants', ROUTES.tenants.modelesEtablissementParId(id)));
};
