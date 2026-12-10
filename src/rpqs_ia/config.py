"""Chargement des seuils de config/regles.yaml.

Seuls les seuils qui relevent d'un choix de cabinet sont parametrables. Ceux
qui sont fixes par un texte (decret n° 2012-97) restent en dur dans
validation.py, commentes et sources : les rendre configurables laisserait
croire qu'ils se negocient.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

RACINE = Path(__file__).resolve().parents[2]
CHEMIN_DEFAUT = RACINE / "config" / "regles.yaml"

DEFAUTS: dict[str, Any] = {
    "coherence": {"tolerance_rendement_pts": 2.0, "tolerance_sispea_relative": 0.02},
    "alertes": {"icgp_plancher": 40, "rendement_alerte": 65.0},
    "benchmark": {"facteur_taille": 2.5, "effectif_minimal": 12},
    "extraction": {"pages_par_lot": 4},
}


def _fusionner(base: dict, surcharge: dict) -> dict:
    resultat = dict(base)
    for cle, valeur in (surcharge or {}).items():
        if isinstance(valeur, dict) and isinstance(resultat.get(cle), dict):
            resultat[cle] = _fusionner(resultat[cle], valeur)
        else:
            resultat[cle] = valeur
    return resultat


@lru_cache(maxsize=4)
def charger(chemin: str | None = None) -> dict:
    fichier = Path(chemin) if chemin else CHEMIN_DEFAUT
    if not fichier.exists():
        return DEFAUTS
    with fichier.open(encoding="utf-8") as fh:
        return _fusionner(DEFAUTS, yaml.safe_load(fh) or {})


def seuil(section: str, cle: str, chemin: str | None = None):
    return charger(chemin)[section][cle]
