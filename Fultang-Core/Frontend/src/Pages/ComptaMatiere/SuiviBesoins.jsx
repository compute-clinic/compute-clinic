import { AccountantDashBoard } from "./Components/AccountantDashboard";
import { AccountantNavLink } from "./AccountantNavLink";
import { AccountantNavBar } from "./Components/AccountantNavBar";
import { useState, useEffect } from "react";
import PropTypes from "prop-types";
import { FaSpinner, FaSyncAlt, FaEye, FaCalculator, FaTimes } from "react-icons/fa";
import { besoinApi, ligneBesoinApi } from "../../services/comptabiliteMatiereApi";

/**
 * Suivi des besoins par le comptable matière (Sprint 2, BES-3).
 *
 * Chaque besoin avec son état, son historique (qui l'a fait avancer, quand) et
 * le motif d'un rejet. « Évaluer » affiche l'évaluation calculée par le serveur
 * sur le stock réel (EVA-2) au lieu de la deviner à partir du nom de l'article.
 */

const STATUTS = {
    NON_TRAITE: { label: "En attente du directeur", classes: "bg-orange-100 text-orange-700" },
    EN_COURS: { label: "En cours d'examen", classes: "bg-blue-100 text-blue-700" },
    APPROUVE: { label: "Approuvé — à exécuter", classes: "bg-teal-100 text-teal-700" },
    TRAITE: { label: "Traité", classes: "bg-green-100 text-green-700" },
    REJETE: { label: "Rejeté", classes: "bg-red-100 text-red-700" },
};

const NIVEAUX = {
    CRITIQUE: "Rupture proche (7 jours ou moins)",
    ALERTE: "Stock bas (21 jours ou moins)",
    SUFFISANT: "Stock suffisant",
    SANS_CONSOMMATION: "Aucune sortie sur 90 jours",
};

const PROPOSITIONS = {
    COMMANDER: "Commander la quantité manquante",
    SERVIR_DEPUIS_STOCK: "Servir depuis le stock, rien à commander",
    A_PRECISER: "À préciser : des articles ne sont pas au catalogue",
};

const fcfa = (n) => new Intl.NumberFormat("fr-FR").format(Math.round(Number(n) || 0)) + " FCFA";
const date = (d) => (d ? new Date(d).toLocaleString("fr-FR") : "");

function StatutBadge({ statut }) {
    const s = STATUTS[statut] || { label: statut, classes: "bg-gray-100 text-gray-700" };
    return <span className={`inline-flex px-2 py-1 rounded-full text-xs font-medium ${s.classes}`}>{s.label}</span>;
}
StatutBadge.propTypes = { statut: PropTypes.string.isRequired };

