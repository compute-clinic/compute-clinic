import { AccountantDashBoard } from "./Components/AccountantDashboard";
import { AccountantNavLink } from "./AccountantNavLink";
import { AccountantNavBar } from "./Components/AccountantNavBar";
import { useState, useEffect, useMemo } from "react";
import { FaPlus, FaTrash, FaSave, FaSpinner, FaCheckCircle } from "react-icons/fa";
import PropTypes from "prop-types";
import { besoinApi, ligneBesoinApi, materielMedicalApi, materielDurableApi, getPersonnelId } from "../../services/comptabiliteMatiereApi";
import { getFournisseurs } from "../../services/accountantApi";
import { useAuthentication } from "../../Utils/Provider.jsx";

function getMaterielName(materiel) {
    return materiel?.nom_Materiel || materiel?.nom_materiel || materiel?.name || "";
}

function getMaterielId(materiel) {
    return materiel?.idMateriel ?? materiel?.materiel_ptr ?? materiel?.materiel_ptr_id ?? null;
}

// Montant estimé d'une ligne : quantité x prix d'achat du catalogue (DA-1).
// Une ligne hors catalogue n'a pas de prix : on n'en invente pas.
function montantLigne(item) {
    const q = parseInt(item.quantity);
    if (!item.materialId || item.unitPrice == null || !q) return null;
    return q * item.unitPrice;
}

function formatFcfa(n) {
    return new Intl.NumberFormat("fr-FR").format(Math.round(n)) + " FCFA";
}

