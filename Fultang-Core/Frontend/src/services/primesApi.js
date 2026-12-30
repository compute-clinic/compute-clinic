import axiosInstance from '../Utils/axiosInstance';

import { ROUTES, urlPasserelle } from '../constants/apiRoutes';

export const getPrimes = async (filters = {}) => {
    const response = await axiosInstance.get(urlPasserelle('personnel', ROUTES.personnel.primes), { params: filters });
    return response.data;
};

export const createPrime = async (data) => {
    const response = await axiosInstance.post(urlPasserelle('personnel', ROUTES.personnel.primes), data);
    return response.data;
};

export const deletePrime = async (id) => {
    await axiosInstance.delete(urlPasserelle('personnel', ROUTES.personnel.primesParId(id)));
};

/** Arrêter une prime (date de fin) ou la corriger. */
export const updatePrime = async (id, data) => {
    const response = await axiosInstance.patch(urlPasserelle('personnel', ROUTES.personnel.primesParId(id)), data);
    return response.data;
};
