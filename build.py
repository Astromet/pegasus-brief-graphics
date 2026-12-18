"""Build the Pegasus barge forecast graphics and deck into an output folder.

Each product is independent: if a source is down, the previous image (already copied into
the output folder by the workflow) stays, and the failure is recorded in status.json.

Usage: python build.py OUT_DIR [product ...]
"""
import datetime as dt
import json
import sys
import traceback
from pathlib import Path

from products import deck, gfs_maps, ndfd_seas, route_table
from products.common import now_utc

DECK_TITLE = "NASA Pegasus Barge Forecast"

PRODUCTS = {
    "gfs_maps": gfs_maps.build,
    "ndfd_seas": ndfd_seas.build,
    "route_table": route_table.build,
    "deck": deck.build,      # last: embeds the current images
}


def deck_download_name(status):
    """'NASA Pegasus Barge Forecast (18 Dec 2026).pptx', dated by the deck's last good build (Eastern)."""
    from zoneinfo import ZoneInfo
    try:
        built = dt.datetime.strptime(status["deck"]["updated"], "%Y-%m-%d %H:%MZ").replace(tzinfo=dt.timezone.utc)
        day = built.astimezone(ZoneInfo("America/New_York"))
    except Exception:  # noqa: BLE001
        return f"{DECK_TITLE}.pptx"
    return f"{DECK_TITLE} ({day.day} {day:%b %Y}).pptx"


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "site")
    out.mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[2:])
    status_path = out / "status.json"
    try:
        status = json.loads(status_path.read_text())
    except Exception:  # noqa: BLE001
        status = {}

    for name, fn in PRODUCTS.items():
        if only and name not in only:
            continue
        t = now_utc().strftime("%Y-%m-%d %H:%MZ")
        try:
            note = fn(out)
            status[name] = {"ok": True, "updated": t, "note": str(note)}
            print(f"[ OK ] {name}: {note}")
        except Exception as e:  # noqa: BLE001
            prev = status.get(name, {})
            status[name] = {"ok": False, "tried": t, "error": f"{type(e).__name__}: {e}",
                            "updated": prev.get("updated")}
            print(f"[FAIL] {name}: {e}")
            traceback.print_exc()

    status_path.write_text(json.dumps(status, indent=2))
    rows = "".join(
        f"<tr><td>{k}</td><td>{'OK' if v.get('ok') else 'FAILED'}</td><td>{v.get('updated') or '-'}</td>"
        f"<td>{v.get('note') or v.get('error', '')}</td></tr>" for k, v in sorted(status.items()))
    files = "".join(f'<li><a href="{f.name}">{f.name}</a></li>'
                    for f in sorted(out.iterdir()) if f.suffix in (".png", ".gif"))
    (out / "index.html").write_text(
        "<!doctype html><meta charset=utf-8><title>Pegasus barge forecast graphics</title>"
        "<style>body{font-family:sans-serif;margin:24px}td,th{border:1px solid #ccc;padding:4px 8px}"
        "table{border-collapse:collapse}</style><h1>Pegasus barge forecast graphics</h1>"
        f"<p style='font-size:1.3em'><a href='Pegasus_Barge_Brief.pptx' download='{deck_download_name(status)}'>"
        f"<b>Download {deck_download_name(status)}</b></a></p>"
        f"<p>Last run {now_utc():%Y-%m-%d %H:%MZ}</p><table><tr><th>Product</th><th>Status</th>"
        f"<th>Last good update</th><th>Note</th></tr>{rows}</table><h2>Files</h2><ul>{files}</ul>")
    (out / ".nojekyll").write_text("")
    return 0  # never fail the job just because one source was down


if __name__ == "__main__":
    sys.exit(main())
