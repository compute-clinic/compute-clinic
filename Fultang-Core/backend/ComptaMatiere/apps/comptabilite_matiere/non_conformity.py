"""Non-conformités et avaries (CM-S3-04, BF-25, RG-CM-004, RG-CM-007 ; écarts LIV-3 et SOR-3).

- Articles non conformes d'une livraison : une sortie « Défectueux » liée à la livraison
  et un rapport d'incident pour la Direction. Ces articles ne sont jamais entrés en
  stock : la sortie garde la trace du rejet sans faire baisser le stock (LigneSortie.save).
- Article du stock déclaré défectueux par une sortie : le stock baisse comme pour toute
  sortie, et un rapport d'incident est créé.

Les fonctions sont appelées dans la transaction de l'opération : tout est enregistré, ou rien.
"""
from django.utils import timezone

from .models import LigneSortie, Rapport, Sortie

# Destinataire « Direction » : le rapport est vu par tout utilisateur qui a le rôle
# directeur, sans interroger le service du personnel (voir RapportViewSet.received).
MANAGEMENT_RECIPIENT = "DIRECTION"
MANAGEMENT_ROLE = "directeur"
AUTOMATIC_SENDER_NAME = "Comptabilité matière (rapport automatique)"


def is_manager(user):
    return MANAGEMENT_ROLE in {str(role).strip().lower() for role in getattr(user, 'roles', None) or []}


def create_incident_report(subject, body, report_type, sender_id, archive=None):
    return Rapport.objects.create(
        objet=subject,
        corps=body,
        type_rapport=report_type,
        id_expediteur=sender_id or None,
        nom_expediteur=AUTOMATIC_SENDER_NAME,
        id_destinataire=MANAGEMENT_RECIPIENT,
        nom_destinataire="Direction",
        archive_associee=archive,
    )


def record_delivery_rejection(delivery, delivery_lines, author_id):
    """Crée la sortie de rejet et le rapport d'une livraison ; None si tout est conforme."""
    rejected_lines = [line for line in delivery_lines if line.quantite_non_conforme > 0]
    if not rejected_lines:
        return None

    now = timezone.now()
    output = Sortie.objects.create(
        numero_sortie=f"REJ-{delivery.pk:06d}",
        date_sortie=now,
        heure_sortie=timezone.localtime(now).time(),
        motif_sortie=Sortie.MotifSortieChoices.DEFECTUEUX,
        idPersonnel=author_id or "",
        service_responsable="Comptabilité matière",
        observations=(
            f"Articles non conformes de la livraison {delivery.bon_livraison_numero} "
            f"({delivery.nom_fournisseur}). Jamais entrés en stock."
        ),
        source_delivery=delivery,
    )
    for line in rejected_lines:
        LigneSortie.objects.create(
            id_sortie=output,
            id_materiel=line.materiel,
            code_materiel=line.code_materiel,
            nom_materiel=line.nom_materiel,
            type_materiel=line.type_materiel,
            quantite=line.quantite_non_conforme,
        )

    items = "\n".join(
        f"- {line.nom_materiel} ({line.code_materiel}) : {line.quantite_non_conforme} non conforme(s), "
        f"{line.quantite_conforme} conforme(s)"
        for line in rejected_lines
    )
    create_incident_report(
        subject=f"Livraison {delivery.bon_livraison_numero} : articles non conformes",
        body=(
            f"La livraison {delivery.bon_livraison_numero} du fournisseur {delivery.nom_fournisseur} "
            f"contient des articles non conformes :\n{items}\n\n"
            f"Ils ne sont pas entrés en stock. Sortie de rejet : {output.numero_sortie}."
        ),
        report_type=Rapport.TypeRapportChoices.LIVRAISON,
        sender_id=author_id,
    )
    return output


def report_defective_output(output):
    """Rapport d'incident d'une sortie « Défectueux » saisie sur le stock."""
    items = "\n".join(
        f"- {line.nom_materiel} ({line.code_materiel}) : {line.quantite}" for line in output.lignes.all()
    )
    body = f"La sortie {output.numero_sortie} retire du stock des articles défectueux :\n{items}"
    if output.observations:
        body += f"\n\nObservations : {output.observations}"
    return create_incident_report(
        subject=f"Sortie {output.numero_sortie} : articles défectueux",
        body=body,
        report_type=Rapport.TypeRapportChoices.STOCK,
        sender_id=output.idPersonnel,
    )
