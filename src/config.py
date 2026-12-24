# config.py
# Zentrale Konfiguration. Alles, was du beim Kalibrieren oder Umbauen anfasst,
# steht hier - nicht verstreut im Code.

# ── I2C (BME688 + LTR-559) ────────────────────────────────
# Enviro+ Pack: Breakout-Garden-Bus auf GP4/GP5.
I2C_SDA = 4
I2C_SCL = 5
BME_ADDRESS = 0x77
# Angeglichen an das BME690-Projekt (2026-09-xx), um die Gaswiderstands-
# Charakteristik zwischen beiden Geraeten vergleichbarer zu machen.
# Bibliotheks-Default waere 300 C / 100 ms - bewusst abweichend gesetzt.
BME_HEATER_TEMP_C = 320
BME_HEATER_DURATION_MS = 150
# LTR-559 hat eine feste Adresse und wird vom Treiber selbst gesetzt.

# ── Mikrofon ──────────────────────────────────────────────
# Analoges MEMS-Mic. Laut Enviro+-Schaltplan liegt MIC_OUT auf ADC0 = GP26 (bestaetigt).
MIC_ADC_PIN = 26
MIC_SAMPLES = 512        # Samples pro Pegelmessung (Burst)
# sensors.py rechnet mit den echten 12-Bit-ADC-Werten (read_u16() >> 4),
# damit die RMS-Berechnung mit Ganzzahlen statt Heap-Floats auskommt.
# Vollausschlag daher 2048 statt 32768 - dBFS-Werte bleiben praktisch gleich.
MIC_FULLSCALE = 2048     # halber 12-Bit-ADC-Hub (0..4095)
MIC_DB_TRIM = 0.0        # optionaler Offset in dB, rein kosmetisch
MIC_TONE_MIN_DBFS = -58.0  # Ton-Analyse (tone.py) nur oberhalb dieses Pegels - spart Rechenzeit

# ── RGB-LED (oben mittig am LCD) ──────────────────────────
LED_R = 6
LED_G = 7
LED_B = 10               # per REPL-Test bestaetigt (nicht GP8 - die PDF-Text-
                          # extraktion des Schaltplans hatte hier geirrt)
LED_INVERT = True        # gemeinsame Anode -> invertiert ansteuern
# Ampelfarbe nur in der Datenansicht, im Bildschirmschoner und in der
# Aufwaermphase aus. Helligkeit als Tastverhaeltnis 0..1 (16-Bit-PWM);
# 0.002 = 0,2 %, per REPL-Test bei Tag und im Dunkeln gut erkennbar.
LED_IAQ_DUTY = 0.002
LED_YELLOW_GREEN = 0.7   # Gruenanteil fuer Gelb (Rot = 1.0)

# ── Buttons ───────────────────────────────────────────────
BTN_A = 12   # Einfachklick: Daten <-> Augen, Doppelklick: Display drehen
BTN_B = 13   # WLAN/Webserver an/aus; setzt den WLAN-Zeitplan bis zum
             # naechsten Schaltpunkt aus
BTN_X = 14   # naechste Seite
BTN_Y = 15   # vorige Seite

# ── Display ───────────────────────────────────────────────
BRIGHTNESS = 0.8         # Backlight Datenansicht 0.0..1.0 (gamma-korrigiert)

