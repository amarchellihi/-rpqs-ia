"""Genere des RPQS de demonstration (PDF) et leur verite terrain.

Les vrais RPQS sont des documents publics, mais heterogenes et non
redistribuables tels quels dans un depot. Ces exemplaires synthetiques
reproduisent les difficultes reelles rencontrees a l'extraction :

- trois mises en page differentes (tableau, texte courant, mixte) ;
- virgule decimale, separateur de milliers, unites parfois implicites ;
- valeurs exprimees dans deux unites concurrentes (% et ratio) ;
- indicateurs absents, marques "non renseigne" ou "sans objet" ;
- une valeur disponible uniquement en note de bas de page ;
- un piege classique : le prix au m3 global (eau + assainissement) place a cote
  du prix eau potable seul.

La verite terrain (data/referentiel/verite_terrain.csv) sert a mesurer la
qualite de l'extraction, pas a la guider.
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

RACINE = Path(__file__).resolve().parents[2]
DOSSIER_SAMPLES = RACINE / "data" / "samples"
DOSSIER_REF = RACINE / "data" / "referentiel"

FR = lambda x, n=2: f"{x:,.{n}f}".replace(",", " ").replace(".", ",")  # noqa: E731


SERVICES = [
    {
        "slug": "cc-val-azergues",
        "nom": "Communaute de communes du Val d'Azergues",
        "code_sispea": "069123456",
        "exercice": 2024,
        "competence": "eau potable",
        "mode_gestion": "regie",
        "mise_en_page": "tableau",
        "valeurs": {
            "D101.0": 18420,
            "D102.0": 2.31,
            "D151.0": 5,
            "P101.1": 100.0,
            "P102.1": 98.6,
            "P103.2B": 92,
            "P104.3": 78.4,
            "P105.3": 4.8,
            "P106.3": 3.9,
            "P107.2": 0.62,
            "P109.0": 0.0045,
            "VP.056": 1_260_000,
            "VP.077": 987_840,
            "LIN.RESEAU": 214.0,
        },
    },
    {
        "slug": "sieau-plaine-saone",
        "nom": "Syndicat intercommunal des eaux de la Plaine de Saone",
        "code_sispea": "071987654",
        "exercice": 2024,
        "competence": "eau potable",
        "mode_gestion": "delegation",
        "mise_en_page": "texte",
        "valeurs": {
            "D101.0": 46150,
            "D102.0": 2.78,
            "D151.0": 3,
            "P101.1": 99.4,
            "P102.1": 100.0,
            "P103.2B": 68,
            "P104.3": 71.2,
            "P105.3": 9.1,
            "P106.3": 7.6,
            "P107.2": 0.35,
            "P109.0": 0.0031,
            "VP.056": 3_480_000,
            "VP.077": 2_477_760,
            "LIN.RESEAU": 612.5,
        },
    },
    {
        "slug": "ville-de-montbrison",
        "nom": "Ville de Montbrison",
        "code_sispea": "042112233",
        "exercice": 2023,
        "competence": "eau et assainissement",
        "mode_gestion": "mixte",
        "mise_en_page": "mixte",
        "valeurs": {
            "D101.0": 9870,
            "D102.0": 2.05,
            "D204.0": 2.42,
            "D151.0": 8,
            "P101.1": 97.8,
            "P102.1": 95.2,
            "P103.2B": 54,
            "P104.3": 66.9,
            "P105.3": 12.4,
            "P106.3": 10.8,
            "P107.2": 0.18,
            "P205.3": 94.5,
            "P206.3": 100.0,
            "P254.3": 88.0,
            "P202.2B": 41,
            "VP.056": 742_000,
            "VP.077": 496_398,
            "LIN.RESEAU": 126.0,
        },
    },
    {
        "slug": "sivom-haute-vallee",
        "nom": "SIVOM de la Haute Vallee",
        "code_sispea": "038445566",
        "exercice": 2024,
        "competence": "eau potable",
        "mode_gestion": "regie",
        "mise_en_page": "tableau",
        "valeurs": {
            "D101.0": 3240,
            "D102.0": 1.92,
            "D151.0": 10,
            "P101.1": 94.1,
            "P102.1": 100.0,
            "P103.2B": 38,
            "P104.3": 58.7,
            "P105.3": 3.2,
            "P106.3": 2.7,
            "P107.2": 0.0,
            "VP.056": 268_000,
            "VP.077": 157_316,
            "LIN.RESEAU": 88.4,
        },
    },
    {
        "slug": "metropole-riviere-ouest",
        "nom": "Metropole Riviere-Ouest",
        "code_sispea": "069778899",
        "exercice": 2024,
        "competence": "eau et assainissement",
        "mode_gestion": "delegation",
        "mise_en_page": "texte",
        "valeurs": {
            "D101.0": 412_600,
            "D102.0": 2.14,
            "D204.0": 2.03,
            "D151.0": 2,
            "P101.1": 99.9,
            "P102.1": 99.7,
            "P103.2B": 108,
            "P104.3": 86.3,
            "P105.3": 6.4,
            "P106.3": 5.1,
            "P107.2": 1.14,
            "P109.0": 0.0088,
            "P205.3": 99.1,
            "P206.3": 100.0,
            "P254.3": 97.5,
            "P202.2B": 96,
            "VP.056": 31_400_000,
            "VP.077": 27_098_200,
            "LIN.RESEAU": 3_820.0,
        },
    },
    {
        "slug": "sie-coteaux-du-lignon",
        "nom": "Syndicat des eaux des Coteaux du Lignon",
        "code_sispea": "043221144",
        "exercice": 2023,
        "competence": "eau potable",
        "mode_gestion": "regie",
        "mise_en_page": "mixte",
        "valeurs": {
            "D101.0": 6115,
            "D102.0": 2.67,
            "D151.0": 7,
            "P101.1": 96.3,
            "P102.1": 97.1,
            "P103.2B": 45,
            "P104.3": 63.5,
            "P105.3": 7.9,
            "P106.3": 6.8,
            "P107.2": 0.24,
            "VP.056": 503_000,
            "VP.077": 319_405,
            "LIN.RESEAU": 158.2,
        },
    },
]

LIB = {
    "D101.0": "Estimation du nombre d'habitants desservis",
    "D102.0": "Prix TTC du service au m3 pour 120 m3 (eau potable)",
    "D204.0": "Prix TTC du service au m3 pour 120 m3 (assainissement collectif)",
    "D151.0": "Delai maximal d'ouverture des branchements pour les nouveaux abonnes",
    "P101.1": "Taux de conformite des prelevements - microbiologie",
    "P102.1": "Taux de conformite des prelevements - parametres physico-chimiques",
    "P103.2B": "Indice de connaissance et de gestion patrimoniale des reseaux d'eau potable",
    "P104.3": "Rendement du reseau de distribution",
    "P105.3": "Indice lineaire des volumes non comptes",
    "P106.3": "Indice lineaire de pertes en reseau",
    "P107.2": "Taux moyen de renouvellement des reseaux d'eau potable",
    "P109.0": "Montant des abandons de creances et des versements a un fonds de solidarite",
    "P205.3": "Taux de desserte par les reseaux de collecte des eaux usees",
    "P206.3": "Taux de boues issues des ouvrages d'epuration evacuees conformement",
    "P254.3": "Conformite des performances des equipements d'epuration",
    "P202.2B": "Indice de connaissance et de gestion patrimoniale des reseaux de collecte",
    "VP.056": "Volume mis en distribution",
    "VP.077": "Volume consomme autorise",
    "LIN.RESEAU": "Longueur du reseau de desserte (hors branchements)",
}

UNITE = {
    "D101.0": "habitants",
    "D102.0": "EUR/m3",
    "D204.0": "EUR/m3",
    "D151.0": "jours ouvrables",
    "P101.1": "%",
    "P102.1": "%",
    "P103.2B": "points",
    "P104.3": "%",
    "P105.3": "m3/km/jour",
    "P106.3": "m3/km/jour",
    "P107.2": "%",
    "P109.0": "EUR/m3",
    "P205.3": "%",
    "P206.3": "%",
    "P254.3": "%",
    "P202.2B": "points",
    "VP.056": "m3",
    "VP.077": "m3",
    "LIN.RESEAU": "km",
}

# Indicateurs volontairement absents ou illisibles, par service.
ABSENTS = {
    "cc-val-azergues": [],
    "sieau-plaine-saone": ["D151.0"],
    "ville-de-montbrison": ["P109.0"],
    "sivom-haute-vallee": ["P109.0", "P105.3"],
    "metropole-riviere-ouest": [],
    "sie-coteaux-du-lignon": ["P109.0", "P107.2"],
}

STYLES = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=STYLES["Heading1"], fontSize=15, spaceAfter=10)
H2 = ParagraphStyle("h2", parent=STYLES["Heading2"], fontSize=11.5, spaceBefore=12)
BODY = ParagraphStyle("body", parent=STYLES["BodyText"], fontSize=9.5, leading=13)
NOTE = ParagraphStyle("note", parent=STYLES["BodyText"], fontSize=7.5, leading=10, textColor=colors.grey)


def _fmt(code: str, val: float) -> str:
    """Formatage a la francaise, avec les pieges d'unite des vrais rapports."""
    if code in ("D101.0", "D151.0", "P103.2B", "P202.2B"):
        return FR(val, 0)
    if code in ("VP.056", "VP.077"):
        return FR(val, 0)
    if code == "P109.0":
        return FR(val, 4)
    return FR(val, 1 if code in ("P104.3", "P101.1", "P102.1", "P105.3", "P106.3", "P205.3", "P206.3", "P254.3") else 2)


