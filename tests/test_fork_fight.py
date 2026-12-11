"""Host-side rules and lossy two-peer protocol tests; no badge connection."""

import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


APP = Path(__file__).resolve().parents[1] / "badge/apps/fork_fight"


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, APP / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


arena = load("fork_fight_arena", "arena.py")
with patch.dict(sys.modules, {"arena": arena}):
    duel = load("fork_fight_duel", "duel.py")


def resolve(game):
    steps = 0
    while game.projectile is not None and steps < 500:
        game.step()
        steps += 1
    if game.projectile is not None:
        raise AssertionError("Shot never finished")
    return steps


class RulesTests(unittest.TestCase):
    def test_alternates_and_cycles_survivors(self):
        game = arena.Arena(123)
        order = []
        for _ in range(8):
            order.append(game.active)
            game.finish_turn()
        self.assertEqual(order, [0, 3, 1, 4, 2, 5, 0, 3])
        game.units[2][2] = 0
        game.units[4][2] = 0
        game.finish_turn()
        self.assertEqual(game.active, 5)
        game.finish_turn()
        self.assertEqual(game.active, 0)

    def test_same_seed_and_shots_replay_identically(self):
        a, b = arena.Arena(7654), arena.Arena(7654)
        for turn in range(60):
            if a.winner is not None:
                break
            angle = (25 + turn * 5) % 175 or 5
            for game in (a, b):
                game.shoot(angle, 20 + turn % 81, turn % 2)
            # Different rendering rates/catch-up schedules cannot change physics.
            while a.projectile is not None or b.projectile is not None:
                a.step()
                for _ in range(4):
                    b.step()
            self.assertEqual(a.digest(), b.digest())
            self.assertEqual(a.units, b.units)
            self.assertEqual(a.terrain, b.terrain)
        self.assertIsNotNone(a.winner)
        self.assertNotEqual(arena.Arena(7654).terrain, arena.Arena(7655).terrain)

    def test_crater_damage_falling_and_win(self):
        game = arena.Arena(5)
        game.terrain[:] = bytes([75] * 160)
        for unit in game.units:
            unit[1] = 74
        x = game.units[3][0]
        game.explode(x, 71, 19)
        self.assertEqual(game.units[3][2], 0)
        self.assertGreater(game.terrain[x], 75)
        game.units[4][2] = game.units[5][2] = 0
        game.finish_turn()
        self.assertEqual(game.winner, 0)

    def test_fall_damage_and_bottomless_crater(self):
        game = arena.Arena(1)
        unit = game.units[0]
        unit[:] = [18, 74, 100]
        game.terrain[18] = 75
        # A low blast excavates below the cat without directly reaching it.
        game.explode(18, 86, 6)
        self.assertLess(unit[2], 100)
        self.assertGreater(unit[1], 74)
        game.units[1][:] = [42, 90, 100]
        game.terrain[42] = 91
        game.explode(42, 93, 19)
        self.assertEqual(game.units[1][2], 0)
        self.assertEqual(game.terrain[42], arena.HEIGHT)

    def test_grenade_bounces_until_fuse_shell_detonates(self):
        games = [arena.Arena(1), arena.Arena(1)]
        for weapon, game in enumerate(games):
            game.terrain[:] = bytes([80] * 160)
            game.units = [[10, 79, 100], [20, 79, 100], [30, 79, 100],
                          [130, 79, 100], [140, 79, 100], [150, 79, 100]]
            game.shoot(45, 50, weapon)
            game.projectile[:4] = [80 * 256, 79 * 256, 100, 300]
        games[0].step()
        games[1].step()
        self.assertIsNone(games[0].projectile)
        self.assertIsNotNone(games[1].projectile)
        self.assertLess(games[1].projectile[3], 0)
        self.assertEqual(resolve(games[1]), 99)
        self.assertIsNotNone(games[1].blast)

    def test_invalid_and_double_shots_rejected(self):
        game = arena.Arena(9)
        for params in ((0, 65, 0), (46, 65, 0), (45, 101, 0), (45, 65, 2)):
            with self.assertRaises(ValueError):
                game.shoot(*params)
        game.shoot(45, 65, 0)
        with self.assertRaises(ValueError):
            game.shoot(45, 65, 0)

    def test_out_of_bounds_miss_advances_and_simultaneous_death_draws(self):
        game = arena.Arena(9)
        game.shoot(5, 100, 0)
        game.projectile[0] = -256
        game.projectile[2] = -300
        game.step()
        self.assertEqual(game.active, 3)
        self.assertEqual(game.turn, 1)
        for unit in game.units:
            unit[2] = 0
        game.finish_turn()
        self.assertEqual(game.winner, -1)


