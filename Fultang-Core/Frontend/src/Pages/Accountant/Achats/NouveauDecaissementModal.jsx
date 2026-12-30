import { useCallback, useEffect, useMemo, useState } from 'react';
import PropTypes from 'prop-types';
import { Alert, Button, Form, Input, InputNumber, Modal, Radio, Select, message } from 'antd';
import { createCategorieSortie, createOrdrePaiement, getCategoriesSortie, getComptesComptables } from '../../../services/accountantApi';
import { formatApiError } from '../../../Utils/formatApiError.js';

const requis = (texte) => [{ required: true, whitespace: true, message: texte }];
const liste = (reponse) => reponse?.results || reponse || [];

// Les salaires et cotisations passeront par le module Personnel.
const NATURES_EXCLUES = ['salaire', 'charge_sociale'];
const codeDe = (libelle) => libelle.normalize('NFD').replace(/[^a-zA-Z0-9]+/g, '').toUpperCase().slice(0, 12);

/** Sortie d'argent sans facture fournisseur : loyer, électricité, transport, entretien… */
export default function NouveauDecaissementModal({ ouvert, onFermer, onCree }) {
    const [form] = Form.useForm();
    const [formNature] = Form.useForm();
    const [natures, setNatures] = useState([]);
    const [comptes, setComptes] = useState([]);
    const [natureOuverte, setNatureOuverte] = useState(false);
    const [enCours, setEnCours] = useState(false);

    const charger = useCallback(async () => {
        try {
            const [n, c] = await Promise.all([getCategoriesSortie(), getComptesComptables()]);
            setNatures(liste(n));
            setComptes(liste(c));
        } catch (e) {
            message.error(formatApiError(e, 'Les natures de dépense n’ont pas pu être chargées.'));
        }
    }, []);
    useEffect(() => { if (ouvert) charger(); }, [ouvert, charger]);

    const optionsNature = useMemo(() => {
        const vus = new Set();
        return natures.filter((n) => !NATURES_EXCLUES.includes(n.type_categorie)).flatMap((n) => {
            const compte = comptes.find((c) => c.id === n.compte_comptable);
            const label = `${n.libelle}${compte ? ` (${compte.numero_compte})` : ''}`;
            // La même nature existe parfois sous deux codes.
            if (vus.has(label)) return [];
            vus.add(label);
            return [{ value: n.id, label }];
        }).sort((a, b) => a.label.localeCompare(b.label));
    }, [natures, comptes]);

    const optionsCompte = useMemo(() => comptes.filter((c) => String(c.classe) === '6' && c.actif !== false)
        .map((c) => ({ value: c.id, label: `${c.numero_compte} – ${c.libelle}` })), [comptes]);

    const enregistrer = async (valeurs) => {
        setEnCours(true);
        try {
            const ordre = await createOrdrePaiement(valeurs);
            message.success(`Décaissement ${ordre.numero} envoyé au directeur pour accord.`);
            form.resetFields();
            onFermer();
            onCree();
        } catch (e) {
            message.error(formatApiError(e, 'Le décaissement n’a pas pu être enregistré.'), 6);
        } finally {
            setEnCours(false);
        }
    };

    const ajouterNature = async ({ libelle, compte_comptable }) => {
        setEnCours(true);
        try {
            const nature = await createCategorieSortie({
                libelle: libelle.trim(), compte_comptable, type_categorie: 'fonctionnement',
                code: `${codeDe(libelle)}-${Date.now().toString(36).slice(-5).toUpperCase()}`,
            });
            await charger();
            form.setFieldValue('categorie', nature.id);
            formNature.resetFields();
            setNatureOuverte(false);
        } catch (e) {
            message.error(formatApiError(e, 'La nature n’a pas pu être ajoutée.'), 6);
        } finally {
            setEnCours(false);
        }
    };

    return (
        <>
            <Modal open={ouvert} onCancel={onFermer} title="Nouveau décaissement" okText="Envoyer au directeur"
                cancelText="Annuler" confirmLoading={enCours} onOk={form.submit} width={620}>
                <Alert className="mb-4" type="info" showIcon
                    message="Pour une dépense sans facture fournisseur enregistrée. Une facture déjà saisie se paie dans « Achats & Sorties »." />
                <Form form={form} layout="vertical" onFinish={enregistrer} initialValues={{ mode_paiement: 'caisse' }}>
                    <Form.Item label="Nature de la dépense" required>
                        <div className="flex gap-2">
                            <Form.Item name="categorie" noStyle rules={[{ required: true, message: 'Choisissez la nature.' }]}>
                                <Select showSearch optionFilterProp="label" options={optionsNature} placeholder="Choisir une nature" />
                            </Form.Item>
                            <Button onClick={() => setNatureOuverte(true)}>Nouvelle nature</Button>
                        </div>
                    </Form.Item>
                    <Form.Item name="motif" label="Motif" rules={requis('Indiquez le motif.')}>
                        <Input maxLength={300} placeholder="Exemple : électricité de décembre" />
                    </Form.Item>
                    <Form.Item name="beneficiaire" label="Bénéficiaire (qui reçoit l’argent)" rules={requis('Indiquez le bénéficiaire.')}>
                        <Input maxLength={200} />
                    </Form.Item>
                    <div className="grid grid-cols-2 gap-4">
                        <Form.Item name="montant" label="Montant" rules={[{ required: true, message: 'Indiquez le montant.' }]}>
                            <InputNumber min={1} precision={0} addonAfter="FCFA" className="w-full" />
                        </Form.Item>
                        <Form.Item name="piece_justificative" label="N° de la pièce justificative"
                            rules={requis('Indiquez le numéro de la pièce.')}>
                            <Input maxLength={100} placeholder="Facture, reçu, contrat…" />
                        </Form.Item>
                    </div>
                    <Form.Item name="mode_paiement" label="L’argent sort de">
                        <Radio.Group options={[
                            { value: 'caisse', label: 'La caisse (espèces)' },
                            { value: 'virement', label: 'La banque (virement)' },
                            { value: 'cheque', label: 'La banque (chèque)' },
                        ]} />
                    </Form.Item>
                </Form>
            </Modal>
            <Modal open={natureOuverte} onCancel={() => setNatureOuverte(false)} title="Nouvelle nature de dépense"
                okText="Ajouter" cancelText="Annuler" confirmLoading={enCours} onOk={formNature.submit}>
                <Form form={formNature} layout="vertical" onFinish={ajouterNature}>
                    <Form.Item name="libelle" label="Nom" rules={requis('Indiquez le nom.')}>
                        <Input maxLength={200} placeholder="Exemple : loyer, carburant, gardiennage" />
                    </Form.Item>
                    <Form.Item name="compte_comptable" label="Compte de charge" rules={[{ required: true, message: 'Choisissez le compte.' }]}
                        extra="C’est ce compte qui recevra la dépense dans le grand livre.">
                        <Select showSearch optionFilterProp="label" options={optionsCompte} placeholder="Choisir un compte de classe 6" />
                    </Form.Item>
                </Form>
            </Modal>
        </>
    );
}

NouveauDecaissementModal.propTypes = {
    ouvert: PropTypes.bool.isRequired,
    onFermer: PropTypes.func.isRequired,
    onCree: PropTypes.func.isRequired,
};
