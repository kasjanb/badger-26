"""Small stop-and-wait Bluetooth protocol over badgeware.link."""

import struct
from arena import Arena

RETRY_MS = 400
TIMEOUT_MS = 12000


class Duel:
    def __init__(self, link, seed):
        self.link = link
        self.seed = seed & 0x7FFFFFFF
        self.role = 0 if link.central else 1
        self.game = None
        self.ready = False
        self.their_ready = False
        self.pending = None
        self.pending_at = -RETRY_MS
        self.pending_since = None
        self.last_rx = 0
        self.last_heartbeat = -RETRY_MS
        self.started_at = None
        self.accepted_turn = -1
        self.error = ""

    def send(self, packet):
        self.link.send(b"FF1" + packet)

    def fail(self, message):
        self.error = message
        print("Fork Fight: " + message)

    def tick(self, now):
        if self.started_at is None:
            self.started_at = now
            self.last_rx = now
        if self.error:
            return
        if now - self.last_rx > TIMEOUT_MS:
            self.fail("Peer timed out")
            return
        if self.ready and self.their_ready and self.role == 0 and self.game is None:
            self.game = Arena(self.seed)
            self.pending = b"S" + struct.pack("<I", self.seed)
        if self.pending is not None:
            if self.pending_since is None:
                self.pending_since = now
            elif now - self.pending_since > TIMEOUT_MS:
                self.fail("Sync timed out")
                return
        if self.pending is not None and now - self.pending_at >= RETRY_MS:
            self.send(self.pending)
            self.pending_at = now
        if now - self.last_heartbeat >= RETRY_MS:
            self.last_heartbeat = now
            self.send(b"R" + bytes((int(self.ready),)))
            if self.game is not None and self.game.projectile is None:
                self.send(b"C" + struct.pack("<IHH", self.seed, self.game.turn,
                                             self.game.digest()))

    def receive(self, packet, now):
        if packet[:3] != b"FF1" or self.error:
            return
        body = packet[4:]
        kind = packet[3:4]
        if kind == b"R" and len(body) == 1 and body[0] in (0, 1):
            self.their_ready = bool(body[0])
        elif kind == b"S" and len(body) == 4 and self.role == 1 and self.ready:
            seed = struct.unpack("<I", body)[0]
            if self.game is None:
                self.seed = seed
                self.game = Arena(seed)
            if seed == self.seed:
                self.send(b"s" + body)
        elif kind == b"s" and len(body) == 4 and self.role == 0:
            if self.pending == b"S" + body:
                self.pending = None
                self.pending_since = None
        elif kind == b"T" and len(body) == 11 and self.game is not None:
            seed, turn, digest, angle, power, weapon = struct.unpack("<IHHBBB", body)
            if seed != self.seed:
                return
            game = self.game
            if turn == self.accepted_turn:
                self.send(b"t" + struct.pack("<IH", seed, turn))
            elif (turn == game.turn and game.projectile is None
                  and game.winner is None and game.player != self.role):
                if digest != game.digest():
                    self.fail("State mismatch")
                    return
                try:
                    game.shoot(angle, power, weapon)
                except ValueError:
                    self.fail("Invalid peer shot")
                    return
                self.accepted_turn = turn
                self.send(b"t" + struct.pack("<IH", seed, turn))
        elif kind == b"t" and len(body) == 6 and self.pending is not None:
            if self.pending[:1] == b"T" and self.pending[1:7] == body:
                self.pending = None
                self.pending_since = None
        elif kind == b"C" and len(body) == 8 and self.game is not None:
            seed, turn, digest = struct.unpack("<IHH", body)
            game = self.game
            if (seed == self.seed and turn == game.turn
                    and game.projectile is None and digest != game.digest()):
                self.fail("State mismatch")
                return
        else:
            return
        self.last_rx = now

    def can_shoot(self):
        return (self.game is not None and self.pending is None
                and self.game.player == self.role and self.game.projectile is None
                and self.game.winner is None and not self.error)

    def shoot(self, angle, power, weapon):
        if not self.can_shoot():
            raise ValueError("Not your turn")
        game = self.game
        packet = b"T" + struct.pack("<IHHBBB", self.seed, game.turn,
                                     game.digest(), angle, power, weapon)
        game.shoot(angle, power, weapon)
        self.pending = packet
        self.pending_at = -RETRY_MS
        self.pending_since = None
