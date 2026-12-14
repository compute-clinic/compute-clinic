/**
 * Stock de la pharmacie (comptabilité matière) vu depuis les écrans du pharmacien.
 *
 * - PHA-3 : le stock était demandé à une adresse inexistante (« /medicaments/ »),
 *   d'où « Stock inconnu » même pour un médicament présent dans la liste.
 * - Lecture seule : la délivrance (vérification du stock, vente, baisse du stock)
 *   est faite par le serveur.
 *
 * Correspondance prescription → article : même règle que la caisse
 * (fultang-compta-financiere/apps/integration/medical_client.py, trouver_medicament).
 */
import { materielMedicalApi } from '../services/comptabiliteMatiereApi.js';

const normaliser = (t) => String(t || '')
    .normalize('NFKD').replace(/[̀-ͯ]/g, '')
    .toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();

export const quantiteNombre = (valeur) => {
    const m = String(valeur ?? '').match(/\d+/);
    return m ? Math.max(1, parseInt(m[0], 10)) : 1;
};

let cache = null;
let cacheDate = 0;

export const chargerCatalogue = async (forcer = false) => {
    if (!forcer && cache && Date.now() - cacheDate < 30000) return cache;
    const data = await materielMedicalApi.getAll();
    cache = Array.isArray(data) ? data : (data?.results || []);
    cacheDate = Date.now();
    return cache;
};

/** Article de la pharmacie correspondant au nom prescrit, ou null. */
export const trouverArticle = (nom, catalogue) => {
    const cible = normaliser(nom);
    if (!cible) return null;
    let meilleur = null;
    for (const m of catalogue || []) {
        const n = normaliser(m.nom_Materiel || m.nom);
        if (!n) continue;
        if (n === cible) return m;
        if ((cible.includes(n) || n.includes(cible))
            && (!meilleur || n.length > normaliser(meilleur.nom_Materiel).length)) {
            meilleur = m;
        }
    }
    return meilleur;
};

/** { article, stock, suffisant } pour un médicament prescrit. */
export const etatStock = async (nom, quantite = 1, forcer = false) => {
    const catalogue = await chargerCatalogue(forcer);
    const article = trouverArticle(nom, catalogue);
    const stock = article ? Number(article.quantite_stock) || 0 : 0;
    return { article, stock, suffisant: !!article && stock >= quantite };
};

// La vente (sortie de stock) est enregistrée par le serveur au moment de la délivrance
// (suivi médical -> comptabilité matière), jamais par l'écran.
