"""
Seed Fultang — services hospitaliers et personnel (réception → directeur).
Mots de passe :
  - Personnel (défaut système) : Fultang@123
  - admin@fultang.local : adminpass
  - jean.dupont@fultang.local : password123

Non destructif (IP-S1-05) : un compte ou un service qui existe déjà n'est pas
modifié (mot de passe, nom, statut, service gardés) ; seuls un établissement ou
un service manquants sont complétés. Le chargement au démarrage du conteneur
n'a lieu que si SEED_DEMO=1 (voir entrypoint.sh).

Pour remettre les comptes de démonstration dans leur état d'origine, mots de
passe compris : python seed_data.py --reinitialiser
"""
import os
import sys
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'service_personnel.settings')
django.setup()

from datetime import date
from django.contrib.auth.hashers import make_password
from django.db import transaction
from api.models import (
    Service, Medecin, MedecinGeneraliste, Infirmiere, Receptionniste,
    ComptableFinancier, ComptableMatiere, Caissier, Laborantin, Pharmacien, Directeur, Admin,
    ResponsableRH, DocumentPersonnel, TypeDocumentPersonnel,
)

PWD_DEFAULT = make_password('Fultang@123')
PWD_ADMIN = make_password('adminpass')
PWD_JEAN = make_password('password123')

SERVICES = [
    ('Chirurgie', 'CHIR-001'),
    ('Radiologie', 'RAD-002'),
    ('Pharmacie', 'PHAR-003'),
    ('Neurologie', 'NEUR-004'),
    ('Laboratoire', 'LAB-005'),
    ('Maternité', 'MAT-006'),
    ('Pédiatrie', 'PED-007'),
    ('Urgences', 'URG-008'),
    ('Consultation générale', 'CONS-009'),
    ('Administration', 'ADM-010'),
]

PERSONNEL = [
  # email, matricule, nom, prenom, role, extra, service_key, password
  ('claire.b@fultang.local', 'REC001', 'Biyogo', 'Claire', 'receptionniste',
   {'langues_parlees': ['FRANCAIS', 'ANGLAIS']}, 'Consultation générale', PWD_DEFAULT),
  ('nelly@recept.com', 'REC002', 'Nkomo', 'Nelly', 'receptionniste',
   {'langues_parlees': ['FRANCAIS']}, 'Urgences', PWD_DEFAULT),
  ('paul.talla@fultang.local', 'CAI001', 'Talla', 'Paul', 'caissier',
   {}, 'Administration', PWD_DEFAULT),
  ('i.njoya@fultang.local', 'CF002', 'Njoya', 'Isabelle', 'comptable_financier',
   {'niveau_accreditation': 'CADRE_COMPTABLE'}, 'Administration', PWD_DEFAULT),
  ('a.matiere@fultang.local', 'CM001', 'Manga', 'Alice', 'comptable_matiere',
   {}, 'Administration', PWD_DEFAULT),
  ('marie.ateba@fultang.local', 'INF001', 'Ateba', 'Marie', 'infirmiere',
   {'grade': 'IDE'}, 'Maternité', PWD_DEFAULT),
  ('fatou.ndongo@fultang.local', 'INF002', 'Ndongo', 'Fatou', 'infirmiere',
   {'grade': 'IDE'}, 'Chirurgie', PWD_DEFAULT),
  ('grace.owona@fultang.local', 'INF003', 'Owona', 'Grace', 'infirmiere',
   {'grade': 'IDE'}, 'Consultation générale', PWD_DEFAULT),
  ('aimee.fouda@fultang.local', 'INF004', 'Fouda', 'Aimée', 'infirmiere',
   {'grade': 'IDE'}, 'Neurologie', PWD_DEFAULT),
  ('ines.menga@fultang.local', 'INF005', 'Menga', 'Inès', 'infirmiere',
   {'grade': 'IDE'}, 'Urgences', PWD_DEFAULT),
  ('rh@fultang.local', 'RH001', 'Mvondo', 'Sandrine', 'rh',
   {}, 'Administration', PWD_DEFAULT),
  ('luc.kamga@fultang.local', 'LAB001', 'Kamga', 'Luc', 'laborantin',
   {'specialite_labo': 'HEMATOLOGIE'}, 'Laboratoire', PWD_DEFAULT),
  ('sylvie.ekani@fultang.local', 'PHA001', 'Ekani', 'Sylvie', 'pharmacien',
   {'numero_licence': 'PH-CM-2020-4412'}, 'Pharmacie', PWD_DEFAULT),
  ('pharmacien@fultang.local', 'PHA002', 'Dupont', 'Pierre', 'pharmacien',
   {'numero_licence': 'PH-CM-2026-9999'}, 'Pharmacie', PWD_DEFAULT),
  ('jean.dupont@fultang.local', 'MD001', 'Dupont', 'Jean', 'medecin',
   {'specialite': 'Chirurgie cardiaque', 'numero_ordre': 'ORD-54321'}, 'Chirurgie', PWD_JEAN),
  ('alain.kengne@fultang.local', 'MG001', 'Kengne', 'Alain', 'medecin_generaliste',
   {'numero_ordre': 'ORD-88210', 'zone_couverte': 'Yaoundé Centre'}, 'Consultation générale', PWD_DEFAULT),
  ('sophie.mballa@fultang.local', 'MD002', 'Mballa', 'Sophie', 'medecin',
   {'specialite': 'Neurologie', 'numero_ordre': 'ORD-77102'}, 'Neurologie', PWD_DEFAULT),
  ('dg@fultang.local', 'DIR001', 'Fultang', 'Directeur', 'directeur',
   {}, 'Administration', PWD_DEFAULT),
  ('admin@fultang.local', 'ADM001', 'Global', 'Admin', 'admin',
   {}, 'Administration', PWD_ADMIN),
]

