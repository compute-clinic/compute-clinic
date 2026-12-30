import { useState, useEffect } from 'react';
import PropTypes from 'prop-types';
import axiosInstance from '../../Utils/axiosInstance.js';
import { BedDouble, X, Home, MapPin, CheckCircle2 } from 'lucide-react';
import { Loading } from '../../GlobalComponents/Loading.jsx';

import { ROUTES, urlPasserelle } from '../../constants/apiRoutes';
import { getAllServices } from '../../services/servicesApi.js';
import { getServiceId } from '../../constants/personnelPostes.js';
export default function NurseAssignRoomModal({ isOpen, onClose, hospitalization, onAssigned }) {
    NurseAssignRoomModal.propTypes = {
        isOpen: PropTypes.bool.isRequired,
        onClose: PropTypes.func.isRequired,
        hospitalization: PropTypes.object,
        onAssigned: PropTypes.func,
    };

    const [rooms, setRooms] = useState([]);
    const [selectedRoomId, setSelectedRoomId] = useState('');
    const [selectedLit, setSelectedLit] = useState('');
    const [isLoadingRooms, setIsLoadingRooms] = useState(false);
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState('');
    const [showSuccess, setShowSuccess] = useState(false);
    // Vrai quand le service n'a aucune salle libre et qu'on propose celles des autres services.
    const [horsService, setHorsService] = useState(false);

    useEffect(() => {
        if (!isOpen || !hospitalization) return;
        setSelectedRoomId('');
        setSelectedLit('');
        setError('');
        setShowSuccess(false);
        fetchRooms();
    }, [isOpen, hospitalization?.id]);

    const fetchRooms = async () => {
        setIsLoadingRooms(true);
        try {
            // Les salles ne connaissent que le numéro du service (« Service #6 ») : le nom vient du personnel.
            const [response, services] = await Promise.all([
                axiosInstance.get(urlPasserelle('infrastructure', ROUTES.infrastructure.salles)),
                getAllServices().catch(() => null),
            ]);
            const raw = response.data;
            const listeServices = services?.results || services?.data || services || [];
            const nomDe = new Map((Array.isArray(listeServices) ? listeServices : [])
                .map((s) => [String(getServiceId(s)), s.nom_service || s.nom || s.name]));
            const allRooms = (Array.isArray(raw) ? raw : (raw?.results || [])).map((r) => ({
                ...r, service_nom: nomDe.get(String(r.service_id ?? r.service)) || r.service_nom,
            }));
            const serviceNom = (hospitalization?.service || '').trim().toLowerCase();
            const serviceId = hospitalization?.service_id;
            // Lits réels (Sprint 2) : une salle est proposée si elle a au moins un lit libre et n'est pas fermée.
            const litsLibres = (r) => (r.lits || []).filter((l) => l.etat === 'LIBRE');
            const libres = allRooms.filter((r) => !['HORS_SERVICE', 'EN_MAINTENANCE', 'RESERVEE'].includes(r.statut)
                && (Array.isArray(r.lits) ? litsLibres(r).length > 0 : (r.nb_places_disponibles ?? r.capacite ?? 0) > 0));
            // HOS-3 : la salle porte le numéro du service (service_id), l'hospitalisation
            // son nom ; l'ancienne comparaison nom/numéro ne trouvait jamais rien.
            const duService = libres.filter((r) => {
                if (!serviceNom && serviceId == null) return true;
                const idSalle = r.service_id ?? r.service;
                return (serviceId != null && String(idSalle) === String(serviceId))
                    || (serviceNom && (r.service_nom || '').trim().toLowerCase() === serviceNom);
            });
            setHorsService(duService.length === 0 && libres.length > 0);
            setRooms(duService.length > 0 ? duService : libres);
        } catch (err) {
            console.error('Erreur chargement salles:', err);
            setError('Impossible de charger les salles disponibles.');
            setRooms([]);
        } finally {
            setIsLoadingRooms(false);
        }
    };

    const selectedRoom = rooms.find((r) => String(r.id) === String(selectedRoomId));
    // Les lits proposés sont les lits libres de la salle, tels que les infrastructures les connaissent.
    const litOptions = selectedRoom
        ? (Array.isArray(selectedRoom.lits)
            ? selectedRoom.lits.filter((l) => l.etat === 'LIBRE').map((l) => String(l.numero))
            : Array.from({ length: Math.max(1, selectedRoom.nb_places_disponibles ?? selectedRoom.capacite ?? 1) }, (_, i) => String(i + 1)))
        : [];

    const handleSubmit = async (e) => {
        e.preventDefault();
        if (!selectedRoomId) {
            setError('Veuillez choisir une salle.');
            return;
        }
        if (!selectedLit) {
            setError('Veuillez choisir un lit.');
            return;
        }

        setIsSubmitting(true);
        setError('');
        try {
            await axiosInstance.post(ROUTES.medical.hospitalisationsAssignerChambre(hospitalization.id), {
                room_id: selectedRoomId,
                numero_lit: selectedLit,
            });
            setShowSuccess(true);
            setTimeout(async () => {
                setShowSuccess(false);
                if (onAssigned) await onAssigned();
                onClose();
            }, 1200);
        } catch (err) {
            setError(err.response?.data?.error || 'Impossible d\'affecter la salle et le lit.');
        } finally {
            setIsSubmitting(false);
        }
    };

    if (!isOpen || !hospitalization) return null;

    const inputClass = 'w-full px-4 py-2.5 border border-gray-200 rounded-xl focus:ring-2 focus:ring-primary-start outline-none text-sm';

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-gray-900/60 backdrop-blur-sm">
            <div className="bg-white rounded-2xl shadow-2xl w-full max-w-lg overflow-hidden">
                <div className="bg-gradient-to-r from-primary-start to-primary-end p-6 text-white flex justify-between items-center">
                    <div>
                        <h3 className="text-xl font-bold flex items-center gap-2">
                            <BedDouble className="w-6 h-6" />
                            Affecter salle et lit
                        </h3>
                        <p className="text-sm opacity-90 mt-1">
                            {hospitalization.patient?.nom} {hospitalization.patient?.prenom}
                        </p>
                    </div>
                    <button type="button" onClick={onClose} className="p-2 hover:bg-white/20 rounded-full">
                        <X className="w-6 h-6" />
                    </button>
                </div>

                {showSuccess ? (
                    <div className="p-12 flex flex-col items-center justify-center gap-3">
                        <CheckCircle2 className="w-16 h-16 text-green-500" />
                        <p className="font-bold text-gray-800">Affectation enregistrée</p>
                    </div>
                ) : (
                    <form onSubmit={handleSubmit} className="p-6 space-y-5">
                        {error && (
                            <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                                {error}
                            </div>
                        )}

                        {hospitalization.service && (
                            <div className="flex items-center gap-2 text-sm text-gray-600 bg-gray-50 rounded-xl px-4 py-3">
                                <MapPin className="w-4 h-4 text-primary-start" />
                                Service : <span className="font-bold">{hospitalization.service}</span>
                            </div>
                        )}

                        <div>
                            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">
                                <Home className="w-3.5 h-3.5 inline mr-1" />
                                Salle
                            </label>
                            {isLoadingRooms ? (
                                <div className="py-6 flex justify-center"><Loading /></div>
                            ) : (
                                <select
                                    value={selectedRoomId}
                                    onChange={(e) => {
                                        setSelectedRoomId(e.target.value);
                                        setSelectedLit('');
                                    }}
                                    className={inputClass}
                                >
                                    <option value="">— Choisir une salle —</option>
                                    {rooms.map((room) => (
                                        <option key={room.id} value={room.id}>
                                            {room.code || `Salle ${room.numero}`}
                                            {room.nom && room.nom !== `Salle ${room.numero}` ? ` · ${room.nom}` : ''}
                                            {room.service_nom ? ` (${room.service_nom})` : ''}
                                            {' — '}
                                            {Array.isArray(room.lits) ? room.lits.filter((l) => l.etat === 'LIBRE').length : (room.nb_places_disponibles ?? '?')} lit(s) libre(s)
                                        </option>
                                    ))}
                                </select>
                            )}
                            {!isLoadingRooms && rooms.length === 0 && (
                                <p className="text-xs text-amber-700 mt-2">Aucun lit libre dans l&apos;établissement : un lit en nettoyage doit d&apos;abord être déclaré prêt.</p>
                            )}
                            {!isLoadingRooms && horsService && (
                                <p className="text-xs text-amber-700 mt-2">
                                    Le service {hospitalization.service || ''} n&apos;a pas de salle libre : voici les salles libres des autres services.
                                </p>
                            )}
                        </div>

                        {selectedRoomId && (
                            <div>
                                <label className="block text-xs font-bold text-gray-500 uppercase mb-1">
                                    <BedDouble className="w-3.5 h-3.5 inline mr-1" />
                                    Lit
                                </label>
                                <select
                                    value={selectedLit}
                                    onChange={(e) => setSelectedLit(e.target.value)}
                                    className={inputClass}
                                >
                                    <option value="">— Choisir un lit —</option>
                                    {litOptions.map((lit) => (
                                        <option key={lit} value={lit}>Lit {lit} — libre</option>
                                    ))}
                                </select>
                            </div>
                        )}

                        <div className="flex gap-3 pt-2">
                            <button
                                type="button"
                                onClick={onClose}
                                className="flex-1 py-3 border border-gray-200 rounded-xl font-bold text-gray-600 hover:bg-gray-50"
                            >
                                Annuler
                            </button>
                            <button
                                type="submit"
                                disabled={isSubmitting || !selectedRoomId || !selectedLit}
                                className="flex-1 py-3 bg-gradient-to-r from-primary-start to-primary-end text-white font-bold rounded-xl disabled:opacity-50"
                            >
                                {isSubmitting ? 'Enregistrement…' : 'Confirmer l\'affectation'}
                            </button>
                        </div>
                    </form>
                )}
            </div>
        </div>
    );
}
