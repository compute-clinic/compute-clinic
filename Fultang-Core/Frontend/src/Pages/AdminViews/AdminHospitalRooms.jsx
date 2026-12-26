import { EtablissementLayout } from './EtablissementLayout.jsx';
import { ArborescenceInfrastructures } from './Infrastructures/ArborescenceInfrastructures.jsx';

/** /admin/room-list : vue d'ensemble des infrastructures (SAL-2), pour l'administrateur et le directeur. */
export const AdminHospitalRooms = () => (
    <EtablissementLayout requiredFunctionalService="GESTION_INFRASTRUCTURES">
        <div className="p-6 bg-gray-50 min-h-screen">
            <h1 className="text-2xl font-bold text-gray-800 mb-1">Infrastructures — vue d&apos;ensemble</h1>
            <p className="text-gray-500 mb-6">Bâtiments, étages et salles, avec l&apos;occupation des places.</p>
            <ArborescenceInfrastructures />
        </div>
    </EtablissementLayout>
);

export default AdminHospitalRooms;
