"""Extraction par expressions regulieres : la reference basse du benchmark.

Deux strategies, appliquees dans cet ordre :

1. ligne de tableau commencant par un code d'indicateur (P104.3, D102.0...) ;
2. phrase contenant un mot-cle metier, dont on prend le premier nombre dote de
   la bonne unite.

Cette approche tient sur les rapports bien formes et echoue des que la
formulation change : c'est precisement ce que le benchmark doit montrer.
"""

from __future__ import annotations

import re

from rpqs_ia.schema import INDICATEURS

# Un nombre a la francaise : 1 260 000 / 78,4 / 0,0045
NOMBRE = r"-?\d{1,3}(?:[   ]\d{3})*(?:[.,]\d+)?|-?\d+(?:[.,]\d+)?"
# La contrainte de gauche evite le piege classique "m3 742 000" lu "3 742 000"
# (unite collee au nombre) : un nombre ne doit pas suivre une lettre.
NOMBRE_RE = re.compile(r"(?<![\w.,])(" + NOMBRE + r")")

MOTS_CLES: dict[str, list[str]] = {
    "D101.0": [r"habitants? desservis", r"population (?:estimee|desservie)"],
    "D102.0": [r"prix .{0,40}eau potable", r"prix du service d'eau potable", r"prix TTC du service au m3"],
    "D204.0": [r"part assainissement", r"assainissement collectif s'etablit"],
    "D151.0": [r"delai maximal d'ouverture"],
    "P101.1": [r"conformite microbiologique", r"microbiolog"],
    "P102.1": [r"conformite physico-chimique", r"physico-chimique"],
    "P103.2B": [r"connaissance et de gestion patrimoniale des reseaux d'eau", r"indice de connaissance"],
    "P104.3": [r"rendement du reseau"],
    "P105.3": [r"volumes non comptes"],
    "P106.3": [r"pertes en reseau"],
    "P107.2": [r"taux (?:moyen )?de renouvellement"],
    "P109.0": [r"abandons de creances"],
    "P205.3": [r"taux de desserte"],
    "P206.3": [r"boues .{0,40}evacuees"],
    "P254.3": [r"performances des equipements d'epuration", r"conformite des performances"],
    "P202.2B": [r"patrimoniale des reseaux de collecte"],
    "VP.056": [r"volume mis en distribution"],
    "VP.077": [r"volume consomme autorise"],
    "LIN.RESEAU": [r"reseau de desserte de", r"longueur du reseau"],
}


def _vers_float(brut: str) -> float | None:
    nettoye = brut.replace(" ", "").replace(" ", "").replace(" ", "")
    if nettoye.count(",") == 1 and nettoye.count(".") == 0:
        nettoye = nettoye.replace(",", ".")
    else:
        nettoye = nettoye.replace(",", "")
    try:
        return float(nettoye)
    except ValueError:
        return None


def _plausible(code: str, valeur: float) -> bool:
    _, _, lo, hi = INDICATEURS[code]
    return lo <= valeur <= hi


def _pages(texte: str) -> list[tuple[int, str]]:
    morceaux = re.split(r"\[page (\d+)\]", texte)
    resultat: list[tuple[int, str]] = []
    for i in range(1, len(morceaux) - 1, 2):
        resultat.append((int(morceaux[i]), morceaux[i + 1]))
    if not resultat:
        resultat = [(1, texte)]
    return resultat


def extraire_par_regles(texte: str) -> dict:
    indicateurs: dict[str, dict] = {}

    for num_page, contenu in _pages(texte):
        # 1. lignes de tableau : "P104.3 Rendement du reseau ... % 78,4"
        for ligne in contenu.splitlines():
            m = re.match(r"\s*((?:[PD]\d{3}\.\d[A-Z]?)|VP\.\d{3}|LIN\.RESEAU)\b(.*)$", ligne)
            if not m:
                continue
            code, reste = m.group(1), m.group(2)
            if code not in INDICATEURS:
                continue
            nombres = [m.group(1) for m in NOMBRE_RE.finditer(reste)]
            for brut in reversed(nombres):
                val = _vers_float(brut)
                if val is not None and _plausible(code, val):
                    indicateurs.setdefault(
                        code,
                        {"value": val, "page": num_page, "quote": ligne.strip()[:280]},
                    )
                    break

        # 2. phrases : mot-cle puis premier nombre plausible
        propre = contenu.replace("|", " ").replace("\n", " ")
        phrases = re.split(r"(?<=[.;])\s+", propre)
        for phrase in phrases:
            bas = phrase.lower()
            for code, motifs in MOTS_CLES.items():
                if code in indicateurs:
                    continue
                if not any(re.search(mo, bas) for mo in motifs):
                    continue
                for brut in (m.group(1) for m in NOMBRE_RE.finditer(phrase)):
                    val = _vers_float(brut)
                    if val is not None and _plausible(code, val):
                        indicateurs[code] = {
                            "value": val,
                            "page": num_page,
                            "quote": phrase.strip()[:280],
                        }
                        break

    collectivite = None
    m = re.search(
        r"(Communaute de communes [^\n]+|Syndicat [^\n]+|Ville de [^\n]+|SIVOM [^\n]+|Metropole [^\n]+)",
        texte,
    )
    if m:
        collectivite = m.group(1).strip()[:120]

    exercice = None
    m = re.search(r"exercice\s+(20\d{2})", texte, flags=re.I)
    if m:
        exercice = int(m.group(1))

    code_sispea = None
    m = re.search(r"observatoire national\s*:\s*(\d{6,12})", texte)
    if m:
        code_sispea = m.group(1)

    mode_gestion = "inconnu"
    m = re.search(r"mode de gestion\s*:\s*(regie|delegation|mixte)", texte, flags=re.I)
    if m:
        mode_gestion = m.group(1).lower()
    elif re.search(r"\bdelegation de service public\b|\bdelegataire\b", texte, flags=re.I):
        mode_gestion = "delegation"
    elif re.search(r"\bregie\b", texte, flags=re.I):
        mode_gestion = "regie"

    bas = texte.lower()
    a_eau = "eau potable" in bas
    a_assainissement = "assainissement" in bas and any(
        c in indicateurs for c in ("D204.0", "P205.3", "P254.3", "P206.3", "P202.2B")
    )
    if a_eau and a_assainissement:
        competence = "eau et assainissement"
    elif a_eau:
        competence = "eau potable"
    elif a_assainissement:
        competence = "assainissement collectif"
    else:
        competence = "inconnue"

    return {
        "collectivite": collectivite,
        "code_sispea": code_sispea,
        "exercice": exercice,
        "mode_gestion": mode_gestion,
        "competence": competence,
        "indicateurs": indicateurs,
    }
