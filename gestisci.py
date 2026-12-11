"""Aggiunge o toglie un treno da treni.json (usato dai pulsanti su GitHub)."""

import json
import os
import sys
from datetime import datetime

FILE_TRENI = "treni.json"


def leggi():
    try:
        with open(FILE_TRENI, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def scrivi(treni):
    with open(FILE_TRENI, "w", encoding="utf-8") as f:
        json.dump(treni, f, ensure_ascii=False, indent=2)
        f.write("\n")


def data_iso(testo):
    testo = testo.strip()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            return datetime.strptime(testo, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    sys.exit(f"Data non valida: '{testo}'. Usa il formato GG/MM/AAAA, es. 24/12/2026")


def ora_hhmm(testo):
    testo = testo.strip().replace(".", ":")
    try:
        return datetime.strptime(testo, "%H:%M").strftime("%H:%M")
    except ValueError:
        sys.exit(f"Orario non valido: '{testo}'. Usa il formato HH:MM, es. 19:10")


def main():
    azione = sys.argv[1]
    e = os.environ
    treni = leggi()
    numero = e["NUMERO"].strip()
    data = data_iso(e["DATA"])

    if azione == "aggiungi":
        nuovo = {
            "numero": numero,
            "da": e["DA"].strip(),
            "a": e["A"].strip(),
            "data": data,
            "ora": ora_hhmm(e["ORA"]),
            "classe": e["CLASSE"].strip(),
        }
        treni = [t for t in treni if not (t["numero"] == numero and t["data"] == data)]
        treni.append(nuovo)
        print("Aggiunto:", nuovo)
    else:
        prima = len(treni)
        treni = [t for t in treni if not (t["numero"] == numero and t["data"] == data)]
        print("Tolti", prima - len(treni), "treni")

    scrivi(treni)
    print("Treni ora controllati:")
    for t in treni:
        print(" -", t)


if __name__ == "__main__":
    main()