class Link:
    def __init__(self, central):
        self.central = central
        self.outbox = []

    def send(self, packet):
        self.outbox.append(packet)


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.links = [Link(True), Link(False)]
        self.peers = [duel.Duel(self.links[0], 123), duel.Duel(self.links[1], 999)]
        self.now = 0
        self.drops = {}

    def cycle(self, count=1, physics=True):
        for _ in range(count):
            for peer in self.peers:
                peer.tick(self.now)
            for index, link in enumerate(self.links):
                packets, link.outbox = link.outbox, []
                for packet in packets:
                    kind = packet[3:4]
                    if self.drops.get(kind, 0):
                        self.drops[kind] -= 1
                        continue
                    self.peers[1 - index].receive(packet, self.now)
            if physics:
                for index, peer in enumerate(self.peers):
                    if peer.game:
                        for _ in range(index + 1):
                            peer.game.step()
            self.now += 20

    def connect(self):
        for peer in self.peers:
            peer.ready = True
        self.cycle(100)
        self.assertTrue(self.peers[0].can_shoot())
        self.assertEqual(self.peers[0].game.digest(), self.peers[1].game.digest())

    def test_mutual_consent_and_start_retries(self):
        self.peers[0].ready = True
        self.cycle(60)
        self.assertTrue(all(peer.game is None for peer in self.peers))
        self.drops = {b"S": 2, b"s": 2}
        self.peers[1].ready = True
        self.cycle(180)
        self.assertTrue(self.peers[0].can_shoot())
        self.assertFalse(self.peers[1].can_shoot())
        self.assertEqual(self.peers[1].game.seed, 123)

    def test_shot_loss_duplicate_ack_and_different_peer_speeds(self):
        self.connect()
        for turn in range(12):
            shooter = self.peers[turn % 2]
            if shooter.game.winner is not None:
                break
            self.drops = {b"T": 2, b"t": 2}
            shooter.shoot(45 if turn % 2 == 0 else 135, 65, turn % 2)
            self.cycle(450)
            for peer in self.peers:
                self.assertEqual(peer.error, "")
                self.assertEqual(peer.game.turn, turn + 1)
                self.assertIsNone(peer.pending)
            self.assertEqual(self.peers[0].game.digest(), self.peers[1].game.digest())

    def test_early_next_turn_packet_waits_for_slower_simulation(self):
        self.connect()
        a, b = self.peers
        a.shoot(45, 50, 0)
        self.cycle(1, physics=False)
        resolve(b.game)
        b.shoot(135, 50, 1)
        self.cycle(1, physics=False)
        self.assertEqual(a.game.turn, 0)
        self.assertIsNotNone(b.pending)
        resolve(a.game)
        self.cycle(25, physics=False)
        self.assertEqual(a.accepted_turn, 1)
        self.assertIsNone(b.pending)
        resolve(a.game)
        resolve(b.game)
        self.assertEqual(a.game.digest(), b.game.digest())

    def test_state_mismatch_and_timeout_are_explicit(self):
        self.connect()
        self.peers[1].game.units[0][2] -= 1
        self.peers[0].shoot(45, 65, 0)
        self.cycle(1)
        self.assertEqual(self.peers[1].error, "State mismatch")
        peer = duel.Duel(Link(True), 1)
        peer.tick(100)
        peer.tick(12101)
        self.assertEqual(peer.error, "Peer timed out")

    def test_missing_ack_times_out_even_with_live_heartbeats(self):
        self.connect()
        self.drops[b"t"] = 1000
        self.peers[0].shoot(45, 65, 0)
        self.cycle(650)
        self.assertEqual(self.peers[0].error, "Sync timed out")
        self.assertLess(self.now - self.peers[0].last_rx, duel.TIMEOUT_MS)

    def test_stale_session_packet_and_wrong_player_do_not_fire(self):
        self.connect()
        a, b = self.peers
        with self.assertRaises(ValueError):
            b.shoot(135, 65, 0)
        b.receive(b"FF1T" + duel.struct.pack("<IHHBBB", 999, 0, b.game.digest(),
                                             45, 65, 0), self.now)
        a.receive(b"FF1T" + duel.struct.pack("<IHHBBB", 123, 0, a.game.digest(),
                                             45, 65, 0), self.now)
        self.assertIsNone(a.game.projectile)
        self.assertIsNone(b.game.projectile)


if __name__ == "__main__":
    unittest.main()
