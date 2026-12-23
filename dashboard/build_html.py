"""
build_html.py
=============
Builds dashboard/index.html, the tender system: template.html (tender analysis)
plus the developer comparison from exec/ as extra tabs, in the system's design.

Run after build_data.py.  Usage:  python3 dashboard/build_html.py
"""
import importlib.util
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXEC = HERE / "exec"
spec = importlib.util.spec_from_file_location("exec_build", EXEC / "build.py")
ex = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ex)

# series colours for the seven developers, light and dark; shared by the comparison's charts
SERIES = ("--s1:#2B4C9B;--s2:#0F8B8D;--s3:#C47A10;--s4:#8B4BA8;--s5:#2F8F4E;--s6:#C4513F;--s7:#4F6687;--s8:#9C7A3C;",
          "--s1:#7E9BEA;--s2:#4CC9C4;--s3:#EFAE4E;--s4:#C58BE0;--s5:#6CCB86;--s6:#F08A78;--s7:#A2B3D1;--s8:#D6B36F;")


def must(text, old, new):
    assert old in text, f"missing: {old[:80]!r}"
    return text.replace(old, new)


def section(body, sid):
    m = re.search(rf'  <section[^>]*\bid="{sid}".*?\n  </section>\n', body, re.S)
    assert m, sid
    return m.group(0)


def tagged(body, sid, tab):
    return section(body, sid).replace("<section ", f'<section data-tabs="{tab}" ', 1)


def compact(lot):
    b = lot["bids"]
    num = lambda v: int(v) if v == int(v) else v
    return {**lot, "bids": [[num(x["sum"]) for x in b], [i for i, x in enumerate(b) if x["win"]], [i for i, x in enumerate(b) if x["dq"]]]}


def main():
    data = json.loads((HERE / "data.json").read_text(encoding="utf-8"))
    rows, meta = ex.compute(data)
    read = lambda n: (EXEC / n).read_text(encoding="utf-8")
    body, js = read("page_body.html"), read("page_script.js")
    for old, new in ex.labels(meta["date_from"], meta["date_to"], meta["fetched"]):
        assert old in body + js, old
        body, js = body.replace(old, new), js.replace(old, new)
    js = must(js, "$('scope')", "$('dv-scope')")
    js = must(js, "old: 'var(--cds-chart-muted)', mid: dash.colors[1], now: dash.colors[0]", "old: 'var(--line)', mid: 'var(--data2)', now: 'var(--data)'")
    css = re.sub(r"</?style>", "", read("page_css.html"))
    css = f":root{{{SERIES[0]}}}\n@media (prefers-color-scheme:dark){{:root:not([data-theme=\"light\"]){{{SERIES[1]}}}}}\n:root[data-theme=\"dark\"]{{{SERIES[1]}}}\n" + css + (HERE / "suite/dv.css").read_text(encoding="utf-8")

    head = '''  <section class="card" data-tabs="devs insights" aria-labelledby="dv-h">
    <div class="headrow"><h2 id="dv-h">מי קונה קרקע במשמעת, ומי משלם ביוקר</h2><button type="button" class="linkbtn" id="dv-lots" hidden></button></div>
    <p class="sub" id="dv-scope"></p>
    <p class="take" id="takeaway"></p>
    <div class="chips" id="focus" role="group" aria-label="מיקוד ביזם"></div>
    <nav id="nav" hidden></nav>
  </section>
'''
    dv = '  <div class="dv" data-tabs="devs insights">\n' + head
    dv += "".join(tagged(body, s, "devs") for s in ("snapshot", "map", "rank", "scale", "price", "comp"))
    dv += "".join(tagged(body, s, "insights") for s in ("insights", "terms", "all")) + "  </div>"
    method = tagged(body, "method", "method")
    method = must(method, "שיטה ומקורות", "השוואת היזמים: איך זה חושב")
    method = must(method, ", כמו גינדי,", "")
    method = re.sub(r"    <p><b>במקום מה:</b>.*?</p>\n", "", method, flags=re.S)
    method = method.replace('class="card method"', 'class="card method"')

    script = ('<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js"></script>\n<script>window.EMBED = '
              + json.dumps({"lots": rows, "meta": meta}, ensure_ascii=False).replace("</", "<\\/") + ";</script>\n<script>\n" + read("shim.js") + "</script>\n<script>\n" + js + '''
document.getElementById('m-cov').textContent = window.EMBED.meta.tenders_fetched.toLocaleString('he-IL');
{ // draw only while a developer tab is open: a hidden chart has no width
  const draw = window.DV.redraw, full = new Map(window.EMBED.lots.map((r) => [r.developer, r.full]));
  window.DV.redraw = () => {
    if (S.tab !== 'devs' && S.tab !== 'insights') return;
    draw();
    const b = document.getElementById('dv-lots'), d = window.DV.focus;
    b.hidden = !d; if (d) { b.textContent = `כל המגרשים של ${d} ←`; b.onclick = () => window.showLots(full.get(d)); }
  };
}
</script>''')
    slim = {"meta": data["meta"], "lots": [compact(l) for l in data["lots"]]}
    page = (HERE / "template.html").read_text(encoding="utf-8")
    for key, val in (("__DV_CSS__", css), ("__DV_BODY__", dv), ("__DV_METHOD__", method), ("__DV_SCRIPT__", script),
                     ("__DATA__", json.dumps(slim, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))):
        page = must(page, key, val)
    (HERE / "index.html").write_text(page, encoding="utf-8")
    print(HERE / "index.html", f"{len(page.encode()):,} bytes;", len(rows), "developer rows")


if __name__ == "__main__":
    main()
