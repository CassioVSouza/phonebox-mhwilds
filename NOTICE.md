# Third-party material

This repository contains only original code. `setup.py` downloads the following **onto the user's own PC**, uses
it to build the radar widget locally, and never uploads or redistributes it. They are pinned to fixed versions in
`tools/assets.py`.

| What | From | Licence | Used for |
|---|---|---|---|
| `ree-pak-cli.exe` | [eigeen/ree-pak-rs](https://github.com/eigeen/ree-pak-rs) v0.7.2 | MIT | reading the game's `.pak` archives |
| `MHWs.list` (file path list) | [dtlnor/MonsterHunterWildsModding](https://github.com/dtlnor/MonsterHunterWildsModding) | not stated | naming files inside the `.pak` archives |
| mesh reader (4 Python files) | [NSACloud/RE-Mesh-Editor](https://github.com/NSACloud/RE-Mesh-Editor) | GPL-3.0 | reading the map meshes. Downloaded into `build/`, not part of this repository |
| area numbers, gathering and endemic-life positions, monster and item icons | [c-ola/wildsmap](https://github.com/c-ola/wildsmap) | **no licence stated** | the radar's points and icons. Downloaded for local use only |

The map art is **rendered from your own Monster Hunter Wilds files**. Monster Hunter Wilds and its art, icons and
data are the property of Capcom. `build/` and `dist/` hold material derived from them and from the files above, so
they are git-ignored: **do not commit or share the generated `dist/mhw_radar.html`.**

The icons in the status widget are drawn by this project as simple vector shapes.

PhoneBox is by [ersinkoc](https://github.com/ersinkoc/phonebox) (MIT). REFramework is by
[praydog](https://github.com/praydog/REFramework). This project is not affiliated with or endorsed by either, or by Capcom.
