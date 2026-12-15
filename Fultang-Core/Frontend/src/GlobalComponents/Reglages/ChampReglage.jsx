import PropTypes from 'prop-types';
import { Switch, Select, InputNumber, Input } from 'antd';
import { Plus, Trash2 } from 'lucide-react';
import { ligneVide } from './reglagesOutils.js';

/** Tableau de lignes (grilles de prix, remises, prix des chambres). */
function EditeurTableau({ entree, valeur, onChange, disabled }) {
    const lignes = Array.isArray(valeur) ? valeur : [];
    const changerCellule = (i, cle, v) => onChange(lignes.map((l, j) => (j === i ? { ...l, [cle]: v } : l)));
    return (
        <div className="w-full">
            {lignes.length === 0 && <p className="text-sm text-gray-400 mb-2">Aucune ligne.</p>}
            {lignes.length > 0 && (
                <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                        <thead>
                            <tr className="text-left text-gray-500">
                                {entree.colonnes.map((c) => <th key={c.cle} className="py-1 pr-2 font-medium">{c.libelle}</th>)}
                                <th />
                            </tr>
                        </thead>
                        <tbody>
                            {lignes.map((ligne, i) => (
                                <tr key={i}>
                                    {entree.colonnes.map((c) => (
                                        <td key={c.cle} className="py-1 pr-2">
                                            {c.type === 'nombre' && (
                                                <InputNumber value={ligne[c.cle]} min={c.minimum} max={c.maximum} disabled={disabled}
                                                    onChange={(v) => changerCellule(i, c.cle, v ?? 0)} className="w-32" />
                                            )}
                                            {c.type === 'choix' && (
                                                <Select value={ligne[c.cle]} disabled={disabled} className="min-w-[140px]"
                                                    onChange={(v) => changerCellule(i, c.cle, v)}
                                                    options={c.choix.map((x) => ({ value: x, label: c.libelles_choix?.[x] || x }))} />
                                            )}
                                            {c.type === 'texte' && (
                                                <Input value={ligne[c.cle]} disabled={disabled} maxLength={200}
                                                    onChange={(e) => changerCellule(i, c.cle, e.target.value)} />
                                            )}
                                        </td>
                                    ))}
                                    <td className="py-1">
                                        {!disabled && (
                                            <button type="button" title="Retirer la ligne" className="p-1 text-gray-500 hover:text-red-600"
                                                onClick={() => onChange(lignes.filter((_, j) => j !== i))}>
                                                <Trash2 className="w-4 h-4" />
                                            </button>
                                        )}
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}
            {!disabled && (
                <button type="button" onClick={() => onChange([...lignes, ligneVide(entree.colonnes)])}
                    className="mt-2 inline-flex items-center gap-1 text-sm text-gray-700 border border-gray-300 rounded-lg px-3 py-1">
                    <Plus className="w-4 h-4" /> Ajouter une ligne
                </button>
            )}
        </div>
    );
}

EditeurTableau.propTypes = {
    entree: PropTypes.object.isRequired,
    valeur: PropTypes.any,
    onChange: PropTypes.func.isRequired,
    disabled: PropTypes.bool,
};

/** Champ de saisie d'un réglage, selon son type dans le catalogue. */
export function ChampReglage({ entree, valeur, onChange, disabled = false, etablissements = [] }) {
    switch (entree.type) {
        case 'booleen':
            return <Switch checked={Boolean(valeur)} disabled={disabled} checkedChildren="Oui" unCheckedChildren="Non" onChange={onChange} />;
        case 'choix':
            return (
                <Select value={valeur} disabled={disabled} className="min-w-[260px]" onChange={onChange} placeholder="À choisir"
                    options={entree.choix.map((c) => ({ value: c, label: entree.libelles_choix?.[c] || c }))} />
            );
        case 'liste':
            return (
                <Select mode="multiple" value={valeur || []} disabled={disabled} className="min-w-[260px]" onChange={onChange}
                    options={entree.choix.map((c) => ({ value: c, label: entree.libelles_choix?.[c] || c }))} />
            );
        case 'etablissements':
            return (
                <Select mode="multiple" value={valeur || []} disabled={disabled} className="min-w-[260px]" onChange={onChange}
                    placeholder="Aucun établissement lié"
                    options={etablissements.map((e) => ({ value: e.identifier, label: e.name }))} />
            );
        case 'texte':
            return (
                <Input.TextArea value={valeur} disabled={disabled} maxLength={500} autoSize={{ minRows: 1, maxRows: 4 }}
                    className="min-w-[260px]" onChange={(e) => onChange(e.target.value)} />
            );
        case 'tableau':
            return <EditeurTableau entree={entree} valeur={valeur} onChange={onChange} disabled={disabled} />;
        default:
            return (
                <InputNumber value={valeur} disabled={disabled} min={entree.minimum} max={entree.maximum} precision={0}
                    addonAfter={entree.unite} className="w-48" placeholder="À choisir"
                    onChange={(v) => onChange(v === null ? undefined : v)} />
            );
    }
}

ChampReglage.propTypes = {
    entree: PropTypes.object.isRequired,
    valeur: PropTypes.any,
    onChange: PropTypes.func.isRequired,
    disabled: PropTypes.bool,
    etablissements: PropTypes.array,
};

export default ChampReglage;
