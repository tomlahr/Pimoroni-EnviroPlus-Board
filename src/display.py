# display.py
# Zeichnet die vier Seiten und steuert die IAQ-LED. Kennt keine Sensor- oder
# Netzwerk-Interna - main.py fuellt pro Zyklus ein "data"-dict mit diesen Keys:
#
#   temp, humidity, pressure, gas_kohm          -> float
#   lux                                          -> float oder None
#   db                                            -> float (dBFS)
#   humidity_desc, pressure_desc, light_desc,
#   sound_desc                                    -> str (Praesentationslabel)
#   iaq_label, iaq_color                          -> str ("green"/"yellow"/"red"/"grey")
#   minmax: {"temp": (min,max), "humidity": ..., "pressure": ..., "gas_kohm": ...,
#            "lux": ..., "db": ...}
#   uptime                                        -> str "hh:mm:ss"
#   wifi: {"connected": bool, "ip": str, "ssid": str, "rssi": int|None,
#          "hostname": str}
#   system: {"internal_temp": float|None, "mem_free": int, "mem_free_min": int,
#            "flash_free_kb": int|None, "reset_cause": str, "firmware": str,
#            "heap_block": int|None, "heap_block_min": int|None}
#
# Main-Screen zeigt nur Uptime + Kurzstatus; Details leben auf den drei
# Unterseiten - das war noetig, um die Sound-Zeile ohne Ueberlauf unterzubringen.
#
# Zwei Betriebsarten (2026-11-10):
#   Datenansicht - die vier Seiten, Backlight BRIGHTNESS, LED zeigt die
#                  Luftqualitaet (gruen/gelb/rot, sehr schwach).
#   Augen        - Bildschirmschoner aus eyes.py, LED aus. Backlight stufenlos
#                  nach Umgebungslicht (EYES_BRIGHTNESS_CURVE), geglaettet.
# Ein "Display aus" gibt es nicht mehr; Taste A wechselt zwischen beiden.
#
# Helligkeit: set_backlight() ist gamma-korrigiert (2,8) - der Wert ist NICHT
# der Stromanteil. 0,8 -> 54 %, 0,6 -> 24 %, 0,4 -> 7,7 % Tastverhaeltnis.
#
# LED: Pimoronis RGBLED.set_rgb() rechnet mit 8 Bit. Bei sehr kleinen Werten
# rundet der Gruenanteil von Gelb auf null (Gelb wird rot). Deshalb hier
# direkt ueber die 16-Bit-PWM der drei Kanaele (led.led_r/_g/_b).
#
# Schriftgroessen: "bitmap8" skaliert nur in ganzen Schritten (1, 2, 3 ...) -
# Bruchteile darunter rundeten bisher unbemerkt auf 1 ab. Feste Hierarchie
# jetzt: scale=2 fuer Werte/Titel, scale=1 fuer Labels/Beschreibungen/Fusszeile.
# Bitmap-Schrift zeichnet oben-links (keine Grundlinien-Ueberstand wie bei der
# fruaeheren Vektorschrift "sans") - deshalb reichen kleine y-Werte jetzt aus,
# die alte "13x scale"-Clipping-Regel entfaellt.
#
# Framebuffer: PEN_P4 (16-Farben-Palette) statt des Enviro+-Defaults
# PEN_RGB332. Halbiert den Puffer von 57.600 auf 28.800 Bytes - der Puffer
# liegt auf dem MicroPython-Heap. Grenze: maximal 16 Pens. create_pen()
# wirft ValueError, sobald die Palette voll ist -> Pens NUR in _make_pens()
# anlegen, nie in einer Zeichenroutine.
#
# Bitmap-Fonts kennen "°" und "äöüÄÖÜß" (Pimoroni-Mapping in
# unicode_sorta.hpp). "·", "µ", "±" erscheinen dagegen als Leerzeichen.
#
# Drehen: PicoGraphics kennt keine Drehung zur Laufzeit, "rotate" gibt es
# nur im Konstruktor. Zum Drehen wird das Objekt neu angelegt - mit dem
# eigenen Framebuffer (buffer=), damit kein zweiter 28,8-kB-Block noetig ist
# (im REPL bestaetigt: freier Heap ueber 8 Neuanlagen unveraendert).
# Den Destruktor (__del__) NIE selbst aufrufen: er gibt den DMA-Kanal frei.
# Riefe ihn der GC spaeter ein zweites Mal auf, koennte er den Kanal des
# neuen Objekts freigeben. Altes Objekt nur loslassen, gc.collect(), neu anlegen.

