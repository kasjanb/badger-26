"""Fork Fight: tiny teams, big merge conflicts."""

import os
import sys


APP_DIR = "/system/apps/fork_fight"
os.chdir(APP_DIR)
sys.path.insert(0, APP_DIR)

from arena import Arena, HEIGHT, STEP_MS, WEAPONS, direction

screen.antialias = image.OFF
screen.font = font.nope
W, H = screen.width, screen.height
BG = color.rgb(13, 17, 29)
PANEL = color.rgb(24, 31, 48)
INK = color.rgb(236, 243, 255)
DIM = color.rgb(137, 155, 181)
TEAMS = (color.rgb(73, 226, 168), color.rgb(248, 140, 171))
SOIL = color.rgb(69, 58, 91)
GRASS = color.rgb(144, 126, 201)
GOLD = color.rgb(255, 215, 117)
sprites = image.load("cats.png").spritesheet(2, 1)

game = None
duel = None
link = None
proximity = None
state = "title"
choice = 0
message = ""
angle = 45
power = 65
weapon = 0
elapsed = 0
accumulator = 0
input_ms = 0
shown_turn = -1
blast_until = 0
confirm_quit = False


def text(label, x, y, pen=INK):
    screen.pen = pen
    screen.text(label, x, y)


def centre(label, y, pen=INK):
    width, _ = screen.measure_text(label)
    text(label, (W - width) // 2, y, pen)


def box(x, y, width, height, pen):
    screen.pen = pen
    screen.rectangle(x, y, width, height)


def close_link():
    global link, proximity, duel
    if link is not None:
        link.leave()
        link.close()
    link = None
    proximity = None
    duel = None


def title(note=""):
    global state, game, message, confirm_quit
    close_link()
    game = None
    state = "title"
    message = note
    confirm_quit = False


def start_local():
    global game, state, shown_turn, accumulator
    game = Arena(badge.ticks)
    state = "play"
    shown_turn = -1
    accumulator = 0


def start_bluetooth():
    global link, proximity, state, message
    try:
        from badgeware import link as badgelink
    except ImportError as error:
        message = "Bluetooth unavailable"
        print("Fork Fight Bluetooth unavailable: " + str(error))
        return
    try:
        link = badgelink.Link("fork-fight-v1")
        proximity = badgelink.Proximity(link)
    except (OSError, RuntimeError) as error:
        print("Fork Fight Bluetooth error: " + str(error))
        title("Bluetooth failed")
        return
    message = ""
    state = "lobby"


def network():
    global duel, game, state, shown_turn, accumulator
    if link is None:
        return
    link.pump()
    if link.linked:
        if duel is None:
            from duel import Duel
            duel = Duel(link, badge.ticks)
            state = "offer"
        for packet in link.receive():
            duel.receive(packet, elapsed)
        duel.tick(elapsed)
        if duel.error:
            title(duel.error)
            return
        if duel.game is not None and game is None:
            game = duel.game
            state = "play"
            shown_turn = -1
            accumulator = 0
    elif duel is not None:
        title("Peer disconnected")
        return
    else:
        proximity.update(badge.ticks)
    link.update()


def cat(team, x, y, scale=1):
    screen.blit(sprites.sprite(team, 0), rect(x, y, 9 * scale, 10 * scale))


def draw_title():
    box(0, 0, W, H, BG)
    centre("FORK FIGHT", 9, GOLD)
    centre("tiny teams. big diffs.", 23, DIM)
    cat(0, 15, 41, 2)
    cat(1, W - 33, 41, 2)
    screen.pen = DIM
    screen.line(39, 49, W - 40, 49)
    centre("vs", 44)
    for row, label in enumerate(("PASS & PLAY", "BLUETOOTH")):
        y = 70 + row * 14
        if row == choice:
            box(17, y - 2, W - 34, 13, PANEL)
        centre(("> " if row == choice else "  ") + label, y,
               TEAMS[row] if row == choice else DIM)
    centre(message or "UP/DN + SELECT", 106, DIM)


def draw_lobby():
    box(0, 0, W, H, BG)
    centre("FORK FIGHT / LINK", 9, GOLD)
    cat(0, 34, 30, 2)
    cat(1, W - 52, 30, 2)
    if duel is None:
        centre("Bring badges together", 61)
        centre("Searching for rival...", 76, DIM)
    else:
        centre("Rival found!", 57, TEAMS[duel.role])
        centre("You are P%d" % (duel.role + 1), 70)
        centre("Waiting for rival..." if duel.ready else "SELECT to accept", 85, GOLD)
    centre("BACK cancel", 106, DIM)


def my_turn():
    return duel is None or duel.can_shoot()


def draw_arena():
    box(0, 0, W, H, BG)
    # Scale the 160x120 logical layout with the current surface.
    sx, sy = W / 160, H / 120
    for x, ground in enumerate(game.terrain):
        box(int(x * sx), int(ground * sy), max(1, int(sx)), int((HEIGHT - ground) * sy), SOIL)
        if ground < HEIGHT:
            box(int(x * sx), int(ground * sy), max(1, int(sx)), max(1, int(sy)), GRASS)
    for index, unit in enumerate(game.units):
        x, y, hp = unit
        if hp <= 0:
            continue
        team = index // 3
        cat(team, int((x - 4) * sx), int((y - 9) * sy))
        box(int((x - 4) * sx), int((y - 13) * sy), 9, 2, PANEL)
        box(int((x - 4) * sx), int((y - 13) * sy), max(1, hp * 9 // 100), 2, TEAMS[team])
        if index == game.active and game.winner is None:
            text("v", int((x - 2) * sx), int((y - 23) * sy), GOLD)
    shot = game.projectile
    if shot is not None:
        x, y = shot[0] // 256, shot[1] // 256
        box(int(x * sx) - 1, max(17, int(y * sy)) - 1, 3, 3, GOLD)
        if y < 17:
            text("^", max(1, min(W - 8, int(x * sx))), 17, GOLD)
    elif game.blast is not None and elapsed < blast_until:
        x, y, radius = game.blast
        screen.pen = GOLD
        screen.shape(shape.circle(int(x * sx), int(y * sy), radius * (blast_until - elapsed) // 550))
    elif game.winner is None:
        x, y, _ = game.units[game.active]
        dx, dy = direction(angle)
        screen.pen = GOLD
        screen.line(int(x * sx), int((y - 7) * sy),
                    int((x + dx * 12 // 1024) * sx), int((y - 7 + dy * 12 // 1024) * sy))
    box(0, 0, W, 17, PANEL)
    if game.winner is None:
        text("P%d/%s" % (game.player + 1, "ABC"[game.active % 3]), 3, 3, TEAMS[game.player])
        text("HP%d" % game.units[game.active][2], 48, 3)
        text("W%+d" % game.wind, W - 34, 3, GOLD)
    else:
        centre("MERGE COMPLETE", 3, GOLD)
    box(0, H - 26, W, 26, PANEL)
    if game.winner is not None:
        centre("DRAW!" if game.winner == -1 else "P%d wins the fork!" % (game.winner + 1),
               H - 26, GOLD)
        centre("SELECT title", H - 13, DIM)
    elif shot is not None:
        centre("COMMIT IN FLIGHT" if shot[5] == 0 else "SQUASH!  fuse: 2s", H - 26, GOLD)
        centre("Watch that diff...", H - 13, DIM)
    elif not my_turn():
        centre("Syncing..." if duel.pending else "Rival is aiming...", H - 26, DIM)
        centre("You are P%d  MENU quit" % (duel.role + 1), H - 13, TEAMS[duel.role])
    else:
        text("%s A%d P%d" % (WEAPONS[weapon], angle, power), 3, H - 26, GOLD)
        centre("L/R aim U/D pwr SEL fire", H - 13, DIM)
    if confirm_quit:
        box(7, 37, W - 14, 43, PANEL)
        centre("Leave this match?", 42, GOLD)
        centre("SELECT yes", 55)
        centre("BACK no", 67, DIM)


def controls(dt):
    global angle, power, weapon, input_ms, confirm_quit
    if badge.pressed(BUTTON_MENU):
        confirm_quit = not confirm_quit
    if confirm_quit:
        if badge.pressed(BUTTON_SELECT):
            title()
        elif badge.pressed(BUTTON_BACK):
            confirm_quit = False
        return
    if game.winner is not None:
        if badge.pressed(BUTTON_SELECT):
            title()
        return
    if game.projectile is not None or not my_turn():
        return
    input_ms += dt
    if input_ms >= 100 or any(badge.pressed(button) for button in
                              (BUTTON_LEFT, BUTTON_RIGHT, BUTTON_UP, BUTTON_DOWN)):
        input_ms = 0
        angle = max(5, min(175, angle + 5 * (
            int(badge.held(BUTTON_LEFT) or badge.pressed(BUTTON_LEFT))
            - int(badge.held(BUTTON_RIGHT) or badge.pressed(BUTTON_RIGHT)))))
        power = max(20, min(100, power + 2 * (
            int(badge.held(BUTTON_UP) or badge.pressed(BUTTON_UP))
            - int(badge.held(BUTTON_DOWN) or badge.pressed(BUTTON_DOWN)))))
    if badge.pressed(BUTTON_BACK):
        weapon = 1 - weapon
    if badge.pressed(BUTTON_SELECT):
        if duel is None:
            game.shoot(angle, power, weapon)
        else:
            duel.shoot(angle, power, weapon)


def update():
    global elapsed, accumulator, choice, shown_turn
    global angle, power, weapon, blast_until
    dt = min(100, max(0, badge.ticks_delta))
    elapsed += max(0, badge.ticks_delta)
    network()
    if state == "title":
        if badge.pressed(BUTTON_UP) or badge.pressed(BUTTON_DOWN):
            choice = 1 - choice
        if badge.pressed(BUTTON_SELECT):
            if choice == 0:
                start_local()
            else:
                start_bluetooth()
        draw_title()
        return
    if state in ("lobby", "offer"):
        if badge.pressed(BUTTON_BACK):
            title()
            draw_title()
            return
        if duel is not None and badge.pressed(BUTTON_SELECT):
            duel.ready = True
        draw_lobby()
        return
    if game.turn != shown_turn:
        shown_turn = game.turn
        angle = 45 if game.player == 0 else 135
        power = 65
        weapon = 0
        if game.blast is not None:
            blast_until = elapsed + 550
    controls(dt)
    if game is None:
        draw_title()
        return
    if game.projectile is not None:
        accumulator += dt
        while accumulator >= STEP_MS and game.projectile is not None:
            game.step()
            accumulator -= STEP_MS
    else:
        accumulator = 0
    draw_arena()


def on_exit():
    close_link()


run(update)
