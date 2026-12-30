import { useState, useEffect } from 'react';
import { Modal, message } from 'antd';
import { useTranslation } from 'react-i18next';
import { BACKEND_STATUTS, POSTE_CATEGORIES, MEDICAL_SPECIALITES, buildPostesOptions } from '../../../constants/personnelPostes.js';
import { POSTES_DIRECTION, categorieDuPoste, serviceImpose } from '../../../constants/regleFormulairePersonnel.js';
import { formatApiError } from '../../../Utils/formatApiError.js';
import { User } from 'lucide-react';
import { changerPostePersonnel, updatePersonnel } from '../../../services/personnelApi';
import { getAllServices } from '../../../services/servicesApi';
import { isValidPhone, phoneErrorMessage } from '../../../Utils/phoneValidation.js';

/**
 * Modal pour modifier un personnel existant.
 */
export function EditPersonnelModal({ isOpen, onClose, onSuccess, personnel }) {
    const { t } = useTranslation();
    const [loading, setLoading] = useState(false);
    const [errors, setErrors] = useState({});
    const [services, setServices] = useState([]);

    const [formData, setFormData] = useState({
        nom: '', prenom: '', date_naissance: '', email: '',
        contact: '', poste: '', statut: '', service: '', adresse: '', specialite: ''
    });
    // Postes qu'un agent ordinaire peut prendre (promotion, correction) ; un compte de direction garde le sien.
    const POSTES_ORDINAIRES = buildPostesOptions(t).filter((p) => !POSTES_DIRECTION.includes(p.value));
    const posteModifiable = personnel && !POSTES_DIRECTION.includes(personnel.poste);

    const POSTES = [
        { value: 'receptioniste', label: t('personnel.positions.receptioniste') },
        { value: 'caissier', label: t('personnel.positions.caissier') },
        { value: 'infirmier', label: t('personnel.positions.infirmier') },
        { value: 'medecin', label: t('personnel.positions.medecin') },
        { value: 'laborantin', label: t('personnel.positions.laborantin') },
        { value: 'pharmacien', label: t('personnel.positions.pharmacien') },
        { value: 'comptable', label: t('personnel.positions.comptable') },
        { value: 'directeur', label: t('personnel.positions.directeur') }
    ];

    // Valeurs exactes du modèle du personnel (IP-S1-03) : « actif » en minuscules
    // n'était pas un statut connu et cassait l'affichage et la session.
    const STATUTS = BACKEND_STATUTS.map((s) => ({ value: s.value, label: t(s.labelKey) }));

    useEffect(() => {
        if (isOpen) fetchServices();
    }, [isOpen]);

    useEffect(() => {
        if (personnel) {
            setFormData({
                nom: personnel.nom || '',
                prenom: personnel.prenom || '',
                date_naissance: personnel.date_naissance || '',
                email: personnel.email || '',
                contact: personnel.contact || '',
                poste: personnel.poste || '',
                statut: personnel.statut || 'Actif',
                service: personnel.service || '',
                adresse: personnel.adresse || '',
                specialite: personnel.specialite || '',
            });
        }
    }, [personnel]);

    const fetchServices = async () => {
        try {
            const response = await getAllServices();
            // Gerer les deux formats de reponse
            const servicesData = response.results || response.data || response || [];
            setServices(servicesData);
        } catch (error) {
            console.error('Error fetching services:', error);
        }
    };

    const handleChange = (e) => {
        const { name, value } = e.target;
        setFormData(prev => ({ ...prev, [name]: value }));
        if (errors[name]) setErrors(prev => ({ ...prev, [name]: null }));
    };

    const validateForm = () => {
        const newErrors = {};
        if (!formData.nom.trim()) newErrors.nom = t('services.required');
        if (!formData.email.trim()) newErrors.email = t('services.required');
        if (formData.contact && !isValidPhone(formData.contact, { required: false })) {
            newErrors.contact = phoneErrorMessage(t('personnel.contact') || t('personnel.phone'));
        }
        setErrors(newErrors);
        return Object.keys(newErrors).length === 0;
    };

    const libelleService = (id) => services.find((x) => String(x.id) === String(id))?.nom_service || 'aucun';
    const libellePoste = (code) => POSTES_ORDINAIRES.find((p) => p.value === code)?.label
        || POSTES.find((p) => p.value === code)?.label || code;

    /** Les changements, en phrases, pour la confirmation (recette du 29/12 : rien ne s'enregistre sans confirmer). */
    const changements = () => {
        const liste = [];
        const comparer = (cle, libelle, avant, apres) => {
            if (String(avant ?? '') !== String(apres ?? '')) liste.push(`${libelle} : « ${avant || '—'} » → « ${apres || '—'} »`);
        };
        comparer('nom', 'Nom', personnel.nom, formData.nom.trim());
        comparer('prenom', 'Prénom', personnel.prenom, formData.prenom.trim());
        comparer('email', 'E-mail', personnel.email, formData.email.trim());
        comparer('contact', 'Téléphone', personnel.contact, formData.contact.trim());
        comparer('date_naissance', 'Date de naissance', personnel.date_naissance, formData.date_naissance);
        comparer('adresse', 'Adresse', personnel.adresse, formData.adresse.trim());
        comparer('statut', 'Statut', personnel.statut, formData.statut);
        if (formData.poste !== personnel.poste) liste.push(`Poste : « ${libellePoste(personnel.poste)} » → « ${libellePoste(formData.poste)} » (le dossier, les contrats et les papiers sont gardés)`);
        const serviceFige = serviceImpose(formData.poste, services);
        const serviceApres = serviceFige ? serviceFige.id : formData.service;
        if (String(personnel.service ?? '') !== String(serviceApres ?? '')) liste.push(`Service : « ${libelleService(personnel.service)} » → « ${libelleService(serviceApres)} »`);
        return liste;
    };

    const enregistrer = async () => {
        setLoading(true);
        try {
            if (formData.poste !== personnel.poste) {
                await changerPostePersonnel(personnel.id, {
                    poste: formData.poste,
                    ...(formData.poste === 'medecin' && formData.specialite ? { specialite: formData.specialite } : {}),
                });
            }
            const dataToSend = {
                nom: formData.nom.trim(),
                prenom: formData.prenom.trim(),
                date_naissance: formData.date_naissance,
                email: formData.email.trim(),
                contact: formData.contact.trim(),
                statut: formData.statut
            };
            // Compte de direction : service Administration imposé (même règle que l'ajout, P2).
            const serviceFige = serviceImpose(formData.poste, services);
            const serviceEnvoye = serviceFige ? serviceFige.id : formData.service;
            dataToSend.service = serviceEnvoye && serviceEnvoye !== '' ? parseInt(serviceEnvoye, 10) : null;
            if (formData.adresse && formData.adresse.trim()) {
                dataToSend.adresse = formData.adresse.trim();
            }
            await updatePersonnel(personnel.id, dataToSend);
            message.success(`Fiche de ${formData.prenom} ${formData.nom} enregistrée.`);
            onSuccess();
            onClose();
        } catch (error) {
            message.error(formatApiError(error, "La modification n'a pas été enregistrée."));
        } finally {
            setLoading(false);
        }
    };

    const handleSubmit = () => {
        if (!validateForm()) return;
        const liste = changements();
        if (liste.length === 0) {
            message.info('Aucune modification à enregistrer.');
            return;
        }
        Modal.confirm({
            title: `Enregistrer les modifications de ${personnel.prenom} ${personnel.nom} ?`,
            width: 560,
            content: <ul className="list-disc pl-5 mt-2 text-sm">{liste.map((l) => <li key={l}>{l}</li>)}</ul>,
            okText: 'Enregistrer',
            cancelText: 'Revenir',
            onOk: enregistrer,
        });
    };

    return (
        <Modal
            title={<div className="flex items-center gap-2"><User className="w-5 h-5 text-primary-end" /><span>{t('personnel.editPersonnel')}</span></div>}
            open={isOpen}
            onCancel={onClose}
            onOk={handleSubmit}
            confirmLoading={loading}
            okText={t('common.save')}
            cancelText={t('common.cancel')}
            width={700}
        >
            <div className="space-y-4 py-4">
                <div className="grid grid-cols-2 gap-4">
                    <div>
                        <label className="block text-sm font-medium text-gray-700 mb-1">{t('personnel.lastName')} *</label>
                        <input type="text" name="nom" value={formData.nom} onChange={handleChange}
                            className={`w-full px-3 py-2 border rounded-lg ${errors.nom ? 'border-red-500' : 'border-gray-300'}`} />
                        {errors.nom && <p className="text-red-500 text-xs mt-1">{errors.nom}</p>}
                    </div>
                    <div>
                        <label className="block text-sm font-medium text-gray-700 mb-1">{t('personnel.firstName')}</label>
                        <input type="text" name="prenom" value={formData.prenom} onChange={handleChange}
                            className="w-full px-3 py-2 border border-gray-300 rounded-lg" />
                    </div>
                    <div>
                        <label className="block text-sm font-medium text-gray-700 mb-1">{t('personnel.birthDate')}</label>
                        <input type="date" name="date_naissance" value={formData.date_naissance} onChange={handleChange}
                            className="w-full px-3 py-2 border border-gray-300 rounded-lg" />
                    </div>
                    <div>
                        <label className="block text-sm font-medium text-gray-700 mb-1">{t('personnel.email')} *</label>
                        <input type="email" name="email" value={formData.email} onChange={handleChange}
                            className={`w-full px-3 py-2 border rounded-lg ${errors.email ? 'border-red-500' : 'border-gray-300'}`} />
                        {errors.email && <p className="text-red-500 text-xs mt-1">{errors.email}</p>}
                    </div>
                    <div>
                        <label className="block text-sm font-medium text-gray-700 mb-1">{t('personnel.phone')}</label>
                        <input type="text" name="contact" value={formData.contact} onChange={handleChange} maxLength={9}
                            className={`w-full px-3 py-2 border rounded-lg ${errors.contact ? 'border-red-500' : 'border-gray-300'}`} />
                        {errors.contact && <p className="text-red-500 text-xs mt-1">{errors.contact}</p>}
                    </div>
                    <div>
                        <label className="block text-sm font-medium text-gray-700 mb-1">{t('personnel.position')}</label>
                        {posteModifiable ? (
                            <select name="poste" value={formData.poste} onChange={handleChange}
                                className="w-full px-3 py-2 border border-gray-300 rounded-lg">
                                {POSTES_ORDINAIRES.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}
                            </select>
                        ) : (
                            <div className="w-full px-3 py-2 border border-gray-200 rounded-lg bg-gray-50 text-gray-700">
                                {libellePoste(formData.poste) || '—'}
                            </div>
                        )}
                        <span className="block text-xs text-gray-500 mt-1">
                            {POSTE_CATEGORIES[categorieDuPoste(formData.poste)]?.label || ''}
                            {posteModifiable && formData.poste !== personnel?.poste ? ' · changement de poste : le dossier est gardé' : ''}
                        </span>
                    </div>
                    {formData.poste === 'medecin' && personnel?.poste !== 'medecin' && (
                        <div>
                            <label className="block text-sm font-medium text-gray-700 mb-1">Spécialité</label>
                            <select name="specialite" value={formData.specialite} onChange={handleChange}
                                className="w-full px-3 py-2 border border-gray-300 rounded-lg">
                                <option value="">Médecine Générale</option>
                                {MEDICAL_SPECIALITES.map((x) => <option key={x} value={x}>{x}</option>)}
                            </select>
                        </div>
                    )}
                    <div>
                        <label className="block text-sm font-medium text-gray-700 mb-1">{t('personnel.status')}</label>
                        <select name="statut" value={formData.statut} onChange={handleChange}
                            className="w-full px-3 py-2 border border-gray-300 rounded-lg">
                            {STATUTS.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
                        </select>
                    </div>
                    <div>
                        <label className="block text-sm font-medium text-gray-700 mb-1">{t('personnel.service')}</label>
                        {serviceImpose(formData.poste, services) ? (
                            <div className="w-full px-3 py-2 border border-gray-200 rounded-lg bg-gray-50 text-gray-700">
                                {serviceImpose(formData.poste, services).nom}
                            </div>
                        ) : (
                            <select name="service" value={formData.service} onChange={handleChange}
                                className="w-full px-3 py-2 border border-gray-300 rounded-lg">
                                <option value="">{t('personnel.selectService')}</option>
                                {services.map(s => <option key={s.id} value={s.id}>{s.nom_service}</option>)}
                            </select>
                        )}
                    </div>
                    <div>
                        <label className="block text-sm font-medium text-gray-700 mb-1">{t('personnel.address')}</label>
                        <input type="text" name="adresse" value={formData.adresse} onChange={handleChange}
                            className="w-full px-3 py-2 border border-gray-300 rounded-lg" />
                    </div>
                </div>
            </div>
        </Modal>
    );
}
