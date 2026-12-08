"""Builds the map / icon / point-of-interest data of the radar widget on THIS machine, from the user's own game
install plus a few community data files downloaded from GitHub. Nothing Capcom-owned or third-party-licensed is
shipped in this repository; everything below is produced locally in build/ and never uploaded.

Steps (see setup.py, which drives them):
  fetch_tools()        ree-pak-cli, the MHWilds path list, RE-Mesh-Editor's mesh reader, wildsmap data files
  extract_meshes()     reads the five stages' map meshes out of the game's .pak files (read-only)
  render_maps()        top-down shaded-relief map of each stage, in world coordinates
  build_data_js()      icons.js, areas.js, mapimg.js, poi.js
  build_widget()       dist/mhw_radar.html = widgets/mhw_radar.template.html + the generated data
"""
import ast, base64, io, json, os, re, subprocess, sys, urllib.parse, urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
BUILD = os.path.join(ROOT, "build")
DL = os.path.join(BUILD, "downloads")
DATA = os.path.join(BUILD, "data")
EXTRACT = os.path.join(BUILD, "extract")
MAPS = os.path.join(BUILD, "maps")
JS = os.path.join(BUILD, "js")
DIST = os.path.join(ROOT, "dist")
STAGES = ["st101", "st102", "st103", "st104", "st105"]

# Everything downloaded is pinned, so a later change upstream cannot silently change what this builds.
PINS = {
    "ree-pak-cli": "https://github.com/eigeen/ree-pak-rs/releases/download/v0.7.2/ree-pak-cli.exe",   # MIT
    "mhws-list": "https://raw.githubusercontent.com/dtlnor/MonsterHunterWildsModding/8f3256e51ae5e88402f6980c4af5951605146305/files/MHWs.list",
    "remesh": "https://raw.githubusercontent.com/NSACloud/RE-Mesh-Editor/622daa75b41ec622c3444ecb44ef31a651692687/",   # GPL-3.0, fetched, not redistributed
    "wildsmap": "https://raw.githubusercontent.com/c-ola/wildsmap/3e4c9cabdc2eceaf2a05367ebae6b8a3c1913de5/",         # no licence: fetched for local use only
}
REMESH_FILES = ["modules/gen_functions.py", "modules/mesh/file_re_mesh.py", "modules/mesh/file_re_mesh_mply.py", "modules/mesh/re_mesh_parse.py"]


def log(*a):
    print("  ", *a, flush=True)


def mk(*paths):
    for p in paths:
        os.makedirs(p, exist_ok=True)


def http(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "phonebox-mhwilds-setup"})
    return urllib.request.urlopen(req, timeout=timeout).read()


def download(url, dest, force=False):
    if os.path.exists(dest) and os.path.getsize(dest) > 0 and not force:
        return dest
    mk(os.path.dirname(dest))
    open(dest, "wb").write(http(url))
    return dest


# ------------------------------------------------------------------ 1. tools and data files
def fetch_tools():
    mk(DL, DATA, JS)
    log("ree-pak-cli (MIT)")
    download(PINS["ree-pak-cli"], os.path.join(DL, "ree-pak-cli.exe"))
    log("MHWilds file list")
    download(PINS["mhws-list"], os.path.join(DL, "MHWs.list"))
    log("RE-Mesh-Editor mesh reader (GPL-3.0, downloaded to build/, not part of this repository)")
    pkg = os.path.join(BUILD, "remesh_pkg")
    for rel in REMESH_FILES:
        download(PINS["remesh"] + rel, os.path.join(pkg, rel))
    for d in (pkg, os.path.join(pkg, "modules"), os.path.join(pkg, "modules", "mesh")):
        open(os.path.join(d, "__init__.py"), "a").close()
    log("community map data (area numbers, gathering points, endemic life)")
    for f in ("map_area_points.json", "gimmickdata.json", "endemic.json"):
        download(PINS["wildsmap"] + "data/" + f, os.path.join(DATA, f))
    # file names of wildsmap's icon folders (names only), bundled so setup does not depend on GitHub's rate-limited API
    lists = json.load(open(os.path.join(ROOT, "tools", "icon_lists.json"), encoding="utf-8"))
    for folder, names in lists.items():
        open(os.path.join(DATA, folder + ".txt"), "w", encoding="utf-8").write("\n".join(names))


