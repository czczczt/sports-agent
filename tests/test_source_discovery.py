from datetime import UTC, datetime, timedelta

from app.pipeline import catalogs

NOW = datetime(2026, 12, 7, tzinfo=UTC)
SINCE = NOW - timedelta(days=30)


def test_tristats_discovers_results_links_and_ignores_nonrace_news(monkeypatch):
    class Response:
        def json(self):
            return [
                {"Country": "RUS", "Type": "race", "Url": "/ironstar/sirius/half/2026",
                 "Date": "21 ноя", "Name": "IRONSTAR"},
                {"Country": "RUS", "Type": "race", "Url": "/ironstar/old/half/2026", "Date": "10 окт"},
                {"Country": "RUS", "Type": "chart", "Url": "/trelo/rating", "Date": "1 дек"},
            ]

    monkeypatch.setattr(catalogs, "_get", lambda *args: Response())
    codes, hashes = catalogs.discover_public_catalog("tristats", SINCE, NOW, None)
    assert codes == ["ironstar__sirius__half__2026"]
    assert set(hashes) == {"ironstar__sirius__half__2026", "ironstar__old__half__2026"}


def test_racetime_uses_calendar_year_and_filters_future_and_unsupported_events(monkeypatch):
    def card(code, day, month, sport):
        return f"""
        <figure class="media"><div class="day">{day}</div><div class="month">{month}</div>
        <h4 class="media-header"><a href="/{code}">{code}</a></h4>
        <div class="media-subheader"><div>{sport}</div></div></figure>
        """

    html = (
        "<h1>2027</h1>" + card("future", 1, "янв", "Бег")
        + "<h1>2026</h1>" + card("present", 1, "дек", "Бег (трейл)")
        + card("cycling", 1, "дек", "Велосипедный спорт")
    )
    monkeypatch.setattr(catalogs, "_soup", lambda *args: catalogs.BeautifulSoup(html, "html.parser"))
    assert catalogs.discover_public_catalog("racetime", SINCE, NOW, None)[0] == ["present"]


def test_myfinish_index_reads_event_ids_only_from_protocol_links(monkeypatch):
    html = """
        <table>
          <tr><td>07.11.2026</td><td><a href="https://new.myfinish.info/9523">Протокол</a></td></tr>
          <tr><td>06.11.2026</td><td><a href="https://new.myfinish.info/9333">Старый</a></td></tr>
          <tr><td>06.12.2026</td><td><a href="https://other.invalid/9524">Иной хронометрист</a></td></tr>
        </table>
    """
    monkeypatch.setattr(catalogs, "_soup", lambda *args, **kwargs: catalogs.BeautifulSoup(html, "html.parser"))
    assert catalogs.discover_public_catalog("myfinish", SINCE, NOW, None)[0] == ["9523"]


def test_orgeo_catalog_ignores_nordic_walking_technique_events(monkeypatch):
    def row(code, title):
        return (f'<tr class="items"><td><div class="icon_sport_i" title="Бег, трэйл, ходьба"></div></td>'
                f'<td class="td_block"><a href="/event/{code}">'
                f'<b class="visible-xs-inline">14.11.2026</b> {title}</a></td></tr>')

    html = "<table>" + row("56672", "Городские соревнования по технике северной ходьбы") + row(
        "56673", "Осенний забег",
    ) + "</table>"
    monkeypatch.setattr(catalogs, "_soup", lambda *args: catalogs.BeautifulSoup(html, "html.parser"))
    assert catalogs.discover_public_catalog("orgeo", SINCE, NOW, None)[0] == ["56673"]


def test_myfinish_finds_arta_protocol_when_regional_catalog_is_unavailable(monkeypatch):
    from requests import Response, Session

    def get(self, url, *, params, **kwargs):
        response = Response()
        response.status_code = 403 if "ski66" in url else 200
        if url.endswith("/event_1370.html"):
            html = '<a href="https://new.myfinish.info/9570">new.myfinish.info/9570</a>'
        elif params == {"page": 2}:
            html = """<div class="event-body"><h3><a href="/event_1370.html">Старт</a></h3>
                <span class="event-date">13 декабря 2026 г.</span></div><div class="event-body"></div>"""
        else:
            html = """<div class="event-body"><h3><a href="/event_1371.html">Старт</a></h3>
                <span class="event-date">14 декабря 2026 г.</span></div>
                <a href="/galereya-meropriyatiy/?page=2">2</a>"""
        response._content = ('<meta charset="utf-8">' + html).encode()
        return response

    monkeypatch.setattr(Session, "get", get)
    now = datetime(2026, 12, 16, tzinfo=UTC)
    codes, catalog = catalogs.discover_public_catalog("myfinish", NOW, now, None)
    assert codes == ["9570"]
    assert "Ski66" in catalog.error


def test_tristats_only_collects_canonical_race_paths(monkeypatch):
    import json

    from requests import Response, Session

    def get(self, url, **kwargs):
        assert url == "https://tristats.ru/api/news"
        response = Response()
        response.status_code = 200
        response._content = json.dumps([
            {"Country": "RUS", "Type": "race", "Date": "23 июл", "Url": path}
            for path in (
                "/nobrand/golden-ring-ultra-trail-100/50k-half/2017",
                "/nobrand/golden-ring-ultra-trail-100/50k-half/2017/m30/runner",
                "/profile/runner__half__2017",
            )
        ]).encode()
        return response

    monkeypatch.setattr(Session, "get", get)
    now = datetime(2017, 7, 24, tzinfo=UTC)
    codes, _ = catalogs.discover_public_catalog("tristats", now, now, None)
    assert codes == ["nobrand__golden-ring-ultra-trail-100__50k-half__2017"]
