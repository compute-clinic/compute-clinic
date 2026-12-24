/**
 * Inventaires soumis au Directeur : consultation des écarts, approbation ou rejet (CM-S4-04)
 */
import { useEffect, useState } from "react";
import { FaArchive, FaCheck, FaCheckCircle, FaExclamationTriangle, FaSpinner, FaSyncAlt, FaTimes } from "react-icons/fa";
import { DirectorDashBoard } from "./Components/DirectorDashboard";
import { DirectorNavBar } from "./Components/DirectorNavBar";
import { DirectorNavLink } from "./DirectorNavLink";
import { InventoryGapSummary, InventoryGapTable } from "../ComptaMatiere/Components/InventoryGapTable";
import { archiveInventaireApi, personnelApi } from "../../services/comptabiliteMatiereApi";
import { formatApiError } from "../../Utils/formatApiError.js";

const formatDate = (value) => new Date(value).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" });

export function DirectorInventories() {
    const [inventories, setInventories] = useState([]);
    const [personnels, setPersonnels] = useState([]);
    const [openedId, setOpenedId] = useState(null); // Inventaire clôturé dont le détail est affiché
    const [showAll, setShowAll] = useState(false);
    const [dialog, setDialog] = useState(null); // { action: "approve" | "reject", inventory }
    const [comment, setComment] = useState("");
    const [loading, setLoading] = useState(true);
    const [actionLoading, setActionLoading] = useState(false);
    const [error, setError] = useState("");
    const [actionError, setActionError] = useState("");
    const [successMessage, setSuccessMessage] = useState("");

    async function loadData() {
        setLoading(true);
        setError("");
        try {
            const data = await archiveInventaireApi.getAll();
            setInventories(Array.isArray(data) ? data : data.results || []);
        } catch (err) {
            setError(formatApiError(err));
        } finally {
            setLoading(false);
        }
    }

    useEffect(() => {
        loadData();
        // Sans la liste du personnel, la page reste utilisable : seuls les noms manquent.
        personnelApi.getAll().then(setPersonnels).catch(() => setPersonnels([]));
    }, []);

    const nameOf = (id) => {
        const person = personnels.find((p) => String(p.id || p.id_personnel) === String(id));
        return person ? `${person.nom} ${person.prenom}` : "";
    };

    function openDialog(action, inventory) {
        setComment("");
        setActionError("");
        setDialog({ action, inventory });
    }

    async function confirmDecision() {
        const { action, inventory } = dialog;
        setActionLoading(true);
        setActionError("");
        try {
            await archiveInventaireApi[action](inventory.id_archive, comment.trim());
            setDialog(null);
            setSuccessMessage(action === "approve"
                ? `L'inventaire ${inventory.code_archive} est approuvé. Le stock est à jour.`
                : `L'inventaire ${inventory.code_archive} est rejeté. Le comptable matière peut le corriger.`);
            await loadData();
        } catch (err) {
            setActionError(formatApiError(err));
        } finally {
            setActionLoading(false);
        }
    }

    const pending = inventories.filter((item) => item.statut === "A_VALIDER");
    const closed = inventories.filter((item) => item.statut === "CLOTURE");
    const isApproval = dialog?.action === "approve";

    return (
        <DirectorDashBoard linkList={DirectorNavLink} requiredRole="directeur">
            <DirectorNavBar />
            <div className="p-6 space-y-6">
                <div className="flex justify-between items-center">
                    <div className="flex items-center gap-3">
                        <FaArchive className="text-4xl text-primary-start" />
                        <div>
                            <h1 className="text-3xl font-bold text-gray-800">Inventaires</h1>
                            <p className="text-gray-500">Le stock change seulement après votre approbation</p>
                        </div>
                    </div>
                    <button
                        onClick={loadData}
                        disabled={loading}
                        className="flex items-center gap-2 px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 transition-all"
                    >
                        <FaSyncAlt className={loading ? "animate-spin" : ""} /> Actualiser
                    </button>
                </div>

                {successMessage && (
                    <div className="bg-green-100 border border-green-400 text-green-700 px-4 py-3 rounded-lg flex items-center gap-2">
                        <FaCheckCircle /> {successMessage}
                    </div>
                )}
                {error && (
                    <div className="bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded-lg flex items-center gap-2">
                        <FaExclamationTriangle /> {error}
                    </div>
                )}

                {loading && <div className="flex justify-center py-8"><FaSpinner className="animate-spin text-4xl text-primary-start" /></div>}

                {!loading && !error && pending.length === 0 && (
                    <div className="bg-white rounded-lg shadow-lg p-8 text-center text-gray-500">Aucun inventaire n&apos;attend votre décision.</div>
                )}

                {!loading && pending.map((inventory) => (
                    <div key={inventory.id_archive} className="bg-white rounded-lg shadow-lg p-6 space-y-4">
                        <div className="flex flex-wrap justify-between items-start gap-4">
                            <div>
                                <h2 className="text-xl font-bold text-gray-800">{inventory.code_archive}</h2>
                                <p className="text-sm text-gray-600">
                                    Démarré le {formatDate(inventory.date_creation)}, soumis le {formatDate(inventory.submitted_at)}
                                    {nameOf(inventory.submitted_by) && ` par ${nameOf(inventory.submitted_by)}`}
                                </p>
                                {inventory.observations && <p className="text-sm text-gray-500 italic mt-1">{inventory.observations}</p>}
                            </div>
                            <div className="flex gap-3">
                                <button
                                    onClick={() => openDialog("reject", inventory)}
                                    className="flex items-center gap-2 px-4 py-2 border border-red-500 text-red-600 rounded-lg hover:bg-red-50 transition-all"
                                >
                                    <FaTimes /> Rejeter
                                </button>
                                <button
                                    onClick={() => openDialog("approve", inventory)}
                                    className="flex items-center gap-2 px-4 py-2 bg-primary-start text-white rounded-lg hover:opacity-90 transition-all"
                                >
                                    <FaCheck /> Approuver
                                </button>
                            </div>
                        </div>
                        <InventoryGapSummary summary={inventory.gap_summary} total={inventory.lignes.length} />
                        <label className="flex items-center gap-2 text-gray-700">
                            <input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} />
                            Afficher aussi les articles sans écart
                        </label>
                        <InventoryGapTable lines={inventory.lignes.filter((line) => showAll || line.difference || line.correction)} />
                    </div>
                ))}

                {!loading && closed.length > 0 && (
                    <div className="bg-white rounded-lg shadow-lg p-6">
                        <h2 className="text-xl font-bold text-gray-800 mb-4">Inventaires clôturés ({closed.length})</h2>
                        <div className="space-y-3">
                            {closed.map((inventory) => (
                                <div key={inventory.id_archive} className="p-4 bg-gray-50 rounded-lg border border-gray-200">
                                    <div className="flex justify-between items-center gap-4">
                                        <div>
                                            <span className="font-bold text-gray-800">{inventory.code_archive}</span>
                                            <p className="text-sm text-gray-600 mt-1">
                                                {inventory.decided_at
                                                    ? `Approuvé le ${formatDate(inventory.decided_at)}${nameOf(inventory.decided_by) && ` par ${nameOf(inventory.decided_by)}`}`
                                                    : `Clôturé le ${formatDate(inventory.date_termine)}, sans validation de la Direction`}
                                            </p>
                                            {inventory.decision_comment && <p className="text-sm text-gray-500 italic mt-1">{inventory.decision_comment}</p>}
                                        </div>
                                        <button
                                            onClick={() => setOpenedId(openedId === inventory.id_archive ? null : inventory.id_archive)}
                                            className="px-3 py-2 bg-blue-100 text-blue-600 rounded-lg hover:bg-blue-200 transition-all"
                                        >
                                            {openedId === inventory.id_archive ? "Masquer" : "Voir"}
                                        </button>
                                    </div>
                                    {openedId === inventory.id_archive && (
                                        <div className="mt-4 space-y-4">
                                            <InventoryGapSummary summary={inventory.gap_summary} total={inventory.lignes.length} />
                                            <InventoryGapTable lines={inventory.lignes} />
                                        </div>
                                    )}
                                </div>
                            ))}
                        </div>
                    </div>
                )}

                {dialog && (
                    <div className="fixed inset-0 !mt-0 bg-black/50 flex items-center justify-center z-50 p-4">
                        <div className="bg-white rounded-xl shadow-2xl p-6 w-full max-w-md" role="dialog" aria-labelledby="decision-title">
                            <h2 id="decision-title" className="text-xl font-bold text-gray-800 mb-2">
                                {isApproval ? "Approuver" : "Rejeter"} l&apos;inventaire {dialog.inventory.code_archive}
                            </h2>
                            <p className="text-gray-600 mb-4">
                                {isApproval
                                    ? "Les corrections seront appliquées au stock. Cette action est définitive."
                                    : "Le stock ne change pas. L'inventaire revient au comptable matière avec votre motif."}
                            </p>
                            <label className="block">
                                <span className="block text-sm font-semibold text-gray-700 mb-1">{isApproval ? "Commentaire (facultatif)" : "Motif du rejet *"}</span>
                                <textarea
                                    value={comment}
                                    onChange={(e) => setComment(e.target.value)}
                                    rows={3}
                                    maxLength={1000}
                                    className="w-full p-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-end"
                                />
                            </label>
                            {actionError && (
                                <div className="mt-4 bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded-lg">{actionError}</div>
                            )}
                            <div className="mt-6 flex justify-end gap-3">
                                <button
                                    onClick={() => setDialog(null)}
                                    disabled={actionLoading}
                                    className="px-4 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-100 transition-all"
                                >
                                    Retour
                                </button>
                                <button
                                    onClick={confirmDecision}
                                    disabled={actionLoading || (!isApproval && !comment.trim())}
                                    className={`flex items-center gap-2 px-4 py-2 text-white rounded-lg hover:opacity-90 transition-all disabled:opacity-50 ${isApproval ? "bg-primary-start" : "bg-red-500"}`}
                                >
                                    {actionLoading && <FaSpinner className="animate-spin" />}
                                    {isApproval ? "Approuver" : "Rejeter"}
                                </button>
                            </div>
                        </div>
                    </div>
                )}
            </div>
        </DirectorDashBoard>
    );
}
