"""NASA Pegasus barge forecast deck (SSC to KSC), built after the map products.

1. Dates in the "Forecast Charts: ..." and "... Seas" slide titles are set to today ... today+4.
2. Every linked picture's current image is saved inside the deck, which is published as
   Pegasus_Barge_Brief.pptx. The template (assets/pegasus_template.pptx) keeps its links, so the
   downloaded copy still refreshes itself in PowerPoint when links are allowed.

Slides 2 (key points / route) and 3 (route forecast table) are edited by hand for each trip:
edit assets/pegasus_template.pptx, or the downloaded deck.
"""
import datetime as dt
import io
import json
import posixpath
import re
import zipfile

from PIL import Image

from .common import ASSETS, get, now_local

TEMPLATE = ASSETS / "pegasus_template.pptx"
OUT_NAME = "Pegasus_Barge_Brief.pptx"
N_DAYS = 5

BASE = "https://astromet.github.io/pegasus-brief-graphics/"
REL_RE = re.compile(r"<Relationship\b[^>]*?/>")
BLIP_RE = re.compile(r'<a:blip r:embed="([^"]+)" r:link="([^"]+)"')
LINK_ONLY_RE = re.compile(r'<a:blip r:link="([^"]+)"')
FMT = {".png": "PNG", ".gif": "GIF", ".jpg": "JPEG", ".jpeg": "JPEG"}


def _attr(tag, name):
    m = re.search(rf'\b{name}="([^"]*)"', tag)
    return m.group(1) if m else None


def _slide_order(files):
    pres = files["ppt/presentation.xml"].decode("utf-8")
    rels = files["ppt/_rels/presentation.xml.rels"].decode("utf-8")
    tgt = {_attr(t, "Id"): _attr(t, "Target") for t in REL_RE.findall(rels)}
    return ["ppt/" + tgt[r] for r in re.findall(r'<p:sldId [^>]*r:id="([^"]+)"', pres)]


def _convert(data, ext):
    """Return image bytes in the format implied by ext (keeps animation for GIF)."""
    im = Image.open(io.BytesIO(data))
    want = FMT.get(ext)
    if want is None or im.format == want:
        return data
    buf = io.BytesIO()
    if want == "GIF" and getattr(im, "n_frames", 1) > 1:
        im.save(buf, "GIF", save_all=True, loop=0)
    elif want == "JPEG":
        im.convert("RGB").save(buf, "JPEG", quality=90)
    else:
        im.seek(0)
        im.convert("RGBA" if want == "PNG" else "RGB").save(buf, want)
    return buf.getvalue()
GFS_TITLE = re.compile(r"(<a:t>Forecast Charts: )[A-Za-z]{3} Afternoon, \d{1,2} [A-Za-z]+(</a:t>)")
SEAS_TITLE = re.compile(r"(<a:t>)[A-Za-z]+, \d{1,2} [A-Za-z]+( Seas</a:t>)")


def _retitle(files, order, days):
    gi = si = 0
    for name in order:
        xml = files[name].decode("utf-8")
        new = xml
        if GFS_TITLE.search(xml) and gi < len(days):
            d = days[gi]
            new = GFS_TITLE.sub(lambda m: f"{m.group(1)}{d:%a} Afternoon, {d.day} {d:%B}{m.group(2)}", xml, count=1)
            gi += 1
        elif SEAS_TITLE.search(xml) and si < len(days):
            d = days[si]
            new = SEAS_TITLE.sub(lambda m: f"{m.group(1)}{d:%A}, {d.day} {d:%B}{m.group(2)}", xml, count=1)
            si += 1
        if new != xml:
            files[name] = new.encode("utf-8")
    return gi, si


def build(out):
    today = now_local().date()
    days = [today + dt.timedelta(days=i) for i in range(N_DAYS)]
    src = zipfile.ZipFile(TEMPLATE)
    files = {n: src.read(n) for n in src.namelist()}
    order = _slide_order(files)
    n_gfs, n_seas = _retitle(files, order, days)

    cache, failed, ok = {}, [], 0

    def fetch(url):
        if url not in cache:
            try:
                if url.startswith(BASE):
                    data = (out / url[len(BASE):].split("?")[0]).read_bytes()
                else:
                    data = get(url, tries=2, timeout=40).content
                Image.open(io.BytesIO(data)).verify()
                cache[url] = data
            except Exception as e:  # noqa: BLE001
                cache[url] = None
                failed.append(f"{url.rsplit('/', 1)[-1]}: {type(e).__name__}")
        return cache[url]

    for name in order:
        rels_name = posixpath.join(posixpath.dirname(name), "_rels", posixpath.basename(name) + ".rels")
        if rels_name not in files:
            continue
        xml = files[name].decode("utf-8")
        rels = files[rels_name].decode("utf-8")
        tags = {_attr(t, "Id"): t for t in REL_RE.findall(rels)}
        slide_no = re.search(r"slide(\d+)\.xml", name).group(1)
        for embed_id, link_id in BLIP_RE.findall(xml):
            etag, ltag = tags.get(embed_id), tags.get(link_id)
            if not etag or not ltag or _attr(ltag, "TargetMode") != "External":
                continue
            data = fetch(_attr(ltag, "Target").replace("&amp;", "&"))
            if data is None:
                continue
            old = _attr(etag, "Target")
            ext = posixpath.splitext(old)[1].lower()
            try:
                data = _convert(data, ext)
            except Exception as e:  # noqa: BLE001
                failed.append(f"convert {old}: {e}")
                continue
            new = f"../media/live_s{slide_no}_{embed_id}{ext}"
            files[posixpath.normpath(posixpath.join("ppt/slides", new))] = data
            new_tag = etag.replace(f'Target="{old}"', f'Target="{new}"')
            rels = rels.replace(etag, new_tag)
            tags[embed_id] = new_tag
            ok += 1
        if LINK_ONLY_RE.search(xml):
            failed.append(f"slide{slide_no}: link-only picture left as is")
        files[rels_name] = rels.encode("utf-8")

    # drop media no longer referenced by any relationship
    used = set()
    for n, b in files.items():
        if n.endswith(".rels"):
            base = posixpath.dirname(posixpath.dirname(n))
            for t in REL_RE.findall(b.decode("utf-8", "ignore")):
                if _attr(t, "TargetMode") != "External" and _attr(t, "Target"):
                    used.add(posixpath.normpath(posixpath.join(base, _attr(t, "Target"))))
    for n in [n for n in files if n.startswith("ppt/media/") and n not in used]:
        del files[n]
    ct = files["[Content_Types].xml"].decode("utf-8")
    for ext, mime in (("png", "image/png"), ("gif", "image/gif"), ("jpg", "image/jpeg")):
        if f'Extension="{ext}"' not in ct:
            ct = ct.replace("<Default ", f'<Default Extension="{ext}" ContentType="{mime}"/><Default ', 1)
    files["[Content_Types].xml"] = ct.encode("utf-8")

    names = ["[Content_Types].xml"] + [n for n in files if n != "[Content_Types].xml"]
    tmp = out / (OUT_NAME + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n in names:
            z.writestr(n, files[n], compress_type=zipfile.ZIP_STORED if n.endswith((".gif", ".png", ".jpg", ".jpeg"))
                       else zipfile.ZIP_DEFLATED)
    tmp.replace(out / OUT_NAME)
    note = f"{ok} pictures refreshed; titles {n_gfs} GFS + {n_seas} seas"
    if failed:
        note += f"; kept previous image for: {', '.join(failed[:8])}"
    return note