# Bildschirmschoner "Augen" (eyes.py). Helligkeit stufenlos nach Umgebungs-
# licht: Punkte (Lux, Helligkeit), dazwischen linear, ausserhalb konstant.
# Lux-Messung 2026-11-11 am Schreibtisch (Display aus): tagsueber 8,5-9,7,
# am Fenster 40-218, nachts ~0-4. Am Geraet abgestimmt (Variante 1):
# mindestens 0.6 (24 %). Keine eigene Nachtstufe: am Schreibtisch misst der
# Sensor abends mit Lampe ebenfalls ~0 Lux, eine Nachtstufe griff dann schon
# am Abend. Eigenlicht der Augen kommt am Sensor praktisch nicht an (0 Lux
# bei leuchtenden Augen gemessen).
EYES_BRIGHTNESS_CURVE = ((9, 0.60), (60, 0.70), (250, 0.90))
EYES_SMOOTH = 0.35            # Anteil pro Messung (alle 3 s), ~90 % nach 15 s
# Schlafmodus: im Schlaffenster (SLEEP_FROM bis SLEEP_UNTIL, Ortszeit, braucht
# NTP) schliessen die Augen bis auf einen schmalen Streifen; Backlight dann
# fest auf diesem Wert statt nach Lichtkurve. Die weissen Flaechen sind dann
# fast weg - die Kontur bleibt auch bei dieser Stufe gut sichtbar.
# Das Fenster ist bewusst frueher als die WLAN-Nachtabschaltung (00:00).
SLEEP_FROM = (23, 0)
SLEEP_UNTIL = (6, 0)
EYES_SLEEP_BRIGHTNESS = 0.6   # ~24 % Tastverhaeltnis (am Geraet abgestimmt)
EYES_FRAME_MS = 80            # 12,5 Bilder/s; ein Vollbild-Update dauert ~45 ms
# Brauen und Mund (face.py). Wird erst beim ersten Augen-Modus geladen, und
# nur, wenn dann mindestens EYES_FACE_MIN_FREE Byte Heap frei sind.
EYES_FACE = True
EYES_FACE_MIN_FREE = 40000
EYES_YAWN_FROM = (21, 30)     # ab hier gelegentlich Gaehnen (Ortszeit)
EYES_YAWN_MEAN_S = 600        # im Mittel alle 10 min (zufaellig)
EYES_KISS_FROM = (18, 0)      # Kuss nur abends bei guter Luft und Ruhe
EYES_KISS_UNTIL = (23, 0)
EYES_KISS_MEAN_S = 900        # im Mittel alle 15 min (zufaellig)

# Augenweiss nach Tageszeit (sun.py), synchron zu Sonnenauf-/-untergang.
# Sonnenzeiten werden lokal berechnet (Breite/Laenge, Ortszeit) - kein Internet.
# Brauen, Mund und Herzen werden passend mitgedimmt; die Konturfarbe (Luftguete)
# bleibt. Abstimmung am Geraet: EYES_TONE_FORCE = 0 / 1 / 2 zeigt die Stufe fest.
EYES_TONE = True
LATITUDE = 53.69              # Standort (2 Nachkommastellen reichen)
LONGITUDE = 9.67
EYES_WHITE_DAY = (255, 255, 255)     # tagsueber: helles Weiss
EYES_WHITE_EVENING = (235, 200, 150) # abends: warmweiss, gedimmt
EYES_WHITE_NIGHT = (80, 56, 32)      # nachts: kleinste noch sichtbare Stufe
EYES_TONE_SUN_MARGIN_MIN = 30        # Abend beginnt so lange vor Sonnenuntergang; morgens +- um den Aufgang
EYES_TONE_EVENING_LATEST = (20, 0)   # ... aber spaetestens hier (Sommer)
EYES_TONE_RAMP_MIN = 60              # Ueberblendung Tag -> Abend
EYES_TONE_NIGHT_AT = (22, 0)         # ab hier Nacht-Stufe (Ueberblendung 30 min davor)
EYES_TONE_FORCE = None               # Test: 0 = Tag, 1 = Abend, 2 = Nacht (fest), None = automatisch

# Doppelklick auf Taste A dreht die Anzeige um 90 Grad weiter. Ein
# Einfachklick wird erst nach DOUBLE_CLICK_MS ausgefuehrt - erst dann steht
# fest, dass kein zweiter Klick kommt.
DOUBLE_CLICK_MS = 350
# Drehfolge. Dreht 90 auf deinem Board gegen den Uhrzeigersinn, hier
# (0, 270, 180, 90) eintragen.
ROTATIONS = (0, 90, 180, 270)
ROTATION_FILE = "rotation.txt"   # letzte Lage, uebersteht einen Neustart

