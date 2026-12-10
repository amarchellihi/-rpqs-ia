"""Chaine d'extraction : document -> indicateurs structures et traces.

Principes retenus, qui sont ceux attendus d'un livrable de conseil et non d'une
demonstration :

- schema impose en sortie (JSON), jamais de texte libre a reinterpreter ;
- chaque valeur porte sa page et son extrait justificatif ;
- les valeurs hors plage plausible sont rejetees a la lecture, pas plus tard ;
- aucune valeur n'est inventee : l'absence est une reponse valide et attendue ;
- traitement par lots de pages, avec fusion : la premiere valeur plausible
  trouvee l'emporte, les suivantes sont consignees comme divergences.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from rpqs_ia.backends import Backend, construire_backend
from rpqs_ia.config import seuil
from rpqs_ia.pdf_text import Document, decouper, lire_pdf
from rpqs_ia.schema import INDICATEURS, RPQSExtraction, Traced, json_schema_pour_prompt

SYSTEME = """Tu es un assistant d'extraction documentaire au service d'un bureau d'etudes \
specialise dans les services publics d'eau et d'assainissement.

Tu lis des extraits de rapports annuels sur le prix et la qualite du service (RPQS) et tu en \
extrais les indicateurs reglementaires demandes.

Regles imperatives :
- Tu ne reponds qu'en JSON valide, sans texte autour.
- Tu ne reportes que des valeurs explicitement presentes dans l'extrait fourni. Si un indicateur \
n'y figure pas, tu l'omets. Tu ne calcules rien, tu ne deduis rien, tu n'estimes rien.
- Pour chaque valeur : le nombre converti au format decimal anglo-saxon (point decimal, aucun \
separateur de milliers), le numero de page ou tu l'as lue, et un extrait court copie mot pour mot \
du document.
- Les pourcentages sont rapportes sur 100 (78,4 % devient 78.4), jamais en ratio.
- Attention aux prix : le prix du service d'eau potable seul ne doit pas etre confondu avec la \
facture globale eau + assainissement, ni avec la part assainissement.
- Si une valeur est annoncee "non renseignee", "sans objet" ou illisible, tu omets l'indicateur."""

MODELE_PROMPT = """Indicateurs a extraire (codes de l'observatoire national SISPEA) :
{liste_indicateurs}

Renvoie exactement cette structure JSON :
{{
  "collectivite": "nom du service tel qu'ecrit dans le rapport, ou null",
  "code_sispea": "code du service s'il figure dans l'extrait, sinon null",
  "exercice": annee de l'exercice en nombre, ou null,
  "competence": "eau potable" | "assainissement collectif" | "eau et assainissement" | "inconnue",
  "mode_gestion": "regie" | "delegation" | "mixte" | "inconnu",
  "indicateurs": {{
    "CODE": {{"value": nombre, "page": numero_de_page, "quote": "extrait mot pour mot"}}
  }}
}}

Extrait du rapport {nom_document} :
---
{extrait}
---"""


# Budget de sortie par lot. Les modeles a raisonnement (gpt-oss, Qwen3 en mode
# reflexion) consomment une partie de ce budget avant d'ecrire le JSON : a 2 000
# tokens, gpt-oss-20b etait coupe en plein raisonnement et ne rendait rien.
MAX_TOKENS_SORTIE = 8000


@dataclass
class ResultatExtraction:
    document: str
    backend: str
    extraction: RPQSExtraction
    secondes: float
    divergences: list[dict] = field(default_factory=list)
    rejets: list[dict] = field(default_factory=list)
    echecs_parsing: int = 0

    def resume(self) -> str:
        return (
            f"{self.document} · {self.backend} · "
            f"{len(self.extraction.indicateurs)} indicateurs · "
            f"{len(self.rejets)} rejets · {len(self.divergences)} divergences · "
            f"{self.secondes:.1f} s"
        )


