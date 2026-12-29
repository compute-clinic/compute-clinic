import { useCallback, useEffect, useRef, useState } from 'react';
import PropTypes from 'prop-types';
import {
    AutoComplete, Button, Checkbox, Col, DatePicker, Form, Input, InputNumber, Modal, Row, Select, message,
} from 'antd';
import { Plus, Trash2 } from 'lucide-react';
import dayjs from 'dayjs';
import { getFicheEncaissement, getPatients } from '../../services/caissierApi.js';
import { chercherTarifs, facturerPatient } from '../../services/facturesPatientApi.js';
import { formatApiError } from '../../Utils/formatApiError.js';

const fcfa = (v) => `${new Intl.NumberFormat('fr-FR').format(Number(v) || 0)} FCFA`;
const nomComplet = (p) => `${p.prenom || ''} ${p.nom || ''}`.trim();
const TYPES = [
    ['consultation', 'Consultation'], ['hospitalisation', 'Hospitalisation'], ['laboratoire', 'Laboratoire'],
    ['pharmacie', 'Pharmacie'], ['imagerie', 'Imagerie'], ['chirurgie', 'Chirurgie'], ['autre', 'Autre'],
].map(([value, label]) => ({ value, label }));
const LIGNE_VIDE = { libelle: '', type_recette: 'consultation', quantite: 1, prix_unitaire: null };

/** Appelle `chercher` quand la saisie s'arrête, et ignore les réponses arrivées en retard. */
function useRechercheDifferee(chercher) {
    const minuteur = useRef(null);
    const dernier = useRef(0);
    useEffect(() => () => clearTimeout(minuteur.current), []);
    return useCallback((texte) => {
        clearTimeout(minuteur.current);
        const numero = ++dernier.current;
        minuteur.current = setTimeout(() => chercher(texte, () => numero === dernier.current), 300);
    }, [chercher]);
}

/**
 * Création d'une facture par le caissier, avec tous ses renseignements.
 * `patient` : déjà choisi (liste des patients) ; sinon il se recherche ici.
 * `onCreee(facture, patient, encaisser)` : facture enregistrée ; `encaisser` : la régler tout de suite.
 */
