/*
 * SuryaSetu smart relay - ESP32 (Arduino core 2.x / 3.x)
 *
 * WIRING PRINCIPLE (red-team H7): the relay contact is wired IN PARALLEL with the household's own switch, and the
 * appliance's own float switch / thermostat stays in series. So the relay can only ADD a run (a pre-fill of the tank,
 * a pre-heat of the geyser) - it can never stop the household from using the appliance. This matches the model:
 * SuryaSetu may run a pump or geyser earlier than the household would, never later. Default state: OPEN.
 *
 * Modes
 *   CLOUD    96-block schedule over MQTT from the DT edge gateway (duty 0..1 = share of the block to pre-run)
 *   OVERRIDE one-tap from the household app or the local button: pre-run now for 30 min (or cancel a pre-run)
 *   LOCAL    no schedule for 30 min: pre-run in this relay's own solar-hour slot (same rule as suryasetu/edge.py)
 *   NOCLOCK  no valid time (power cut + no internet, no RTC): do nothing; the household keeps full control
 *
 * Time: NTP when online; an optional DS3231 RTC (define USE_DS3231) keeps local rules working after a power cut.
 * Security: MQTT with per-device username/password; TLS on 8883 when USE_TLS is defined (recommended in the field).
 *
 * Hardware (demo kit): ESP32 DevKit + 5 V relay module (or SSR/contactor) + push-button + status LED.
 *   GPIO 26 -> relay IN     GPIO 4 -> override button (to GND)     GPIO 2 -> LED     (I2C 21/22 -> DS3231, optional)
 * EV chargers are not switched by this relay: they are controlled through OCPP smart-charging profiles
 * (see suryasetu/ocpp.py, written to results/ocpp_profiles.json), because a plug relay cannot know the vehicle's state of charge.
 *
 * SAFETY: mains wiring must be done by a qualified electrician; use a contactor rated for the motor/heater current,
 * fuse the line, keep the relay board in an insulated enclosure.
 *
 * Libraries: PubSubClient (Nick O'Leary), ArduinoJson 7.x, Preferences (built in); RTClib (Adafruit) if USE_DS3231.
 */
#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include <time.h>
// #define USE_TLS
// #define USE_DS3231
#ifdef USE_TLS
#include <WiFiClientSecure.h>
#endif
#ifdef USE_DS3231
#include <RTClib.h>
RTC_DS3231 rtc;
bool haveRtc = false;
#endif

// ---------- configure -------------------------------------------------------------
const char* WIFI_SSID   = "YOUR_WIFI";
const char* WIFI_PASS   = "YOUR_PASS";
const char* MQTT_HOST   = "192.168.1.10";      // edge gateway / mosquitto
const char* MQTT_USER   = "meena-pump";         // per-device credentials (mosquitto password_file / ACL)
const char* MQTT_PASS   = "CHANGE-ME";
#ifdef USE_TLS
const int   MQTT_PORT   = 8883;
extern const char* CA_CERT;                     // broker CA, PEM
#else
const int   MQTT_PORT   = 1883;                 // bench only; use TLS in the field
#endif
const char* DT_ID       = "dt4417";
const char* RELAY_ID    = "meena-pump";         // matches results/relay_schedules_meena.json
const int   LOCAL_SLOT  = 42;                   // offline rule: this relay's own 30-min slot, 10:30-15:00
const char* DEVICE_KIND = "pump";               // pump | geyser
const char* TZ_INFO     = "IST-5:30";
const int PIN_RELAY = 26, PIN_BTN = 4, PIN_LED = 2;
const uint32_t OFFLINE_AFTER_MS = 30UL * 60UL * 1000UL;
const uint32_t OVERRIDE_MS      = 30UL * 60UL * 1000UL;
uint32_t DEMO_BLOCK_MS = 0;                     // demo mode: one block lasts DEMO_BLOCK_MS (0 = real time)

// ---------- state ------------------------------------------------------------------
#ifdef USE_TLS
WiFiClientSecure net;
#else
WiFiClient net;
#endif
PubSubClient mqtt(net);
Preferences prefs;
float duty[96];
float pMaxKw = 2.0;                             // from the schedule payload
bool haveSchedule = false;
uint32_t lastPlanMs = 0, overrideUntilMs = 0, demoStartMs = 0;
int demoBlock = 0;
String topicBase;
enum Mode { CLOUD, OVERRIDE, LOCAL, NOCLOCK };
Mode mode = LOCAL;
bool relayOn = false;

bool nowTm(struct tm* t) {
  if (getLocalTime(t, 50)) return true;                     // NTP-synced system clock
#ifdef USE_DS3231
  if (haveRtc) {                                            // RTC keeps time across a power cut without internet
    DateTime n = rtc.now();
    time_t e = n.unixtime();
    localtime_r(&e, t);
    return true;
  }
#endif
  return false;
}

int currentBlock() {
  if (DEMO_BLOCK_MS > 0) return (demoBlock + (millis() - demoStartMs) / DEMO_BLOCK_MS) % 96;
  struct tm t;
  if (!nowTm(&t)) return -1;
  return (t.tm_hour * 60 + t.tm_min) / 15;
}
float secondsIntoBlock() {
  if (DEMO_BLOCK_MS > 0) return ((millis() - demoStartMs) % DEMO_BLOCK_MS) / 1000.0f * (900.0f * 1000.0f / DEMO_BLOCK_MS);
  struct tm t;
  if (!nowTm(&t)) return 0;
  return (t.tm_min % 15) * 60 + t.tm_sec;
}

