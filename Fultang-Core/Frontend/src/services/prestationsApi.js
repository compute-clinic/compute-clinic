import axiosInstanceCompta from '../Utils/axiosInstanceCompta';

import { ROUTES } from '../constants/apiRoutes';
/** Catalogue prestations examens (CORR-A3-016) */
export const getExamPrestations = async () => {
    const response = await axiosInstanceCompta.get(ROUTES.comptaFinanciere.prestationsDeService);
    const raw = response.data?.results || response.data || [];
    return raw.filter(
        (p) => p.actif !== false && ['laboratoire', 'imagerie'].includes(p.type_prestation),
    );
};