export default function NouvelleFactureModal({ open, patient = null, onClose, onCreee }) {
    const [form] = Form.useForm();
    const [patients, setPatients] = useState([]);
    const [choisi, setChoisi] = useState(null);
    const [actes, setActes] = useState([]); // actes du suivi médical pas encore facturés
    const [coches, setCoches] = useState([]);
    const [tarifs, setTarifs] = useState([]);
    const [envoi, setEnvoi] = useState(false);
    const lignes = Form.useWatch('lignes', form) || [];

    const chercherPatients = useRechercheDifferee(useCallback(async (q, estDernier) => {
        try {
            const r = await getPatients({ q });
            if (estDernier()) setPatients(r.data);
        } catch (e) {
            message.error(formatApiError(e, 'La recherche de patients a échoué.'));
        }
    }, []));
    const chercherTarif = useRechercheDifferee(useCallback(async (texte, estDernier) => {
        try {
            const r = await chercherTarifs(texte);
            if (estDernier()) setTarifs(r);
        } catch {
            setTarifs([]); // le tarif n'est qu'une aide : la ligne se saisit aussi à la main
        }
    }, []));

    useEffect(() => {
        if (!open) return;
        form.resetFields();
        setChoisi(patient);
        setPatients(patient ? [patient] : []);
        if (patient) form.setFieldValue('patient_id', patient.id);
        else chercherPatients('');
        chercherTarif('');
    }, [open, patient, form, chercherPatients, chercherTarif]);

    useEffect(() => {
        setActes([]);
        setCoches([]);
        if (!open || !choisi) return undefined;
        let actuel = true;
        getFicheEncaissement(choisi.id)
            .then((r) => { if (actuel) setActes(r.data?.prestations_a_payer || []); })
            .catch(() => message.warning('Les actes du suivi médical n’ont pas pu être lus : vérifiez qu’ils ne sont pas saisis deux fois.'));
        return () => { actuel = false; };
    }, [open, choisi]);

    const remplirDepuisTarif = (index, tarif) => {
        const type = TYPES.some((t) => t.value === tarif.type_prestation) ? tarif.type_prestation : 'autre';
        form.setFieldValue(['lignes', index], {
            ...form.getFieldValue(['lignes', index]),
            libelle: tarif.libelle, type_recette: type, prix_unitaire: Number(tarif.tarif),
        });
        if (tarif.service_hospitalier && !form.getFieldValue('service')) form.setFieldValue('service', tarif.service_hospitalier);
    };

    const actesCoches = actes.filter((a) => coches.includes(a.id));
    const total = actesCoches.reduce((s, a) => s + Number(a.montant || 0), 0)
        + lignes.reduce((s, l) => s + (Number(l?.quantite) || 0) * (Number(l?.prix_unitaire) || 0), 0);

    const enregistrer = async (encaisser) => {
        let v;
        try {
            v = await form.validateFields();
        } catch {
            return; // les champs en erreur sont signalés dans le formulaire
        }
        const { lignes: saisies = [], date_echeance: echeance, ...reste } = v;
        if (!saisies.length && !actesCoches.length) {
            message.warning('Ajoutez au moins un acte à la facture.');
            return;
        }
        const visite = coches.map(String).find((id) => id.startsWith('visite-'));
        setEnvoi(true);
        try {
            const { facture } = await facturerPatient({
                ...reste,
                patient_nom: nomComplet(choisi),
                visite_id: visite ? visite.slice(7) : '',
                date_echeance: echeance ? echeance.format('YYYY-MM-DD') : '',
                lignes: [
                    ...actesCoches.map((a) => ({
                        prestation: a.id, libelle: a.libelle, montant: a.montant, type_recette: a.type_recette || 'autre',
                    })),
                    ...saisies,
                ],
            });
            message.success(`Facture ${facture.numero} enregistrée : ${fcfa(facture.reste_du)} à payer.`);
            onCreee(facture, choisi, encaisser);
        } catch (e) {
            message.error(formatApiError(e, 'La facture n’a pas pu être enregistrée.'), 6);
        } finally {
            setEnvoi(false);
        }
    };

    return (
        <Modal open={open} onCancel={onClose} width={920} title="Nouvelle facture" maskClosable={false} forceRender
            footer={[
                <Button key="annuler" onClick={onClose}>Annuler</Button>,
                <Button key="facture" loading={envoi} onClick={() => enregistrer(false)}>Enregistrer la facture</Button>,
                <Button key="encaisser" type="primary" loading={envoi} onClick={() => enregistrer(true)}>Enregistrer et encaisser</Button>,
            ]}>
            <Form form={form} layout="vertical" initialValues={{ lignes: [] }}>
                <Row gutter={16}>
                    <Col xs={24} md={12}>
                        <Form.Item name="patient_id" label="Patient" rules={[{ required: true, message: 'Choisissez le patient.' }]}>
                            <Select showSearch filterOption={false} disabled={!!patient} onSearch={chercherPatients}
                                placeholder="Nom, matricule ou téléphone"
                                onChange={(id) => setChoisi(patients.find((p) => p.id === id) || null)}
                                options={patients.map((p) => ({ value: p.id, label: `${nomComplet(p)}${p.matricule ? ` — ${p.matricule}` : ''}` }))} />
                        </Form.Item>
                    </Col>
                    <Col xs={12} md={6}>
                        <Form.Item label="Date de la facture"><Input value={dayjs().format('DD/MM/YYYY')} disabled /></Form.Item>
                    </Col>
                    <Col xs={12} md={6}>
                        <Form.Item name="date_echeance" label="Échéance">
                            <DatePicker format="DD/MM/YYYY" className="w-full" disabledDate={(d) => d && d.isBefore(dayjs(), 'day')} />
                        </Form.Item>
                    </Col>
                    <Col xs={24} md={12}>
                        <Form.Item name="service" label="Service"><Input maxLength={100} placeholder="Ex : Médecine générale" /></Form.Item>
                    </Col>
                    <Col xs={24} md={12}>
                        <Form.Item name="prescripteur" label="Prescripteur"><Input maxLength={200} placeholder="Ex : Dr Mbarga" /></Form.Item>
                    </Col>
                </Row>

                {actes.length > 0 && (
                    <div className="mb-4 rounded-lg border border-blue-200 bg-blue-50 p-3">
                        <p className="font-semibold mb-2">Actes du patient pas encore facturés</p>
                        <Checkbox.Group value={coches} onChange={setCoches} className="flex flex-col gap-1"
                            options={actes.map((a) => ({ value: a.id, label: `${a.libelle} — ${fcfa(a.montant)}` }))} />
                    </div>
                )}

                <p className="font-semibold mb-2">{actes.length > 0 ? 'Autres actes' : 'Actes facturés'}</p>
                <Form.List name="lignes">
                    {(champs, { add, remove }) => (
                        <>
                            {champs.map(({ key, name }) => (
                                <Row key={key} gutter={8} align="top">
                                    <Col xs={24} md={9}>
                                        <Form.Item name={[name, 'libelle']} rules={[{ required: true, whitespace: true, message: 'Libellé obligatoire' }]}>
                                            <AutoComplete placeholder="Acte (tarif proposé ou saisie libre)" maxLength={300}
                                                onSearch={chercherTarif} aria-label={`Acte ${name + 1}`}
                                                onSelect={(_, option) => remplirDepuisTarif(name, option.tarif)}
                                                options={tarifs.map((t) => ({ key: t.id, value: t.libelle, label: `${t.libelle} — ${fcfa(t.tarif)}`, tarif: t }))} />
                                        </Form.Item>
                                    </Col>
                                    <Col xs={8} md={5}><Form.Item name={[name, 'type_recette']}><Select options={TYPES} /></Form.Item></Col>
                                    <Col xs={6} md={3}>
                                        <Form.Item name={[name, 'quantite']} rules={[{ required: true, message: 'Quantité' }]}>
                                            <InputNumber min={1} max={10000} precision={0} className="w-full" aria-label={`Quantité ${name + 1}`} />
                                        </Form.Item>
                                    </Col>
                                    <Col xs={7} md={5}>
                                        <Form.Item name={[name, 'prix_unitaire']} rules={[{ required: true, message: 'Prix obligatoire' }]}>
                                            <InputNumber min={1} precision={0} placeholder="Prix unitaire" className="w-full" aria-label={`Prix unitaire ${name + 1}`} />
                                        </Form.Item>
                                    </Col>
                                    <Col xs={3} md={2}><Button danger icon={<Trash2 size={16} />} aria-label={`Retirer l’acte ${name + 1}`} onClick={() => remove(name)} /></Col>
                                </Row>
                            ))}
                            <Button icon={<Plus size={16} />} onClick={() => add({ ...LIGNE_VIDE })}>Ajouter un acte</Button>
                        </>
                    )}
                </Form.List>
                <p className="text-right text-lg font-bold my-3">Total : {fcfa(total)}</p>

                <Row gutter={16}>
                    <Col xs={24} md={12}><Form.Item name="payeur" label="Payeur (si ce n’est pas le patient)"><Input maxLength={200} /></Form.Item></Col>
                    <Col xs={24} md={12}><Form.Item name="payeur_telephone" label="Téléphone du payeur"><Input maxLength={30} /></Form.Item></Col>
                    <Col xs={24} md={12}><Form.Item name="assureur" label="Assureur ou société"><Input maxLength={200} /></Form.Item></Col>
                    <Col xs={24} md={12}><Form.Item name="numero_police" label="N° de police ou de prise en charge"><Input maxLength={100} /></Form.Item></Col>
                    <Col xs={24}><Form.Item name="motif" label="Motif (vide : la liste des actes)"><Input maxLength={300} /></Form.Item></Col>
                    <Col xs={24}><Form.Item name="observations" label="Observations"><Input.TextArea rows={2} maxLength={1000} /></Form.Item></Col>
                </Row>
            </Form>
        </Modal>
    );
}

NouvelleFactureModal.propTypes = {
    open: PropTypes.bool.isRequired,
    patient: PropTypes.object,
    onClose: PropTypes.func.isRequired,
    onCreee: PropTypes.func.isRequired,
};
