"""Client HTTP vers Medical Monitoring (BFF caissier)."""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import date, datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)

from apps.integration import routes
from apps.integration.routes import ROUTES_MEDICAL

# Grille indicative (FCFA) — à terme : service Infrastructure / tarification
TARIFS_ACTES = {
    'IRM': 150_000,
    'SCANNER': 120_000,
    'RADIO': 25_000,
    'ECHOGRAPHIE': 35_000,
    'NFS': 8_000,
    'GLYCEMIE': 3_000,
    'CONSULTATION': 15_000,
    'HOSPITALISATION': 50_000,
}


# Tarifs en mémoire PAR ÉTABLISSEMENT, avec expiration. Avant : une seule variable
# remplie au premier appel, puis servie à tous les établissements sans jamais
# être relue (les tarifs d'un hôpital s'appliquaient à un autre).
_TARIF_CACHE: dict[str, tuple[float, dict[str, int]]] = {}
DUREE_CACHE_TARIFS = float(os.getenv('CAISSE_TARIFS_CACHE_SECONDES', '120'))


def _tenant_courant() -> str:
    from config.tenant_routing.context import get_current_tenant_context
    ctx = get_current_tenant_context()
    return (ctx.tenant_id or '') if ctx else ''


def _load_tarif_cache() -> dict[str, int]:
    """Tarifs PrestationDeService de l'établissement courant + repli TARIFS_ACTES."""
    import time
    cle = _tenant_courant()
    trouve = _TARIF_CACHE.get(cle)
    if trouve and trouve[0] > time.monotonic():
        return trouve[1]
    cache = dict(TARIFS_ACTES)
    try:
        from apps.comptabilite.models import PrestationDeService
        for p in PrestationDeService.objects.filter(actif=True):
            key = (p.libelle or p.code or '').upper()
            if key:
                cache[key] = int(p.tarif)
            # Prix d'un type (« HOSPITALISATION ») : un tarif à 0 (non renseigné, comme
            # « Hospitalisation (6+ jours) ») n'écrase pas le prix du type, sinon le séjour
            # passait « sans frais » et le patient sortait sans le payer.
            if int(p.tarif) > 0:
                cache[p.type_prestation.upper()] = int(p.tarif)
    except Exception as exc:
        logger.warning('[MedicalClient] tarifs DB ignorés: %s', exc)
    _TARIF_CACHE[cle] = (time.monotonic() + DUREE_CACHE_TARIFS, cache)
    return cache


def _tarif_for_exam(nom: str) -> int:
    nom_upper = (nom or '').upper()
    cache = _load_tarif_cache()
    for key, montant in cache.items():
        if len(key) > 2 and key in nom_upper:
            return montant
    return cache.get('CONSULTATION', TARIFS_ACTES['CONSULTATION'])


def _tarif_consultation() -> int:
    return _load_tarif_cache().get('CONSULTATION', TARIFS_ACTES['CONSULTATION'])


def _tarif_hospitalisation() -> int:
    return _load_tarif_cache().get('HOSPITALISATION', TARIFS_ACTES['HOSPITALISATION'])


def _tarif_soin(nom: str, type_soin: str) -> int:
    """Prix d'un acte infirmier : prestation de l'établissement au nom du soin ou de son type,
    sinon une prestation « SOIN » ou de type Soins. Aucun prix n'est inventé : sans prestation, 0 (à définir)."""
    cache = _load_tarif_cache()
    for cle in ((nom or '').upper(), (type_soin or '').upper()):
        if cle and cle in cache:
            return cache[cle]
    # « SOINS » : toute prestation de type Soins (clé posée par _load_tarif_cache).
    return cache.get('SOIN', cache.get('SOINS', 0))


def _jours_hospitalisation(hosp: dict) -> int:
    """Jours facturés : de l'admission (validation du lit) à la sortie, ou à aujourd'hui."""
    from datetime import datetime, timezone as tz
    import math

    def lire(valeur):
        try:
            return datetime.fromisoformat(str(valeur).replace('Z', '+00:00')) if valeur else None
        except ValueError:
            return None
    debut = lire(hosp.get('date_validation_infirmier')) or lire(hosp.get('date_demande'))
    fin = lire(hosp.get('date_validation_financiere')) or lire(hosp.get('date_validation_medicale')) or datetime.now(tz.utc)
    if debut is None:
        return 1
    return max(1, math.ceil((fin - debut).total_seconds() / 86400))


def _salles_infrastructure(token: str | None) -> dict[str, dict]:
    """Salles de l'établissement (id -> {numero, nom, type_nom}), pour la catégorie de chambre."""
    headers = {'Accept': 'application/json'}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    tenant = _tenant_courant()
    if tenant:
        headers['X-Tenant-ID'] = tenant
    url = routes.INFRASTRUCTURE_PASSERELLE.rstrip('/') + routes.ROUTES_INFRASTRUCTURE['salles'] + '?page_size=1000'
    try:
        with urlopen(Request(url, headers=headers), timeout=routes.DELAI) as resp:
            salles = _as_list(json.loads(resp.read().decode('utf-8')))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        logger.warning('[MedicalClient] salles indisponibles: %s', exc)
        return {}
    return {str(s.get('id')): s for s in salles if s.get('id') is not None}


def prix_hospitalisation(hosp: dict, visite: dict | None, salles: dict[str, dict]) -> tuple[int, str]:
    """(montant, précision du libellé) d'une hospitalisation.

    Réglage « hospitalisation.prix_journee » (copié dans la visite) : un prix par jour selon la
    catégorie de la chambre. Grille vide, ou catégorie absente de la grille : le forfait actuel.
    """
    from .reglages import de_la_visite
    grille = de_la_visite(visite, 'hospitalisation.prix_journee', []) or []
    salle = salles.get(str(hosp.get('room_id') or ''))
    if grille and salle:
        categorie = _normaliser_nom(salle.get('type_nom') or '')
        for ligne in grille:
            if _normaliser_nom(ligne.get('categorie', '')) == categorie and categorie:
                jours = _jours_hospitalisation(hosp)
                prix = int(ligne.get('prix') or 0)
                return prix * jours, f"{salle.get('type_nom')}, {jours} jour(s) × {prix:,} FCFA".replace(',', ' ')
    return _tarif_hospitalisation(), ''


