"""Tests de la chaine : controles metier, formats, robustesse du parsing."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))

from rpqs_ia.extract import _json_depuis_texte, extraire_fichier  # noqa: E402
from rpqs_ia.extraction_regles import _vers_float  # noqa: E402
from rpqs_ia.referentiel import Referentiel  # noqa: E402
from rpqs_ia.schema import RPQSExtraction, Traced  # noqa: E402
from rpqs_ia.validation import (  # noqa: E402
    controler_decret_fuites,
    controler_rendement_vs_volumes,
    controler_tout,
    indice_lineaire_consommation,
    rendement_seuil,
)

CORPUS = sorted((RACINE / "data" / "samples").glob("*.pdf"))


def _ex(**indicateurs) -> RPQSExtraction:
    return RPQSExtraction(
        indicateurs={code: Traced(value=valeur) for code, valeur in indicateurs.items()}
    )


# --- Conversion des nombres a la francaise ---------------------------------


@pytest.mark.parametrize(
    "brut,attendu",
    [
        ("78,4", 78.4),
        ("1 260 000", 1260000.0),
        ("0,0045", 0.0045),
        ("2,31", 2.31),
        ("120", 120.0),
        ("pas un nombre", None),
    ],
)
def test_conversion_nombres(brut, attendu):
    assert _vers_float(brut) == attendu


# --- Tolerance du parsing JSON --------------------------------------------


def test_json_entoure_de_balises():
    assert _json_depuis_texte('```json\n{"a": 1}\n```') == {"a": 1}


def test_json_avec_bavardage():
    assert _json_depuis_texte('Voici le resultat : {"a": 1} merci') == {"a": 1}


def test_json_invalide():
    assert _json_depuis_texte("desole, je ne peux pas") is None


# --- Decret n° 2012-97 : rendement seuil ----------------------------------


def test_rendement_seuil_plafonne_a_85():
    # ILC eleve (zone dense) : le seuil est plafonne par le terme de 85
    assert rendement_seuil(200.0) == 85.0


def test_rendement_seuil_rural():
    # ILC de 10 m3/km/j : 65 + 10/5 = 67
    assert rendement_seuil(10.0) == pytest.approx(67.0)


def test_ilc_calcul():
    ex = _ex(**{"VP.077": 365_000, "LIN.RESEAU": 100.0})
    assert indice_lineaire_consommation(ex) == pytest.approx(10.0)


def test_ilc_incalculable_sans_lineaire():
    assert indice_lineaire_consommation(_ex(**{"VP.077": 365_000})) is None


def test_decret_fuites_non_conforme():
    ex = _ex(**{"P104.3": 60.0, "VP.077": 365_000, "LIN.RESEAU": 100.0})
    constats = controler_decret_fuites(ex)
    assert constats[0].gravite == "bloquant"
    assert "plan d'actions" in constats[0].message


def test_decret_fuites_conforme():
    ex = _ex(**{"P104.3": 88.0, "VP.077": 365_000, "LIN.RESEAU": 100.0})
    assert controler_decret_fuites(ex)[0].gravite == "information"


# --- Coherence interne -----------------------------------------------------


def test_rendement_coherent_avec_les_volumes():
    ex = _ex(**{"P104.3": 80.0, "VP.056": 1_000_000, "VP.077": 800_000})
    assert controler_rendement_vs_volumes(ex)[0].gravite == "information"


def test_rendement_incoherent_avec_les_volumes():
    ex = _ex(**{"P104.3": 92.0, "VP.056": 1_000_000, "VP.077": 700_000})
    constat = controler_rendement_vs_volumes(ex)[0]
    assert constat.gravite == "a_verifier"
    assert "70,0" in constat.message


def test_valeur_hors_bornes_signalee():
    ex = RPQSExtraction(indicateurs={"P104.3": Traced(value=180.0)})
    assert any(c.code == "BORNE" for c in controler_tout(ex))


# --- Chaine complete sur le corpus ----------------------------------------


@pytest.mark.skipif(not CORPUS, reason="corpus absent : lancer rpqs_ia.make_samples")
def test_extraction_corpus_sans_valeur_aberrante():
    """Aucune valeur retenue ne doit sortir des plages metier."""
    for chemin in CORPUS:
        resultat = extraire_fichier(chemin, "regles")
        assert resultat.extraction.indicateurs, f"{chemin.name} : aucune extraction"
        assert not [c for c in controler_tout(resultat.extraction) if c.code == "BORNE"]


@pytest.mark.skipif(not CORPUS, reason="corpus absent")
def test_chaque_valeur_porte_sa_page():
    for chemin in CORPUS:
        resultat = extraire_fichier(chemin, "regles")
        for code, trace in resultat.extraction.indicateurs.items():
            assert trace.page is not None, f"{chemin.name} : {code} sans page"


@pytest.mark.skipif(not CORPUS, reason="corpus absent")
def test_citations_presentes_dans_le_document():
    """Un extrait justificatif inventé invaliderait toute la tracabilite."""
    from rpqs_ia.pdf_text import lire_pdf

    for chemin in CORPUS[:2]:
        source = " ".join(lire_pdf(chemin).texte_complet().split()).lower()
        resultat = extraire_fichier(chemin, "regles")
        for code, trace in resultat.extraction.indicateurs.items():
            if not trace.quote:
                continue
            extrait = " ".join(trace.quote.split()).lower()[:40]
            assert extrait in source, f"{chemin.name} : citation introuvable pour {code}"


# --- Referentiel et selection de pairs ------------------------------------


def test_selection_de_pairs_respecte_un_effectif_minimal():
    ref = Referentiel.depuis_csv()
    pairs = ref.pairs(population=3000, mode_gestion="regie")
    assert len(pairs) >= 12


def test_pairs_exclut_le_service_etudie():
    ref = Referentiel.depuis_csv()
    code = ref.lignes[0]["code_sispea"]
    pop = float(ref.lignes[0]["population_desservie"])
    pairs = ref.pairs(population=pop, exclure_code=code)
    assert all(l["code_sispea"] != code for l in pairs)
