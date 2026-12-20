# ======================================================================
#  WILLKOMMENSBILD – Wirtschaftsingenieur-Zwischenprüfung
#
#  Dieses Programm ist nur ein Platzhalter: Es zeigt, dass Board und
#  LED-Matrix funktionieren. Den echten Börsenticker musst du selbst
#  aufspielen – wie, steht in deiner Anleitung. Viel Erfolg!
# ======================================================================
import board
import displayio
import framebufferio
import rgbmatrix
 
WIDTH = 64
HEIGHT = 32
 
# --- LED-Matrix einrichten ---
displayio.release_displays()
matrix = rgbmatrix.RGBMatrix(
    width=WIDTH,
    height=HEIGHT,
    bit_depth=4,
    rgb_pins=[
        board.MTX_R1, board.MTX_G1, board.MTX_B1,
        board.MTX_R2, board.MTX_G2, board.MTX_B2,
    ],
    addr_pins=[board.MTX_ADDRA, board.MTX_ADDRB, board.MTX_ADDRC, board.MTX_ADDRD],
    clock_pin=board.MTX_CLK,
    latch_pin=board.MTX_LAT,
    output_enable_pin=board.MTX_OE,
)
display = framebufferio.FramebufferDisplay(matrix, auto_refresh=False)
 
# --- Farben ---
BLACK, WHITE, RED, GREEN, BLUE, ORANGE = range(6)
palette = displayio.Palette(6)
palette[BLACK] = 0x000000
palette[WHITE] = 0x646464
palette[RED] = 0x780000
palette[GREEN] = 0x006E1E
palette[BLUE] = 0x000078
palette[ORANGE] = 0x7F4600
 
bitmap = displayio.Bitmap(WIDTH, HEIGHT, 6)
 
# --- Pixelschrift (nur die Buchstaben, die wir hier brauchen) ---
FONT = {
    "C": (".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".####"),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": ("###", ".#.", ".#.", ".#.", ".#.", ".#.", "###"),
    "N": ("#...#", "#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#"),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    "-": ("....", "....", "....", "####", "....", "....", "...."),
}
 
 
def text_width(text):
    return sum(len(FONT[c][0]) + 1 for c in text) - 1
 
 
def draw_centered(y, text, color):
    x = (WIDTH - text_width(text)) // 2
    for char in text:
        glyph = FONT[char]
        for row in range(7):
            for col, pixel in enumerate(glyph[row]):
                if pixel == "#":
                    bitmap[x + col, y + row] = color
        x += len(glyph[0]) + 1
 
 
# --- Rahmen in Rot, Grün, Blau (gleichzeitig ein Farbtest) ---
frame_colors = [RED, GREEN, BLUE]
for x in range(WIDTH):
    c = frame_colors[(x // 8) % 3]
    bitmap[x, 0] = c
    bitmap[x, HEIGHT - 1] = c
for y in range(HEIGHT):
    c = frame_colors[(y // 8) % 3]
    bitmap[0, y] = c
    bitmap[WIDTH - 1, y] = c
 
# --- Text ---
draw_centered(3, "ZWISCHEN-", WHITE)
draw_centered(12, "PRUEFUNG", WHITE)
draw_centered(21, "WI-ING", ORANGE)
 
group = displayio.Group()
group.append(displayio.TileGrid(bitmap, pixel_shader=palette))
display.root_group = group
display.refresh()
 
print("Willkommen zur Zwischenpruefung! Board und Matrix laufen.")
print("Naechster Schritt: den Boersen-Ticker aufspielen (siehe Anleitung).")
while True:
    pass
 
