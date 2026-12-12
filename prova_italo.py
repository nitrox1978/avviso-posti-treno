"""Prova: Italo risponde da GitHub? Che dati restituisce (posti, prezzi, classi)?"""
import json
import re
import urllib.request
from datetime import datetime, timedelta, timezone

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36",
      "Content-Type": "application/json", "Accept": "application/json"}


def http(url, corpo=None):
    dati = json.dumps(corpo).encode() if corpo is not None else None
    req = urllib.request.Request(url, data=dati, headers=UA, method="POST" if dati else "GET")
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode("utf-8", "ignore")


# 1) elenco stazioni (solo per vedere i codici)
try:
    pagina = http("https://italoinviaggio.italotreno.it/it/stazione")
    print("Pagina stazioni lunga", len(pagina))
    for k in ("stationList", "stationCoding", "RMT", "Salerno"):
        i = pagina.find(k)
        print(k, "->", pagina[max(0, i-80):i+300].replace("\n", " ") if i >= 0 else "non trovato")
except Exception as e:
    print("Errore pagina stazioni:", e)

# 2) login anonimo (come il sito)
login = json.loads(http("https://big.ntvspa.it/BIG/v7/Rest/SessionManager.svc/Login", {
    "Login": {"Domain": "WWW", "Password": "Accenture$1", "Username": "WWW_Anonymous"},
    "SourceSystem": 1}))
firma = login["Signature"]
print("Login ok")

# 3) ricerca Roma Termini -> Salerno, 24/12 dalle 18 alle 21 (ora italiana = UTC+1)
def data_ms(dt):
    return "/Date(%d000+0000)/" % int(dt.timestamp())

inizio = datetime(2026, 12, 24, 17, 0, tzinfo=timezone.utc)
corpo = {"Signature": firma, "SourceSystem": 2, "GetAvailableTrains": {
    "DepartureStation": "RMT", "ArrivalStation": "SAL",
    "IntervalStartDateTime": data_ms(inizio),
    "IntervalEndDateTime": data_ms(inizio + timedelta(hours=4)),
    "AdultNumber": 1, "ChildNumber": 0, "InfantNumber": 0, "SeniorNumber": 0,
    "OverrideIntervalTimeRestriction": True, "CurrencyCode": "EUR",
    "IsGuest": True, "RoundTrip": False}}
testo = http("https://big.ntvspa.it/BIG/v7/Rest/BookingManager.svc/GetAvailableTrains", corpo)
print("Risposta lunga", len(testo))
dati = json.loads(testo)
print(json.dumps(dati, ensure_ascii=False)[:2500])
print("....")
# primo viaggio completo
try:
    j = dati["JourneyDateMarkets"][0]["Journeys"][0]
    print(json.dumps(j, ensure_ascii=False)[:9000])
except Exception as e:
    print("struttura diversa:", e)
