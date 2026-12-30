"""Everything Poopsik reaches on the internet or around the house: weather, calendars, Home Assistant, and webhooks."""
import datetime, json, re, sys, urllib.parse, urllib.request
from pathlib import Path

EXTRAS = str(Path(__file__).resolve().parent / "extras")
SAFE_KINDS = ("light", "switch", "scene", "script", "fan", "media_player", "input_boolean")     # never locks, doors, or alarms
SKIES = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "foggy", 48: "foggy", 51: "drizzle", 53: "drizzle", 55: "drizzle",
         56: "icy drizzle", 57: "icy drizzle", 61: "light rain", 63: "rain", 65: "heavy rain", 66: "icy rain", 67: "icy rain", 71: "light snow",
         73: "snow", 75: "heavy snow", 77: "snow", 80: "showers", 81: "showers", 82: "heavy showers", 85: "snow showers",
         86: "snow showers", 95: "thunderstorms", 96: "thunderstorms and hail", 99: "thunderstorms and hail"}


def fetch(url, data=None, headers=None, limit=3_000_000):
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise ValueError("That address has to start with http:// or https://")
    r = urllib.request.Request(url, data=data, headers={"User-Agent": "pocket-tv", **(headers or {})})
    with urllib.request.urlopen(r, timeout=8) as a:
        return a.read(limit)


def find_place(name):
    q = urllib.parse.urlencode({"name": name, "count": 5, "language": "en"})
    found = json.loads(fetch("https://geocoding-api.open-meteo.com/v1/search?" + q)).get("results") or []
    return [{"name": ", ".join(x for x in (p["name"], p.get("admin1"), p.get("country_code")) if x), "lat": p["latitude"], "lon": p["longitude"]}
            for p in found]


def weather(place, units="f"):
    f = units == "f"
    q = urllib.parse.urlencode({
        "latitude": place["lat"], "longitude": place["lon"], "timezone": "auto", "forecast_days": 4,
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "temperature_unit": "fahrenheit" if f else "celsius", "wind_speed_unit": "mph" if f else "kmh"})
    w = json.loads(fetch("https://api.open-meteo.com/v1/forecast?" + q))
    c, d, deg, wind = w["current"], w["daily"], "F" if f else "C", "mph" if f else "km/h"
    out = [f"{place['name']} now: {c['temperature_2m']:.0f}{deg}, feels like {c['apparent_temperature']:.0f}{deg}, "
           f"{SKIES.get(c['weather_code'], 'mixed')}, wind {c['wind_speed_10m']:.0f} {wind}."]
    for i, day in enumerate(d["time"]):
        name = ("Today", "Tomorrow")[i] if i < 2 else datetime.date.fromisoformat(day).strftime("%A")
        out.append(f"{name}: {SKIES.get(d['weather_code'][i], 'mixed')}, high {d['temperature_2m_max'][i]:.0f}, low {d['temperature_2m_min'][i]:.0f}, "
                   f"{d['precipitation_probability_max'][i] or 0}% chance of rain or snow.")
    return " ".join(out)


def events(url, days=1):
    if EXTRAS not in sys.path:
        sys.path.append(EXTRAS)
    import icalendar, recurring_ical_events
    url = re.sub(r"^webcal://", "https://", url.strip())
    cal = icalendar.Calendar.from_ical(fetch(url, limit=15_000_000))
    now = datetime.datetime.now().astimezone()
    found = []
    for e in recurring_ical_events.of(cal).between(now, now + datetime.timedelta(days=days)):
        a = e["DTSTART"].dt
        whole = not isinstance(a, datetime.datetime)
        if not whole:
            a = a.astimezone() if a.tzinfo else a.replace(tzinfo=now.tzinfo)
        at = datetime.datetime.combine(a, datetime.time(), now.tzinfo) if whole else a
        found.append((at, a.strftime("%A, all day") if whole else a.strftime("%A at %-I:%M %p"), str(e.get("SUMMARY", "Something"))[:100]))
    return [f"{when}: {what}" for _, when, what in sorted(found, key=lambda x: x[0])[:20]]


def home_call(home, path, data=None):
    body = json.dumps(data).encode() if data is not None else None
    return json.loads(fetch(home["url"].rstrip("/") + "/api/" + path, body,
                            {"Authorization": "Bearer " + home["token"], "Content-Type": "application/json"}) or b"null")


def home_devices(home):
    return [{"id": s["entity_id"], "name": s["attributes"].get("friendly_name") or s["entity_id"]}
            for s in home_call(home, "states") if s["entity_id"].split(".")[0] in SAFE_KINDS]