export function EmitNeed() {
    const { userData } = useAuthentication();
    const [loading, setLoading] = useState(false);
    const [submitting, setSubmitting] = useState(false);
    const [successMessage, setSuccessMessage] = useState("");
    const [error, setError] = useState(null);
    const [materiels, setMateriels] = useState([]);
    const [fournisseurs, setFournisseurs] = useState([]);

    // L'émetteur est toujours l'utilisateur connecté (pas un ancien localStorage)
    const personnelId = userData?.idpersonnel || userData?.id || getPersonnelId();
    const personnelName = useMemo(() => {
        const fromUser = `${userData?.prenom || ""} ${userData?.nom || ""}`.trim();
        if (fromUser) return fromUser;
        return localStorage.getItem("user_name") || "Comptable Matière";
    }, [userData]);

    const [needItems, setNeedItems] = useState([
        { id: 1, material: "", materialId: null, unitPrice: null, quantity: "", priority: "NORMAL", description: "" }
    ]);

    const [needInfo, setNeedInfo] = useState({
        motif: "",
        departement: "Comptabilité Matière",
        fournisseur_souhaite: "",
    });

    // Charger la liste des matériels pour les suggestions
    useEffect(() => {
        loadMateriels();
    }, []);

    async function loadMateriels() {
        try {
            setLoading(true);
            // Charger matériels médicaux et durables
            const [medicaux, durables, fournisseursData] = await Promise.all([
                materielMedicalApi.getAll(),
                materielDurableApi.getAll(),
                getFournisseurs().catch(() => []),
            ]);
            const medData = medicaux.results || medicaux || [];
            const durData = durables.results || durables || [];
            setMateriels([...medData, ...durData].filter(m => m.is_active !== false));
            const fournRaw = Array.isArray(fournisseursData) ? fournisseursData : (fournisseursData?.results || []);
            setFournisseurs(fournRaw.filter((f) => f.actif !== false));
        } catch (err) {
            console.error("Erreur lors du chargement des matériels:", err);
        } finally {
            setLoading(false);
        }
    }

    function addNeedItem() {
        const newItem = {
            id: Date.now(),
            material: "",
            materialId: null,
            unitPrice: null,
            quantity: "",
            priority: "NORMAL",
            description: ""
        };
        setNeedItems([...needItems, newItem]);
    }

    function removeNeedItem(id) {
        if (needItems.length > 1) {
            setNeedItems(needItems.filter(item => item.id !== id));
        }
    }

    function updateNeedItem(id, field, value) {
        setNeedItems(prev => prev.map(item => {
            if (item.id !== id) return item;
            // Retaper le nom à la main détache la ligne de l'article choisi dans le catalogue.
            if (field === 'material') return { ...item, material: value, materialId: null, unitPrice: null };
            return { ...item, [field]: value };
        }));
    }

    // Choix d'un article du catalogue : son identifiant et son prix sont envoyés au serveur (BES-4).
    function selectCatalogueItem(id, materiel) {
        setNeedItems(prev => prev.map(item => item.id === id ? {
            ...item,
            material: getMaterielName(materiel),
            materialId: getMaterielId(materiel),
            unitPrice: materiel.prix_achat_unitaire != null ? Number(materiel.prix_achat_unitaire) : null,
        } : item));
    }

    const montantTotal = needItems.reduce((s, item) => s + (montantLigne(item) || 0), 0);
    const lignesHorsCatalogue = needItems.filter(item => item.material && !item.materialId).length;

    // Garder personnel_id aligné avec l'utilisateur connecté
    useEffect(() => {
        if (personnelId) {
            localStorage.setItem("personnel_id", String(personnelId));
        }
        if (personnelName) {
            localStorage.setItem("user_name", personnelName);
        }
    }, [personnelId, personnelName]);

    async function handleSubmit(e) {
        e.preventDefault();

        // Validation
        if (!needInfo.motif.trim()) {
            alert("Veuillez saisir un motif pour le besoin !");
            return;
        }

        const hasEmptyItem = needItems.some(item => !item.material || !item.quantity);
        if (hasEmptyItem) {
            alert("Veuillez remplir tous les articles (matériel et quantité) !");
            return;
        }

        try {
            setSubmitting(true);
            setError(null);

            // ============================================
            // CRÉATION DU BESOIN (TABLE: besoin)
            // Champs requis selon BD:
            // - idPersonnel_emetteur (FK vers Personnel)
            // - motif (TextField)
            // - statut (ENUM: NON_TRAITE par défaut)
            // - date_creation_besoin (DateTime, auto)
            // ============================================
            const besoinData = {
                motif: needInfo.motif,
                idPersonnel_emetteur: personnelId,
                statut: "NON_TRAITE",
                fournisseur_souhaite: needInfo.fournisseur_souhaite || "",
            };

            const newBesoin = await besoinApi.create(besoinData);

            // ============================================
            // CRÉATION DES LIGNES DE BESOIN (TABLE: ligne_besoin)
            // Champs requis selon BD:
            // - id_besoin (FK vers Besoin)
            // - materiel_nom (CharField)
            // - quantite_demandee (PositiveInt)
            // - priorite (ENUM: LOW/NORMAL/HIGH)
            // - description_justification (TextField, nullable)
            // ============================================
            for (const item of needItems) {
                await ligneBesoinApi.create({
                    id_besoin: newBesoin.idBesoin,
                    id_materiel: item.materialId,
                    materiel_nom: item.material,
                    quantite_demandee: parseInt(item.quantity),
                    priorite: item.priority,
                    description_justification: item.description || ""
                });
            }

            // Réinitialiser le formulaire
            setNeedItems([{ id: Date.now(), material: "", materialId: null, unitPrice: null, quantity: "", priority: "NORMAL", description: "" }]);
            setNeedInfo({ motif: "", departement: "Comptabilité Matière", fournisseur_souhaite: "" });

            setSuccessMessage("Besoin envoyé avec succès ! Le directeur sera notifié.");
            setTimeout(() => setSuccessMessage(""), 5000);

        } catch (err) {
            console.error("Erreur lors de l'envoi du besoin:", err);
            setError("Impossible d'envoyer le besoin. Veuillez réessayer.");
        } finally {
            setSubmitting(false);
        }
    }

    return (
        <AccountantDashBoard
            linkList={AccountantNavLink}
            requiredRole={"compta_matiere"} requiredFunctionalService="COMPTA_MATIERE"
        >
            <AccountantNavBar />
            <div className="p-6 space-y-6">
                <div className="flex justify-between items-center">
                    <h1 className="text-3xl font-bold text-gray-800">Émettre un Besoin</h1>
                </div>

                {successMessage && (
                    <div className="bg-green-100 border border-green-400 text-green-700 px-4 py-3 rounded-lg flex items-center gap-2">
                        <FaCheckCircle />
                        {successMessage}
                    </div>
                )}

                {error && (
                    <div className="bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded-lg">
                        {error}
                    </div>
                )}

                <form onSubmit={handleSubmit} className="space-y-6">
                    {/* Informations générales */}
                    <div className="bg-white rounded-lg shadow-lg p-6">
                        <h2 className="text-xl font-bold text-gray-800 mb-4">Informations Générales</h2>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                            {/* Émetteur (automatique) */}
                            <div>
                                <label className="block text-sm font-semibold text-gray-700 mb-2">
                                    Émis par
                                </label>
                                <input
                                    type="text"
                                    value={personnelName}
                                    className="w-full p-3 border border-gray-300 rounded-lg bg-gray-100 text-gray-600"
                                    readOnly
                                />
                                <p className="text-xs text-gray-500 mt-1">Utilisateur : {personnelName}</p>
                            </div>

                            {/* Département (automatique) */}
                            <div>
                                <label className="block text-sm font-semibold text-gray-700 mb-2">
                                    Département
                                </label>
                                <input
                                    type="text"
                                    value={needInfo.departement}
                                    className="w-full p-3 border border-gray-300 rounded-lg bg-gray-100 text-gray-600"
                                    readOnly
                                />
                                <p className="text-xs text-gray-500 mt-1">Rempli automatiquement</p>
                            </div>

                            {/* Motif du besoin */}
                            <div className="md:col-span-2">
                                <label className="block text-sm font-semibold text-gray-700 mb-2">
                                    Motif du besoin *
                                </label>
                                <textarea
                                    value={needInfo.motif}
                                    onChange={(e) => setNeedInfo({ ...needInfo, motif: e.target.value })}
                                    className="w-full p-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all"
                                    placeholder="Décrivez le motif de votre demande..."
                                    rows="3"
                                    required
                                />
                            </div>

                            <div>
                                <label className="block text-sm font-semibold text-gray-700 mb-2">
                                    Fournisseur souhaité <span className="text-gray-400 font-normal">(optionnel)</span>
                                </label>
                                <select
                                    value={needInfo.fournisseur_souhaite}
                                    onChange={(e) => setNeedInfo({ ...needInfo, fournisseur_souhaite: e.target.value })}
                                    className="w-full p-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                                >
                                    <option value="">— Aucune préférence —</option>
                                    {fournisseurs.map((f) => (
                                        <option key={f.id} value={f.raison_sociale || f.nom}>{f.raison_sociale || f.nom}</option>
                                    ))}
                                </select>
                                {fournisseurs.length === 0 && (
                                    <p className="text-xs text-gray-500 mt-1">Catalogue fournisseurs indisponible — saisissez le motif en détail.</p>
                                )}
                            </div>

                            {/* Date de demande (automatique) */}
                            <div>
                                <label className="block text-sm font-semibold text-gray-700 mb-2">
                                    Date de demande
                                </label>
                                <input
                                    type="date"
                                    value={new Date().toISOString().split('T')[0]}
                                    className="w-full p-3 border border-gray-300 rounded-lg bg-gray-100"
                                    readOnly
                                />
                            </div>
                        </div>
                    </div>

                    {/* Liste des matériels demandés */}
                    <div className="bg-white rounded-lg shadow-lg p-6">
                        <div className="flex justify-between items-center mb-4">
                            <h2 className="text-xl font-bold text-gray-800">Matériels Demandés</h2>
                            <button
                                type="button"
                                onClick={addNeedItem}
                                className="flex items-center gap-2 px-4 py-2 bg-blue-500 text-white rounded-lg hover:bg-blue-600 transition-all duration-300"
                            >
                                <FaPlus /> Ajouter un article
                            </button>
                        </div>

                        <div className="space-y-4">
                            {needItems.map((item, index) => (
                                <NeedItemRow
                                    key={item.id}
                                    item={item}
                                    index={index}
                                    materiels={materiels}
                                    onUpdate={updateNeedItem}
                                    onSelect={selectCatalogueItem}
                                    onRemove={removeNeedItem}
                                    canRemove={needItems.length > 1}
                                />
                            ))}
                        </div>

                        {/* Montant estimé à partir des prix du catalogue (DA-1) */}
                        <div className="mt-4 flex flex-col items-end text-sm">
                            <p className="font-semibold text-gray-800">
                                Montant estimé : {formatFcfa(montantTotal)}
                            </p>
                            {lignesHorsCatalogue > 0 && (
                                <p className="text-xs text-gray-500">
                                    {lignesHorsCatalogue} article(s) hors catalogue : non compté(s) dans le montant.
                                    Choisissez l&apos;article dans la liste proposée pour l&apos;inclure.
                                </p>
                            )}
                        </div>
                    </div>

                    {/* Bouton de soumission */}
                    <div className="flex justify-end gap-4">
                        <button
                            type="button"
                            onClick={() => {
                                setNeedItems([{ id: Date.now(), material: "", materialId: null, unitPrice: null, quantity: "", priority: "NORMAL", description: "" }]);
                                setNeedInfo({ motif: "", departement: "Comptabilité Matière", fournisseur_souhaite: "" });
                            }}
                            className="px-6 py-3 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-100 transition-all duration-300"
                        >
                            Réinitialiser
                        </button>
                        <button
                            type="submit"
                            disabled={submitting}
                            className="flex items-center gap-2 px-6 py-3 bg-green-500 text-white rounded-lg hover:bg-green-600 transition-all duration-300 disabled:opacity-50"
                        >
                            {submitting ? <FaSpinner className="animate-spin" /> : <FaSave />}
                            Enregistrer le besoin
                        </button>
                    </div>
                </form>
            </div>
        </AccountantDashBoard>
    );
}

