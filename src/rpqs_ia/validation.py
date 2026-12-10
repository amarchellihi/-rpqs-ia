"""Controles de fiabilite et conformite reglementaire.

Une valeur extraite par un modele de langage n'a de valeur d'usage que si elle
passe des controles independants du modele. Trois familles ici :

1. coherence interne : recalcul du rendement a partir des volumes declares,
   coherence entre rendement et indice lineaire de pertes, bornes metier ;
2. conformite reglementaire : rendement seuil du decret n° 2012-97 du
   27 janvier 2012 (dit decret "fuites"), qui conditionne l'obligation d'un
   plan d'actions de reduction des pertes ;
3. coherence externe : ecart avec la valeur declaree a l'observatoire national
   (SISPEA) pour le meme service et le meme exercice.

Les seuils sont dans config/regles.yaml quand ils relevent d'un choix de
cabinet, et en dur ici quand ils sont fixes par le texte.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from rpqs_ia.config import seuil
from rpqs_ia.schema import INDICATEURS, RPQSExtraction

Gravite = Literal["bloquant", "a_verifier", "information"]


def _fr(valeur: float, decimales: int = 1) -> str:
    """Formatage francais des nombres : les constats sont lus par des metiers."""
    return f"{valeur:,.{decimales}f}".replace(",", " ").replace(".", ",")


@dataclass
class Constat:
    code: str  # identifiant du controle
    gravite: Gravite
    message: str
    indicateurs: list[str]

    def __str__(self) -> str:
        return f"[{self.gravite}] {self.code} — {self.message}"


# ---------------------------------------------------------------------------
# 1. Coherence interne
# ---------------------------------------------------------------------------


def controler_bornes(ex: RPQSExtraction) -> list[Constat]:
    constats = []
    for code, trace in ex.indicateurs.items():
        if trace.value is None or code not in INDICATEURS:
            continue
        libelle, unite, lo, hi = INDICATEURS[code]
        if not (lo <= trace.value <= hi):
            constats.append(
                Constat(
                    code="BORNE",
                    gravite="bloquant",
                    message=(
                        f"{code} ({libelle}) vaut {_fr(trace.value, 2)} {unite}, hors de la plage "
                        f"plausible [{lo} ; {hi}]"
                    ),
                    indicateurs=[code],
                )
            )
    return constats


def controler_rendement_vs_volumes(ex: RPQSExtraction, tolerance_pts: float | None = None) -> list[Constat]:
    """Le rendement declare doit retomber sur le rapport des volumes declares."""
    if tolerance_pts is None:
        tolerance_pts = seuil("coherence", "tolerance_rendement_pts")
    rendement = ex.get("P104.3")
    mis_en_distribution = ex.get("VP.056")
    consomme = ex.get("VP.077")
    if None in (rendement, mis_en_distribution, consomme) or not mis_en_distribution:
        return []
    recalcule = 100.0 * consomme / mis_en_distribution
    ecart = abs(recalcule - rendement)
    if ecart <= tolerance_pts:
        return [
            Constat(
                code="RENDEMENT_RECALCUL",
                gravite="information",
                message=(
                    f"Rendement declare {_fr(rendement)} % coherent avec les volumes "
                    f"(recalcul : {_fr(recalcule)} %, ecart {_fr(ecart)} pt)"
                ),
                indicateurs=["P104.3", "VP.056", "VP.077"],
            )
        ]
    return [
        Constat(
            code="RENDEMENT_RECALCUL",
            gravite="a_verifier",
            message=(
                f"Rendement declare {_fr(rendement)} % mais recalcule a {_fr(recalcule)} % "
                f"d'apres les volumes ({_fr(ecart)} pt d'ecart) : verifier le perimetre des "
                f"volumes ou l'extraction"
            ),
            indicateurs=["P104.3", "VP.056", "VP.077"],
        )
    ]


def controler_rendement_vs_pertes(ex: RPQSExtraction) -> list[Constat]:
    """Un rendement eleve avec un indice lineaire de pertes eleve est suspect."""
    rendement, ilp = ex.get("P104.3"), ex.get("P106.3")
    if rendement is None or ilp is None:
        return []
    if rendement >= 85 and ilp >= 10:
        return [
            Constat(
                code="RENDEMENT_VS_ILP",
                gravite="a_verifier",
                message=(
                    f"Rendement de {_fr(rendement)} % annonce avec un indice lineaire de pertes "
                    f"de {_fr(ilp)} m3/km/j : combinaison atypique, a confronter au lineaire de reseau"
                ),
                indicateurs=["P104.3", "P106.3"],
            )
        ]
    if ilp > 0 and ex.get("P105.3") is not None and ex.get("P105.3") < ilp:
        return [
            Constat(
                code="ILVNC_VS_ILP",
                gravite="a_verifier",
                message=(
                    f"L'indice lineaire des volumes non comptes ({_fr(ex.get('P105.3'))}) est "
                    f"inferieur a l'indice lineaire de pertes ({_fr(ilp)}), ce qui est "
                    f"impossible par construction"
                ),
                indicateurs=["P105.3", "P106.3"],
            )
        ]
    return []


def controler_prix(ex: RPQSExtraction) -> list[Constat]:
    eau, assainissement = ex.get("D102.0"), ex.get("D204.0")
    constats = []
    if eau is not None and assainissement is not None:
        total = eau + assainissement
        if total > 8.0:
            constats.append(
                Constat(
                    code="PRIX_TOTAL",
                    gravite="a_verifier",
                    message=(
                        f"Facture globale reconstituee a {_fr(total, 2)} EUR/m3 : verifier qu'un des "
                        f"deux prix n'est pas deja le prix global eau + assainissement"
                    ),
                    indicateurs=["D102.0", "D204.0"],
                )
            )
    return constats


# ---------------------------------------------------------------------------
# 2. Conformite reglementaire : decret n° 2012-97 du 27 janvier 2012
# ---------------------------------------------------------------------------


def indice_lineaire_consommation(ex: RPQSExtraction) -> float | None:
    """ILC = volume journalier consomme + ventes en gros, par km de reseau.

    Article D.213-48-14-1 du code de l'environnement (cree par le decret
    n° 2012-97). Les ventes d'eau a d'autres services ne figurent pas toujours
    dans le RPQS : a defaut, l'ILC calcule ici est un minorant, ce qui rend le
    rendement seuil lui aussi minorant.
    """
    consomme_annuel = ex.get("VP.077")
    lineaire = ex.get("LIN.RESEAU")
    if not consomme_annuel or not lineaire:
        return None
    return (consomme_annuel / 365.0) / lineaire


def rendement_seuil(ilc: float) -> float:
    """Rendement seuil du decret "fuites" : 85 %, ou a defaut 65 + ILC / 5.

    Le texte retient la valeur de 85 ; lorsqu'elle n'est pas atteinte, le seuil
    applicable est la somme d'un terme fixe de 65 et du cinquieme de l'ILC.
    Un seuil majore (terme fixe de 70) s'applique dans les zones de repartition
    des eaux : ce cas n'est pas traite automatiquement ici, le classement ZRE
    devant etre verifie service par service.
    """
    return min(85.0, 65.0 + ilc / 5.0)


def controler_decret_fuites(ex: RPQSExtraction) -> list[Constat]:
    rendement = ex.get("P104.3")
    if rendement is None:
        return []
    ilc = indice_lineaire_consommation(ex)
    if ilc is None:
        return [
            Constat(
                code="DECRET_FUITES_INCALCULABLE",
                gravite="information",
                message=(
                    "Rendement seuil du decret 2012-97 non calculable : volume consomme "
                    "autorise ou lineaire de reseau absent du rapport"
                ),
                indicateurs=["P104.3", "VP.077", "LIN.RESEAU"],
            )
        ]
    seuil = rendement_seuil(ilc)
    if rendement < seuil:
        return [
            Constat(
                code="DECRET_FUITES",
                gravite="bloquant",
                message=(
                    f"Rendement de {_fr(rendement)} % inferieur au rendement seuil de "
                    f"{_fr(seuil)} % (ILC estime a {_fr(ilc)} m3/km/j) : un plan d'actions de "
                    f"reduction des pertes est attendu au titre du decret 2012-97"
                ),
                indicateurs=["P104.3", "VP.077", "LIN.RESEAU"],
            )
        ]
    return [
        Constat(
            code="DECRET_FUITES",
            gravite="information",
            message=(
                f"Rendement de {_fr(rendement)} % au-dessus du seuil de {_fr(seuil)} % "
                f"(ILC estime a {_fr(ilc)} m3/km/j)"
            ),
            indicateurs=["P104.3"],
        )
    ]


def controler_icgp(ex: RPQSExtraction, plancher: int | None = None) -> list[Constat]:
    """Le descriptif detaille des reseaux conditionne l'ICGP.

    Le decret 2012-97 impose un descriptif detaille des reseaux ; un indice de
    connaissance patrimoniale faible signale un service qui n'est pas en mesure
    de le produire, et qui s'expose a la majoration de la redevance pour
    prelevement.
    """
    if plancher is None:
        plancher = seuil("alertes", "icgp_plancher")
    icgp = ex.get("P103.2B")
    if icgp is None:
        return []
    if icgp < plancher:
        return [
            Constat(
                code="ICGP_FAIBLE",
                gravite="a_verifier",
                message=(
                    f"Indice de connaissance et de gestion patrimoniale a {_fr(icgp, 0)} points "
                    f"(seuil d'alerte retenu : {plancher}) : descriptif detaille des reseaux "
                    f"probablement incomplet"
                ),
                indicateurs=["P103.2B"],
            )
        ]
    return []


# ---------------------------------------------------------------------------
# 3. Coherence externe : confrontation a SISPEA
# ---------------------------------------------------------------------------


def confronter_sispea(
    ex: RPQSExtraction,
    ligne_sispea: dict | None,
    tolerance_relative: float | None = None,
) -> list[Constat]:
    if tolerance_relative is None:
        tolerance_relative = seuil("coherence", "tolerance_sispea_relative")
    if not ligne_sispea:
        return [
            Constat(
                code="SISPEA_ABSENT",
                gravite="information",
                message="Aucune ligne SISPEA trouvee pour ce service et cet exercice",
                indicateurs=[],
            )
        ]
    correspondances = {
        "P104.3": "rendement_reseau",
        "D102.0": "prix_m3_eau",
        "P106.3": "ilp",
        "P103.2B": "icgp",
        "D101.0": "population_desservie",
        "P101.1": "conformite_microbio",
    }
    constats: list[Constat] = []
    for code, colonne in correspondances.items():
        valeur_rpqs = ex.get(code)
        brut = ligne_sispea.get(colonne)
        if valeur_rpqs is None or brut in (None, ""):
            continue
        try:
            valeur_sispea = float(brut)
        except (TypeError, ValueError):
            continue
        if valeur_sispea == 0:
            continue
        ecart = abs(valeur_rpqs - valeur_sispea) / abs(valeur_sispea)
        if ecart > tolerance_relative:
            constats.append(
                Constat(
                    code="ECART_SISPEA",
                    gravite="a_verifier",
                    message=(
                        f"{code} : {_fr(valeur_rpqs, 2)} au rapport contre {_fr(valeur_sispea, 2)} declare a "
                        f"l'observatoire ({_fr(ecart * 100)} % d'ecart)"
                    ),
                    indicateurs=[code],
                )
            )
    return constats


def controler_tout(ex: RPQSExtraction, ligne_sispea: dict | None = None) -> list[Constat]:
    constats: list[Constat] = []
    constats += controler_bornes(ex)
    constats += controler_rendement_vs_volumes(ex)
    constats += controler_rendement_vs_pertes(ex)
    constats += controler_prix(ex)
    constats += controler_decret_fuites(ex)
    constats += controler_icgp(ex)
    constats += confronter_sispea(ex, ligne_sispea)
    ordre = {"bloquant": 0, "a_verifier": 1, "information": 2}
    return sorted(constats, key=lambda c: ordre[c.gravite])
