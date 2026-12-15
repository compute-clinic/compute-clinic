import { useEffect, useMemo, useState } from "react";
import { Copy, Pencil, Trash2, Loader2, LayoutTemplate } from "lucide-react";
import { Input, Modal, Select } from "antd";
import { CustomDashboard } from "../../../GlobalComponents/CustomDashboard.jsx";
import { AppHeader } from "../../../GlobalComponents/AppHeader.jsx";
import { platformAdminNavLink } from "../platformAdminNavLink.js";
import {
    getCatalogueReglages, getModelesEtablissement, modifierModeleEtablissement, dupliquerModeleEtablissement,
    supprimerModeleEtablissement,
} from "../../../services/platformAdminApi.js";
import { useFeedback } from "../../../contexts/FeedbackContext.jsx";
import { formatApiError } from "../../../Utils/formatApiError.js";
import { ReglagesFormulaire } from "../../../GlobalComponents/Reglages/ReglagesFormulaire.jsx";
import { egal, valeurLisible } from "../../../GlobalComponents/Reglages/reglagesOutils.js";

/**
 * Modèles d'établissement (document de l'Axe 1, section 5.2) : ils préremplissent les
 * réglages à la création d'un établissement. L'administrateur de la plateforme peut les
 * dupliquer et les adapter. Un modèle ne garde que les réglages qu'il fixe ; les autres
 * suivent les valeurs par défaut du catalogue.
 */
