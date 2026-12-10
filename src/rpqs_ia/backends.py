"""Backends de modeles de langage, derriere une interface unique.

Trois familles, volontairement interchangeables :

- `ollama`   : modele open source execute en local (Qwen, Mistral, Llama...).
               Aucune donnee ne quitte le poste : c'est le mode a privilegier
               sur des documents non encore publies ou des donnees internes.
- `openai`   : toute API compatible OpenAI (y compris un serveur vLLM interne).
- `anthropic`: API Claude, utilisee ici comme point de comparaison "plafond".
- `regles`   : pas de modele du tout, extraction par motifs. Sert de reference
               basse et permet de faire tourner la chaine sans GPU ni cle API.

Comparer local et hebergé sur la meme tache est l'objet de `eval/run_eval.py`.
"""

from __future__ import annotations

import json
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class Reponse:
    texte: str
    modele: str
    secondes: float
    tokens_entree: int | None = None
    tokens_sortie: int | None = None
    meta: dict = field(default_factory=dict)


class Backend(ABC):
    nom: str
    modele: str
    local: bool

    @abstractmethod
    def completer(self, systeme: str, utilisateur: str, max_tokens: int = 2000) -> Reponse: ...

    def __str__(self) -> str:
        return f"{self.nom}:{self.modele}"


class BackendOllama(Backend):
    """Modele open source servi en local par Ollama (http://localhost:11434)."""

    nom = "ollama"
    local = True

    def __init__(self, modele: str = "qwen2.5:7b-instruct", hote: str | None = None, temperature: float = 0.0):
        self.modele = modele
        self.hote = hote or os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        self.temperature = temperature

    def completer(self, systeme: str, utilisateur: str, max_tokens: int = 2000) -> Reponse:
        import requests

        t0 = time.perf_counter()
        r = requests.post(
            f"{self.hote}/api/chat",
            json={
                "model": self.modele,
                "messages": [
                    {"role": "system", "content": systeme},
                    {"role": "user", "content": utilisateur},
                ],
                "stream": False,
                "format": "json",
                "options": {"temperature": self.temperature, "num_predict": max_tokens},
            },
            timeout=600,
        )
        r.raise_for_status()
        data = r.json()
        return Reponse(
            texte=data["message"]["content"],
            modele=self.modele,
            secondes=time.perf_counter() - t0,
            tokens_entree=data.get("prompt_eval_count"),
            tokens_sortie=data.get("eval_count"),
        )


class BackendOpenAICompatible(Backend):
    """API compatible OpenAI : OpenAI, vLLM, LM Studio, serveur interne."""

    nom = "openai"
    local = False

    def __init__(
        self,
        modele: str = "gpt-4o-mini",
        base_url: str | None = None,
        cle: str | None = None,
        temperature: float = 0.0,
    ):
        self.modele = modele
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.cle = cle or os.environ.get("OPENAI_API_KEY", "")
        self.temperature = temperature
        self.local = "localhost" in self.base_url or "127.0.0.1" in self.base_url

    def completer(self, systeme: str, utilisateur: str, max_tokens: int = 2000) -> Reponse:
        import requests

        t0 = time.perf_counter()
        r = requests.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.cle}", "Content-Type": "application/json"},
            json={
                "model": self.modele,
                "messages": [
                    {"role": "system", "content": systeme},
                    {"role": "user", "content": utilisateur},
                ],
                "temperature": self.temperature,
                "max_tokens": max_tokens,
                "response_format": {"type": "json_object"},
            },
            timeout=300,
        )
        r.raise_for_status()
        data = r.json()
        usage = data.get("usage", {})
        return Reponse(
            # content vaut None quand la reponse est coupee : compte comme un echec de parsing
            texte=data["choices"][0]["message"].get("content") or "",
            modele=self.modele,
            secondes=time.perf_counter() - t0,
            tokens_entree=usage.get("prompt_tokens"),
            tokens_sortie=usage.get("completion_tokens"),
        )


class BackendAnthropic(Backend):
    """API Claude. Point de comparaison hebergé."""

    nom = "anthropic"
    local = False

    def __init__(self, modele: str = "claude-sonnet-4-5", cle: str | None = None, temperature: float = 0.0):
        self.modele = modele
        self.cle = cle or os.environ.get("ANTHROPIC_API_KEY", "")
        self.temperature = temperature

    def completer(self, systeme: str, utilisateur: str, max_tokens: int = 2000) -> Reponse:
        import requests

        t0 = time.perf_counter()
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.cle,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": self.modele,
                "system": systeme,
                "max_tokens": max_tokens,
                "temperature": self.temperature,
                "messages": [{"role": "user", "content": utilisateur}],
            },
            timeout=300,
        )
        r.raise_for_status()
        data = r.json()
        usage = data.get("usage", {})
        return Reponse(
            texte="".join(b.get("text", "") for b in data.get("content", [])),
            modele=self.modele,
            secondes=time.perf_counter() - t0,
            tokens_entree=usage.get("input_tokens"),
            tokens_sortie=usage.get("output_tokens"),
        )


class BackendRegles(Backend):
    """Extraction par motifs, sans modele de langage.

    Reference basse indispensable : si un LLM ne fait pas mieux qu'une
    expression reguliere sur un corpus donne, il ne merite pas sa latence.
    """

    nom = "regles"
    modele = "regex"
    local = True

    def completer(self, systeme: str, utilisateur: str, max_tokens: int = 2000) -> Reponse:
        from rpqs_ia.extraction_regles import extraire_par_regles

        t0 = time.perf_counter()
        resultat = extraire_par_regles(utilisateur)
        return Reponse(
            texte=json.dumps(resultat, ensure_ascii=False),
            modele=self.modele,
            secondes=time.perf_counter() - t0,
        )


def construire_backend(spec: str) -> Backend:
    """`ollama:qwen2.5:7b-instruct`, `anthropic:claude-sonnet-4-5`, `regles`..."""
    if ":" not in spec:
        famille, modele = spec, None
    else:
        famille, modele = spec.split(":", 1)
    famille = famille.lower()
    if famille == "ollama":
        return BackendOllama(modele or "qwen2.5:7b-instruct")
    if famille == "openai":
        return BackendOpenAICompatible(modele or "gpt-4o-mini")
    if famille == "openrouter":
        # memes modeles open source qu'en local, servis par OpenRouter (pas de GPU requis)
        bk = BackendOpenAICompatible(
            modele or "mistralai/ministral-8b-2512",
            base_url="https://openrouter.ai/api/v1",
            cle=os.environ.get("OPENROUTER_API_KEY", ""),
        )
        bk.nom = "openrouter"
        return bk
    if famille == "anthropic":
        return BackendAnthropic(modele or "claude-sonnet-4-5")
    if famille == "regles":
        return BackendRegles()
    raise ValueError(f"Backend inconnu : {spec}")