# ------------------------------------------------------------------ 2. extraction
def pak_files(game):
    out = sorted(os.path.join(game, f) for f in os.listdir(game) if f.lower().endswith(".pak"))
    if not out:
        raise SystemExit("No .pak files found in " + game)
    return out


def extract_meshes(game):
    lst = os.path.join(BUILD, "paks.txt")
    open(lst, "w", encoding="utf-8").write("\n".join(pak_files(game)))
    mk(EXTRACT)
    cmd = [os.path.join(DL, "ree-pak-cli.exe"), "unpack", "-p", os.path.join(DL, "MHWs.list"), "--input-list", lst,
           "-o", EXTRACT, "-f", "ui_mesh/ui060000/st10[1-5]/", "--skip-unknown", "--override"]
    log("reading map meshes from the game's .pak files (this takes a few minutes; the game files are only read)")
    r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0:
        raise SystemExit("ree-pak-cli failed:\n" + r.stderr[-1500:])
    idx = index_meshes()
    if len(idx) < 50:
        raise SystemExit(f"Only {len(idx)} map meshes were extracted; the game files or the path list do not match this game version.")
    log(f"{len(idx)} map meshes")


def index_meshes():
    """For files present in several pak patches keep the newest patch."""
    best = {}
    order = lambda d: int(m.group(1)) if (m := re.search(r"patch_(\d+)", d)) else 0
    for top in os.listdir(EXTRACT):
        for root, _, fs in os.walk(os.path.join(EXTRACT, top)):
            for f in fs:
                if ".mesh." in f and (f not in best or order(top) > order(best[f][0])):
                    best[f] = (top, os.path.join(root, f))
    out = {k: v[1] for k, v in best.items()}
    json.dump(out, open(os.path.join(BUILD, "mesh_index.json"), "w"))
    return out


# ------------------------------------------------------------------ 3. maps
def _load_mesh_parts(path):
    sys.path.insert(0, BUILD)
    import contextlib
    import numpy as np
    from remesh_pkg.modules.mesh.file_re_mesh import readREMesh
    from remesh_pkg.modules.mesh.re_mesh_parse import ParsedREMesh
    with contextlib.redirect_stdout(io.StringIO()):
        m = readREMesh(path)
        p = ParsedREMesh()
        p.ParseREMesh(m, {"importAllLOD": False, "importShadowMesh": False, "importOcclusionMesh": False, "importBlendShapes": False})
    parts = []
    for vg in p.mainMeshLODList[0].visconGroupList:
        for sm in vg.subMeshList:
            if sm.isReusedMesh or len(sm.vertexPosList) == 0:
                continue
            f = np.array(sm.faceList, dtype=np.int32)
            if f.size:
                parts.append((np.array(sm.vertexPosList, dtype=np.float32), f))
    return parts


