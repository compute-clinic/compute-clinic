/**
 * Inventaires du Comptable Matière : démarrage (CM-S4-02) et consultation des inventaires terminés
 */
import { AccountantDashBoard } from "./Components/AccountantDashboard";
import { AccountantNavLink } from "./AccountantNavLink";
import { AccountantNavBar } from "./Components/AccountantNavBar";
import { useState, useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
    FaArchive,
    FaEye,
    FaSpinner,
    FaCheckCircle,
    FaExclamationTriangle,
    FaHistory,
    FaSyncAlt,
    FaFilePdf,
    FaPlus,
    FaBan,
    FaClock,
    FaClipboardList
} from "react-icons/fa";
import jsPDF from "jspdf";
import { archiveInventaireApi, ligneArchiveApi, personnelApi } from "../../services/comptabiliteMatiereApi";
import { APP_NAME, brandFooter } from '../../constants/branding.js';
import { formatApiError } from '../../Utils/formatApiError.js';
import { formatMontantPdf } from '../../Utils/formatMontantPdf.js';
import { InventoryCountingSheet } from './Components/InventoryCountingSheet';
import { InventoryGapSummary, InventoryGapTable } from './Components/InventoryGapTable';

export function AccountantInventoryArchives() {
    const location = useLocation();
    const navigate = useNavigate();
    const [archives, setArchives] = useState([]);
    const [openInventories, setOpenInventories] = useState([]);
    const [pendingInventories, setPendingInventories] = useState([]);
    const [countingInventory, setCountingInventory] = useState(null); // Feuille de comptage affichée
    // Fenêtre ouverte : null, { action: "start" } ou { action: "cancel", archive }
    const [dialog, setDialog] = useState(null);
    const [notes, setNotes] = useState("");
    const [actionError, setActionError] = useState("");
    const [actionLoading, setActionLoading] = useState(false);
    const [successMessage, setSuccessMessage] = useState("");
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);
    const [selectedArchive, setSelectedArchive] = useState(null);
    const [archiveDetails, setArchiveDetails] = useState([]);
    const [loadingDetails, setLoadingDetails] = useState(false);
    const [showDetailModal, setShowDetailModal] = useState(false);
    const [personnels, setPersonnels] = useState([]);

    useEffect(() => {
        loadData();
    }, []);

    // « Nouvel inventaire » du tableau de bord : la fenêtre s'ouvre à l'arrivée sur la page.
    useEffect(() => {
        if (!location.state?.startInventory) return;
        openDialog({ action: "start" });
        navigate(location.pathname, { replace: true, state: null });
    }, [location, navigate]);

    useEffect(() => {
        if (!successMessage) return undefined;
        const timer = setTimeout(() => setSuccessMessage(""), 6000);
        return () => clearTimeout(timer);
    }, [successMessage]);

    function openDialog(nextDialog) {
        setNotes("");
        setActionError("");
        setDialog(nextDialog);
    }

    async function confirmDialog() {
        setActionLoading(true);
        setActionError("");
        try {
            if (dialog.action === "start") {
                const started = await archiveInventaireApi.start(notes.trim());
                setSuccessMessage(`L'inventaire ${started.code_archive} est démarré.`);
                setCountingInventory(started);
            } else {
                const cancelled = await archiveInventaireApi.cancel(dialog.archive.id_archive);
                setSuccessMessage(`L'inventaire ${cancelled.code_archive} est annulé.`);
            }
            setDialog(null);
            await loadData();
        } catch (err) {
            setActionError(formatApiError(err));
        } finally {
            setActionLoading(false);
        }
    }

    async function loadData() {
        try {
            setLoading(true);
            setError(null);

            // Charger les archives terminées
            const archivesData = await archiveInventaireApi.getAll();
            const allArchives = Array.isArray(archivesData) ? archivesData : (archivesData.results || []);

            setOpenInventories(allArchives.filter((a) => a.statut === "OUVERT"));
            setPendingInventories(allArchives.filter((a) => a.statut === "A_VALIDER"));

            // Filtrer uniquement les archives terminées
            const terminatedArchives = allArchives.filter(
                (a) => a.statut === "CLOTURE" || a.statut === "TERMINE"
            );

            // Trier par date (les plus récentes en premier)
            terminatedArchives.sort((a, b) => new Date(b.date_termine || b.date_creation) - new Date(a.date_termine || a.date_creation));

            setArchives(terminatedArchives);

            // Charger le personnel pour les noms
            const personnelData = await personnelApi.getAll();
            setPersonnels(Array.isArray(personnelData) ? personnelData : (personnelData.results || []));

        } catch (err) {
            console.error("Erreur lors du chargement des archives:", err);
            setError("Impossible de charger les archives d'inventaire.");
        } finally {
            setLoading(false);
        }
    }

    async function viewArchiveDetails(archive) {
        try {
            setLoadingDetails(true);
            setSelectedArchive(archive);
            setShowDetailModal(true);

            // Charger les lignes de l'archive
            const lignesData = await ligneArchiveApi.getByArchive(archive.id_archive);
            const lignes = Array.isArray(lignesData) ? lignesData : (lignesData.results || []);

            setArchiveDetails(lignes);
        } catch (err) {
            console.error("Erreur lors du chargement des détails:", err);
            setArchiveDetails([]);
        } finally {
            setLoadingDetails(false);
        }
    }

    function getResponsableName(responsableId) {
        if (!responsableId) return "";
        const id = String(responsableId);
        const personnel = personnels.find(
            (p) => String(p.id || p.id_personnel) === id
        );
        return personnel ? `${personnel.nom} ${personnel.prenom}` : "";
    }

    function getResponsableId(archive) {
        return archive.id_responsable || archive.responsable_id || archive.responsable || "";
    }

    // Export PDF de l'archive complète
    async function exportArchiveToPDF(archive) {
        try {
            // Charger les lignes si pas déjà chargées
            let lignes = archiveDetails;
            if (!selectedArchive || selectedArchive.id_archive !== archive.id_archive) {
                const lignesData = await ligneArchiveApi.getByArchive(archive.id_archive);
                lignes = Array.isArray(lignesData) ? lignesData : (lignesData.results || []);
            }

            const doc = new jsPDF();
            const pageWidth = doc.internal.pageSize.getWidth();
            const margin = 15;

            // En-tête
            doc.setFontSize(18);
            doc.setTextColor(26, 115, 163);
            doc.text(APP_NAME, pageWidth / 2, 20, { align: "center" });

            doc.setFontSize(14);
            doc.setTextColor(80, 194, 185);
            doc.text("Rapport d'Inventaire Complet", pageWidth / 2, 28, { align: "center" });

            doc.setDrawColor(80, 194, 185);
            doc.line(margin, 35, pageWidth - margin, 35);

            let yPos = 45;
            doc.setFontSize(10);
            doc.setTextColor(0);

            // Infos de l'archive
            doc.text(`Référence: ${archive.code_archive}`, margin, yPos);
            const responsable = getResponsableName(getResponsableId(archive));
            if (responsable) {
                doc.text(`Responsable: ${responsable}`, margin + 80, yPos);
            }
            doc.text(`Date: ${new Date(archive.date_termine).toLocaleDateString('fr-FR')}`, pageWidth - margin, yPos, { align: "right" });

            if (archive.gap_summary) {
                const { surplus_count, surplus_value, shortage_count, shortage_value, net_value } = archive.gap_summary;
                yPos += 7;
                doc.text(
                    `Excédents : ${surplus_count} (${formatMontantPdf(surplus_value)} FCFA)   Déficits : ${shortage_count} (${formatMontantPdf(shortage_value)} FCFA)   Valeur nette : ${formatMontantPdf(net_value)} FCFA`,
                    margin, yPos
                );
            }

            yPos += 12;

            // En-tête du tableau : libellé et bord droit de chaque colonne de chiffres
            const columns = [["Figé", 88], ["Compté", 104], ["Écart", 118], ["Mouv.", 132], ["Correction", 152], ["Valeur FCFA", 177]];
            const formatSigned = (value) => (value > 0 ? `+${value}` : String(value));
            doc.setFillColor(26, 115, 163);
            doc.rect(margin, yPos - 5, pageWidth - 2 * margin, 10, 'F');
            doc.setTextColor(255);
            doc.setFont(undefined, 'bold');
            doc.setFontSize(9);
            doc.text("Code", margin + 3, yPos);
            doc.text("Matériel", margin + 28, yPos);
            columns.forEach(([label, x]) => doc.text(label, margin + x, yPos, { align: "right" }));

            yPos += 12;
            doc.setFont(undefined, 'normal');
            doc.setTextColor(0);
            doc.setFontSize(9);

            // Lignes du tableau
            lignes.forEach((line, index) => {
                if (yPos > 270) {
                    doc.addPage();
                    yPos = 20;
                }

                if (index % 2 === 0) {
                    doc.setFillColor(245, 245, 245);
                    doc.rect(margin, yPos - 5, pageWidth - 2 * margin, 8, 'F');
                }

                doc.setTextColor(0);
                doc.text(line.code_materiel || "", margin + 3, yPos);
                doc.text(doc.splitTextToSize(line.nom_materiel || "", 50)[0], margin + 28, yPos);
                const movements = line.stock_at_count === null ? 0 : line.stock_at_count - line.quantite_ancien_stock;
                const values = [
                    line.quantite_ancien_stock,
                    line.quantite_nouveau_stock ?? "-",
                    line.difference === null ? "-" : formatSigned(line.difference),
                    movements === 0 ? "-" : formatSigned(movements),
                    line.correction === null ? "-" : formatSigned(line.correction),
                    line.correction_value === null ? "-" : formatMontantPdf(line.correction_value)
                ];
                values.forEach((value, column) => {
                    // La correction et sa valeur sont en couleur : vert pour un excédent, rouge pour un déficit.
                    if (column === 4 && line.correction > 0) doc.setTextColor(39, 174, 96);
                    if (column === 4 && line.correction < 0) doc.setTextColor(231, 76, 60);
                    doc.text(String(value), margin + columns[column][1], yPos, { align: "right" });
                });

                yPos += 8;
            });

            // Pied de page
            const pageHeight = doc.internal.pageSize.getHeight();
            doc.setFontSize(9);
            doc.setTextColor(100);
            doc.text(`Document généré le ${new Date().toLocaleDateString('fr-FR')}`, margin, pageHeight - 10);
            doc.text(brandFooter('Comptabilité Matière'), pageWidth - margin, pageHeight - 10, { align: "right" });

            doc.save(`inventaire_${archive.code_archive}.pdf`);
        } catch (err) {
            console.error("Erreur lors de l'export PDF:", err);
            alert("Erreur lors de l'export PDF");
        }
    }

    if (countingInventory) {
        return (
            <AccountantDashBoard
                linkList={AccountantNavLink}
                requiredRole={"compta_matiere"} requiredFunctionalService="COMPTA_MATIERE"
            >
                <AccountantNavBar />
                <InventoryCountingSheet
                    inventory={countingInventory}
                    onClose={() => { setCountingInventory(null); loadData(); }}
                    onSubmitted={(submitted) => {
                        setCountingInventory(null);
                        setSuccessMessage(`L'inventaire ${submitted.code_archive} est soumis au Directeur.`);
                        loadData();
                    }}
                />
            </AccountantDashBoard>
        );
    }

    return (
        <AccountantDashBoard
            linkList={AccountantNavLink}
            requiredRole={"compta_matiere"} requiredFunctionalService="COMPTA_MATIERE"
        >
            <AccountantNavBar />
            <div className="p-6 space-y-6">
                {/* En-tête */}
                <div className="flex justify-between items-center">
                    <div className="flex items-center gap-3">
                        <FaArchive className="text-4xl text-primary-start" />
                        <div>
                            <h1 className="text-3xl font-bold text-gray-800">Inventaires</h1>
                            <p className="text-gray-500">Démarrer un inventaire et consulter les précédents</p>
                        </div>
                    </div>
                    <div className="flex items-center gap-3">
                        <button
                            onClick={() => openDialog({ action: "start" })}
                            className="flex items-center gap-2 px-4 py-2 bg-primary-start text-white rounded-lg hover:opacity-90 transition-all"
                        >
                            <FaPlus /> Nouvel inventaire
                        </button>
                        <button
                            onClick={loadData}
                            className="flex items-center gap-2 px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 transition-all"
                            disabled={loading}
                        >
                            <FaSyncAlt className={loading ? "animate-spin" : ""} /> Actualiser
                        </button>
                    </div>
                </div>

                {successMessage && (
                    <div className="bg-green-100 border border-green-400 text-green-700 px-4 py-3 rounded-lg flex items-center gap-2">
                        <FaCheckCircle /> {successMessage}
                    </div>
                )}

                {/* Message d'erreur */}
                {error && (
                    <div className="bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded-lg flex items-center gap-2">
                        <FaExclamationTriangle />
                        {error}
                    </div>
                )}

                {/* Inventaires en cours */}
                {!loading && openInventories.length > 0 && (
                    <div className="bg-white rounded-lg shadow-lg p-6">
                        <h2 className="text-xl font-bold text-gray-800 mb-4 flex items-center gap-2">
                            <FaClock className="text-orange-500" />
                            En cours ({openInventories.length})
                        </h2>
                        <div className="space-y-3">
                            {openInventories.map(archive => (
                                <div
                                    key={archive.id_archive}
                                    className="flex justify-between items-center p-4 bg-orange-50 rounded-lg border border-orange-200"
                                >
                                    <div>
                                        <span className="font-bold text-gray-800">{archive.code_archive}</span>
                                        <p className="text-sm text-gray-600 mt-1">
                                            Démarré le {new Date(archive.date_creation).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}
                                            {getResponsableName(getResponsableId(archive)) && ` par ${getResponsableName(getResponsableId(archive))}`}
                                        </p>
                                        {archive.observations && (
                                            <p className="text-sm text-gray-500 italic mt-1">{archive.observations}</p>
                                        )}
                                        {archive.decided_at && archive.decision_comment && (
                                            <p className="text-sm text-red-600 mt-1"><strong>Rejeté par le Directeur :</strong> {archive.decision_comment}</p>
                                        )}
                                    </div>
                                    <div className="flex gap-2">
                                        <button
                                            onClick={() => setCountingInventory(archive)}
                                            className="flex items-center gap-1 px-3 py-2 bg-blue-100 text-blue-600 rounded-lg hover:bg-blue-200 transition-all"
                                        >
                                            <FaClipboardList /> Feuille de comptage
                                        </button>
                                        <button
                                            onClick={() => openDialog({ action: "cancel", archive })}
                                            className="flex items-center gap-1 px-3 py-2 bg-red-100 text-red-600 rounded-lg hover:bg-red-200 transition-all"
                                        >
                                            <FaBan /> Annuler l&apos;inventaire
                                        </button>
                                    </div>
                                </div>
                            ))}
                        </div>
                    </div>
                )}

                {/* Inventaires soumis au Directeur */}
                {!loading && pendingInventories.map(archive => (
                    <div key={archive.id_archive} className="bg-white rounded-lg shadow-lg p-6 flex justify-between items-center gap-4">
                        <div>
                            <h2 className="text-xl font-bold text-gray-800 flex items-center gap-2">
                                <FaClock className="text-blue-500" /> En attente du Directeur
                            </h2>
                            <p className="text-sm text-gray-600 mt-1">
                                {archive.code_archive}, soumis le {new Date(archive.submitted_at).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}
                            </p>
                        </div>
                        <button
                            onClick={() => viewArchiveDetails(archive)}
                            className="flex items-center gap-1 px-3 py-2 bg-blue-100 text-blue-600 rounded-lg hover:bg-blue-200 transition-all"
                        >
                            <FaEye /> Voir les écarts
                        </button>
                    </div>
                ))}

                {/* Chargement */}
                {loading ? (
                    <div className="flex items-center justify-center h-64">
                        <div className="text-center">
                            <FaSpinner className="animate-spin text-4xl text-primary-start mx-auto mb-4" />
                            <p className="text-gray-600">Chargement des archives...</p>
                        </div>
                    </div>
                ) : (
                    <div className="bg-white rounded-lg shadow-lg p-6">
                        <h2 className="text-xl font-bold text-gray-800 mb-4 flex items-center gap-2">
                            <FaHistory className="text-blue-500" />
                            Archives Terminées ({archives.length})
                        </h2>

                        {archives.length > 0 ? (
                            <div className="space-y-3 max-h-[500px] overflow-y-auto">
                                {archives.map(archive => (
                                    <div
                                        key={archive.id_archive}
                                        className="flex justify-between items-center p-4 bg-gray-50 rounded-lg border border-gray-200"
                                    >
                                        <div>
                                            <div className="flex items-center gap-2">
                                                <span className="font-bold text-gray-800">{archive.code_archive}</span>
                                                <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-green-100 text-green-800">
                                                    <FaCheckCircle className="inline mr-1" />
                                                    Terminé
                                                </span>
                                            </div>
                                            <p className="text-sm text-gray-600 mt-1">
                                                Terminé le: {new Date(archive.date_termine).toLocaleDateString('fr-FR', {
                                                    day: '2-digit',
                                                    month: '2-digit',
                                                    year: 'numeric',
                                                    hour: '2-digit',
                                                    minute: '2-digit'
                                                })}
                                            </p>
                                            {getResponsableId(archive) && (
                                                <p className="text-sm text-gray-500">
                                                    Responsable: {getResponsableName(getResponsableId(archive))}
                                                </p>
                                            )}
                                            {archive.observations && (
                                                <p className="text-sm text-gray-400 italic mt-1">{archive.observations}</p>
                                            )}
                                        </div>
                                        <div className="flex gap-2">
                                            <button
                                                onClick={() => viewArchiveDetails(archive)}
                                                className="flex items-center gap-1 px-3 py-2 bg-blue-100 text-blue-600 rounded-lg hover:bg-blue-200 transition-all"
                                                title="Voir les détails"
                                            >
                                                <FaEye /> Voir
                                            </button>
                                            <button
                                                onClick={() => exportArchiveToPDF(archive)}
                                                className="flex items-center gap-1 px-3 py-2 bg-red-100 text-red-600 rounded-lg hover:bg-red-200 transition-all"
                                                title="Exporter en PDF"
                                            >
                                                <FaFilePdf /> PDF
                                            </button>
                                        </div>
                                    </div>
                                ))}
                            </div>
                        ) : (
                            <div className="text-center py-12 text-gray-500">
                                <FaArchive className="mx-auto text-5xl text-gray-300 mb-4" />
                                <p>Aucune archive d&apos;inventaire terminée</p>
                                <p className="text-sm">Les inventaires terminés apparaîtront ici</p>
                            </div>
                        )}
                    </div>
                )}

                {/* Démarrage ou annulation */}
                {dialog && (
                    <div className="fixed inset-0 !mt-0 bg-black/50 flex items-center justify-center z-50 p-4">
                        <div className="bg-white rounded-xl shadow-2xl p-6 w-full max-w-md" role="dialog" aria-labelledby="inventory-dialog-title">
                            <h2 id="inventory-dialog-title" className="text-xl font-bold text-gray-800 mb-2">
                                {dialog.action === "start" ? "Nouvel inventaire" : `Annuler l'inventaire ${dialog.archive.code_archive}`}
                            </h2>
                            {dialog.action === "start" ? (
                                <label className="block">
                                    <span className="block text-sm font-semibold text-gray-700 mb-1">Observations (facultatif)</span>
                                    <textarea
                                        value={notes}
                                        onChange={(e) => setNotes(e.target.value)}
                                        rows={3}
                                        maxLength={1000}
                                        className="w-full p-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-end"
                                    />
                                </label>
                            ) : (
                                <p className="text-gray-600">Les quantités déjà comptées ne seront pas utilisées. Le stock ne change pas.</p>
                            )}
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
                                    onClick={confirmDialog}
                                    disabled={actionLoading}
                                    className="flex items-center gap-2 px-4 py-2 bg-primary-start text-white rounded-lg hover:opacity-90 transition-all disabled:opacity-50"
                                >
                                    {actionLoading && <FaSpinner className="animate-spin" />}
                                    {dialog.action === "start" ? "Démarrer" : "Annuler l'inventaire"}
                                </button>
                            </div>
                        </div>
                    </div>
                )}

                {/* Modal de détails */}
                {showDetailModal && selectedArchive && (
                    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
                        <div className="bg-white rounded-xl shadow-2xl max-w-5xl w-full max-h-[90vh] overflow-hidden">
                            {/* Header du modal */}
                            <div className="bg-gradient-to-r from-primary-start to-primary-end text-white p-6">
                                <div className="flex justify-between items-start">
                                    <div>
                                        <h2 className="text-xl font-bold">{selectedArchive.code_archive}</h2>
                                        <p className="text-white/80 text-sm mt-1">
                                            {selectedArchive.statut === "A_VALIDER"
                                                ? "En attente de la décision du Directeur"
                                                : `Terminé le ${new Date(selectedArchive.date_termine).toLocaleDateString('fr-FR')}`}
                                            {getResponsableId(selectedArchive) && ` • ${getResponsableName(getResponsableId(selectedArchive))}`}
                                        </p>
                                    </div>
                                    {/* Un seul bouton par action : « Télécharger PDF » et « Fermer »
                                        restent en bas de la fenêtre (CM-R8, CM-S1-05). */}
                                </div>

                            </div>

                            {/* Contenu du modal */}
                            <div className="p-6 overflow-y-auto max-h-[50vh]">
                                {loadingDetails ? (
                                    <div className="flex justify-center items-center h-32">
                                        <FaSpinner className="animate-spin text-3xl text-primary-start" />
                                    </div>
                                ) : archiveDetails.length === 0 ? (
                                    <div className="text-center text-gray-500 py-8">
                                        <FaArchive className="text-4xl mx-auto mb-2 text-gray-300" />
                                        Aucun détail disponible pour cette archive.
                                    </div>
                                ) : (
                                    <div className="space-y-4">
                                        <InventoryGapSummary summary={selectedArchive.gap_summary} total={archiveDetails.length} />
                                        <InventoryGapTable lines={archiveDetails} />
                                    </div>
                                )}
                            </div>

                            {/* Footer du modal */}
                            <div className="bg-gray-100 px-6 py-4 flex justify-end gap-3">
                                {selectedArchive.statut === "CLOTURE" && (
                                    <button
                                        onClick={() => exportArchiveToPDF(selectedArchive)}
                                        className="flex items-center gap-2 bg-red-500 text-white px-4 py-2 rounded-lg hover:bg-red-600 transition-all"
                                    >
                                        <FaFilePdf /> Télécharger PDF
                                    </button>
                                )}
                                <button
                                    onClick={() => setShowDetailModal(false)}
                                    className="bg-gray-500 text-white px-6 py-2 rounded-lg hover:bg-gray-600 transition-all"
                                >
                                    Fermer
                                </button>
                            </div>
                        </div>
                    </div>
                )}
            </div>
        </AccountantDashBoard>
    );
}
