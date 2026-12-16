// Copy this file to secrets.h (same folder) and fill in your values.
// secrets.h is ignored by git.
#pragma once

#define WIFI_SSID       "your-wifi-name"
#define WIFI_PASSWORD   "your-wifi-password"

// IP address of the PC running docker compose (ipconfig -> IPv4 Address)
#define MQTT_HOST       "192.168.1.100"
// Port of the Docker Mosquitto broker (MQTT_PORT in the repo's .env, default 1883)
#define MQTT_PORT       1883
// Leave empty for the development broker (anonymous)
#define MQTT_USER       ""
#define MQTT_PASSWORD   ""
