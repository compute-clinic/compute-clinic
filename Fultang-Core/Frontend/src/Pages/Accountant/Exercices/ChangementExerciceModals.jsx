import { useEffect, useState } from 'react';
import PropTypes from 'prop-types';
import { Alert, Button, Form, Input, Modal, Select, Spin, message } from 'antd';
import { LockOutlined } from '@ant-design/icons';
import { cloturerExercice, createExercice, getControleCloture, regulariserCaisse } from '../../../services/accountantApi';

const fcfa = (n) => `${new Intl.NumberFormat('fr-FR').format(n || 0)} FCFA`;
const jour = (d) => new Date(d).toLocaleDateString('fr-FR');
const erreur = (e, defaut) => message.error(e.response?.data?.error || defaut, 8);

const formeExercice = PropTypes.shape({
    id: PropTypes.number, annee: PropTypes.number, statut: PropTypes.string, date_fin: PropTypes.string,
});

/** Ouvre l'exercice qui suit le dernier : l'année et les dates sont fixées par le serveur. */
export const OuvrirExerciceModal = ({ dernier, ouvert, onFermer, onTermine }) => {
    const [enCours, setEnCours] = useState(false);
    const annee = dernier ? dernier.annee + 1 : new Date().getFullYear();

    const ouvrir = async () => {
        setEnCours(true);
        try {
            const res = await createExercice({ annee });
            message.success(res.transfert?.created
                ? `Exercice ${res.annee} ouvert. Trésorerie transférée : ${fcfa(res.transfert.tresorerie_reportee)}.`
                : `Exercice ${res.annee} ouvert.`, 8);
            onTermine();
        } catch (e) {
            erreur(e, "Impossible d'ouvrir cet exercice.");
        } finally {
            setEnCours(false);
        }
    };

    return (
        <Modal
            title={`Ouvrir l'exercice ${annee}`} open={ouvert} onCancel={onFermer} onOk={ouvrir}
            okText={`Ouvrir l'exercice ${annee}`} cancelText="Annuler" confirmLoading={enCours}
        >
            {dernier ? (
                <>
                    <p>
                        Il commence le lendemain du {jour(dernier.date_fin)} et dure douze mois. Les soldes de{' '}
                        {dernier.annee} (caisse, banque, créances, dettes, résultat) y sont transférés tout de suite.
                    </p>
                    {dernier.statut === 'ouvert' && (
                        <Alert
                            type="info" showIcon
                            message={`${dernier.annee} reste ouvert jusqu'à sa clôture`}
                            description={`Vous continuez à y travailler. Ce qui change d'ici là sera ajouté au transfert à la clôture de ${dernier.annee}, ou avant avec « Actualiser le transfert ».`}
                        />
                    )}
                </>
            ) : <p>Premier exercice de l&apos;établissement, du 1er janvier au 31 décembre {annee}.</p>}
        </Modal>
    );
};
OuvrirExerciceModal.propTypes = {
    dernier: formeExercice, ouvert: PropTypes.bool, onFermer: PropTypes.func, onTermine: PropTypes.func,
};

const PROVENANCES = [
    { value: 'banque', label: 'Versement ou retrait à la banque non enregistré' },
    { value: 'report', label: 'Fond de caisse de départ ou erreur d’une année antérieure' },
    { value: 'ecart', label: 'Écart de caisse inexpliqué (perte ou gain de l’année)' },
];

const RegularisationCaisse = ({ exercice, caisse, onFait }) => {
    const [enCours, setEnCours] = useState(false);
    const enregistrer = async (valeurs) => {
        setEnCours(true);
        try {
            const res = await regulariserCaisse(exercice.id, valeurs);
            message.success(`Régularisation enregistrée : écriture ${res.numero_piece}.`);
            onFait();
        } catch (e) {
            erreur(e, 'Régularisation impossible.');
        } finally {
            setEnCours(false);
        }
    };
    return (
        <Form layout="vertical" onFinish={enregistrer} className="border rounded-lg p-3">
            <p className="font-semibold mb-2">
                Régulariser la caisse : {fcfa(caisse.tiroir - caisse.compte)} à passer
            </p>
            <Form.Item name="contrepartie" label="D’où vient la différence ?"
                rules={[{ required: true, message: 'Choisissez une origine' }]}>
                <Select options={PROVENANCES} placeholder="Choisir" />
            </Form.Item>
            <Form.Item name="motif" label="Motif"
                rules={[{ required: true, whitespace: true, min: 5, message: '5 caractères au moins' }]}>
                <Input maxLength={150} placeholder="Ex : bordereau de versement du 28/12" />
            </Form.Item>
            <Button htmlType="submit" loading={enCours}>Enregistrer la régularisation</Button>
        </Form>
    );
};
RegularisationCaisse.propTypes = {
    exercice: PropTypes.object, caisse: PropTypes.object, onFait: PropTypes.func,
};

