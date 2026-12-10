# Benchmark d'extraction RPQS

*6 documents · 88 valeurs attendues · 2026-12-10*

| Backend | Rappel | Precision | F1 | Erreurs | Inventions | Citations verifiees | s/doc |
|---|---:|---:|---:|---:|---:|---:|---:|
| `openrouter:mistralai/ministral-8b-2512` | 100.0% | 100.0% | 100.0% | 0 | 0 | 100% | 10.5 |
| `openrouter:openai/gpt-oss-20b` | 93.2% | 100.0% | 96.5% | 0 | 0 | 100% | 13.0 |
| `openrouter:qwen/qwen3-30b-a3b-instruct-2507` | 100.0% | 87.1% | 93.1% | 0 | 13 | 88% | 23.4 |
| `regles` | 81.8% | 80.0% | 80.9% | 16 | 2 | 100% | 0.0 |

Rappel : part des valeurs attendues retrouvees. Precision : part des valeurs produites qui sont justes. Inventions : valeurs produites pour un indicateur absent du rapport.
