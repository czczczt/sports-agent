"""Allow-listed sources for the collection worker."""
from enum import StrEnum
from importlib import import_module

from parser_running.rr_platform import SOURCES as RR_SOURCES


class SourceCode(StrEnum):
    russiarunning = "russiarunning"
    timerman = "timerman"
    legkovrace = "legkovrace"
    pionercup = "pionercup"
    probeg = "probeg"
    ironstar = "ironstar"
    ironstarsite = "ironstarsite"
    grom = "grom"
    russialoppet = "russialoppet"
    myrunstats = "myrunstats"
    resultszone = "resultszone"
    myfinish = "myfinish"
    toplist = "toplist"
    tristats = "tristats"
    sbr = "sbr"
    orgeo = "orgeo"
    racetime = "racetime"


SOURCE_CONFIG = {
    **{code: (base.removesuffix("/api"), "rr_api", "api",
              "run" if code == "russiarunning" else "run,ski,trail,triathlon")
       for code, base in RR_SOURCES.items()},
    SourceCode.probeg: ("https://probeg.org", "probeg", "html", "run"),
    SourceCode.ironstar: ("https://iron-star.com", "ironstar", "api", "triathlon"),
    SourceCode.ironstarsite: ("https://iron-star.com", "ironstarsite", "api", "triathlon"),
    SourceCode.grom: ("https://grom.place", "grom", "html", "run,ski,triathlon"),
    SourceCode.russialoppet: ("https://russialoppet.ru", "russialoppet", "html", "ski"),
    SourceCode.myrunstats: ("https://myrunstats.ru", "myrunstats", "api", "run"),
    SourceCode.resultszone: ("https://results.zone", "resultszone", "html", "run,ski,trail,triathlon"),
    SourceCode.myfinish: ("https://new.myfinish.info", "myfinish", "api", "run,ski,trail,triathlon"),
    SourceCode.toplist: ("https://toplist.run", "toplist", "api", "trail"),
    SourceCode.tristats: ("https://tristats.ru", "tristats", "api", "triathlon"),
    SourceCode.sbr: ("https://biathlonrus.com", "sbr", "html", "ski"),
    SourceCode.orgeo: ("https://orgeo.ru", "orgeo", "api", "run,ski,trail,triathlon"),
    SourceCode.racetime: ("https://results.racetime.online", "racetime", "api", "run,ski,trail,triathlon"),
}


def fetch_event(source: str, event_code: str) -> dict:
    if source in RR_SOURCES:
        from app.modules.matching.clubs import fetch_patterns
        from app.pipeline.russia_running import fetch_event as fetch_rr_event

        return fetch_rr_event(event_code, source=source, patterns=fetch_patterns())
    adapter = import_module(f"app.pipeline.{SourceCode(source).value}")
    return adapter.fetch_event(event_code)
