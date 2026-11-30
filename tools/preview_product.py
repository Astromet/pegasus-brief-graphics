"""Run one product function into out/ for a preview: python tools/preview_product.py module:function"""
import importlib, sys, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
out = Path("out"); out.mkdir(exist_ok=True)
mod, fn = sys.argv[1].split(":")
try:
    print(getattr(importlib.import_module(f"products.{mod}"), fn)(out))
except Exception:
    traceback.print_exc(); (out / "error.txt").write_text(traceback.format_exc())
