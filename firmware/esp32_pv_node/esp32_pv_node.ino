// =====================================================================
//  Solar PV Panel Performance Digital Twin - ESP32 edge node
//
//  Reads panel voltage, current, light and back-of-module temperature,
//  averages them, and publishes one JSON message per interval to
//      pv/<PANEL_ID>/telemetry
//  in the data contract used by the Python twin engine:
//      {"ts":"2026-12-16T12:00:00","v":17.92,"i":1.051,"light_mv":2410.0,"t_back":41.3}
//
//  Other topics
//      pv/<PANEL_ID>/status  (retained)  online/offline, Wi-Fi, warnings
//      pv/<PANEL_ID>/cmd                 commands: calibrate_zero, interval=<s>,
//                                        status, reboot
//
//  Serial Monitor (115200): a detailed readout every 2 s, as in the hardware
//  test sketch, plus one [data] line per published average.
//
//  Libraries: OneWire, DallasTemperature, PubSubClient (Nick O'Leary)
// =====================================================================

#include <WiFi.h>
#include <PubSubClient.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <Preferences.h>
#include <time.h>

#include "config.h"

#if __has_include("secrets.h")
#include "secrets.h"
#else
#error "Copy secrets.example.h to secrets.h and fill in your Wi-Fi and MQTT settings"
#endif

// ---------------------------------------------------------------- topics
const String TOPIC_TELEMETRY = String("pv/") + PANEL_ID + "/telemetry";
const String TOPIC_STATUS    = String("pv/") + PANEL_ID + "/status";
const String TOPIC_CMD       = String("pv/") + PANEL_ID + "/cmd";

// ---------------------------------------------------------------- objects
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);
OneWire oneWire(TEMP_PIN);
DallasTemperature tempSensor(&oneWire);
Preferences prefs;

// ---------------------------------------------------------------- state
float currentZero_mV = NAN;          // ACS712 output at 0 A (after divider)
uint32_t publishInterval_s = PUBLISH_INTERVAL_S;

// running sums for the current publish window
double sumV = 0, sumI = 0, sumLight = 0;
uint32_t nSamples = 0;
float maxAdcVoltage_mV = 0;
float maxLight_mV = 0;

// temperature (DS18B20 is read asynchronously)
float lastTemp_C = NAN;
uint32_t lastTempAt = 0;
uint32_t tempRequestedAt = 0;
bool tempPending = false;

uint32_t lastSampleAt = 0;
uint32_t windowStartedAt = 0;
uint32_t lastStatusAt = 0;
uint32_t lastMqttAttemptAt = 0;
uint32_t lastPrintAt = 0;
bool timeSynced = false;

// warning flags (reported in the status message)
bool warnOvervoltage = false;
bool warnAdcSaturated = false;
bool warnLightSaturated = false;
bool warnOvertemp = false;
bool warnTempSensor = false;
bool warnNoZero = false;

// =====================================================================
//  Measurements
// =====================================================================

// Average of several calibrated ADC readings [mV]
float readMilliVolts(uint8_t pin, int samples = ADC_OVERSAMPLE) {
  uint32_t total = 0;
  for (int k = 0; k < samples; k++) {
    total += analogReadMilliVolts(pin);
  }
  return (float)total / samples;
}

float adcToPanelVoltage(float adc_mV) {
  return adc_mV / 1000.0f * VOLTAGE_FACTOR * VOLTAGE_GAIN_CORR;
}

float adcToCurrent(float adc_mV) {
  if (isnan(currentZero_mV)) return NAN;
  float amps = (adc_mV - currentZero_mV) / CURRENT_SENSITIVITY_MV_PER_A * CURRENT_GAIN_CORR;
  if (amps < CURRENT_DEADBAND_A) amps = 0;   // noise / small negative offset
  return amps;
}

// Zero-current calibration: NO current may flow through the ACS712
// (panel disconnected or fully covered).
float calibrateCurrentZero() {
  Serial.println("[cal] measuring ACS712 zero, make sure no current flows...");
  double total = 0;
  const int rounds = 100;
  for (int k = 0; k < rounds; k++) {
    total += readMilliVolts(CURRENT_PIN, 16);
    delay(5);
  }
  float zero = total / rounds;
  prefs.putFloat("i_zero_mv", zero);
  Serial.printf("[cal] zero = %.1f mV (saved)\n", zero);
  return zero;
}