// Local fallback (mirror of suryasetu/edge.py): pre-run in this relay's own staggered solar-hour slot.
bool localPreRun(int b) {
  if (b < 0) return false;                                  // no clock: never pre-run blind
  return b >= LOCAL_SLOT && b < LOCAL_SLOT + 2;
}

void setRelay(bool on) {
  relayOn = on;
  digitalWrite(PIN_RELAY, on ? HIGH : LOW);
  digitalWrite(PIN_LED, on ? HIGH : LOW);
}

void saveSchedule() {
  prefs.begin("suryasetu", false);
  prefs.putBytes("duty", duty, sizeof(duty));
  prefs.putFloat("pmax", pMaxKw);
  prefs.putBool("have", true);
  prefs.end();
}
void loadSchedule() {
  prefs.begin("suryasetu", true);
  haveSchedule = prefs.getBool("have", false);
  if (haveSchedule) { prefs.getBytes("duty", duty, sizeof(duty)); pMaxKw = prefs.getFloat("pmax", 2.0); }
  prefs.end();
}

void onMessage(char* topic, byte* payload, unsigned int len) {
  String t(topic);
  JsonDocument doc;
  if (deserializeJson(doc, payload, len)) return;
  if (t.endsWith("/schedule")) {
    JsonArray a = doc["duty"].as<JsonArray>();
    if (a.size() != 96) return;
    for (int i = 0; i < 96; i++) duty[i] = constrain(a[i].as<float>(), 0.0f, 1.0f);
    if (doc["p_max_kw"].is<float>()) pMaxKw = doc["p_max_kw"].as<float>();
    haveSchedule = true;
    lastPlanMs = millis();
    if (doc["demo_block_ms"].is<uint32_t>()) {
      DEMO_BLOCK_MS = doc["demo_block_ms"].as<uint32_t>();
      demoBlock = doc["start_block"] | 0;
      demoStartMs = millis();
    }
    saveSchedule();
  } else if (t.endsWith("/override")) {
    uint32_t mins = doc["minutes"] | 30;
    overrideUntilMs = mins ? millis() + mins * 60UL * 1000UL : 0;
  } else if (t.endsWith("/heartbeat")) {
    lastPlanMs = millis();
  }
}

void ensureMqtt() {
  if (mqtt.connected()) return;
  String cid = String("relay-") + RELAY_ID;
  if (mqtt.connect(cid.c_str(), MQTT_USER, MQTT_PASS)) {
    mqtt.subscribe((topicBase + "/schedule").c_str(), 1);
    mqtt.subscribe((topicBase + "/override").c_str(), 1);
    mqtt.subscribe((String("suryasetu/") + DT_ID + "/heartbeat").c_str());
  }
}

void publishState(int b) {
  static uint32_t last = 0;
  if (millis() - last < 5000 || !mqtt.connected()) return;
  last = millis();
  JsonDocument doc;
  doc["relay"] = RELAY_ID;
  doc["block"] = b;
  doc["prerun"] = relayOn;
  doc["kw"] = relayOn ? pMaxKw : 0.0;               // replace with a PZEM reading if fitted
  const char* m[] = {"cloud", "override", "local", "noclock"};
  doc["mode"] = m[mode];
  char buf[200];
  size_t n = serializeJson(doc, buf);
  mqtt.publish((topicBase + "/state").c_str(), (const uint8_t*)buf, n, false);
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_RELAY, OUTPUT);
  pinMode(PIN_LED, OUTPUT);
  pinMode(PIN_BTN, INPUT_PULLUP);
  setRelay(false);                                  // open: the household is in control
  topicBase = String("suryasetu/") + DT_ID + "/relay/" + RELAY_ID;
  loadSchedule();
#ifdef USE_DS3231
  haveRtc = rtc.begin() && !rtc.lostPower();
#endif
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  configTzTime(TZ_INFO, "pool.ntp.org", "time.google.com");
#ifdef USE_TLS
  net.setCACert(CA_CERT);
#endif
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(2048);
  mqtt.setCallback(onMessage);
  Serial.println("SuryaSetu relay ready");
}

void loop() {
  if (WiFi.status() == WL_CONNECTED) { ensureMqtt(); mqtt.loop(); }
#ifdef USE_DS3231
  static uint32_t lastRtcSync = 0;                  // keep the RTC disciplined to NTP while online
  struct tm tt;
  if (millis() - lastRtcSync > 3600000UL && getLocalTime(&tt, 10)) { rtc.adjust(DateTime(mktime(&tt))); haveRtc = true; lastRtcSync = millis(); }
#endif
  static bool btnPrev = HIGH;
  bool btn = digitalRead(PIN_BTN);
  if (btnPrev == HIGH && btn == LOW) {               // one-tap: start a 30-min run now, or cancel one
    overrideUntilMs = (overrideUntilMs > millis()) ? 0 : millis() + OVERRIDE_MS;
    if (mqtt.connected()) mqtt.publish((topicBase + "/state").c_str(), "{\"event\":\"override\"}");
  }
  btnPrev = btn;

  int b = currentBlock();
  bool cloudFresh = haveSchedule && (millis() - lastPlanMs < OFFLINE_AFTER_MS || DEMO_BLOCK_MS > 0);
  bool on;
  if (overrideUntilMs > millis()) { mode = OVERRIDE; on = true; }
  else if (b < 0) { mode = NOCLOCK; on = false; }   // unknown time: household control only
  else if (cloudFresh) { mode = CLOUD; on = secondsIntoBlock() < duty[b] * 900.0f; }
  else { mode = LOCAL; on = localPreRun(b); }
  if (on != relayOn) setRelay(on);
  publishState(b);
  delay(200);
}
