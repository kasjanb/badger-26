# Fork Fight

Fork Fight is a turn-based mascot artillery duel for two players, locally or over Bluetooth.

## Usage

Open **Fork Fight** from the badge menu. Choose **Pass & Play** for one badge,
or **Bluetooth** on two badges. Each player commands three original pixel
fork-cats: A, B and C. P1/A, P2/A, P1/B, P2/B, P1/C, P2/C take turns;
defeated characters are skipped. Eliminate the opposing team to win.

| Control | Action |
| --- | --- |
| Left / Right | Increase / decrease firing angle (5-degree steps) |
| Up / Down | Increase / decrease shot power |
| Back | Switch weapon while aiming |
| Select | Fire; confirm a lobby selection |
| Menu | Open/cancel leave-match confirmation |
| Home | Return to the badge launcher |

Angles are measured from the right: 45 fires up/right, 135 up/left.
The highlighted cat is the current shooter; its HP appears at the top.
All cats start with 100 HP. Wind (`W`, positive blows right) changes each turn.
Positions are fixed, like tiny artillery tanks; aim around terrain and teammates.
Crater damage makes cats fall, with extra damage for long falls.
Falling through the bottom of the battlefield defeats a cat.

**COMMIT** explodes on impact. **SQUASH** bounces on terrain and explodes after
a two-second fuse (or immediately on a character). Both can damage either team.
Shots leaving the battlefield are lost. Mountains are destructible heightfields,
not tunnels. After firing locally, pass the badge to the other player.

## Bluetooth

Requires two Universe 2026 badges with firmware providing `badgeware.link`.
Choose Bluetooth on both, bring the badges close together, then press Select
on **both** to accept. The central badge is P1 (mint), the other P2 (pink).
Only the current player's badge can fire. No Wi-Fi, account, secrets or
additional hardware is required.

The peers exchange a seed, numbered shot parameters and state checksums.
Integer physics advances in 20 ms steps on both badges. Start/shot packets
are acknowledged and retried; duplicate shots are not applied twice.
A mismatch, lost connection or 12-second peer/acknowledgement timeout returns
to the title with an explicit error. There is no resume: pair again for a new match.
Menu/Select leaves; the other badge returns to the title on disconnect.

> **Untested on real hardware:** two-badge Bluetooth play has only been tested
> with host-side protocol tests and the simulator lobby UI. It has never been
> run between two physical badges.

## Validation

The simulator supports local play and the Bluetooth lobby UI, not the radio.
Host tests cover deterministic matches, turn order, deaths, weapons and packet
loss/retry handling. Run from the repository root:

```sh
python3 -m unittest discover -s tests -p 'test_fork_fight.py'
python3 .github/skills/hyb26-skill/scripts/validate_app.py badge/apps/fork_fight
```

Pass & Play has been checked in the Badge Simulator: the title screen, turn
order, both weapons, the win screen, upside-down rotation and the
leave-match dialog.

### Known-untested two-badge checklist

- Both badges discover and pair, in each central/peripheral role.
- A match starts only after both players press Select.
- Terrain, HP and positions stay identical through a complete match.
- Both weapons, wind, falls and deaths resolve identically on both badges.
- The waiting badge cannot aim or fire.
- Both orientations work.
- Leaving with Menu/Select, then pairing again, works.
- Walking out of range during a shot returns both badges to the title with an error.
- HOME and reopening the app work.

## Artwork

The fork-cats and 48x48 icon are original pixel art created for this app,
inspired by GitHub's mascot theme. No third-party game artwork, sounds or text
is included.
