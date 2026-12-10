"""Schema des indicateurs RPQS extraits.

Les codes d'indicateurs suivent la nomenclature de l'observatoire national des
services d'eau et d'assainissement (SISPEA / services.eaufrance.fr), issue de
l'arrete du 2 mai 2007 relatif aux rapports annuels sur le prix et la qualite
du service (RPQS).

Chaque valeur extraite porte sa provenance (page, extrait de texte) : sans
tracabilite, un chiffre produit par un LLM n'est pas utilisable dans un livrable
de conseil.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Traced(BaseModel):
    """Une valeur extraite, avec sa trace dans le document source."""

    value: float | None = Field(
        default=None, description="Valeur numerique extraite, null si absente du document"
    )
    page: int | None = Field(
        default=None, description="Page du PDF ou la valeur a ete lue (1-indexee)"
    )
    quote: str | None = Field(
        default=None,
        max_length=300,
        description="Extrait court du document justifiant la valeur, copie mot pour mot",
    )

    @property
    def is_present(self) -> bool:
        return self.value is not None


# Dictionnaire des indicateurs : code -> (libelle, unite, borne_min, borne_max)
INDICATEURS: dict[str, tuple[str, str, float, float]] = {
    # --- Service eau potable : caracterisation ---
    "D101.0": ("Estimation du nombre d'habitants desservis", "hab", 0, 15_000_000),
    "D102.0": ("Prix TTC du service au m3 pour 120 m3 (eau potable)", "EUR/m3", 0.3, 9.0),
    "D151.0": ("Delai maximal d'ouverture des branchements", "jours ouvrables", 0, 60),
    # --- Service eau potable : performance ---
    "P101.1": ("Taux de conformite microbiologique", "%", 0, 100),
    "P102.1": ("Taux de conformite physico-chimique", "%", 0, 100),
    "P103.2B": (
        "Indice de connaissance et de gestion patrimoniale des reseaux",
        "points",
        0,
        120,
    ),
    "P104.3": ("Rendement du reseau de distribution", "%", 20, 100),
    "P105.3": ("Indice lineaire des volumes non comptes", "m3/km/j", 0, 100),
    "P106.3": ("Indice lineaire de pertes en reseau", "m3/km/j", 0, 100),
    "P107.2": ("Taux moyen de renouvellement des reseaux d'eau potable", "%", 0, 10),
    "P109.0": ("Montant des abandons de creances et versements a un fonds de solidarite", "EUR/m3", 0, 1),
    # --- Volumes (necessaires aux controles de coherence) ---
    "VP.056": ("Volume mis en distribution", "m3/an", 0, 2_000_000_000),
    "VP.077": ("Volume consomme autorise", "m3/an", 0, 2_000_000_000),
    # Champ technique hors nomenclature SISPEA, necessaire au calcul de l'ILC
    # (article D.213-48-14-1 du code de l'environnement).
    "LIN.RESEAU": ("Longueur du reseau de desserte hors branchements", "km", 0, 200_000),
    # --- Service assainissement collectif ---
    "D204.0": ("Prix TTC du service au m3 pour 120 m3 (assainissement)", "EUR/m3", 0.3, 9.0),
    "P205.3": ("Taux de desserte par les reseaux d'eaux usees", "%", 0, 100),
    "P206.3": ("Taux de boues issues des ouvrages d'epuration evacuees conformement", "%", 0, 100),
    "P254.3": ("Conformite des performances des equipements d'epuration", "%", 0, 100),
    "P202.2B": (
        "Indice de connaissance et de gestion patrimoniale des reseaux de collecte",
        "points",
        0,
        120,
    ),
}


class RPQSExtraction(BaseModel):
    """Resultat d'extraction pour un RPQS."""

    collectivite: str | None = Field(default=None, description="Nom du service ou de la collectivite")
    code_sispea: str | None = Field(default=None, description="Code du service dans SISPEA, s'il figure au rapport")
    exercice: int | None = Field(default=None, description="Annee de l'exercice couvert par le rapport")
    competence: Literal["eau potable", "assainissement collectif", "eau et assainissement", "inconnue"] = (
        "inconnue"
    )
    mode_gestion: Literal["regie", "delegation", "mixte", "inconnu"] = "inconnu"

    indicateurs: dict[str, Traced] = Field(
        default_factory=dict,
        description="Indicateurs extraits, cles = codes SISPEA (P104.3, D102.0, ...)",
    )

    def get(self, code: str) -> float | None:
        tr = self.indicateurs.get(code)
        return tr.value if tr else None

    def taux_de_remplissage(self, codes: list[str] | None = None) -> float:
        codes = codes or list(INDICATEURS)
        presents = sum(1 for c in codes if self.get(c) is not None)
        return presents / len(codes) if codes else 0.0


def json_schema_pour_prompt(codes: list[str]) -> str:
    """Rend la liste d'indicateurs a extraire, pour injection dans le prompt."""
    lignes = []
    for code in codes:
        libelle, unite, lo, hi = INDICATEURS[code]
        lignes.append(f'  "{code}": {libelle} (unite : {unite}, plage plausible : {lo} a {hi})')
    return "\n".join(lignes)