void takeSample() {
  float v_mV = readMilliVolts(VOLTAGE_PIN);
  float i_mV = readMilliVolts(CURRENT_PIN);
  float light_mV = readMilliVolts(LIGHT_PIN);

  float volts = adcToPanelVoltage(v_mV);
  float amps = adcToCurrent(i_mV);

  maxAdcVoltage_mV = max(maxAdcVoltage_mV, max(v_mV, i_mV));
  maxLight_mV = max(maxLight_mV, light_mV);
  if (volts > OVERVOLTAGE_V) warnOvervoltage = true;

  sumV += volts;
  sumI += isnan(amps) ? 0 : amps;
  sumLight += light_mV;
  nSamples++;
}

void serviceTemperature() {
  uint32_t now = millis();
  if (!tempPending) {
    tempSensor.requestTemperatures();          // non-blocking (see setup)
    tempRequestedAt = now;
    tempPending = true;
  } else if (now - tempRequestedAt >= 800) {   // 12-bit conversion takes 750 ms
    float t = tempSensor.getTempCByIndex(0);
    tempPending = false;
    if (t == DEVICE_DISCONNECTED_C || t < -40 || t > 125) {
      warnTempSensor = true;
      return;
    }
    warnTempSensor = false;
    lastTemp_C = t;
    lastTempAt = now;
    warnOvertemp = t > OVERTEMP_C;
  }
}

// =====================================================================
//  Networking
// =====================================================================

void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.printf("[wifi] connecting to %s", WIFI_SSID);
  uint32_t start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < 20000) {
    delay(500);
    Serial.print('.');
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("[wifi] connected, IP %s, RSSI %d dBm\n",
                  WiFi.localIP().toString().c_str(), WiFi.RSSI());
  } else {
    Serial.println("[wifi] not connected yet, will keep retrying in the background");
  }
}

bool currentTimestamp(char *buf, size_t len) {
  struct tm t;
  if (!getLocalTime(&t, 10)) return false;
  strftime(buf, len, "%Y-%m-%dT%H:%M:%S", &t);
  return true;
}

void publishStatus(const char *state) {
  char warnings[160] = "";
  auto add = [&](bool flag, const char *name) {
    if (!flag) return;
    if (warnings[0]) strlcat(warnings, ",", sizeof(warnings));
    strlcat(warnings, "\"", sizeof(warnings));
    strlcat(warnings, name, sizeof(warnings));
    strlcat(warnings, "\"", sizeof(warnings));
  };
  add(warnOvervoltage, "overvoltage");
  add(warnAdcSaturated, "adc_saturated");
  add(warnLightSaturated, "light_saturated");
  add(warnOvertemp, "overtemperature");
  add(warnTempSensor, "temp_sensor_error");
  add(warnNoZero, "current_not_calibrated");
  add(!timeSynced, "time_not_synced");

  char payload[400];
  snprintf(payload, sizeof(payload),
           "{\"state\":\"%s\",\"ip\":\"%s\",\"rssi\":%d,\"uptime_s\":%lu,"
           "\"interval_s\":%lu,\"i_zero_mv\":%.1f,\"t_back\":%.2f,\"warnings\":[%s]}",
           state, WiFi.localIP().toString().c_str(), WiFi.RSSI(),
           (unsigned long)(millis() / 1000), (unsigned long)publishInterval_s,
           isnan(currentZero_mV) ? -1.0f : currentZero_mV,
           isnan(lastTemp_C) ? -127.0f : lastTemp_C, warnings);
  mqtt.publish(TOPIC_STATUS.c_str(), payload, true);
  Serial.printf("[mqtt] status %s\n", payload);
}

