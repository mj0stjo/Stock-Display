# ======================================================================
#  BÖRSEN-LED
#  Index-Ticker für eine 64x32-LED-Matrix (Waveshare P3) am
#  Adafruit Matrix Portal S3, programmiert in CircuitPython.
#
#  Was passiert hier?
#  Das Programm zeigt nacheinander mehrere Börsenindizes an. Pro Index:
#
#    +----------------------------------------------------------------+
#    | ▌DAX                                                    +0,53% |  <- Kopfzeile (groß)
#    |                                                                |
#    |                         24.123,45                              |  <- aktueller Stand
#    |                                                                |
#    |  ___/\__/\_____/\____                   <- Tagesverlauf        |
#    | /                    \___/\___ ...      (Flächendiagramm)      |
#    +----------------------------------------------------------------+
#
#  Die Kursdaten kommen aus dem Internet (Yahoo Finance) über WLAN.
#
#  Dateien auf dem Laufwerk CIRCUITPY:
#    code.py        <- dieses Programm (startet automatisch beim Einschalten)
#    settings.toml  <- WLAN-Name und -Passwort
#    lib/           <- Zusatz-Bibliotheken: adafruit_requests,
#                      adafruit_connection_manager
#
#  Tipp: Sobald du diese Datei speicherst, startet das Board das
#  Programm automatisch neu. Fehlermeldungen und print()-Ausgaben
#  siehst du in der seriellen Konsole.
# ======================================================================

# --- Bibliotheken laden ------------------------------------------------
# "import" holt fertige Bausteine, die wir benutzen wollen.
import gc            # Garbage Collector: räumt nicht mehr benutzten Speicher auf
import os            # liest u. a. Werte aus settings.toml
import time          # Zeit messen und warten

import board         # Pin-Namen des Matrix Portal S3 (z. B. board.MTX_R1)
import displayio     # Grafiksystem von CircuitPython (Bitmaps, Farbpaletten)
import framebufferio # verbindet displayio mit der LED-Matrix
import rgbmatrix     # steuert die LED-Matrix über den HUB75-Anschluss an
import supervisor    # erlaubt z. B. einen Neustart des Programms
import wifi          # WLAN-Funktionen


# ======================================================================
#  1) EINSTELLUNGEN – hier darfst du nach Herzenslust herumspielen
# ======================================================================

# Welche Indizes sollen angezeigt werden?
# Jeder Eintrag besteht aus zwei Teilen:
#   1. das Kürzel bei Yahoo Finance (auf finance.yahoo.com suchen,
#      das Kürzel steht in Klammern hinter dem Namen, z. B. "^GDAXI")
#   2. der Name, der auf dem Display erscheinen soll.
#      WICHTIG: höchstens 4 Zeichen, sonst stößt er an die Prozentzahl!
#      Erlaubt sind A-Z, 0-9 und die Zeichen . , % + - & und Leerzeichen.
#
# Weitere Ideen: ("^STOXX50E", "SX5E"), ("^N225", "NIKK"),
#                ("BTC-EUR", "BTC"), ("AAPL", "AAPL"), ("EURUSD=X", "EUR")
INDICES = [
    ("^GDAXI", "DAX"),               # DAX 40 (Deutschland)
    ("^990100-USD-STRD", "MSCI"),    # MSCI World (in US-Dollar)
    ("^GSPC", "S&P"),                # S&P 500 (USA)
    ("^DJI", "DOW"),                 # Dow Jones (USA)
    ("^NDX", "NDX"),                 # Nasdaq-100 (USA, Technologie)
]

SHOW_SEC = 6        # Wie viele Sekunden bleibt ein Index auf dem Display?
UPDATE_SEC = 300    # Nach wie vielen Sekunden werden die Daten neu geladen?
                    # (300 s = 5 min; nicht zu klein, sonst blockt Yahoo uns)
BRIGHTNESS = 0.5    # Helligkeit von 0.1 (dunkel) bis 1.0 (volle Pulle).
                    # Hohe Werte ziehen mehr Strom!

