# secrets_example.py
# Template for your Wi-Fi and MQTT credentials.
# On the Pico: rename this file to secrets.py and enter your own values.
# Never upload your real secrets.py to GitHub.

WIFI_SSID = "YourNetwork"
WIFI_PASSWORD = "YourPassword"
WIFI_HOSTNAME = "PicoEnviro"

# Regulatory radio domain for the CYW43 chip (optional).
# If missing, config.WIFI_COUNTRY_DEFAULT applies.
WIFI_COUNTRY = "DE"

# Home Assistant user for the Mosquitto broker (only needed with MQTT_ENABLED).
MQTT_USER = "YourMqttUser"
MQTT_PASSWORD = "YourMqttPassword"