def _parse_date_part(value) -> str | None:
    if not value:
        return None
    s = str(value)
    return s[:10] if len(s) >= 10 else None


def _days_since(date_str: str | None, ref: date) -> int | None:
    if not date_str:
        return None
    try:
        d = date.fromisoformat(date_str[:10])
        return (ref - d).days
    except ValueError:
        return None


def _extract_bearer_token(auth_header: str | None) -> str | None:
    if not auth_header:
        return None
    match = re.match(r'^Bearer\s+(.+)$', auth_header.strip(), re.IGNORECASE)
    return match.group(1) if match else None


def _get(path: str, token: str | None = None, timeout: float | None = None) -> dict | list | None:
    """GET Medical API — essaie le service interne puis la Gateway (JWT requis).

    Transmet X-Tenant-ID (Tenant Context courant — voir
    config/tenant_routing/context.py) sur les DEUX chemins : la Gateway
    ET le repli direct SERVICE_MEDICAL_URL (qui contourne la Gateway).
    Sans ce header, un appel direct qui aboutirait accidentellement
    perdrait silencieusement le tenant courant côté Medical-Monitoring.
    Absent si aucun Tenant Context réel n'est établi (pool non assigné,
    ou hors cycle de requête) — jamais envoyé comme la chaîne "None".
    """
    headers = {'Accept': 'application/json'}
    if token:
        headers['Authorization'] = f'Bearer {token}'

    from config.tenant_routing.context import get_current_tenant_context
    tenant_context = get_current_tenant_context()
    if tenant_context is not None and tenant_context.tenant_id:
        headers['X-Tenant-ID'] = tenant_context.tenant_id

    # Gateway en premier : le JWT auth/personnel est accepté ; l'appel direct Medical renvoie souvent 401.
    bases = routes.bases_medical()
    seen = set()
    for base in bases:
        if base in seen:
            continue
        seen.add(base)
        url = f'{base}{path}'
        try:
            req = Request(url, headers=headers)
            with urlopen(req, timeout=timeout or routes.DELAI) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            logger.warning('[MedicalClient] GET %s failed: %s', url, exc)
    return None


PAGES_MAX = int(os.getenv('CAISSE_PAGES_MAX', '200'))


def _get_tout(path: str, token: str | None = None):
    """Liste complète d'une route du suivi médical, page après page.

    Avant : seule la première page (10 patients) était lue ; la caisse ne
    voyait donc pas le 11e patient. Renvoie None si la première page échoue.
    """
    sep = '&' if '?' in path else '?'
    premiere = _get(f'{path}{sep}page_size=50', token=token)
    if not isinstance(premiere, dict) or 'results' not in premiere:
        return premiere
    tout = list(premiere.get('results') or [])
    suivante, page = premiere.get('next'), 1
    while suivante and page < PAGES_MAX:
        page += 1
        donnees = _get(f'{path}{sep}page_size=50&page={page}', token=token)
        if not isinstance(donnees, dict):
            logger.warning('[MedicalClient] lecture de %s arrêtée à la page %s', path, page)
            break
        tout.extend(donnees.get('results') or [])
        suivante = donnees.get('next')
    return tout


def _as_list(data) -> list:
    if data is None:
        return []
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get('results', [])
    return []


def _patient_age(birth) -> int | None:
    if not birth:
        return None
    try:
        if isinstance(birth, str):
            y = int(birth.split('-')[0])
        else:
            y = birth.year if hasattr(birth, 'year') else None
        return date.today().year - y if y else None
    except (ValueError, IndexError, TypeError):
        return None


def _montant_deja_paye(patient_id: str) -> int:
    """Somme des quittances validées en compta pour ce patient."""
    return _patient_quittance_stats(patient_id)['total_encaisse']


def _patient_quittance_stats(patient_id: str) -> dict:
    """Statistiques quittances pour un patient (historique caisse)."""
    from decimal import Decimal
    from django.db.models import Count, Sum
    from apps.caisse.models import Quittance

    pid = str(patient_id)
    agg_all = Quittance.objects.filter(patient_id=pid, est_annulee=False).aggregate(
        nb=Count('id'),
        total=Sum('montant'),
    )
    agg_validees = Quittance.objects.filter(
        patient_id=pid,
        est_validee=True,
        est_annulee=False,
    ).aggregate(nb=Count('id'), total=Sum('montant'))
    total_valide = agg_validees['total'] or Decimal('0')
    return {
        'nb_quittances': agg_all['nb'] or 0,
        'nb_quittances_validees': agg_validees['nb'] or 0,
        'total_encaisse': int(total_valide),
        'total_toutes_quittances': float(agg_all['total'] or 0),
    }


def _paiements_patient(patient_id: str) -> tuple[set, int]:
    """(actes réglés par une quittance validée, crédit des anciennes quittances sans liste d'actes)."""
    from apps.caisse.models import Quittance

    regles: set = set()
    credit_ancien = 0
    # Les règlements d'une facture sont suivis par la facture elle-même (_actes_factures).
    for q in Quittance.objects.filter(patient_id=str(patient_id), est_validee=True, est_annulee=False, facture=None):
        if q.prestations:
            regles.update(str(x) for x in q.prestations)
        else:
            credit_ancien += int(q.montant or 0)
    return regles, credit_ancien


def paye_depuis(patient_id: str, acte: str, quand: str) -> bool:
    """Un reçu valable, encaissé après cette date, nomme-t-il cet acte ?

    Ni reçu annulé, ni facture annulée par avoir. Le dernier reçu d'une facture soldée
    porte la liste de ses actes (facturation._signaler_actes_payes).
    """
    from django.db.models import F
    from django.db.models.functions import Coalesce
    from apps.caisse.models import Quittance

    return (Quittance.objects
            .annotate(encaisse_le=Coalesce('date_validation', 'date_creation'))
            .filter(patient_id=str(patient_id), est_validee=True, est_annulee=False,
                    prestations__contains=[acte], encaisse_le__gt=quand)
            .exclude(facture__total_avoirs__gte=F('facture__montant_total'))
            .exists())


