import { useCallback, useEffect, useState } from "react";
import PropTypes from "prop-types";
import { FaArrowLeft, FaCheckCircle, FaClipboardList, FaExclamationTriangle, FaPaperPlane, FaSave, FaSearch, FaSpinner } from "react-icons/fa";
import { archiveInventaireApi, ligneArchiveApi } from "../../../services/comptabiliteMatiereApi";
import { formatApiError } from "../../../Utils/formatApiError.js";

const TYPE_LABELS = { MEDICAL: "Médical", DURABLE: "Durable" };
const toText = (quantity) => (quantity === null || quantity === undefined ? "" : String(quantity));

/** Feuille de comptage d'un inventaire ouvert : stock théorique figé et quantités comptées (CM-S4-03). */
export function InventoryCountingSheet({ inventory, onClose, onSubmitted }) {
    const [lines, setLines] = useState([]);
    const [counts, setCounts] = useState({}); // Saisies non enregistrées : { id de ligne: texte }
    const [search, setSearch] = useState("");
    const [typeFilter, setTypeFilter] = useState("all");
    const [onlyUncounted, setOnlyUncounted] = useState(false);
    const [loading, setLoading] = useState(true);
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState("");
    const [saved, setSaved] = useState(false);
    const [confirmLeave, setConfirmLeave] = useState(false);
    const [confirmSubmit, setConfirmSubmit] = useState(false);

    const loadLines = useCallback(async () => {
        const data = await ligneArchiveApi.getByArchive(inventory.id_archive);
        setLines(Array.isArray(data) ? data : data.results || []);
        setCounts({});
    }, [inventory.id_archive]);

    useEffect(() => {
        loadLines().catch((err) => setError(formatApiError(err))).finally(() => setLoading(false));
    }, [loadLines]);

    const valueOf = (line) => counts[line.id_ligne_archive] ?? toText(line.quantite_nouveau_stock);
    const changedLines = lines.filter((line) => valueOf(line) !== toText(line.quantite_nouveau_stock));
    const invalidLines = changedLines.filter((line) => !/^\d*$/.test(valueOf(line)));
    const countedTotal = lines.filter((line) => line.quantite_nouveau_stock !== null).length;

    const term = search.trim().toLowerCase();
    const visibleLines = lines.filter((line) =>
        (typeFilter === "all" || line.material_type === typeFilter)
        && (!onlyUncounted || line.quantite_nouveau_stock === null)
        && (!term || `${line.code_materiel} ${line.nom_materiel}`.toLowerCase().includes(term)));

    function updateCount(line, value) {
        setSaved(false);
        setCounts((prev) => ({ ...prev, [line.id_ligne_archive]: value.trim() }));
    }

    async function saveChanges() {
        setSaving(true);
        setError("");
        try {
            await ligneArchiveApi.saveCounts(changedLines.map((line) => ({
                id_ligne_archive: line.id_ligne_archive,
                quantite_nouveau_stock: valueOf(line) === "" ? null : Number(valueOf(line))
            })));
            await loadLines();
            setSaved(true);
        } catch (err) {
            setError(formatApiError(err));
        } finally {
            setSaving(false);
        }
    }

    async function submitInventory() {
        setSaving(true);
        setError("");
        try {
            await archiveInventaireApi.submit(inventory.id_archive);
            onSubmitted(inventory);
        } catch (err) {
            setConfirmSubmit(false);
            setError(formatApiError(err));
            setSaving(false);
        }
    }

    const canSubmit = !loading && !saving && changedLines.length === 0 && lines.length > 0 && countedTotal === lines.length;

    return (
        <div className="p-6 space-y-6">
            <div className="flex justify-between items-center">
                <div className="flex items-center gap-3">
                    <FaClipboardList className="text-4xl text-primary-start" />
                    <div>
                        <h1 className="text-3xl font-bold text-gray-800">Feuille de comptage</h1>
                        <p className="text-gray-500">
                            {inventory.code_archive}, stock figé le {new Date(inventory.date_creation).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" })}
                        </p>
                    </div>
                </div>
                <div className="flex items-center gap-3">
                    <button
                        onClick={() => (changedLines.length ? setConfirmLeave(true) : onClose())}
                        className="flex items-center gap-2 px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 transition-all"
                    >
                        <FaArrowLeft /> Retour
                    </button>
                    <button
                        onClick={saveChanges}
                        disabled={saving || changedLines.length === 0 || invalidLines.length > 0}
                        className="flex items-center gap-2 px-4 py-2 bg-primary-start text-white rounded-lg hover:opacity-90 transition-all disabled:opacity-50"
                    >
                        {saving ? <FaSpinner className="animate-spin" /> : <FaSave />} Enregistrer le comptage
                    </button>
                    <button
                        onClick={() => setConfirmSubmit(true)}
                        disabled={!canSubmit}
                        title={canSubmit ? "" : "Comptez et enregistrez tous les articles avant de soumettre"}
                        className="flex items-center gap-2 px-4 py-2 bg-green-600 text-white rounded-lg hover:opacity-90 transition-all disabled:opacity-50"
                    >
                        <FaPaperPlane /> Soumettre au Directeur
                    </button>
                </div>
            </div>

            {inventory.decided_at && inventory.decision_comment && (
                <div className="bg-orange-50 border border-orange-300 text-orange-800 px-4 py-3 rounded-lg">
                    <strong>Rejeté par le Directeur :</strong> {inventory.decision_comment}
                </div>
            )}
            {error && (
                <div className="bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded-lg flex items-center gap-2">
                    <FaExclamationTriangle /> {error}
                </div>
            )}
            {invalidLines.length > 0 && (
                <div className="bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded-lg flex items-center gap-2">
                    <FaExclamationTriangle /> Une quantité comptée est un nombre entier, 0 au minimum : {invalidLines.map((line) => line.nom_materiel).join(", ")}.
                </div>
            )}
            {saved && (
                <div className="bg-green-100 border border-green-400 text-green-700 px-4 py-3 rounded-lg flex items-center gap-2">
                    <FaCheckCircle /> Comptage enregistré.
                </div>
            )}

            <div className="bg-white rounded-lg shadow-lg p-6">
                <div className="flex flex-wrap items-end gap-4">
                    <label className="flex-1 min-w-[220px]">
                        <span className="block text-sm font-semibold text-gray-700 mb-1"><FaSearch className="inline mr-2" />Rechercher</span>
                        <input
                            type="text"
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            placeholder="Code ou nom"
                            className="w-full p-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-end"
                        />
                    </label>
                    <label>
                        <span className="block text-sm font-semibold text-gray-700 mb-1">Type</span>
                        <select
                            value={typeFilter}
                            onChange={(e) => setTypeFilter(e.target.value)}
                            className="p-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-end"
                        >
                            <option value="all">Tous</option>
                            <option value="MEDICAL">Médical</option>
                            <option value="DURABLE">Durable</option>
                        </select>
                    </label>
                    <label className="flex items-center gap-2 pb-2 text-gray-700">
                        <input type="checkbox" checked={onlyUncounted} onChange={(e) => setOnlyUncounted(e.target.checked)} />
                        Non comptés seulement
                    </label>
                    <p className="pb-2 font-semibold text-gray-700">{countedTotal} / {lines.length} comptés</p>
                </div>
            </div>

            {loading ? (
                <div className="flex justify-center py-12"><FaSpinner className="animate-spin text-4xl text-primary-start" /></div>
            ) : (
                <div className="bg-white rounded-lg shadow-lg overflow-x-auto">
                    <table className="w-full">
                        <thead className="bg-gradient-to-r from-primary-start to-primary-end text-white">
                            <tr>
                                <th className="px-4 py-3 text-left text-sm font-semibold">Code</th>
                                <th className="px-4 py-3 text-left text-sm font-semibold">Article</th>
                                <th className="px-4 py-3 text-center text-sm font-semibold">Type</th>
                                <th className="px-4 py-3 text-left text-sm font-semibold">Emplacement</th>
                                <th className="px-4 py-3 text-center text-sm font-semibold">Stock théorique</th>
                                <th className="px-4 py-3 text-center text-sm font-semibold">Quantité comptée</th>
                            </tr>
                        </thead>
                        <tbody>
                            {visibleLines.map((line, index) => (
                                <tr key={line.id_ligne_archive} className={index % 2 === 0 ? "bg-gray-50" : "bg-white"}>
                                    <td className="px-4 py-3 font-mono text-sm font-semibold">{line.code_materiel}</td>
                                    <td className="px-4 py-3">{line.nom_materiel}</td>
                                    <td className="px-4 py-3 text-center">
                                        <span className={`px-2 py-1 rounded-full text-xs font-semibold ${line.material_type === "DURABLE" ? "bg-blue-100 text-blue-800" : "bg-red-100 text-red-800"}`}>
                                            {TYPE_LABELS[line.material_type]}
                                        </span>
                                    </td>
                                    <td className="px-4 py-3 text-sm text-gray-600">{line.location || "-"}</td>
                                    <td className="px-4 py-3 text-center font-bold">{line.quantite_ancien_stock}</td>
                                    <td className="px-4 py-3 text-center">
                                        <input
                                            type="text"
                                            inputMode="numeric"
                                            maxLength={9}
                                            aria-label={`Quantité comptée de ${line.nom_materiel}`}
                                            value={valueOf(line)}
                                            onChange={(e) => updateCount(line, e.target.value)}
                                            className={`w-28 p-2 text-center border rounded-lg focus:ring-2 focus:ring-primary-end ${invalidLines.includes(line) ? "border-red-500 bg-red-50" : "border-gray-300"}`}
                                        />
                                    </td>
                                </tr>
                            ))}
                            {visibleLines.length === 0 && (
                                <tr><td colSpan="6" className="px-4 py-12 text-center text-gray-500">Aucun article à afficher</td></tr>
                            )}
                        </tbody>
                    </table>
                </div>
            )}

            {confirmSubmit && (
                <div className="fixed inset-0 !mt-0 bg-black/50 flex items-center justify-center z-50 p-4">
                    <div className="bg-white rounded-xl shadow-2xl p-6 w-full max-w-md" role="dialog" aria-label="Soumettre l'inventaire">
                        <h2 className="text-xl font-bold text-gray-800 mb-2">Soumettre l&apos;inventaire {inventory.code_archive}</h2>
                        <p className="text-gray-600">Le Directeur recevra le rapport d&apos;écart. Les quantités ne pourront plus changer, sauf s&apos;il rejette l&apos;inventaire. Le stock changera après son accord.</p>
                        <div className="mt-6 flex justify-end gap-3">
                            <button onClick={() => setConfirmSubmit(false)} disabled={saving} className="px-4 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-100 transition-all">
                                Continuer le comptage
                            </button>
                            <button onClick={submitInventory} disabled={saving} className="flex items-center gap-2 px-4 py-2 bg-green-600 text-white rounded-lg hover:opacity-90 transition-all disabled:opacity-50">
                                {saving && <FaSpinner className="animate-spin" />} Soumettre
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {confirmLeave && (
                <div className="fixed inset-0 !mt-0 bg-black/50 flex items-center justify-center z-50 p-4">
                    <div className="bg-white rounded-xl shadow-2xl p-6 w-full max-w-md" role="dialog" aria-label="Comptage non enregistré">
                        <h2 className="text-xl font-bold text-gray-800 mb-2">Comptage non enregistré</h2>
                        <p className="text-gray-600">Quantités modifiées et non enregistrées : {changedLines.length}. Elles seront perdues si vous quittez la feuille.</p>
                        <div className="mt-6 flex justify-end gap-3">
                            <button onClick={() => setConfirmLeave(false)} className="px-4 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-100 transition-all">
                                Continuer le comptage
                            </button>
                            <button onClick={onClose} className="px-4 py-2 bg-red-500 text-white rounded-lg hover:bg-red-600 transition-all">
                                Quitter sans enregistrer
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}

InventoryCountingSheet.propTypes = {
    inventory: PropTypes.object.isRequired,
    onClose: PropTypes.func.isRequired,
    onSubmitted: PropTypes.func.isRequired
};
