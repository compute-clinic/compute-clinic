import PropTypes from 'prop-types';
import { History } from 'lucide-react';
import { valeurLisible } from './reglagesOutils.js';

function formaterDate(iso) {
    return iso ? new Date(iso).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : '';
}

/** Versions des réglages : qui, quand, pourquoi, et ce qui a changé (section 5.5 de l'Axe 1). */
export function HistoriqueReglages({ historique, catalogue, etablissements = [] }) {
    const parCle = Object.fromEntries(catalogue.map((e) => [e.cle, e]));
    return (
        <section className="bg-white rounded-xl shadow-md border border-gray-100">
            <h2 className="px-5 py-3 border-b border-gray-100 font-semibold text-gray-700 flex items-center gap-2">
                <History className="w-5 h-5" /> Historique des versions
            </h2>
            {historique.length === 0 ? (
                <p className="px-5 py-4 text-gray-500 text-sm">Aucune version enregistrée : l&apos;établissement suit les valeurs par défaut.</p>
            ) : (
                <ul className="divide-y divide-gray-100">
                    {historique.map((v) => (
                        <li key={v.version} className="px-5 py-4">
                            <p className="font-medium text-gray-800">
                                Version {v.version}
                                <span className="text-gray-500 font-normal">
                                    {' '}· {formaterDate(v.cree_le)}{v.cree_par ? ` · ${v.cree_par}` : ''}
                                </span>
                            </p>
                            {v.motif && <p className="text-sm text-gray-600 mt-1">Motif : {v.motif}</p>}
                            <ul className="mt-1 text-sm text-gray-600 list-disc pl-5">
                                {v.changements.map((c) => (
                                    <li key={c.cle}>
                                        {parCle[c.cle]?.libelle || c.cle} : {valeurLisible(parCle[c.cle], c.avant, etablissements)}
                                        {' → '}{valeurLisible(parCle[c.cle], c.apres, etablissements)}
                                    </li>
                                ))}
                                {v.surcharges_modifiees && <li>Valeurs propres à un service ou à un médecin modifiées</li>}
                            </ul>
                        </li>
                    ))}
                </ul>
            )}
        </section>
    );
}

HistoriqueReglages.propTypes = {
    historique: PropTypes.array.isRequired,
    catalogue: PropTypes.array.isRequired,
    etablissements: PropTypes.array,
};

export default HistoriqueReglages;
