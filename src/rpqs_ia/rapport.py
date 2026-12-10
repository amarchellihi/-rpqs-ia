"""Production de la fiche de diagnostic (Markdown et HTML).

La fiche est concue pour etre lue par un consultant, pas par un developpeur :
une synthese en tete, les constats bloquants avant le detail, et pour chaque
chiffre la page du rapport source d'ou il provient.
"""

from __future__ import annotations

import html
from datetime import date
from pathlib import Path

from rpqs_ia.benchmark import Positionnement
from rpqs_ia.schema import INDICATEURS, RPQSExtraction
from rpqs_ia.validation import Constat

ETIQUETTE_GRAVITE = {
    "bloquant": "Point bloquant",
    "a_verifier": "A verifier",
    "information": "Information",
}


def _fr(valeur: float, decimales: int = 2) -> str:
    return f"{valeur:,.{decimales}f}".replace(",", " ").replace(".", ",")


def _decimales(code: str) -> int:
    if code in ("D101.0", "D151.0", "P103.2B", "P202.2B", "VP.056", "VP.077"):
        return 0
    if code == "P109.0":
        return 4
    return 1 if code.startswith("P") else 2


def synthese(ex: RPQSExtraction, constats: list[Constat], positions: list[Positionnement]) -> list[str]:
    """Trois a cinq phrases : ce qu'un consultant veut lire en premier."""
    phrases: list[str] = []
    nom = ex.collectivite or "Le service"
    exercice = f" (exercice {ex.exercice})" if ex.exercice else ""
    pop = ex.get("D101.0")
    gestion = "" if ex.mode_gestion == "inconnu" else f", gestion en {ex.mode_gestion}"
    competence = "" if ex.competence == "inconnue" else f", competence {ex.competence}"
    desservis = f"{_fr(pop, 0)} habitants desservis" if pop else "population desservie non renseignee"
    phrases.append(f"{nom}{exercice} : {desservis}{competence}{gestion}.")

    bloquants = [c for c in constats if c.gravite == "bloquant"]
    decret = next((c for c in constats if c.code == "DECRET_FUITES"), None)
    if decret and decret.gravite == "bloquant":
        phrases.append(
            "Le rendement du reseau est inferieur au rendement seuil du decret 2012-97 : "
            "un plan d'actions de reduction des pertes est attendu."
        )
    elif decret:
        phrases.append("Le rendement du reseau satisfait le seuil du decret 2012-97.")

    faibles = [p for p in positions if p.percentile < 25]
    if faibles:
        phrases.append(
            "Points faibles face aux services comparables : "
            + ", ".join(f"{p.libelle.lower()} ({_fr(p.valeur, 1)})" for p in faibles[:3])
            + "."
        )
    forts = [p for p in positions if p.percentile >= 75]
    if forts:
        phrases.append(
            "Points forts : " + ", ".join(f"{p.libelle.lower()}" for p in forts[:3]) + "."
        )

    a_verifier = [c for c in constats if c.gravite == "a_verifier"]
    if a_verifier:
        phrases.append(
            f"{len(a_verifier)} incoherence(s) a instruire avant utilisation des chiffres dans un livrable."
        )
    if not bloquants and not a_verifier:
        phrases.append("Aucune incoherence detectee par les controles automatiques.")
    return phrases


