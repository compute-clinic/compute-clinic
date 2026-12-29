import PropTypes from 'prop-types';
import { CustomDashboard } from '../../GlobalComponents/CustomDashboard.jsx';
import { infrastructureRhNavLink } from './infrastructureNavLink.js';
import { RhNavBar } from './RhNavBar.jsx';

/** Cadre commun des pages RH : menu, en-tête, titre et phrase d'explication. */
export function RhPageCadre({ titre, explication, icone: Icone, actions, children }) {
    return (
        <CustomDashboard linkList={infrastructureRhNavLink} requiredRole="rh">
            <RhNavBar />
            <div className="p-6 bg-gray-50 min-h-screen">
                <div className="flex flex-wrap items-start justify-between gap-4 mb-6">
                    <div>
                        <h1 className="text-2xl font-bold text-gray-800 flex items-center gap-2">
                            {Icone && <Icone className="w-6 h-6 text-primary-end" />}{titre}
                        </h1>
                        {explication && <p className="text-gray-500 text-sm mt-1 max-w-3xl">{explication}</p>}
                    </div>
                    {actions}
                </div>
                {children}
            </div>
        </CustomDashboard>
    );
}

RhPageCadre.propTypes = {
    titre: PropTypes.string.isRequired,
    explication: PropTypes.node,
    icone: PropTypes.elementType,
    actions: PropTypes.node,
    children: PropTypes.node,
};
