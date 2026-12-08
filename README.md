# PhoneBox × Monster Hunter Wilds

A live minimap and a player-status panel for **Monster Hunter Wilds** on your phone, through
[PhoneBox](https://github.com/ersinkoc/phonebox) (the app that turns an old Android phone into a desk panel).

**Radar / map widget**
* A radar that follows you and turns with the camera (or your character), or the whole-stage map with your tracks.
* Monsters with their icons, the quest target highlighted with a gold ring, small monsters, camps, gathering points,
  slinger plants, hazards and endemic life, each switchable. Pinch / drag to zoom and pan.

**Status widget** (styled after the in-game HUD)
* Health and stamina lines drawn against the maximum the game allows, with the part blocked by a status effect.
* Sharpness blade, palico health, ATK / DEF / CRIT, meal bonus, buffs and mantles (with icons), slinger ammo,
  in-game time and weather, and the current quest objective.

```
Monster Hunter Wilds ─ REFramework Lua ─► phonebox_mhw.json ─ bridge ─► PhoneBox agent ─► phone widgets
       phonebox_mhw.lua  (10×/s)         reframework/data       mhw_bridge.py   127.0.0.1:8765 (push API)
```

The game script only **reads** game memory through REFramework's scripting API and writes a small JSON file. It
changes nothing in the game. Mods can get you in trouble in online play; **use it offline or solo**. That is your
call, not this project's. Not affiliated with Capcom, PhoneBox or REFramework.

## Requirements

* Windows PC, Monster Hunter Wilds on **Steam**.
* [REFramework](https://github.com/praydog/REFramework/releases) (the Monster Hunter Wilds build) installed in the game.
* [PhoneBox](https://github.com/ersinkoc/phonebox) installed and paired with your phone (Wi-Fi or USB).
* Python 3.9+ with `pillow` and `numpy`:  `python -m pip install -r requirements.txt`

## Install

```
git clone https://github.com/CassioVSouza/phonebox-mhwilds
cd phonebox-mhwilds
python -m pip install -r requirements.txt
python setup.py
```

`setup.py` walks you through it and asks before each step:

1. **Game script**: copies `lua/phonebox_mhw.lua` to `<game>/reframework/autorun/`.
2. **Radar data**: builds the maps, monster icons and points **on your PC** from your own game files plus a few
   community data files it downloads from GitHub (about 2 minutes, a few hundred MB read from the `.pak` files, only
   read). The result goes to `dist/`, which is never committed. See [NOTICE.md](NOTICE.md).
3. **PhoneBox**: adds a *Monster Hunter* page with the two widgets through PhoneBox's settings API (your settings are
   backed up first), and can start the bridge with Windows.

Then start the game (press `Insert` → *ScriptRunner* → *Reload scripts* if it was already running), start the
bridge `python bridge/mhw_bridge.py` (it waits for the game) and open the *Monster Hunter* page on the phone.

Run a single step again with `python setup.py --only script|assets|widgets`. A game patch can change the extracted
files: just re-run `--only assets`.

### Manual widget install

In PhoneBox → Pages, add two **Custom HTML** widgets and paste `dist/mhw_radar.html` and `dist/mhw_status.html`.

## Using it

* Tap the radar to switch radar ⇄ whole map. **+ / − / ⌖** zoom and recenter; drag to look around; pinch to zoom.
* **☰** (bottom left): layers (player tracks, camps, gathering, slinger, hazards, endemic life, small monsters),
  what the radar turns with (camera or player), and two switches to correct the camera direction if it looks
  reversed on your setup.
* In the status widget a red dashed stretch of a line is the part blocked by a status effect ("limited → N").

## Limits

* **Smoothness is limited by PhoneBox.** The game writes data 10×/s, but PhoneBox delivers pushed values to the
  phone about **once a second**. The widgets glide between samples, which hides much of it, but it cannot match an
  in-game minimap.
* **Game updates can break a read.** The script reads internal game fields. When a patch renames one, only that read
  fails: the widgets show "⚠ game data unavailable: …", the REFramework log gets one `[phonebox] …` line, and
  everything else keeps working. Please open an issue with that line.
* Map art exists for the five main areas (Windward Plains, Scarlet Forest, Oilwell Basin, Iceshard Cliffs, Ruins of Wyveria).
* Mantle names are mapped by slot order and only the first two (Ghillie, Rocksteady) are confirmed; the other slots show as "Mantle N".
* Written and tested on one setup; gestures were designed for a phone but checked in a desktop browser.

## Troubleshooting

* *Widget says "waiting for game…"*: the bridge is not running or PhoneBox is closed. Run `python bridge/mhw_bridge.py` and read its output.
* *"no player data"*: you are on the title screen or loading; load into the world.
* *Nothing is exported*: `Insert` → ScriptRunner must list `phonebox_mhw.lua` without an error; the log
  `re2_framework_log.txt` in the game folder shows `[phonebox]` errors. Set `DEBUG = true` at the top of the script to
  log the names of the game objects it reads.
* *Camera mode looks reversed*: ☰ → toggle *Camera front/back* or *Camera left/right*.
* *`setup.py` says the extraction found too few meshes*: the game version may differ from the file list; open an issue.

## Layout

```
setup.py                 one-command setup
lua/phonebox_mhw.lua     the REFramework script (game → JSON)
bridge/mhw_bridge.py     JSON → PhoneBox (finds the game, optional Windows start-up entry)
bridge/install_widget.py adds the page and widgets to PhoneBox through its settings API
widgets/                 the two widgets (the radar one is a template; setup fills in the maps/icons)
tools/assets.py          builds the map art, icons and points from your own game files
```

## Licence

MIT for the code in this repository ([LICENSE](LICENSE)). Monster Hunter Wilds and everything extracted from it is
Capcom's; see [NOTICE.md](NOTICE.md) for the third-party files `setup.py` downloads.