export function SuiviBesoins() {
    const [besoins, setBesoins] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);
    const [filtre, setFiltre] = useState("");
    const [detail, setDetail] = useState(null);       // { besoin, lignes }
    const [evaluation, setEvaluation] = useState(null); // réponse du serveur
    const [chargement, setChargement] = useState(false);

    async function loadData() {
        try {
            setLoading(true);
            setError(null);
            const data = await besoinApi.getAll();
            setBesoins(Array.isArray(data) ? data : (data?.results || []));
        } catch (err) {
            console.error("Erreur chargement besoins:", err);
            setError("Impossible de charger les besoins.");
        } finally {
            setLoading(false);
        }
    }

    useEffect(() => { loadData(); }, []);

    async function voirDetail(besoin) {
        try {
            setChargement(true);
            setError(null);
            const lignes = await ligneBesoinApi.getByBesoin(besoin.idBesoin);
            setDetail({ besoin, lignes: Array.isArray(lignes) ? lignes : (lignes?.results || []) });
        } catch (err) {
            console.error("Erreur détail besoin:", err);
            setError("Impossible de charger le détail du besoin.");
        } finally {
            setChargement(false);
        }
    }

    async function evaluer(besoin) {
        try {
            setChargement(true);
            setError(null);
            setEvaluation(await besoinApi.evaluation(besoin.idBesoin));
        } catch (err) {
            console.error("Erreur évaluation besoin:", err);
            setError("Impossible d'évaluer ce besoin.");
        } finally {
            setChargement(false);
        }
    }

    const affiches = filtre ? besoins.filter((b) => b.statut === filtre) : besoins;
    const compte = (statut) => besoins.filter((b) => b.statut === statut).length;

    return (
        <AccountantDashBoard linkList={AccountantNavLink} requiredRole={"compta_matiere"} requiredFunctionalService="COMPTA_MATIERE">
            <AccountantNavBar />
            <div className="p-6 space-y-6">
                <div className="flex justify-between items-center">
                    <h1 className="text-3xl font-bold text-gray-800">Suivi des besoins</h1>
                    <button
                        onClick={loadData}
                        className="flex items-center gap-2 px-4 py-2 bg-blue-500 text-white rounded-lg hover:bg-blue-600 transition-all"
                    >
                        <FaSyncAlt /> Actualiser
                    </button>
                </div>

                {error && (
                    <div className="bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded-lg">{error}</div>
                )}

                {/* Filtre par état */}
                <div className="flex flex-wrap gap-2">
                    <button
                        onClick={() => setFiltre("")}
                        className={`px-3 py-1 rounded-full text-sm border ${filtre === "" ? "bg-gray-800 text-white" : "bg-white text-gray-700"}`}
                    >
                        Tous ({besoins.length})
                    </button>
                    {Object.entries(STATUTS).map(([code, s]) => (
                        <button
                            key={code}
                            onClick={() => setFiltre(code)}
                            className={`px-3 py-1 rounded-full text-sm border ${filtre === code ? "bg-gray-800 text-white" : "bg-white text-gray-700"}`}
                        >
                            {s.label} ({compte(code)})
                        </button>
                    ))}
                </div>

                <div className="bg-white rounded-lg shadow-lg p-6">
                    {loading ? (
                        <div className="flex justify-center py-10"><FaSpinner className="animate-spin text-3xl text-gray-400" /></div>
                    ) : affiches.length === 0 ? (
                        <p className="text-gray-500 text-center py-6">Aucun besoin pour le moment</p>
                    ) : (
                        <div className="overflow-x-auto">
                            <table className="w-full text-sm">
                                <thead>
                                    <tr className="text-left text-gray-600 border-b">
                                        <th className="py-2 pr-4">Référence</th>
                                        <th className="py-2 pr-4">Motif</th>
                                        <th className="py-2 pr-4">Émis le</th>
                                        <th className="py-2 pr-4">Montant estimé</th>
                                        <th className="py-2 pr-4">État</th>
                                        <th className="py-2"></th>
                                    </tr>
                                </thead>
                                <tbody className="divide-y divide-gray-100">
                                    {affiches.map((b) => (
                                        <tr key={b.idBesoin}>
                                            <td className="py-2 pr-4 font-mono">{b.code_besoin || `BES-${b.idBesoin}`}</td>
                                            <td className="py-2 pr-4 max-w-xs truncate" title={b.motif}>{b.motif}</td>
                                            <td className="py-2 pr-4">{b.date_creation_besoin?.split("T")[0]}</td>
                                            <td className="py-2 pr-4">
                                                {fcfa(b.montant_estime)}
                                                {!b.montant_estime_complet && <span className="text-xs text-gray-500"> (partiel)</span>}
                                            </td>
                                            <td className="py-2 pr-4"><StatutBadge statut={b.statut} /></td>
                                            <td className="py-2 flex gap-2 justify-end">
                                                <button
                                                    onClick={() => voirDetail(b)}
                                                    disabled={chargement}
                                                    className="flex items-center gap-1 px-3 py-1 border border-gray-300 rounded-lg hover:bg-gray-100"
                                                >
                                                    <FaEye /> Détail
                                                </button>
                                                <button
                                                    onClick={() => evaluer(b)}
                                                    disabled={chargement}
                                                    className="flex items-center gap-1 px-3 py-1 border border-gray-300 rounded-lg hover:bg-gray-100"
                                                >
                                                    <FaCalculator /> Évaluer
                                                </button>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </div>
            </div>

            {detail && (
                <Fenetre titre={`Besoin ${detail.besoin.code_besoin || detail.besoin.idBesoin}`} onClose={() => setDetail(null)}>
                    <p className="text-gray-700 mb-2">{detail.besoin.motif}</p>
                    <div className="mb-4"><StatutBadge statut={detail.besoin.statut} /></div>

                    {detail.besoin.statut === "REJETE" && (
                        <div className="bg-red-50 border border-red-200 p-3 rounded-lg mb-4">
                            <p className="text-sm font-semibold text-red-700">Motif du rejet</p>
                            <p className="text-gray-800">{detail.besoin.commentaire_directeur || "Non précisé"}</p>
                        </div>
                    )}

                    <h3 className="font-semibold text-gray-800 mb-2">Articles</h3>
                    <ul className="mb-4 space-y-1 text-sm">
                        {detail.lignes.map((l) => (
                            <li key={l.id_ligne_besoin} className="flex justify-between">
                                <span>{l.materiel_nom} × {l.quantite_demandee}</span>
                                <span className="text-gray-500">{l.id_materiel ? "Catalogue" : "Hors catalogue"}</span>
                            </li>
                        ))}
                    </ul>

                    <h3 className="font-semibold text-gray-800 mb-2">Historique</h3>
                    {(detail.besoin.historique || []).length === 0 ? (
                        <p className="text-sm text-gray-500">Aucun changement d&apos;état enregistré</p>
                    ) : (
                        <ol className="space-y-2 text-sm">
                            {detail.besoin.historique.map((h, i) => (
                                <li key={i} className="border-l-2 border-gray-300 pl-3">
                                    <p>
                                        {(STATUTS[h.ancien_statut] || {}).label || h.ancien_statut} →{" "}
                                        <strong>{(STATUTS[h.nouveau_statut] || {}).label || h.nouveau_statut}</strong>
                                    </p>
                                    <p className="text-gray-500">{date(h.date_changement)}</p>
                                    {h.commentaire && <p className="text-gray-700">{h.commentaire}</p>}
                                </li>
                            ))}
                        </ol>
                    )}
                </Fenetre>
            )}

            {evaluation && (
                <Fenetre titre={`Évaluation du besoin ${evaluation.code_besoin || evaluation.idBesoin}`} onClose={() => setEvaluation(null)}>
                    <p className="text-sm text-gray-600 mb-4">
                        Calculée sur le stock réel et les sorties des {evaluation.periode_consommation_jours} derniers jours.
                    </p>
                    <div className="space-y-3">
                        {evaluation.lignes.map((l) => (
                            <div key={l.id_ligne_besoin} className="bg-gray-50 p-3 rounded-lg text-sm">
                                <p className="font-semibold text-gray-800">{l.materiel_nom} — demandé : {l.quantite_demandee}</p>
                                {l.au_catalogue ? (
                                    <div className="grid grid-cols-2 gap-x-4 gap-y-1 mt-1 text-gray-700">
                                        <span>Stock actuel : {l.stock_actuel}</span>
                                        <span>Consommation : {l.consommation_par_jour} / jour</span>
                                        <span>
                                            Avant rupture : {l.jours_avant_rupture == null ? "—" : `${l.jours_avant_rupture} jours`}
                                        </span>
                                        <span>{NIVEAUX[l.niveau_stock] || l.niveau_stock}</span>
                                        <span>Servi depuis le stock : {l.quantite_servie_depuis_stock}</span>
                                        <span>À commander : {l.quantite_a_commander} ({fcfa(l.montant_a_commander)})</span>
                                    </div>
                                ) : (
                                    <p className="text-gray-600 mt-1">{l.message}</p>
                                )}
                            </div>
                        ))}
                    </div>
                    <div className="mt-4 border-t pt-3">
                        <p className="font-semibold text-gray-800">Montant à commander : {fcfa(evaluation.montant_a_commander)}</p>
                        <p className="text-gray-700">Proposition : {PROPOSITIONS[evaluation.proposition] || evaluation.proposition}</p>
                    </div>
                </Fenetre>
            )}
        </AccountantDashBoard>
    );
}

// Fenêtre unique : un seul bouton de fermeture (règle CM-R8).
function Fenetre({ titre, onClose, children }) {
    return (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
            <div className="bg-white rounded-xl shadow-2xl p-6 w-full max-w-2xl mx-4 max-h-[90vh] overflow-y-auto">
                <div className="flex justify-between items-center mb-4">
                    <h2 className="text-xl font-bold text-gray-800">{titre}</h2>
                    <button onClick={onClose} className="text-gray-500 hover:text-gray-700" aria-label="Fermer">
                        <FaTimes className="text-xl" />
                    </button>
                </div>
                {children}
            </div>
        </div>
    );
}
Fenetre.propTypes = {
    titre: PropTypes.string.isRequired,
    onClose: PropTypes.func.isRequired,
    children: PropTypes.node,
};

export default SuiviBesoins;