export function ModelesEtablissementPage() {
    const { showSuccess, showError } = useFeedback();
    const [catalogue, setCatalogue] = useState(null);
    const [modeles, setModeles] = useState([]);
    const [edition, setEdition] = useState(null); // { id, nom, description, valeurs, a_demander }
    const [enregistrement, setEnregistrement] = useState(false);

    const defauts = useMemo(
        () => Object.fromEntries((catalogue?.catalogue || []).map((e) => [e.cle, e.defaut])), [catalogue]);
    const parCle = useMemo(
        () => Object.fromEntries((catalogue?.catalogue || []).map((e) => [e.cle, e])), [catalogue]);

    const charger = async () => {
        try {
            const [c, m] = await Promise.all([getCatalogueReglages(), getModelesEtablissement()]);
            setCatalogue(c);
            setModeles(m);
        } catch (e) {
            showError(formatApiError(e, "Impossible de charger les modèles d'établissement."));
        }
    };

    useEffect(() => {
        charger();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const ouvrir = (m) => setEdition({
        id: m.id, nom: m.nom, description: m.description, a_demander: m.a_demander,
        valeurs: { ...defauts, ...m.valeurs }, fixes: Object.keys(m.valeurs),
    });

    const enregistrer = async () => {
        setEnregistrement(true);
        try {
            // Un modèle garde les réglages qu'il fixait et ceux qui s'écartent du défaut.
            const valeurs = Object.fromEntries(Object.entries(edition.valeurs)
                .filter(([cle, v]) => edition.fixes.includes(cle) || !egal(v, defauts[cle])));
            await modifierModeleEtablissement(edition.id, {
                nom: edition.nom, description: edition.description, valeurs, a_demander: edition.a_demander,
            });
            showSuccess("Modèle enregistré.");
            setEdition(null);
            await charger();
        } catch (e) {
            showError(formatApiError(e, "Le modèle n'a pas pu être enregistré."));
        } finally {
            setEnregistrement(false);
        }
    };

    const dupliquer = async (m) => {
        try {
            const copie = await dupliquerModeleEtablissement(m.id, `${m.nom} (copie)`);
            await charger();
            ouvrir(copie);
        } catch (e) {
            showError(formatApiError(e, "Le modèle n'a pas pu être dupliqué."));
        }
    };

    const supprimer = (m) => {
        Modal.confirm({
            title: `Supprimer le modèle « ${m.nom} » ?`,
            content: "Les établissements déjà créés avec ce modèle gardent leurs réglages.",
            okText: "Supprimer", cancelText: "Annuler", okButtonProps: { danger: true },
            onOk: async () => {
                try {
                    await supprimerModeleEtablissement(m.id);
                    await charger();
                } catch (e) {
                    showError(formatApiError(e, "Le modèle n'a pas pu être supprimé."));
                }
            },
        });
    };

    return (
        <CustomDashboard linkList={platformAdminNavLink} requiredRole="platform_admin" brandLabel="ComputeClinic Platform" showTenantIdentity={false}>
            <AppHeader subtitle="Platform Admin" title="Modèles d'établissement" />
            <div className="p-6 bg-gray-50 min-h-screen">
                <p className="text-gray-500 mb-5 max-w-3xl">
                    Un modèle préremplit les réglages d&apos;un établissement à sa création ; l&apos;administrateur de
                    l&apos;établissement les ajuste ensuite. Les réglages « à demander » ne sont pas préremplis : ils sont
                    choisis à chaque création.
                </p>
                {!catalogue ? (
                    <div className="flex justify-center py-10"><Loader2 className="w-6 h-6 animate-spin text-gray-400" /></div>
                ) : (
                    <div className="grid gap-4 md:grid-cols-2">
                        {modeles.map((m) => (
                            <div key={m.id} className="bg-white rounded-xl shadow-md border border-gray-100 p-5">
                                <div className="flex items-start justify-between gap-3">
                                    <h2 className="font-bold text-gray-800 flex items-center gap-2">
                                        <LayoutTemplate className="w-5 h-5 text-gray-500" /> {m.nom}
                                    </h2>
                                    <div className="flex gap-1">
                                        <button type="button" title="Modifier" onClick={() => ouvrir(m)} className="p-2 rounded-lg hover:bg-gray-100"><Pencil className="w-4 h-4" /></button>
                                        <button type="button" title="Dupliquer" onClick={() => dupliquer(m)} className="p-2 rounded-lg hover:bg-gray-100"><Copy className="w-4 h-4" /></button>
                                        <button type="button" title="Supprimer" onClick={() => supprimer(m)} className="p-2 rounded-lg hover:bg-gray-100 text-red-600"><Trash2 className="w-4 h-4" /></button>
                                    </div>
                                </div>
                                <p className="text-sm text-gray-500 mt-2">{m.description}</p>
                                <ul className="mt-3 text-sm text-gray-600 list-disc pl-5">
                                    {Object.entries(m.valeurs).map(([cle, v]) => (
                                        <li key={cle}>{parCle[cle]?.libelle || cle} : {valeurLisible(parCle[cle], v)}</li>
                                    ))}
                                </ul>
                                {m.a_demander.length > 0 && (
                                    <p className="text-sm text-gray-600 mt-2">
                                        À demander à la création : {m.a_demander.map((c) => parCle[c]?.libelle || c).join(", ")}.
                                    </p>
                                )}
                            </div>
                        ))}
                    </div>
                )}
            </div>

            <Modal open={Boolean(edition)} width={980} title="Modifier le modèle" okText="Enregistrer" cancelText="Annuler"
                confirmLoading={enregistrement} onOk={enregistrer} onCancel={() => setEdition(null)} destroyOnClose>
                {edition && (
                    <div className="space-y-4 max-h-[70vh] overflow-y-auto pr-2">
                        <label className="block text-sm font-medium text-gray-700">Nom
                            <Input value={edition.nom} maxLength={150} onChange={(e) => setEdition({ ...edition, nom: e.target.value })} />
                        </label>
                        <label className="block text-sm font-medium text-gray-700">Description
                            <Input.TextArea value={edition.description} rows={2} onChange={(e) => setEdition({ ...edition, description: e.target.value })} />
                        </label>
                        <label className="block text-sm font-medium text-gray-700">Réglages à demander à la création
                            <Select mode="multiple" className="w-full" value={edition.a_demander}
                                onChange={(v) => setEdition({ ...edition, a_demander: v })}
                                options={catalogue.catalogue.map((e) => ({ value: e.cle, label: e.libelle }))} />
                        </label>
                        <ReglagesFormulaire catalogue={catalogue.catalogue} valeurs={edition.valeurs} reference={defauts}
                            onChange={(cle, v) => setEdition({ ...edition, valeurs: { ...edition.valeurs, [cle]: v } })} />
                    </div>
                )}
            </Modal>
        </CustomDashboard>
    );
}

export default ModelesEtablissementPage;