# ── Kalibrierung Klima ────────────────────────────────────
# TEMP_OFFSET wird vom Rohwert ABGEZOGEN (Sensor liest durch Eigenwaerme zu hoch).
# Ein einziger Wert (Kalibrierpaket 2026-09-24): Die Hauptwaerme kommt vom
# gesockelten Pico (CPU + WLAN, Powersave aus) und bleibt konstant. Das
# Backlight laeuft nur kurz nach Neustart bzw. beim Nachsehen; die fruehere
# ON/OFF-Umschaltung sprang sofort, waehrend die Waerme sich ueber Minuten
# aendert, und erzeugte dadurch groessere Fehler als ein fester Wert.
# Abgleich 23./24.09. gegen SwitchBot (Fensterbank) und Wandsensor:
# +0.8/+1.0/+1.3 bzw. +1.2/+1.2/+0.8 C ueber altem OFF-Wert 4.35.
# Bei laengerem Backlight-Betrieb (>~20 min) liest das Geraet zu hoch.
# ACHTUNG (2026-11-10): Mit dem Augen-Bildschirmschoner laeuft das Backlight
# dauerhaft (schwach) und die CPU zeichnet laufend. Wert nach einigen Tagen
# gegen die Referenz neu abgleichen.
TEMP_OFFSET = 5.4
# Feuchte wird physikalisch ueber Magnus auf die korrigierte Temperatur zurueckgerechnet
# (siehe sensors.py). HUMIDITY_TRIM ist nur die letzte empirische Feinjustage
# gegen dein Referenzgeraet (SwitchBot/Enviro+), additiv in %-Punkten.
HUMIDITY_TRIM = 0.0
# Hoehe ueber NN in Metern, fuer die Umrechnung auf Meeresspiegeldruck.
ALTITUDE = 8
# DWD-Vergleich (2026-09-xx): Enviro+ zeigte 1014 hPa bei 1013 hPa Referenz -> zu hoch.
PRESSURE_OFFSET_HPA = -1.0

# ── Idealbereiche fuer Ampel-Faerbung (nur Dashboard) ─────
# Innerhalb -> gruen, ausserhalb -> neutral/gelb.
TEMP_IDEAL = (20.0, 24.0)
HUMIDITY_IDEAL = (40.0, 60.0)
# Druck hat KEINEN Idealbereich - bewusst keine Ampel, Bewertung ueber Wettertrend.

# ── Relative IAQ-Baseline (Gaswiderstand) ─────────────────
# Paket 2: gemeinsames Modul iaq.py (identisch beim BME690).
IAQ_HALFLIFE_H = 6.0          # Huellkurven vergessen alte Extremwerte mit dieser Halbwertszeit
IAQ_MIN_RATIO = 2.0           # Mindestspanne hi/lo; gleichbleibende Luft zeigt "gut"
IAQ_WARMUP_S = 1200           # 20 min nach Start: Heizer kalt, Werte unbrauchbar -> "Aufwärmphase"
IAQ_BASELINE_FILE = "iaq_baseline.txt"
# Score-Schwellen (0..1) fuer Label + LED-Farbe.
IAQ_GOOD = 0.66
IAQ_OK = 0.33

