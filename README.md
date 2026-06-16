# Léa Filler Period — Remplisseur de Bilans de Compétences

Outil CLI pour remplir en 2 minutes les PDF *Bilan des compétences* (INSA / IFA /
FormaSup) à chaque période, directement depuis le terminal — pratique sous Linux,
sans dépendre d'Acrobat.

À chaque période tu reçois **2 PDF** (le bilan de la période + le **cumulatif**).
Tu les déposes dans `input/`, tu réponds une fois à chaque compétence, et les deux
PDF sont remplis d'un coup dans `output/`. Tes notes sont mémorisées : à la période
suivante l'outil te **rappelle la note précédente** pour suivre ta progression.

> 🔒 **Vie privée** : tes PDF (`input/`, `output/`) et ton historique (`notes.json`)
> ne sont **jamais** versionnés — ils sont ignorés par `.gitignore`. Rien de
> personnel ne part sur GitHub.

## How to use

```bash
# 1. Installer la dépendance (une seule fois)
pip install pymupdf

# 2. Déposer les 2 PDF de la période dans  input/
#    (le bilan de la période + le cumulatif)

# 3. Lancer
./run.sh                  # ou : python3 fill_bilan.py
```

Pour chaque compétence, le terminal affiche l'avancement, le libellé **complet**,
et ta note précédente :

```
═══ Bilan des compétences IFA ═══
📅 Période : école 4
   • période    : ...-ecole-4.pdf              (48 compétences)
   • CUMULATIF : ...-cumulatif-...-ecole-4.pdf (48 compétences)

Échelle Niveau :
   0 : compétence non adressée durant la période
   1 : sensibilisation - basique (en cours d'acquisition)
   2 : intermédiaire (compétence maîtrisée)
   3 : expert (compétence acquise)

--- Saisie (une note → écrite dans tous les PDF) ---

  [1/48] 1.1  [précédent: 2 (école 3)]
       Se connaître, se gérer physiquement et mentalement
    note 0-3 (Entrée=garder 2, s=passer) > 3
  [2/48] 1.2  [aucune note précédente]
       Travailler, apprendre, évoluer de manière autonome
    note 0-3 (Entrée=passer, s=passer) > ...
```

Résultat dans `output/` :

- `output/bilan.pdf`  → le bilan de la période rempli
- `output/cumu.pdf`   → le cumulatif rempli

## Réponses possibles à chaque case

| Saisie          | Effet                                              |
|-----------------|----------------------------------------------------|
| `0` `1` `2` `3` | met cette note                                     |
| `Entrée`        | garde la note précédente (ou passe si aucune)      |
| `s`             | laisse la case vide                                |
| `Ctrl-C`        | arrête la saisie (ce qui est déjà saisi est gardé) |

## Options

```bash
python3 fill_bilan.py [PDF...] [options]

  PDF...              PDF à remplir (défaut : tous ceux de ./input)
  -o, --output-dir    dossier de sortie            (défaut : ./output)
      --db            base JSON des notes          (défaut : ./notes.json)
      --period        force le nom de période       (ex : "école 4")
  -y, --yes-keep      garde toutes les notes précédentes sans rien demander
```

## Comment ça marche

- Les cases de note sont **détectées automatiquement** par la géométrie du
  tableau (la colonne de droite), sans dépendre de la mise en page exacte —
  ça marche pour les périodes *école* comme *entreprise*.
- `notes.json` garde l'**historique par compétence et par période** :

  ```json
  {
    "competencies": {
      "1.1": {
        "label": "Se connaître, se gérer physiquement et mentalement",
        "history": [
          { "period": "école 3", "grade": 2, "date": "2026-03-19" },
          { "period": "école 4", "grade": 3, "date": "2026-06-16" }
        ]
      }
    }
  }
  ```

## Arborescence

```
lea-filler-period/
├── fill_bilan.py     # l'outil
├── run.sh            # lanceur (installe PyMuPDF si besoin)
├── README.md
├── .gitignore        # ignore PDF + notes.json (données perso)
├── notes.json        # créé au 1er remplissage (historique, non versionné)
├── input/            # tes PDF d'entrée (non versionnés)
└── output/           # bilan.pdf + cumu.pdf générés (non versionnés)
```