function NeedItemRow({ item, index, materiels, onUpdate, onSelect, onRemove, canRemove }) {
    NeedItemRow.propTypes = {
        item: PropTypes.object.isRequired,
        index: PropTypes.number.isRequired,
        materiels: PropTypes.array.isRequired,
        onUpdate: PropTypes.func.isRequired,
        onSelect: PropTypes.func.isRequired,
        onRemove: PropTypes.func.isRequired,
        canRemove: PropTypes.bool.isRequired
    };

    const [suggestions, setSuggestions] = useState([]);
    const [showSuggestions, setShowSuggestions] = useState(false);

    function handleMaterialChange(value) {
        onUpdate(item.id, 'material', value);

        if (value.length >= 2) {
            const filtered = materiels.filter(m =>
                getMaterielName(m).toLowerCase().includes(value.toLowerCase())
            ).slice(0, 8);
            setSuggestions(filtered);
            setShowSuggestions(filtered.length > 0);
        } else {
            setSuggestions([]);
            setShowSuggestions(false);
        }
    }

    function selectSuggestion(materiel) {
        const name = getMaterielName(materiel);
        if (!name) return;
        onSelect(item.id, materiel);
        setSuggestions([]);
        setShowSuggestions(false);
    }

    return (
        <div className="bg-gray-50 p-4 rounded-lg border border-gray-200">
            <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
                {/* materiel_nom - Nom du matériel demandé */}
                <div className="md:col-span-2 relative">
                    <label className="block text-sm font-semibold text-gray-700 mb-2">
                        Matériel * <span className="text-xs text-gray-400">(materiel_nom)</span>
                    </label>
                    <input
                        type="text"
                        value={item.material}
                        onChange={(e) => handleMaterialChange(e.target.value)}
                        onBlur={() => setTimeout(() => setShowSuggestions(false), 250)}
                        onFocus={() => {
                            if (item.material.length >= 2 && suggestions.length > 0) {
                                setShowSuggestions(true);
                            }
                        }}
                        className="w-full p-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                        placeholder="Nom du matériel"
                        autoComplete="off"
                        required
                    />
                    {showSuggestions && suggestions.length > 0 && (
                        <div className="absolute z-20 w-full bg-white border border-gray-300 rounded-lg mt-1 shadow-lg max-h-48 overflow-y-auto">
                            {suggestions.map(m => {
                                const name = getMaterielName(m);
                                return (
                                    <div
                                        key={m.idMateriel || m.materiel_ptr_id || name}
                                        className="p-2 hover:bg-blue-50 cursor-pointer"
                                        onMouseDown={(e) => {
                                            // Empêche le blur de l'input avant la sélection
                                            e.preventDefault();
                                            selectSuggestion(m);
                                        }}
                                    >
                                        <p className="font-medium">{name}</p>
                                        <p className="text-xs text-gray-500">
                                            Stock: {m.quantite_stock ?? 0}
                                            {m.prix_achat_unitaire != null && ` · ${formatFcfa(Number(m.prix_achat_unitaire))}`}
                                        </p>
                                    </div>
                                );
                            })}
                        </div>
                    )}
                    {item.material && (
                        <p className="text-xs text-gray-500 mt-1">
                            {item.materialId
                                ? `Article du catalogue${montantLigne(item) != null ? ` · ${formatFcfa(montantLigne(item))}` : ""}`
                                : "Hors catalogue : choisissez l'article dans la liste proposée"}
                        </p>
                    )}
                </div>

                {/* quantite_demandee */}
                <div>
                    <label className="block text-sm font-semibold text-gray-700 mb-2">
                        Quantité * <span className="text-xs text-gray-400">(quantite_demandee)</span>
                    </label>
                    <input
                        type="number"
                        value={item.quantity}
                        onChange={(e) => onUpdate(item.id, 'quantity', e.target.value)}
                        className="w-full p-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                        placeholder="0"
                        min="1"
                        required
                    />
                </div>

                {/* priorite - ENUM: LOW/NORMAL/HIGH */}
                <div>
                    <label className="block text-sm font-semibold text-gray-700 mb-2">
                        Priorité <span className="text-xs text-gray-400">(priorite)</span>
                    </label>
                    <select
                        value={item.priority}
                        onChange={(e) => onUpdate(item.id, 'priority', e.target.value)}
                        className="w-full p-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                    >
                        <option value="LOW">Basse</option>
                        <option value="NORMAL">Normale</option>
                        <option value="HIGH">Haute</option>
                    </select>
                </div>

                <div className="flex items-end">
                    {canRemove && (
                        <button
                            type="button"
                            onClick={() => onRemove(item.id)}
                            className="w-full p-2 bg-red-500 text-white rounded-lg hover:bg-red-600 transition-all duration-300"
                        >
                            <FaTrash className="mx-auto" />
                        </button>
                    )}
                </div>
            </div>

            {/* description_justification */}
            <div className="mt-3">
                <label className="block text-sm font-semibold text-gray-700 mb-2">
                    Description / Justification <span className="text-xs text-gray-400">(description_justification)</span>
                </label>
                <textarea
                    value={item.description}
                    onChange={(e) => onUpdate(item.id, 'description', e.target.value)}
                    className="w-full p-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                    placeholder="Raison de la demande..."
                    rows="2"
                />
            </div>
        </div>
    );
}
