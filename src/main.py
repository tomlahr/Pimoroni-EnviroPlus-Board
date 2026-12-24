# main.py
# Bindet sensors.py, system.py, display.py, wifi.py, history.py, web.py und
# mqtt.py zusammen. web.py/history.py (WEB_ENABLED) und mqtt.py (MQTT_ENABLED)
# sind per config.py abschaltbar und werden dann gar nicht geladen. Kein time.sleep() fuer Wartezeiten - jede Wartezeit laeuft ueber
# ticks_ms()-Vergleiche; nur LOOP_SLEEP_MS bremst die Schleife bewusst ab.
#
# Speicher-Reihenfolge (Paket 1, 2026-09-23):
#   1. Display zuerst -> der 28,8-kB-Framebuffer bekommt einen sauberen,
#      zusammenhaengenden Platz auf dem noch unzerstueckelten Heap.
#   2. Restliche Module erst DANACH importieren. (web.py baut seit
#      2026-11-11 kein HTML mehr beim Import, die Seite kommt aus index.html.)
#
# Geraeuschreaktion (ears.py) und stuendliches Log (hourlog.py): beide
# arbeiten mit festen Zaehlern ohne Puffer, der Heap bleibt unberuehrt.
#
# Zustand bei Bedarf: build_state() setzt das grosse Zustands-dict nur noch
# zusammen, wenn das Display neu zeichnet oder eine /data-Anfrage kommt -
# nicht mehr 100x pro Sekunde auf Vorrat. Fuer MQTT gibt es ein eigenes,
# kleines dict (mqtt_state), gebaut nur beim Senden (alle 60 s).
#
# MQTT (2026-11-19): mqtt.py wird erst NACH load_face() importiert - das
# Gesicht braucht beim Laden EYES_FACE_MIN_FREE Byte freien Heap.
#
# Absturzschutz (2026-12-10): Ein unbehandelter Fehler beendete bisher still
# das Programm (Absturz 09.12. ~23:23, Display stand, Taster tot). Jetzt landet
# die Fehlermeldung in crash.txt und der Pico startet neu (siehe Dateiende).
#
# Sensormessung hinter den Lidern (2026-12-15): bme.read() blockiert ~205 ms
# (Gas-Heizer 150 ms + Ueberabtastung) und liess die Augen alle 3 s kurz
# stocken. Im Augen-Modus wartet die Messung jetzt auf einen Lidschlag.

import gc
import time
import machine
from pimoroni import Button

import config
import display


def _r(value, digits):
    """Runden fuer MQTT; None bleibt None (HA zeigt dann 'unbekannt')."""
    return None if value is None else round(value, digits)


class Uptime:
    """Laufzeit als Summe kurzer Schritte statt als Differenz zum Boot-
    Zeitpunkt: ticks_diff() ist nur bis +-2^29 ms (~149 h) eindeutig, danach
    wurde die Laufzeit negativ. Sekunden + Rest-ms getrennt, damit alles im
    Small-Int-Bereich bleibt (keine Heap-Allokation pro Schleifenrunde)."""

    def __init__(self):
        self._last = time.ticks_ms()
        self._s = 0
        self._ms = 0

    def tick(self):
        now = time.ticks_ms()
        self._ms += time.ticks_diff(now, self._last)
        self._last = now
        if self._ms >= 1000:
            self._s += self._ms // 1000
            self._ms %= 1000

    @property
    def seconds(self):
        return self._s

    def text(self):
        h, rem = divmod(self._s, 3600)
        m, s = divmod(rem, 60)
        return "{:02d}:{:02d}:{:02d}".format(h, m, s)


