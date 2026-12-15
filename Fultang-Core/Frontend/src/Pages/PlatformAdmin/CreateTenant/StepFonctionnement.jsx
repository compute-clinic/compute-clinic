import { useEffect, useState } from "react";
import PropTypes from "prop-types";
import { ArrowLeft, ArrowRight, Loader2, Check } from "lucide-react";
import { getCatalogueReglages, getModelesEtablissement } from "../../../services/platformAdminApi.js";
import { formatApiError } from "../../../Utils/formatApiError.js";
import { ChampReglage } from "../../../GlobalComponents/Reglages/ChampReglage.jsx";
import { valeurLisible } from "../../../GlobalComponents/Reglages/reglagesOutils.js";

const renseigne = (v) => v !== undefined && v !== null && v !== "";

/**
 * Étape « Fonctionnement » de la création d'un établissement (document de l'Axe 1,
 * section 5.3) : le modèle d'établissement, qui préremplit les réglages, puis les
 * réglages à connaître avant le premier patient (point d'encaissement et ordre caisse /
 * paramètres, validité d'une consultation, paiement aux urgences, assurance).
 * Ce que le modèle ne tranche pas (ex. la validité dans un hôpital public) est demandé.
 *
 * value : { modele: id | "aucun" | undefined (pas encore choisi), valeurs: {...} }
 */
export function StepFonctionnement({ value, onChange, onNext, onBack }) {
    const [catalogue, setCatalogue] = useState(null);
    const [modeles, setModeles] = useState([]);
    const [erreur, setErreur] = useState("");
    const [tentative, setTentative] = useState(false);

    useEffect(() => {
        Promise.all([getCatalogueReglages(), getModelesEtablissement()])
            .then(([c, m]) => {
                setCatalogue(c);
                setModeles(m);
            })
            .catch((e) => setErreur(formatApiError(e, "Impossible de charger les modèles d'établissement.")));
    }, []);

    if (erreur) return <p className="text-sm text-red-600">{erreur}</p>;
    if (!catalogue) return <div className="flex justify-center py-10"><Loader2 className="w-6 h-6 animate-spin text-gray-400" /></div>;

    const parCle = Object.fromEntries(catalogue.catalogue.map((e) => [e.cle, e]));
    const modele = modeles.find((m) => m.id === value.modele) || null;
    const choisi = value.modele !== undefined;
    const demandesPar = (m) => [...new Set([...catalogue.creation, ...(m?.a_demander || [])])];
    const aDemander = demandesPar(modele);
    const prereglages = Object.entries(modele?.valeurs || {}).filter(([cle]) => !aDemander.includes(cle));
    const manquants = aDemander.filter((cle) => !renseigne(value.valeurs[cle]));

    const choisirModele = (m) => {
        // Le modèle préremplit ses valeurs ; ce qu'il demande explicitement reste à choisir.
        const valeurs = {};
        demandesPar(m).forEach((cle) => {
            if (m?.valeurs && cle in m.valeurs) valeurs[cle] = m.valeurs[cle];
            else if (m?.a_demander?.includes(cle)) valeurs[cle] = undefined;
            else valeurs[cle] = parCle[cle].defaut;
        });
        onChange({ modele: m ? m.id : "aucun", valeurs });
    };

    const suivant = () => {
        setTentative(true);
        if (choisi && manquants.length === 0) onNext();
    };

    return (
        <div className="space-y-6">
            <div>
                <h3 className="text-lg font-bold text-gray-800">Fonctionnement</h3>
                <p className="text-sm text-gray-500 mt-1">
                    Choisissez le modèle le plus proche : il préremplit les réglages, que l&apos;administrateur de
                    l&apos;établissement ajustera ensuite. Les réglages ci-dessous sont à connaître avant le premier patient.
                </p>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
                {[...modeles, null].map((m) => {
                    const actif = value.modele === (m ? m.id : "aucun");
                    return (
                        <button key={m?.id ?? "aucun"} type="button" onClick={() => { choisirModele(m); }}
                            className={`text-left rounded-xl border p-4 transition-colors ${actif ? "border-primary-end bg-gray-50" : "border-gray-200 hover:border-gray-400"}`}>
                            <span className="flex items-center justify-between font-bold text-gray-800">
                                {m ? m.nom : "Sans modèle"}
                                {actif && <Check className="w-4 h-4 text-primary-end" />}
                            </span>
                            <span className="block text-xs text-gray-500 mt-1">
                                {m ? m.description : "Les valeurs par défaut du catalogue (cas le plus fréquent sur le terrain)."}
                            </span>
                        </button>
                    );
                })}
            </div>

            {tentative && !choisi && <p className="text-sm text-red-600">Choisissez un modèle, ou « Sans modèle ».</p>}

            {choisi && <div className="rounded-xl border border-gray-200 divide-y divide-gray-100">
                {aDemander.map((cle) => {
                    const entree = parCle[cle];
                    const manque = tentative && !renseigne(value.valeurs[cle]);
                    return (
                        <div key={cle} className="p-4 flex flex-col md:flex-row md:items-center gap-3">
                            <div className="flex-1">
                                <p className="text-sm font-bold text-gray-800">{entree.libelle}</p>
                                <p className="text-xs text-gray-500 mt-1">{entree.description}</p>
                                {manque && <p className="text-xs text-red-600 mt-1">À choisir.</p>}
                            </div>
                            <ChampReglage entree={entree} valeur={value.valeurs[cle]}
                                onChange={(v) => onChange({ ...value, valeurs: { ...value.valeurs, [cle]: v } })} />
                        </div>
                    );
                })}
            </div>}

            {prereglages.length > 0 && (
                <div className="text-sm text-gray-600">
                    <p className="font-bold text-gray-700 mb-1">Préréglé par le modèle « {modele.nom} »</p>
                    <ul className="list-disc pl-5">
                        {prereglages.map(([cle, v]) => (
                            <li key={cle}>{parCle[cle]?.libelle} : {valeurLisible(parCle[cle], v)}</li>
                        ))}
                    </ul>
                </div>
            )}

            <div className="flex justify-between pt-2">
                <button type="button" onClick={onBack}
                    className="inline-flex items-center gap-2 text-gray-600 font-bold px-5 py-2.5 rounded-lg border border-gray-300 hover:bg-gray-50 transition-colors">
                    <ArrowLeft className="w-4 h-4" /> Précédent
                </button>
                <button type="button" onClick={suivant}
                    className="inline-flex items-center gap-2 text-white font-bold px-6 py-2.5 rounded-lg bg-gradient-to-r from-primary-start to-primary-end transition-opacity">
                    Suivant <ArrowRight className="w-4 h-4" />
                </button>
            </div>
        </div>
    );
}

StepFonctionnement.propTypes = {
    value: PropTypes.shape({ modele: PropTypes.string, valeurs: PropTypes.object }).isRequired,
    onChange: PropTypes.func.isRequired,
    onNext: PropTypes.func.isRequired,
    onBack: PropTypes.func.isRequired,
};

export default StepFonctionnement;
