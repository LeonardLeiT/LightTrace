"""Live facts from free services that need no key, with short in-memory caching."""

import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

TIMEOUT = 8
WEATHER_TIMEOUT = 12
RATES_TIMEOUT = 20
GEOCODING = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST = "https://api.open-meteo.com/v1/forecast"
WTTR = "https://wttr.in"
IP_API = "http://ip-api.com/json/"
IP_WHO = "https://ipwho.is/"
RATES_CDN = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies"
RATES = "https://open.er-api.com/v6/latest"
NEWS = "https://hn.algolia.com/api/v1/search"
WEATHER_CODES = {
    0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "rime fog",
    51: "light drizzle", 53: "drizzle", 55: "dense drizzle", 56: "freezing drizzle", 57: "dense freezing drizzle",
    61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "heavy freezing rain",
    71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light showers", 81: "showers",
    82: "violent showers", 85: "snow showers", 86: "heavy snow showers", 95: "thunderstorm",
    96: "thunderstorm with hail", 99: "severe thunderstorm with hail",
}
_cache: dict[str, tuple[float, object]] = {}


class LiveError(Exception):
    """No live source could answer."""


@dataclass(frozen=True)
class Place:
    """A place found by geocoding."""

    name: str
    country: str
    latitude: float
    longitude: float
    timezone: str


def _cached(
    key: str,
    ttl: int,
    loader,
):
    """Return a cached value or load and remember it.

    Args:
        key (str): Cache key.
        ttl (int): Seconds to keep the value.
        loader: Zero-argument function that loads the value.

    Returns:
        The loaded or cached value.
    """
    hit = _cache.get(key)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    value = loader()
    _cache[key] = (time.monotonic() + ttl, value)
    return value


def _get(
    url: str,
    params: dict | None = None,
    headers: dict | None = None,
    timeout: float = TIMEOUT,
) -> dict:
    """Fetch JSON.

    Args:
        url (str): Endpoint.
        params (dict | None): Query parameters.
        headers (dict | None): Extra headers.
        timeout (float): Seconds to wait for the response.

    Returns:
        dict: Parsed response.

    Raises:
        httpx.HTTPError: If the request fails.
        ValueError: If the body is not a JSON object.
    """
    response = httpx.get(url, params=params, headers={"User-Agent": "LightTrace/0.1 (local research assistant)", **(headers or {})}, timeout=timeout)
    response.raise_for_status()
    return response.json()


def geocode(
    place: str,
) -> Place:
    """Resolve a place name to coordinates and a time zone.

    Args:
        place (str): City or town name, in any language.

    Returns:
        Place: The best match.

    Raises:
        LiveError: If the geocoding service is unavailable or finds nothing.
    """
    try:
        return _cached(f"geo:{place.lower()}", 86400, lambda: _find(place))
    except LiveError:
        raise
    except Exception as error:
        raise LiveError(f"Geocoding is unavailable: {str(error)[:120]}") from None


def _find(
    place: str,
) -> Place:
    """Query the geocoding service once.

    Args:
        place (str): Place name.

    Returns:
        Place: The best match.

    Raises:
        LiveError: If nothing matches.
    """
    # The geocoder only matches Chinese place names when asked in Chinese.
    language = "zh" if any(ord(char) > 127 for char in place) else "en"
    results = _get(GEOCODING, {"name": place, "count": 1, "language": language, "format": "json"}, timeout=WEATHER_TIMEOUT).get("results") or []
    if not results:
        raise LiveError(f"No place named {place!r} was found")
    first = results[0]
    return Place(first.get("name", place), first.get("country", ""), float(first["latitude"]), float(first["longitude"]), first.get("timezone", ""))


def weather(
    place: str,
) -> str:
    """Describe the current weather and a two-day outlook for a place.

    Args:
        place (str): City or town name.

    Returns:
        str: Weather summary for the model.

    Raises:
        LiveError: If no weather source answers.
    """
    try:
        return _cached(f"weather:{place.lower()}", 600, lambda: _weather(place))
    except LiveError:
        raise
    except Exception as error:
        raise LiveError(f"Weather is unavailable: {str(error)[:120]}") from None