COMMON = {
    'date_naissance': date(1985, 6, 15),
    'adresse': 'Polyclinique Fultang, Yaoundé',
    'contact': '690000000',
    'date_embauche': date(2020, 1, 1),
}

# Petit PDF valide pour le dossier RH de démonstration.
_MINI_PDF = (
    b"%PDF-1.1\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R>>endobj\n"
    b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n"
    b"0000000058 00000 n \n0000000115 00000 n \n"
    b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n190\n%%EOF\n"
)


def seed_papiers():
    """Attache CNI, contrat et CV de démonstration aux comptes de démonstration.

    Un agent créé à l'écran ne reçoit jamais de faux papiers (IP-S1-05)."""
    emails_demo = [row[0] for row in PERSONNEL]
    from django.core.files.base import ContentFile
    roles = (
        Medecin, MedecinGeneraliste, Infirmiere, Receptionniste,
        ComptableFinancier, ComptableMatiere, Laborantin, Pharmacien,
        Directeur, Admin, ResponsableRH,
    )
    pieces = (
        (TypeDocumentPersonnel.CNI, 'CNI'),
        (TypeDocumentPersonnel.CONTRAT, 'Contrat de travail'),
        (TypeDocumentPersonnel.CV, 'Curriculum vitae'),
    )
    n = 0
    for model_cls in roles:
        for agent in model_cls.objects.filter(email__in=emails_demo):
            for type_doc, libelle in pieces:
                exists = DocumentPersonnel.objects.filter(
                    personnel_id=agent.id_personnel,
                    type_document=type_doc,
                ).exists()
                if exists:
                    continue
                doc = DocumentPersonnel(
                    personnel_id=agent.id_personnel,
                    tenant_id=agent.tenant_id,
                    type_document=type_doc,
                    libelle=f"{libelle} — {agent.nom} {agent.prenom}",
                )
                doc.fichier.save(
                    f"{type_doc.lower()}_{agent.matricule}.pdf",
                    ContentFile(_MINI_PDF),
                    save=True,
                )
                n += 1
    print(f"Papiers RH : {n} pièce(s) ajoutée(s).")


