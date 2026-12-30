import { useCallback, useEffect, useState } from 'react';
import { Alert, AutoComplete, Button, Card, Form, InputNumber, Modal, Table, message } from 'antd';
import { PlusOutlined } from '@ant-design/icons';
import { createDepenseMenue, getDepensesMenues } from '../../../services/accountantApi';
import { getCaisseOuverte } from '../../../services/caissierApi.js';
import { MOTIFS_DEPENSE_MENUE } from '../../../constants/motifsCaisse.js';
import { formatApiError } from '../../../Utils/formatApiError.js';

const fcfa = (v) => `${new Intl.NumberFormat('fr-FR').format(Number(v) || 0)} FCFA`;
const COLONNES = [
    { title: 'Date', dataIndex: 'date_creation', render: (d) => new Date(d).toLocaleString('fr-FR') },
    { title: 'Motif', dataIndex: 'motif' },
    { title: 'Montant sorti', dataIndex: 'montant', align: 'right', render: (m) => <strong className="text-red-700">{fcfa(m)}</strong> },
];

/** Petites dépenses payées avec l'argent de la caisse ouverte. Le caissier n'y a pas accès. */
export default function DepensesMenues() {
    const [form] = Form.useForm();
    const [depenses, setDepenses] = useState([]);
    const [caisse, setCaisse] = useState(null);
    const [ouvert, setOuvert] = useState(false);
    const [chargement, setChargement] = useState(false);

    const charger = useCallback(async () => {
        setChargement(true);
        try {
            const [liste, etat] = await Promise.all([getDepensesMenues(), getCaisseOuverte()]);
            setDepenses(liste || []);
            setCaisse(etat?.ouverte ? etat.caisse : null);
        } catch (e) {
            message.error(formatApiError(e, 'Les dépenses n’ont pas pu être chargées.'));
        } finally {
            setChargement(false);
        }
    }, []);
    useEffect(() => { charger(); }, [charger]);

    const enregistrer = async (valeurs) => {
        setChargement(true);
        try {
            await createDepenseMenue({ caisse: caisse.id, ...valeurs });
            message.success('Dépense enregistrée et retirée de la caisse.');
            setOuvert(false);
            form.resetFields();
            await charger();
        } catch (e) {
            message.error(formatApiError(e, 'La dépense n’a pas pu être enregistrée.'));
        } finally {
            setChargement(false);
        }
    };

    return (
        <Card style={{ borderRadius: 8 }}>
            <Alert className="mb-4" showIcon type={caisse ? 'info' : 'warning'}
                message={caisse
                    ? `L’argent sort de la caisse ouverte, qui contient ${fcfa(caisse.solde_theorique)}. Prévenez le caissier : sa caisse est mise à jour aussitôt.`
                    : 'Aucune caisse ouverte : une dépense menue ne peut pas être enregistrée.'} />
            <Button type="primary" icon={<PlusOutlined />} className="mb-4" disabled={!caisse} onClick={() => setOuvert(true)}>
                Déclarer une dépense menue
            </Button>
            <Table rowKey="id" columns={COLONNES} dataSource={depenses} loading={chargement}
                locale={{ emptyText: 'Aucune dépense menue.' }} />
            <Modal open={ouvert} onCancel={() => setOuvert(false)} title="Déclarer une dépense menue"
                okText="Enregistrer la dépense" cancelText="Annuler" confirmLoading={chargement} onOk={form.submit}>
                <Form form={form} layout="vertical" onFinish={enregistrer}>
                    <Form.Item name="motif" label="Motif" rules={[{ required: true, whitespace: true, message: 'Indiquez le motif.' }]}>
                        <AutoComplete options={MOTIFS_DEPENSE_MENUE.map((m) => ({ value: m }))} maxLength={300}
                            filterOption={(saisie, o) => o.value.toLowerCase().includes(saisie.toLowerCase())} />
                    </Form.Item>
                    <Form.Item name="montant" label="Montant" rules={[{ required: true, message: 'Indiquez le montant.' }]}>
                        <InputNumber min={1} precision={0} addonAfter="FCFA" className="w-full" />
                    </Form.Item>
                </Form>
            </Modal>
        </Card>
    );
}