def _json_depuis_texte(texte: str) -> dict | None:
    """Tolere les sorties enrobees de ```json ... ``` ou de bavardage."""
    texte = texte.strip()
    if texte.startswith("```"):
        texte = re.sub(r"^```[a-zA-Z]*\s*", "", texte)
        texte = re.sub(r"\s*```$", "", texte)
    try:
        return json.loads(texte)
    except json.JSONDecodeError:
        pass
    debut, fin = texte.find("{"), texte.rfind("}")
    if debut != -1 and fin > debut:
        try:
            return json.loads(texte[debut : fin + 1])
        except json.JSONDecodeError:
            return None
    return None


def _valeur_plausible(code: str, valeur: float) -> tuple[bool, str]:
    if code not in INDICATEURS:
        return False, "code inconnu du referentiel"
    _, unite, lo, hi = INDICATEURS[code]
    if not isinstance(valeur, (int, float)):
        return False, "valeur non numerique"
    if valeur < lo or valeur > hi:
        return False, f"hors plage plausible [{lo} ; {hi}] {unite}"
    return True, ""


def extraire_document(
    doc: Document,
    backend: Backend,
    codes: list[str] | None = None,
    pages_par_lot: int | None = None,
) -> ResultatExtraction:
    codes = codes or list(INDICATEURS)
    pages_par_lot = pages_par_lot or seuil("extraction", "pages_par_lot")
    extraction = RPQSExtraction()
    divergences: list[dict] = []
    rejets: list[dict] = []
    total_secondes = 0.0
    echecs = 0

    for lot in decouper(doc, pages_par_lot=pages_par_lot):
        extrait = "\n\n".join(f"[page {p.numero}]\n{p.texte}" for p in lot)
        prompt = MODELE_PROMPT.format(
            liste_indicateurs=json_schema_pour_prompt(codes),
            nom_document=doc.nom,
            extrait=extrait,
        )
        reponse = backend.completer(SYSTEME, prompt, max_tokens=MAX_TOKENS_SORTIE)
        total_secondes += reponse.secondes
        charge = _json_depuis_texte(reponse.texte)
        if charge is None:
            echecs += 1
            continue

        for champ in ("collectivite", "code_sispea", "exercice"):
            valeur = charge.get(champ)
            if valeur and getattr(extraction, champ) is None:
                setattr(extraction, champ, valeur)
        for champ in ("competence", "mode_gestion"):
            valeur = charge.get(champ)
            inconnu = "inconnue" if champ == "competence" else "inconnu"
            if valeur and valeur != inconnu and getattr(extraction, champ) == inconnu:
                setattr(extraction, champ, valeur)

        for code, brut in (charge.get("indicateurs") or {}).items():
            if code not in codes:
                continue
            if isinstance(brut, (int, float)):
                brut = {"value": brut}
            if not isinstance(brut, dict):
                continue
            valeur = brut.get("value")
            if valeur is None:
                continue
            try:
                valeur = float(valeur)
            except (TypeError, ValueError):
                rejets.append({"code": code, "valeur": brut.get("value"), "motif": "non convertible"})
                continue
            ok, motif = _valeur_plausible(code, valeur)
            if not ok:
                rejets.append({"code": code, "valeur": valeur, "motif": motif, "page": brut.get("page")})
                continue
            trace = Traced(value=valeur, page=brut.get("page"), quote=(brut.get("quote") or None))
            if code in extraction.indicateurs:
                existante = extraction.indicateurs[code].value
                if existante is not None and abs(existante - valeur) > 1e-6:
                    divergences.append(
                        {
                            "code": code,
                            "retenue": existante,
                            "ecartee": valeur,
                            "page": brut.get("page"),
                        }
                    )
                continue
            extraction.indicateurs[code] = trace

    return ResultatExtraction(
        document=doc.nom,
        backend=str(backend),
        extraction=extraction,
        secondes=total_secondes,
        divergences=divergences,
        rejets=rejets,
        echecs_parsing=echecs,
    )


def extraire_fichier(chemin: str | Path, backend: str | Backend = "regles", **kwargs) -> ResultatExtraction:
    doc = lire_pdf(chemin)
    if doc.probablement_scanne:
        raise ValueError(
            f"{doc.nom} ne contient quasiment pas de couche texte : une etape OCR "
            f"est necessaire avant extraction (ocrmypdf, tesseract)."
        )
    bk = construire_backend(backend) if isinstance(backend, str) else backend
    return extraire_document(doc, bk, **kwargs)