# Champs qu'un chargement non destructif complète s'ils sont vides ; tout le
# reste d'un compte existant (mot de passe, nom, statut...) est laissé tel quel.
CHAMPS_A_COMPLETER = ('tenant_id', 'service')


def get_service_map(reinitialiser=False):
    """Crée les services manquants ; un service renommé à l'écran garde son nom,
    sauf avec reinitialiser=True."""
    mapping = {}
    for nom, code in SERVICES:
        svc, _ = Service.objects.get_or_create(
            code_analytique=code,
            defaults={'nom_service': nom},
        )
        if reinitialiser and svc.nom_service != nom:
            svc.nom_service = nom
            svc.save(update_fields=['nom_service'])
        mapping[nom] = svc
    return mapping


def upsert_person(model_cls, email, matricule, defaults, reinitialiser=False):
    """Crée le compte s'il manque. Un compte existant n'est réécrit qu'avec
    reinitialiser=True ; sinon on complète seulement CHAMPS_A_COMPLETER."""
    # Tout agent appartient à un établissement : les comptes de démonstration
    # sont ceux de l'hôpital principal (identifiant fixe, voir settings).
    from django.conf import settings
    defaults = dict(defaults, tenant_id=settings.HOPITAL_PRINCIPAL_TENANT_ID)
    obj = model_cls.objects.filter(email=email).first()
    if not obj:
        obj = model_cls.objects.filter(matricule=matricule).first()

    if obj and reinitialiser:
        for k, v in defaults.items():
            setattr(obj, k, v)
        obj.email = email
        obj.matricule = matricule
        obj.save()
        return obj, False
    if obj:
        manquants = [k for k in CHAMPS_A_COMPLETER if getattr(obj, k) is None and defaults.get(k) is not None]
        for k in manquants:
            setattr(obj, k, defaults[k])
        if manquants:
            obj.save(update_fields=manquants)
        return obj, False
    else:
        clean_defaults = {k: v for k, v in defaults.items() if k not in ('email', 'matricule')}
        obj = model_cls.objects.create(email=email, matricule=matricule, **clean_defaults)
        return obj, True


def ensure_person_role(email, target_model, matricule, defaults, reinitialiser=False):
    """Range le compte dans la table de son poste, en gardant son identifiant.

    Un compte rangé dans une autre table (ancien chargement) y est retiré. Son
    identifiant est repris : quittances, caisses, primes et papiers le désignent
    par cet identifiant et restent donc rattachés à la même personne.
    """
    ROLE_MODELS = (
        ComptableFinancier, ComptableMatiere, Caissier, Receptionniste, Infirmiere,
        Laborantin, Pharmacien, Medecin, MedecinGeneraliste, Directeur, Admin,
        ResponsableRH,
    )
    with transaction.atomic():  # l'ancienne fiche ne disparaît que si la nouvelle est créée
        identifiant = None
        for model_cls in ROLE_MODELS:
            if model_cls is target_model:
                continue
            old = model_cls.objects.filter(email=email).first()
            if old is None:
                continue
            identifiant = identifiant or old.id_personnel
            if not reinitialiser:
                # Le compte change de table, pas de propriétaire : il garde
                # son mot de passe et son statut.
                defaults = dict(defaults, mot_de_passe=old.mot_de_passe, statut=old.statut)
            old.delete()
            print(f"  ! changement de poste : {email} → {target_model.__name__}")
        if identifiant and not target_model.objects.filter(email=email).exists():
            defaults = dict(defaults, id_personnel=identifiant)
        return upsert_person(target_model, email, matricule, defaults, reinitialiser)