from picographics import PicoGraphics, DISPLAY_ENVIRO_PLUS, PEN_P4
from pimoroni import RGBLED
import gc

import config
import eyes

PAGE_MAIN, PAGE_MINMAX, PAGE_WLAN, PAGE_SYSTEM = range(4)
PAGE_COUNT = 4

_FB_SIZE = 240 * 240 // 2   # PEN_P4: 4 Bit pro Pixel

# LED-Mischung je Ampelfarbe (Anteile von LED_IAQ_DUTY). "grey" fehlt
# bewusst: in der Aufwaermphase gibt es keine Bewertung -> LED aus.
_IAQ_LED_MIX = {
    "green": (0.0, 1.0, 0.0),
    "yellow": (1.0, config.LED_YELLOW_GREEN, 0.0),
    "red": (1.0, 0.0, 0.0),
}

HEADER_BAND_H = 36  # gruene Flaeche im Header
HEADER_H = 42       # ab hier beginnt die erste Zeile
ROW_H = 34          # Hauptbildschirm-Zeilen
ROW2_H = 32         # Zeilen auf Min/Max-, WLAN-, System-Seite
FOOTER_Y = 226


def describe_humidity(rh):
    lo, hi = config.HUMIDITY_IDEAL
    return "angenehm" if lo < rh < hi else "unausgeglichen"


def describe_pressure(hpa):
    if hpa < 970:
        return "Sturm"
    elif hpa < 990:
        return "Regen"
    elif hpa < 1010:
        return "Veränderlich"
    elif hpa < 1030:
        return "Schön"
    else:
        return "Beständig"


def describe_light(lux):
    if lux is None:
        return "keine Daten"
    if lux < 50:
        return "dunkel"
    elif lux < 100:
        return "gedämpft"
    elif lux < 500:
        return "hell"
    else:
        return "sehr hell"



def wifi_status_text(wifi):
    """ONLINE / Fehler-Kurztext (NOAP, AUTH ...) bzw. LINK? / OFFLINE."""
    if wifi.get("connected"):
        return "ONLINE"
    if not wifi.get("enabled", True):
        return "OFFLINE"
    return wifi.get("note") or "LINK?"

def _load_rotation():
    try:
        with open(config.ROTATION_FILE) as f:
            rot = int(f.read().strip())
        if rot in config.ROTATIONS:
            return rot
    except Exception:
        pass
    return config.ROTATIONS[0]


def _save_rotation(rot):
    try:
        with open(config.ROTATION_FILE, "w") as f:
            f.write(str(rot))
    except Exception:
        pass


