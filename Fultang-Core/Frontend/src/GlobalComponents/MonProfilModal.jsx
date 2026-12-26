import { useEffect, useState } from 'react';
import PropTypes from 'prop-types';
import { Descriptions, Modal, Skeleton, Tag } from 'antd';
import { getPersonnelById } from '../services/personnelApi';
import { BACKEND_STATUTS } from '../constants/personnelPostes.js';

/**
 * Fiche de l'agent connecté, en lecture seule (bouton « Mon profil » de l'en-tête commun).
 * Les données viennent du personnel ; à défaut, de la session. Pour corriger une information,
 * l'agent s'adresse au responsable RH.
 */
export function MonProfilModal({ isOpen, onClose, userData }) {
    const [fiche, setFiche] = useState(null);
    const [chargement, setChargement] = useState(false);

    useEffect(() => {
        const id = userData?.id || userData?.idpersonnel;
        if (!isOpen || !id) return;
        let annule = false;
        setChargement(true);
        getPersonnelById(id)
            .then((donnees) => { if (!annule) setFiche(donnees); })
            .catch(() => { if (!annule) setFiche(null); })
            .finally(() => { if (!annule) setChargement(false); });
        return () => { annule = true; };
    }, [isOpen, userData?.id, userData?.idpersonnel]);

    const f = fiche || {};
    const statut = BACKEND_STATUTS.find((s) => s.value === f.statut);
    return (
        <Modal open={isOpen} onCancel={onClose} footer={null} title="Mon profil" width={560}>
            {chargement ? <Skeleton active /> : (
                <>
                    <Descriptions column={1} size="small" bordered>
                        <Descriptions.Item label="Nom">{`${f.prenom ?? userData?.prenom ?? ''} ${f.nom ?? userData?.nom ?? ''}`.trim() || '—'}</Descriptions.Item>
                        <Descriptions.Item label="E-mail">{f.email || userData?.email || '—'}</Descriptions.Item>
                        <Descriptions.Item label="Poste">{f.poste_libelle || f.poste || userData?.poste || '—'}</Descriptions.Item>
                        <Descriptions.Item label="Service">{f.service_nom || userData?.service_nom || '—'}</Descriptions.Item>
                        <Descriptions.Item label="Matricule">{f.matricule || '—'}</Descriptions.Item>
                        <Descriptions.Item label="Date d'embauche">{f.date_embauche || '—'}</Descriptions.Item>
                        <Descriptions.Item label="Téléphone">{f.contact || '—'}</Descriptions.Item>
                        <Descriptions.Item label="Statut">{f.statut ? <Tag color={statut?.couleur || 'default'}>{f.statut}</Tag> : '—'}</Descriptions.Item>
                    </Descriptions>
                    <p className="mt-3 text-xs text-gray-500">
                        Une information est fausse ? Adressez-vous au responsable RH. Le mot de passe se change avec le
                        bouton en forme de clé.
                    </p>
                </>
            )}
        </Modal>
    );
}

MonProfilModal.propTypes = {
    isOpen: PropTypes.bool.isRequired,
    onClose: PropTypes.func.isRequired,
    userData: PropTypes.object,
};

export default MonProfilModal;
