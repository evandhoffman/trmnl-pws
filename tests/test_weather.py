"""Tests for the weather plugin's "Last Rain" lookup."""

from datetime import datetime, timezone

from app.plugins.weather import NO_RAIN_IN_WINDOW, WeatherPlugin

NOW = datetime(2026, 12, 22, 5, 35, tzinfo=timezone.utc)


class FakeRecord:
    def __init__(self, t):
        self._t = t

    def get_time(self):
        return self._t


class FakeTable:
    def __init__(self, times):
        self.records = [FakeRecord(t) for t in times]


class FakeInflux:
    """Returns the queued answers in order and keeps each Flux query."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.queries = []

    def query_api(self):
        return self

    def query(self, flux):
        self.queries.append(flux)
        times = self.answers.pop(0) if self.answers else []
        return [FakeTable(times)] if times else []


def make_plugin(influx):
    config = {"plugins": {"weather": {}}, "influxdb": {"bucket": "b"}}
    return WeatherPlugin(config, {}, influx)


def test_no_rain_text_names_the_window():
    assert NO_RAIN_IN_WINDOW == "> 7 days ago"


def test_daily_total_query_scans_seven_days_without_difference():
    influx = FakeInflux()
    make_plugin(influx)._query_last_rain_from_daily_total("evan_s_pws_daily_rain")
    (flux,) = influx.queries
    assert "range(start: -7d)" in flux
    assert "difference(" not in flux
    assert 'r["_value"] > 0.0' in flux


def test_precipitation_query_scans_seven_days():
    influx = FakeInflux()
    make_plugin(influx)._query_last_rain("rain_rate")
    (flux,) = influx.queries
    assert "range(start: -7d)" in flux


def test_first_rain_after_dry_spell_is_found():
    # Dec 16 00:05 ET: 0.01 in, the only reading above 0 in the window.
    rain = datetime(2026, 12, 16, 5, 5, 23, tzinfo=timezone.utc)
    plugin = make_plugin(FakeInflux([rain]))
    assert plugin._last_rain_pretty(None, "daily_rain", now=NOW) == "6 days ago"


def test_no_rain_in_window():
    plugin = make_plugin(FakeInflux([]))
    assert plugin._last_rain_pretty(None, "daily_rain", now=NOW) == "> 7 days ago"


def test_daily_total_is_the_fallback_for_precipitation():
    rain = datetime(2026, 12, 22, 2, 35, tzinfo=timezone.utc)
    influx = FakeInflux([], [rain])
    plugin = make_plugin(influx)
    assert plugin._last_rain_pretty("rain_rate", "daily_rain", now=NOW) == "3 hours ago"
    assert len(influx.queries) == 2


def test_unknown_without_rain_sensors():
    influx = FakeInflux()
    assert make_plugin(influx)._last_rain_pretty(None, None, now=NOW) == "unknown"
    assert influx.queries == []
