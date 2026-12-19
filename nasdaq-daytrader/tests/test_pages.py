from daytrader.pages import BASE, PAGES, ROOT, render


def test_static_routes():
    for name in PAGES.values():
        html = render((ROOT / (name + ".html")).read_text(), "MARK")
        assert 'MARK ET' in html and 'href="/tenderiq/"' in html
        assert 'href="/equity"' not in html
        assert '"/radar' not in html
        assert '"/desk"' not in html
        assert '"/pulse"' not in html
        assert '"/terminal-data"' not in html
    assert BASE + 'context/" + s + ".json"' in render((ROOT / "equity.html").read_text(), "")
    assert BASE + 'day/" + $("dates").value + ".json"' in render((ROOT / "console.html").read_text(), "")