def _entete(service: dict) -> list:
    return [
        Paragraph(service["nom"], H1),
        Paragraph(
            f"Rapport sur le prix et la qualite du service public de l'eau potable"
            f"{' et de l assainissement collectif' if service['competence'] == 'eau et assainissement' else ''}"
            f" — exercice {service['exercice']}",
            BODY,
        ),
        Paragraph(
            f"Rapport etabli en application de l'article L.2224-5 du code general des collectivites "
            f"territoriales et de l'arrete du 2 mai 2007. Mode de gestion : {service['mode_gestion']}. "
            f"Code du service a l'observatoire national : {service['code_sispea']}.",
            BODY,
        ),
        Spacer(1, 0.5 * cm),
    ]


def _bloc_tableau(service: dict, codes: list[str]) -> list:
    data = [["Code", "Indicateur", "Unite", f"Exercice {service['exercice']}"]]
    for code in codes:
        if code in ABSENTS[service["slug"]]:
            data.append([code, LIB[code], UNITE[code], "non renseigne"])
            continue
        data.append([code, LIB[code], UNITE[code], _fmt(code, service["valeurs"][code])])
    t = Table(data, colWidths=[2.0 * cm, 8.4 * cm, 2.6 * cm, 3.2 * cm], repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (3, 1), (3, -1), "RIGHT"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#eef3f8")]),
            ]
        )
    )
    return [Paragraph("Indicateurs reglementaires", H2), t]


