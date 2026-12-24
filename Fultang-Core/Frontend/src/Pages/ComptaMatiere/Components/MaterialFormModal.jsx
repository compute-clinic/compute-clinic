import { useState } from "react";
import PropTypes from "prop-types";
import { FaSave, FaSpinner, FaTimes } from "react-icons/fa";
import { materielMedicalApi, materielDurableApi } from "../../../services/comptabiliteMatiereApi";
import { formatApiError } from "../../../Utils/formatApiError.js";

// Valeurs acceptées par le serveur (MaterielMedical et MaterielDurable).
const CATEGORIES = [["MEDICAMENT", "Médicament"], ["CONSOMMABLE", "Consommable"], ["REACTIF", "Réactif"]];
const UNITS = [
    ["BOITE", "Boîte"], ["FLACON", "Flacon"], ["UNITE", "Unité"],
    ["PLAQUETTE", "Plaquette"], ["SACHET", "Sachet"], ["TUBE", "Tube"]
];
const STATES = [["BON_ETAT", "Bon état"], ["EN_REPARATION", "En réparation"], ["REFORME", "Réformé"]];

const FIELD_LABELS = {
    code_materiel: "Code",
    nom_Materiel: "Nom",
    prix_achat_unitaire: "Prix d'achat",
    prix_vente_unitaire: "Prix de vente",
    critical_threshold: "Seuil critique",
    categorie: "Catégorie",
    unite_mesure: "Unité",
    Etat: "État",
    localisation: "Localisation"
};

const INPUT_CLASS = "w-full p-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-end";

function suggestCode(type, existingCodes) {
    const prefix = type === "medical" ? "MED" : "DUR";
    const numbers = existingCodes
        .filter(code => code?.startsWith(`${prefix}-`))
        .map(code => parseInt(code.split("-")[1]) || 0);
    return `${prefix}-${String(Math.max(0, ...numbers) + 1).padStart(3, "0")}`;
}

function describeError(err) {
    const data = err.response?.data;
    if (err.response?.status !== 400 || !data || typeof data !== "object") return formatApiError(err);
    return Object.entries(data)
        .map(([field, messages]) => {
            const text = [].concat(messages).join(" ");
            return FIELD_LABELS[field] ? `${FIELD_LABELS[field]} : ${text}` : text;
        })
        .join(" ");
}

function Field({ label, children }) {
    return (
        <label className="block">
            <span className="block text-sm font-semibold text-gray-700 mb-1">{label}</span>
            {children}
        </label>
    );
}

Field.propTypes = { label: PropTypes.string.isRequired, children: PropTypes.node.isRequired };

