from django.db import models

class TypeBatiment(models.Model):
    nom = models.CharField(max_length=100, unique=True)
    description = models.TextField(null=True, blank=True)

    def __str__(self):
        return self.nom

class AccueilSalle(models.TextChoices):
    """Ce qu'une salle de ce type accueille (recette du 29/12 : places et lits ne vont pas toujours ensemble)."""
    LITS = 'LITS', 'Des lits (chambre d\'hospitalisation)'
    PLACES = 'PLACES', 'Des places (attente, consultation, soins…)'
    AUCUN = 'AUCUN', 'Ni lits ni places (magasin, local technique) : une capacité libre'


def accueil_par_defaut(nom):
    nom = (nom or '').lower()
    if 'hospitalisation' in nom or nom.startswith('chambre'):
        return AccueilSalle.LITS
    if any(mot in nom for mot in ('magasin', 'stock', 'réserve', 'reserve', 'technique', 'archive')):
        return AccueilSalle.AUCUN
    return AccueilSalle.PLACES


class TypeSalle(models.Model):
    nom = models.CharField(max_length=100, unique=True)
    description = models.TextField(null=True, blank=True)
    accueil = models.CharField(max_length=10, choices=AccueilSalle.choices, blank=True, default='')

    def save(self, *args, **kwargs):
        if not self.accueil:
            self.accueil = accueil_par_defaut(self.nom)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nom

class StatutSalle(models.TextChoices):
    DISPONIBLE = 'DISPONIBLE', 'Disponible'
    OCCUPEE = 'OCCUPEE', 'Occupée'
    EN_MAINTENANCE = 'EN_MAINTENANCE', 'En maintenance'
    HORS_SERVICE = 'HORS_SERVICE', 'Hors service'
    RESERVEE = 'RESERVEE', 'Réservée'

class StatutBatiment(models.TextChoices):
    """Un bâtiment est une ressource critique : l'administrateur le demande, le directeur le valide."""
    DEMANDE = 'DEMANDE', 'Demandé'
    VALIDE = 'VALIDE', 'Validé'
    REJETE = 'REJETE', 'Rejeté'
    HORS_SERVICE = 'HORS_SERVICE', 'Hors service'


class Batiment(models.Model):
    nom = models.CharField(max_length=255)
    # Code court (A, B, C…) qui préfixe le numéro des salles : « A-301 ».
    code = models.CharField(max_length=10, blank=True, default='')
    type = models.ForeignKey(TypeBatiment, on_delete=models.RESTRICT, related_name='batiments')
    nb_etages = models.IntegerField()
    date_construction = models.DateField()
    # Identifiant (UUID) de l'agent responsable, dans le personnel (IP-S1-06) ;
    # c'était un entier, qui ne pouvait désigner aucun agent.
    responsable_id = models.UUIDField(null=True, blank=True)
    statut = models.CharField(max_length=20, choices=StatutBatiment.choices, default=StatutBatiment.DEMANDE)
    demande_par_id = models.UUIDField(null=True, blank=True)
    date_demande = models.DateTimeField(null=True, blank=True)
    decide_par_id = models.UUIDField(null=True, blank=True)
    date_decision = models.DateTimeField(null=True, blank=True)
    motif_rejet = models.TextField(blank=True, default='')

    class Meta:
        ordering = ['code', 'nom', 'id']

    def __str__(self):
        return self.nom


def libelle_etage(numero):
    if numero == 0:
        return "Rez-de-chaussée"
    if numero < 0:
        return f"Sous-sol {-numero}"
    return "1er étage" if numero == 1 else f"{numero}e étage"


class Etage(models.Model):
    numero = models.IntegerField()
    nom = models.CharField(max_length=100, blank=True, default='')
    batiment = models.ForeignKey(Batiment, on_delete=models.CASCADE, related_name='etages')

    class Meta:
        ordering = ['batiment__code', 'batiment_id', 'numero']
        constraints = [
            models.UniqueConstraint(fields=['batiment', 'numero'], name='etage_unique_par_batiment'),
        ]

    def save(self, *args, **kwargs):
        if not self.nom:
            self.nom = libelle_etage(self.numero)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.nom or libelle_etage(self.numero)} - {self.batiment.nom}"

class Salle(models.Model):
    nom = models.CharField(max_length=255)
    type = models.ForeignKey(TypeSalle, on_delete=models.RESTRICT, related_name='salles')
    capacite = models.IntegerField()
    nb_lits = models.IntegerField(null=True, blank=True, help_text="Nombre de lits (≤ capacité totale)")
    # Numéro calculé depuis l'étage : 3e étage → 301, 302… ; unique dans l'étage.
    numero = models.CharField(max_length=50)
    statut = models.CharField(max_length=50, choices=StatutSalle.choices, default=StatutSalle.DISPONIBLE)
    etage = models.ForeignKey(Etage, on_delete=models.CASCADE, related_name='salles')
    service_id = models.IntegerField(null=True, blank=True)
    tarif_journalier = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    # Unité de la capacité d'une salle sans lits ni places (m², palettes…).
    unite_capacite = models.CharField(max_length=30, blank=True, default='')
    # Tenu à jour depuis les lits (voir Lit et synchroniser_lits) ; gardé pour les lecteurs existants.
    nb_places_disponibles = models.IntegerField(null=True, blank=True)

    class Meta:
        ordering = ['etage__batiment__code', 'etage__batiment_id', 'etage__numero', 'numero']
        constraints = [
            models.UniqueConstraint(fields=['etage', 'numero'], name='salle_numero_unique_par_etage'),
        ]

    @property
    def code(self):
        """Numéro complet, préfixé du code du bâtiment : « A-301 »."""
        batiment = self.etage.batiment
        prefixe = batiment.code or f"B{batiment.id}"
        return f"{prefixe}-{self.numero}"

    def __str__(self):
        return f"Salle {self.numero} ({self.nom})"


class EtatLit(models.TextChoices):
    LIBRE = 'LIBRE', 'Libre'
    OCCUPE = 'OCCUPE', 'Occupé'
    NETTOYAGE = 'NETTOYAGE', 'En nettoyage'
    HORS_SERVICE = 'HORS_SERVICE', 'Hors service'


class Lit(models.Model):
    """Un lit réel d'une salle (RG-PI-03, HOS-3) : l'hospitalisation l'occupe, la sortie le libère."""
    salle = models.ForeignKey(Salle, on_delete=models.CASCADE, related_name='lits')
    numero = models.PositiveIntegerField()
    etat = models.CharField(max_length=20, choices=EtatLit.choices, default=EtatLit.LIBRE)
    # Séjour en cours (identifiants du suivi médical) ; vides quand le lit n'est pas occupé.
    hospitalisation_id = models.CharField(max_length=64, blank=True, default='', db_index=True)
    patient_id = models.CharField(max_length=64, blank=True, default='')
    date_occupation = models.DateTimeField(null=True, blank=True)
    date_maj = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['salle_id', 'numero']
        constraints = [
            models.UniqueConstraint(fields=['salle', 'numero'], name='lit_unique_par_salle'),
        ]

    def __str__(self):
        return f"Lit {self.numero} - {self.salle.code}"
