/*
  Avviso Treni - buzzer e LED con Wemos D1 mini (ESP8266)

  Resta in ascolto sul canale ntfy degli avvisi treni.
  Quando arriva una notifica di POSTO LIBERO (priorita' urgente):
    - il buzzer fa dei bip per 30 secondi
    - il LED lampeggia finche' non premi il pulsante
  Il pulsante spegne subito suono e LED.
  Reagisce anche alla notifica "Prova avviso" (per provarlo).

  Collegamenti (vedi istruzioni):
    D5 -> buzzer (tramite modulo o transistor)
    D6 -> LED (con resistenza da 220 ohm) -> GND
    D7 -> pulsante -> GND
*/

#include <ESP8266WiFi.h>
#include <WiFiClientSecure.h>

// ======== DA COMPILARE ========
const char* WIFI_NOME     = "NOME_DEL_TUO_WIFI";
const char* WIFI_PASSWORD = "PASSWORD_DEL_TUO_WIFI";
const char* NTFY_TOPIC    = "IL_TUO_CANALE_NTFY";
// ==============================

const int PIN_BUZZER   = D5;
const int PIN_LED      = D6;
const int PIN_PULSANTE = D7;

// Se il buzzer suona sempre e smette durante l'avviso, metti true
const bool BUZZER_ATTIVO_BASSO = false;

const unsigned long DURATA_SUONO_MS  = 30000;  // quanto suona
const unsigned long TIMEOUT_DATI_MS  = 100000; // ntfy manda un segnale ogni ~45 s

WiFiClientSecure client;
String ultimoId = "";
unsigned long ultimoDato = 0;

bool allarme = false;               // LED lampeggia
unsigned long suonaFinoA = 0;       // buzzer attivo fino a...
unsigned long inizioAllarme = 0;

void buzzer(bool acceso) {
  digitalWrite(PIN_BUZZER, (acceso != BUZZER_ATTIVO_BASSO) ? HIGH : LOW);
}

void bip(int volte) {
  for (int i = 0; i < volte; i++) {
    buzzer(true);  delay(120);
    buzzer(false); delay(120);
  }
}

void avviaAllarme() {
  Serial.println(">>> POSTO LIBERO! Allarme attivato");
  allarme = true;
  inizioAllarme = millis();
  suonaFinoA = millis() + DURATA_SUONO_MS;
}

void fermaAllarme() {
  allarme = false;
  suonaFinoA = 0;
  buzzer(false);
  digitalWrite(PIN_LED, LOW);
}

// Suono a gruppi di 3 bip e LED lampeggiante, senza bloccare il resto
void gestisciAllarme() {
  if (!allarme) return;
  unsigned long t = millis() - inizioAllarme;

  digitalWrite(PIN_LED, (t / 300) % 2 == 0 ? HIGH : LOW);

  if (millis() < suonaFinoA) {
    unsigned long fase = t % 1500;      // ciclo di 1,5 s
    bool on = (fase < 150) || (fase >= 250 && fase < 400) || (fase >= 500 && fase < 650);
    buzzer(on);
  } else {
    buzzer(false);
  }
}

void controllaPulsante() {
  static unsigned long premutoDa = 0;
  if (digitalRead(PIN_PULSANTE) == LOW) {
    if (premutoDa == 0) premutoDa = millis();
    if (millis() - premutoDa > 50 && allarme) {
      Serial.println("Allarme spento dal pulsante");
      fermaAllarme();
    }
  } else {
    premutoDa = 0;
  }
}

void connettiWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.print("Connessione al Wi-Fi");
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_NOME, WIFI_PASSWORD);
  unsigned long inizio = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - inizio < 30000) {
    delay(300);
    Serial.print(".");
    digitalWrite(LED_BUILTIN, !digitalRead(LED_BUILTIN));
    controllaPulsante();
  }
  digitalWrite(LED_BUILTIN, HIGH);  // LED interno spento
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print(" OK, IP ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println(" non riuscita, riprovo");
  }
}

bool connettiNtfy() {
  client.stop();
  client.setInsecure();   // non verifica il certificato (va bene per ricevere avvisi)
  client.setTimeout(10000);
  Serial.println("Connessione a ntfy.sh...");
  if (!client.connect("ntfy.sh", 443)) {
    Serial.println("Connessione a ntfy non riuscita");
    return false;
  }
  String percorso = String("/") + NTFY_TOPIC + "/json";
  if (ultimoId.length() > 0) percorso += "?since=" + ultimoId;  // non perdere avvisi
  client.print(String("GET ") + percorso + " HTTP/1.1\r\n" +
               "Host: ntfy.sh\r\n" +
               "User-Agent: AvvisoTreni-D1mini\r\n" +
               "Connection: keep-alive\r\n\r\n");
  ultimoDato = millis();
  Serial.println("In ascolto degli avvisi");
  bip(1);
  return true;
}

String valoreJson(const String& riga, const char* chiave) {
  String cerca = String("\"") + chiave + "\":\"";
  int i = riga.indexOf(cerca);
  if (i < 0) return "";
  i += cerca.length();
  int f = riga.indexOf('"', i);
  return f < 0 ? "" : riga.substring(i, f);
}

void leggiNtfy() {
  while (client.available()) {
    String riga = client.readStringUntil('\n');
    ultimoDato = millis();
    if (riga.indexOf("\"event\":\"message\"") < 0) continue;

    String id = valoreJson(riga, "id");
    if (id.length() > 0) ultimoId = id;

    String titolo = valoreJson(riga, "title");
    Serial.print("Notifica: ");
    Serial.println(titolo);

    bool urgente = riga.indexOf("\"priority\":5") >= 0;
    bool prova = titolo.indexOf("Prova avviso") >= 0;
    if (urgente || prova) avviaAllarme();
  }
}

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println();
  Serial.println("=== Avviso Treni - buzzer ===");
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_LED, OUTPUT);
  pinMode(PIN_PULSANTE, INPUT_PULLUP);
  pinMode(LED_BUILTIN, OUTPUT);
  buzzer(false);
  digitalWrite(PIN_LED, LOW);

  // Prova all'accensione: LED acceso e un bip
  digitalWrite(PIN_LED, HIGH);
  bip(1);
  delay(400);
  digitalWrite(PIN_LED, LOW);

  connettiWifi();
}

void loop() {
  controllaPulsante();
  gestisciAllarme();

  if (WiFi.status() != WL_CONNECTED) {
    connettiWifi();
    return;
  }

  if (!client.connected() || millis() - ultimoDato > TIMEOUT_DATI_MS) {
    if (!connettiNtfy()) {
      unsigned long attesa = millis();
      while (millis() - attesa < 10000) {   // aspetto 10 s senza bloccare l'allarme
        controllaPulsante();
        gestisciAllarme();
        delay(10);
      }
    }
    return;
  }

  leggiNtfy();
  delay(10);
}