def render_stage(stage, S=1.0):
    import numpy as np
    from PIL import Image, ImageFilter
    idx = json.load(open(os.path.join(BUILD, "mesh_index.json")))
    items = []
    for name, path in sorted(idx.items()):
        if f"mesh_{stage}_" in name:
            try:
                items += _load_mesh_parts(path)
            except Exception as e:
                log("skipped", name, repr(e)[:80])
    if not items:
        raise SystemExit("No meshes for " + stage)
    allv = np.concatenate([i[0] for i in items])
    x0, x1 = allv[:, 0].min() - 8, allv[:, 0].max() + 8
    z0, z1 = allv[:, 2].min() - 8, allv[:, 2].max() + 8
    ymin, ymax = float(allv[:, 1].min()), float(allv[:, 1].max())
    W, H = int((x1 - x0) * S) + 1, int((z1 - z0) * S) + 1
    hm = np.full((H, W), -1e9, dtype=np.float32)
    for v, f in items:
        px, py, y = (v[:, 0] - x0) * S, (z1 - v[:, 2]) * S, v[:, 1]
        for a, b, c in f:
            ax, ay, bx, by, cx, cy = px[a], py[a], px[b], py[b], px[c], py[c]
            minx, maxx = int(max(min(ax, bx, cx), 0)), int(min(max(ax, bx, cx) + 1, W - 1))
            miny, maxy = int(max(min(ay, by, cy), 0)), int(min(max(ay, by, cy) + 1, H - 1))
            if maxx < minx or maxy < miny:
                continue
            den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(den) < 1e-9:
                continue
            gx, gy = np.meshgrid(np.arange(minx, maxx + 1) + 0.5, np.arange(miny, maxy + 1) + 0.5)
            w0 = ((by - cy) * (gx - cx) + (cx - bx) * (gy - cy)) / den
            w1 = ((cy - ay) * (gx - cx) + (ax - cx) * (gy - cy)) / den
            w2 = 1 - w0 - w1
            m = (w0 >= -0.02) & (w1 >= -0.02) & (w2 >= -0.02)
            if not m.any():
                continue
            h = w0 * y[a] + w1 * y[b] + w2 * y[c]
            sub = hm[miny:maxy + 1, minx:maxx + 1]
            upd = m & (h > sub)
            sub[upd] = h[upd]
    cover = hm > -1e8
    cm = Image.fromarray((cover * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))
    cover = np.asarray(cm) > 127
    hf = np.where(cover, np.where(hm > -1e8, hm, ymin), ymin).astype(np.float32)

    def blur(a):
        k = np.array([1, 4, 6, 4, 1], dtype=np.float32) / 16
        h_, w_ = a.shape
        p = np.pad(a, ((0, 0), (2, 2)), mode="edge")
        a = sum(k[i] * p[:, i:i + w_] for i in range(5))
        p = np.pad(a, ((2, 2), (0, 0)), mode="edge")
        return sum(k[i] * p[i:i + h_, :] for i in range(5))

    hs = blur(hf)
    gy, gx = np.gradient(hs / (1.0 / S))
    nx, ny, nz = -gx, np.ones_like(gx), gy
    ln = np.sqrt(nx ** 2 + ny ** 2 + nz ** 2)
    nx, ny, nz = nx / ln, ny / ln, nz / ln
    L = np.array([-0.45, 0.75, -0.5]); L /= np.linalg.norm(L)
    shade = 0.35 + 0.65 * np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1)
    t = np.clip((hs - ymin) / max(ymax - ymin, 1), 0, 1)[..., None]
    rgb = (np.array([46, 78, 70]) * (1 - t) + np.array([214, 196, 150]) * t) * shade[..., None]
    alpha = (cover * 255).astype(np.uint8)
    edge = cover & ~np.asarray(Image.fromarray(alpha).filter(ImageFilter.MinFilter(3))).astype(bool)
    rgb[edge] *= 0.45
    out = np.dstack([np.clip(rgb, 0, 255).astype(np.uint8), alpha])
    mk(MAPS)
    Image.fromarray(out, "RGBA").save(os.path.join(MAPS, f"map_{stage}.png"))
    json.dump({"x0": float(x0), "x1": float(x1), "z0": float(z0), "z1": float(z1)}, open(os.path.join(MAPS, f"map_{stage}.json"), "w"))


def render_maps():
    for st in STAGES:
        log("rendering", st)
        render_stage(st)


# ------------------------------------------------------------------ 4. generated JS
def _webp(path_or_img, size, quality):
    from PIL import Image
    im = path_or_img if hasattr(path_or_img, "thumbnail") else Image.open(path_or_img)
    im = im.convert("RGBA")
    if size:
        im.thumbnail((size, size))
    b = io.BytesIO()
    im.save(b, "WEBP", quality=quality, method=6)
    return "data:image/webp;base64," + base64.b64encode(b.getvalue()).decode()


