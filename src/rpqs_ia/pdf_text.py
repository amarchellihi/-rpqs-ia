"""Lecture des RPQS : PDF -> texte pagine, avec detection des documents scannes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pdfplumber


@dataclass
class Page:
    numero: int  # 1-indexe
    texte: str

    @property
    def est_vide(self) -> bool:
        return len(self.texte.strip()) < 40


@dataclass
class Document:
    chemin: Path
    pages: list[Page]

    @property
    def nom(self) -> str:
        return self.chemin.name

    @property
    def probablement_scanne(self) -> bool:
        """Un RPQS scanne sans couche texte exige une etape OCR prealable."""
        if not self.pages:
            return True
        vides = sum(1 for p in self.pages if p.est_vide)
        return vides / len(self.pages) > 0.6

    def texte_complet(self) -> str:
        return "\n\n".join(f"[page {p.numero}]\n{p.texte}" for p in self.pages)

    def extrait_pagine(self, pages: list[int] | None = None) -> str:
        choisies = [p for p in self.pages if pages is None or p.numero in pages]
        return "\n\n".join(f"[page {p.numero}]\n{p.texte}" for p in choisies)


def lire_pdf(chemin: str | Path) -> Document:
    chemin = Path(chemin)
    pages: list[Page] = []
    with pdfplumber.open(str(chemin)) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            texte = page.extract_text() or ""
            # Les indicateurs sont souvent dans des tableaux : on les ajoute en
            # representation lineaire pour que le modele les voie meme quand
            # l'extraction de texte brut melange les colonnes.
            for tableau in page.extract_tables() or []:
                for ligne in tableau:
                    cellules = [c.replace("\n", " ").strip() for c in ligne if c]
                    if cellules:
                        texte += "\n" + " | ".join(cellules)
            pages.append(Page(numero=i, texte=texte))
    return Document(chemin=chemin, pages=pages)


def decouper(doc: Document, pages_par_lot: int = 4) -> list[list[Page]]:
    """Decoupe le document en lots de pages, pour tenir dans la fenetre du modele."""
    utiles = [p for p in doc.pages if not p.est_vide]
    return [utiles[i : i + pages_par_lot] for i in range(0, len(utiles), pages_par_lot)]