def _bloc_texte(service: dict, codes: list[str]) -> list:
    v = service["valeurs"]
    sl = service["slug"]
    morceaux = [Paragraph("Caracterisation technique du service", H2)]
    if "D101.0" not in ABSENTS[sl]:
        morceaux.append(
            Paragraph(
                f"Le service dessert une population estimee a {FR(v['D101.0'], 0)} habitants, "
                f"au travers d'un reseau de desserte de {FR(v['LIN.RESEAU'], 1)} kilometres hors branchements. "
                f"Le volume mis en distribution sur l'exercice s'eleve a {FR(v['VP.056'], 0)} metres cubes, "
                f"pour un volume consomme autorise de {FR(v['VP.077'], 0)} metres cubes.",
                BODY,
            )
        )
    morceaux.append(Paragraph("Tarification et recettes", H2))
    prix_global = v["D102.0"] + v.get("D204.0", 0)
    phrase_prix = (
        f"Sur la base d'une consommation de reference de 120 metres cubes, le prix du service "
        f"d'eau potable ressort a {FR(v['D102.0'])} euros TTC par metre cube au 1er janvier "
        f"{service['exercice'] + 1}"
    )
    if "D204.0" in v:
        phrase_prix += (
            f". La part assainissement collectif s'etablit pour sa part a {FR(v['D204.0'])} euros TTC "
            f"par metre cube, soit une facture globale de {FR(prix_global)} euros TTC par metre cube"
        )
    morceaux.append(Paragraph(phrase_prix + ".", BODY))
    morceaux.append(Paragraph("Qualite de l'eau distribuee", H2))
    morceaux.append(
        Paragraph(
            f"Les analyses realisees dans le cadre du controle sanitaire font etat d'un taux de conformite "
            f"microbiologique de {FR(v['P101.1'], 1)} % et d'un taux de conformite physico-chimique de "
            f"{FR(v['P102.1'], 1)} %.",
            BODY,
        )
    )
    morceaux.append(Paragraph("Performance du reseau", H2))
    morceaux.append(
        Paragraph(
            f"Le rendement du reseau de distribution atteint {FR(v['P104.3'], 1)} % sur l'exercice "
            f"(soit un ratio de {FR(v['P104.3'] / 100, 3)}). L'indice lineaire de pertes en reseau est de "
            f"{FR(v['P106.3'], 1)} metres cubes par kilometre et par jour"
            + (
                "."
                if "P105.3" in ABSENTS[sl]
                else f", et l'indice lineaire des volumes non comptes de {FR(v['P105.3'], 1)} m3/km/j."
            ),
            BODY,
        )
    )
    morceaux.append(
        Paragraph(
            f"L'indice de connaissance et de gestion patrimoniale des reseaux s'etablit a "
            f"{FR(v['P103.2B'], 0)} points sur 120."
            + (
                ""
                if "P107.2" in ABSENTS[sl]
                else f" Le taux moyen de renouvellement des reseaux, calcule sur les cinq derniers exercices, "
                f"est de {FR(v['P107.2'])} %."
            ),
            BODY,
        )
    )
    if "D151.0" not in ABSENTS[sl]:
        morceaux.append(
            Paragraph(
                f"Le delai maximal d'ouverture des branchements pour les nouveaux abonnes est fixe a "
                f"{FR(v['D151.0'], 0)} jours ouvrables.",
                BODY,
            )
        )
    if "P205.3" in v:
        morceaux.append(Paragraph("Service d'assainissement collectif", H2))
        morceaux.append(
            Paragraph(
                f"Le taux de desserte par les reseaux de collecte des eaux usees atteint {FR(v['P205.3'], 1)} %. "
                f"La conformite des performances des equipements d'epuration ressort a {FR(v['P254.3'], 1)} %, "
                f"et {FR(v['P206.3'], 1)} % des boues evacuees le sont conformement a la reglementation. "
                f"L'indice de connaissance et de gestion patrimoniale des reseaux de collecte est de "
                f"{FR(v['P202.2B'], 0)} points.",
                BODY,
            )
        )
    if "P109.0" not in ABSENTS[sl]:
        morceaux.append(Spacer(1, 0.8 * cm))
        morceaux.append(
            Paragraph(
                f"(1) Au titre de la solidarite, le montant des abandons de creances et des versements a un "
                f"fonds de solidarite represente {FR(v['P109.0'], 4)} euro par metre cube facture.",
                NOTE,
            )
        )
    return morceaux