# ── Geraeuschreaktion der Augen (ears.py) ─────────────────
# Alle Schwellen in dB ueber dem Grundrauschen (Huellkurve, faellt sofort,
# steigt langsam). Messung Schreibtisch 2026-11-15: Ruhe -70,7 dBFS; Sprechen
# +8 dB (Spitze +19), TV +6 dB, Klatschen/Tuer Spitzen +46..+53 dB.
EARS_LISTEN_ON_DB = 9.0      # Zuhoeren ein (Median der letzten 3 Messungen)
EARS_LISTEN_OFF_DB = 6.0     # Zuhoeren aus (nach EARS_HANG_MS darunter)
EARS_HANG_MS = 3000          # Nachlauf, damit Sprechpausen nicht zerhacken
EARS_STARTLE_DB = 25.0       # Erschrecken: Einzelmessung ueber dieser Schwelle ...
EARS_JUMP_DB = 15.0          # ... UND Sprung zur Vormessung mindestens so gross
EARS_STARTLE_MS = 1200       # so lange bleiben die Augen weit auf
EARS_LOCK_MS = 3500          # danach so lange kein neues Ereignis
EARS_ANNOY_MS = 120000       # Zuhoeren laenger als das -> genervt
EARS_ANNOY_MAX_MS = 180000    # nach so langem Genervtsein gibt er auf (Normalzustand)
EARS_WAKE_DB = 22.0          # Nacht: ab dieser Spitze oeffnet ein Auge kurz
EARS_BASE_RANGE = (-74.0, -62.0)   # Grundrauschen bleibt in diesem Bereich (dBFS)
EARS_RISE_QUIET_DB_MIN = 0.5 # Grundrauschen steigt in Ruhe um max. so viel pro Minute
EARS_RISE_LOUD_DB_MIN = 0.1  # ... bei anhaltendem Laerm (>3 dB ueber Grund) langsamer

# Pfiff (Cat-Call, ears.py + tone.py): reiner Ton mit Tonhoehenverlauf. Der Pfiff
# muss mindestens PFIFF_MIN_READS Messungen (je ~100 ms) am Stueck rein klingen
# und sich um mindestens PFIFF_GLIDE_PCT % in der Tonhoehe aendern - gleichbleibende
# Pieptoene (Mikrowelle, Rauchmelder) loesen nichts aus. Abstimmung am Geraet:
# PFIFF_DEBUG = True schreibt jede erkannte Tonmessung in die REPL.
PFIFF_ENABLED = True
PFIFF_BAND_HZ = (900, 4500)  # erlaubter Frequenzbereich der Grundwelle
PFIFF_CORR_PCT = 70          # Reinheit des Tons (Autokorrelation in %), kleiner = toleranter
PFIFF_MIN_DB = 12.0          # Ton mindestens so viel ueber dem Grundrauschen
PFIFF_MIN_READS = 3          # Tonmessungen am Stueck (bei 100 ms = 0,4 s)
PFIFF_GAP_MS = 500           # Luecke, die die Folge noch nicht abreisst
PFIFF_GLIDE_PCT = 25         # geforderte Aenderung der Tonhoehe in der Folge
PFIFF_MS = 4500              # so lange zeigen die Augen die Reaktion
PFIFF_LOCK_MS = 8000         # danach so lange kein neuer Pfiff
PFIFF_DEBUG = False

# ── Betriebslog (hourlog.py) ──────────────────────────────
LOG_FILE = "log.csv"         # eine Zeile pro Stunde, siehe hourlog.py
LOG_MAX_BYTES = 24000        # darueber: log.csv -> log.csv.old (alte .old faellt weg)

# ── Takt-Intervalle (nicht blockierend) ───────────────────
SENSOR_INTERVAL_MS = 3000    # BME/LTR lesen (Paket 2: 3 s statt 1 s -> weniger Heizerwaerme)
# Augen-Modus (2026-12-15): bme.read() blockiert ~205 ms (gemessen), das Bild
# steht so lange. Gemessen wird deshalb bei geschlossenen Lidern: schon bis zu
# EARLY vor der Faelligkeit, wenn gerade ein Lidschlag laeuft; sonst stoesst
# die faellige Messung einen an und misst spaetestens nach WAIT trotzdem.
# Simuliert: Abstand im Mittel 2,9-3,2 s statt 3,0 s (wichtig, denn die
# Eigenerwaermung durch den Heizer steckt in TEMP_OFFSET), ~100 % der
# Messungen hinter den Lidern, etwa ein Viertel mehr Lidschlaege.
SENSOR_BLINK_EARLY_MS = 1000
SENSOR_BLINK_WAIT_MS = 1500
LOOP_SLEEP_MS = 10           # Bremse pro Schleifendurchlauf - fehlte bisher
AUTO_OFF_IDLE_MS = 2 * 60 * 1000   # Augen-Bildschirmschoner nach 2 Min. ohne Tastendruck
MIC_INTERVAL_MS = 500        # Pegel messen (laufend - Display UND Web zeigen ihn)
MIC_EYES_INTERVAL_MS = 100   # im Augen-Modus schneller, sonst werden Knaller verpasst
DISPLAY_INTERVAL_MS = 500    # Bildschirm neu zeichnen
INTERNAL_TEMP_INTERVAL_MS = 10000  # interne Pico-Temp, langsam wechselnd
SYSTEM_INTERVAL_MS = 2000    # RAM/Flash-Abfrage (statvfs kostet etwas)
# Groesster zusammenhaengender freier Heap-Block. Die Sonde loest bei jedem
# Fehlversuch intern eine Garbage Collection aus - deshalb seltener als RAM.
HEAP_PROBE_INTERVAL_MS = 10000
IAQ_SAVE_INTERVAL_MS = 300000  # Baseline alle 5 min auf Flash sichern

