# 2026-12-05 — Verdict soumis bloqué après un renvoi par `POST /transitions`

## Objectif

Corriger le blocage rencontré sur le case `36c64b55` : l'enquêteur a renvoyé le case de
`reviewing` vers `investigating` par `POST /transitions` pour corriger un chiffre. Le
case est passé en enquête mais le verdict est resté `submitted` : `PUT /verdict` refusait
(« the reviewer sends it back first »), `POST /verdict/submit` refusait (« Already
submitted » / « Write the verdict before submitting it »), la relecture refusait (case
pas en relecture) et `POST /transitions` refuse la cible `reviewing`. Aucune issue.

## Réalisé

- `core/usecases/cases.py` (`apply_transition`) : quitter `reviewing` vers une autre
  cible que `published` remet le verdict `submitted` en `draft` (`submitted_at` vidé) ;
  l'historique du case note `verdict_reverted_to_draft` (version). La relecture
  « modifications demandées » le faisait déjà ; `POST /transitions` et le classement
  depuis `reviewing` le font désormais aussi.
- Migration `0027` (données seules, irréversible) : remet en `draft` les verdicts
  `submitted` dont le case n'est pas en `reviewing` (débloque `36c64b55` au déploiement).
- Test `test_send_back_by_transition_reverts_the_verdict_to_draft`.
- Docs : `cases.md` (tableau des transitions), `database.md` (`case_verdicts`),
  `decisions.md`.

## Décisions

- Voir `decisions.md`, « Renvoi de relecture par `POST /transitions` ».

## Vérifications

- `ruff format --check`, `ruff check` : OK. `mypy` strict : OK (467 fichiers).
- `pytest` : **non vérifié**. La base de test locale a pgvector 0.6 (paquet Ubuntu) et
  les migrations exigent ≥ 0.8 (`TWR-FCK-035`) ; la compilation de pgvector 0.8 a été
  refusée dans cette session. Les tests qui n'ont pas besoin des migrations complètes
  passent (23) ; ceux de `test_case_verdicts.py`, dont le nouveau, n'ont pas pu tourner.
- `alembic check` et migrations aller-retour : **non vérifiés** (même cause).

## Points ouverts / suite

- Lancer `uv run pytest -q tests/test_case_verdicts.py` et `uv run alembic check` sur une
  base avec pgvector ≥ 0.8 avant de fusionner.
- Après déploiement : reprendre le case `36c64b55` (note corrigée à ≈25 Md€ au PIB 2025,
  lien Insee, fiche) et le resoumettre.