def consultations_a_renouveler(patient_id: str, actes, auth_header: str | None) -> dict[str, str]:
    """Parmi ces actes, les consultations dont le paiement a expiré : {acte: date d'expiration}.

    Le suivi médical le dit, pas l'écran : elles seules peuvent être facturées une nouvelle
    fois. Il n'est interrogé que si une consultation a déjà une facture ou un reçu.
    """
    visites = {str(a) for a in actes if str(a).startswith('visite-')}
    if not visites:
        return {}
    factures, _ = _actes_factures(patient_id)
    regles, _ = _paiements_patient(patient_id)
    if not visites & (set(factures) | regles):
        return {}
    snapshot = _fetch_medical_snapshot(_extract_bearer_token(auth_header))
    if not snapshot:
        return {}
    return {p['id']: p['expire_le'] for p in _collect_patient_prestations(patient_id, snapshot)
            if p['id'] in visites and p.get('expire_le')}


def factures_en_cours(patient_id: str) -> list[dict]:
    """Factures du patient qui ont encore un reste dû (pas encore payées, ou part du patient après l'assurance)."""
    from apps.caisse.models import FacturePatient
    return [{
        'id': f.id, 'numero': f.numero, 'date': f.date_facture.isoformat(), 'motif': f.motif,
        'payeur': f.payeur, 'montant_total': float(f.montant_total), 'total_regle': float(f.total_regle),
        'total_avoirs': float(f.total_avoirs), 'reste_du': float(f.reste_du),
        'statut': f.statut, 'statut_libelle': f.get_statut_display(),
    } for f in FacturePatient.objects.filter(patient_id=str(patient_id), solde__gt=0).order_by('date_creation')]


def _actes_factures(patient_id: str) -> tuple[dict, set]:
    """(acte → sa facture, actes dont le paiement a été annulé).

    Une facture annulée par avoir libère ses actes : ils peuvent être facturés à nouveau.
    Un acte dont le reçu est annulé redevient dû, même si le suivi médical l'avait noté payé.
    Une consultation au paiement expiré peut avoir plusieurs factures : la plus récente fait foi.
    """
    from apps.caisse.models import FacturePatient, Quittance
    factures, annules = {}, set()
    for f in FacturePatient.objects.filter(patient_id=str(patient_id)).order_by('date_creation', 'id'):
        if f.est_annulee:
            annules.update(f.prestations)
            for acte in f.prestations:
                factures.pop(acte, None)
        else:
            factures.update({acte: f for acte in f.prestations})
    for q in Quittance.objects.filter(patient_id=str(patient_id), est_annulee=True, facture=None):
        annules.update(str(x) for x in q.prestations or [])
    return factures, annules


def _etat_paiements(patient_id: str, prestations: list[dict]) -> tuple[list[dict], list[dict], int]:
    """Classe chaque acte : payé, à payer, sans frais ou indisponible.

    Un acte n'est payé que si une quittance validée le nomme, ou si le suivi médical
    l'a déjà enregistré comme payé. Avant, la caisse comparait les totaux : une
    visite payée passait à 0 FCFA mais son argent restait compté, et « payait »
    l'analyse jamais encaissée (CLO-4). Les anciennes quittances, sans liste d'actes,
    gardent l'ancien calcul pour ce qu'elles n'ont pas déjà couvert.
    Reprise de notre correction du 28/11. Retourne (actes classés, actes à payer, reste).
    """
    regles, credit = _paiements_patient(patient_id)
    factures, annules = _actes_factures(patient_id)
    classes, attente = [], []
    for p in sorted(prestations, key=lambda x: x.get('date_tri') or ''):
        item = {k: v for k, v in p.items() if k not in ('date_tri', 'paye_hors_quittance', 'expire_le')}
        montant = int(p.get('montant', 0) or 0)
        facture = factures.get(str(p.get('id')))
        if p.get('indisponible'):
            item['statut_encaissement'] = 'indisponible'
        elif montant <= 0:
            item['statut_encaissement'] = 'sans_frais'
        elif facture and (facture.solde > 0 or not p.get('expire_le')):
            item['statut_encaissement'] = 'paye' if facture.solde <= 0 else 'facture'
            item['facture_numero'] = facture.numero
        elif p.get('expire_le'):
            # Paiement expiré avant la consultation : seul un reçu encaissé depuis le renouvelle.
            if paye_depuis(patient_id, p['id'], p['expire_le']):
                item['statut_encaissement'] = 'paye'
            else:
                if not facture and str(p.get('id')) not in regles:
                    credit = max(0, credit - montant)  # l'ancienne quittance a payé la fois d'avant
                attente.append(item)
        elif str(p.get('id')) in regles:
            item['statut_encaissement'] = 'paye'
        elif p.get('paye_hors_quittance') and str(p.get('id')) not in annules:
            item['statut_encaissement'] = 'paye'
            credit = max(0, credit - montant)  # payé par une ancienne quittance
        else:
            attente.append(item)
        item.setdefault('quittance_numero', None)
        classes.append(item)
    a_payer = []
    for item in attente:
        montant = int(item.get('montant', 0) or 0)
        if credit >= montant:
            credit -= montant
            item['statut_encaissement'] = 'paye'
        else:
            item['statut_encaissement'] = 'impaye'
            a_payer.append(item)
    # Le reste dû par le patient comprend ce qu'il doit encore sur ses factures en cours.
    reste = sum(int(i.get('montant', 0) or 0) for i in a_payer)
    reste += sum(int(f['reste_du']) for f in factures_en_cours(patient_id))
    return classes, a_payer, reste


def _filter_prestations_fifo(prestations: list[dict], montant_paye: int) -> tuple[list[dict], int, int]:
    """
    Applique les paiements déjà encaissés sur les prestations (FIFO par date).
    Retourne (prestations_non_payées, montant_restant, montant_alloué_aux_prestations_affichées).
    """
    if not prestations:
        return [], 0, 0

    sorted_p = sorted(prestations, key=lambda p: p.get('date_tri') or '')
    credit = montant_paye
    unpaid: list[dict] = []

    for p in sorted_p:
        montant = int(p.get('montant', 0) or 0)
        if credit >= montant:
            credit -= montant
        else:
            unpaid.append(p)

    montant_du_unpaid = sum(int(p.get('montant', 0) or 0) for p in unpaid)
    montant_restant = max(0, montant_du_unpaid - credit)
    montant_alloue = montant_paye - credit

    # Nettoyer les champs internes avant envoi au frontend
    cleaned = []
    for p in unpaid:
        item = {k: v for k, v in p.items() if k != 'date_tri'}
        cleaned.append(item)

    return cleaned, montant_restant, montant_alloue


