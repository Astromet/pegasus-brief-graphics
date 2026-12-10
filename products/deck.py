"""NASA Pegasus barge forecast deck (SSC to KSC), built after the map products.

1. Dates in the "Forecast Charts: ..." and "... Seas" slide titles are set to today ... today+4. Chart and
   seas slides for days after the route table's last day (the day after arrival) are left out.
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


DAY_CELL = re.compile(r"\b(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _row_date(text, today):
    """Date written in a table row's first cell ("Tue 1 Dec"), in the year nearest today."""
    m = DAY_CELL.search(text)
    if not m:
        return None
    day, mon = int(m.group(1)), MONTHS.index(m.group(2)) + 1
    best = None
    for y in (today.year - 1, today.year, today.year + 1):
        try:
            d = dt.date(y, mon, day)
        except ValueError:
            continue
        if best is None or abs((d - today).days) < abs((best - today).days):
            best = d
    return best


def _drop_past_rows(xml, today):
    """In a route-forecast table (first header cell "Day"), remove rows for days before today.
    Returns (xml, rows removed)."""
    removed = 0
    for tbl in re.findall(r"<a:tbl>.*?</a:tbl>", xml, re.S):
        rows = re.findall(r"<a:tr\b.*?</a:tr>", tbl, re.S)
        if not rows or "".join(re.findall(r"<a:t>([^<]*)</a:t>", rows[0])).strip().lower()[:3] != "day":
            continue
        new = tbl
        gone_h = 0
        for row in rows[1:]:
            cells = re.findall(r"<a:tc\b.*?</a:tc>", row, re.S)
            first = " ".join(re.findall(r"<a:t>([^<]*)</a:t>", cells[0])) if cells else ""
            d = _row_date(first, today)
            if d is not None and d < today and removed < len(rows) - 2:
                new = new.replace(row, "", 1)
                gone_h += int(re.search(r'<a:tr h="(\d+)"', row).group(1))
                removed += 1
        if new != tbl:
            xml = xml.replace(tbl, new)
            # shrink the table's frame by the removed rows' height
            fr = re.search(r'(<p:graphicFrame>.*?<a:ext cx="\d+" cy=")(\d+)(".*?)' + re.escape(new[:40]), xml, re.S)
            if fr:
                xml = xml[:fr.start(2)] + str(max(0, int(fr.group(2)) - gone_h)) + xml[fr.end(2):]
    return xml, removed


# PowerPoint keeps the text last saved in a date field, and does not refresh fields placed on
# layouts and masters (the title-slide date, the footer date/time). Write the build time into them.
DATE_FMT = {
    "datetime": "%-m/%-d/%Y", "datetime1": "%-m/%-d/%Y", "datetime2": "%A, %B %-d, %Y",
    "datetime3": "%-d %B %Y", "datetime4": "%B %-d, %Y", "datetime5": "%-d-%b-%y",
    "datetime6": "%B %y", "datetime7": "%b-%y", "datetime8": "%-m/%-d/%Y %-I:%M %p",
    "datetime9": "%-m/%-d/%Y %-I:%M:%S %p", "datetime10": "%H:%M", "datetime11": "%H:%M:%S",
    "datetime12": "%-I:%M %p", "datetime13": "%-I:%M:%S %p",
}
FLD_RE = re.compile(r'(<a:fld [^>]*type="(datetime\d*)"[^>]*>.*?<a:t>)([^<]*)(</a:t>)', re.S)


def _refresh_dates(files, now):
    n = 0
    for name in list(files):
        if not (name.startswith(("ppt/slides/slide", "ppt/slideLayouts/slideLayout", "ppt/slideMasters/slideMaster"))
                and name.endswith(".xml")):
            continue
        xml = files[name].decode("utf-8")
        if 'type="datetime' not in xml:
            continue

        def sub(m):
            nonlocal n
            fmt = DATE_FMT.get(m.group(2))
            if not fmt:
                return m.group(0)
            n += 1
            return m.group(1) + now.strftime(fmt) + m.group(4)
        files[name] = FLD_RE.sub(sub, xml).encode("utf-8")
    return n


# Seas slides: the template links NCEP MAG GFS-Wave images from the 06Z run at F012/036/060/084/108
# (18Z on days 1-5). MAG's 06/ folder still holds yesterday's run until about 5 AM ET, so each build
# switches the links to the newest run actually posted and sets the forecast hour for 18Z each day.
MAG_WAVE_RE = re.compile(r"https://mag\.ncep\.noaa\.gov/data/gfs-wave/(\d\d)/gfs-wave_goam_(\d{3})_([a-z_]+)\.gif")
MAG_WAVE = "https://mag.ncep.noaa.gov/data/gfs-wave/{cc:02d}/gfs-wave_goam_{fff:03d}_{param}.gif"


