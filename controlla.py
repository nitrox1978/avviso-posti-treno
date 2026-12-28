"""
Controlla sul sito Trenitalia (lefrecce.it) se sui treni elencati in treni.json
si e' liberato un posto per 1 passeggero nella classe scelta, e manda un avviso
sul telefono (ntfy e/o Telegram).

Ogni treno viene controllato fino a 10 minuti prima della partenza, poi viene
tolto automaticamente dalla lista.
"""

import json
import os
import sys
import urllib.request
import urllib.parse
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

BASE = "https://www.lefrecce.it/Channels.Website.BFF.WEB/website"
ROMA = ZoneInfo("Europe/Rome")
MINUTI_STOP_PRIMA = 10
ORE_IN_LISTA_DOPO = 12   # dopo la partenza il treno resta visibile nell'app per il ritardo
FILE_TRENI = "treni.json"
# toccando la notifica si apre l'app Avviso Treni, che apre subito l'app Trenitalia
LINK_APP = "avvisotreni://trenitalia"
LINK_SITO = "https://www.lefrecce.it/Channels.Website.WEB/"
FILE_STATO = "stato.json"
DEBUG = os.environ.get("DEBUG", "").lower() in ("1", "true", "si", "yes")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "it-IT,it;q=0.9",
    "Content-Type": "application/json",
    "Origin": "https://www.lefrecce.it",
    "Referer": "https://www.lefrecce.it/Channels.Website.WEB/",
}


