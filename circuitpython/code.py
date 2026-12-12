# Avviso Treni - buzzer e LED RGB con ESP32-S3 (CircuitPython)
#
# Controlla ogni 15 secondi il canale ntfy degli avvisi treni.
# Quando arriva una notifica di POSTO LIBERO (priorita' urgente):
#   - il buzzer fa dei bip per 30 secondi
#   - il LED RGB della scheda lampeggia ROSSO finche' non premi il tasto BOOT
# Reagisce anche alla notifica "Prova avviso" (per provarlo).
#
# Colori del LED:
#   blu lampeggiante  = mi sto collegando al Wi-Fi
#   verde tenue       = tutto ok, in ascolto
#   giallo            = problema di connessione (riprovo da solo)
#   rosso lampeggiante = POSTO LIBERO!
#
# Wi-Fi: nome e password vanno nel file settings.toml

import json
import os
import time

import board
import digitalio
import microcontroller
import neopixel
import wifi
import adafruit_connection_manager
import adafruit_requests

# ======== IMPOSTAZIONI ========
NTFY_TOPIC = "IL_TUO_CANALE_NTFY"
PIN_BUZZER = microcontroller.pin.GPIO4      # buzzer (tramite modulo o transistor)
PIN_PULSANTE = microcontroller.pin.GPIO0    # tasto BOOT della scheda
BUZZER_ATTIVO_BASSO = False                 # metti True se il buzzer suona "al contrario"
DURATA_SUONO = 30          # secondi di bip
OGNI_QUANTO = 15           # secondi tra un controllo e l'altro
LUMINOSITA = 0.15          # luminosita' del LED RGB (0..1)
# ==============================

ROSSO = (255, 0, 0)
VERDE = (0, 60, 0)
BLU = (0, 0, 255)
GIALLO = (255, 140, 0)
SPENTO = (0, 0, 0)

# --- LED RGB della scheda (di solito GPIO48; su alcune schede GPIO38) ---
try:
    pin_led = board.NEOPIXEL
except AttributeError:
    pin_led = microcontroller.pin.GPIO48
led = neopixel.NeoPixel(pin_led, 1, brightness=LUMINOSITA, auto_write=True)

buz = digitalio.DigitalInOut(PIN_BUZZER)
buz.direction = digitalio.Direction.OUTPUT

pulsante = digitalio.DigitalInOut(PIN_PULSANTE)
pulsante.direction = digitalio.Direction.INPUT
pulsante.pull = digitalio.Pull.UP


def buzzer(acceso):
    buz.value = (acceso != BUZZER_ATTIVO_BASSO)


def bip(volte=1):
    for _ in range(volte):
        buzzer(True)
        time.sleep(0.12)
        buzzer(False)
        time.sleep(0.12)


buzzer(False)


def colore(c):
    led[0] = c


def premuto():
    return not pulsante.value


# --- Allarme ---
def allarme():
    print(">>> POSTO LIBERO! Allarme attivato")
    inizio = time.monotonic()
    while True:
        t = time.monotonic() - inizio
        # LED rosso lampeggiante
        colore(ROSSO if int(t / 0.3) % 2 == 0 else SPENTO)
        # gruppi di 3 bip ogni 1,5 secondi, per DURATA_SUONO secondi
        if t < DURATA_SUONO:
            fase = t % 1.5
            buzzer(fase < 0.15 or 0.25 <= fase < 0.4 or 0.5 <= fase < 0.65)
        else:
            buzzer(False)
        if premuto():
            print("Allarme spento dal pulsante")
            buzzer(False)
            while premuto():
                time.sleep(0.05)
            break
        time.sleep(0.02)
    colore(VERDE)


# --- Wi-Fi ---
def collega_wifi():
    while not wifi.radio.connected:
        print("Connessione al Wi-Fi...")
        colore(BLU)
        try:
            wifi.radio.connect(os.getenv("CIRCUITPY_WIFI_SSID"),
                               os.getenv("CIRCUITPY_WIFI_PASSWORD"))
        except Exception as e:
            print("Wi-Fi non riuscito:", e)
            for _ in range(10):
                colore(BLU if _ % 2 else SPENTO)
                time.sleep(0.5)
    print("Wi-Fi ok, IP", wifi.radio.ipv4_address)


collega_wifi()
pool = adafruit_connection_manager.get_radio_socketpool(wifi.radio)
ssl = adafruit_connection_manager.get_radio_ssl_context(wifi.radio)
requests = adafruit_requests.Session(pool, ssl)

visti = []          # id dei messaggi gia' gestiti
ultimo_id = None    # da dove ripartire con la lettura


def controlla(primo_giro=False):
    """Legge i nuovi messaggi da ntfy. Ritorna True se c'e' un posto libero."""
    global ultimo_id
    since = "latest" if primo_giro else (ultimo_id or "2m")
    url = "https://ntfy.sh/%s/json?poll=1&since=%s" % (NTFY_TOPIC, since)
    risposta = requests.get(url, timeout=20)
    testo = risposta.text
    risposta.close()

    trovato = False
    for riga in testo.split("\n"):
        riga = riga.strip()
        if not riga:
            continue
        try:
            m = json.loads(riga)
        except ValueError:
            continue
        if m.get("event") != "message":
            continue
        mid = m.get("id")
        ultimo_id = mid
        if mid in visti:
            continue
        visti.append(mid)
        if len(visti) > 20:
            visti.pop(0)
        if primo_giro:
            continue   # all'avvio non suono per i messaggi vecchi
        titolo = m.get("title", "")
        print("Notifica:", titolo)
        if m.get("priority") == 5 or "Prova avviso" in titolo:
            trovato = True
    return trovato


# --- Avvio ---
print("=== Avviso Treni - buzzer ===")
bip(1)
primo = True
errori = 0
while True:
    try:
        if not wifi.radio.connected:
            collega_wifi()
        posto = controlla(primo)
        if primo:
            print("In ascolto degli avvisi")
            bip(1)
            primo = False
        errori = 0
        colore(VERDE)
        if posto:
            allarme()
    except Exception as e:
        errori += 1
        print("Errore:", e)
        colore(GIALLO)
        if errori >= 5:
            print("Troppi errori, riavvio la scheda")
            time.sleep(2)
            microcontroller.reset()

    # attesa fino al prossimo controllo (il tasto BOOT spegne un eventuale allarme)
    fine = time.monotonic() + OGNI_QUANTO
    while time.monotonic() < fine:
        time.sleep(0.1)
