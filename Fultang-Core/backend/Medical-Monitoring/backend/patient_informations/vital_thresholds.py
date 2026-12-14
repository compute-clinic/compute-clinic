"""Plages de référence pour les constantes vitales (CORR-A2-011)."""
import re

TA_PATTERN = re.compile(r'^(\d{1,3})\s*[/]\s*(\d{1,3})$')

# Libellés montrés à l'infirmière (avant : « temperature hors plage… », nom technique).
LIBELLES = {
    'temperature': 'Température',
    'taux_oxygene': "Saturation en oxygène",
    'pouls': 'Pouls',
    'poids': 'Poids',
    'taille': 'Taille',
    'frequence_respiratoire': 'Fréquence respiratoire',
    'glycemie': 'Glycémie',
    'tension_arterielle': 'Tension artérielle',
}


def normaliser_tension(raw_value):
    """« 12/8 » (cmHg, écriture courante au Cameroun) devient « 120/80 » (mmHg).

    L'écran du triage donne lui-même « 12/8 » en exemple ; le serveur le refusait.
    Retourne la valeur normalisée, ou la valeur d'origine si elle n'est pas reconnue.
    """
    if raw_value is None:
        return raw_value
    texte = str(raw_value).strip().replace(' ', '')
    m = TA_PATTERN.match(texte)
    if not m:
        return raw_value
    sys_val, dia_val = int(m.group(1)), int(m.group(2))
    if sys_val < 30 and dia_val < 30:
        sys_val, dia_val = sys_val * 10, dia_val * 10
    return f'{sys_val}/{dia_val}'

VITAL_RANGES = {
    'temperature': (34.0, 42.0, '°C'),
    'taux_oxygene': (50, 100, '%'),
    'pouls': (30, 220, 'bpm'),
    'poids': (0.5, 300, 'kg'),
    'taille': (30, 250, 'cm'),
    'frequence_respiratoire': (8, 60, '/min'),
    'glycemie': (0.3, 5.0, 'g/L'),
}


def _parse_float(value):
    if value is None or str(value).strip() == '':
        return None
    return float(str(value).replace(',', '.').strip())


def validate_vital_field(name, raw_value):
    """Retourne (ok, message) — ok=False si hors plage."""
    if raw_value is None or str(raw_value).strip() in ('', '0'):
        return True, None
    if name == 'tension_arterielle':
        m = TA_PATTERN.match(str(normaliser_tension(raw_value)).strip())
        if not m:
            return False, 'Tension artérielle : écrivez-la « 120/80 » ou « 12/8 ».'
        sys_val, dia_val = int(m.group(1)), int(m.group(2))
        if not (60 <= sys_val <= 250 and (40 <= dia_val <= 150)):
            return False, 'Tension artérielle impossible : entre 60/40 et 250/150 mmHg (6/4 à 25/15).'
        if sys_val <= dia_val:
            return False, 'Tension artérielle : le premier chiffre (systolique) doit être plus grand que le second.'
        return True, None
    if name not in VITAL_RANGES:
        return True, None
    lo, hi, unit = VITAL_RANGES[name]
    libelle = LIBELLES.get(name, name)
    try:
        val = _parse_float(raw_value)
    except ValueError:
        return False, f'{libelle} : écrivez un nombre.'
    if val is None:
        return True, None
    if not (lo <= val <= hi):
        fmt = lambda x: f'{x:g}'.replace('.', ',')
        return False, (f'{libelle} impossible : {fmt(val)} {unit}. '
                       f'Vérifiez la mesure (valeurs admises : {fmt(lo)} à {fmt(hi)} {unit}).')
    return True, None


def validate_clinical_data(data):
    """Lève ValueError si une constante est invalide."""
    errors = []
    for field in ('temperature', 'taux_oxygene', 'pouls', 'poids', 'taille', 'tension_arterielle'):
        if field not in data:
            continue
        ok, msg = validate_vital_field(field, data.get(field))
        if not ok:
            errors.append(msg)
    if errors:
        raise ValueError(' ; '.join(errors))
