from html.parser import HTMLParser
from pathlib import Path

from daytrader.console import ASSETS


class Inventory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.styles = []

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if "id" in fields:
            self.ids.append(fields["id"])
        if tag == "link":
            self.styles.append(fields.get("href"))


def test_local_assets_and_both_layouts():
    root = Path(__file__).resolve().parents[1] / "daytrader"
    assert set(ASSETS) == {"/studio.css", "/heebo.woff2", "/manrope.woff2"}
    for uri, (name, mime) in ASSETS.items():
        file = root / name
        assert file.is_file()
        if mime == "font/woff2":
            assert file.read_bytes().startswith(b"wOF2")
            assert (root / "type" / f"LICENSE-{file.stem}.txt").exists()
            assert uri in (root / "studio.css").read_text()
    for name in ("pulse.html", "console.html"):
        page = Inventory()
        page.feed((root / name).read_text())
        assert "/studio.css" in page.styles
        assert "theme" in page.ids and len(page.ids) == len(set(page.ids))
