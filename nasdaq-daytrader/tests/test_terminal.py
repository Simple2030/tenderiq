from daytrader import terminal


def test_journal_keeps_skips_distinct_and_uses_net():
    rows = terminal.journal(
        [
            {
                "at": "a",
                "candidate": {"s": "AMD"},
                "status": "skip",
                "reasons": ["cost"],
            },
            {"at": "b", "status": "done", "r": [0.01, 0.008, 0.006]},
            {"at": "c", "status": "pending"},
        ]
    )
    assert [r["net"] for r in rows] == [None, 0.008, None]
    assert rows[0]["symbol"] == "AMD" and rows[0]["reasons"] == ["cost"]


def test_empty_desk_does_not_fabricate_prices(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    data = terminal.data(None, {})
    assert not any(
        data[k] for k in ["signals", "portfolio", "trades", "bars", "logs", "cloud"]
    )


def test_backfill_is_display_only_and_does_not_overwrite_today(tmp_path, monkeypatch):
    from datetime import datetime
    from types import SimpleNamespace

    monkeypatch.setattr(terminal, "CACHE", tmp_path)
    monkeypatch.setattr(terminal.radar, "download", lambda *_: {})
    bar = SimpleNamespace(open=3, high=4, low=2, close=3, volume=100)
    bars = {sym: {0: bar, 5: None} for sym in terminal.radar.ALL}
    monkeypatch.setattr(
        terminal.radar, "pack", lambda *_: {"2026-12-17": bars, "2026-12-18": bars}
    )
    terminal.backfill(datetime(2026, 12, 18, 13))
    assert terminal.pulse_run.read(tmp_path / "2026-12-17.json", {})["QQQ"] == [
        [0, 3, 4, 2, 3, 100]
    ]
    assert not (tmp_path / "2026-12-18.json").exists()
