"""render.py <brief.json> [out.html]: inline a brief into the report page."""
import json, sys
from pathlib import Path
H = Path(__file__).resolve().parent
src = Path(sys.argv[1]); r = json.loads(src.read_text(encoding="utf-8"))
out = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".html")
page = (H / "template.html").read_text(encoding="utf-8")
page = page.replace("__TITLE__", f"{r['tender']['name']} {r['tender']['place']}")
page = page.replace("__DATA__", json.dumps(r, ensure_ascii=False).replace("</", "<\\/"))
out.write_text(page, encoding="utf-8"); print(out)
