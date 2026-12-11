"""Deterministic, integer-only game rules, independent of badge graphics."""

WIDTH = 160
HEIGHT = 95  # The bottom 25 logical pixels belong to the controls, not terrain.
STEP_MS = 20
SCALE = 256
SHELL = 0
GRENADE = 1
WEAPONS = ("COMMIT", "SQUASH")

# Sine of 0..90 degrees at five-degree intervals, scaled by 1024.
SINE = (0, 89, 178, 265, 350, 433, 512, 587, 658, 724,
        784, 839, 887, 928, 962, 989, 1008, 1020, 1024)


def direction(angle):
    index = angle // 5
    sine = SINE[index if index <= 18 else 36 - index]
    cosine = SINE[abs(18 - index)]
    return (-cosine if index > 18 else cosine), -sine


class Arena:
    def __init__(self, seed):
        self.seed = seed & 0x7FFFFFFF
        self.random_state = self.seed or 1
        self.terrain = bytearray(WIDTH)
        level = 77
        target = 77
        for x in range(WIDTH):
            if x % 10 == 0:
                target = 65 + self.random() % 26
            level += (target > level) - (target < level)
            self.terrain[x] = level
        self.units = []
        for team in range(2):
            for slot in range(3):
                x = (18, 42, 65)[slot] if team == 0 else (141, 117, 94)[slot]
                self.units.append([x, self.terrain[x] - 1, 100])
        self.player = 0
        self.cursors = [0, 0]
        self.active = 0
        self.turn = 0
        self.wind = self.random() % 9 - 4
        self.projectile = None
        self.winner = None
        self.blast = None

    def random(self):
        self.random_state = (self.random_state * 1103515245 + 12345) & 0x7FFFFFFF
        return self.random_state

    def digest(self):
        value = 5381
        values = list(self.terrain)
        for unit in self.units:
            values.extend(unit)
        values.extend((self.turn, self.player, self.active,
                       self.random_state, self.wind + 4))
        for item in values:
            value = ((value * 33) ^ item) & 0xFFFF
        return value

    def shoot(self, angle, power, weapon):
        if (self.projectile is not None or self.winner is not None
                or not 5 <= angle <= 175 or angle % 5
                or not 20 <= power <= 100 or weapon not in (SHELL, GRENADE)):
            raise ValueError("Invalid shot")
        x, y, _ = self.units[self.active]
        dx, dy = direction(angle)
        speed = 140 + power * 5
        self.projectile = [x * SCALE, (y - 7) * SCALE,
                           dx * speed // 1024, dy * speed // 1024,
                           0, weapon]
        self.blast = None

    def step(self):
        shot = self.projectile
        if shot is None:
            return
        shot[4] += 1
        shot[2] += self.wind
        shot[3] += 9
        # Substeps prevent fast shells skipping through a character or ridge.
        old_x, old_y = shot[0], shot[1]
        new_x, new_y = old_x + shot[2], old_y + shot[3]
        for part in range(1, 5):
            shot[0] = old_x + (new_x - old_x) * part // 4
            shot[1] = old_y + (new_y - old_y) * part // 4
            x, y = shot[0] // SCALE, shot[1] // SCALE
            if x < 0 or x >= WIDTH or y >= HEIGHT:
                self.finish_turn()
                return
            hit_unit = any(
                unit[2] > 0 and abs(unit[0] - x) <= 3
                and unit[1] - 7 <= y <= unit[1]
                and (i != self.active or shot[4] > 8)
                for i, unit in enumerate(self.units)
            )
            hit_ground = y >= self.terrain[x]
            if hit_unit or hit_ground:
                if shot[5] == GRENADE and not hit_unit and shot[4] < 100:
                    shot[1] = (self.terrain[x] - 1) * SCALE
                    shot[3] = -abs(shot[3]) * 3 // 5
                    shot[2] = shot[2] * 3 // 4
                    break
                self.explode(x, y, 13 if shot[5] == SHELL else 19)
                return
        if shot[5] == GRENADE and shot[4] >= 100:
            self.explode(shot[0] // SCALE, shot[1] // SCALE, 19)
        elif shot[4] >= 400:
            self.finish_turn()

    def explode(self, x, y, radius):
        self.blast = (x, y, radius)
        for unit in self.units:
            if unit[2] <= 0:
                continue
            distance = abs(unit[0] - x) + abs(unit[1] - 3 - y)
            damage = max(0, (radius + 8 - distance) * 5)
            unit[2] = max(0, unit[2] - damage)
        for column in range(max(0, x - radius), min(WIDTH, x + radius + 1)):
            dx = column - x
            depth = 0
            while (depth + 1) ** 2 + dx * dx <= radius * radius:
                depth += 1
            if y + depth >= self.terrain[column] and y - depth < HEIGHT:
                self.terrain[column] = min(HEIGHT, max(self.terrain[column], y + depth))
        for unit in self.units:
            if unit[2] > 0:
                ground = self.terrain[unit[0]] - 1
                fall = max(0, ground - unit[1])
                unit[1] = ground
                unit[2] = 0 if ground >= HEIGHT - 1 else max(0, unit[2] - max(0, fall - 9) * 3)
        self.finish_turn()

    def finish_turn(self):
        self.projectile = None
        living = [any(u[2] > 0 for u in self.units[t * 3:t * 3 + 3])
                  for t in range(2)]
        if not all(living):
            self.winner = 0 if living[0] else (1 if living[1] else -1)
            self.turn += 1
            return
        self.cursors[self.player] = (self.active % 3 + 1) % 3
        self.player = 1 - self.player
        for offset in range(3):
            slot = (self.cursors[self.player] + offset) % 3
            index = self.player * 3 + slot
            if self.units[index][2] > 0:
                self.active = index
                self.cursors[self.player] = slot
                break
        self.turn += 1
        self.wind = self.random() % 9 - 4