def _build_patient_entry(
    patient: dict,
    prestations: list[dict],
    montant_paye: int = 0,
    montant_restant: int | None = None,
) -> dict:
    pid = str(patient.get('id', ''))
    montant_du = sum(p.get('montant', 0) for p in prestations)
    if montant_restant is None:
        montant_restant = max(0, montant_du - montant_paye)
    return {
        'id': pid,
        'matricule': patient.get('matricule', ''),
        'nom': patient.get('nom', ''),
        'prenom': patient.get('prenom', ''),
        'date_naissance': patient.get('date_naissance'),
        'age': _patient_age(patient.get('date_naissance')),
        'contact': patient.get('numero_securite_sociale') or patient.get('contact', ''),
        'adresse': '',
        'id_session': None,
        'service_courant': prestations[0].get('service', 'laboratoire') if prestations else 'caisse',
        'personnel_responsable': 'caissier',
        'debut': None,
        'prestations_a_payer': prestations,
        'montant_du': montant_du,
        'montant_paye': montant_paye,
        'montant_restant': montant_restant,
        'montant_total_suggere': montant_restant,
        'peut_facturer': montant_restant > 0,
        'motif_caisse': ' ; '.join(
            f"{p['libelle']} ({p['montant']} FCFA)" for p in prestations
        ),
        **_patient_quittance_stats(pid),
    }


def _append_prestation(bucket: dict[str, list[dict]], pid: str, prestation: dict) -> None:
    """Évite les doublons (même id de prestation)."""
    items = bucket.setdefault(pid, [])
    pid_prest = prestation.get('id')
    if pid_prest and any(p.get('id') == pid_prest for p in items):
        return
    items.append(prestation)


def _catalogue_pharmacie(token: str | None) -> list[dict]:
    """Médicaments de la pharmacie (comptabilité matière) : nom, prix de vente, stock."""
    headers = {'Accept': 'application/json'}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    tenant = _tenant_courant()
    if tenant:
        headers['X-Tenant-ID'] = tenant
    url = routes.COMPTA_MATIERE_PASSERELLE.rstrip('/') + routes.ROUTES_COMPTA_MATIERE['materiels'] + '?page_size=1000'
    try:
        with urlopen(Request(url, headers=headers), timeout=routes.DELAI) as resp:
            return _as_list(json.loads(resp.read().decode('utf-8')))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        logger.warning('[MedicalClient] catalogue pharmacie indisponible: %s', exc)
        return []


