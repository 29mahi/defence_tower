# Tower Defense — DS 1116 OOP Lab Project

An animated tower defense game with three categories of enemies:

| Tier | Enemy | Costume | Strength |
|---|---|---|---|
| I | **Skeleton** | Bony skeleton with a bone club | Weak (70 HP), sprints now and then |
| II | **Demon** | Red demon with horns, bat wings, armour and a trident | 220 HP, 25% armour, heals itself |
| III | **Dread Lord** | Floating hooded skull-lord with a crown, spiked armour, cape and scythe | 800 HP, 35% armour, heals, resists ice, stuns towers |

The maps have trees (which block building), raised roads, 3D tower pedestals, shadows and a retro pixel-art portal.

## Game features

- **Targeting modes:** each tower can target the First, Last, Strongest or Closest enemy (key `T`).
- **Spells with cooldowns:** Meteor Strike ($60, aim and click, big area damage) and Freeze ($40, slows every enemy).
- **Critical hits:** Arrow towers have a 15% chance to deal double damage.
- **Necromancy:** Dread Lords raise a Skeleton from the ground every 9 seconds.
- **Economy:** a bonus after each wave, plus 5% interest on the coins you saved (max 25).
- **Tower stats:** every tower tracks its own kills and total damage (shown when you click it).
- **Save and Continue:** save between waves (`F5`), then continue later from the launcher.
- **Achievements:** 10 achievements, unlocked during play with a pop-up and saved for each player.
- **Lifetime stats:** games, wins, win rate, best score, kills per tier, spells cast and towers built, for each player. A **Tkinter launcher** handles the player name, map, difficulty and leaderboard, and a **pygame** window runs the game.

## How to run

```bash
pip install pygame-ce      # or: pip install pygame  (Python 3.13 and older)
python main.py
```

Tkinter comes with Python on Windows and macOS. On Linux, install it with `sudo apt install python3-tk`.
To test only the game window: `python game_view.py`

## Controls

| Key / Mouse | Action |
|---|---|
| `1` `2` `3` or click a tower button | Choose Arrow / Cannon / Ice tower |
| Left-click on grass | Build the chosen tower |
| Left-click on a tower | Select it (shows range + stats) |
| `U` / `S` | Upgrade / Sell the selected tower |
| `T` | Change the selected tower's target (First / Last / Strongest / Closest) |
| `Q` then click | Cast Meteor Strike |
| `W` | Cast Freeze |
| `F5` | Save the game (only between waves) |
| `Space` | Start the next wave early |
| `F` / `P` | 2x speed / Pause |
| Right-click or `Esc` | Cancel selection (`Esc` again quits to launcher) |

## File structure (MVC-lite)

| File | Role |
|---|---|
| `main.py` | Starts the program |
| `launcher.py` | Tkinter window: name, map, difficulty, leaderboard (GUI) |
| `game_view.py` | pygame window: drawing, animation, mouse/keyboard (GUI) |
| `models.py` | All game logic and classes, with no GUI code (Model) |
| `exceptions.py` | Custom exception classes |
| `data/maps.json` | Map layouts (path, coins, lives, theme, number of trees) |
| `data/waves.json` | Enemy waves |
| `saves/leaderboard.csv` | Scores, created automatically |
| `saves/settings.json` | Last player name / map / difficulty, created automatically |
| `saves/save_game.json` | Saved game for "Continue", created when you press Save |
| `saves/profiles.json` | Each player's lifetime stats and achievements |

## OOP mapping

| OOP concept | Where it is used |
|---|---|
| Class & Object | `ArrowTower(3, 4)`, `Skeleton(path)`, `Wallet(200)`, `GameState(...)` |
| Encapsulation | `Wallet.__coins` (only changed through `add()` / `spend()`), `Enemy.__hp` (read via the `hp` property, changed via `take_damage()` / `heal()`) |
| Inheritance | `Skeleton`, `Demon` → `Enemy` → `GameObject`; `ArrowTower`, `CannonTower`, `IceTower` → `Tower`; `Arrow`, `CannonBall`, `IceShard` → `Projectile`; `MeteorSpell`, `FreezeSpell` → `Spell`; `FirstTarget`, `LastTarget`, ... → `TargetingStrategy`; `KillAchievement`, `VictoryAchievement`, ... → `Achievement` |
| Method overriding | `Demon.take_damage()` (armour), `DreadLord.apply_slow()` (resists ice), `Skeleton.speed` (sprint), `DreadLord.ability()` |
| Abstraction | `GameObject.update()`, `Enemy.ability()`, `Tower.shoot()`, `Projectile.on_hit()`, `TargetingStrategy.choose()`, `Spell.apply()`, `Achievement.is_met()` are `@abstractmethod` |
| Multiple inheritance | `DreadLord(Demon, Shooter)`: gets armour and healing from `Demon` **and** tower-stunning magic from `Shooter` |
| Polymorphism | `GameState.update()` calls `obj.update()` on towers, enemies, bullets and meteors in one loop; `tower.targeting.choose()` picks a different enemy for each mode; `FreezeSpell` calls `apply_slow()` on every enemy and the Dread Lord's overridden version resists; each `Achievement.is_met()` checks a different rule |
| Dunder methods | `Tower.__str__` (tooltip text), `Tower.__lt__` (sort by DPS), `ScoreEntry.__lt__` / `__eq__` / `__str__` (leaderboard sorting), `Achievement.__str__`, `PlayerProfile.__str__` |
| Encapsulation (extra) | `Spell._timer` is only changed through `cast()` / `update()`; the outside reads `ready`, `remaining` and `cooldown_ratio` properties |

## Exception handling

| Situation | How it's handled |
|---|---|
| Not enough coins | `InsufficientCoinsError`, shown as a red pop-up message in the game |
| Building on the road, on a tree, off the map, or on another tower | `InvalidPlacementError`, red pop-up |
| Upgrading past level 3 | `MaxLevelReachedError`, red pop-up |
| Casting a spell that is recharging | `SpellOnCooldownError`, red pop-up |
| Saving while a wave is running | `SaveNotAllowedError`, red pop-up |
| Save file broken, edited badly, or pointing at a missing map | `CorruptedSaveError`; the launcher asks whether to delete the broken save |
| Crash while writing a save | The save is written to a `.tmp` file first and then swapped in, so the old save is never half-overwritten |
| `maps.json` / `waves.json` missing or broken | `LevelFileError` (try / except / else / finally in `DataManager._load_json`), `messagebox.showerror` in the launcher |
| Empty, too long, or invalid player name | `InvalidPlayerNameError`, `messagebox.showerror` |
| No leaderboard yet / damaged rows | `FileNotFoundError` returns an empty list; bad rows are skipped |
| pygame not installed | `ImportError`, error dialog explaining `pip install pygame` |

## Ideas for extra marks

- Add sound effects with `pygame.mixer.Sound("shoot.wav")` in `_process_events()`
- A 4th tower (for example, a Laser tower that inherits from `Tower`)
- A new map: just add it to `data/maps.json`, no code changes needed
- A new achievement: make a new `Achievement` subclass and add it to the `ACHIEVEMENTS` list
