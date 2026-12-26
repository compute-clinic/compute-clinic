import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import LanguageDetector from 'i18next-browser-languagedetector';
import en from './locales/en.json';
import fr from './locales/fr.json';

/**
 * Configuration i18next pour l'internationalisation de l'application.
 * 
 * Fonctionnalites:
 * - Français par défaut : l'application est écrite en français, et la langue du
 *   navigateur (souvent « en-US ») mélangeait écrans traduits en anglais et textes
 *   français (recette du 26/12). L'anglais reste au choix de l'agent (sélecteur
 *   de l'en-tête), gardé dans localStorage.
 * - « en-US », « fr-CM »… sont ramenés à « en », « fr » : l'en-tête montre alors
 *   la vraie langue affichée.
 */

const resources = {
    en: {
        translation: en
    },
    fr: {
        translation: fr
    }
};

// Une langue gardée avec une région (« en-US ») vient de l'ancienne détection par le
// navigateur, jamais du sélecteur (qui enregistre « fr » ou « en ») : on l'oublie.
try {
    const gardee = localStorage.getItem('i18nextLng');
    if (gardee && gardee.includes('-')) localStorage.removeItem('i18nextLng');
} catch {
    // localStorage indisponible : la langue par défaut s'applique.
}

i18n
    .use(LanguageDetector)
    .use(initReactI18next)
    .init({
        resources,
        fallbackLng: 'fr',
        supportedLngs: ['fr', 'en'],
        nonExplicitSupportedLngs: true,
        load: 'languageOnly',
        debug: false,

        detection: {
            order: ['localStorage'],
            caches: ['localStorage'],
            lookupLocalStorage: 'i18nextLng',
        },

        interpolation: {
            escapeValue: false,
        },

        react: {
            useSuspense: true,
        }
    });

export default i18n;