WIDTH = 64          # Breite des Panels in Pixeln
HEIGHT = 32         # Höhe des Panels in Pixeln

# Die Internetadresse, von der wir die Kurse holen.
# {} wird später durch das Kürzel ersetzt.
# range=1d     -> Daten von heute (bzw. vom letzten Handelstag)
# interval=5m  -> ein Datenpunkt alle 5 Minuten (für das Diagramm)
URL = "https://query1.finance.yahoo.com/v8/finance/chart/{}?range=1d&interval=5m"

# Yahoo antwortet nur, wenn wir uns wie ein Browser ausgeben.
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}


# ======================================================================
#  2) FARBEN
# ======================================================================
# Das Display arbeitet mit einer "Palette": eine Liste von Farben, und
# jedes Pixel speichert nur die Nummer seiner Farbe (0, 1, 2, ...).
# Farben werden als Rot-, Grün- und Blau-Anteil von 0 bis 255 angegeben.

def rgb(r, g, b):
    """Baut aus Rot/Grün/Blau (0-255) eine Farbe und rechnet die
    Helligkeit (BRIGHTNESS) gleich mit ein."""
    r = int(r * BRIGHTNESS)
    g = int(g * BRIGHTNESS)
    b = int(b * BRIGHTNESS)
    return (r << 16) | (g << 8) | b   # zusammensetzen zu 0xRRGGBB


# Den Farbnummern geben wir lesbare Namen: BLACK = 0, WHITE = 1, ...
BLACK, WHITE, GREEN, RED, GREEN_DIM, RED_DIM, GRAY, ACCENT = range(8)

palette = displayio.Palette(8)          # Platz für 8 Farben
palette[BLACK] = 0x000000               # Hintergrund (LEDs aus)
palette[WHITE] = rgb(200, 200, 200)     # Name und Kurs
palette[GREEN] = rgb(0, 220, 60)        # Kurs gestiegen
palette[RED] = rgb(240, 30, 30)         # Kurs gefallen
palette[GREEN_DIM] = rgb(0, 55, 15)     # Fläche unter dem Diagramm (grün)
palette[RED_DIM] = rgb(70, 8, 8)        # Fläche unter dem Diagramm (rot)
palette[GRAY] = rgb(70, 70, 70)         # Vortageslinie, Statusmeldungen
palette[ACCENT] = rgb(255, 140, 0)      # orangener Balken links oben

# Das "Bitmap" ist unsere Leinwand: 64x32 Pixel, jedes mit einer
# Farbnummer. Wir malen hier hinein und schicken es dann ans Display.
bitmap = displayio.Bitmap(WIDTH, HEIGHT, 8)


# ======================================================================
#  3) SCHRIFT
# ======================================================================
# Eine selbst gezeichnete Pixelschrift, 7 Pixel hoch.
# Jedes Zeichen besteht aus 7 Zeilen: "#" = LED an, "." = LED aus.
# Die Breite ergibt sich aus der Länge der Zeilen (meist 5 Pixel).
# Du willst ein neues Zeichen? Einfach unten eine Zeile ergänzen!
FONT = {
    "0": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": (".###.", "#...#", "....#", "..##.", "....#", "#...#", ".###."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": ("..##.", ".#...", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "...#.", ".##.."),
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".####"),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": ("###", ".#.", ".#.", ".#.", ".#.", ".#.", "###"),
    "J": ("..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    ".": ("..", "..", "..", "..", "..", "##", "##"),
    ",": ("..", "..", "..", "..", ".#", ".#", "#."),
    "%": ("##..#", "##..#", "...#.", "..#..", ".#...", "#..##", "#..##"),
    "+": (".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."),
    "-": ("....", "....", "....", "####", "....", "....", "...."),
    "&": (".##..", "#..#.", "#.#..", ".#...", "#.#.#", "#..#.", ".##.#"),
    " ": ("...", "...", "...", "...", "...", "...", "..."),
}
FONT_HEIGHT = 7   # Höhe eines Zeichens in Pixeln
LETTER_GAP = 1    # Abstand zwischen zwei Zeichen in Pixeln