def fiche_markdown(
    ex: RPQSExtraction,
    constats: list[Constat],
    positions: list[Positionnement],
    nom_document: str,
    backend: str,
    effectif_pairs: int = 0,
) -> str:
    lignes: list[str] = []
    titre = ex.collectivite or nom_document
    lignes.append(f"# Fiche de diagnostic — {titre}")
    lignes.append("")
    lignes.append(
        f"*Source : {nom_document} · extraction : {backend} · fiche produite le "
        f"{date.today().isoformat()}*"
    )
    lignes.append("")
    lignes.append("> Document de travail. Chaque valeur renvoie a la page du rapport source ; "
                  "les chiffres destines a un livrable client doivent etre valides a la source.")
    lignes.append("")

    lignes.append("## Synthese")
    lignes.append("")
    for phrase in synthese(ex, constats, positions):
        lignes.append(f"- {phrase}")
    lignes.append("")

    bloquants = [c for c in constats if c.gravite == "bloquant"]
    a_verifier = [c for c in constats if c.gravite == "a_verifier"]
    if bloquants or a_verifier:
        lignes.append("## Points d'attention")
        lignes.append("")
        for c in bloquants + a_verifier:
            lignes.append(f"- **{ETIQUETTE_GRAVITE[c.gravite]}** — {c.message}")
        lignes.append("")

    lignes.append("## Indicateurs extraits")
    lignes.append("")
    lignes.append("| Code | Indicateur | Valeur | Unite | Page |")
    lignes.append("|---|---|---:|---|---:|")
    for code, trace in sorted(ex.indicateurs.items()):
        if code not in INDICATEURS or trace.value is None:
            continue
        libelle, unite, _, _ = INDICATEURS[code]
        page = trace.page if trace.page else "—"
        lignes.append(f"| {code} | {libelle} | {_fr(trace.value, _decimales(code))} | {unite} | {page} |")
    manquants = [c for c in INDICATEURS if c not in ex.indicateurs]
    lignes.append("")
    if manquants:
        lignes.append(
            f"*{len(manquants)} indicateur(s) non trouve(s) dans le rapport : "
            + ", ".join(manquants)
            + ".*"
        )
        lignes.append("")

    if positions:
        lignes.append(f"## Positionnement ({effectif_pairs} services comparables)")
        lignes.append("")
        lignes.append("| Indicateur | Service | Mediane des pairs | Percentile | Lecture |")
        lignes.append("|---|---:|---:|---:|---|")
        for p in sorted(positions, key=lambda x: x.percentile):
            lignes.append(
                f"| {p.libelle} | {_fr(p.valeur, 1)} | {_fr(p.mediane_pairs, 1)} | "
                f"{p.percentile:.0f} | {p.appreciation} |"
            )
        lignes.append("")

    informations = [c for c in constats if c.gravite == "information"]
    if informations:
        lignes.append("## Controles passes")
        lignes.append("")
        for c in informations:
            lignes.append(f"- {c.message}")
        lignes.append("")

    lignes.append("## Questions a instruire avec le service")
    lignes.append("")
    for question in questions_a_instruire(ex, constats, positions):
        lignes.append(f"- {question}")
    lignes.append("")
    return "\n".join(lignes)


def questions_a_instruire(
    ex: RPQSExtraction, constats: list[Constat], positions: list[Positionnement]
) -> list[str]:
    """Transforme les constats en questions utilisables en entretien."""
    questions: list[str] = []
    codes = {c.code for c in constats}
    if "DECRET_FUITES" in codes and any(
        c.code == "DECRET_FUITES" and c.gravite == "bloquant" for c in constats
    ):
        questions.append(
            "Un plan d'actions de reduction des pertes a-t-il ete adopte, et avec quel calendrier "
            "de travaux et quel budget associe ?"
        )
    if "ICGP_FAIBLE" in codes:
        questions.append(
            "Le descriptif detaille des reseaux existe-t-il, et quand a-t-il ete mis a jour "
            "(plans, materiaux, annees de pose) ?"
        )
    if "ECART_SISPEA" in codes:
        questions.append(
            "Comment expliquer les ecarts entre les valeurs du rapport et celles declarees a "
            "l'observatoire national pour le meme exercice ?"
        )
    if "RENDEMENT_RECALCUL" in codes and any(
        c.code == "RENDEMENT_RECALCUL" and c.gravite == "a_verifier" for c in constats
    ):
        questions.append(
            "Quel perimetre de volumes est retenu pour le calcul du rendement (ventes en gros, "
            "besoins du service, volumes non comptes) ?"
        )
    renouvellement = next((p for p in positions if p.code == "P107.2"), None)
    if renouvellement and renouvellement.percentile < 40:
        questions.append(
            "Quel est le rythme de renouvellement programme au regard de l'age du parc de "
            "canalisations, et sa trajectoire de financement ?"
        )
    if ex.get("P105.3") is None or ex.get("P106.3") is None:
        questions.append(
            "Les indices lineaires de pertes et de volumes non comptes peuvent-ils etre fournis, "
            "la sectorisation du reseau etant un prealable au ciblage des fuites ?"
        )
    if not questions:
        questions.append(
            "Aucun point d'alerte automatique : confirmer les orientations du programme "
            "pluriannuel d'investissement."
        )
    return questions


