import PropTypes from "prop-types";

const formatAmount = (value) => `${new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 }).format(Number(value) || 0)} FCFA`;
const formatSigned = (value) => (value > 0 ? `+${value}` : String(value));
const signColor = (value) => (value > 0 ? "text-green-600" : value < 0 ? "text-red-600" : "text-gray-600");
const HEADERS = ["Code", "Article", "Stock figé", "Compté", "Écart", "Mouvements", "Correction", "Valeur"];

/** Nombre d'articles et valeur des corrections d'un inventaire (CM-S4-04). */
export function InventoryGapSummary({ summary, total }) {
    const cards = [
        ["Articles comptés", `${summary.counted} / ${total}`, "", "bg-gray-50 text-gray-800"],
        ["Excédents", summary.surplus_count, formatAmount(summary.surplus_value), "bg-green-50 text-green-700"],
        ["Déficits", summary.shortage_count, formatAmount(summary.shortage_value), "bg-red-50 text-red-700"],
        ["Valeur nette", formatAmount(summary.net_value), "", "bg-blue-50 text-blue-700"]
    ];
    return (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            {cards.map(([label, value, detail, color]) => (
                <div key={label} className={`rounded-lg p-3 ${color}`}>
                    <p className="text-xs">{label}</p>
                    <p className="text-xl font-bold">{value}</p>
                    {detail && <p className="text-xs">{detail}</p>}
                </div>
            ))}
        </div>
    );
}

InventoryGapSummary.propTypes = { summary: PropTypes.object.isRequired, total: PropTypes.number.isRequired };

/** Lignes d'un inventaire avec leur écart et la correction à appliquer au stock. */
export function InventoryGapTable({ lines }) {
    return (
        <>
            <p className="text-sm text-gray-500 mb-3">
                Écart : quantité comptée moins stock figé. Correction : quantité ajoutée au stock à l&apos;approbation ; elle tient compte des mouvements faits entre le début de l&apos;inventaire et le comptage.
            </p>
            <div className="overflow-x-auto">
                <table className="w-full">
                    <thead className="bg-gray-100">
                        <tr>
                            {HEADERS.map((header, index) => (
                                <th key={header} className={`p-3 font-semibold text-gray-700 ${index < 2 ? "text-left" : "text-center"}`}>{header}</th>
                            ))}
                        </tr>
                    </thead>
                    <tbody>
                        {lines.map((line) => {
                            const movements = line.stock_at_count === null ? 0 : line.stock_at_count - line.quantite_ancien_stock;
                            return (
                                <tr key={line.id_ligne_archive} className="border-b">
                                    <td className="p-3 font-mono text-sm text-gray-600 whitespace-nowrap">{line.code_materiel}</td>
                                    <td className="p-3 font-medium text-gray-800">{line.nom_materiel}</td>
                                    <td className="p-3 text-center">{line.quantite_ancien_stock}</td>
                                    <td className="p-3 text-center font-semibold">{line.quantite_nouveau_stock ?? "-"}</td>
                                    <td className="p-3 text-center">{line.difference === null ? "-" : formatSigned(line.difference)}</td>
                                    <td className="p-3 text-center">{movements === 0 ? "-" : formatSigned(movements)}</td>
                                    <td className={`p-3 text-center font-bold ${signColor(line.correction)}`}>{line.correction === null ? "-" : formatSigned(line.correction)}</td>
                                    <td className={`p-3 text-center whitespace-nowrap ${signColor(line.correction)}`}>{line.correction_value === null ? "-" : formatAmount(line.correction_value)}</td>
                                </tr>
                            );
                        })}
                        {lines.length === 0 && (
                            <tr><td colSpan={HEADERS.length} className="p-8 text-center text-gray-500">Aucun article à afficher</td></tr>
                        )}
                    </tbody>
                </table>
            </div>
        </>
    );
}

InventoryGapTable.propTypes = { lines: PropTypes.arrayOf(PropTypes.object).isRequired };