def text_width(text):
    """Berechnet, wie viele Pixel breit ein Text wird.
    Brauchen wir zum Zentrieren und Rechtsbündig-Ausrichten."""
    width = 0
    for char in text:
        glyph = FONT.get(char, FONT[" "])   # unbekanntes Zeichen -> Leerzeichen
        width += len(glyph[0]) + LETTER_GAP
    return max(0, width - LETTER_GAP)      # nach dem letzten Zeichen kein Abstand


def draw_text(x, y, text, color):
    """Malt einen Text in die Leinwand. (x, y) ist die linke obere Ecke.
    Pixel außerhalb des Displays werden einfach weggelassen."""
    for char in text:
        glyph = FONT.get(char, FONT[" "])
        for row in range(FONT_HEIGHT):            # Zeile für Zeile ...
            for col, pixel in enumerate(glyph[row]):  # ... Pixel für Pixel
                px, py = x + col, y + row
                if pixel == "#" and 0 <= px < WIDTH and 0 <= py < HEIGHT:
                    bitmap[px, py] = color
        x += len(glyph[0]) + LETTER_GAP           # weiter zum nächsten Zeichen


# ======================================================================
#  4) ZAHLEN HÜBSCH FORMATIEREN (deutsche Schreibweise)
# ======================================================================

def fmt_number(value, decimals=2):
    """Macht aus 24123.456 den Text "24.123,46":
    Punkt als Tausendertrennzeichen, Komma vor den Nachkommastellen."""
    text = ("%." + str(decimals) + "f") % abs(value)   # z. B. "24123.46"
    if "." in text:
        whole, frac = text.split(".")                  # "24123" und "46"
    else:
        whole, frac = text, ""
    # Von hinten in Dreiergruppen zerlegen: "24123" -> ["24", "123"]
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    result = ".".join(groups)                          # "24.123"
    if frac:
        result += "," + frac                           # "24.123,46"
    if value < 0:
        result = "-" + result
    return result


def fmt_change(percent):
    """Macht aus 0.534 den Text "+0,53%" (bzw. "-0,53%")."""
    sign = "+" if percent >= 0 else "-"
    return sign + fmt_number(abs(percent), 2) + "%"


# ======================================================================
#  5) BILDAUFBAU
# ======================================================================
# Hier wird festgelegt, wo auf dem Display was erscheint.
# y = 0 ist ganz oben, y = 31 ganz unten.
HEADER_Y = 0                 # Kopfzeile: Zeilen 0 bis 6
VALUE_Y = 10                 # Kurs:      Zeilen 10 bis 16
CHART_TOP = 20               # Diagramm:  Zeilen 20 ...
CHART_BOTTOM = HEIGHT - 1    #            ... bis 31


def draw_header(name, change_text=None, up=True):
    """Kopfzeile: orangener Balken, Name links, Prozent rechts."""
    for y in range(HEADER_Y, HEADER_Y + FONT_HEIGHT):   # Balken, 2 Pixel breit
        bitmap[0, y] = ACCENT
        bitmap[1, y] = ACCENT
    draw_text(3, HEADER_Y, name, WHITE)
    if change_text:
        x = WIDTH - text_width(change_text)             # rechtsbündig
        draw_text(x, HEADER_Y, change_text, GREEN if up else RED)


def draw_value(price):
    """Aktueller Stand, mittig. Passt er mit Nachkommastellen nicht
    aufs Display, lassen wir sie weg."""
    text = fmt_number(price, 2)
    if text_width(text) > WIDTH:
        text = fmt_number(price, 0)
    x = (WIDTH - text_width(text)) // 2                 # zentrieren
    draw_text(x, VALUE_Y, text, WHITE)