def _weather(
    place: str,
) -> str:
    """Try Open-Meteo, then wttr.in.

    Args:
        place (str): Place name.

    Returns:
        str: Weather summary.

    Raises:
        LiveError: If both sources fail.
    """
    try:
        found = geocode(place)
        data = _get(FORECAST, {
            "latitude": found.latitude, "longitude": found.longitude, "timezone": "auto", "forecast_days": 2,
            "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        }, timeout=WEATHER_TIMEOUT)
        current = data["current"]
        daily = data["daily"]
        lines = [
            f"Location: {found.name}, {found.country} (local time {datetime.fromisoformat(current['time']).strftime('%Y-%m-%d %H:%M')})",
            f"Now: {WEATHER_CODES.get(current['weather_code'], 'unknown')} , {current['temperature_2m']}°C, feels like {current['apparent_temperature']}°C, "
            f"humidity {current['relative_humidity_2m']}%, wind {current['wind_speed_10m']} km/h",
        ]
        for index, day in enumerate(daily["time"]):
            lines.append(f"{day}: {WEATHER_CODES.get(daily['weather_code'][index], 'unknown')}, {daily['temperature_2m_min'][index]} to {daily['temperature_2m_max'][index]}°C, "
                         f"precipitation probability {daily['precipitation_probability_max'][index]}%")
        return "\n".join(lines)
    except Exception as open_meteo_error:
        try:
            data = _get(f"{WTTR}/{place}", params={"format": "j1"})
            current = data["current_condition"][0]
            today = data["weather"][0]
            return (f"Location: {place} (wttr.in)\nNow: {current['weatherDesc'][0]['value']}, {current['temp_C']}°C, feels like {current['FeelsLikeC']}°C, "
                    f"humidity {current['humidity']}%, wind {current['windspeedKmph']} km/h\n{today['date']}: {today['mintempC']} to {today['maxtempC']}°C")
        except Exception as wttr_error:
            raise LiveError(f"Open-Meteo failed ({str(open_meteo_error)[:80]}) and wttr.in failed ({str(wttr_error)[:80]})") from None


def location() -> str:
    """Describe the approximate location of this computer from its public IP.

    Returns:
        str: City, region, country and time zone.

    Raises:
        LiveError: If no IP service answers.
    """
    return _cached("location", 86400, _location)


def _location() -> str:
    """Try ip-api.com, then ipwho.is.

    Returns:
        str: Location summary.

    Raises:
        LiveError: If both services fail.
    """
    try:
        data = _get(IP_API, {"lang": "zh-CN", "fields": "status,country,regionName,city,lat,lon,timezone"})
        if data.get("status") != "success":
            raise LiveError("ip-api.com did not recognize the address")
        return (f"Approximate location from the public IP: {data.get('city', '')}, {data.get('regionName', '')}, {data.get('country', '')} "
                f"(around {data['lat']}, {data['lon']}; time zone {data.get('timezone', '')})")
    except Exception as first_error:
        try:
            data = _get(IP_WHO)
            return (f"Approximate location from the public IP: {data.get('city', '')}, {data.get('region', '')}, {data.get('country', '')} "
                    f"(around {data.get('latitude', '')}, {data.get('longitude', '')}; time zone {data.get('timezone', {}).get('id', '')})")
        except Exception as second_error:
            raise LiveError(f"ip-api.com failed ({str(first_error)[:80]}) and ipwho.is failed ({str(second_error)[:80]})") from None


def exchange_rates(
    base: str,
) -> str:
    """Describe reference exchange rates for a base currency.

    Args:
        base (str): Three-letter currency code.

    Returns:
        str: Rates for common currencies and the update time.

    Raises:
        LiveError: If the service is unavailable or rejects the code.
    """
    code = base.strip().upper()
    if len(code) != 3 or not code.isalpha():
        raise LiveError("Use a three-letter currency code such as CNY or USD")
    return _cached(f"rates:{code}", 3600, lambda: _exchange_rates(code))


def _exchange_rates(
    code: str,
) -> str:
    """Fetch the daily reference rates from a CDN copy, then from ExchangeRate-API.

    Args:
        code (str): Base currency code.

    Returns:
        str: Rates summary.

    Raises:
        LiveError: If no source answers.
    """
    lower = code.lower()
    try:
        data = _get(f"{RATES_CDN}/{lower}.json")
        rates = {name.upper(): value for name, value in data.get(lower, {}).items()}
        updated = data.get("date", "")
    except Exception as cdn_error:
        try:
            data = _get(f"{RATES}/{code}", timeout=RATES_TIMEOUT)
        except Exception as api_error:
            raise LiveError(f"Exchange rates are unavailable: {str(cdn_error)[:60]}; {str(api_error)[:60]}") from None
        if data.get("result") != "success":
            raise LiveError(f"No exchange rates for {code}")
        rates = data.get("rates", {})
        updated = data.get("time_last_update_utc", "")
    wanted = [item for item in ("USD", "EUR", "CNY", "JPY", "GBP", "HKD") if item != code and item in rates]
    lines = [f"1 {code} = " + ", ".join(f"{rates[item]:.4f} {item}" for item in wanted)]
    lines.append(f"Reference rates updated {updated}; daily rates, not real-time market quotes")
    return "\n".join(lines)


def headlines(
    count: int,
) -> str:
    """List current technology headlines from Hacker News.

    Args:
        count (int): Number of headlines.

    Returns:
        str: Numbered titles with points and links.

    Raises:
        LiveError: If the service is unavailable.
    """
    return _cached("news", 900, lambda: _headlines(count))


def _headlines(
    count: int,
) -> str:
    """Fetch the front page once.

    Args:
        count (int): Number of headlines.

    Returns:
        str: Headlines.

    Raises:
        LiveError: If the service is unavailable.
    """
    try:
        data = _get(NEWS, {"tags": "front_page", "hitsPerPage": count})
    except Exception as error:
        raise LiveError(f"News is unavailable: {str(error)[:120]}") from None
    lines = []
    for number, hit in enumerate(data.get("hits", [])[:count], 1):
        lines.append(f"{number}. {hit.get('title', '')} ({hit.get('points', 0)} points) {hit.get('url', '')}")
    return "\n".join(lines) or "No headlines were returned"


def time_in(
    zone: str,
) -> str:
    """Describe the current time in a time zone.

    Args:
        zone (str): IANA time zone name such as "Asia/Shanghai".

    Returns:
        str: Local time and the difference from UTC.

    Raises:
        LiveError: If the time zone is unknown.
    """
    try:
        now = datetime.now(ZoneInfo(zone))
    except Exception:
        raise LiveError(f"Unknown time zone {zone!r}") from None
    utc = datetime.now(timezone.utc)
    hours = (now.utcoffset() or timedelta(0)).total_seconds() / 3600
    weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    return (f"{now.strftime('%Y-%m-%d %H:%M')} ({weekdays[now.weekday()]}, {zone}, UTC{hours:+g}); "
            f"UTC {utc.strftime('%Y-%m-%d %H:%M')}")
