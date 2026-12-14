import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'service_personnel.settings')
django.setup()

from datetime import date
from django.contrib.auth.hashers import make_password
from api.models import Admin

PWD_ADMIN = make_password('FultangAdmin2026!')

COMMON = {
    'date_naissance': date(1990, 1, 1),
    'adresse': 'Polyclinique Fultang, Yaoundé',
    'contact': '+237600000000',
    'date_embauche': date(2026, 1, 1),
}

def seed_admin():
    # Create or update Admin without a service
    email = 'superadmin@fultang.local'
    matricule = 'ADM001'
    
    defaults = {
        **COMMON,
        'nom': 'Admin',
        'prenom': 'Super',
        'email': email,
        'matricule': matricule,
        'mot_de_passe': PWD_ADMIN,
        'service': None,
    }
    
    from django.conf import settings
    defaults['tenant_id'] = settings.HOPITAL_PRINCIPAL_TENANT_ID  # compte de l'hôpital principal
    obj, created = Admin.objects.get_or_create(
        email=email,
        defaults=defaults
    )
    if not created:
        for k, v in defaults.items():
            setattr(obj, k, v)
        obj.save()
    
    print(f"{'+' if created else '~'} Admin: {email}")

if __name__ == '__main__':
    # Phase 6 (Dynamic Database Routing) : script hors cycle de requête HTTP
    # — établit explicitement le pool non assigné (tenant_id=None, Phase 3)
    # pour ce compte de démonstration. Voir seed_data.py pour le détail.
    from api.tenant_routing.context import set_tenant_context
    set_tenant_context(None)

    print('=== Seeding Admin only (No Services) ===')
    seed_admin()
    print('Done!')