GABARIT_HTML = """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>{titre}</title>
<style>
  :root {{ color-scheme: light dark; }}
  body {{ font-family: -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
         max-width: 50rem; margin: 2.5rem auto; padding: 0 1.25rem; line-height: 1.55; }}
  h1 {{ font-size: 1.6rem; margin-bottom: .2rem; }}
  h2 {{ font-size: 1.1rem; margin-top: 2rem; border-bottom: 1px solid currentColor;
        padding-bottom: .25rem; opacity: .9; }}
  table {{ border-collapse: collapse; width: 100%; font-size: .88rem; margin: .5rem 0 1rem; }}
  th, td {{ border-bottom: 1px solid rgba(128,128,128,.35); padding: .35rem .5rem; text-align: left; }}
  th {{ font-weight: 600; }}
  td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .meta {{ font-size: .82rem; opacity: .7; }}
  .avert {{ font-size: .85rem; border-left: 3px solid #c47f17; padding: .5rem .75rem;
            background: rgba(196,127,23,.08); margin: 1rem 0; }}
  .bloquant {{ color: #b3261e; font-weight: 600; }}
  .a_verifier {{ color: #c47f17; font-weight: 600; }}
  ul {{ padding-left: 1.2rem; }}
</style>
</head>
<body>
{corps}
</body>
</html>
"""


def fiche_html(markdown: str, titre: str) -> str:
    """Conversion minimale du Markdown produit ci-dessus, sans dependance."""
    corps: list[str] = []
    dans_table = False
    dans_liste = False
    for ligne in markdown.split("\n"):
        brute = ligne.rstrip()
        if brute.startswith("|"):
            cellules = [c.strip() for c in brute.strip("|").split("|")]
            if all(set(c) <= {"-", ":", " "} and c for c in cellules):
                continue
            if not dans_table:
                corps.append("<table>")
                dans_table = True
                corps.append(
                    "<tr>" + "".join(f"<th>{html.escape(c)}</th>" for c in cellules) + "</tr>"
                )
                continue
            corps.append(
                "<tr>"
                + "".join(
                    f'<td class="num">{html.escape(c)}</td>'
                    if c.replace(" ", "").replace(",", "").replace("—", "").isdigit()
                    else f"<td>{html.escape(c)}</td>"
                    for c in cellules
                )
                + "</tr>"
            )
            continue
        if dans_table:
            corps.append("</table>")
            dans_table = False
        if brute.startswith("- "):
            if not dans_liste:
                corps.append("<ul>")
                dans_liste = True
            contenu = html.escape(brute[2:])
            contenu = contenu.replace("**Point bloquant**", '<span class="bloquant">Point bloquant</span>')
            contenu = contenu.replace("**A verifier**", '<span class="a_verifier">A verifier</span>')
            corps.append(f"<li>{contenu}</li>")
            continue
        if dans_liste:
            corps.append("</ul>")
            dans_liste = False
        if brute.startswith("# "):
            corps.append(f"<h1>{html.escape(brute[2:])}</h1>")
        elif brute.startswith("## "):
            corps.append(f"<h2>{html.escape(brute[3:])}</h2>")
        elif brute.startswith("> "):
            corps.append(f'<p class="avert">{html.escape(brute[2:])}</p>')
        elif brute.startswith("*") and brute.endswith("*") and len(brute) > 2:
            corps.append(f'<p class="meta">{html.escape(brute.strip("*"))}</p>')
        elif brute:
            corps.append(f"<p>{html.escape(brute)}</p>")
    if dans_table:
        corps.append("</table>")
    if dans_liste:
        corps.append("</ul>")
    return GABARIT_HTML.format(titre=html.escape(titre), corps="\n".join(corps))


def ecrire_fiche(markdown: str, titre: str, dossier: str | Path, slug: str) -> tuple[Path, Path]:
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    chemin_md = dossier / f"fiche_{slug}.md"
    chemin_html = dossier / f"fiche_{slug}.html"
    chemin_md.write_text(markdown, encoding="utf-8")
    chemin_html.write_text(fiche_html(markdown, titre), encoding="utf-8")
    return chemin_md, chemin_html
