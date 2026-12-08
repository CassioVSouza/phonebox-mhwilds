"""One-command setup for PhoneBox x Monster Hunter Wilds (Windows, Steam).

  python setup.py                 do everything, asking before each step that touches something
  python setup.py --yes           do not ask
  python setup.py --game "D:\\...\\MonsterHunterWilds"     use this game folder
  python setup.py --only script   just copy the game script
  python setup.py --only assets   just (re)build the radar widget's maps and icons
  python setup.py --only widgets  just add the widgets to PhoneBox

What it does:
  1. finds your Monster Hunter Wilds folder (Steam libraries)
  2. copies lua/phonebox_mhw.lua into <game>/reframework/autorun/   (REFramework must already be installed)
  3. builds the radar widget's map art, monster icons and point data ON THIS PC from your own game files and a few
     community data files downloaded from GitHub (kept in build/ and dist/, never uploaded)
  4. optionally adds the widgets to PhoneBox and sets the bridge to start with Windows
"""
import importlib, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
sys.path.insert(0, os.path.join(HERE, "bridge"))


def ask(q, yes):
    if yes:
        print(q, "-> yes")
        return True
    return input(q + " [y/N] ").strip().lower() in ("y", "yes")


def need_modules():
    missing = []
    for m, pip in (("PIL", "pillow"), ("numpy", "numpy")):
        try:
            importlib.import_module(m)
        except ImportError:
            missing.append(pip)
    if missing:
        sys.exit("Missing Python packages: %s\nInstall them with:  python -m pip install %s" % (", ".join(missing), " ".join(missing)))


def main():
    a = sys.argv[1:]
    yes = "--yes" in a
    only = a[a.index("--only") + 1] if "--only" in a else None
    if sys.platform != "win32":
        sys.exit("This setup is for Windows (Steam). The game script and bridge are the same elsewhere, but the map extraction tool is Windows-only.")

    import mhw_bridge
    game = a[a.index("--game") + 1] if "--game" in a else mhw_bridge.find_game()
    if not game or not os.path.isdir(game):
        sys.exit("Could not find Monster Hunter Wilds. Run again with --game \"<folder with MonsterHunterWilds.exe>\".")
    print("Game folder:", game)

    if only in (None, "script"):
        autorun = os.path.join(game, "reframework", "autorun")
        if not os.path.isdir(os.path.join(game, "reframework")):
            print("\nREFramework does not look installed (no reframework folder).")
            print("Install the Monster Hunter Wilds build from https://github.com/praydog/REFramework/releases, start the game once, then run setup again.")
            if only == "script":
                sys.exit(1)
        else:
            print("\n[1/3] Game script")
            if ask("Copy lua/phonebox_mhw.lua into " + autorun + "?", yes):
                os.makedirs(autorun, exist_ok=True)
                with open(os.path.join(HERE, "lua", "phonebox_mhw.lua"), "rb") as s, open(os.path.join(autorun, "phonebox_mhw.lua"), "wb") as d:
                    d.write(s.read())
                print("   copied. In the game press Insert -> ScriptRunner -> Reload scripts (or restart the game).")

    if only in (None, "assets"):
        need_modules()
        import assets
        print("\n[2/3] Radar widget data (maps, icons, points)")
        print("   Downloads (pinned versions) from GitHub: ree-pak-cli, a path list, RE-Mesh-Editor's mesh reader, and wildsmap's data files and icons.")
        print("   Reads your game's .pak files (read-only) and writes only inside:", assets.BUILD, "and", assets.DIST)
        if ask("Build now?", yes):
            assets.fetch_tools()
            assets.extract_meshes(game)
            assets.render_maps()
            assets.build_data_js()
            assets.build_widget()
            print("   done: dist/mhw_radar.html and dist/mhw_status.html")

    if only in (None, "widgets"):
        if not os.path.exists(os.path.join(HERE, "dist", "mhw_radar.html")):
            print("\nNo dist/mhw_radar.html yet; run the assets step first.")
        else:
            print("\n[3/3] PhoneBox")
            print("   Adds a 'Monster Hunter' page with the two widgets through PhoneBox's settings API (a backup of your settings is saved first).")
            if ask("Add the widgets now? (PhoneBox must be running; close its settings page in the browser first)", yes):
                subprocess.run([sys.executable, os.path.join(HERE, "bridge", "install_widget.py"), "--yes"], check=False)
            if ask("Start the bridge automatically at every Windows login?", yes):
                subprocess.run([sys.executable, os.path.join(HERE, "bridge", "mhw_bridge.py"), "--install-startup"], check=False)

    print("\nStart the bridge now with:  python bridge/mhw_bridge.py   (it waits for the game)")


if __name__ == "__main__":
    main()