class EdgeButton:
    """Entprellter Tastendruck: feuert genau einmal pro physischem Druck,
    nicht wiederholt waehrend des Haltens. Kein time.sleep()."""

    def __init__(self, pin, debounce_ms=50):
        self.btn = Button(pin, invert=True)
        self.debounce_ms = debounce_ms
        self._was_pressed = False
        self._last_change = 0

    def pressed(self):
        now = time.ticks_ms()
        raw = self.btn.is_pressed
        # Gesperrt nur, solange der letzte Wechsel 0..debounce_ms her ist.
        # ticks_diff() ist nur bis ~149 h eindeutig und wird danach negativ:
        # negativ heisst hier "sehr lange her", der Druck zaehlt also. (Bis
        # 2026-12-24 stand hier "> debounce_ms" - nach 6,2 Tagen ohne
        # Tastendruck reagierte die Taste dadurch 6,2 Tage lang nicht.)
        if raw != self._was_pressed and \
           not 0 <= time.ticks_diff(now, self._last_change) <= self.debounce_ms:
            self._last_change = now
            self._was_pressed = raw
            return raw  # True nur bei steigender Flanke (Tastendruck)
        return False


class ClickCounter:
    """Unterscheidet Einfach- und Doppelklick. Den Einfachklick meldet
    update() erst nach Ablauf von window_ms - vorher ist offen, ob noch ein
    zweiter Klick kommt."""

    def __init__(self, window_ms):
        self.window_ms = window_ms
        self._pending = False
        self._t_first = 0

    def update(self, pressed):
        """Jede Schleifenrunde aufrufen. Rueckgabe: 0, 1 oder 2 Klicks."""
        now = time.ticks_ms()
        if pressed:
            if self._pending:
                self._pending = False
                return 2
            self._pending = True
            self._t_first = now
            return 0
        if self._pending and time.ticks_diff(now, self._t_first) >= self.window_ms:
            self._pending = False
            return 1
        return 0


class MinMaxTracker:
    """Session-basiert - startet bei jedem Boot neu, wie im Display gezeigt."""

    def __init__(self):
        self._data = {}

    def update(self, key, value):
        lo, hi = self._data.get(key, (value, value))
        if value < lo:
            lo = value
        if value > hi:
            hi = value
        self._data[key] = (lo, hi)

    def as_dict(self):
        return dict(self._data)


# Absturzschutz scharf? Erst nach CRASH_MIN_RUN_S Laufzeit (Liste statt bool,
# damit main() ohne global-Anweisung schreiben kann).
_armed = [False]


