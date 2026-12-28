/**
 * Messages de l'application, à la place des fenêtres du navigateur (ALR-1).
 *
 * - notifier.succes / info / avertir : message bref en haut de l'écran ;
 * - notifier.erreur(texte, err) : si le serveur a répondu, sa raison est montrée (paiement
 *   manquant, stock insuffisant…) à la place du texte général ;
 * - confirmer(...) : question à deux boutons, renvoie une promesse (true = oui).
 */
import { message, Modal } from 'antd';
import { formatApiError } from './formatApiError';

export const notifier = {
    succes: (texte) => message.success(texte),
    info: (texte) => message.info(texte),
    avertir: (texte) => message.warning(texte, 5),
    erreur: (texte, err) => message.error(err?.response ? formatApiError(err, texte) : texte, 6),
};

export const confirmer = ({ titre, contenu, oui = 'Confirmer', non = 'Annuler', danger = false }) =>
    new Promise((resolve) => {
        Modal.confirm({
            title: titre,
            content: contenu,
            okText: oui,
            cancelText: non,
            okButtonProps: { danger },
            onOk: () => resolve(true),
            onCancel: () => resolve(false),
        });
    });
