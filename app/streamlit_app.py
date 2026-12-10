"""Demonstrateur : depot d'un RPQS, extraction, controles, fiche de diagnostic.

    streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))

from rpqs_ia.benchmark import positionner  # noqa: E402
from rpqs_ia.extract import extraire_fichier  # noqa: E402
from rpqs_ia.rapport import fiche_markdown  # noqa: E402
from rpqs_ia.referentiel import Referentiel  # noqa: E402
from rpqs_ia.schema import INDICATEURS  # noqa: E402
from rpqs_ia.validation import controler_tout  # noqa: E402

st.set_page_config(page_title="Diagnostic RPQS", page_icon="💧", layout="wide")

COULEUR = {"bloquant": "#b3261e", "a_verifier": "#c47f17", "information": "#4a7c59"}


@st.cache_resource
def charger_referentiel() -> Referentiel:
    return Referentiel.depuis_csv()


def fr(valeur: float, decimales: int = 2) -> str:
    return f"{valeur:,.{decimales}f}".replace(",", " ").replace(".", ",")


st.title("Diagnostic automatise d'un RPQS")
st.caption(
    "Rapport annuel sur le prix et la qualite du service d'eau potable ou d'assainissement : "
    "extraction des indicateurs reglementaires, controles de coherence, conformite au decret "
    "fuites et positionnement face aux services comparables."
)

with st.sidebar:
    st.header("Parametres")
    famille = st.selectbox(
        "Moteur d'extraction",
        ["regles", "ollama", "openai", "anthropic"],
        help="« regles » n'utilise aucun modele : reference basse, sans GPU ni cle API.",
    )
    if famille == "ollama":
        modele = st.text_input("Modele local", "qwen2.5:7b-instruct")
        backend = f"ollama:{modele}"
        st.caption("Le document ne quitte pas le poste.")
    elif famille == "openai":
        backend = f"openai:{st.text_input('Modele', 'gpt-4o-mini')}"
        st.caption("Necessite OPENAI_API_KEY dans l'environnement.")
    elif famille == "anthropic":
        backend = f"anthropic:{st.text_input('Modele', 'claude-sonnet-4-5')}"
        st.caption("Necessite ANTHROPIC_API_KEY dans l'environnement.")
    else:
        backend = "regles"

    st.divider()
    exemples = sorted((RACINE / "data" / "samples").glob("*.pdf"))
    exemple = st.selectbox(
        "Ou utiliser un RPQS de demonstration",
        ["—"] + [p.name for p in exemples],
    )

depot = st.file_uploader("Deposer un RPQS au format PDF", type=["pdf"])

chemin: Path | None = None
if depot is not None:
    tmp = Path(tempfile.mkdtemp()) / depot.name
    tmp.write_bytes(depot.read())
    chemin = tmp
elif exemple != "—":
    chemin = RACINE / "data" / "samples" / exemple

if chemin is None:
    st.info("Deposer un rapport, ou choisir un exemple dans le panneau de gauche.")
    st.stop()

with st.spinner(f"Extraction en cours ({backend})…"):
    try:
        resultat = extraire_fichier(chemin, backend)
    except Exception as exc:
        st.error(f"{type(exc).__name__} : {exc}")
        st.stop()

ex = resultat.extraction
ref = charger_referentiel()
ligne = ref.trouver(code_sispea=ex.code_sispea, exercice=ex.exercice) or ref.trouver(
    nom=ex.collectivite or "", exercice=ex.exercice
)
constats = controler_tout(ex, ligne)
positions, pairs = positionner(ex, ref)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Indicateurs extraits", len(ex.indicateurs))
c2.metric("Points bloquants", sum(1 for c in constats if c.gravite == "bloquant"))
c3.metric("A verifier", sum(1 for c in constats if c.gravite == "a_verifier"))
c4.metric("Duree d'extraction", f"{resultat.secondes:.1f} s")

st.subheader(ex.collectivite or chemin.name)
st.write(
    f"Exercice {ex.exercice or '?'} · competence {ex.competence} · gestion {ex.mode_gestion}"
    + (f" · code SISPEA {ex.code_sispea}" if ex.code_sispea else "")
)

onglets = st.tabs(["Controles", "Indicateurs", "Positionnement", "Fiche"])

with onglets[0]:
    if not constats:
        st.success("Aucun controle declenche.")
    for c in constats:
        st.markdown(
            f"<div style='border-left:4px solid {COULEUR[c.gravite]};padding:.35rem .6rem;"
            f"margin:.35rem 0'><strong>{c.code}</strong> — {c.message}</div>",
            unsafe_allow_html=True,
        )
    if resultat.rejets:
        st.warning("Valeurs rejetees a la lecture (hors plage plausible) :")
        st.dataframe(pd.DataFrame(resultat.rejets), use_container_width=True, hide_index=True)
    if resultat.divergences:
        st.info("Valeurs divergentes entre deux passages sur le document :")
        st.dataframe(pd.DataFrame(resultat.divergences), use_container_width=True, hide_index=True)

with onglets[1]:
    rangs = []
    for code, trace in sorted(ex.indicateurs.items()):
        if code not in INDICATEURS or trace.value is None:
            continue
        libelle, unite, _, _ = INDICATEURS[code]
        rangs.append(
            {
                "Code": code,
                "Indicateur": libelle,
                "Valeur": fr(trace.value, 0 if abs(trace.value) >= 1000 else 2),
                "Unite": unite,
                "Page": trace.page or "—",
                "Extrait justificatif": (trace.quote or "")[:160],
            }
        )
    st.dataframe(pd.DataFrame(rangs), use_container_width=True, hide_index=True)
    manquants = [c for c in INDICATEURS if c not in ex.indicateurs]
    if manquants:
        st.caption(f"Non trouves dans le rapport : {', '.join(manquants)}")

with onglets[2]:
    if not positions:
        st.info("Positionnement indisponible : population desservie ou indicateurs cles absents.")
    else:
        st.caption(f"{len(pairs)} services comparables retenus (taille, mode de gestion).")
        donnees = pd.DataFrame(
            [
                {
                    "Indicateur": p.libelle,
                    "Service": p.valeur,
                    "Mediane des pairs": round(p.mediane_pairs, 2),
                    "Percentile": round(p.percentile),
                    "Lecture": p.appreciation,
                }
                for p in sorted(positions, key=lambda x: x.percentile)
            ]
        )
        st.dataframe(donnees, use_container_width=True, hide_index=True)
        st.bar_chart(donnees.set_index("Indicateur")["Percentile"], height=260)

with onglets[3]:
    markdown = fiche_markdown(
        ex,
        constats,
        positions,
        nom_document=resultat.document,
        backend=resultat.backend,
        effectif_pairs=len(pairs),
    )
    st.markdown(markdown)
    st.download_button(
        "Telecharger la fiche (Markdown)",
        data=markdown,
        file_name=f"fiche_{chemin.stem}.md",
        mime="text/markdown",
    )