def _icon_cache(kind, name):
    """kind: enemy_icons | gimmick_icons -> local path of the icon, downloaded on demand."""
    p = os.path.join(DL, "icons", kind, name.replace(" ", "_"))
    if not os.path.exists(p):
        try:
            download(PINS["wildsmap"] + "public/assets/" + kind + "/" + urllib.parse.quote(name), p)
        except Exception:
            return None
    return p


def build_icons_js():
    names = open(os.path.join(DATA, "enemy_icons.txt"), encoding="utf-8").read().split("\n")
    out = {}
    for n in names:
        m = re.fullmatch(r"MHWilds-(EM[0-9_]+) Icon\.png", n)
        if m:
            p = _icon_cache("enemy_icons", n)
            if p:
                out[m.group(1)] = _webp(p, 48, 80)
    open(os.path.join(JS, "icons.js"), "w", encoding="utf-8").write("const ICONS=" + json.dumps(out, separators=(",", ":")) + ";")
    log(len(out), "monster icons")


def build_areas_js():
    d = json.load(open(os.path.join(DATA, "map_area_points.json"), encoding="utf-8"))
    areas = {st: {k.split("_")[1].lstrip("0") or "0": [round(p[0]), round(p[2])] for k, p in v.items()} for st, v in d.items()}
    open(os.path.join(JS, "areas.js"), "w").write("const AREAS=" + json.dumps(areas, separators=(",", ":")) + ";")


def build_mapimg_js():
    out = {}
    for n in range(1, 6):
        j = json.load(open(os.path.join(MAPS, f"map_st10{n}.json")))
        out[f"ST10{n}"] = {"b": [round(j["x0"], 1), round(j["x1"], 1), round(j["z0"], 1), round(j["z1"], 1)],
                           "u": _webp(os.path.join(MAPS, f"map_st10{n}.png"), 0, 70)}
    open(os.path.join(JS, "mapimg.js"), "w").write("const MAPIMG=" + json.dumps(out, separators=(",", ":")) + ";")


