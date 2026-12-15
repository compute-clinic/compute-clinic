import PropTypes from 'prop-types';
import { Tag } from 'antd';
import { ChampReglage } from './ChampReglage.jsx';
import { egal, parDomaine, valeurLisible } from './reglagesOutils.js';

/**
 * Réglages d'un établissement (ou d'un modèle), regroupés par domaine du tableau 3 de
 * l'Axe 1. Un réglage qu'aucun service n'applique encore est signalé : sa valeur est
 * enregistrée, mais elle n'a pas encore d'effet.
 */
export function ReglagesFormulaire({ catalogue, valeurs, reference, onChange, lectureSeule = false, etablissements = [], categorie = null }) {
    const entrees = categorie ? catalogue.filter((e) => e.categorie === categorie) : catalogue;
    return (
        <>
            {parDomaine(entrees).map(({ domaine, entrees: liste }) => (
                <section key={domaine} className="bg-white rounded-xl shadow-md border border-gray-100 mb-5">
                    <h2 className="px-5 py-3 border-b border-gray-100 font-semibold text-gray-700">{domaine}</h2>
                    <ul className="divide-y divide-gray-100">
                        {liste.map((entree) => {
                            const modifie = reference && !egal(valeurs[entree.cle], reference[entree.cle]);
                            const enLigne = entree.type === 'tableau';
                            return (
                                <li key={entree.cle} className={`px-5 py-4 flex flex-col ${enLigne ? '' : 'md:flex-row md:items-center'} gap-3`}>
                                    <div className="flex-1">
                                        <p className="font-medium text-gray-800 flex items-center gap-2 flex-wrap">
                                            {entree.libelle}
                                            {modifie && <Tag color="gold">Modifié</Tag>}
                                            {!entree.applique && <Tag>Pas encore appliqué</Tag>}
                                        </p>
                                        <p className="text-sm text-gray-500 mt-1">{entree.description}</p>
                                        <p className="text-xs text-gray-400 mt-1">
                                            Par défaut : {valeurLisible(entree, entree.defaut, etablissements)}
                                            {entree.terrain ? ` · Observé : ${entree.terrain}` : ''}
                                            {!entree.applique ? ' · Valeur enregistrée, sans effet pour l’instant' : ''}
                                        </p>
                                    </div>
                                    <div className={enLigne ? 'w-full' : 'md:w-[320px] md:flex md:justify-end'}>
                                        <ChampReglage entree={entree} valeur={valeurs[entree.cle]} disabled={lectureSeule}
                                            etablissements={etablissements} onChange={(v) => onChange(entree.cle, v)} />
                                    </div>
                                </li>
                            );
                        })}
                    </ul>
                </section>
            ))}
        </>
    );
}

ReglagesFormulaire.propTypes = {
    catalogue: PropTypes.array.isRequired,
    valeurs: PropTypes.object.isRequired,
    reference: PropTypes.object,
    onChange: PropTypes.func.isRequired,
    lectureSeule: PropTypes.bool,
    etablissements: PropTypes.array,
    categorie: PropTypes.string,
};

export default ReglagesFormulaire;