/** Chiffres soumis au directeur et contrôles : même présentation chez lui et chez le comptable. */
export const ResumeCloture = ({ controle }) => (
    <div className="grid grid-cols-3 gap-2 text-center">
        {[['Produits', 'produits'], ['Charges', 'charges'], ['Résultat', 'resultat']].map(([libelle, cle]) => (
            <div key={cle} className="rounded-lg bg-slate-50 border p-2">
                <div className="text-xs text-gray-500">{libelle}</div>
                <div className="font-bold">{fcfa(controle.chiffres?.[cle])}</div>
            </div>
        ))}
    </div>
);
ResumeCloture.propTypes = { controle: PropTypes.object };

export const Points = ({ points }) => (
    <ul className="list-disc pl-5 m-0">
        {points.map((p) => (
            <li key={p.message}>
                {p.message}{p.nombre ? ` Nombre : ${p.nombre}.` : ''}
                {p.elements?.length ? <div className="text-xs text-gray-500">{p.elements.join(', ')}</div> : null}
            </li>
        ))}
    </ul>
);
Points.propTypes = { points: PropTypes.array };

/** Contrôle avant clôture : le bouton ne s'active que si rien n'est resté en suspens. */
export const CloturerExerciceModal = ({ exercice, onFermer, onTermine }) => {
    const [controle, setControle] = useState(null);
    const [enCours, setEnCours] = useState(false);

    const [version, setVersion] = useState(0);

    useEffect(() => {
        setControle(null);
        if (!exercice) return undefined;
        let actuel = true;
        getControleCloture(exercice.id)
            .then((res) => actuel && setControle(res))
            .catch((e) => { if (actuel) { erreur(e, 'Contrôle de clôture impossible.'); onFermer(); } });
        return () => { actuel = false; };
    }, [exercice?.id, version]);

    const cloturer = async () => {
        setEnCours(true);
        try {
            const res = await cloturerExercice(exercice.id);
            message.success(
                `Exercice ${exercice.annee} clôturé. Résultat net : ${fcfa(res.resultat_net)}. `
                + `Soldes transférés dans l'exercice ${res.report_a_nouveau?.exercice_cible}.`, 8);
            onTermine();
        } catch (e) {
            erreur(e, 'Clôture impossible.');
        } finally {
            setEnCours(false);
        }
    };

    return (
        <Modal
            title={`Clôturer l'exercice ${exercice?.annee ?? ''}`} open={!!exercice} onCancel={onFermer}
            footer={[
                <Button key="non" onClick={onFermer}>Fermer</Button>,
                <Button key="oui" type="primary" danger icon={<LockOutlined />} loading={enCours}
                    disabled={!controle?.peut_cloturer} onClick={cloturer}>
                    Clôturer définitivement
                </Button>,
            ]}
        >
            {!controle || !exercice ? <div className="text-center py-6"><Spin /></div> : (
                <div className="space-y-3">
                    <ResumeCloture controle={controle} />
                    {controle.accord_possible ? (
                        <Alert type="info" showIcon message="En attente de l’accord du directeur"
                            description="Tout est réglé de votre côté. Le directeur approuve les chiffres dans son espace, page « Clôture d’exercice », puis vous pourrez clôturer." />
                    ) : controle.bloquants.length > 0 ? (
                        <Alert type="error" showIcon message="À régler avant la clôture"
                            description={<Points points={controle.bloquants} />} />
                    ) : (
                        <Alert type="success" showIcon message="Tout est prêt pour la clôture"
                            description={`La clôture est définitive : plus aucune écriture ne pourra être datée de ${exercice.annee}. `
                                + (controle.exercice_suivant_ouvert
                                    ? `Les soldes définitifs seront transférés dans l'exercice ${controle.exercice_suivant}.`
                                    : `L'exercice ${controle.exercice_suivant} sera ouvert et recevra les soldes.`)} />
                    )}
                    {controle.bloquants.some((b) => b.code === 'CAISSE_DIFFERENTE') && (
                        <RegularisationCaisse exercice={exercice} caisse={controle.caisse}
                            onFait={() => setVersion((v) => v + 1)} />
                    )}
                    {controle.avertissements.length > 0 && (
                        <Alert type="warning" showIcon message="À savoir"
                            description={<Points points={controle.avertissements} />} />
                    )}
                </div>
            )}
        </Modal>
    );
};
CloturerExerciceModal.propTypes = { exercice: formeExercice, onFermer: PropTypes.func, onTermine: PropTypes.func };