def draw_chart(values, prev_close, up):
    """Tagesverlauf als Flächendiagramm.
    values     = Liste der Kurse über den Tag
    prev_close = Schlusskurs vom Vortag (als gepunktete Linie)"""
    if not values:
        return

    # Kleinsten und größten Wert finden, damit das Diagramm die
    # verfügbare Höhe optimal ausnutzt.
    lo = min(min(values), prev_close)
    hi = max(max(values), prev_close)
    if hi - lo < 1e-9:          # alle Werte gleich -> nicht durch 0 teilen
        hi = lo + 1
    height = CHART_BOTTOM - CHART_TOP

    def to_y(v):
        """Rechnet einen Kurs in eine Pixelzeile um (hoher Kurs = weiter oben)."""
        return CHART_BOTTOM - int((v - lo) / (hi - lo) * height + 0.5)

    # Gepunktete Linie beim Vortagesschluss: jedes dritte Pixel
    y_prev = to_y(prev_close)
    for x in range(0, WIDTH, 3):
        bitmap[x, y_prev] = GRAY

    line_color = GREEN if up else RED
    fill_color = GREEN_DIM if up else RED_DIM

    # Für jede der 64 Spalten den passenden Kurs aus der Liste nehmen.
    # (Die Liste hat meist mehr als 64 Werte, also wird "ausgedünnt".)
    count = len(values)
    for x in range(WIDTH):
        i = x * (count - 1) // (WIDTH - 1) if count > 1 else 0
        y = to_y(values[i])
        for yy in range(y + 1, CHART_BOTTOM + 1):   # Fläche darunter
            bitmap[x, yy] = fill_color
        bitmap[x, y] = line_color                   # die Linie selbst


def render(name, entry, status="LADE..."):
    """Malt einen kompletten Bildschirm für einen Index.
    entry = die geladenen Daten, oder None, wenn noch keine da sind."""
    bitmap.fill(BLACK)                               # alles löschen
    if entry is None:                                # noch keine Daten:
        draw_header(name)                            # nur Name + Statustext
        x = (WIDTH - text_width(status)) // 2
        draw_text(x, VALUE_Y + 2, status, GRAY)
        return

    price = entry["price"]                           # aktueller Kurs
    prev = entry["prev"]                             # Vortagesschluss
    percent = (price - prev) / prev * 100 if prev else 0.0
    up = percent >= 0                                # gestiegen oder gefallen?

    draw_header(name, fmt_change(percent), up)
    draw_value(price)
    draw_chart(entry["closes"], prev, up)


# ======================================================================
#  6) DATEN AUS DEM INTERNET HOLEN
# ======================================================================
requests = None   # wird beim ersten Abruf eingerichtet


def ensure_network():
    """Sorgt dafür, dass WLAN verbunden ist und wir Anfragen ins
    Internet schicken können."""
    global requests
    if not wifi.radio.connected:
        wifi.radio.connect(
            os.getenv("CIRCUITPY_WIFI_SSID"),       # aus settings.toml
            os.getenv("CIRCUITPY_WIFI_PASSWORD"),
        )
    if requests is None:
        # Diese Bibliotheken liegen im Ordner lib/ auf dem Board.
        import adafruit_connection_manager
        import adafruit_requests

        pool = adafruit_connection_manager.get_radio_socketpool(wifi.radio)
        ssl_context = adafruit_connection_manager.get_radio_ssl_context(wifi.radio)
        requests = adafruit_requests.Session(pool, ssl_context)


def fetch(symbol):
    """Holt die Kursdaten für ein Kürzel und gibt nur das zurück,
    was wir brauchen (die Antwort von Yahoo ist ziemlich groß)."""
    ensure_network()
    # "^" darf so nicht in eine Internetadresse -> als "%5E" schreiben
    url = URL.format(symbol.replace("^", "%5E"))
    gc.collect()                                     # Speicher frei machen
    with requests.get(url, headers=HEADERS, timeout=15) as response:
        if response.status_code != 200:              # 200 = "alles ok"
            raise RuntimeError("HTTP %d" % response.status_code)
        data = response.json()                       # Text -> Python-Dictionary

    # Aufbau der Antwort (vereinfacht):
    # {"chart": {"result": [{"meta": {...}, "indicators": {"quote": [{"close": [...]}]}}]}}
    result = data["chart"]["result"][0]
    meta = result["meta"]
    price = meta["regularMarketPrice"]
    prev = meta.get("chartPreviousClose") or meta.get("previousClose") or price
    try:
        # Kurse im 5-Minuten-Takt; Lücken (None) werfen wir raus
        closes = [c for c in result["indicators"]["quote"][0]["close"] if c is not None]
    except (KeyError, IndexError, TypeError):
        closes = []
    del data, result, meta                           # große Antwort wegwerfen
    gc.collect()
    closes.append(price)                             # Diagramm endet beim aktuellen Kurs
    return {"price": price, "prev": prev, "closes": closes, "time": time.monotonic()}


