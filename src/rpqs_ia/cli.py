"""Interface en ligne de commande.

    python -m rpqs_ia fiche data/samples/RPQS_cc-val-azergues_2024.pdf
    python -m rpqs_ia fiche data/samples/*.pdf --backend ollama:qwen2.5:7b-instruct
    python -m rpqs_ia extraire data/samples/RPQS_sivom-haute-vallee_2024.pdf --json
"""

from __future__ import annotations

import argparse
import glob
import json
import re
import sys
from pathlib import Path

from rpqs_ia.benchmark import positionner
from rpqs_ia.extract import extraire_fichier
from rpqs_ia.rapport import ecrire_fiche, fiche_markdown
from rpqs_ia.referentiel import Referentiel
from rpqs_ia.validation import controler_tout


def _etendre(motifs: list[str]) -> list[str]:
    """Etend les motifs de fichiers (*.pdf) cote programme.

    PowerShell et cmd.exe ne developpent pas les jokers : l'argument arrive tel
    quel. On s'en occupe ici pour que la meme commande marche sous Windows,
    macOS et Linux.
    """
    fichiers: list[str] = []
    for motif in motifs:
        if any(c in motif for c in "*?["):
            trouves = sorted(glob.glob(motif, recursive=True))
            if not trouves:
                raise SystemExit(f"Aucun fichier ne correspond a : {motif}")
            fichiers.extend(trouves)
        else:
            if not Path(motif).exists():
                raise SystemExit(f"Fichier introuvable : {motif}")
            fichiers.append(motif)
    if not fichiers:
        raise SystemExit("Aucun fichier a traiter.")
    return fichiers


def _slug(nom: str) -> str:
    base = Path(nom).stem.lower()
    return re.sub(r"[^a-z0-9]+", "-", base).strip("-")


def commande_extraire(args: argparse.Namespace) -> int:
    for chemin in _etendre(args.fichiers):
        resultat = extraire_fichier(chemin, args.backend)
        if args.json:
            print(
                json.dumps(
                    {
                        "document": resultat.document,
                        "backend": resultat.backend,
                        "secondes": round(resultat.secondes, 2),
                        "extraction": resultat.extraction.model_dump(),
                        "rejets": resultat.rejets,
                        "divergences": resultat.divergences,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            print(resultat.resume())
            for code, trace in sorted(resultat.extraction.indicateurs.items()):
                page = f"p.{trace.page}" if trace.page else "page ?"
                print(f"  {code:<11} {trace.value:>14}   {page}")
            for rejet in resultat.rejets:
                print(f"  rejet {rejet['code']} = {rejet['valeur']} ({rejet['motif']})")
    return 0


def commande_fiche(args: argparse.Namespace) -> int:
    ref = Referentiel.depuis_csv(args.referentiel)
    for chemin in _etendre(args.fichiers):
        resultat = extraire_fichier(chemin, args.backend)
        ex = resultat.extraction
        ligne = ref.trouver(code_sispea=ex.code_sispea, exercice=ex.exercice) or ref.trouver(
            nom=ex.collectivite or "", exercice=ex.exercice
        )
        constats = controler_tout(ex, ligne)
        positions, pairs = positionner(ex, ref)
        markdown = fiche_markdown(
            ex,
            constats,
            positions,
            nom_document=resultat.document,
            backend=resultat.backend,
            effectif_pairs=len(pairs),
        )
        titre = ex.collectivite or resultat.document
        md, htm = ecrire_fiche(markdown, titre, args.sortie, _slug(resultat.document))
        bloquants = sum(1 for c in constats if c.gravite == "bloquant")
        a_verifier = sum(1 for c in constats if c.gravite == "a_verifier")
        print(
            f"{resultat.document} → {md} ({len(ex.indicateurs)} indicateurs, "
            f"{bloquants} bloquant(s), {a_verifier} a verifier, {len(pairs)} pairs)"
        )
        if args.html:
            print(f"    {htm}")
    return 0


def construire_parseur() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="rpqs_ia",
        description="Extraction documentaire et diagnostic des rapports annuels sur le prix "
        "et la qualite des services d'eau (RPQS).",
    )
    p.add_argument(
        "--backend",
        default="regles",
        help="regles | ollama:MODELE | openai:MODELE | anthropic:MODELE (defaut : regles)",
    )
    sous = p.add_subparsers(dest="commande", required=True)

    pe = sous.add_parser("extraire", help="extraire les indicateurs et les afficher")
    pe.add_argument("fichiers", nargs="+")
    pe.add_argument("--json", action="store_true", help="sortie JSON complete")
    pe.set_defaults(fonction=commande_extraire)

    pf = sous.add_parser("fiche", help="produire la fiche de diagnostic")
    pf.add_argument("fichiers", nargs="+")
    pf.add_argument("--sortie", default="out", help="dossier de sortie (defaut : out)")
    pf.add_argument("--referentiel", default=None, help="CSV de services comparables")
    pf.add_argument("--html", action="store_true", help="afficher aussi le chemin HTML")
    pf.set_defaults(fonction=commande_fiche)
    return p


def main(argv: list[str] | None = None) -> int:
    args = construire_parseur().parse_args(argv)
    return args.fonction(args)


if __name__ == "__main__":
    sys.exit(main())