def _tone_colors(white):
    """Aus dem Augenweiss die passenden Gesichtsfarben ableiten:
    Brauen 82 % des Weiss (gleicher Farbton), Mund und Rosa mit derselben
    Helligkeit gedimmt, aber nie unter 40 % (sonst kaum noch rot)."""
    k = max(white) * 100 // 255
    if k < 40:
        k = 40
    brow = tuple(v * 82 // 100 for v in white)
    red = (255 * k // 100, 72 * k // 100, 72 * k // 100)
    pink = (255 * k // 100, 120 * k // 100, 180 * k // 100)
    return white, brow, red, pink


class Display:
    def __init__(self):
        # Framebuffer selbst anlegen und bei jeder Drehung wiederverwenden.
        self._fb = bytearray(_FB_SIZE)
        self.eyes_mode = False
        self._eyes = eyes.Eyes()
        self._eyes_b = config.EYES_BRIGHTNESS_CURVE[0][1]   # aktuelle Augen-Helligkeit
        self._skip_lux = False
        self._sleep = False           # Schlafmodus der Augen (Schlaffenster)
        self._face_tried = False      # Brauen/Mund (face.py) wurden schon versucht
        self._face_on = False
        self._tone_rgb = (255, 255, 255)   # aktuelles Augenweiss (sun.py)
        self._tone_cols = _tone_colors(self._tone_rgb)
        self._tone_err = False
        self.rotation = _load_rotation()
        self.gfx = None
        self._create_gfx()
        self.led = RGBLED(config.LED_R, config.LED_G, config.LED_B,
                           invert=config.LED_INVERT)
        self._led_duty(0, 0, 0)       # nach dem Einschalten sicher aus
        self._led_key = None
        self.page = PAGE_MAIN

    def _create_gfx(self):
        """(Neu-)Anlage des Grafikobjekts in der aktuellen Lage. Palette,
        Schrift und Helligkeit haengen am Objekt und werden neu gesetzt."""
        self.gfx = None
        gc.collect()
        self.gfx = PicoGraphics(display=DISPLAY_ENVIRO_PLUS, rotate=self.rotation,
                                pen_type=PEN_P4, buffer=self._fb)
        self.width, self.height = self.gfx.get_bounds()
        self.gfx.set_font("bitmap8")
        self._make_pens()
        self.gfx.set_backlight(self._brightness())

    def _make_pens(self):
        g = self.gfx
        self.WHITE = g.create_pen(255, 255, 255)
        self.BLACK = g.create_pen(0, 0, 0)
        self.RED = g.create_pen(255, 70, 70)
        self.GREEN = g.create_pen(90, 220, 130)
        self.CYAN = g.create_pen(90, 200, 255)
        self.YELLOW = g.create_pen(230, 190, 40)
        self.GREY = g.create_pen(150, 150, 150)
        self.DARKGREY = g.create_pen(60, 60, 66)
        self.LIGHTGREY = self.GREY  # war farbgleich - spart einen Palettenplatz
        self.FOOTER_GREY = g.create_pen(210, 210, 210)
        self.HEADER_BG = g.create_pen(15, 40, 28)
        # Augen-Pens mit Tageszeit-Toenung (sun.py): eigene Plaetze, damit die
        # Datenansicht unveraendert bleibt. Farbwerte minimal anders als WHITE,
        # FOOTER_GREY und RED, falls create_pen gleiche Farben zusammenlegt.
        wh, br, rd, pk = self._tone_cols
        self.EYE_WHITE = g.create_pen(*wh)
        self.BROW = g.create_pen(*br)
        self.FACE_RED = g.create_pen(*rd)
        self.PINK = g.create_pen(*pk)                # Zunge und Herzen (face.py)
        self._iaq_pen = {
            "green": self.GREEN, "yellow": self.YELLOW,
            "red": self.RED, "grey": self.GREY,
        }
        # Belegt: 14 von 16 Palettenplaetzen.

    # ── Steuerung ─────────────────────────────────────────
    def _brightness(self):
        if not self.eyes_mode:
            return config.BRIGHTNESS
        return config.EYES_SLEEP_BRIGHTNESS if self._sleep else self._eyes_b

    def set_sleep(self, sleeping):
        """Schlafmodus an/aus (main.py, per config.SLEEP_FROM/SLEEP_UNTIL).
        Wirkt nur im Augen-Modus; die Datenansicht bleibt unberuehrt."""
        if sleeping == self._sleep:
            return
        self._sleep = sleeping
        if self.eyes_mode:
            self.gfx.set_backlight(self._brightness())

    def load_face(self):
        """Beim Start aufrufen (main.py): Brauen und Mund (face.py) laden,
        solange der Heap noch nicht fragmentiert ist - spaeter schrumpft der
        groesste freie Block auf wenige kB (log.csv, block_min). Nur bei
        EYES_FACE und genug freiem Heap, hoechstens ein Versuch. Fehlschlag:
        ohne Gesicht weiterlaufen."""
        if self._face_tried:
            return
        self._face_tried = True
        if not getattr(config, "EYES_FACE", False):
            return
        gc.collect()
        if gc.mem_free() < config.EYES_FACE_MIN_FREE:
            print("Gesicht: zu wenig RAM (%d B frei)" % gc.mem_free())
            return
        try:
            import face
            self._eyes.attach_face(face.Face())
            self._face_on = True
            gc.collect()
            print("Gesicht geladen, RAM frei:", gc.mem_free())
        except Exception as error:      # MemoryError u. a.
            print("Gesicht nicht geladen:", error)
        gc.collect()

    def set_eye_tone(self, rgb):
        """Augenweiss (und passend gedimmt Brauen, Mund, Herzen) setzen.
        Schreibt die Palette nur bei Aenderung."""
        if rgb == self._tone_rgb:
            return
        self._tone_rgb = rgb
        self._tone_cols = _tone_colors(rgb)
        wh, br, rd, pk = self._tone_cols
        try:
            g = self.gfx
            g.update_pen(self.EYE_WHITE, *wh)
            g.update_pen(self.BROW, *br)
            g.update_pen(self.FACE_RED, *rd)
            g.update_pen(self.PINK, *pk)
        except Exception as error:
            if not self._tone_err:
                print("Augenfarbe:", error)
                self._tone_err = True

    def set_clock(self, minute):
        """Minute des Tages (Ortszeit) oder None - fuer Gaehnen und Kuss."""
        self._eyes.set_minute(minute)

    def enter_eyes(self):
        # Mit der niedrigsten Stufe starten und die erste Messung verwerfen:
        # sie kann noch das helle Datenbild enthalten (Eigenlicht).
        self.eyes_mode = True
        self._eyes_b = config.EYES_BRIGHTNESS_CURVE[0][1]
        self._skip_lux = True
        self._eyes.reset()
        self.gfx.set_backlight(self._brightness())

    def leave_eyes(self):
        self.eyes_mode = False
        self.gfx.set_backlight(self._brightness())

    def toggle_eyes(self):
        if self.eyes_mode:
            self.leave_eyes()
        else:
            self.enter_eyes()

    def rotate_next(self):
        """Naechste Lage aus config.ROTATIONS. Die Betriebsart bleibt."""
        rots = config.ROTATIONS
        i = rots.index(self.rotation) if self.rotation in rots else -1
        self.rotation = rots[(i + 1) % len(rots)]
        _save_rotation(self.rotation)
        self._create_gfx()

    def next_page(self):
        self.page = (self.page + 1) % PAGE_COUNT

    def prev_page(self):
        self.page = (self.page - 1) % PAGE_COUNT

    def _led_duty(self, r, g, b):
        """Kanalanteile 0..1 direkt als 16-Bit-PWM (siehe Kopfkommentar)."""
        for pwm, v in ((self.led.led_r, r), (self.led.led_g, g), (self.led.led_b, b)):
            d = int(v * 65535)
            pwm.duty_u16(65535 - d if config.LED_INVERT else d)

    def set_iaq_led(self, color_key):
        """Datenansicht: Ampelfarbe mit LED_IAQ_DUTY. Augen und Aufwaerm-
        phase: aus. Schreibt die PWM nur bei einer Aenderung."""
        key = None if self.eyes_mode else color_key
        if key == self._led_key:
            return
        self._led_key = key
        mix = _IAQ_LED_MIX.get(key)
        if mix is None:
            self._led_duty(0, 0, 0)
            return
        d = config.LED_IAQ_DUTY
        self._led_duty(mix[0] * d, mix[1] * d, mix[2] * d)

    def splash(self, text):
        g = self.gfx
        g.set_pen(self.BLACK)
        g.clear()
        g.set_pen(self.RED)
        g.text(text, 4, 4, self.width, scale=1)
        g.update()

    # ── Zeichnen ──────────────────────────────────────────
    def eyes_light(self, lux):
        """Pro Lichtmessung im Augen-Modus aufrufen (main.py). Zieht die
        Helligkeit ein Stueck Richtung Kurvenwert."""
        if lux is None:
            return
        if self._skip_lux:
            self._skip_lux = False
            return
        pts = config.EYES_BRIGHTNESS_CURVE
        target = pts[-1][1]
        if lux <= pts[0][0]:
            target = pts[0][1]
        else:
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                if lux <= x1:
                    target = y0 + (y1 - y0) * (lux - x0) / (x1 - x0)
                    break
        b = self._eyes_b + (target - self._eyes_b) * config.EYES_SMOOTH
        if abs(b - self._eyes_b) >= 0.005:
            self._eyes_b = b
            if not self._sleep:
                self.gfx.set_backlight(b)

    def draw_eyes(self, color_key, ear=""):
        """Ein Bild Augen-Animation. ear = Geraeuschzustand aus ears.py."""
        pen = self.CYAN if color_key == "grey" else self._iaq_pen.get(color_key, self.CYAN)
        fp = (self.BROW, self.FACE_RED, self.PINK) if self._face_on else None
        self._eyes.draw(self.gfx, self.BLACK, self.EYE_WHITE, pen, color_key, self._sleep, ear, fp)
        self.gfx.update()

    def eyes_hidden(self):
        """True, wenn im Augen-Modus das gezeigte Bild mitten im Lidschlag
        beide Lider zu hat - dann faellt eine blockierende Sensormessung nicht auf."""
        return self.eyes_mode and self._eyes.hidden

    def eyes_dozing(self):
        """True, wenn die Augen schlafen (Lider fast zu, kein Blinzeln)."""
        return self.eyes_mode and self._eyes.dozing

    def eyes_blink_soon(self):
        """Sensormessung wartet: naechsten Lidschlag vorziehen."""
        if self.eyes_mode:
            self._eyes.request_blink()

    def wake_peek(self):
        """Geraeusch in der Nacht: ein Auge oeffnet kurz (nur im Schlafmodus)."""
        if self.eyes_mode:
            self._eyes.peek()

    def draw(self, data):
        if self.eyes_mode:
            return
        g = self.gfx
        g.set_pen(self.BLACK)
        g.clear()
        if self.page == PAGE_MAIN:
            self._draw_main(data)
        elif self.page == PAGE_MINMAX:
            self._draw_minmax(data)
        elif self.page == PAGE_WLAN:
            self._draw_wlan(data)
        else:
            self._draw_system(data)
        g.update()

    def _row(self, y, value_text, desc_text, value_pen):
        g = self.gfx
        g.set_pen(value_pen)
        g.text(value_text, 4, y, self.width, scale=2)
        g.set_pen(self.WHITE)
        g.text(desc_text, 4, y + 18, self.width, scale=1)
        g.set_pen(self.DARKGREY)
        g.line(4, y + ROW_H - 4, self.width - 4, y + ROW_H - 4)

    def _draw_main(self, data):
        g = self.gfx
        g.set_pen(self.HEADER_BG)
        g.rectangle(0, 0, self.width, HEADER_BAND_H)

        temp = data.get("temp", 0.0)
        lo, hi = config.TEMP_IDEAL
        temp_pen = self.GREEN if lo <= temp <= hi else (
            self.RED if temp > hi else self.CYAN)

        g.set_pen(temp_pen)
        g.set_font("bitmap14_outline")
        g.text("{:.1f}°C".format(temp), 4, 4, self.width, scale=2)
        g.set_font("bitmap8")

        tmin, tmax = data.get("minmax", {}).get("temp", (None, None))
        if tmin is not None:
            g.set_font("bitmap6")
            g.set_pen(self.RED)
            g.text("max {:.1f}".format(tmax), 135, 2, self.width, scale=2)
            g.set_pen(self.CYAN)
            g.text("min {:.1f}".format(tmin), 135, 18, self.width, scale=2)
            g.set_font("bitmap8")

        y = HEADER_H
        self._row(y, "{:.0f}%".format(data.get("humidity", 0.0)),
                  data.get("humidity_desc", "-"), self.WHITE)
        y += ROW_H
        self._row(y, "{:.0f} hPa".format(data.get("pressure", 0.0)),
                  data.get("pressure_desc", "-"), self.WHITE)
        y += ROW_H
        lux = data.get("lux")
        lux_text = "{:.0f} Lux".format(lux) if lux is not None else "-- Lux"
        self._row(y, lux_text, data.get("light_desc", "-"), self.WHITE)
        y += ROW_H
        gas_pen = self._iaq_pen.get(data.get("iaq_color", "grey"), self.GREY)
        self._row(y, "{:.0f} kOhm".format(data.get("gas_kohm", 0.0)),
                  data.get("iaq_label", "-"), gas_pen)
        y += ROW_H
        self._row(y, "{:.0f} dB".format(data.get("db", 0.0)),
                  data.get("sound_desc", "-"), self.WHITE)

        online = data.get("wifi", {}).get("connected")
        prefix = "Laufzeit {} / ".format(data.get("uptime", "--:--:--"))
        status = wifi_status_text(data.get("wifi", {}))

        prefix_w = g.measure_text(prefix, scale=1)
        status_w = g.measure_text(status, scale=1)
        start_x = (self.width - (prefix_w + status_w)) // 2

        g.set_pen(self.FOOTER_GREY)
        g.text(prefix, start_x, FOOTER_Y, self.width, scale=1)
        g.set_pen(self.GREEN if online else self.RED)
        g.text(status, start_x + prefix_w, FOOTER_Y, self.width, scale=1)

    def _kv_page(self, title, rows):
        """rows: Liste aus (label, value_text, value_pen)."""
        g = self.gfx
        g.set_pen(self.CYAN)
        title_w = g.measure_text(title, scale=2)
        g.text(title, (self.width - title_w) // 2, 4, self.width, scale=2)
        y = 28
        for label, value_text, value_pen in rows:
            g.set_pen(self.LIGHTGREY)
            g.text(label, 4, y, self.width, scale=1)
            g.set_pen(value_pen)
            g.text(value_text, 4, y + 10, self.width, scale=2)
            g.set_pen(self.DARKGREY)
            g.line(4, y + ROW2_H - 4, self.width - 4, y + ROW2_H - 4)
            y += ROW2_H

    def _draw_minmax(self, data):
        mm = data.get("minmax", {})

        def fmt(key, decimals=1):
            lo, hi = mm.get(key, (None, None))
            if lo is None:
                return "-- / --"
            f = "{{:.{}f}}".format(decimals)
            return (f + " / " + f).format(lo, hi)

        rows = [
            ("Luftdruck (hPa)", fmt("pressure", 0), self.WHITE),
            ("Luftfeuchte (%)", fmt("humidity", 0), self.WHITE),
            ("Wettertrend", data.get("pressure_desc", "--"), self.WHITE),
            ("Gaswiderstand (kOhm)", fmt("gas_kohm", 0), self.WHITE),
            ("Licht (Lux)", fmt("lux", 0), self.WHITE),
            ("Geräuschpegel (dB)", fmt("db", 0), self.WHITE),
        ]
        self._kv_page("Min/Max", rows)

    def _draw_wlan(self, data):
        wifi = data.get("wifi", {})
        connected = wifi.get("connected", False)
        status_pen = self.GREEN if connected else self.RED
        rssi = wifi.get("rssi")
        rssi_text = "{} dBm".format(rssi) if rssi is not None else "--"

        rows = [
            ("Status", wifi_status_text(wifi), status_pen),
            ("SSID", wifi.get("ssid") or "--", self.WHITE),
            ("IP-Adresse", wifi.get("ip") or "--", self.WHITE),
            ("Signal", rssi_text, self.WHITE),
            ("Hostname", wifi.get("hostname") or "--", self.WHITE),
            ("Zeitplan", wifi.get("schedule") or "--", self.WHITE),
        ]
        self._kv_page("WLAN", rows)
        g = self.gfx
        footer_text = "Taste B: WLAN an/aus"
        footer_w = g.measure_text(footer_text, scale=1)
        g.set_pen(self.FOOTER_GREY)
        g.text(footer_text, (self.width - footer_w) // 2, FOOTER_Y, self.width, scale=1)

    def _draw_system(self, data):
        sysinfo = data.get("system", {})
        it = sysinfo.get("internal_temp")
        it_text = "{:.0f} °C (grob)".format(it) if it is not None else "--"
        mem_free = sysinfo.get("mem_free")
        mem_min = sysinfo.get("mem_free_min")
        if mem_free is not None:
            mem_text = "{:.1f} / {:.1f}".format(
                mem_free / 1024, (mem_min if mem_min is not None else mem_free) / 1024)
        else:
            mem_text = "--"
        blk = sysinfo.get("heap_block")
        blk_min = sysinfo.get("heap_block_min")
        if blk is not None:
            blk_text = "{:.1f} / {:.1f}".format(
                blk / 1024, (blk_min if blk_min is not None else blk) / 1024)
        else:
            blk_text = "--"
        flash_kb = sysinfo.get("flash_free_kb")
        flash_text = "{} kB frei".format(flash_kb) if flash_kb is not None else "--"

        st_label, st_ok = sysinfo.get("selftest", ("--", None))
        st_pen = self.GREEN if st_ok is True else (
            self.RED if st_ok is False else self.WHITE)

        rows = [
            ("Pico-Temperatur", it_text, self.WHITE),
            ("RAM frei/Min (kB)", mem_text, self.WHITE),
            ("Größter Block/Min (kB)", blk_text, self.WHITE),
            ("Flash", flash_text, self.WHITE),
            ("Reset-Ursache", sysinfo.get("reset_cause", "--"), self.WHITE),
            ("Selbsttest", st_label, st_pen),
        ]
        self._kv_page("System", rows)

# EOF 2026-12-15
