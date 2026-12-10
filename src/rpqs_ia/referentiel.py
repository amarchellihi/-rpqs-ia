"""Acces au referentiel de services : export SISPEA local ou API Hub'Eau.

Le mode local lit un export CSV (data/referentiel/sispea_services.csv) : c'est
le mode utilise par defaut, reproductible et sans dependance reseau.

Le mode Hub'Eau interroge les API publiques du systeme d'information sur l'eau
(hubeau.eaufrance.fr). Il est fourni cable mais desactive par defaut : les
schemas d'API evoluent, et un livrable de conseil ne doit pas dependre d'un
appel reseau au moment de la restitution.
"""

from __future__ import annotations

import csv
from pathlib import Path

from rpqs_ia.config import seuil

RACINE = Path(__file__).resolve().parents[2]
CHEMIN_DEFAUT = RACINE / "data" / "referentiel" / "sispea_services.csv"


class Referentiel:
    def __init__(self, lignes: list[dict]):
        self.lignes = lignes

    @classmethod
    def depuis_csv(cls, chemin: str | Path | None = None) -> "Referentiel":
        chemin = Path(chemin or CHEMIN_DEFAUT)
        with chemin.open(encoding="utf-8") as fh:
            return cls(list(csv.DictReader(fh)))

    def __len__(self) -> int:
        return len(self.lignes)

    def trouver(self, code_sispea: str | None = None, nom: str | None = None, exercice: int | None = None):
        for ligne in self.lignes:
            if code_sispea and ligne.get("code_sispea") != code_sispea:
                continue
            if nom and nom.lower() not in ligne.get("nom_service", "").lower():
                continue
            if exercice and str(ligne.get("exercice")) != str(exercice):
                continue
            return ligne
        return None

    def pairs(
        self,
        population: float,
        mode_gestion: str | None = None,
        facteur_taille: float | None = None,
        exclure_code: str | None = None,
        minimum: int | None = None,
    ) -> list[dict]:
        """Selectionne des services comparables.

        Critere principal : la taille, qui structure l'essentiel des ecarts de
        prix et de performance. Le mode de gestion est un critere secondaire,
        relache si l'echantillon devient trop petit pour etre lu.
        """

        facteur_taille = facteur_taille or seuil("benchmark", "facteur_taille")
        minimum = minimum or seuil("benchmark", "effectif_minimal")

        def dans_la_fourchette(ligne: dict, facteur: float, meme_gestion: bool) -> bool:
            if exclure_code and ligne.get("code_sispea") == exclure_code:
                return False
            try:
                pop = float(ligne["population_desservie"])
            except (KeyError, TypeError, ValueError):
                return False
            if not (population / facteur <= pop <= population * facteur):
                return False
            if meme_gestion and mode_gestion and ligne.get("mode_gestion") != mode_gestion:
                return False
            return True

        selection = [l for l in self.lignes if dans_la_fourchette(l, facteur_taille, True)]
        if len(selection) < minimum:
            selection = [l for l in self.lignes if dans_la_fourchette(l, facteur_taille, False)]
        facteur = facteur_taille
        while len(selection) < minimum and facteur < 20:
            facteur *= 1.6
            selection = [l for l in self.lignes if dans_la_fourchette(l, facteur, False)]
        return selection


# --- Mode Hub'Eau (optionnel) ----------------------------------------------

API_HUBEAU_INDICATEURS = "https://hubeau.eaufrance.fr/api/v0/indicateurs_services/indicateurs"


def indicateurs_hubeau(code_commune: str | None = None, annee: int | None = None, taille: int = 100) -> list[dict]:
    """Interroge l'API indicateurs des services d'eau et d'assainissement.

    Non utilise par la chaine par defaut : a executer pour rafraichir
    data/referentiel/ a partir des donnees ouvertes reelles.
    """
    import requests

    params: dict[str, object] = {"size": taille}
    if code_commune:
        params["code_commune"] = code_commune
    if annee:
        params["annee"] = annee
    r = requests.get(API_HUBEAU_INDICATEURS, params=params, timeout=60)
    r.raise_for_status()
    return r.json().get("data", [])
