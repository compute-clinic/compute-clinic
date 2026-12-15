import { useState } from 'react';
import PropTypes from 'prop-types';
import { Select } from 'antd';
import { Plus, Trash2 } from 'lucide-react';
import { ChampReglage } from './ChampReglage.jsx';

const NIVEAUX = [
    { cle: 'service', titre: 'Par service', cible: 'un service' },
    { cle: 'praticien', titre: 'Par médecin', cible: 'un médecin' },
];

/**
 * Troisième niveau du document de l'Axe 1 (section 5.1) : ce qui varie à l'intérieur d'un
 * même établissement. Une valeur réglée pour un service ou un médecin remplace celle de
 * l'établissement ; seuls les réglages prévus pour ce niveau sont proposés.
 *
 * surcharges : {service: {id: {libelle, valeurs}}, praticien: {...}}
 */
export function SurchargesEditeur({ catalogue, valeursEtablissement, surcharges, onChange, lectureSeule = false, cibles }) {
    const [ajout, setAjout] = useState({});
    const parCle = Object.fromEntries(catalogue.map((e) => [e.cle, e]));

    const majCible = (niveau, id, donnees) => {
        const copie = { ...(surcharges[niveau] || {}) };
        if (donnees === null) delete copie[id];
        else copie[id] = donnees;
        onChange({ ...surcharges, [niveau]: copie });
    };

    return (
        <>
            {NIVEAUX.map(({ cle: niveau, titre, cible }) => {
                const reglables = catalogue.filter((e) => e.niveaux.includes(niveau));
                const existants = surcharges[niveau] || {};
                const disponibles = (cibles[niveau] || []).filter((c) => !existants[c.id]);
                return (
                    <section key={niveau} className="bg-white rounded-xl shadow-md border border-gray-100 mb-5">
                        <h2 className="px-5 py-3 border-b border-gray-100 font-semibold text-gray-700">{titre}</h2>
                        <p className="px-5 pt-3 text-sm text-gray-500">
                            Réglages qui peuvent changer pour {cible} : {reglables.map((e) => e.libelle).join(', ')}.
                        </p>
                        {Object.keys(existants).length === 0 && (
                            <p className="px-5 py-3 text-sm text-gray-400">Aucune valeur propre : les réglages de l&apos;établissement s&apos;appliquent.</p>
                        )}
                        <ul className="divide-y divide-gray-100">
                            {Object.entries(existants).map(([id, donnees]) => {
                                const restants = reglables.filter((e) => !(e.cle in donnees.valeurs));
                                return (
                                    <li key={id} className="px-5 py-4">
                                        <div className="flex items-center justify-between">
                                            <p className="font-medium text-gray-800">{donnees.libelle}</p>
                                            {!lectureSeule && (
                                                <button type="button" title="Retirer toutes ses valeurs propres" className="p-1 text-gray-500 hover:text-red-600"
                                                    onClick={() => majCible(niveau, id, null)}>
                                                    <Trash2 className="w-4 h-4" />
                                                </button>
                                            )}
                                        </div>
                                        {Object.entries(donnees.valeurs).map(([cleReglage, valeur]) => (
                                            <div key={cleReglage} className="flex flex-col md:flex-row md:items-center gap-2 mt-3 pl-3 border-l-2 border-gray-200">
                                                <div className="flex-1 text-sm text-gray-700">{parCle[cleReglage]?.libelle || cleReglage}</div>
                                                <ChampReglage entree={parCle[cleReglage]} valeur={valeur} disabled={lectureSeule}
                                                    onChange={(v) => majCible(niveau, id, { ...donnees, valeurs: { ...donnees.valeurs, [cleReglage]: v } })} />
                                                {!lectureSeule && (
                                                    <button type="button" title="Revenir à la valeur de l'établissement" className="p-1 text-gray-500 hover:text-red-600"
                                                        onClick={() => {
                                                            const valeurs = { ...donnees.valeurs };
                                                            delete valeurs[cleReglage];
                                                            majCible(niveau, id, Object.keys(valeurs).length ? { ...donnees, valeurs } : null);
                                                        }}>
                                                        <Trash2 className="w-4 h-4" />
                                                    </button>
                                                )}
                                            </div>
                                        ))}
                                        {!lectureSeule && restants.length > 0 && (
                                            <Select className="mt-3 min-w-[260px]" placeholder="Ajouter un réglage propre" value={null}
                                                options={restants.map((e) => ({ value: e.cle, label: e.libelle }))}
                                                onChange={(cleReglage) => majCible(niveau, id, {
                                                    ...donnees, valeurs: { ...donnees.valeurs, [cleReglage]: valeursEtablissement[cleReglage] },
                                                })} />
                                        )}
                                    </li>
                                );
                            })}
                        </ul>
                        {!lectureSeule && (
                            <div className="px-5 py-4 border-t border-gray-100 flex flex-wrap items-center gap-2">
                                <Select className="min-w-[260px]" placeholder={`Choisir ${cible}`} value={ajout[niveau] ?? null}
                                    showSearch optionFilterProp="label"
                                    options={disponibles.map((c) => ({ value: c.id, label: c.libelle }))}
                                    onChange={(v) => setAjout((a) => ({ ...a, [niveau]: v }))} />
                                <button type="button" disabled={!ajout[niveau]}
                                    className="inline-flex items-center gap-1 text-sm text-gray-700 border border-gray-300 rounded-lg px-3 py-1 disabled:opacity-40"
                                    onClick={() => {
                                        const choisi = disponibles.find((c) => c.id === ajout[niveau]);
                                        const premier = reglables[0];
                                        majCible(niveau, choisi.id, { libelle: choisi.libelle, valeurs: { [premier.cle]: valeursEtablissement[premier.cle] } });
                                        setAjout((a) => ({ ...a, [niveau]: null }));
                                    }}>
                                    <Plus className="w-4 h-4" /> Ajouter
                                </button>
                            </div>
                        )}
                    </section>
                );
            })}
        </>
    );
}

SurchargesEditeur.propTypes = {
    catalogue: PropTypes.array.isRequired,
    valeursEtablissement: PropTypes.object.isRequired,
    surcharges: PropTypes.object.isRequired,
    onChange: PropTypes.func.isRequired,
    lectureSeule: PropTypes.bool,
    cibles: PropTypes.object.isRequired,
};

export default SurchargesEditeur;