# ----------------------------------------------------------------- utilita'
def leggi_json(percorso, predefinito):
    try:
        with open(percorso, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return predefinito


def scrivi_json(percorso, dati):
    with open(percorso, "w", encoding="utf-8") as f:
        json.dump(dati, f, ensure_ascii=False, indent=2)
        f.write("\n")


def http(metodo, url, corpo=None):
    dati = json.dumps(corpo).encode() if corpo is not None else None
    req = urllib.request.Request(url, data=dati, headers=HEADERS, method=metodo)
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8"))


def log(*a):
    print(*a, flush=True)


# ----------------------------------------------------------------- avvisi
def avvisa(titolo, testo, link=None, urgente=False):
    inviato = False
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if topic:
        try:
            h = {"Title": titolo.encode("utf-8"), "Tags": "train",
                 "Priority": "urgent" if urgente else "default"}
            if link:
                h["Click"] = link
                h["Actions"] = (f"view, Apri app Trenitalia, {LINK_APP}; "
                                f"view, Sito Trenitalia, {LINK_SITO}")
            req = urllib.request.Request(
                "https://ntfy.sh/" + urllib.parse.quote(topic),
                data=testo.encode("utf-8"), headers=h, method="POST")
            urllib.request.urlopen(req, timeout=20).read()
            inviato = True
        except Exception as e:
            log("Errore invio ntfy:", e)

    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if token and chat:
        try:
            msg = f"{titolo}\n\n{testo}" + (f"\n{link}" if link else "")
            dati = urllib.parse.urlencode({"chat_id": chat, "text": msg}).encode()
            urllib.request.urlopen(
                f"https://api.telegram.org/bot{token}/sendMessage",
                data=dati, timeout=20).read()
            inviato = True
        except Exception as e:
            log("Errore invio Telegram:", e)

    if not inviato:
        log("ATTENZIONE: nessun avviso inviato (manca NTFY_TOPIC o TELEGRAM_*)")
    log(f"AVVISO -> {titolo}: {testo}")


# ----------------------------------------------------------------- Trenitalia
_cache_stazioni = {}


def id_stazione(nome):
    if nome in _cache_stazioni:
        return _cache_stazioni[nome]
    url = f"{BASE}/locations/search?name={urllib.parse.quote(nome)}&limit=10"
    risultati = http("GET", url)
    if not risultati:
        raise RuntimeError(f"Stazione non trovata: {nome}")
    scelta = next((s for s in risultati
                   if str(s.get("name", "")).lower() == nome.lower()), risultati[0])
    log(f"Stazione '{nome}' -> {scelta.get('name')} (id {scelta.get('id')})")
    _cache_stazioni[nome] = scelta["id"]
    return scelta["id"]


def cerca_soluzioni(da, a, partenza_dt):
    # la ricerca parte un'ora prima dell'orario del treno
    inizio = partenza_dt - timedelta(hours=1)
    corpo = {
        "departureLocationId": id_stazione(da),
        "arrivalLocationId": id_stazione(a),
        "departureTime": inizio.strftime("%Y-%m-%dT%H:%M:00.000"),
        "adults": 1,
        "children": 0,
        "criteria": {
            "frecceOnly": True,
            "regionalOnly": False,
            "noChanges": False,
            "order": "DEPARTURE_DATE",
            "limit": 10,
            "offset": 0,
        },
        "advancedSearchRequest": {"bestFare": False},
    }
    return http("POST", f"{BASE}/ticket/solutions", corpo)


def trova_treno(risposta, numero):
    numero = str(numero).strip()
    for elem in risposta.get("solutions", []) or []:
        sol = elem.get("solution", elem)
        for t in sol.get("trains", []) or []:
            nomi = [str(t.get(k, "")) for k in ("name", "number", "trainNumber", "description")]
            if any(numero == n.strip() or n.strip().endswith(" " + numero) for n in nomi):
                return elem
    return None


def _testi(x):
    """Tutte le stringhe dentro un oggetto JSON (per riconoscere la classe)."""
    if isinstance(x, dict):
        for v in x.values():
            yield from _testi(v)
    elif isinstance(x, list):
        for v in x:
            yield from _testi(v)
    elif isinstance(x, str):
        yield x


def tariffe(elem):
    """Posti e prezzo per ogni classe e tariffa (solo per l'app, non per le notifiche)."""
    risultato = {}
    for g in elem.get("grids", []) or []:
        for sv in g.get("services", []) or []:
            for o in sv.get("offers", []) or []:
                classe = str(o.get("serviceName") or sv.get("name") or "?").title()
                nome = str(o.get("name") or "?")
                nome = "Base" if nome.upper() == "BASE" else nome
                posti = o.get("availableAmount")
                if not isinstance(posti, int) or isinstance(posti, bool):
                    posti = None
                st = str(o.get("status", "")).upper()
                if any(x in st for x in ("NOT", "SOLD", "UNAVAIL", "FULL")):
                    posti = 0
                p = o.get("price")
                p = p.get("amount") if isinstance(p, dict) else p
                p = float(p) if isinstance(p, (int, float)) and p > 0 and posti != 0 else None
                righe = risultato.setdefault(classe, [])
                if not any(r[0] == nome for r in righe):
                    righe.append([nome, posti, p])
    return risultato


def disponibilita_classe(elem, classe):
    """
    Ritorna (disponibile: bool, prezzo: float|None, dettaglio: str).
    Cerca nelle 'grids' del treno il servizio con il nome della classe
    e controlla se ha un prezzo / posti disponibili.
    """
    classe_l = classe.lower()
    sol = elem.get("solution", elem)

    trovati = []

    def esplora(nodo):
        if isinstance(nodo, dict):
            nome = " ".join(str(nodo.get(k, "")) for k in ("name", "displayName", "description", "serviceName"))
            if classe_l in nome.lower() and any(k in nodo for k in ("minPrice", "price", "offers", "available", "availableAmount", "status", "saleable")):
                trovati.append(nodo)
            for v in nodo.values():
                esplora(v)
        elif isinstance(nodo, list):
            for v in nodo:
                esplora(v)

    esplora(elem.get("grids", []))

    def prezzo_di(n):
        for k in ("minPrice", "price"):
            p = n.get(k)
            if isinstance(p, dict):
                p = p.get("amount")
            if isinstance(p, (int, float)) and p > 0:
                return float(p)
        return None

    def vendibile(n):
        st = str(n.get("status", n.get("saleStatus", ""))).upper()
        if st and any(x in st for x in ("NOT", "SOLD", "UNAVAIL", "ESAURIT", "FULL")):
            return False
        d = n.get("availableAmount", n.get("available"))
        if d is False or (isinstance(d, (int, float)) and d <= 0):
            return False
        return True

    prezzo_min = None
    posti_max = None
    for n in trovati:
        if not vendibile(n):
            continue
        candidati = [n] + [o for o in (n.get("offers", []) or []) if vendibile(o)]
        for c in candidati:
            q = prezzo_di(c)
            if q is None:
                continue
            if prezzo_min is None or q < prezzo_min:
                prezzo_min = q
            d = c.get("availableAmount")
            if isinstance(d, (int, float)) and not isinstance(d, bool) and d > 0:
                posti_max = max(posti_max or 0, int(d))

    if prezzo_min is not None:
        if posti_max:
            testo_posti = "1 posto libero" if posti_max == 1 else f"{posti_max} posti liberi"
            return True, prezzo_min, f"classe {classe}: {testo_posti}, da {prezzo_min:.2f} €"
        return True, prezzo_min, f"classe {classe} da {prezzo_min:.2f} €"

    if trovati:
        return False, None, f"classe {classe} esaurita"

    # Nessuna griglia per classe: uso lo stato generale della soluzione
    stato = str(sol.get("status", "")).upper()
    prezzo = prezzo_di(sol)
    if not elem.get("grids") and prezzo is not None and "NOT" not in stato:
        return True, prezzo, f"posti disponibili da {prezzo:.2f} € (classe non verificata)"
    return False, None, f"nessun posto ({stato or 'stato sconosciuto'})"


# ----------------------------------------------------------------- principale
def chiave(t):
    return f"{t['numero']}|{t['data']}|{t['da']}|{t['a']}|{t['classe']}"


def descrizione(t):
    return (f"Treno {t['numero']} {t['da']} → {t['a']} "
            f"del {datetime.strptime(t['data'], '%Y-%m-%d').strftime('%d/%m/%Y')} "
            f"ore {t['ora']} ({t['classe']})")


def main():
    treni = leggi_json(FILE_TRENI, [])
    stato = leggi_json(FILE_STATO, {})
    ora_adesso = datetime.now(ROMA)
    ancora_attivi = []
    link = LINK_APP

    if not treni:
        log("Nessun treno da controllare.")

    for t in treni:
        k = chiave(t)
        s = stato.setdefault(k, {"disponibile": False, "errori": 0})
        partenza = datetime.strptime(f"{t['data']} {t['ora']}", "%Y-%m-%d %H:%M").replace(tzinfo=ROMA)

        # Il treno resta nella lista (per vedere nell'app se e' in viaggio e il ritardo)
        # fino a ORE_IN_LISTA_DOPO ore dopo la partenza, poi viene tolto.
        if ora_adesso >= partenza + timedelta(hours=ORE_IN_LISTA_DOPO):
            log(f"Tolgo dalla lista (viaggio concluso): {descrizione(t)}")
            stato.pop(k, None)
            continue

        ancora_attivi.append(t)

        if s.get("terminato"):
            continue   # controllo posti gia' finito: niente piu' ricerche

        if ora_adesso >= partenza - timedelta(minutes=MINUTI_STOP_PRIMA):
            log(f"Fine controllo (meno di {MINUTI_STOP_PRIMA} minuti alla partenza): {descrizione(t)}")
            avvisa("Controllo terminato",
                   f"{descrizione(t)}: smetto di controllare, mancano meno di {MINUTI_STOP_PRIMA} minuti.")
            s["terminato"] = True
            s["ultimo_esito"] = "Controllo posti terminato"
            continue

        log(f"\n=== {descrizione(t)} ===")
        try:
            risposta = cerca_soluzioni(t["da"], t["a"], partenza)
            elem = trova_treno(risposta, t["numero"])
            if DEBUG:
                log("--- RISPOSTA (estratto) ---")
                log(json.dumps(elem if elem else risposta, ensure_ascii=False)[:80000])
            if elem is None:
                treni_visti = []
                for e in risposta.get("solutions", []) or []:
                    so = e.get("solution", e)
                    treni_visti += [str(x.get("name", "?")) for x in so.get("trains", []) or []]
                raise RuntimeError(f"treno {t['numero']} non trovato nei risultati (visti: {', '.join(treni_visti) or 'nessuno'})")

            libero, prezzo, dettaglio = disponibilita_classe(elem, t["classe"])
            log("Esito:", dettaglio)
            s["errori"] = 0
            s["ultimo_controllo"] = ora_adesso.strftime("%d/%m %H:%M")
            s["ultimo_esito"] = dettaglio
            try:
                s["tariffe"] = tariffe(elem)
            except Exception as e:
                log("Dettaglio tariffe non disponibile:", e)

            if libero and not s["disponibile"]:
                avvisa("🚄 POSTO LIBERO!",
                       f"{descrizione(t)}: {dettaglio}. Corri a prenotare!",
                       link=link, urgente=True)
            elif not libero and s["disponibile"]:
                avvisa("Posto di nuovo esaurito", f"{descrizione(t)}: {dettaglio}.")
            s["disponibile"] = libero

        except Exception as e:
            s["errori"] = s.get("errori", 0) + 1
            log(f"ERRORE ({s['errori']}):", e)
            if s["errori"] == 4:
                avvisa("Problema nel controllo",
                       f"{descrizione(t)}: il controllo non riesce da 4 volte di fila. Errore: {e}")

    scrivi_json(FILE_TRENI, ancora_attivi)
    # tengo nello stato solo i treni ancora attivi
    chiavi = {chiave(t) for t in ancora_attivi}
    scrivi_json(FILE_STATO, {k: v for k, v in stato.items() if k in chiavi})


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "prova-avviso":
        avvisa("Prova avviso treni",
               "Se leggi questo messaggio, gli avvisi funzionano. 👍 Toccalo per aprire l'app Trenitalia.",
               link=LINK_APP)
    else:
        main()
