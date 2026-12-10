# Diagnostic automatisé des RPQS des services d'eau

Extraction documentaire, contrôles de fiabilité et conformité réglementaire sur les
**rapports annuels sur le prix et la qualité du service** (RPQS) d'eau potable et
d'assainissement, avec comparaison de modèles de langage open source.

---

## Le problème

Chaque collectivité compétente en eau ou en assainissement publie chaque année un RPQS :
un PDF de quelques dizaines de pages contenant les indicateurs fixés par l'arrêté du
2 mai 2007 (prix au m³, rendement du réseau, indice de connaissance patrimoniale,
conformité sanitaire…).

Pour un bureau d'études, exploiter ces rapports pose trois difficultés :

1. **La forme varie d'un rapport à l'autre.** Tableau normalisé pour les uns, texte
   courant pour les autres, parfois un chiffre en note de bas de page. Un même
   indicateur ne se lit jamais au même endroit.
2. **Les chiffres ne sont pas fiables par défaut.** Erreurs de saisie, périmètres de
   volumes incohérents, écarts avec ce qui a été déclaré à l'observatoire national.
3. **La lecture est longue et répétitive.** Une dizaine de rapports à dépouiller
   représente une journée de travail qui n'a aucune valeur ajoutée intellectuelle.

C'est exactement le genre d'**irritant métier** qu'un outil doit absorber : une tâche
longue, répétitive, sur des données difficiles à exploiter.

## Ce que fait l'outil

```
RPQS (PDF)  →  extraction tracée  →  contrôles  →  fiche de diagnostic
                 (LLM open source)    (cohérence +       (synthèse, alertes,
                                       réglementation)    positionnement, questions)
```

**1. Extraction tracée.** Le document est découpé en lots de pages et soumis à un modèle
de langage avec un schéma de sortie imposé. Chaque valeur revient avec son **numéro de
page** et un **extrait justificatif copié mot pour mot**. Sans cette traçabilité, un
chiffre produit par un modèle n'est pas utilisable dans un livrable.

**2. Contrôles indépendants du modèle.** Trois familles :

- *cohérence interne* : le rendement déclaré est recalculé à partir des volumes ; un
  indice linéaire de volumes non comptés inférieur à l'indice de pertes est signalé comme
  impossible ; chaque valeur est bornée à sa plage métier ;
- *conformité réglementaire* : le **rendement seuil du décret n° 2012-97 du 27 janvier
  2012** (dit décret « fuites ») est recalculé à partir de l'indice linéaire de
  consommation. En dessous de ce seuil, la collectivité doit produire un plan d'actions de
  réduction des pertes : l'outil le signale comme point bloquant ;
- *cohérence externe* : confrontation à la valeur déclarée à l'observatoire national
  (SISPEA) pour le même service et le même exercice.

**3. Fiche de diagnostic.** Une note de deux pages : synthèse en tête, points bloquants,
tableau des indicateurs avec leur page d'origine, positionnement face à des services
comparables (taille, mode de gestion) et **questions à instruire en entretien** avec le
service. C'est la forme sous laquelle un consultant peut réellement s'en servir.

## Démarrage

```bash
pip install -r requirements.txt

# 1. générer le corpus de démonstration (6 RPQS + référentiel de pairs)
PYTHONPATH=src python -m rpqs_ia.make_samples

# 2. produire les fiches de diagnostic, sans aucun modèle de langage
PYTHONPATH=src python -m rpqs_ia fiche "data/samples/*.pdf"

# 3a. avec un modèle open source en local (Ollama)
ollama pull ministral-3:8b
PYTHONPATH=src python -m rpqs_ia fiche "data/samples/*.pdf" --backend ollama:ministral-3:8b

# 3b. ou les mêmes modèles servis par OpenRouter, sans GPU (clé OPENROUTER_API_KEY)
PYTHONPATH=src python -m rpqs_ia fiche "data/samples/*.pdf" --backend openrouter:mistralai/ministral-8b-2512

# 4. démonstrateur
streamlit run app/streamlit_app.py
```

Les jokers sont entre guillemets et développés par le programme : PowerShell et cmd.exe
ne le font pas eux-mêmes. Sous Windows, `demarrer.ps1` enchaîne les quatre étapes.

## Résultats mesurés