def seed_personnel(services, reinitialiser=False):
    created = 0
    for row in PERSONNEL:
        email, matricule, nom, prenom, role, extra, svc_name, pwd = row
        svc = services.get(svc_name)
        base = {
            **COMMON,
            'nom': nom,
            'prenom': prenom,
            'email': email,
            'matricule': matricule,
            'mot_de_passe': pwd,
            'service': svc,
        }
        if role == 'receptionniste':
            _, is_new = upsert_person(Receptionniste, email, matricule, {**base, **extra}, reinitialiser)
        elif role == 'comptable_financier':
            _, is_new = ensure_person_role(email, ComptableFinancier, matricule, {**base, **extra}, reinitialiser)
        elif role == 'comptable_matiere':
            _, is_new = ensure_person_role(email, ComptableMatiere, matricule, {**base, **extra}, reinitialiser)
        elif role == 'caissier':
            _, is_new = ensure_person_role(email, Caissier, matricule, {**base, **extra}, reinitialiser)
        elif role == 'infirmiere':
            _, is_new = upsert_person(Infirmiere, email, matricule, {**base, **extra}, reinitialiser)
        elif role == 'laborantin':
            _, is_new = upsert_person(Laborantin, email, matricule, {**base, **extra}, reinitialiser)
        elif role == 'pharmacien':
            _, is_new = upsert_person(Pharmacien, email, matricule, {**base, **extra}, reinitialiser)
        elif role == 'medecin':
            _, is_new = upsert_person(Medecin, email, matricule, {**base, **extra}, reinitialiser)
        elif role == 'medecin_generaliste':
            _, is_new = upsert_person(MedecinGeneraliste, email, matricule, {**base, **extra}, reinitialiser)
        elif role == 'directeur':
            _, is_new = upsert_person(Directeur, email, matricule, base, reinitialiser)
        elif role == 'admin':
            _, is_new = upsert_person(Admin, email, matricule, base, reinitialiser)
        elif role == 'rh':
            _, is_new = upsert_person(ResponsableRH, email, matricule, base, reinitialiser)
        else:
            continue
        if is_new:
            created += 1
        print(f"  {'+' if is_new else ('~' if reinitialiser else '=')} {role}: {email}")

    print(f"\nPersonnel : {created} créé(s), {len(PERSONNEL)} profils au total.")
    try:
        seed_papiers()
    except Exception as exc:
        print(f"  ! papiers RH non générés : {exc}")


# Salaire mensuel de base de démonstration, par rôle (FCFA) ; à remplacer par la grille réelle.
SALAIRE_DEMO = {
    'medecin': 650000, 'medecin_generaliste': 550000, 'infirmiere': 280000, 'receptionniste': 180000,
    'caissier': 200000, 'comptable_financier': 350000, 'comptable_matiere': 320000, 'laborantin': 260000,
    'pharmacien': 420000, 'directeur': 900000, 'admin': 500000, 'rh': 450000,
}
POSTE_DEMO = {
    'medecin': 'Médecin', 'medecin_generaliste': 'Médecin généraliste', 'infirmiere': 'Infirmier(ère)',
    'receptionniste': 'Réceptionniste', 'caissier': 'Caissier', 'comptable_financier': 'Comptable financier',
    'comptable_matiere': 'Comptable matière', 'laborantin': 'Laborantin', 'pharmacien': 'Pharmacien',
}