# ── Dienste ein/aus ───────────────────────────────────────
# Unabhaengig schaltbar. WLAN und NTP (Zeitplan, Uhrzeit, Augenweiss) laufen
# auch, wenn beide aus sind.
# WEB_ENABLED = False: web.py und history.py werden gar nicht geladen (kein
# Dashboard, kein /data, kein 3-h-Verlauf, keine Trends) - spart RAM.
# Die Min/Max-Seite im Display bleibt (MinMaxTracker steht in main.py).
WEB_ENABLED = False    # Web-Dashboard auf Port 80 (/, /data, /history) - aus seit 2026-12-10:
                       # mit Web + MQTT blieb im Betrieb nur ~1 kB groesster Heap-Block
                       # (log.csv), Absturz 09.12. ~23:23 vermutlich MemoryError
MQTT_ENABLED = True    # Home-Assistant-Anbindung per MQTT (mqtt.py)

# ── Webserver (nur bei WEB_ENABLED) ───────────────────────
WEB_PORT = 80
WEB_REFRESH_S = 5            # Auto-Reload der Messwerte im Browser
WEB_CHART_REFRESH_S = 60     # Auto-Reload der Diagramme
HISTORY_LEN = 180            # Verlaufspunkte (Sparklines); 180 x 60 s = 3 h
HISTORY_INTERVAL_MS = 60000  # ein Verlaufspunkt pro Minute
TREND_WINDOW_MS = 600000     # 10 min Fenster fuer "+x / 10 min"-Deltas
TREND_SAMPLE_INTERVAL_MS = 30000  # Trend-Snapshot alle 30 s (20 Punkte / 10 min)

# ── MQTT / Home Assistant (mqtt.py) ───────────────────────
# Gleiche Werte wie beim BME690. Zugangsdaten (MQTT_USER, MQTT_PASSWORD)
# stehen in secrets.py. Nachts (WLAN aus) wird nicht gesendet; die Luecke
# bleibt bewusst offen, weil Home Assistant per MQTT keine rueckdatierten
# Werte annimmt.
MQTT_HOST = "192.168.178.25"       # Home Assistant / Mosquitto (IP statt .local)
MQTT_PORT = 1883
MQTT_NODE_ID = "pico_enviro"       # je Geraet eindeutig: Client-ID, Topics, unique_id
MQTT_DEVICE_NAME = "pico_enviro"   # Geraetename in HA, Basis der Entitaets-IDs
MQTT_DEVICE_MODEL = "Pico 2 W + Enviro+ (BME688)"
MQTT_DISCOVERY_PREFIX = "homeassistant"
MQTT_PUBLISH_MS = 60_000           # Zustand alle 60 s (nicht jeden 3-s-Messtakt)
MQTT_KEEPALIVE_S = 120             # Broker trennt nach 1,5 x = 180 s Stille
MQTT_TIMEOUT_S = 2                 # Socket-Timeout fuer Verbinden und Senden
MQTT_RETRY_MS = 15_000             # Wartezeit nach Fehlschlag, verdoppelt sich ...
MQTT_RETRY_MAX_MS = 300_000        # ... bis zu dieser Grenze

