#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fill_bilan.py — Remplisseur de "Bilan des compétences" INSA / IFA (FormaSup).

But : à chaque période (école / entreprise) tu reçois 2 PDF — le bilan de la
période + le bilan CUMULATIF. Ce script :

  1. détecte automatiquement les cases de note (colonne de droite) de CHAQUE
     compétence (1.1, 1.2, … 6.11) ;
  2. te rappelle ta note précédente (période d'avant) ;
  3. te pose la question UNE seule fois par compétence ;
  4. écrit ta réponse dans TOUS les PDF fournis ;
  5. exporte le résultat dans ./output/ (output/bilan.pdf, output/cumu.pdf) ;
  6. mémorise tout dans notes.json (historique par compétence et par période).

Usage :
    # explicite
    python3 fill_bilan.py input/bilan.pdf input/cumulatif.pdf

    # auto : prend tous les PDF du dossier ./input
    python3 fill_bilan.py

Options :
    -o, --output-dir   dossier de sortie         (défaut: ./output)
        --db           base JSON des notes        (défaut: ./notes.json)
        --period       force le nom de période    (ex: "école 4")
    -y, --yes-keep     garde les notes précédentes sans poser de question

Dépendance :  pip install pymupdf
"""

import argparse
import datetime as _dt
import json
import re
import sys
import unicodedata
from pathlib import Path

try:
    import fitz  # PyMuPDF
except ImportError:
    sys.exit("❌ PyMuPDF manquant →  pip install pymupdf")

HERE = Path(__file__).resolve().parent

CODE_RE = re.compile(r"^\d+\.\d+$")                       # 1.1, 6.11, …
PERIOD_RE = re.compile(r"(école|ecole|entreprise)\s*(\d+)", re.I)
MIN_GRADE, MAX_GRADE = 0, 3                              # échelle "Niveau"
STOP = object()                                          # sentinelle: interrompre la saisie

NIVEAUX = {
    0: "compétence non adressée durant la période",
    1: "sensibilisation - basique (en cours d'acquisition)",
    2: "intermédiaire (compétence maîtrisée)",
    3: "expert (compétence acquise)",
}

# Codes ANSI (désactivés si la sortie n'est pas un terminal)
class C:
    B = "\033[1m"; DIM = "\033[2m"; G = "\033[32m"; Y = "\033[33m"
    CY = "\033[36m"; R = "\033[31m"; X = "\033[0m"
    @classmethod
    def off(cls):
        for k in ("B", "DIM", "G", "Y", "CY", "R", "X"):
            setattr(cls, k, "")


# --------------------------------------------------------------------------- #
# Détection géométrique des cases
# --------------------------------------------------------------------------- #
def _lines(page):
    """Lignes verticales (x) et horizontales (y) des bordures du tableau."""
    verts, horiz = [], []
    for d in page.get_drawings():
        for it in d["items"]:
            if it[0] != "l":
                continue
            a, b = it[1], it[2]
            if abs(a.x - b.x) < 0.6 and abs(a.y - b.y) > 5:
                verts.append(round((a.x + b.x) / 2, 1))
            elif abs(a.y - b.y) < 0.6 and abs(a.x - b.x) > 30:
                horiz.append(round((a.y + b.y) / 2, 1))
    return sorted(set(verts)), sorted(set(horiz))


def detect_cells(doc):
    """[{code, label, page, rect}] — une entrée par compétence, dans l'ordre."""
    cells = []
    for pno, page in enumerate(doc):
        words = page.get_text("words")                  # x0,y0,x1,y1,word,…
        codes = [w for w in words if CODE_RE.match(w[4])]
        if not codes:
            continue
        verts, horiz = _lines(page)
        if len(verts) < 2 or not horiz:
            continue
        gx0, gx1 = verts[-2], verts[-1]                 # colonne de droite = notes
        label_left = verts[1] if len(verts) >= 3 else verts[0]

        for w in sorted(codes, key=lambda x: x[1]):
            cy = (w[1] + w[3]) / 2
            top = max((y for y in horiz if y <= cy + 1), default=w[1] - 2)
            bot = min((y for y in horiz if y >= cy - 1), default=w[3] + 2)
            if bot <= top:
                top, bot = w[1] - 2, w[3] + 2
            label = " ".join(
                ww[4] for ww in words
                if top - 1 <= (ww[1] + ww[3]) / 2 <= bot + 1
                and label_left <= ww[0] and ww[2] < gx0
                and not CODE_RE.match(ww[4])
            ).strip()
            cells.append({
                "code": w[4], "label": label, "page": pno,
                "rect": fitz.Rect(gx0, top, gx1, bot),
            })
    return cells


def detect_period(doc):
    """Renvoie la période normalisée, ex: 'école 4'."""
    txt = "\n".join(doc[i].get_text() for i in range(min(2, len(doc))))
    m = PERIOD_RE.search(txt)
    if not m:
        return None
    kind = "entreprise" if m.group(1).lower().startswith("entr") else "école"
    return f"{kind} {m.group(2)}"


def is_cumulatif(doc, path):
    name = path.name.lower()
    if "cumulatif" in name:
        return True
    return "cumulatif" in doc[0].get_text().lower()


# --------------------------------------------------------------------------- #
# Persistance JSON  (historique par compétence)
# --------------------------------------------------------------------------- #
def load_db(path):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            print(f"{C.Y}⚠️  {path} illisible → base réinitialisée.{C.X}")
    return {"competencies": {}}


def save_db(path, db):
    path.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")


def previous_note(record, current_period):
    """(grade, période) à afficher : entrée période courante sinon la plus récente."""
    hist = record.get("history", []) if record else []
    if not hist:
        return None, None
    for e in reversed(hist):                            # même période → reprise
        if e["period"] == current_period:
            return e["grade"], e["period"]
    last = hist[-1]
    return last["grade"], last["period"]


def store_note(db, code, label, period, grade):
    rec = db["competencies"].setdefault(code, {"label": label, "history": []})
    rec["label"] = label or rec.get("label", "")
    today = _dt.date.today().isoformat()
    for e in rec["history"]:
        if e["period"] == period:                       # mise à jour en place
            e["grade"], e["date"] = grade, today
            return
    rec["history"].append({"period": period, "grade": grade, "date": today})


# --------------------------------------------------------------------------- #
# Saisie CLI
# --------------------------------------------------------------------------- #
def ask_grade(code, label, prev_grade, prev_period, auto_keep, idx, total):
    label = label or f"{C.DIM}(libellé non détecté){C.X}"
    pos = f"{C.DIM}[{idx}/{total}]{C.X}"
    if prev_grade is not None:
        same = prev_period is None
        tag = "actuel" if same else f"{prev_period}"
        prev_txt = f"{C.CY}[précédent: {prev_grade} ({tag})]{C.X}"
    else:
        prev_txt = f"{C.DIM}[aucune note précédente]{C.X}"

    if auto_keep and prev_grade is not None:
        print(f"  {pos} {C.B}{code}{C.X}  {label}")
        print(f"       {prev_txt} → {C.G}gardé {prev_grade}{C.X}")
        return prev_grade

    # Compétence affichée EN ENTIER, sur sa propre ligne pour être lisible.
    print(f"  {pos} {C.B}{code}{C.X}  {prev_txt}")
    print(f"       {C.B}{label}{C.X}")
    hint = (f"Entrée=garder {prev_grade}" if prev_grade is not None else "Entrée=passer")
    while True:
        try:
            ans = input(f"    note {MIN_GRADE}-{MAX_GRADE} ({hint}, s=passer) {C.B}>{C.X} ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return STOP                                 # arrête la saisie, garde l'acquis
        if ans == "":
            return prev_grade
        if ans in ("s", "skip"):
            return None
        if ans.isdigit() and MIN_GRADE <= int(ans) <= MAX_GRADE:
            return int(ans)
        print(f"    {C.R}❌ entier entre {MIN_GRADE} et {MAX_GRADE}.{C.X}")


# --------------------------------------------------------------------------- #
# Écriture PDF
# --------------------------------------------------------------------------- #
def write_grade(page, rect, grade):
    """Écrit la note centrée dans la case (insert_text → pas de contrôle de hauteur)."""
    text = str(grade)
    fs = max(7.0, min(11.0, rect.height - 2.0))
    w = fitz.get_text_length(text, fontname="helv", fontsize=fs)
    x = rect.x0 + (rect.width - w) / 2
    baseline = rect.y0 + (rect.height + fs * 0.70) / 2     # centrage vertical du glyphe
    page.insert_text((x, baseline), text, fontname="helv", fontsize=fs)


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def resolve_inputs(args):
    if args.pdfs:
        return [Path(p) for p in args.pdfs]
    folder = HERE / "input"
    found = sorted(folder.glob("*.pdf")) if folder.is_dir() else []
    if not found:
        sys.exit(f"❌ Aucun PDF en argument et rien dans {folder}/\n"
                 f"   → dépose les 2 PDF (bilan période + cumulatif) dans {folder}/")
    return found


def out_name(path, cumul):
    return "cumu.pdf" if cumul else "bilan.pdf"


def main():
    if not sys.stdout.isatty():
        C.off()

    ap = argparse.ArgumentParser(description="Remplisseur de bilans de compétences INSA/IFA.")
    ap.add_argument("pdfs", nargs="*", help="PDF à remplir (sinon: tous ceux de ./input)")
    ap.add_argument("-o", "--output-dir", default=str(HERE / "output"))
    ap.add_argument("--db", default=str(HERE / "notes.json"))
    ap.add_argument("--period", help="force le nom de période (ex: \"école 4\")")
    ap.add_argument("-y", "--yes-keep", action="store_true",
                    help="garde les notes précédentes sans rien demander")
    args = ap.parse_args()

    inputs = resolve_inputs(args)
    out_dir = Path(args.output_dir); out_dir.mkdir(parents=True, exist_ok=True)
    db_path = Path(args.db)

    # ---- ouverture + détection ----
    docs = []
    for p in inputs:
        if not p.exists():
            sys.exit(f"❌ Introuvable : {p}")
        d = fitz.open(p)
        docs.append({
            "path": p, "doc": d, "cells": detect_cells(d),
            "cumul": is_cumulatif(d, p), "period": detect_period(d),
        })

    valid = [x for x in docs if x["cells"]]
    if not valid:
        sys.exit("❌ Aucune case de note détectée dans les PDF fournis.")

    period = args.period or next((x["period"] for x in valid if x["period"]), None) \
        or "période inconnue"
    # ordre de référence = le PDF qui a le plus de compétences
    ref = max(valid, key=lambda x: len(x["cells"]))
    order = [(c["code"], c["label"]) for c in ref["cells"]]

    db = load_db(db_path)

    # ---- en-tête ----
    print(f"\n{C.B}═══ Bilan des compétences IFA ═══{C.X}")
    print(f"📅 Période : {C.B}{period}{C.X}")
    for x in valid:
        kind = "CUMULATIF" if x["cumul"] else "période   "
        print(f"   • {kind} : {x['path'].name}  ({len(x['cells'])} compétences)")
    print(f"\n{C.DIM}Échelle Niveau :{C.X}")
    for n, d in NIVEAUX.items():
        print(f"   {C.B}{n}{C.X} : {d}")
    print(f"\n{C.B}--- Saisie (une note → écrite dans tous les PDF) ---{C.X}\n")

    # ---- saisie + mémorisation ----
    answers = {}
    total = len(order)
    for idx, (code, label) in enumerate(order, start=1):
        rec = db["competencies"].get(code)
        pg, pp = previous_note(rec, period)
        pp_disp = None if (pp == period) else pp
        g = ask_grade(code, label, pg, pp_disp, args.yes_keep, idx, total)
        if g is STOP:
            print(f"{C.Y}⏹  Saisie interrompue — on enregistre ce qui est déjà fait.{C.X}")
            break
        if g is not None:
            answers[code] = g
            store_note(db, code, label, period, g)

    # ---- écriture des PDF ----
    written = []
    for x in valid:
        any_written = False
        for c in x["cells"]:
            if c["code"] in answers:
                write_grade(x["doc"][c["page"]], c["rect"], answers[c["code"]])
                any_written = True
        dest = out_dir / out_name(x["path"], x["cumul"])
        x["doc"].save(dest)
        written.append((dest, any_written, len(x["cells"])))

    save_db(db_path, db)

    # ---- récap ----
    print(f"\n{C.G}✅ Terminé{C.X} — {len(answers)} notes saisies.")
    for dest, ok, n in written:
        flag = f"{C.G}rempli{C.X}" if ok else f"{C.Y}aucune note{C.X}"
        print(f"   → {dest}  ({flag})")
    print(f"💾 Historique : {db_path}")


if __name__ == "__main__":
    main()
