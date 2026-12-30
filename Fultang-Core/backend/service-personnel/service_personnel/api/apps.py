from django.apps import AppConfig


class ApiConfig(AppConfig):
    name = 'api'

    def ready(self):
        # Un chef de service qui change de service, n'est plus actif ou est supprimé cesse d'être chef.
        from .rh_postes import brancher_signaux
        brancher_signaux()
