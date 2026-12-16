// =====================================================================
//  ESP32 PV node - hardware and behaviour settings
//  (Wi-Fi / MQTT credentials go in secrets.h, see secrets.example.h)
// =====================================================================
#pragma once

// ---------------------------------------------------------------- identity
#define PANEL_ID            "panel1"

// ---------------------------------------------------------------- pins
// Use ADC1 pins only (GPIO32-39): ADC2 does not work while Wi-Fi is on.
#define TEMP_PIN            4      // DS18B20 data (4.7k pull-up to 3.3V)
#define LIGHT_PIN           34     // TEMT6000 SIG (module powered from 3.3V!)
#define VOLTAGE_PIN         35     // voltage module S -> 21k -> ADC, 10k to GND
#define CURRENT_PIN         32     // ACS712 OUT -> 10k -> ADC, 10k to GND
#define CAL_BUTTON_PIN      0      // BOOT button: press within 3 s after start-up to re-zero current

// ---------------------------------------------------------------- voltage
// Voltage module: 30k / 7.5k. The external 21k + 10k divider is in parallel
// with the 7.5k resistor, so the module no longer divides by 5:
//   7.5k || 31k = 6.04k  ->  module ratio = 6.04 / 36.04 = 0.1676
//   external ratio = 10 / 31 = 0.3226
//   total = 0.05406  ->  factor = 18.50   (NOT 5 x 3.1 = 15.5)
// Panel Voc 21.96 V -> 1.19 V at the ADC.
#define VOLTAGE_FACTOR      18.50f
// Trim after comparing with a multimeter: measured_V / reported_V
#define VOLTAGE_GAIN_CORR   1.000f

// ---------------------------------------------------------------- current
// ACS712-20A: 100 mV/A at 5 V supply, halved by the 10k/10k divider.
#define CURRENT_SENSITIVITY_MV_PER_A   50.0f
// Trim after comparing with a multimeter: measured_A / reported_A
#define CURRENT_GAIN_CORR   1.000f
// Currents below this are treated as zero (sensor noise floor)
#define CURRENT_DEADBAND_A  0.02f

// ---------------------------------------------------------------- sampling
#define ADC_OVERSAMPLE        32     // ADC reads averaged per sample
#define SAMPLE_PERIOD_MS      200    // one sample of V, I, light every 200 ms
#define PUBLISH_INTERVAL_S    30     // average + publish every 30 s (changeable by MQTT)
#define STATUS_INTERVAL_S     60     // device status heartbeat
#define READINGS_PRINT_MS     2000   // detailed Serial readout (as in the hardware test sketch), 0 = off

// ---------------------------------------------------------------- safety limits
#define PANEL_VOC_V           21.96f
#define OVERVOLTAGE_V         (PANEL_VOC_V * 1.15f)  // reading above this = wiring / divider problem
#define ADC_SATURATION_MV     3100   // ADC input close to its 3.3 V limit
#define OVERTEMP_C            85.0f  // module back temperature limit
#define TEMP_MAX_AGE_MS       300000 // reuse last valid temperature for up to 5 min

// ---------------------------------------------------------------- time
// Egypt (EET, UTC+2, summer time from the last Friday of April to the last
// Thursday of October). Timestamps are sent as local time.
#define TZ_INFO             "EET-2EEST,M4.5.5/0,M10.5.4/24"
#define NTP_SERVER_1        "pool.ntp.org"
#define NTP_SERVER_2        "time.google.com"