def main():
    up = Uptime()

    # 1. Framebuffer zuerst anlegen (siehe Kopfkommentar).
    scr = display.Display()
    scr.splash("Warte auf Sensoren...")

    # 2. Restliche Module erst jetzt laden.
    import secrets
    import sensors
    import iaq as iaq_mod
    import system
    import wifi
    import wifi_schedule
    if config.WEB_ENABLED:
        import history
        import web
    import ears as ears_mod
    import hourlog
    gc.collect()
    scr.load_face()             # Brauen/Mund jetzt laden, solange der Heap noch zusammenhaengt
    mq = None
    if config.MQTT_ENABLED:
        import mqtt as mq       # erst nach dem Gesicht, siehe Kopfkommentar
        gc.collect()
        print("MQTT-Modul geladen, RAM frei:", gc.mem_free())
    eye_tone = None
    if getattr(config, "EYES_TONE", False):
        import sun
        eye_tone = sun.EyeTone()    # Augenweiss nach Sonnenstand
    last_tone_min = -1

    i2c = sensors.make_i2c()
    weather = sensors.Weather(i2c)
    weather.warmup()
    light = sensors.Light(i2c)
    mic = sensors.Microphone()
    itemp = sensors.InternalTemp()
    iaq = iaq_mod.IAQ()
    selftest = sensors.SelfTest()
    sysstats = system.SystemStats()
    net = wifi.WiFi()
    sched = wifi_schedule.WifiSchedule(config.WIFI_OFF_FROM, config.WIFI_OFF_UNTIL,
                                       config.NTP_HOSTS, config.NTP_RESYNC_MS,
                                       config.NTP_RETRY_MS)
    server = web.WebServer(config.WEB_PORT) if config.WEB_ENABLED else None
    ears = ears_mod.Ears()

    btn_a = EdgeButton(config.BTN_A)  # Einfachklick Daten <-> Augen, Doppelklick drehen
    a_clicks = ClickCounter(config.DOUBLE_CLICK_MS)
    btn_b = EdgeButton(config.BTN_B)  # WLAN an/aus (Eingriff in den Zeitplan)
    btn_x = EdgeButton(config.BTN_X)  # naechste Seite
    btn_y = EdgeButton(config.BTN_Y)  # vorige Seite

    minmax = MinMaxTracker()
    trend_keys = ("temp", "humidity", "pressure", "gas_kohm")
    # Verlauf und Trends speisen nur das Web-Dashboard (/history, /data).
    if server is not None:
        hist_buf = history.History(trend_keys, config.HISTORY_LEN,
                                   config.HISTORY_INTERVAL_MS)
        trends = {
            k: history.Trend(config.TREND_WINDOW_MS, config.TREND_SAMPLE_INTERVAL_MS)
            for k in trend_keys
        }
    else:
        hist_buf = None
        trends = {}

    # Statische Systemwerte einmalig ermitteln - aendern sich nicht zur Laufzeit.
    reset_cause = system.reset_cause()
    firmware = system.firmware_info()
    hlog = hourlog.HourLog(config.LOG_FILE, config.LOG_MAX_BYTES, reset_cause)
    if mq is not None:
        hlog.mqtt_stats = mq.pop_stats     # Spalten mqtt_ok/mqtt_err

    # Abgeleitete Werte: EINMAL pro Sensormessung berechnet, nicht pro
    # Schleifendurchlauf. build_state() und die LED lesen nur noch ab.
    w = None
    lux = None
    dew = None
    vpd = None
    iaq_label, iaq_color, iaq_score = "Aufwärmphase", "grey", None

    def sample_sensors(now):
        """Liest BME688 + LTR-559 und aktualisiert alle abgeleiteten Werte.
        Gibt False zurueck, wenn der BME688 nicht antwortet - dann bleiben
        die letzten gueltigen Werte stehen, statt die Schleife abzubrechen."""
        nonlocal w, lux, dew, vpd, iaq_label, iaq_color, iaq_score
        try:
            w = weather.read()
        except Exception:
            return False
        iaq.update(w["gas_kohm"], w["heater_stable"] and w["gas_valid"] is not False)
        selftest.update(w["heater_stable"], w["gas_valid"], w["gas_kohm"])
        lux = light.read()
        dew = sensors.dewpoint(w["temp"], w["humidity"])
        vpd = sensors.vpd_kpa(w["temp"], w["humidity"])
        iaq_score = iaq.score(w["gas_kohm"])
        iaq_label, iaq_color = sensors.iaq_classify(iaq_score)
        hlog.add_climate(w["temp"], w["humidity"], w["pressure"], lux, iaq_score)

        for key in trend_keys:
            minmax.update(key, w[key])
            if trends:
                trends[key].maybe_add(now, w[key])
        if lux is not None:
            minmax.update("lux", lux)
        minmax.update("dewpoint", dew)
        minmax.update("vpd_kpa", vpd)
        if hist_buf is not None:
            hist_buf.maybe_add(now, w)  # History liest nur ihre vier Keys
        return True

    # Erste echte Messung vor dem Loop, damit der erste Displayaufbau und
    # die erste Webantwort keine Platzhalter zeigen. Ohne BME688 gibt es
    # nichts Sinnvolles anzuzeigen - dann lieber sichtbar abbrechen.
    if not sample_sensors(time.ticks_ms()):
        scr.splash("BME688 antwortet nicht")
        raise RuntimeError("BME688: erste Messung fehlgeschlagen")
    db = mic.read_dbfs()
    minmax.update("db", db)
    internal_temp = itemp.read()
    flash_kb = system.flash_free_kb()
    mem_free = sysstats.sample()
    sysstats.probe_block()

    def build_state():
        """Zustand fuer Display UND Webserver - eine Quelle, aber nur noch
        auf Anfrage gebaut. Liest ausschliesslich bereits berechnete Werte;
        einzige Live-Abfrage ist die RSSI (nur, wenn wirklich jemand fragt)."""
        return {
            "temp": w["temp"],
            "humidity": w["humidity"],
            "pressure": w["pressure"],
            "gas_kohm": w["gas_kohm"],
            "lux": lux,
            "db": db,
            "humidity_desc": display.describe_humidity(w["humidity"]),
            "pressure_desc": display.describe_pressure(w["pressure"]),
            "light_desc": display.describe_light(lux),
            "sound_desc": mic.describe(db),
            "heater_stable": w["heater_stable"],
            "gas_valid": w["gas_valid"],
            "dewpoint": dew,
            "vpd_kpa": vpd,
            "iaq_label": iaq_label,
            "iaq_color": iaq_color,
            "iaq_score": iaq_score,
            "minmax": minmax.as_dict(),
            "trend": {k: trends[k].delta() for k in trends},
            "uptime": up.text(),
            "wifi": {
                "connected": net.connected,
                "enabled": net.enabled,
                "note": net.note,
                "ip": net.ip,
                "ssid": net.ssid,
                "rssi": system.wlan_rssi(net.wlan),
                "hostname": secrets.WIFI_HOSTNAME,
                "schedule": sched.status_text(),
            },
            "system": {
                "internal_temp": internal_temp,
                "mem_free": mem_free,
                "mem_free_min": sysstats.mem_free_min,
                "heap_block": sysstats.block,
                "heap_block_min": sysstats.block_min,
                "flash_free_kb": flash_kb,
                "reset_cause": reset_cause,
                "firmware": firmware,
                "selftest": selftest.status(),
            },
        }

    def mqtt_state():
        """Kleines Zustands-dict fuer MQTT, nur beim Senden gebaut. Schluessel
        wie mqtt._ENTITIES. Gaswert nur bei stabilem Heizer (wie iaq.update)."""
        gas_ok = w["heater_stable"] and w["gas_valid"] is not False
        st_label, _ = selftest.status()
        return {
            "temp": _r(w["temp"], 1),
            "hum": _r(w["humidity"], 1),
            "pres": _r(w["pressure"], 1),
            "gas": _r(w["gas_kohm"], 1) if gas_ok else None,
            "iaq": None if iaq_score is None else round(iaq_score * 100),
            "iaq_label": iaq_label,
            "lux": _r(lux, 1),
            "dew": _r(dew, 1),
            "vpd": _r(vpd, 2),
            "rssi": system.wlan_rssi(net.wlan),
            "uptime": up.seconds,
            "selftest": st_label,
            "mem": mem_free,
            "block": sysstats.block,
            "cpu_temp": _r(internal_temp, 1),
        }

    wdt = machine.WDT(timeout=config.WDT_TIMEOUT_MS) \
        if config.WDT_TIMEOUT_MS else None

    now0 = time.ticks_ms()
    last_sensor = last_mic = last_internal = last_display = last_eyes = 0
    last_system = last_probe = last_iaq_save = now0
    last_activity = now0
    last_loop = last_clock = now0
    night = False
    force_draw = False
    last_server_try = now0
    sleep_from = config.SLEEP_FROM[0] * 60 + config.SLEEP_FROM[1]
    sleep_until = config.SLEEP_UNTIL[0] * 60 + config.SLEEP_UNTIL[1]

    # Optional: WLAN direkt einschalten (config.WIFI_AUTOSTART, standardmaessig aus)
    if getattr(config, "WIFI_AUTOSTART", False):
        net.enable()

    while True:
        if wdt:
            wdt.feed()

        a_click = a_clicks.update(btn_a.pressed())
        b_pressed = btn_b.pressed()
        x_pressed = btn_x.pressed()
        y_pressed = btn_y.pressed()

        if a_click == 1:
            scr.toggle_eyes()
        elif a_click == 2:
            scr.rotate_next()
        if b_pressed:
            # Wirkt auch aus den Augen heraus sofort und zeigt danach die
            # WLAN-Seite - nachts der Eingriff in den Zeitplan.
            if mq is not None and net.enabled:
                mq.goodbye()          # "offline" melden, WLAN geht gleich aus
            net.toggle()
            sched.manual()
            if not net.enabled and server is not None:
                server.stop()
            if scr.eyes_mode:
                scr.leave_eyes()
            scr.page = display.PAGE_WLAN
        if x_pressed or y_pressed:
            if scr.eyes_mode:
                scr.leave_eyes()          # erster Druck weckt nur
            elif x_pressed:
                scr.next_page()
            else:
                scr.prev_page()

        if a_click or b_pressed or x_pressed or y_pressed:
            last_activity = time.ticks_ms()
            # Sofort neu zeichnen statt bis zu 500 ms warten. Bewusst ein Flag
            # statt last_display = 0: ticks_ms() laeuft ueber, nach ~6 Tagen
            # waere ticks_diff(now, 0) negativ und das Display bliebe stehen.
            force_draw = True

        net_event = net.poll()
        if server is not None:
            if net_event == "down":
                server.stop()
            elif net_event == "up" or (
                    net.connected and server.sock is None
                    and time.ticks_diff(time.ticks_ms(), last_server_try) >= 5000):
                # Frischer Socket nach (Wieder-)Verbindung oder IP-Wechsel.
                # Zweite Bedingung: Selbstheilung alle 5 s, falls start() scheiterte.
                last_server_try = time.ticks_ms()
                try:
                    server.start()
                except Exception as error:
                    print("Server-Start fehlgeschlagen:", error)

        # Linkverlust ("down") erkennt mqtt.poll() selbst ueber net.connected.
        if mq is not None:
            mq.poll(net.connected, mqtt_state)

        action = sched.update(net.enabled, net.connected)
        if action == "off":
            if mq is not None:
                mq.goodbye()          # vor dem Abschalten "offline" melden
            net.disable()
            if server is not None:
                server.stop()
        elif action == "on":
            net.enable()

        now = time.ticks_ms()
        up.tick()
        if not _armed[0] and up.seconds >= config.CRASH_MIN_RUN_S:
            _armed[0] = True
        hlog.note_loop(time.ticks_diff(now, last_loop), scr.eyes_mode)
        last_loop = now

        # Einmal pro Sekunde: Ortszeit -> Schlaffenster und Stundenlog
        if time.ticks_diff(now, last_clock) >= 1000:
            last_clock = now
            lt = wifi_schedule.local_time() if sched.synced else None
            if lt is not None:
                minute = lt[3] * 60 + lt[4]
                night = (minute >= sleep_from or minute < sleep_until) \
                    if sleep_from > sleep_until else (sleep_from <= minute < sleep_until)
                scr.set_clock(minute)
                if eye_tone is not None and minute != last_tone_min:
                    last_tone_min = minute
                    scr.set_eye_tone(eye_tone.rgb(lt, wifi_schedule.utc_offset_s() // 60))
            else:
                night = False
                scr.set_clock(None)
            scr.set_sleep(night)                  # Augen schlafen im Schlaffenster
            hlog.tick(now, lt, ears, net.connected)

        if not scr.eyes_mode and time.ticks_diff(now, last_activity) >= config.AUTO_OFF_IDLE_MS:
            scr.enter_eyes()

        # Sensormessung blockiert ~205 ms. Im Augen-Modus faellt sie in ein
        # Bild mit geschlossenen Lidern (wirkt wie ein laengerer Lidschlag):
        # ab SENSOR_BLINK_EARLY_MS vor der Faelligkeit, sobald ein Lidschlag
        # laeuft; ab Faelligkeit wird einer angestossen; nach
        # SENSOR_BLINK_WAIT_MS wird trotzdem gemessen (Schreck, Gaehnen ...).
        late = time.ticks_diff(now, last_sensor) - config.SENSOR_INTERVAL_MS
        # Im Schlaf sind die Lider ohnehin fast zu: puenktlich messen.
        hidden = scr.eyes_hidden()
        if late >= 0 or (hidden and late >= -config.SENSOR_BLINK_EARLY_MS):
            dozing = scr.eyes_dozing()
            if (not scr.eyes_mode or hidden or dozing
                    or late >= config.SENSOR_BLINK_WAIT_MS):
                last_sensor = now
                t_sens = time.ticks_ms()
                sample_sensors(now)
                hlog.note_sensor(time.ticks_diff(time.ticks_ms(), t_sens),
                                 scr.eyes_mode, hidden or dozing)
                if scr.eyes_mode:
                    scr.eyes_light(lux)
            else:
                scr.eyes_blink_soon()

        if time.ticks_diff(now, last_mic) >= (
                config.MIC_EYES_INTERVAL_MS if scr.eyes_mode else config.MIC_INTERVAL_MS):
            last_mic = now
            t_mic = time.ticks_ms()
            db = mic.read_dbfs()
            mic_ms = time.ticks_diff(time.ticks_ms(), t_mic)
            minmax.update("db", db)
            ears.update(db, now, mic_ms, night, mic.tone_hz)
            if ears.take_wake():
                scr.wake_peek()

        if time.ticks_diff(now, last_internal) >= config.INTERNAL_TEMP_INTERVAL_MS:
            last_internal = now
            internal_temp = itemp.read()

        if time.ticks_diff(now, last_system) >= config.SYSTEM_INTERVAL_MS:
            last_system = now
            mem_free = sysstats.sample()
            flash_kb = system.flash_free_kb()
            hlog.add_mem(mem_free, sysstats.block)

        if time.ticks_diff(now, last_probe) >= config.HEAP_PROBE_INTERVAL_MS:
            last_probe = now
            sysstats.probe_block()

        if time.ticks_diff(now, last_iaq_save) >= config.IAQ_SAVE_INTERVAL_MS:
            last_iaq_save = now
            iaq.save()

        # LED-Zustand jede Runde pruefen; geschrieben wird nur bei Aenderung.
        scr.set_iaq_led(iaq_color)

        if server is not None:
            try:
                server.poll(build_state, hist_buf)
            except Exception:
                pass

        if scr.eyes_mode:
            if time.ticks_diff(now, last_eyes) >= config.EYES_FRAME_MS:
                last_eyes = now
                force_draw = False
                scr.draw_eyes(iaq_color, ears.state)
        elif force_draw or time.ticks_diff(now, last_display) >= config.DISPLAY_INTERVAL_MS:
            last_display = now
            force_draw = False
            scr.draw(build_state())

        time.sleep_ms(config.LOOP_SLEEP_MS)


def _crash_log(error):
    """Fehlermeldung mit Zeitstempel und Aufrufkette an CRASH_FILE haengen.
    Darf selbst nie scheitern - erst Speicher freiraeumen, dann schreiben."""
    import sys
    gc.collect()
    try:
        import os
        try:
            if os.stat(config.CRASH_FILE)[6] > config.CRASH_FILE_MAX_BYTES:
                os.remove(config.CRASH_FILE)
        except OSError:
            pass
        try:
            import wifi_schedule
            t = wifi_schedule.local_time()
            stamp = "%04d-%02d-%02d %02d:%02d:%02d" % t[:6]
        except Exception:
            stamp = "Uhrzeit unbekannt"
        with open(config.CRASH_FILE, "a") as f:
            f.write("=== " + stamp + "  RAM frei " + str(gc.mem_free()) + " B\n")
            sys.print_exception(error, f)
    except Exception:
        pass
    sys.print_exception(error)          # zusaetzlich in die REPL (Thonny)


try:
    main()
except Exception as error:              # KeyboardInterrupt (Thonny Stop) faellt nicht darunter
    _crash_log(error)
    # Bewusst Uptime statt ticks_diff: ticks_diff ist nur ~6 Tage eindeutig.
    if _armed[0]:
        print("Absturz - Neustart in", config.CRASH_RESET_DELAY_MS // 1000, "s")
        time.sleep_ms(config.CRASH_RESET_DELAY_MS)
        machine.reset()
    print("Fehler kurz nach dem Start - kein automatischer Neustart")

# EOF 2026-12-24