# WLAN-Verhalten (gleiche Werte wie beim BME690)
WIFI_CHECK_MS = 1000       # Linkpruefung hoechstens so oft
WIFI_RETRY_MS = 15000      # ohne Verbindung: neuer Versuch nach dieser Zeit
# Meldet der Funkchip "Netz nicht gefunden" (kommt vereinzelt vor, obwohl das
# Netz stark da ist), nicht die vollen WIFI_RETRY_MS abwarten: hoechstens
# WIFI_QUICK_RETRIES schnelle Versuche, danach wieder der normale Takt.
WIFI_QUICK_MS = 3000
WIFI_QUICK_RETRIES = 3
WIFI_RESET_AFTER = 3       # nach so vielen Fehlversuchen Schnittstelle neu starten
WIFI_DEAD_RESET_AFTER = 3  # Funkchip startet nicht (connect -> EPERM): so viele Fehler, dann Hardware-Reset
WIFI_HARD_RESETS_MAX = 2   # hoechstens so viele Hardware-Resets in Folge (Schutz vor Neustartschleife)
WIFI_COUNTRY_DEFAULT = "DE"  # falls secrets.WIFI_COUNTRY fehlt
# WLAN beim Start automatisch einschalten (wie beim BME690).
# Auskommentiert = WLAN startet aus, Taste B schaltet ein.
WIFI_AUTOSTART = True
# WLAN-Nachtabschaltung (wifi_schedule.py, identisch beim BME690). Die
# FRITZ!Box schaltet ihr WLAN 00:10-05:55 ab; der Pico trennt sich vorher
# und verbindet sich erst danach wieder. Ortszeit, Fenster ueber Mitternacht
# ist erlaubt.
WIFI_OFF_FROM = (0, 0)
WIFI_OFF_UNTIL = (6, 0)
# Der Reihe nach probiert. Die FRITZ!Box beantwortet keine NTP-Anfragen
# (ETIMEDOUT, Zeitserver im Heimnetz nicht aktiv) - deshalb nur der Pool.
NTP_HOSTS = ("pool.ntp.org",)
NTP_RESYNC_MS = 6 * 3600 * 1000             # Zeitabgleich alle 6 h
NTP_RETRY_MS = 60 * 1000                    # nach Fehlschlag in 1 min erneut

# ── Absturzschutz (main.py) ───────────────────────────────
# Unbehandelter Fehler in der Hauptschleife: Fehlermeldung mit Datei/Zeile nach
# CRASH_FILE anhaengen, dann nach CRASH_RESET_DELAY_MS neu starten. Nur wenn das
# Programm schon CRASH_MIN_RUN_S lief - ein Fehler gleich beim Start (z. B. BME688
# fehlt) endet dagegen im REPL statt in einer Neustartschleife.
# "Stop" in Thonny (KeyboardInterrupt) loest keinen Neustart aus.
CRASH_FILE = "crash.txt"
CRASH_FILE_MAX_BYTES = 6000      # darueber wird die Datei neu begonnen
CRASH_RESET_DELAY_MS = 5000
CRASH_MIN_RUN_S = 120

# ── Watchdog ──────────────────────────────────────────────
# Rebootet den Pico automatisch, falls sich die Hauptschleife aufhaengt.
# 0 = deaktiviert. Max. 8388 ms auf dem RP2040.
# WAEHREND DER ENTWICKLUNG MIT THONNY AUF 0 LASSEN: einmal erzeugt, laesst
# sich der WDT nicht mehr abschalten - "Stop" in Thonny fuettert ihn nicht
# mehr, nach TIMEOUT resettet er den Chip und Thonny meldet Verbindungsverlust.
# Erst scharf schalten (z.B. 8000), wenn das Geraet eigenstaendig laeuft.
WDT_TIMEOUT_MS = 0

# EOF 2026-12-24