/** Création (material = null) ou modification d'un article du catalogue (CM-S4-01). */
export function MaterialFormModal({ material, existingCodes, onClose, onSaved }) {
    const isEditing = material !== null;
    const [form, setForm] = useState(() => ({
        type: material?.categoryType || "medical",
        code: material?.code || suggestCode("medical", existingCodes),
        name: material?.name || "",
        purchasePrice: material?.prixAchat ?? "",
        salePrice: material?.prixVente ?? "",
        threshold: material?.threshold ?? 10,
        category: material?.medicalCategory || "MEDICAMENT",
        unit: material?.unitCode || "BOITE",
        state: material?.stateCode || "BON_ETAT",
        location: material?.localisation || ""
    }));
    const [error, setError] = useState("");
    const [saving, setSaving] = useState(false);
    const isMedical = form.type === "medical";

    const setField = (field) => (event) => setForm(prev => ({ ...prev, [field]: event.target.value }));

    function changeType(event) {
        const type = event.target.value;
        setForm(prev => ({ ...prev, type, code: suggestCode(type, existingCodes) }));
    }

    async function handleSubmit(event) {
        event.preventDefault();
        setError("");
        setSaving(true);
        const payload = {
            nom_Materiel: form.name.trim(),
            prix_achat_unitaire: form.purchasePrice,
            critical_threshold: form.threshold,
            ...(isMedical
                ? { categorie: form.category, unite_mesure: form.unit, prix_vente_unitaire: form.salePrice }
                : { Etat: form.state, localisation: form.location.trim() })
        };
        const api = isMedical ? materielMedicalApi : materielDurableApi;
        try {
            if (isEditing) {
                await api.patch(material.id, payload);
            } else {
                await api.create({ ...payload, code_materiel: form.code.trim() });
            }
            await onSaved(`« ${payload.nom_Materiel} » a été ${isEditing ? "modifié" : "ajouté au catalogue"}.`);
        } catch (err) {
            setError(describeError(err));
            setSaving(false);
        }
    }

    const renderOptions = (options) => options.map(([value, label]) => <option key={value} value={value}>{label}</option>);

    return (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
            <form
                onSubmit={handleSubmit}
                className="bg-white rounded-xl shadow-2xl p-6 w-full max-w-2xl mx-4 max-h-[90vh] overflow-y-auto"
            >
                <div className="flex justify-between items-center mb-4">
                    <h2 className="text-xl font-bold text-gray-800">{isEditing ? "Modifier l'article" : "Nouvel article"}</h2>
                    <button type="button" onClick={onClose} aria-label="Fermer" className="text-gray-500 hover:text-gray-700">
                        <FaTimes className="w-5 h-5" />
                    </button>
                </div>

                {error && (
                    <div className="mb-4 bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded-lg">{error}</div>
                )}

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <Field label="Type *">
                        <select value={form.type} onChange={changeType} disabled={isEditing} className={`${INPUT_CLASS} disabled:bg-gray-100`}>
                            <option value="medical">Matériel Médical</option>
                            <option value="durable">Matériel Durable</option>
                        </select>
                    </Field>
                    <Field label="Code *">
                        <input type="text" value={form.code} onChange={setField("code")} disabled={isEditing} maxLength={50} required className={`${INPUT_CLASS} font-mono disabled:bg-gray-100`} />
                    </Field>
                    <Field label="Nom *">
                        <input type="text" value={form.name} onChange={setField("name")} maxLength={200} required className={INPUT_CLASS} />
                    </Field>
                    <Field label="Seuil critique *">
                        <input type="number" value={form.threshold} onChange={setField("threshold")} min="0" step="1" required className={INPUT_CLASS} />
                    </Field>
                    <Field label="Prix d'achat (FCFA) *">
                        <input type="number" value={form.purchasePrice} onChange={setField("purchasePrice")} min="0.01" step="0.01" required className={INPUT_CLASS} />
                    </Field>
                    {isMedical ? (
                        <>
                            <Field label="Prix de vente (FCFA) *">
                                <input type="number" value={form.salePrice} onChange={setField("salePrice")} min="0.01" step="0.01" required className={INPUT_CLASS} />
                            </Field>
                            <Field label="Catégorie *">
                                <select value={form.category} onChange={setField("category")} className={INPUT_CLASS}>{renderOptions(CATEGORIES)}</select>
                            </Field>
                            <Field label="Unité *">
                                <select value={form.unit} onChange={setField("unit")} className={INPUT_CLASS}>{renderOptions(UNITS)}</select>
                            </Field>
                        </>
                    ) : (
                        <>
                            <Field label="Localisation *">
                                <input type="text" value={form.location} onChange={setField("location")} maxLength={200} required className={INPUT_CLASS} />
                            </Field>
                            <Field label="État *">
                                <select value={form.state} onChange={setField("state")} className={INPUT_CLASS}>{renderOptions(STATES)}</select>
                            </Field>
                        </>
                    )}
                </div>

                <p className="mt-4 text-sm text-gray-500">
                    {isEditing
                        ? `Stock actuel : ${material.quantity}. Il change seulement par une livraison, une sortie ou un inventaire.`
                        : "L'article est créé avec un stock de 0. Une livraison apportera le stock."}
                </p>

                <div className="mt-6 flex justify-end gap-3">
                    <button type="button" onClick={onClose} disabled={saving} className="px-4 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-100 transition-all">
                        Annuler
                    </button>
                    <button type="submit" disabled={saving} className="flex items-center gap-2 px-4 py-2 bg-primary-start text-white rounded-lg hover:opacity-90 transition-all disabled:opacity-50">
                        {saving ? <FaSpinner className="animate-spin" /> : <FaSave />}
                        Enregistrer
                    </button>
                </div>
            </form>
        </div>
    );
}

MaterialFormModal.propTypes = {
    material: PropTypes.object,
    existingCodes: PropTypes.arrayOf(PropTypes.string).isRequired,
    onClose: PropTypes.func.isRequired,
    onSaved: PropTypes.func.isRequired
};
