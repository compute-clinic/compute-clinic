import axios from "axios";
import { getToken } from './authToken';
import { getGatewayBaseUrl } from './gatewayUrls';

import { PREFIXES } from '../constants/apiRoutes';
// getGatewayBaseUrl() cible le hostname courant (résolution de tenant par
// sous-domaine) — voir axiosInstance.js / Utils/gatewayUrls.js pour le détail.
const axiosInstanceAccountant = axios.create({
    baseURL: `${getGatewayBaseUrl()}${PREFIXES.comptaFinanciere}`,
    headers: {
        'Content-Type': 'application/json'
    }
});

// Request interceptor to add auth token dynamically on each request
// En mode mock, le token est factice — on ne l'envoie pas pour éviter le rejet 401.
axiosInstanceAccountant.interceptors.request.use(
    (config) => {
        const token = getToken();
        const isMockToken = token && token.startsWith('fake-');
        if (token && !isMockToken) {
            config.headers.Authorization = `Bearer ${token}`;
        }
        return config;
    },
    (error) => {
        return Promise.reject(error);
    }
);

// Response interceptor to handle auth errors and depagination
axiosInstanceAccountant.interceptors.response.use(
    (response) => {
        if (response.data && typeof response.data === 'object' && Array.isArray(response.data.results)) {
            const arr = response.data.results;
            arr.count = response.data.count;
            arr.next = response.data.next;
            arr.previous = response.data.previous;
            response.data = arr;
        }
        return response;
    },
    (error) => {
        if (error.response && error.response.status === 401) {
            console.warn('Session expired or unauthorized. Please login again.');
            // Optionally redirect to login page
            // window.location.href = '/login';
        }
        return Promise.reject(error);
    }
);

export default axiosInstanceAccountant;