def seed_rh():
    """Contrats, congés et planning de démonstration pour les comptes de démonstration (Sprint 2).

    Non destructif : un agent qui a déjà un contrat, un congé ou un créneau garde les siens."""
    import datetime as dt
    from api.models import Conge, Contrat, CreneauPlanning, StatutConge
    from api.rh_views import MODELES_AGENTS
    emails = {row[0]: row[4] for row in PERSONNEL}
    agents = {}
    for modele in MODELES_AGENTS:
        for agent in modele.objects.filter(email__in=list(emails)):
            agents[agent.email] = agent
    aujourd_hui = dt.date.today()
    lundi = aujourd_hui - dt.timedelta(days=aujourd_hui.weekday())
    crees = {'contrats': 0, 'conges': 0, 'creneaux': 0}
    for email, agent in agents.items():
        role = emails[email]
        # Libellé lisible du poste (les premiers contrats de démonstration gardaient le nom technique).
        Contrat.objects.filter(personnel_id=agent.id_personnel, poste_occupe=role.replace('_', ' ')).update(
            poste_occupe=POSTE_DEMO.get(role, role))
        if not Contrat.objects.filter(personnel_id=agent.id_personnel).exists():
            Contrat.objects.create(
                personnel_id=agent.id_personnel, type_contrat='CDI', poste_occupe=POSTE_DEMO.get(role, role),
                date_debut=agent.date_embauche or dt.date(2024, 1, 1),
                salaire_base=SALAIRE_DEMO.get(role, 250000))
            crees['contrats'] += 1
    # Deux congés pour montrer le circuit : un approuvé en cours, une demande à décider.
    exemples = [('grace.owona@fultang.local', 'ANNUEL', 0, 6, StatutConge.APPROUVE),
                ('fatou.ndongo@fultang.local', 'ANNUEL', 14, 20, StatutConge.DEMANDE)]
    for email, type_conge, debut, fin, statut in exemples:
        agent = agents.get(email)
        if agent and not Conge.objects.filter(personnel_id=agent.id_personnel).exists():
            Conge.objects.create(personnel_id=agent.id_personnel, type_conge=type_conge, statut=statut,
                                 date_debut=aujourd_hui + dt.timedelta(days=debut),
                                 date_fin=aujourd_hui + dt.timedelta(days=fin),
                                 motif='Congé de démonstration', demande_par_id=agent.id_personnel)
            crees['conges'] += 1
    # Planning de la semaine pour les soignants de démonstration (matin, soir, nuit en rotation).
    rotation = ['MATIN', 'SOIR', 'NUIT']
    soignants = [a for e, a in agents.items() if emails[e] in ('infirmiere', 'medecin') and a.service_id]
    for rang, agent in enumerate(soignants):
        if CreneauPlanning.objects.filter(personnel_id=agent.id_personnel, date__gte=lundi).exists():
            continue
        for jour in range(5):
            date_creneau = lundi + dt.timedelta(days=jour)
            if Conge.objects.filter(personnel_id=agent.id_personnel, statut=StatutConge.APPROUVE,
                                    date_debut__lte=date_creneau, date_fin__gte=date_creneau).exists():
                continue
            CreneauPlanning.objects.create(personnel_id=agent.id_personnel, service_id=agent.service_id,
                                           date=date_creneau, creneau=rotation[(rang + jour) % 3])
            crees['creneaux'] += 1
    print(f"RH : + {crees['contrats']} contrat(s), + {crees['conges']} congé(s), + {crees['creneaux']} créneau(x)")


if __name__ == '__main__':
    # Phase 6 (Dynamic Database Routing) : ce script tourne au démarrage du
    # conteneur, hors de tout cycle de requête HTTP — aucun mécanisme
    # d'authentification n'établit donc de Tenant Context automatiquement.
    # Les comptes de démonstration seedés ici appartiennent délibérément au
    # pool non assigné (tenant_id=None, voir Phase 3) : c'est exactement ce
    # contexte qu'on établit explicitement, pour que le Database Router les
    # route vers 'default' plutôt que de refuser faute de contexte.
    from api.tenant_routing.context import set_tenant_context
    set_tenant_context(None)

    reinitialiser = '--reinitialiser' in sys.argv[1:]
    print('=== Seed personnel Fultang ===')
    print('Mode : réinitialisation (comptes de démonstration remis à neuf)\n' if reinitialiser
          else 'Mode : non destructif (+ créé, = existant gardé tel quel)\n')
    svc_map = get_service_map(reinitialiser)
    print(f"Services : {len(svc_map)}")
    seed_personnel(svc_map, reinitialiser)
    seed_rh()
    print('\nIdentifiants des comptes créés : Fultang@123 (sauf adminpass / password123 pour Jean Dupont)')
