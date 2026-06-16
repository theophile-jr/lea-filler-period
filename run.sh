#!/usr/bin/env bash
# Lance le remplisseur de bilans. Sans argument : prend les 2 PDF du dossier input/.
# Exemples :
#   ./run.sh                      # auto (tous les PDF de ./input)
#   ./run.sh a.pdf b.pdf          # PDF précis
#   ./run.sh -y                   # garde les notes précédentes sans rien demander
cd "$(dirname "$0")" || exit 1
python3 -c 'import fitz' 2>/dev/null || { echo "Installation de PyMuPDF…"; pip install --quiet pymupdf; }
exec python3 fill_bilan.py "$@"
