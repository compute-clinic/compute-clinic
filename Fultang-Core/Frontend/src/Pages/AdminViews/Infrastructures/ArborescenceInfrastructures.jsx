import { useEffect, useState } from 'react';
import { Alert, Button, Empty, Progress, Skeleton, Tag, Tooltip } from 'antd';
import { Building2, Layers, BedDouble, RefreshCw } from 'lucide-react';
import { ETATS_LIT, STATUTS_BATIMENT, getArborescence } from '../../../services/infrastructureApi.js';
import { formatApiError } from '../../../Utils/formatApiError.js';

const STATUTS_SALLE = {
    DISPONIBLE: { libelle: 'Disponible', couleur: 'green' },
    OCCUPEE: { libelle: 'Occupée', couleur: 'red' },
    EN_MAINTENANCE: { libelle: 'En maintenance', couleur: 'orange' },
    HORS_SERVICE: { libelle: 'Hors service', couleur: 'default' },
    RESERVEE: { libelle: 'Réservée', couleur: 'blue' },
};

function couleurRemplissage(disponibles, total) {
    if (!total) return '#9ca3af';
    const libres = disponibles / total;
    if (libres === 0) return '#ef4444';
    if (libres < 0.5) return '#f59e0b';
    return '#10b981';
}

function Tuile({ icone: Icone, libelle, valeur, detail }) {
    return (
        <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4 flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-primary-end/10 text-primary-end flex items-center justify-center">
                <Icone className="w-5 h-5" />
            </div>
            <div>
                <p className="text-xs text-gray-500">{libelle}</p>
                <p className="text-xl font-bold text-gray-800">{valeur}</p>
                {detail && <p className="text-xs text-gray-400">{detail}</p>}
            </div>
        </div>
    );
}

function CarteSalle({ salle }) {
    const total = salle.nb_places_total || 0;
    const disponibles = (salle.lits || []).length ? salle.lits.filter((l) => l.etat === 'LIBRE').length
        : (salle.nb_places_disponibles ?? total);
    const statut = STATUTS_SALLE[salle.statut] || { libelle: salle.statut, couleur: 'default' };
    return (
        <div className="rounded-lg border border-gray-200 bg-white p-3 w-52 hover:shadow-md transition-shadow">
            <div className="flex items-center justify-between">
                <span className="font-semibold text-gray-800">{salle.code || `N° ${salle.numero}`}</span>
                <Tag color={statut.couleur} className="mr-0">{statut.libelle}</Tag>
            </div>
            <p className="text-xs text-gray-500 truncate" title={salle.type_nom}>{salle.type_nom}</p>
            <p className="text-sm text-gray-700 truncate mt-1" title={salle.service_nom}>{salle.service_nom}</p>
            {(salle.lits || []).length > 0 && (
                <div className="flex flex-wrap gap-1 mt-2">
                    {salle.lits.map((lit) => (
                        <Tooltip key={lit.id} title={`Lit ${lit.numero} : ${ETATS_LIT[lit.etat]?.libelle || lit.etat}`}>
                            <BedDouble className={`w-4 h-4 ${COULEUR_LIT[lit.etat] || 'text-gray-400'}`} />
                        </Tooltip>
                    ))}
                </div>
            )}
            {salle.accueil && salle.accueil !== 'LITS' ? (
                <p className="text-xs text-gray-500 mt-2">
                    {salle.accueil === 'PLACES' ? `${total} place(s)` : (total ? `Capacité : ${total} ${salle.unite_capacite || ''}` : 'Sans lits ni places')}
                </p>
            ) : (
                <Tooltip title={`${disponibles} lit(s) libre(s) sur ${total}`}>
                    <div className="mt-2">
                        <Progress percent={total ? Math.round(((total - disponibles) / total) * 100) : 0} size="small"
                            strokeColor={couleurRemplissage(disponibles, total)} showInfo={false} />
                        <p className="text-xs text-gray-500">{disponibles} / {total} lit(s) libre(s)</p>
                    </div>
                </Tooltip>
            )}
        </div>
    );
}

const COULEUR_LIT = { LIBRE: 'text-emerald-500', OCCUPE: 'text-rose-500', NETTOYAGE: 'text-amber-500', HORS_SERVICE: 'text-gray-300' };

