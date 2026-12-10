"""Positionnement d'un service par rapport a des services comparables."""

from __future__ import annotations

from dataclasses import dataclass

from rpqs_ia.referentiel import Referentiel
from rpqs_ia.schema import RPQSExtraction

# Pour chaque indicateur compare : colonne du referentiel et sens de lecture
# ("haut" = une valeur elevee est favorable).
COMPARAISONS: dict[str, tuple[str, str, str]] = {
    "P104.3": ("rendement_reseau", "Rendement du reseau", "haut"),
    "D102.0": ("prix_m3_eau", "Prix du m3 d'eau potable", "bas"),
    "P106.3": ("ilp", "Indice lineaire de pertes", "bas"),
    "P103.2B": ("icgp", "Connaissance patrimoniale", "haut"),
    "P107.2": ("taux_renouvellement", "Taux de renouvellement", "haut"),
    "P101.1": ("conformite_microbio", "Conformite microbiologique", "haut"),
}


@dataclass
class Positionnement:
    code: str
    libelle: str
    valeur: float
    mediane_pairs: float
    percentile: float  # 0-100, lu dans le sens favorable
    sens: str
    effectif: int

    @property
    def appreciation(self) -> str:
        """Lecture du percentile, toujours dans le sens favorable au service.

        Un prix bas et un rendement eleve sont tous deux "favorables" : le sens
        de lecture est porte par l'indicateur, pas par la valeur brute.
        """
        if self.percentile >= 75:
            return "parmi les plus favorables des services comparables"
        if self.percentile >= 50:
            return "un peu plus favorable que la mediane"
        if self.percentile >= 25:
            return "moins favorable que la mediane"
        return "nettement moins favorable que les services comparables"


def _mediane(valeurs: list[float]) -> float:
    s = sorted(valeurs)
    n = len(s)
    if n == 0:
        return float("nan")
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def positionner(ex: RPQSExtraction, ref: Referentiel) -> tuple[list[Positionnement], list[dict]]:
    population = ex.get("D101.0")
    if population is None:
        return [], []
    pairs = ref.pairs(
        population=population,
        mode_gestion=ex.mode_gestion if ex.mode_gestion != "inconnu" else None,
        exclure_code=ex.code_sispea,
    )
    resultats: list[Positionnement] = []
    for code, (colonne, libelle, sens) in COMPARAISONS.items():
        valeur = ex.get(code)
        if valeur is None:
            continue
        valeurs_pairs: list[float] = []
        for ligne in pairs:
            brut = ligne.get(colonne)
            if brut in (None, ""):
                continue
            try:
                valeurs_pairs.append(float(brut))
            except (TypeError, ValueError):
                continue
        if len(valeurs_pairs) < 5:
            continue
        inferieurs = sum(1 for v in valeurs_pairs if v < valeur)
        percentile = 100.0 * inferieurs / len(valeurs_pairs)
        if sens == "bas":
            percentile = 100.0 - percentile
        resultats.append(
            Positionnement(
                code=code,
                libelle=libelle,
                valeur=valeur,
                mediane_pairs=_mediane(valeurs_pairs),
                percentile=percentile,
                sens=sens,
                effectif=len(valeurs_pairs),
            )
        )
    return resultats, pairs