`eval/run_eval.py` mesure chaque moteur d'extraction sur le corpus et sa vérité terrain :
rappel, précision, **inventions** (valeur produite pour un indicateur absent du rapport,
le défaut le plus coûteux), part des citations effectivement retrouvées dans le document
source, et latence.

```bash
# en local, via Ollama
python eval/run_eval.py --backends regles ollama:ministral-3:8b

# ou via OpenRouter, sans GPU
python eval/run_eval.py --backends regles openrouter:mistralai/ministral-8b-2512 \
    openrouter:openai/gpt-oss-20b openrouter:qwen/qwen3-30b-a3b-instruct-2507
```

6 rapports, 88 valeurs attendues, un passage par modèle (décembre 2026) :

| Moteur | Rappel | Précision | F1 | Erreurs | Inventions | Citations vérifiées | s/doc |
|---|---:|---:|---:|---:|---:|---:|---:|
| Ministral 8B (Mistral), via API | 100 % | 100 % | 100 % | 0 | 0 | 100 % | 10,5 |
| Ministral 3 8B, **en local** (Ollama, RTX 4060 8 Go) | 98,9 % | 98,9 % | 98,9 % | 1 | 0 | 100 % | 53,3 |
| gpt-oss-20b | 93,2 % | 100 % | 96,5 % | 0 | 0 | 100 % | 13,0 |
| Qwen3 30B-A3B Instruct | 100 % | 87,1 % | 93,1 % | 0 | **13** | 88 % | 23,4 |
| `regles` (sans LLM) | 81,8 % | 80,0 % | 80,9 % | 16 | 2 | 100 % | 0,0 |

Tous ces modèles sont open source. Ministral 8B a été mesuré deux fois : en local sur une
carte grand public, et via OpenRouter pour comparer. Ce qu'il faut en retenir :

- **La référence sans IA est la barre à franchir.** Les expressions régulières tiennent
  sur les rapports bien formés et décrochent sur le texte courant, où elles confondent des
  indicateurs voisins (16 valeurs fausses). Tous les modèles la dépassent nettement.
- **Le plus gros modèle n'est pas le meilleur.** Qwen3 30B retrouve tout, mais il remplit
  13 indicateurs absents du rapport, souvent avec la valeur 0, malgré la consigne
  explicite de les omettre. Dans un livrable, une valeur inventée coûte plus cher qu'une
  valeur manquante : c'est le critère qui départage les modèles.
- **gpt-oss-20b ne se trompe jamais mais oublie** : ses 6 valeurs manquantes viennent
  toutes d'un même rapport. C'est un modèle à raisonnement : avec un budget de sortie de
  2 000 tokens, il était coupé avant d'écrire sa réponse ; le budget est passé à 8 000
  (`extract.MAX_TOKENS_SORTIE`).
- **Le local tient la comparaison.** La version quantifiée servie par Ollama sur une carte
  de 8 Go perd une valeur sur 88 face au modèle non quantifié appelé par API, sans jamais
  rien inventer. Son unique erreur est une troncature (1,1 au lieu de 1,14 pour le taux de
  renouvellement), pas une confusion d'indicateur. Le prix à payer est la vitesse : 53 s
  par rapport contre 10,5 s par API. Pour un traitement par lots lancé en arrière-plan, le
  calcul penche vers le local, qui est gratuit et garde les documents sur le poste.
- **Les contrôles vérifient aussi l'extraction.** Sur un des rapports, la valeur
  inventée par les règles pour l'indice linéaire des volumes non comptés est **rattrapée
  par le contrôle de cohérence**, qui la déclare impossible par construction.

Ces chiffres valent pour un corpus synthétique de six rapports (voir les limites) : ils
classent les moteurs entre eux, ils ne prédisent pas le taux de réussite sur de vrais
RPQS, plus hétérogènes. Relancer l'évaluation écrit le détail de chaque écart, ligne par
ligne, dans `eval/results/erreurs.csv`.

Deux exemples de sorties sont dans [`docs/exemples/`](docs/exemples/).

## Architecture

