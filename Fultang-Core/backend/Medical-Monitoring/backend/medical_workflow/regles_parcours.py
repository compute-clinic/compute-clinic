"""Règles du parcours qui dépendent des réglages de l'établissement, du service et du médecin.

Document de l'Axe 1, tableau 3 :
- « parametres.regle » : prise des paramètres toujours, jamais, selon le médecin, ou selon
  le type de consultation (systématique pour le généraliste, absente pour le spécialiste) ;
- « planning.jours_medecin » : jours où un médecin consulte ;
- « planning.rdv_obligatoire » : le médecin ne reçoit que sur rendez-vous.

Les valeurs viennent de la copie prise à l'ouverture de la visite : l'établissement, puis
le service, puis le médecin (section 5.1, trois niveaux). En urgence, rien ne bloque :
les paramètres sont pris à l'arrivée et le médecin de garde reçoit sans rendez-vous.
"""
from django.utils import timezone

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def resoudre(valeurs, surcharges, service_id=None, praticien_id=None):
    """Valeurs applicables : établissement < service < praticien."""
    resultat = dict(valeurs or {})
    for portee, cible in (("service", service_id), ("praticien", praticien_id)):
        if cible not in (None, ""):
            resultat.update((((surcharges or {}).get(portee) or {}).get(str(cible)) or {}).get("valeurs") or {})
    return resultat


def est_specialiste(fiche):
    """Un médecin est spécialiste s'il a une spécialité (fiche du service du personnel)."""
    if not fiche:
        return False
    return bool((fiche.get("specialite") or "").strip()) or fiche.get("poste") == "medecin_specialiste"


def parametres_requis(valeurs, fiche_medecin=None, urgence=False):
    """La prise des paramètres par l'infirmier est-elle requise pour cette visite ?"""
    if urgence:
        return True
    regle = valeurs.get("parametres.regle", "toujours")
    if regle == "jamais":
        return False
    if regle == "par_type_consultation":
        return not est_specialiste(fiche_medecin)
    # « toujours » ; « selon le médecin » sans valeur propre au médecin : toujours.
    return True


def nom_medecin(fiche):
    if not fiche:
        return "Le médecin"
    return f"Le Dr {' '.join(x for x in (fiche.get('nom'), fiche.get('prenom')) if x)}".strip()


def jour_refuse(valeurs, quand, fiche_medecin=None):
    """Message si le médecin ne consulte pas ce jour-là, sinon None."""
    jours = valeurs.get("planning.jours_medecin")
    if not isinstance(jours, list) or not jours:
        return None
    jour = JOURS[timezone.localtime(quand).weekday()] if timezone.is_aware(quand) else JOURS[quand.weekday()]
    if jour in jours:
        return None
    return (f"{nom_medecin(fiche_medecin)} ne consulte pas le {jour}. "
            f"Jours de consultation : {', '.join(j for j in JOURS if j in jours)}.")


def rendez_vous_manquant(valeurs, patient_id, medecin_id, fiche_medecin=None):
    """Message si le médecin ne reçoit que sur rendez-vous et que le patient n'en a pas aujourd'hui."""
    if not valeurs.get("planning.rdv_obligatoire") or not medecin_id:
        return None
    from patient_informations.choices import StatutRDV
    from patient_informations.models import RendezVous
    aujourd_hui = timezone.localdate()
    existe = RendezVous.objects.filter(
        patient_id=patient_id, personnel_id=medecin_id, date_heure__date=aujourd_hui,
        statut__in=[StatutRDV.PROGRAMME, StatutRDV.TERMINE],
    ).exists()
    if existe:
        return None
    return (f"{nom_medecin(fiche_medecin)} reçoit uniquement sur rendez-vous, et ce patient n'a pas de "
            "rendez-vous avec lui aujourd'hui : prenez-lui un rendez-vous.")
