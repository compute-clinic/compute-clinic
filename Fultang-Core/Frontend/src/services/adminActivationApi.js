import axios from "axios";

import { ROUTES, urlPasserelle } from '../constants/apiRoutes';
/**
 * Onboarding admin sécurisé (Cycle de vie du tenant) — appels PUBLICS,
 * avant toute authentification. `axios` brut (pas `axiosInstance`) :
 * comme `PlatformAdminLogin.jsx`, aucun intercepteur de session n'a de
 * sens ici (aucun JWT en jeu à ce stade).
 *
 * Consomme service-personnel via la Gateway (`/personnel/**`) :
 * GET/POST /personnel/activate-admin/verify/ et /activate/ — voir
 * service_personnel/api/views.py::AdminActivationVerifyView/CompleteView.
 */

export const verifyAdminActivationToken = async (tenantId, token) => {
    const response = await axios.get(urlPasserelle('personnel', ROUTES.personnel.activateAdminVerify), {
        params: { tenant_id: tenantId, token },
    });
    return response.data;
};

export const completeAdminActivation = async (tenantId, token, username, password, passwordConfirm) => {
    const response = await axios.post(urlPasserelle('personnel', ROUTES.personnel.activateAdminActivate), {
        tenant_id: tenantId,
        token,
        username,
        password,
        password_confirm: passwordConfirm,
    });
    return response.data;
};
