"""Adds a "Monster Hunter" page with the radar and status widgets to PhoneBox, through the agent's settings API.

  python install_widget.py --dry-run     show what would change, change nothing
  python install_widget.py               ask for confirmation, then install
  python install_widget.py --remove      remove the page again
  python install_widget.py --yes         do not ask

What it does (and nothing else):
  * reads your settings from http://127.0.0.1:8765/api/settings and saves a backup copy next to this script
  * adds ONE page, id "mhwilds", with two Custom HTML widgets (radar left, status right); an existing page with
    that id is replaced, every other page and setting is sent back unchanged
  * PhoneBox keeps the keys/tokens it never sent us (a save without a key keeps the stored one)
Restart is not needed; reload the settings page and the panel shows the new page.
Warning: this edits your live PhoneBox settings. Close PhoneBox's settings page in the browser first, so it does
not overwrite the change, and keep the backup.
"""
import json, os, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
WIDGETS = os.path.join(HERE, "..", "dist")   # built by setup.py
API = "http://127.0.0.1:8765/api/settings"
PAGE_ID = "mhwilds"


def get():
    return json.load(urllib.request.urlopen(API, timeout=10))


def put(cfg):
    req = urllib.request.Request(API, json.dumps(cfg).encode("utf-8"), {"Content-Type": "application/json"}, method="PUT")
    return urllib.request.urlopen(req, timeout=30).read()


def read(name):
    if not os.path.exists(os.path.join(WIDGETS, name)):
        sys.exit("dist/%s not found. Run:  python setup.py --only assets" % name)
    return open(os.path.join(WIDGETS, name), encoding="utf-8").read()


def page():
    return {
        "id": PAGE_ID, "title": "Monster Hunter",
        "widgets": [
            {"id": "mhw-radar", "type": "html", "x": 0, "y": 0, "w": 7, "h": 6,
             "options": {"html": read("mhw_radar.html"), "url": "", "transparent": False}},
            {"id": "mhw-status", "type": "html", "x": 7, "y": 0, "w": 5, "h": 6,
             "options": {"html": read("mhw_status.html"), "url": "", "transparent": False}},
        ],
    }


def main():
    a = sys.argv[1:]
    cfg = get()
    pages = cfg.get("pages", [])
    have = [i for i, p in enumerate(pages) if p.get("id") == PAGE_ID]
    if "--remove" in a:
        if not have:
            print("No Monster Hunter page to remove."); return
        plan = "remove the page"
        new = [p for p in pages if p.get("id") != PAGE_ID]
    else:
        plan = ("replace" if have else "add") + " the page \"Monster Hunter\" (radar + status widgets)"
        new = [p for p in pages if p.get("id") != PAGE_ID] + [page()]
    print(f"PhoneBox has {len(pages)} pages. This will {plan}; all other settings stay as they are.")
    if "--dry-run" in a:
        print("Dry run: nothing changed."); return
    if "--yes" not in a:
        if input("Back up your settings and apply? Type yes: ").strip().lower() != "yes":
            print("Cancelled."); return
    bak = os.path.join(HERE, "phonebox-settings-backup-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
    json.dump(cfg, open(bak, "w", encoding="utf-8"), indent=1)
    print("Backup written:", bak)
    cfg["pages"] = new
    put(cfg)
    print("Done. Reload the PhoneBox settings page; the panel will show the new page.")


if __name__ == "__main__":
    main()