/**
 * Vue d'ensemble des infrastructures (SAL-2, IP-S1-08) : bâtiments → étages → salles, en une lecture
 * de `GET /infrastructure/arborescence/`. Jamais de page blanche : chargement, état vide ou message d'erreur.
 */
export function ArborescenceInfrastructures() {
    const [donnees, setDonnees] = useState(null);
    const [erreur, setErreur] = useState('');
    const [chargement, setChargement] = useState(true);

    async function charger() {
        setChargement(true);
        setErreur('');
        try {
            setDonnees(await getArborescence());
        } catch (error) {
            setErreur(formatApiError(error, 'Impossible de charger les infrastructures.'));
        } finally {
            setChargement(false);
        }
    }

    useEffect(() => { charger(); }, []);

    if (chargement && !donnees) return <Skeleton active paragraph={{ rows: 6 }} />;
    if (erreur) {
        return (
            <Alert type="error" showIcon message="Infrastructures indisponibles" description={erreur}
                action={<Button onClick={charger} icon={<RefreshCw className="w-4 h-4" />}>Réessayer</Button>} />
        );
    }
    const { batiments = [], totaux = {}, noms_des_services_lus: nomsLus = true } = donnees || {};
    if (batiments.length === 0) {
        return <Empty description="Aucun bâtiment enregistré. Demandez-en un dans l'onglet « Bâtiments » ; le directeur le valide." />;
    }
    const places = totaux.places || 0;
    const libres = totaux.places_disponibles || 0;

    return (
        <div className="space-y-6">
            {!nomsLus && (
                <Alert type="warning" showIcon
                    message="Le service du personnel ne répond pas : les salles affichent le numéro de leur service au lieu de son nom." />
            )}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <Tuile icone={Building2} libelle="Bâtiments" valeur={totaux.batiments ?? 0} />
                <Tuile icone={Layers} libelle="Étages" valeur={totaux.etages ?? 0} />
                <Tuile icone={BedDouble} libelle="Salles" valeur={totaux.salles ?? 0} />
                <Tuile icone={BedDouble} libelle="Lits libres (chambres)" valeur={`${totaux.lits_libres ?? 0} / ${totaux.lits ?? 0}`}
                    detail={`${totaux.lits_occupes ?? 0} occupé(s) · ${totaux.places ?? 0} place(s) dans les salles d'accueil`} />
            </div>
            {batiments.map((batiment) => (
                <section key={batiment.id} className="bg-white rounded-xl border border-gray-100 shadow-sm p-5">
                    <header className="flex items-center gap-3 mb-4">
                        <Building2 className="w-6 h-6 text-primary-end" />
                        <div>
                            <h2 className="text-lg font-semibold text-gray-800">
                                {batiment.code ? `${batiment.code} — ` : ''}{batiment.nom}
                                {batiment.statut && batiment.statut !== 'VALIDE' && (
                                    <Tag className="ml-2" color={STATUTS_BATIMENT[batiment.statut]?.couleur}>{batiment.statut_libelle}</Tag>
                                )}
                            </h2>
                            <p className="text-xs text-gray-500">
                                {batiment.type_nom} · {batiment.etages.length} étage(s) enregistré(s) sur {batiment.nb_etages}
                            </p>
                        </div>
                    </header>
                    {batiment.etages.length === 0 && <p className="text-sm text-gray-500">Aucun étage enregistré.</p>}
                    <div className="space-y-4">
                        {batiment.etages.map((etage) => (
                            <div key={etage.id} className="border-l-4 border-primary-end/30 pl-4">
                                <p className="text-sm font-medium text-gray-700 mb-2">
                                    {etage.nom || (etage.numero === 0 ? 'Rez-de-chaussée' : `Étage ${etage.numero}`)}
                                    <span className="text-gray-400 font-normal"> · {etage.salles.length} salle(s)</span>
                                </p>
                                {etage.salles.length === 0
                                    ? <p className="text-xs text-gray-400">Aucune salle.</p>
                                    : <div className="flex flex-wrap gap-3">{etage.salles.map((salle) => <CarteSalle key={salle.id} salle={salle} />)}</div>}
                            </div>
                        ))}
                    </div>
                </section>
            ))}
        </div>
    );
}

export default ArborescenceInfrastructures;
