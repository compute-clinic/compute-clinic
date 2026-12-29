import { useEffect, useState } from "react";
import { BrowserRouter } from "react-router-dom";
import { ConfigProvider } from "antd";
import frFR from "antd/locale/fr_FR";
import enUS from "antd/locale/en_US";
import dayjs from "dayjs";
import "dayjs/locale/fr";
import { useTranslation } from "react-i18next";
import { AppRoute } from "./Router/AppRouter.jsx";
import { FultangProvider } from "./Utils/Provider.jsx";
import { FeedbackProvider } from "./contexts/FeedbackContext.jsx";
import { FultangGlobalErrorOverlay } from "./GlobalComponents/FultangGlobalErrorOverlay.jsx";

/**
 * Langue des composants antd (calendriers, pagination, confirmations) et des dates dayjs :
 * elle suit la langue choisie dans l'en-tête (avant : « December 2026 » sur un écran en français).
 */
function useLangueDesComposants() {
    const { i18n } = useTranslation();
    const langue = (i18n.resolvedLanguage || i18n.language || "fr").startsWith("en") ? "en" : "fr";
    const [locale, setLocale] = useState(langue === "en" ? enUS : frFR);
    useEffect(() => {
        dayjs.locale(langue);
        setLocale(langue === "en" ? enUS : frFR);
    }, [langue]);
    return locale;
}

export default function App() {
    const locale = useLangueDesComposants();
    return (
        <ConfigProvider locale={locale}>
            <FultangProvider>
                <FeedbackProvider>
                    <BrowserRouter>
                        <div className='min-h-screen overflow-y-auto overflow-x-hidden'>
                            <AppRoute />
                        </div>
                        <FultangGlobalErrorOverlay />
                    </BrowserRouter>
                </FeedbackProvider>
            </FultangProvider>
        </ConfigProvider>
    )
}