def _posted_since(url, init):
    import email.utils
    import requests
    from .common import UA
    try:
        r = requests.head(url, headers=UA, timeout=25, allow_redirects=True)
        if r.status_code != 200 or not r.headers.get("Last-Modified"):
            return False
        return email.utils.parsedate_to_datetime(r.headers["Last-Modified"]) >= init
    except Exception:  # noqa: BLE001
        return False


def _wave_run(today):
    """Newest GFS-Wave run whose day-5 18Z image is on MAG (posted after that run's start)."""
    now = dt.datetime.now(dt.timezone.utc)
    start = now.replace(hour=now.hour - now.hour % 6, minute=0, second=0, microsecond=0)
    day5 = dt.datetime(today.year, today.month, today.day, 18, tzinfo=dt.timezone.utc) + dt.timedelta(days=4)
    day1 = day5 - dt.timedelta(days=4)
    for back in range(0, 30, 6):
        init = start - dt.timedelta(hours=back)
        if init > day1:          # a run starting after today's 18Z has no image for today
            continue
        fff = int((day5 - init).total_seconds() // 3600)
        if _posted_since(MAG_WAVE.format(cc=init.hour, fff=fff, param="sig_wv_ht"), init):
            return init
    return None


def _relink_waves(files, today):
    init = _wave_run(today)
    if init is None:
        return "wave links: no new run found, template links kept"
    base = dt.datetime(today.year, today.month, today.day, 18, tzinfo=dt.timezone.utc)
    n = 0
    for name in list(files):
        if not (name.startswith("ppt/slides/_rels/") and name.endswith(".rels")):
            continue
        rels = files[name].decode("utf-8")
        if "gfs-wave_goam_" not in rels:
            continue

        def sub(m):
            nonlocal n
            day = (6 + int(m.group(2))) // 24          # template: 06Z run, F012 = day 0 ... F108 = day 4
            fff = int((base + dt.timedelta(days=day) - init).total_seconds() // 3600)
            n += 1
            return MAG_WAVE.format(cc=init.hour, fff=fff, param=m.group(3))
        files[name] = MAG_WAVE_RE.sub(sub, rels).encode("utf-8")
    return f"wave links: GFS-Wave {init:%d/%HZ} ({n} links)"


def _apply_route_table(out):
    """Template bytes with slide 3's table and slide 2's key points rebuilt from route_table.json
    (written by route_table.py). Returns None when there is no table to apply."""
    import copy
    import json
    try:
        rt = json.loads((out / "route_table.json").read_text())
    except Exception:  # noqa: BLE001
        return None
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.text.text import _Paragraph
    from pptx.util import Emu
    prs = Presentation(TEMPLATE)
    tables = [(s, sh) for s in prs.slides for sh in s.shapes
              if sh.has_table and sh.table.cell(0, 0).text.strip().lower().startswith("day")]
    if tables:
        slide, frame = tables[0]
        t = frame.table
        base = copy.deepcopy(t.rows[1]._tr)
        for tr in [r._tr for r in list(t.rows)[1:]]:
            tr.getparent().remove(tr)
        rows = rt.get("rows") or [{"day": "—", "location": (rt.get("key_points") or ["Trip complete"])[0],
                                   "temp": "", "wind": "", "seas": "", "wx": ""}]
        for i, r in enumerate(rows):
            tr = copy.deepcopy(base)
            t._tbl.append(tr)
            row = t.rows[i + 1]
            fill = RGBColor(0xEE, 0xF3, 0xF8) if (i + 1) % 2 == 0 else RGBColor(0xFF, 0xFF, 0xFF)
            for j, key in enumerate(("day", "location", "temp", "wind", "seas", "wx")):
                c = row.cells[j]
                tf = c.text_frame
                para = tf.paragraphs[0]
                for extra in tf.paragraphs[1:]:
                    extra._p.getparent().remove(extra._p)
                runs = para.runs
                for x in runs[1:]:
                    x._r.getparent().remove(x._r)
                runs[0].text = str(r.get(key, ""))
                runs[0].font.color.rgb = RGBColor(0, 0, 0)
                c.fill.solid()
                c.fill.fore_color.rgb = fill
        frame.height = Emu(sum(r.height for r in t.rows))
        src = f"GFS {rt.get('gfs', '?')}" + (f", GFS-Wave {rt['wave']}" if rt.get("wave") else "")
        notes = slide.notes_slide.notes_text_frame
        keep = notes.text.split("\n\n", 1)[-1] if "\n\n" in notes.text else notes.text
        notes.text = (f"Auto Update Slide: built {rt.get('built', '')} from model guidance ({src}) at the barge's "
                      "scheduled position (assets/trip.json). Rows run from today through the day after the final arrival.\n\n" + keep)
    kp = rt.get("key_points")
    if kp:
        for s in prs.slides:
            if s.shapes.title is not None and s.shapes.title.text.strip() == "Key Points":
                body = [sh for sh in s.shapes if sh.has_text_frame and sh != s.shapes.title
                        and not sh.name.startswith("Route Label") and len(sh.text_frame.text) > 20]
                if not body:
                    break
                tf = body[0].text_frame
                first = tf.paragraphs[0]
                for extra in tf.paragraphs[1:]:
                    extra._p.getparent().remove(extra._p)
                for x in first.runs[1:]:
                    x._r.getparent().remove(x._r)
                first.runs[0].text = kp[0]
                for text in kp[1:]:
                    p_ = copy.deepcopy(first._p)
                    tf._txBody.append(p_)
                    _Paragraph(p_, tf).runs[0].text = text
                break
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _forecast_days(out, today):
    """Days the chart slides cover: today through the route table's last day (the day after the final
    arrival), at most N_DAYS. Falls back to N_DAYS when there is no route table."""
    try:
        rows = json.loads((out / "route_table.json").read_text()).get("rows") or []
        last = max(dt.date.fromisoformat(r["date"]) for r in rows)
    except Exception:  # noqa: BLE001
        return N_DAYS
    return max(1, min(N_DAYS, (last - today).days + 1))


def _drop_extra_days(data, n):
    """Remove GFS chart and seas slides for days past the forecast window (slide n+1 onward of each set)."""
    from pptx import Presentation
    from lxml import etree
    prs = Presentation(io.BytesIO(data) if data else TEMPLATE)
    lst = prs.slides._sldIdLst
    gi = si = dropped = 0
    for sld_id, slide in list(zip(list(lst), list(prs.slides))):
        xml = etree.tostring(slide._element, encoding="unicode")
        kind = "g" if GFS_TITLE.search(xml) else "s" if SEAS_TITLE.search(xml) else None
        if kind is None:
            continue
        idx = gi if kind == "g" else si
        if kind == "g":
            gi += 1
        else:
            si += 1
        if idx >= n:
            prs.part.drop_rel(sld_id.rId)
            lst.remove(sld_id)
            dropped += 1
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue(), dropped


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
    built = _apply_route_table(out)
    n_days = _forecast_days(out, today)
    built, n_cut = _drop_extra_days(built, n_days)
    src = zipfile.ZipFile(io.BytesIO(built))
    files = {n: src.read(n) for n in src.namelist()}
    order = _slide_order(files)
    n_gfs, n_seas = _retitle(files, order, days)
    n_dates = _refresh_dates(files, now_local())
    wave_note = _relink_waves(files, today)
    dropped = 0
    for name in order:  # route table: drop days already past
        xml = files[name].decode("utf-8")
        if "<a:tbl>" in xml:
            new, k = _drop_past_rows(xml, today)
            if k:
                files[name] = new.encode("utf-8")
                dropped += k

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
        seen, split = {}, {}  # a copied picture can share its stored image with a different link
        for embed_id, link_id in BLIP_RE.findall(xml):
            etag, ltag = tags.get(embed_id), tags.get(link_id)
            if etag and ltag:
                target = _attr(ltag, "Target")
                if (embed_id, target) in split:
                    continue                      # already handled with this pair's own stored image
                if seen.setdefault(embed_id, target) != target:
                    k = 1
                    while f"{embed_id}x{k}" in tags:
                        k += 1
                    new_id = f"{embed_id}x{k}"
                    xml = xml.replace(f'<a:blip r:embed="{embed_id}" r:link="{link_id}"',
                                      f'<a:blip r:embed="{new_id}" r:link="{link_id}"')
                    etag = etag.replace(f'Id="{embed_id}"', f'Id="{new_id}"')
                    rels = rels.replace("</Relationships>", etag + "</Relationships>")
                    tags[new_id] = etag
                    split[(embed_id, target)] = new_id
                    embed_id = new_id
                else:
                    split[(embed_id, target)] = embed_id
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
        files[name] = xml.encode("utf-8")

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
    note = f"{n_days}-day charts ({n_cut} later chart slides left out); {ok} pictures refreshed; titles {n_gfs} GFS + {n_seas} seas; {n_dates} date fields set; {dropped} past day(s) dropped from route table; {wave_note}"
    if failed:
        note += f"; kept previous image for: {', '.join(failed[:8])}"
    return note
