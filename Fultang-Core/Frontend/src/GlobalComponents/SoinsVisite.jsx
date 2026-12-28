import PropTypes from 'prop-types';
import { Syringe } from 'lucide-react';

/** Soins infirmiers donnés pendant une visite, dans le dossier vu par le médecin. */
export const SoinsVisite = ({ soins }) => {
    if (!soins?.length) return null;
    return (
        <div className="border-t pt-3 mt-3">
            <p className="text-xs font-bold text-gray-400 flex items-center mb-1">
                <Syringe className="w-3 h-3 mr-1" /> Soins infirmiers
            </p>
            <ul className="text-sm text-gray-700 pl-4 list-disc marker:text-amber-500">
                {soins.map((s) => (
                    <li key={s.id}>
                        <span className="font-medium">{s.nom}</span>
                        {s.observation ? ` — ${s.observation}` : ''}
                    </li>
                ))}
            </ul>
        </div>
    );
};

SoinsVisite.propTypes = { soins: PropTypes.array };
