#!/usr/bin/env python3
"""splice.py: read the Lightroom links in albums/, fetch the pictures, write photos.js.

Standard library only. GitHub runs it on every commit and once a night (see
.github/workflows/pages.yml). By hand:  python3 splice.py

For each picture it keeps two sizes Lightroom has already made: 640 px for the
film and 2048 px for when a frame is opened. Pictures already here are not
fetched again. If Adobe is unreachable, the last good copy of an album stays up.
"""
import glob, json, os, re, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

LR = os.environ.get("LIGHTROOM", "https://lightroom.adobe.com")
LINK = re.compile(r"(?:https?://)?((?:adobe\.ly|lightroom\.adobe\.com/shares)/\w+)", re.I)
SIZES = {"s": "640", "l": "2048"}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; splice.py)"})
    for attempt in (1, 2, 3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except OSError:
            if attempt == 3:
                raise


def final(url):
    """Follow an adobe.ly short link to the share page it stands for."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; splice.py)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.geturl()


def share(url):
    """A share page carries its album's ids in window.SharesConfig."""
    page = get(url).decode("utf-8", "replace")
    out = []
    for key in ("spaceAttributes", "albumAttributes"):
        m = re.search(r"[\"']?%s[\"']?\s*:\s*(?=\{)" % key, page)
        if not m:
            raise ValueError("no public album at this link (is it set to 'Anyone can view'?)")
        out.append(json.JSONDecoder().raw_decode(page, m.end())[0])
    space, album = out
    return space["id"], album["id"], (album.get("payload") or {}).get("name") or "Untitled"


def assets(space, album):
    base = f"{LR}/v2c/spaces/{space}/"
    url = base + f"albums/{album}/assets?embed=asset&order_after=-&limit=500&exclude=incomplete&subtype=image&hide_stacked_assets=true"
    while url:
        text = get(url).decode("utf-8")
        doc = json.loads(text[text.index("{", text.find("}") + 1 if text.startswith("while") else 0):])  # skip Adobe's "while (1) {}" guard
        for r in doc.get("resources", []):
            a = r.get("asset") or {}
            if a.get("subtype") == "image":
                yield a
        nxt = (doc.get("links") or {}).get("next")
        url = urllib.parse.urljoin(doc.get("base") or base, nxt["href"]) if nxt else None
        if url and not url.startswith(LR + "/"):  # the API sometimes names its other host
            url = base + url[url.index("albums/"):]


def size(path):
    """Width and height from a JPEG's frame header."""
    with open(path, "rb") as f:
        b = f.read()
    i = 2
    while i + 9 < len(b):
        if b[i] != 0xFF:
            i += 1
        elif 0xC0 <= b[i + 1] <= 0xCF and b[i + 1] not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(b[i + 7:i + 9], "big"), int.from_bytes(b[i + 5:i + 7], "big")
        elif b[i + 1] == 0xFF or 0xD0 <= b[i + 1] <= 0xD8:
            i += 1 if b[i + 1] == 0xFF else 2
        else:
            i += 2 + int.from_bytes(b[i + 2:i + 4], "big")
    raise ValueError("not a JPEG: " + path)


def picture(space, a):
    p = a.get("payload") or {}
    when = (p.get("develop") or {}).get("userUpdated") or p.get("userUpdated") or a.get("updated") or ""
    name = re.sub(r"\W", "", a["id"]) + "-" + (re.sub(r"\D", "", when)[:14] or "0")
    paths = {}
    for k, px in SIZES.items():
        paths[k] = f"photos/{name}-{k}.jpg"
        if not os.path.exists(paths[k]):
            link = ((a.get("links") or {}).get("/rels/rendition_type/" + px) or {}).get("href") or f"assets/{a['id']}/renditions/{px}"
            data = get(f"{LR}/v2c/spaces/{space}/{link}")
            if data[:2] != b"\xff\xd8":
                raise ValueError("Adobe did not send a picture for " + a["id"])
            with open(paths[k] + ".part", "wb") as f:
                f.write(data)
            os.replace(paths[k] + ".part", paths[k])
    return [paths["s"], paths["l"], *size(paths["s"])]


def main():
    os.makedirs("photos", exist_ok=True)
    reels, trouble = [], 0
    for path in sorted(glob.glob("albums/*.txt"), reverse=True):
        file = os.path.basename(path)
        with open(path, encoding="utf-8-sig") as f:
            lines = [s.strip() for s in f if s.strip()]
        m = LINK.search(lines[0]) if lines else None
        if not m:
            continue
        keep = "photos/" + file[:-4] + ".json"
        try:
            url = "https://" + m[1]
            if "adobe.ly" in url:
                url = final(url)
            space, album, name = share(url.replace("https://lightroom.adobe.com", LR))
            with ThreadPoolExecutor(6) as pool:
                photos = list(pool.map(lambda a: picture(space, a), assets(space, album)))
            reel = {"title": lines[1] if len(lines) > 1 else name, "file": file, "link": url, "photos": photos}
            with open(keep, "w") as f:
                json.dump(reel, f)
            print(f"{file}: {len(photos)} pictures")
        except Exception as e:
            trouble += 1
            print(f"::warning::{file}: {e}")
            if not os.path.exists(keep):  # never fetched: still list it, linking to Lightroom
                reels.append({"title": lines[1] if len(lines) > 1 else file[:-4], "file": file, "link": "https://" + m[1], "photos": []})
                continue
            with open(keep) as f:
                reel = json.load(f)
            reel["photos"] = [p for p in reel["photos"] if os.path.exists(p[0]) and os.path.exists(p[1])]
        reels.append(reel)
    used = {p for r in reels for q in r["photos"] for p in q[:2]}
    if not trouble:
        for old in glob.glob("photos/*.jpg"):
            if old not in used:
                os.remove(old)
    with open("photos.js", "w", encoding="utf-8") as f:
        f.write("// Written by splice.py from the links in albums/. Do not edit by hand.\nvar REELS = ")
        f.write(json.dumps(reels, separators=(",", ":")).replace("</", "<\\/") + ";\n")


if __name__ == "__main__":
    sys.exit(main())
