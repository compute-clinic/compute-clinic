import axiosInstance from '../Utils/axiosInstance';

import { ROUTES, urlPasserelle } from '../constants/apiRoutes';

export const getAllBatiments = async () => {
    const response = await axiosInstance.get(urlPasserelle('infrastructure', ROUTES.infrastructure.batiments));
    return response.data;
};

export const createBatiment = async (data) => {
    const response = await axiosInstance.post(urlPasserelle('infrastructure', ROUTES.infrastructure.batiments), data);
    return response.data;
};

export const getAllEtages = async (batimentId) => {
    const params = batimentId ? { batiment: batimentId } : {};
    const response = await axiosInstance.get(urlPasserelle('infrastructure', ROUTES.infrastructure.etages), { params });
    return response.data;
};

export const createEtage = async (data) => {
    const response = await axiosInstance.post(urlPasserelle('infrastructure', ROUTES.infrastructure.etages), data);
    return response.data;
};

export const getTypesBatiment = async () => {
    const response = await axiosInstance.get(urlPasserelle('infrastructure', ROUTES.infrastructure.typesBatiment));
    return response.data;
};

/** Bâtiments → étages → salles en une réponse, avec le nom réel des services (IP-S1-06). */
export const getArborescence = async () => {
    const response = await axiosInstance.get(urlPasserelle('infrastructure', ROUTES.infrastructure.arborescence));
    return response.data;
};