def _bloc_mixte(service: dict, codes: list[str]) -> list:
    moitie = [c for c in codes if c.startswith(("D", "VP", "LIN"))]
    reste = [c for c in codes if c not in moitie]
    return (
        _bloc_tableau(service, moitie)
        + [Spacer(1, 0.4 * cm)]
        + _bloc_texte({**service, "valeurs": service["valeurs"]}, reste)[1:]
    )


def construire_pdf(service: dict) -> Path:
    codes = [c for c in LIB if c in service["valeurs"] or c in ABSENTS[service["slug"]]]
    chemin = DOSSIER_SAMPLES / f"RPQS_{service['slug']}_{service['exercice']}.pdf"
    doc = SimpleDocTemplate(
        str(chemin),
        pagesize=A4,
        topMargin=1.6 * cm,
        bottomMargin=1.6 * cm,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        title=f"RPQS {service['nom']} {service['exercice']}",
    )
    flow = _entete(service)
    flow.append(
        Paragraph(
            "Le present rapport presente les indicateurs techniques et financiers prevus par la "
            "reglementation. Il est mis a disposition du public et transmis a l'observatoire national "
            "des services d'eau et d'assainissement.",
            BODY,
        )
    )
    flow.append(Spacer(1, 0.4 * cm))
    if service["mise_en_page"] == "tableau":
        flow += _bloc_tableau(service, codes)
    elif service["mise_en_page"] == "texte":
        flow += _bloc_texte(service, codes)
    else:
        flow += _bloc_mixte(service, codes)
    flow.append(PageBreak())
    flow.append(Paragraph("Elements financiers et perspectives", H2))
    flow.append(
        Paragraph(
            "Les travaux programmes sur les prochains exercices portent principalement sur le "
            "renouvellement des canalisations les plus anciennes, la sectorisation du reseau et la "
            "recherche active de fuites. Le plan pluriannuel d'investissement sera actualise a l'issue "
            "du diagnostic patrimonial en cours.",
            BODY,
        )
    )
    doc.build(flow)
    return chemin