```
src/rpqs_ia/
  schema.py             référentiel des indicateurs SISPEA + schéma de sortie tracé
  pdf_text.py           PDF → texte paginé, tableaux linéarisés, détection des scans
  backends.py           ollama / openrouter / openai / anthropic / regles, une interface unique
  extraction_regles.py  extraction par motifs : la référence basse du benchmark
  extract.py            prompt, parsing tolérant, bornage, fusion des lots de pages
  validation.py         cohérence interne, décret fuites, confrontation SISPEA
  referentiel.py        export SISPEA local + client API Hub'Eau
  benchmark.py          sélection de pairs et percentiles
  rapport.py            fiche de diagnostic (Markdown + HTML autonome)
  cli.py                `python -m rpqs_ia extraire|fiche`
app/streamlit_app.py    démonstrateur
eval/run_eval.py        benchmark des moteurs d'extraction
config/regles.yaml      seuils relevant d'un choix de cabinet
tests/                  23 tests : conversions, contrôles métier, traçabilité
```

## Choix de conception

**Le local d'abord.** Le backend de référence pour les modèles est Ollama : le document
ne quitte pas le poste. Des rapports non encore présentés en conseil communautaire, ou des
données internes, n'ont pas à transiter vers une API tierce. Les modèles retenus sont
open source pour cette raison ; les API hébergées servent de point de comparaison ou de
solution de repli sans GPU, pas de socle.

**Aucune valeur inventée.** Le prompt interdit explicitement de calculer, déduire ou
estimer : l'absence d'un indicateur est une réponse valide et attendue. Toute valeur hors
plage métier est rejetée à la lecture et consignée, jamais corrigée en silence.

**Les seuils réglementaires ne sont pas paramétrables.** Ceux du décret 2012-97 sont en
dur dans le code, commentés et sourcés. Seuls les seuils relevant d'un arbitrage de
cabinet (tolérance d'écart, plancher d'alerte sur la connaissance patrimoniale, critères
de comparabilité) sont dans `config/regles.yaml`.

**Une référence basse sans IA.** Comparer un modèle à rien du tout ne dit pas s'il est
utile. Le comparer à quarante lignes d'expressions régulières, oui.

## Limites assumées

- **Le corpus est synthétique.** Les vrais RPQS sont publics mais hétérogènes et non
  redistribuables tels quels dans un dépôt. Les six rapports de `data/samples/` sont
  générés par `rpqs_ia.make_samples`, qui reproduit volontairement les difficultés
  rencontrées à l'extraction (trois mises en page, virgule décimale, unité collée au
  nombre, indicateurs absents, prix global placé à côté du prix eau seule). La vérité
  terrain est connue, ce qui permet de **mesurer** l'extraction plutôt que de la montrer.
- **Un seul passage par modèle.** Les modèles servis par API ne sont pas parfaitement
  déterministes, même à température nulle : un écart d'une ou deux valeurs entre deux
  passages n'est pas significatif sur un corpus de cette taille.
- **Le référentiel de pairs est partiellement généré.** Les six services du corpus y
  figurent avec leurs valeurs ; les 140 autres lignes sont générées pour permettre une
  sélection de pairs crédible. `referentiel.indicateurs_hubeau()` est câblé sur l'API
  publique Hub'Eau pour reconstituer un référentiel réel.
- **Les RPQS scannés ne sont pas traités.** Le pipeline détecte l'absence de couche texte
  et s'arrête avec un message explicite : une étape OCR (`ocrmypdf`) est un préalable, pas
  un détail.
- **Le seuil majoré des zones de répartition des eaux n'est pas automatisé.** Le décret
  prévoit un terme fixe supérieur dans ces zones ; le classement devant être vérifié
  service par service, l'outil calcule le seuil de droit commun et le signale.

## Pistes

- Passer le benchmark sur de vrais RPQS téléchargés, avec une vérité terrain saisie à la
  main sur un échantillon.
- OCR en amont pour les rapports scannés, avec mesure de la perte de qualité d'extraction.
- Série temporelle : chaîner plusieurs exercices d'un même service pour lire les
  trajectoires (rendement, renouvellement) plutôt que des instantanés.
- Extraction du programme de travaux en texte libre, pour confronter les engagements
  annoncés aux investissements réalisés.
- Consolidation à l'échelle d'un département pour alimenter un schéma directeur.

---

Projet réalisé comme preuve de faisabilité sur un cas d'usage réel du secteur de l'eau.
Code sous licence MIT.
