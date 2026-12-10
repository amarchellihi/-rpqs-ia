"""Evaluation chiffree des backends d'extraction.

Mesure, sur le corpus de RPQS et sa verite terrain :

- rappel      : part des valeurs attendues effectivement retrouvees ;
- precision   : part des valeurs produites qui sont justes ;
- erreurs     : valeur produite differente de la valeur attendue ;
- inventions  : valeur produite pour un indicateur absent du rapport, le defaut
                le plus couteux dans un usage de conseil ;
- citations   : part des valeurs accompagnees d'un extrait justificatif present
                tel quel dans le document source ;
- latence     : secondes par document.

Usage :
    python eval/run_eval.py --backends regles
    python eval/run_eval.py --backends regles ollama:qwen2.5:7b-instruct ollama:mistral:7b
    python eval/run_eval.py --backends regles anthropic:claude-sonnet-4-5 --sortie eval/results
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))

from rpqs_ia.extract import extraire_fichier  # noqa: E402
from rpqs_ia.pdf_text import lire_pdf  # noqa: E402

TOLERANCE_RELATIVE = 0.005  # 0,5 % : absorbe les arrondis d'affichage


@dataclass
class Compteurs:
    attendus: int = 0
    trouves_justes: int = 0
    trouves_faux: int = 0
    manquants: int = 0
    inventions: int = 0
    citations_valides: int = 0
    citations_totales: int = 0
    secondes: float = 0.0
    documents: int = 0
    echecs_parsing: int = 0
    rejets: int = 0
    details: list[dict] = field(default_factory=list)

    @property
    def rappel(self) -> float:
        return self.trouves_justes / self.attendus if self.attendus else 0.0

    @property
    def precision(self) -> float:
        produits = self.trouves_justes + self.trouves_faux + self.inventions
        return self.trouves_justes / produits if produits else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.rappel
        return 2 * p * r / (p + r) if (p + r) else 0.0

    @property
    def taux_citation(self) -> float:
        return self.citations_valides / self.citations_totales if self.citations_totales else 0.0

    @property
    def secondes_par_document(self) -> float:
        return self.secondes / self.documents if self.documents else 0.0


def _normaliser(texte: str) -> str:
    sans_accents = "".join(
        c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn"
    )
    return " ".join(sans_accents.lower().split())


def charger_verite(chemin: Path) -> dict[str, dict[str, float]]:
    verite: dict[str, dict[str, float]] = defaultdict(dict)
    with chemin.open(encoding="utf-8") as fh:
        for ligne in csv.DictReader(fh):
            verite[ligne["fichier"]][ligne["code_indicateur"]] = float(ligne["valeur_attendue"])
    return dict(verite)


def _egales(produite: float, attendue: float) -> bool:
    return abs(produite - attendue) <= max(0.01, abs(attendue) * TOLERANCE_RELATIVE)


def evaluer_backend(backend: str, documents: list[Path], verite: dict[str, dict[str, float]]) -> Compteurs:
    c = Compteurs()
    for chemin in documents:
        attendu = verite.get(chemin.name, {})
        texte_source = _normaliser(lire_pdf(chemin).texte_complet())
        try:
            resultat = extraire_fichier(chemin, backend)
        except Exception as exc:  # un backend indisponible ne doit pas tout arreter
            print(f"  !! {chemin.name} : {type(exc).__name__} — {exc}")
            continue
        c.documents += 1
        c.secondes += resultat.secondes
        c.echecs_parsing += resultat.echecs_parsing
        c.rejets += len(resultat.rejets)
        produit = {
            code: trace for code, trace in resultat.extraction.indicateurs.items() if trace.value is not None
        }
        c.attendus += len(attendu)

        for code, valeur_attendue in attendu.items():
            trace = produit.get(code)
            if trace is None:
                c.manquants += 1
                c.details.append(
                    {"document": chemin.name, "code": code, "statut": "manquant",
                     "attendu": valeur_attendue, "produit": None}
                )
            elif _egales(trace.value, valeur_attendue):
                c.trouves_justes += 1
            else:
                c.trouves_faux += 1
                c.details.append(
                    {"document": chemin.name, "code": code, "statut": "faux",
                     "attendu": valeur_attendue, "produit": trace.value}
                )

        for code, trace in produit.items():
            if code not in attendu:
                c.inventions += 1
                c.details.append(
                    {"document": chemin.name, "code": code, "statut": "invention",
                     "attendu": None, "produit": trace.value}
                )
            if trace.quote:
                c.citations_totales += 1
                if _normaliser(trace.quote)[:60] in texte_source:
                    c.citations_valides += 1
    return c


def vers_dict(c: Compteurs, mesure_le: str) -> dict:
    return {
        "rappel": round(c.rappel, 4),
        "precision": round(c.precision, 4),
        "f1": round(c.f1, 4),
        "attendus": c.attendus,
        "justes": c.trouves_justes,
        "faux": c.trouves_faux,
        "manquants": c.manquants,
        "inventions": c.inventions,
        "taux_citation": round(c.taux_citation, 4),
        "secondes_par_document": round(c.secondes_par_document, 3),
        "echecs_parsing": c.echecs_parsing,
        "rejets_bornes": c.rejets,
        "mesure_le": mesure_le,
    }


def fusionner(anciens: dict, nouveaux: dict) -> dict:
    """Conserve les moteurs mesures lors des passages precedents.

    Sans cette fusion, evaluer un seul moteur effacerait du fichier de
    resultats tous les autres : le tableau publie ne correspondrait plus a ce
    que le depot contient. Un moteur re-mesure est remplace par sa valeur la
    plus recente.
    """
    fusion = dict(anciens)
    fusion.update(nouveaux)
    return fusion


def tableau_markdown(resultats: dict[str, dict]) -> str:
    lignes = [
        "| Moteur | Rappel | Precision | F1 | Erreurs | Inventions | Citations verifiees | s/doc | Mesure le |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for nom, r in sorted(resultats.items(), key=lambda kv: -kv[1]["f1"]):
        lignes.append(
            f"| `{nom}` | {r['rappel']:.1%} | {r['precision']:.1%} | {r['f1']:.1%} | "
            f"{r['faux']} | {r['inventions']} | {r['taux_citation']:.0%} | "
            f"{r['secondes_par_document']:.1f} | {r.get('mesure_le', '?')} |"
        )
    return "\n".join(lignes)


def main() -> int:
    p = argparse.ArgumentParser(description="Evalue un ou plusieurs backends d'extraction RPQS.")
    p.add_argument("--backends", nargs="+", default=["regles"])
    p.add_argument("--corpus", default=str(RACINE / "data" / "samples"))
    p.add_argument("--verite", default=str(RACINE / "data" / "referentiel" / "verite_terrain.csv"))
    p.add_argument("--sortie", default=str(RACINE / "eval" / "results"))
    p.add_argument(
        "--remplacer",
        action="store_true",
        help="repart de zero au lieu de completer les resultats deja mesures",
    )
    args = p.parse_args()

    cible = Path(args.corpus)
    documents = sorted(cible.glob("*.pdf")) if cible.is_dir() else sorted(
        Path(".").glob(args.corpus)
    )
    if not documents:
        print(f"Aucun PDF dans {args.corpus} — lancer d'abord : python -m rpqs_ia.make_samples")
        return 1
    verite = charger_verite(Path(args.verite))
    print(f"{len(documents)} documents, {sum(len(v) for v in verite.values())} valeurs attendues\n")

    resultats: dict[str, Compteurs] = {}
    for backend in args.backends:
        print(f"→ {backend}")
        c = evaluer_backend(backend, documents, verite)
        resultats[backend] = c
        print(
            f"   rappel {c.rappel:.1%} · precision {c.precision:.1%} · "
            f"erreurs {c.trouves_faux} · inventions {c.inventions} · "
            f"{c.secondes_par_document:.1f} s/doc\n"
        )

    dossier = Path(args.sortie)
    dossier.mkdir(parents=True, exist_ok=True)
    aujourdhui = date.today().isoformat()

    anciens: dict = {}
    chemin_json = dossier / "benchmark.json"
    if chemin_json.exists() and not args.remplacer:
        try:
            anciens = json.loads(chemin_json.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            print(f"  !! {chemin_json} illisible, il sera remplace")
    nouveaux = {nom: vers_dict(c, aujourdhui) for nom, c in resultats.items()}
    fusion = fusionner(anciens, nouveaux)
    conserves = [nom for nom in fusion if nom not in nouveaux]
    if conserves:
        print(f"Moteurs conserves d'un passage precedent : {', '.join(conserves)}")

    tableau = tableau_markdown(fusion)
    (dossier / "benchmark.md").write_text(
        f"# Benchmark d'extraction RPQS\n\n"
        f"*{len(documents)} documents · "
        f"{sum(len(v) for v in verite.values())} valeurs attendues*\n\n{tableau}\n\n"
        f"Rappel : part des valeurs attendues retrouvees. Precision : part des valeurs produites "
        f"qui sont justes. Inventions : valeurs produites pour un indicateur absent du rapport.\n\n"
        f"Chaque ligne vient d'un passage distinct, a la date indiquee : relancer l'evaluation sur "
        f"un seul moteur met sa ligne a jour et laisse les autres en place (`--remplacer` repart "
        f"de zero).\n",
        encoding="utf-8",
    )
    chemin_json.write_text(json.dumps(fusion, ensure_ascii=False, indent=2), encoding="utf-8")
    with (dossier / "erreurs.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["backend", "document", "code", "statut", "attendu", "produit"])
        for nom, c in resultats.items():
            for d in c.details:
                w.writerow([nom, d["document"], d["code"], d["statut"], d["attendu"], d["produit"]])

    print(tableau)
    print(f"\nResultats ecrits dans {dossier}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