def build_poi_js():
    import numpy as np
    from PIL import Image
    g = json.load(open(os.path.join(DATA, "gimmickdata.json"), encoding="utf-8"))
    e = json.load(open(os.path.join(DATA, "endemic.json"), encoding="utf-8"))
    gicons = set(open(os.path.join(DATA, "gimmick_icons.txt"), encoding="utf-8").read().split("\n"))
    eicons = set(open(os.path.join(DATA, "enemy_icons.txt"), encoding="utf-8").read().split("\n"))
    masks = {}
    for n in range(1, 6):
        j = json.load(open(os.path.join(MAPS, f"map_st10{n}.json")))
        masks[f"ST10{n}"] = (j, np.asarray(Image.open(os.path.join(MAPS, f"map_st10{n}.png")))[:, :, 3] > 0)

    def stage_of(x, z, tol=14):
        best, bd = None, 1e9
        for st, (j, a) in masks.items():
            if not (j["x0"] - tol <= x <= j["x1"] + tol and j["z0"] - tol <= z <= j["z1"] + tol):
                continue
            H, W = a.shape
            sx, sz = W / (j["x1"] - j["x0"]), H / (j["z1"] - j["z0"])
            px, py = int((x - j["x0"]) * sx), int((j["z1"] - z) * sz)
            r = int(tol * sx)
            y0, y1, x0, x1 = max(py - r, 0), min(py + r + 1, H), max(px - r, 0), min(px + r + 1, W)
            if y0 >= y1 or x0 >= x1 or not a[y0:y1, x0:x1].any():
                continue
            ys, xs = np.nonzero(a[y0:y1, x0:x1])
            d = np.min(np.hypot(xs + x0 - px, ys + y0 - py)) / sx
            if d < bd:
                best, bd = st, d
        return best

    def pts_of(v):
        p = v.get("points")
        p = ast.literal_eval(p) if isinstance(p, str) else p
        return [q for q in (p or []) if q is not None]

    def gimmick_icon(k, v):
        if v.get("map_icon") not in (None, "INVALID"):
            n = f"MHWilds-{k} Map Icon.png"
            if n in gicons:
                return n
        n = f"MHWilds-{v.get('icon')} Icon {v.get('color')}.png"
        return n if n in gicons else None

    layers = ("camp", "gather", "slinger", "hazard", "life")
    poi = {st: {l: [] for l in layers} for st in masks}
    names, icons = {}, {}
    for k, v in g.items():
        name, ft = v.get("name") or "", v.get("map_filtering_type")
        if any(w in name.lower() for w in ("base camp", "makeshift camp", "tent")) and ft in ("NON_FILTERING_TARGET", "INVISIBLE"):
            layer = "camp"
        elif ft == "COLLECT":
            layer = "gather"
        elif ft == "SLINGER":
            layer = "slinger"
        elif ft == "ENVIRONMENT_TRAP":
            layer = "hazard"
        else:
            continue
        pts = pts_of(v)
        if not pts:
            continue
        if k not in icons:
            n = gimmick_icon(k, v)
            p = _icon_cache("gimmick_icons", n) if n else None
            icons[k] = _webp(p, 28, 70) if p else None
        names[k] = name
        for p in pts:
            st = stage_of(p[0], p[2])
            if st:
                poi[st][layer].append([round(p[0]), round(p[2]), k])
    for k, v in e.items():
        ic = f"MHWilds-{k} Map Icon.png"
        if ic not in eicons:
            ic = f"MHWilds-{k} Icon.png"
        for s in v:
            if not s.startswith("st"):
                continue
            d = v[s]
            d = ast.literal_eval(d) if isinstance(d, str) else d
            for p in d.get("points", []):
                if p is None:
                    continue
                st = stage_of(p[0], p[2])
                if st:
                    if k not in icons:
                        pth = _icon_cache("enemy_icons", ic) if ic in eicons else None
                        icons[k] = _webp(pth, 28, 70) if pth else None
                    names[k] = v.get("name", k)
                    poi[st]["life"].append([round(p[0]), round(p[2]), k])
    for st in poi:
        for l in layers:
            seen, out = set(), []
            for p in poi[st][l]:
                if tuple(p) not in seen:
                    seen.add(tuple(p)); out.append(p)
            poi[st][l] = out
        log(st, {l: len(poi[st][l]) for l in layers})
    used = {p[2] for st in poi for l in layers for p in poi[st][l]}
    icons = {k: v for k, v in icons.items() if k in used and v}
    names = {k: v for k, v in names.items() if k in used}
    js = ("const POI=" + json.dumps(poi, separators=(",", ":")) + ";const POINAME=" + json.dumps(names, separators=(",", ":"), ensure_ascii=False)
          + ";const POIICON=" + json.dumps(icons, separators=(",", ":")) + ";")
    open(os.path.join(JS, "poi.js"), "w", encoding="utf-8").write(js)


def build_data_js():
    mk(JS)
    build_icons_js()
    build_areas_js()
    build_mapimg_js()
    build_poi_js()


# ------------------------------------------------------------------ 5. widget
def build_widget():
    mk(DIST)
    t = open(os.path.join(ROOT, "widgets", "mhw_radar.template.html"), encoding="utf-8").read()
    for key, f in (("ICONS", "icons"), ("AREAS", "areas"), ("MAPIMG", "mapimg"), ("POI", "poi")):
        t = t.replace("/*%s*/" % key, open(os.path.join(JS, f + ".js"), encoding="utf-8").read())
    open(os.path.join(DIST, "mhw_radar.html"), "w", encoding="utf-8").write(t)
    open(os.path.join(DIST, "mhw_status.html"), "w", encoding="utf-8").write(open(os.path.join(ROOT, "widgets", "mhw_status.html"), encoding="utf-8").read())
    log("dist/mhw_radar.html", len(t) // 1024, "KB")