# ======================================================================
#  7) HAUPTPROGRAMM
# ======================================================================

def main():
    # --- LED-Matrix einrichten ---
    displayio.release_displays()
    matrix = rgbmatrix.RGBMatrix(
        width=WIDTH,
        height=HEIGHT,
        bit_depth=4,     # Farbtiefe: 4 Bit pro Farbe = 16 Helligkeitsstufen
        rgb_pins=[       # Datenleitungen für obere und untere Panelhälfte
            board.MTX_R1, board.MTX_G1, board.MTX_B1,
            board.MTX_R2, board.MTX_G2, board.MTX_B2,
        ],
        # 64x32-Panel: 4 Adressleitungen (A-D). Für 64x64 käme MTX_ADDRE dazu.
        addr_pins=[board.MTX_ADDRA, board.MTX_ADDRB, board.MTX_ADDRC, board.MTX_ADDRD],
        clock_pin=board.MTX_CLK,
        latch_pin=board.MTX_LAT,
        output_enable_pin=board.MTX_OE,
    )
    # auto_refresh=False: Wir sagen selbst, wann das Bild fertig ist
    # (display.refresh()). So sieht man nie ein halb gemaltes Bild.
    display = framebufferio.FramebufferDisplay(matrix, auto_refresh=False)
    group = displayio.Group()
    group.append(displayio.TileGrid(bitmap, pixel_shader=palette))
    display.root_group = group

    cache = {}      # gespeicherte Kursdaten: {"^GDAXI": {...}, ...}
    failures = 0    # wie viele Fehler hintereinander?
    index = 0       # welcher Index ist gerade dran?
    status = "FEHLER"   # Text, der erscheint, wenn keine Daten da sind

    # --- Endlosschleife: läuft, bis der Strom weg ist ---
    while True:
        symbol, name = INDICES[index]
        entry = cache.get(symbol)

        # Daten neu laden, wenn noch keine da sind oder sie zu alt sind
        if entry is None or time.monotonic() - entry["time"] > UPDATE_SEC:
            if entry is None:              # beim allerersten Mal "LADE..." zeigen
                render(name, None)
                display.refresh()
            try:
                cache[symbol] = fetch(symbol)
                failures = 0
            except Exception as error:     # irgendwas ging schief (WLAN, Yahoo, ...)
                print("Fehler bei", symbol, ":", error)
                failures += 1
                # Liegt es am WLAN? Dann zeigen wir "WLAN?" statt "FEHLER",
                # damit man sofort weiß, wo man suchen muss.
                if not wifi.radio.connected:
                    status = "WLAN?"
                    print("Kein WLAN! Stimmen Name und Passwort in settings.toml?")
                else:
                    status = "FEHLER"
                if entry is not None:
                    # alte Daten weiter anzeigen, in 1 Minute nochmal versuchen
                    entry["time"] = time.monotonic() - UPDATE_SEC + 60
                if failures >= 10:
                    # zu viele Fehler am Stück -> Programm komplett neu starten
                    print("Zu viele Fehler, starte neu ...")
                    time.sleep(5)
                    supervisor.reload()

        # Bildschirm malen und anzeigen
        render(name, cache.get(symbol), status)
        display.refresh()
        time.sleep(SHOW_SEC)

        index = (index + 1) % len(INDICES)   # nächster Index (am Ende wieder von vorn)


# Startpunkt: CircuitPython führt code.py aus, dabei ist __name__ == "__main__"
if __name__ == "__main__":
    main()