def ecrire_verite_terrain() -> Path:
    chemin = DOSSIER_REF / "verite_terrain.csv"
    with chemin.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["fichier", "slug", "code_indicateur", "valeur_attendue"])
        for s in SERVICES:
            nom_fichier = f"RPQS_{s['slug']}_{s['exercice']}.pdf"
            for code, val in s["valeurs"].items():
                if code in ABSENTS[s["slug"]]:
                    continue
                w.writerow([nom_fichier, s["slug"], code, val])
    return chemin


def ecrire_referentiel_sispea(graine: int = 7) -> Path:
    """Referentiel de pairs, au format d'un export SISPEA allege.

    Les six services ci-dessus y figurent avec leurs valeurs declarees ; les
    autres lignes sont des services de comparaison generes pour permettre une
    selection de pairs credible (taille, densite, mode de gestion).
    """
    rng = random.Random(graine)
    chemin = DOSSIER_REF / "sispea_services.csv"
    colonnes = [
        "code_sispea",
        "nom_service",
        "exercice",
        "departement",
        "population_desservie",
        "mode_gestion",
        "lineaire_reseau_km",
        "prix_m3_eau",
        "rendement_reseau",
        "ilp",
        "icgp",
        "taux_renouvellement",
        "conformite_microbio",
    ]
    lignes = []
    for s in SERVICES:
        v = s["valeurs"]
        lignes.append(
            {
                "code_sispea": s["code_sispea"],
                "nom_service": s["nom"],
                "exercice": s["exercice"],
                "departement": s["code_sispea"][:2],
                "population_desservie": v["D101.0"],
                "mode_gestion": s["mode_gestion"],
                "lineaire_reseau_km": v["LIN.RESEAU"],
                "prix_m3_eau": v["D102.0"],
                "rendement_reseau": v["P104.3"],
                "ilp": v["P106.3"],
                "icgp": v["P103.2B"],
                "taux_renouvellement": v.get("P107.2", ""),
                "conformite_microbio": v["P101.1"],
            }
        )
    deps = ["01", "07", "26", "38", "42", "43", "63", "69", "71", "73", "74"]
    for i in range(140):
        pop = int(10 ** rng.uniform(2.8, 5.8))
        densite = rng.uniform(12, 95)  # abonnes par km
        lineaire = max(5.0, round(pop / max(densite, 1.0), 1))
        rendement = min(96.0, max(45.0, rng.gauss(76, 9)))
        lignes.append(
            {
                "code_sispea": f"{rng.choice(deps)}{rng.randint(100000, 999999)}",
                "nom_service": f"Service de comparaison {i + 1:03d}",
                "exercice": rng.choice([2023, 2024]),
                "departement": rng.choice(deps),
                "population_desservie": pop,
                "mode_gestion": rng.choices(["regie", "delegation", "mixte"], weights=[5, 4, 1])[0],
                "lineaire_reseau_km": lineaire,
                "prix_m3_eau": round(rng.gauss(2.25, 0.42), 2),
                "rendement_reseau": round(rendement, 1),
                "ilp": round(max(0.4, rng.gauss(4.6, 2.6)), 1),
                "icgp": int(min(120, max(10, rng.gauss(72, 24)))),
                "taux_renouvellement": round(max(0.0, rng.gauss(0.6, 0.35)), 2),
                "conformite_microbio": round(min(100.0, max(88.0, rng.gauss(99.1, 1.6))), 1),
            }
        )
    with chemin.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=colonnes)
        w.writeheader()
        w.writerows(lignes)
    return chemin


def main() -> None:
    DOSSIER_SAMPLES.mkdir(parents=True, exist_ok=True)
    DOSSIER_REF.mkdir(parents=True, exist_ok=True)
    for s in SERVICES:
        p = construire_pdf(s)
        print(f"RPQS genere : {p.relative_to(RACINE)}")
    print(f"Verite terrain : {ecrire_verite_terrain().relative_to(RACINE)}")
    print(f"Referentiel de pairs : {ecrire_referentiel_sispea().relative_to(RACINE)}")


if __name__ == "__main__":
    main()