def _normaliser_nom(nom: str) -> str:
    import unicodedata
    t = unicodedata.normalize('NFKD', str(nom or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()


def trouver_medicament(nom: str, catalogue: list[dict]) -> dict | None:
    """Article de la pharmacie qui correspond au nom prescrit (« Paracétamol 500mg »)."""
    cible = _normaliser_nom(nom)
    if not cible:
        return None
    meilleur = None
    for m in catalogue:
        n = _normaliser_nom(m.get('nom_Materiel') or m.get('nom') or '')
        if not n:
            continue
        if n == cible:
            return m
        if (cible in n or n in cible) and (meilleur is None or len(n) > len(_normaliser_nom(meilleur.get('nom_Materiel', '')))):
            meilleur = m
    return meilleur


def _quantite(valeur) -> int:
    m = re.search(r'\d+', str(valeur or ''))
    return max(1, int(m.group())) if m else 1


def _fetch_medical_snapshot(token: str | None) -> dict | None:
    """Charge les listes Medical (lecture seule)."""
    if not token:
        return None
    patients_raw = _get_tout(ROUTES_MEDICAL['patients'], token=token)
    consultations_raw = _get_tout(ROUTES_MEDICAL['consultations'], token=token)
    examens_raw = _get_tout(ROUTES_MEDICAL['examens'], token=token)
    visites_raw = _get_tout(ROUTES_MEDICAL['visites'], token=token)
    hospitalisations_raw = _get_tout(ROUTES_MEDICAL['hospitalisations'], token=token)
    prescriptions_raw = _get_tout(ROUTES_MEDICAL['prescriptions'], token=token)
    if not any([patients_raw, consultations_raw, examens_raw, visites_raw]):
        return None

    consultations = _as_list(consultations_raw)
    visites = _as_list(visites_raw)
    return {
        'patients_by_id': {
            str(p['id']): p for p in _as_list(patients_raw) if p.get('id')
        },
        'consultations': consultations,
        'examens': _as_list(examens_raw),
        'visites': visites,
        'hospitalisations': _as_list(hospitalisations_raw),
        'prescriptions': _as_list(prescriptions_raw),
        'medicaments': _catalogue_pharmacie(token),
        'salles': _salles_infrastructure(token) if hospitalisations_raw else {},
        'consultation_to_patient': {
            str(c['id']): str(c['patient'])
            for c in consultations if c.get('id') and c.get('patient')
        },
        'consultation_meta': {
            str(c['id']): {
                'visite_id': str(c.get('visite') or ''),
                'date_tri': c.get('date_heure') or '',
            }
            for c in consultations if c.get('id')
        },
        'visites_a_facturer': {
            str(v['id'])
            for v in visites
            if v.get('id') and v.get('statut') in ('EN_COURS', 'TERMINE')
        },
        'visite_dates': {
            str(v['id']): v.get('date_heure') or ''
            for v in visites if v.get('id')
        },
    }


def _collect_patient_prestations(patient_id: str, snapshot: dict) -> list[dict]:
    """Tous les actes facturables d'un patient."""
    pid = str(patient_id)
    prestations: list[dict] = []
    bucket: dict[str, list[dict]] = {pid: prestations}

    consultation_to_patient = snapshot['consultation_to_patient']
    consultation_meta = snapshot['consultation_meta']
    visite_dates = snapshot['visite_dates']

    for exam in snapshot['examens']:
        if exam.get('statut') not in ('EN_ATTENTE', 'PRELEVE', 'REALISE', 'VALIDE'):
            continue
        cid = str(exam.get('consultation', ''))
        if consultation_to_patient.get(cid) != pid:
            continue
        nom_exam = exam.get('nom', 'Examen')
        meta = consultation_meta.get(cid, {})
        date_tri = meta.get('date_tri') or ''
        _append_prestation(bucket, pid, {
            'id': f"examen-{exam.get('id', '')}",
            'type': 'examen',
            'libelle': nom_exam,
            'motif': exam.get('motif', ''),
            'montant': _tarif_for_exam(nom_exam),
            'paye_hors_quittance': bool(exam.get('paiement_valide')),
            'statut_medical': exam.get('statut'),
            'service': 'laboratoire',
            'type_recette': 'laboratoire',
            'categorie': 'examen',
            'visite_id': meta.get('visite_id', ''),
            'consultation_id': cid,
            'date_tri': date_tri,
            'date_heure': date_tri,
        })

    # Frais consultation : facturés au niveau visite (RG-CF-001), pas via Consultation — évite
    # le double encaissement et le blocage médecin (consultation créée seulement après paiement).

    for hosp in snapshot['hospitalisations']:
        if str(hosp.get('patient', '')) != pid:
            continue
        # Le séjour est dû dès le lit confirmé, et jusqu'à la sortie comprise (« en cours de sortie » :
        # c'est justement le moment où le patient paie).
        if hosp.get('statut') not in ('EN_COURS', 'EN_SORTIE', 'TERMINE'):
            continue
        visite_id = str(hosp.get('visite') or '')
        date_tri = visite_dates.get(visite_id, '')
        visite_hosp = next((v for v in snapshot['visites'] if str(v.get('id')) == visite_id), None)
        montant_hosp, precision = prix_hospitalisation(hosp, visite_hosp, snapshot.get('salles') or {})
        libelle = f"Hospitalisation — {hosp.get('service') or 'service'}"
        if precision:
            libelle += f" ({precision})"
        elif hosp.get('duree_prevue'):
            libelle += f" ({hosp.get('duree_prevue')})"
        _append_prestation(bucket, pid, {
            'id': f"hospitalisation-{hosp.get('id', '')}",
            'type': 'hospitalisation',
            'libelle': libelle,
            'motif': hosp.get('motif', ''),
            'montant': montant_hosp,
            'paye_hors_quittance': bool(hosp.get('paiement_valide')),
            'statut_medical': hosp.get('statut'),
            'service': hosp.get('service') or 'hospitalisation',
            'type_recette': 'hospitalisation',
            'categorie': 'hospitalisation',
            'visite_id': visite_id,
            'date_tri': date_tri,
            'date_heure': date_tri,
        })

    for med in snapshot.get('prescriptions', []):
        cid = str(med.get('consultation', ''))
        if consultation_to_patient.get(cid) != pid or med.get('statut') == 'ANOMALIE':
            continue
        if med.get('fourni_par_famille') and not med.get('paiement_valide'):
            continue  # apporté par la famille : rien n'est sorti du stock, rien n'est dû
        meta = consultation_meta.get(cid, {})
        date_tri = meta.get('date_tri') or ''
        article = trouver_medicament(med.get('nom'), snapshot.get('medicaments', []))
        qte = _quantite(med.get('quantite'))
        prix = int(float(article.get('prix_vente_unitaire') or 0)) if article else 0
        stock = int(article.get('quantite_stock') or 0) if article else 0
        indisponible = ((not article or stock < qte) and not med.get('paiement_valide')
                        and med.get('statut') != 'DELIVREE')
        libelle = f"{med.get('nom', 'Médicament')} × {qte}"
        if indisponible:
            libelle += ' — indisponible à la pharmacie' if not article else f' — stock insuffisant ({stock})'
        _append_prestation(bucket, pid, {
            'id': f"medicament-{med.get('id', '')}",
            'type': 'medicament',
            'libelle': libelle,
            'motif': med.get('posologie', ''),
            'montant': prix * qte,
            'indisponible': indisponible,
            'paye_hors_quittance': bool(med.get('paiement_valide')),
            'statut_medical': med.get('statut'),
            'service': 'pharmacie',
            'type_recette': 'pharmacie',
            'categorie': 'medicament',
            'visite_id': meta.get('visite_id', ''),
            'consultation_id': cid,
            'date_tri': date_tri,
            'date_heure': date_tri,
        })

    visites_consultees = {m.get('visite_id') for m in snapshot['consultation_meta'].values()}
    for visite in snapshot['visites']:
        if str(visite.get('patient', '')) != pid:
            continue
        if visite.get('statut') not in ('EN_COURS', 'TERMINE'):
            continue
        # Paiement expiré : la consultation est à repayer, sauf si le médecin a déjà reçu le patient.
        expire = (visite.get('etape_parcours') == 'PAIEMENT_EXPIRE'
                  and str(visite.get('id', '')) not in visites_consultees)
        date_tri = visite.get('date_heure') or ''
        urgence = bool(visite.get('mode_urgence'))
        # Chaque visite doit sa consultation, urgence comprise (les soins passent
        # d'abord, le paiement est différé). Seul « passer sans caisse » hors urgence
        # est sans frais. Payée ou non : ce sont les quittances qui le disent, plus
        # un montant mis à 0 (CLO-4).
        sans_frais = visite.get('paiement_requis', True) is False and not urgence
        # Réglage « urgences.entretien_facture » (document de l'Axe 1, copié dans la visite) :
        # l'entretien d'un patient admis aux urgences compte, ou non, comme une consultation.
        entretien_offert = urgence and (visite.get('reglages') or {}).get('urgences.entretien_facture') is False
        montant_visite = 0 if (sans_frais or entretien_offert) else _tarif_consultation()
        motif = visite.get('motif_visite', '') or 'passage'
        if entretien_offert:
            libelle = f"Urgence — entretien non facturé — {motif}"
        elif sans_frais:
            libelle = f"Visite sans frais — {motif}"
        elif urgence:
            libelle = 'Consultation médicale (urgence, à régulariser)'
        elif expire:
            libelle = 'Consultation médicale (paiement expiré, à renouveler)'
        else:
            libelle = 'Consultation médicale'
        _append_prestation(bucket, pid, {
            'id': f"visite-{visite.get('id', '')}",
            'type': 'visite',
            'libelle': libelle,
            'motif': motif,
            'montant': montant_visite,
            'paye_hors_quittance': bool(visite.get('paiement_valide')),
            'expire_le': visite.get('paiement_expire_le') if expire else None,
            'statut_medical': visite.get('statut'),
            'service': 'consultation',
            'type_recette': 'consultation',
            'categorie': 'visite',
            'visite_id': str(visite.get('id', '')),
            'date_tri': date_tri,
            'date_heure': date_tri,
        })
        visite_id = str(visite.get('id', ''))
        # Carnet (« dossier malade ») vendu à l'inscription : réglage « patient.carnet ».
        carnet = int(visite.get('carnet_montant') or 0)
        if carnet > 0:
            _append_prestation(bucket, pid, {
                'id': f"carnet-{visite_id}", 'type': 'carnet', 'libelle': 'Carnet (dossier malade)',
                'motif': 'Inscription', 'montant': carnet, 'paye_hors_quittance': bool(visite.get('carnet_paye')),
                'statut_medical': visite.get('statut'), 'service': 'accueil', 'type_recette': 'autre',
                'categorie': 'carnet', 'visite_id': visite_id, 'date_tri': date_tri, 'date_heure': date_tri,
            })
        # Actes infirmiers payés à l'unité : réglage « soins.actes_factures » (copié dans la visite).
        for soin in visite.get('soins_factures') or []:
            montant_soin = _tarif_soin(soin.get('nom'), soin.get('type_soin'))
            libelle_soin = f"Soin — {soin.get('nom') or soin.get('type_soin') or 'acte infirmier'}"
            if not montant_soin:
                libelle_soin += " (tarif à définir dans les prestations)"
            _append_prestation(bucket, pid, {
                'id': f"soin-{soin.get('id', '')}", 'type': 'soin', 'libelle': libelle_soin,
                'motif': soin.get('type_soin') or '', 'montant': montant_soin,
                'paye_hors_quittance': bool(soin.get('paiement_valide')), 'statut_medical': visite.get('statut'),
                'service': 'soins', 'type_recette': 'autre', 'categorie': 'soin', 'visite_id': visite_id,
                'date_tri': date_tri, 'date_heure': date_tri,
            })

    return sorted(prestations, key=lambda p: p.get('date_tri') or '')


def _classify_prestations_payment(
    prestations: list[dict],
    montant_paye: int,
) -> tuple[list[dict], list[dict]]:
    """Marque chaque acte payé/impayé via FIFO. Retourne (tous_classés, impayés)."""
    credit = montant_paye
    classified: list[dict] = []
    unpaid: list[dict] = []
    for p in sorted(prestations, key=lambda x: x.get('date_tri') or ''):
        montant = int(p.get('montant', 0) or 0)
        item = {k: v for k, v in p.items() if k != 'date_tri'}
        if montant <= 0:
            item['statut_encaissement'] = 'paye'
            item['quittance_numero'] = None
            classified.append(item)
            continue
        if credit >= montant:
            credit -= montant
            item['statut_encaissement'] = 'paye'
            item['quittance_numero'] = None
        else:
            item['statut_encaissement'] = 'impaye'
            item['quittance_numero'] = None
            unpaid.append(item)
        classified.append(item)
    return classified, unpaid


def _get_encaissements_valides(patient_id: str) -> list[dict]:
    from apps.caisse.models import Quittance

    result = []
    for q in Quittance.objects.filter(
        patient_id=str(patient_id),
        est_validee=True,
        est_annulee=False,
    ).select_related(
        'cheque', 'paiement_mobile', 'paiement_carte', 'virement',
    ).order_by('-date_creation')[:50]:
        detail = _quittance_payment_label(q)
        result.append({
            'id': q.id,
            'numero': q.reference,
            'date': q.date_creation.date().isoformat() if q.date_creation else None,
            'montant': float(q.montant),
            'motif': q.motif,
            'mode_paiement': q.mode_paiement,
            'mode_paiement_detail': detail,
            'est_validee': q.est_validee,
            'est_assure': q.est_assure,
            'montant_assurance': float(q.montant_assurance or 0),
            'montant_patient': float(q.montant_patient or 0),
        })
    return result


def _quittance_payment_label(q) -> str:
    mode = q.mode_paiement
    if mode == 'cheque' and hasattr(q, 'cheque') and q.cheque:
        return f"Chèque {q.cheque.numero} — {q.cheque.banque}"
    if mode == 'mobile_money' and hasattr(q, 'paiement_mobile') and q.paiement_mobile:
        pm = q.paiement_mobile
        return f"{pm.get_operateur_display() if hasattr(pm, 'get_operateur_display') else pm.operateur} — {pm.reference_transaction}"
    if mode == 'carte' and hasattr(q, 'paiement_carte') and q.paiement_carte:
        pc = q.paiement_carte
        return f"Carte ****{pc.quatre_derniers_chiffres}"
    if mode == 'virement' and hasattr(q, 'virement') and q.virement:
        v = q.virement
        return f"Virement {v.banque_emettrice} — {v.reference}"
    if mode == 'assurance' and q.facture_id:
        return f"Assurance {q.taux_couverture or 100:g}% — part de l'assureur"
    if mode == 'assurance':
        return f"Assurance {q.taux_couverture or 0}% — patient {q.montant_patient or q.montant} FCFA"
    if mode == 'especes':
        return 'Espèces'
    return mode or ''


def build_patient_billing_profile(
    patient_id: str,
    auth_header: str | None = None,
    date_ref: date | None = None,
    snapshot: dict | None = None,
) -> dict:
    """Profil facturation : actes, impayés, encaissements.

    `snapshot` : instantané déjà chargé. La liste des impayés le passe pour chaque
    patient ; avant, elle rechargeait tout le suivi médical patient par patient (CAI-2).
    """
    ref = date_ref or date.today()
    ref_str = ref.isoformat()
    pid = str(patient_id)
    token = _extract_bearer_token(auth_header)

    patient = None
    medical_available = False
    if snapshot is None:
        snapshot = _fetch_medical_snapshot(token) if token else None
    if snapshot:
        medical_available = True
        patient = snapshot['patients_by_id'].get(pid)

    if not patient:
        from apps.messaging.patient_cache import PatientCache
        try:
            cached = PatientCache.objects.get(patient_id=pid)
            patient = {
                'id': pid,
                'nom': cached.nom,
                'prenom': cached.prenom,
                'matricule': cached.matricule,
            }
        except PatientCache.DoesNotExist:
            patient = {'id': pid, 'nom': '', 'prenom': '', 'matricule': ''}

    montant_paye = _montant_deja_paye(pid)
    all_prestations = _collect_patient_prestations(pid, snapshot) if snapshot else []
    classified, unpaid_clean, montant_restant = _etat_paiements(pid, all_prestations)

    actes_aujourdhui = []
    actes_impayes_historique = []
    for acte in classified:
        acte_date = _parse_date_part(acte.get('date_heure'))
        row = {**acte}
        if acte_date == ref_str:
            actes_aujourdhui.append(row)
        if acte.get('statut_encaissement') == 'impaye' and acte_date and acte_date < ref_str:
            row = {**row, 'jours_depuis': _days_since(acte_date, ref)}
            actes_impayes_historique.append(row)

    encaissements = _get_encaissements_valides(pid)
    nb_impayes_anciens = len(actes_impayes_historique)

    return {
        'patient': {
            'id': pid,
            'nom': patient.get('nom', ''),
            'prenom': patient.get('prenom', ''),
            'matricule': patient.get('matricule', ''),
            'age': _patient_age(patient.get('date_naissance')),
        },
        'date_reference': ref_str,
        'medical_available': medical_available,
        'actes_aujourdhui': actes_aujourdhui,
        'actes_impayes_historique': actes_impayes_historique,
        'encaissements_deja_effectues': encaissements,
        'prestations_a_payer': unpaid_clean,
        'factures_en_cours': factures_en_cours(pid),
        'montant_restant_total': montant_restant,
        'montant_deja_encaisse': montant_paye,
        'nb_impayes_anciens': nb_impayes_anciens,
        'alerte_impayes_anciens': nb_impayes_anciens > 0,
        **_patient_quittance_stats(pid),
    }


def fetch_fiche_encaissement(
    patient_id: str,
    auth_header: str | None = None,
    date_ref: date | None = None,
) -> dict:
    return build_patient_billing_profile(patient_id, auth_header, date_ref)


def fetch_patients_en_attente(auth_header: str | None = None) -> list[dict]:
    """
    Panneau assistant : patients avec prestations impayées (Medical + FIFO compta).
    """
    token = _extract_bearer_token(auth_header)
    if not token:
        logger.warning('[MedicalClient] patients-en-attente sans token JWT')
        return []

    snapshot = _fetch_medical_snapshot(token)
    if not snapshot:
        return _fallback_patients(auth_header)

    pending_by_patient: dict[str, list[dict]] = {}
    for pid in snapshot['patients_by_id']:
        prestations = _collect_patient_prestations(pid, snapshot)
        if prestations:
            pending_by_patient[pid] = prestations

    if not pending_by_patient:
        return []

    result = []
    for pid, all_prestations in pending_by_patient.items():
        patient = snapshot['patients_by_id'].get(pid)
        if not patient:
            continue
        montant_paye = _montant_deja_paye(pid)
        _, unpaid_prestations, montant_restant = _etat_paiements(pid, all_prestations)
        if montant_restant <= 0:
            continue
        profile = build_patient_billing_profile(pid, auth_header, snapshot=snapshot)
        entry = _build_patient_entry(
            patient,
            unpaid_prestations,
            montant_paye=montant_paye,
            montant_restant=montant_restant,
        )
        entry['nb_impayes_anciens'] = profile.get('nb_impayes_anciens', 0)
        entry['alerte_impayes_anciens'] = profile.get('alerte_impayes_anciens', False)
        entry['montant_restant_total'] = montant_restant
        # Réglage « accueil.ticket_file » : numéro de ticket de la visite ouverte, donné par l'accueil.
        entry['ticket_numero'] = _ticket_du_jour(pid, snapshot)
        result.append(entry)
        from apps.messaging.patient_cache import upsert_patient
        upsert_patient({
            'patient_id': pid,
            'nom': patient.get('nom', ''),
            'prenom': patient.get('prenom', ''),
            'matricule': patient.get('matricule', ''),
        })

    # Avec des tickets, la caisse sert dans l'ordre des numéros ; les autres patients ensuite.
    result.sort(key=lambda e: (e.get('ticket_numero') is None, e.get('ticket_numero') or 0))
    return result


def patients_avec_reste_du(deja_listes: set[str]) -> list[dict]:
    """Patients absents de la liste d'attente qui doivent encore de l'argent (ex. leur part après l'assurance)."""
    from django.db.models import Max, Sum
    from apps.caisse.models import FacturePatient
    from apps.messaging.patient_cache import PatientCache

    dus = list(FacturePatient.objects.filter(solde__gt=0).exclude(patient_id__in=deja_listes)
               .order_by().values('patient_id').annotate(reste=Sum('solde'), nom=Max('patient_nom'))
               .order_by('nom'))
    connus = {p.patient_id: p for p in PatientCache.objects.filter(patient_id__in=[d['patient_id'] for d in dus])}
    resultat = []
    for du in dus:
        connu = connus.get(du['patient_id'])
        resultat.append({
            'id': du['patient_id'], 'nom': connu.nom if connu else du['nom'],
            'prenom': connu.prenom if connu else '', 'matricule': connu.matricule if connu else '',
            'age': None, 'ticket_numero': None, 'prestations_a_payer': [],
            'montant_restant_total': int(du['reste']),
        })
    return resultat


def _ticket_du_jour(patient_id: str, snapshot: dict) -> int | None:
    """Numéro de ticket de la visite en cours du patient, s'il en a un (réglage « accueil.ticket_file »)."""
    for visite in snapshot.get('visites') or []:
        if str(visite.get('patient', '')) == str(patient_id) and visite.get('statut') == 'EN_COURS' \
                and visite.get('ticket_numero'):
            return int(visite['ticket_numero'])
    return None


def search_patients(query: str, auth_header: str | None = None) -> list[dict]:
    """
    Recherche un patient (cache local + Medical) pour consulter l'historique des quittances.
    """
    from django.db.models import Q
    from apps.messaging.patient_cache import PatientCache, upsert_patient

    q = (query or '').strip()
    if len(q) < 2:
        return []

    merged: dict[str, dict] = {}

    # Medical est la source de vérité. On n'utilise le cache local qu'en repli,
    # lorsque Medical est injoignable — sinon d'anciens patients supprimés/renommés
    # (fantômes du cache) réapparaîtraient côté caisse alors qu'ils n'existent plus.
    token = _extract_bearer_token(auth_header)
    medical_results = None
    if token:
        raw = _get_tout(f"{ROUTES_MEDICAL['patients']}?search={quote(q)}", token=token)
        if raw is not None:  # None = Medical injoignable
            medical_results = _as_list(raw)

    if medical_results is not None:
        for p in medical_results:
            pid = str(p.get('id', ''))
            if not pid:
                continue
            merged[pid] = {
                'id': pid,
                'nom': p.get('nom', ''),
                'prenom': p.get('prenom', ''),
                'matricule': p.get('matricule', ''),
                'date_naissance': p.get('date_naissance'),
                'age': _patient_age(p.get('date_naissance')),
            }
            upsert_patient({
                'patient_id': pid,
                'nom': p.get('nom', ''),
                'prenom': p.get('prenom', ''),
                'matricule': p.get('matricule', ''),
            })
    else:
        # Repli : cache local uniquement (Medical indisponible).
        for p in PatientCache.objects.filter(
            Q(nom__icontains=q)
            | Q(prenom__icontains=q)
            | Q(matricule__icontains=q)
        )[:25]:
            merged[p.patient_id] = {
                'id': p.patient_id,
                'nom': p.nom,
                'prenom': p.prenom,
                'matricule': p.matricule,
            }

    result = []
    for pid, patient in merged.items():
        stats = _patient_quittance_stats(pid)
        summary = {'montant_restant_total': 0, 'nb_impayes_anciens': 0, 'alerte_impayes_anciens': False}
        if token:
            try:
                prof = build_patient_billing_profile(pid, auth_header)
                summary = {
                    'montant_restant_total': prof.get('montant_restant_total', 0),
                    'nb_impayes_anciens': prof.get('nb_impayes_anciens', 0),
                    'alerte_impayes_anciens': prof.get('alerte_impayes_anciens', False),
                }
            except Exception as exc:
                logger.warning('[MedicalClient] profil billing search %s: %s', pid, exc)
        result.append({**patient, **stats, **summary})

    result.sort(key=lambda x: (-(x.get('nb_quittances') or 0), x.get('nom', '')))
    return result


PATIENTS_PAR_PAGE = 20


def lister_patients(recherche: str = '', page: int = 1, auth_header: str | None = None) -> dict:
    """Tous les patients, page par page, pour la caisse ; `recherche` : nom, matricule ou téléphone.

    Suivi médical injoignable : les patients déjà connus de la comptabilité (`complet` = False).
    """
    from django.db.models import Count, Q, Sum
    from apps.caisse.models import FacturePatient
    from apps.messaging.patient_cache import PatientCache

    recherche = (recherche or '').strip()
    donnees = _get(f"{ROUTES_MEDICAL['patients']}?page={page}&page_size={PATIENTS_PAR_PAGE}&search={quote(recherche)}",
                   token=_extract_bearer_token(auth_header))
    complet = isinstance(donnees, dict) and 'results' in donnees
    if complet:
        total = donnees.get('count', 0)
        patients = [{
            'id': str(p['id']), 'nom': p.get('nom') or '', 'prenom': p.get('prenom') or '',
            'matricule': p.get('matricule') or '', 'date_naissance': p.get('date_naissance'),
            'age': _patient_age(p.get('date_naissance')),
        } for p in donnees['results']]
    else:
        qs = PatientCache.objects.order_by('nom', 'prenom')
        if recherche:
            qs = qs.filter(Q(nom__icontains=recherche) | Q(prenom__icontains=recherche)
                           | Q(matricule__icontains=recherche))
        total, debut = qs.count(), (page - 1) * PATIENTS_PAR_PAGE
        patients = [{'id': p.patient_id, 'nom': p.nom, 'prenom': p.prenom, 'matricule': p.matricule,
                     'date_naissance': None, 'age': None} for p in qs[debut:debut + PATIENTS_PAR_PAGE]]

    dus = {f['patient_id']: f for f in FacturePatient.objects.filter(
        patient_id__in=[p['id'] for p in patients], solde__gt=0,
    ).order_by().values('patient_id').annotate(nb=Count('id'), reste=Sum('solde'))}
    for p in patients:
        du = dus.get(p['id'], {})
        p['nb_factures_dues'], p['reste_du_factures'] = du.get('nb', 0), int(du.get('reste') or 0)
    return {'count': total, 'page': page, 'page_size': PATIENTS_PAR_PAGE, 'complet': complet, 'data': patients}


def _fallback_patients(auth_header: str | None = None) -> list[dict]:
    """Cache local uniquement si Medical est inaccessible — patients avec impayés réels."""
    from apps.messaging.patient_cache import PatientCache

    result = []
    for p in PatientCache.objects.all()[:100]:
        pid = str(p.patient_id)
        try:
            profile = build_patient_billing_profile(pid, auth_header)
        except Exception:
            logger.debug('[MedicalClient] fallback skip patient %s', pid, exc_info=True)
            continue
        montant_restant = float(
            profile.get('montant_restant_total')
            or profile.get('montant_restant')
            or 0
        )
        if montant_restant <= 0:
            continue
        prestations = (
            profile.get('prestations_a_payer')
            or profile.get('prestations_impayees')
            or []
        )
        patient_stub = {
            'id': pid,
            'matricule': p.matricule,
            'nom': p.nom,
            'prenom': p.prenom,
        }
        entry = _build_patient_entry(
            patient_stub,
            prestations,
            montant_paye=int(profile.get('montant_paye_total') or 0),
            montant_restant=int(montant_restant),
        )
        entry['nb_impayes_anciens'] = profile.get('nb_impayes_anciens', 0)
        entry['alerte_impayes_anciens'] = profile.get('alerte_impayes_anciens', False)
        entry['montant_restant_total'] = montant_restant
        result.append(entry)
    return result


def redirect_patient_service(patient_id: str, new_service: str) -> dict:
    """Redirection d'un patient vers un autre service : pas encore disponible.

    Avant, cette fonction répondait « succès » sans rien faire. Elle dit
    maintenant la vérité, en attendant la route correspondante du suivi médical.
    """
    logger.info('[MedicalClient] redirection demandée (non disponible) patient=%s service=%s',
                patient_id, new_service)
    return {
        'success': False,
        'message': "La redirection d'un patient vers un autre service n'est pas encore disponible.",
        'data': {'patient_id': patient_id, 'new_service': new_service},
    }