void onMqttMessage(char *topic, byte *payload, unsigned int length) {
  String cmd;
  for (unsigned int k = 0; k < length; k++) cmd += (char)payload[k];
  cmd.trim();
  Serial.printf("[cmd] %s\n", cmd.c_str());

  if (cmd == "calibrate_zero") {
    currentZero_mV = calibrateCurrentZero();
    warnNoZero = false;
  } else if (cmd.startsWith("interval=")) {
    long s = cmd.substring(9).toInt();
    if (s >= 5 && s <= 3600) {
      publishInterval_s = s;
      prefs.putUInt("interval_s", publishInterval_s);
    }
  } else if (cmd == "reboot") {
    publishStatus("rebooting");
    delay(200);
    ESP.restart();
  }
  publishStatus("online");   // every command is answered with the current status
}

void serviceMqtt() {
  if (mqtt.connected()) {
    mqtt.loop();
    return;
  }
  if (WiFi.status() != WL_CONNECTED) return;
  if (millis() - lastMqttAttemptAt < 5000) return;   // retry every 5 s
  lastMqttAttemptAt = millis();

  String clientId = String("pv-node-") + PANEL_ID;
  const char *willMsg = "{\"state\":\"offline\"}";
  const char *user = strlen(MQTT_USER) ? MQTT_USER : nullptr;
  const char *pass = strlen(MQTT_USER) ? MQTT_PASSWORD : nullptr;

  Serial.printf("[mqtt] connecting to %s:%d ... ", MQTT_HOST, MQTT_PORT);
  if (mqtt.connect(clientId.c_str(), user, pass, TOPIC_STATUS.c_str(), 1, true, willMsg)) {
    Serial.println("ok");
    mqtt.subscribe(TOPIC_CMD.c_str());
    publishStatus("online");
  } else {
    Serial.printf("failed (state %d)\n", mqtt.state());
  }
}

// =====================================================================
//  Publishing
// =====================================================================

void publishTelemetry() {
  if (nSamples == 0) return;

  float v = sumV / nSamples;
  float i = sumI / nSamples;
  float light = sumLight / nSamples;
  sumV = sumI = sumLight = 0;
  nSamples = 0;

  warnAdcSaturated = maxAdcVoltage_mV > ADC_SATURATION_MV;
  warnLightSaturated = maxLight_mV > ADC_SATURATION_MV;
  maxAdcVoltage_mV = maxLight_mV = 0;

  char ts[24];
  timeSynced = currentTimestamp(ts, sizeof(ts));
  bool tempValid = !isnan(lastTemp_C) && millis() - lastTempAt < TEMP_MAX_AGE_MS;

  Serial.printf("[data] V=%.2f V  I=%.3f A  P=%.2f W  light=%.0f mV  T=%.2f C\n",
                v, i, v * i, light, tempValid ? lastTemp_C : NAN);

  // The twin needs a timestamp, a current zero and a temperature
  if (!timeSynced)       { Serial.println("[data] skipped: time not synced"); return; }
  if (isnan(currentZero_mV)) { Serial.println("[data] skipped: current not calibrated"); return; }
  if (!tempValid)        { Serial.println("[data] skipped: no valid temperature"); return; }
  if (!mqtt.connected()) { Serial.println("[data] skipped: MQTT not connected"); return; }

  char payload[160];
  snprintf(payload, sizeof(payload),
           "{\"ts\":\"%s\",\"v\":%.3f,\"i\":%.4f,\"light_mv\":%.1f,\"t_back\":%.2f}",
           ts, v, i, light, lastTemp_C);
  bool ok = mqtt.publish(TOPIC_TELEMETRY.c_str(), payload);
  Serial.printf("[mqtt] %s %s\n", ok ? "sent" : "FAILED", payload);
}

// Detailed readout on the Serial Monitor, same layout as the hardware test
// sketch. Instantaneous values (not the published averages): use it for
// wiring checks and for calibration against a multimeter.
void printReadings() {
  int lightRaw = analogRead(LIGHT_PIN);
  int voltageRaw = analogRead(VOLTAGE_PIN);
  int currentRaw = analogRead(CURRENT_PIN);
  float light_mV = readMilliVolts(LIGHT_PIN);
  float voltageADC_mV = readMilliVolts(VOLTAGE_PIN);
  float currentADC_mV = readMilliVolts(CURRENT_PIN);
  float panelVoltage = adcToPanelVoltage(voltageADC_mV);
  float current = adcToCurrent(currentADC_mV);

  Serial.println();
  Serial.println("================================");
  Serial.println("      SOLAR PV READINGS");
  Serial.println("================================");
  Serial.print("Panel Temperature: ");
  if (isnan(lastTemp_C) || warnTempSensor) Serial.println("Sensor Error");
  else Serial.printf("%.2f C\n", lastTemp_C);
  Serial.printf("Light Raw Value: %d\n", lightRaw);
  Serial.printf("Light ADC Voltage: %.0f mV\n", light_mV);
  Serial.printf("Voltage ADC Raw: %d\n", voltageRaw);
  Serial.printf("ADC Voltage: %.3f V\n", voltageADC_mV / 1000.0f);
  Serial.printf("Panel Voltage: %.2f V\n", panelVoltage);
  Serial.printf("Current ADC Raw: %d\n", currentRaw);
  Serial.printf("Current ADC Voltage: %.1f mV (zero %.1f mV)\n", currentADC_mV, currentZero_mV);
  if (isnan(current)) {
    Serial.println("Current: not calibrated");
  } else {
    Serial.printf("Current: %.3f A\n", current);
    Serial.printf("Power: %.2f W\n", panelVoltage * current);
  }
  Serial.printf("Wi-Fi: %s | MQTT: %s\n",
                WiFi.status() == WL_CONNECTED ? "connected" : "not connected",
                mqtt.connected() ? "connected" : "not connected");
  Serial.println("================================");
}

// =====================================================================
//  Setup / loop
// =====================================================================

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println("\n=== SOLAR PV DIGITAL TWIN - ESP32 NODE ===");

  analogReadResolution(12);
  analogSetPinAttenuation(VOLTAGE_PIN, ADC_11db);
  analogSetPinAttenuation(CURRENT_PIN, ADC_11db);
  analogSetPinAttenuation(LIGHT_PIN, ADC_11db);
  pinMode(CAL_BUTTON_PIN, INPUT_PULLUP);

  tempSensor.begin();
  tempSensor.setResolution(12);
  tempSensor.setWaitForConversion(false);   // read asynchronously in loop()

  prefs.begin("pvnode", false);
  publishInterval_s = prefs.getUInt("interval_s", PUBLISH_INTERVAL_S);

  // Current zero: reuse the saved value, so a reboot in daylight (current
  // flowing) does not corrupt it. Press BOOT within 3 s after start-up to
  // re-calibrate (holding BOOT *during* reset would enter flash mode instead).
  bool recalibrate = !prefs.isKey("i_zero_mv");
  if (!recalibrate) {
    Serial.println("[cal] press BOOT within 3 s to re-zero the current sensor...");
    uint32_t start = millis();
    while (millis() - start < 3000) {
      if (digitalRead(CAL_BUTTON_PIN) == LOW) { recalibrate = true; break; }
      delay(10);
    }
  }
  if (recalibrate) {
    delay(1000);
    currentZero_mV = calibrateCurrentZero();
  } else {
    currentZero_mV = prefs.getFloat("i_zero_mv", NAN);
    Serial.printf("[cal] using saved current zero %.1f mV "
                  "(press BOOT after reset or send 'calibrate_zero' to redo)\n", currentZero_mV);
  }
  warnNoZero = isnan(currentZero_mV);

  connectWiFi();
  configTzTime(TZ_INFO, NTP_SERVER_1, NTP_SERVER_2);

  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(512);
  mqtt.setCallback(onMqttMessage);

  windowStartedAt = lastSampleAt = millis();
}

void loop() {
  uint32_t now = millis();

  serviceMqtt();
  serviceTemperature();

  if (now - lastSampleAt >= SAMPLE_PERIOD_MS) {
    lastSampleAt = now;
    takeSample();
  }

  if (now - windowStartedAt >= publishInterval_s * 1000UL) {
    windowStartedAt = now;
    publishTelemetry();
  }

  if (READINGS_PRINT_MS > 0 && now - lastPrintAt >= READINGS_PRINT_MS) {
    lastPrintAt = now;
    printReadings();
  }

  if (mqtt.connected() && now - lastStatusAt >= STATUS_INTERVAL_S * 1000UL) {
    lastStatusAt = now;
    publishStatus("online");
  }
}
