"""
Real Web Search Tools
=====================
Replaces fake rule-based tools with REAL web data.

Priority order for each tool:
1. Real web API (DuckDuckGo / Tavily)
2. Local database (tools.py)
3. Graceful error message

Tools:
- web_search    : DuckDuckGo / Tavily real search
- places_search : Real hotels/restaurants via web
- weather_fetch : Open-Meteo (free, no key needed)
- flight_search : Real price ranges via web
- budget_tracker: Same as before (stateful)
- exchange_rate : Frankfurter API (free, no key)
"""

import os
import re
import json
import time
import requests
from datetime import datetime, timedelta
from typing import Any, Optional
from rich.console import Console

console = Console()

# ── Check Available APIs ──────────────────────────────────────────────────────

TAVILY_KEY = os.getenv("TAVILY_API_KEY", "")
HAS_TAVILY = bool(TAVILY_KEY)

# try:
#     from duckduckgo_search import DDGS
#     HAS_DDG = True
# except ImportError:
#     HAS_DDG = False
try:
    from ddgs import DDGS
    HAS_DDG = True
except ImportError:
    try:
        from duckduckgo_search import DDGS
        HAS_DDG = True
    except ImportError:
        HAS_DDG = False

console.print(
    f"  [dim]🌐 Web tools loaded: "
    f"DuckDuckGo={'✓' if HAS_DDG else '✗'} | "
    f"Tavily={'✓' if HAS_TAVILY else '✗'} | "
    f"OpenMeteo=✓ | Frankfurter=✓[/dim]"
)


# ─── Request Session (with retries) ──────────────────────────────────────────

def _get_session() -> requests.Session:
    """Create requests session with timeout and retry headers."""
    session = requests.Session()
    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36"
        ),
        "Accept": "application/json",
    })
    return session


SESSION = _get_session()


# ─── DDG Search ───────────────────────────────────────────────────────────────

# def _ddg_search(query: str, max_results: int = 5) -> list:
#     """
#     Search using DuckDuckGo.
#     Returns list of result dicts.
#     Free, no API key needed.
#     """
#     if not HAS_DDG:
#         return []

#     results = []
    # try:
    #     with DDGS() as ddgs:
    #         raw = list(ddgs.text(
    #             query,
    #             max_results=max_results,
    #             region="wt-wt",
    #             safesearch="moderate",
    #         ))
def _ddg_search(query: str, max_results: int = 5) -> list:
    if not HAS_DDG:
        return []
    results = []
    try:
        ddgs_instance = DDGS()
        raw = list(ddgs_instance.text(
            query,
            max_results=max_results,
        ))

        for r in raw:
            results.append({
                "title": r.get("title", ""),
                "snippet": r.get("body", "")[:400],
                "url": r.get("href", ""),
                "source": "duckduckgo"
            })
    except Exception as e:
        console.print(f"  [dim yellow]DDG error: {e}[/dim yellow]")

    return results


def _tavily_search(query: str, max_results: int = 5) -> list:
    """
    Search using Tavily API.
    Better quality, structured results.
    Needs TAVILY_API_KEY in .env
    """
    if not HAS_TAVILY:
        return []

    try:
        from tavily import TavilyClient
        client = TavilyClient(api_key=TAVILY_KEY)
        response = client.search(
            query=query,
            search_depth="basic",
            max_results=max_results,
            include_answer=True
        )
        results = []
        for r in response.get("results", []):
            results.append({
                "title": r.get("title", ""),
                "snippet": r.get("content", "")[:400],
                "url": r.get("url", ""),
                "answer": response.get("answer", ""),
                "source": "tavily"
            })
        return results
    except Exception as e:
        console.print(f"  [dim yellow]Tavily error: {e}[/dim yellow]")
        return []


def _web_search_raw(query: str, max_results: int = 5) -> list:
    """
    Try Tavily first, fall back to DDG.
    Returns raw list of results.
    """
    # Try Tavily first (better quality)
    if HAS_TAVILY:
        results = _tavily_search(query, max_results)
        if results:
            return results

    # Fall back to DuckDuckGo
    if HAS_DDG:
        results = _ddg_search(query, max_results)
        if results:
            return results

    return []


# ─── Extract Price from Text ──────────────────────────────────────────────────

def _extract_price(text: str) -> Optional[str]:
    """Extract first price mention from text."""
    patterns = [
        r'₹\s*(\d+(?:,\d+)*(?:\.\d+)?)',
        r'INR\s*(\d+(?:,\d+)*)',
        r'\$\s*(\d+(?:,\d+)*(?:\.\d+)?)',
        r'USD\s*(\d+(?:,\d+)*)',
        r'(\d+(?:,\d+)*)\s*(?:per night|/night)',
        r'from\s+\$(\d+(?:,\d+)*)',
        r'starting\s+(?:at\s+)?\$(\d+(?:,\d+)*)',
        r'price[:\s]+\$?(\d+(?:,\d+)*)',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            amount = match.group(1).replace(',', '')
            try:
                float(amount)
                # Determine currency symbol
                if '₹' in pattern or 'INR' in pattern:
                    return f"₹{amount}"
                return f"${amount}"
            except ValueError:
                continue
    return None


def _extract_rating(text: str) -> Optional[float]:
    """Extract rating from text."""
    patterns = [
        r'(\d+\.?\d*)\s*(?:out of 5|/5|\s*stars?)',
        r'rated\s+(\d+\.?\d*)',
        r'rating[:\s]+(\d+\.?\d*)',
        r'(\d+\.?\d*)\s*★',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                rating = float(match.group(1))
                if 0 <= rating <= 5:
                    return rating
                elif 0 <= rating <= 10:
                    return rating / 2  # Convert 10-scale to 5
            except ValueError:
                continue
    return None


# ─── TOOL 1: Web Search ───────────────────────────────────────────────────────

def web_search(query: str, location: str = "") -> dict:
    """
    Real web search using DuckDuckGo / Tavily.
    Falls back to local data if web unavailable.
    """
    console.print(f"  [dim]🌐 web_search: '{query[:60]}'[/dim]")

    # Build enhanced query
    search_query = query
    if location and location.lower() not in query.lower():
        search_query = f"{query} {location}"

    results = _web_search_raw(search_query, max_results=5)

    if results:
        return {
            "query": query,
            "location": location,
            "source": results[0].get("source", "web"),
            "results": results,
            "total_results": len(results)
        }

    # Fallback to local tools
    console.print("  [dim yellow]Web search unavailable, using local data[/dim yellow]")
    from agent.tools import web_search as local_search
    return local_search(query, location)


# ─── TOOL 2: Places Search ────────────────────────────────────────────────────

def places_search(
    query: str,
    location: str,
    place_type: str = "hotel"
) -> dict:
    """
    Search for real hotels, restaurants, activities.
    Uses web search + local fallback.
    """
    console.print(
        f"  [dim]📍 places_search: {place_type} in {location}[/dim]"
    )

    # Build targeted search query
    type_queries = {
        "hotel": (
            f"best hotels in {location} price per night 2024 "
            f"booking tripadvisor {query}"
        ),
        "restaurant": (
            f"best restaurants in {location} {query} "
            f"reviews menu prices 2024"
        ),
        "activity": (
            f"top things to do in {location} {query} "
            f"tickets price attractions 2024"
        ),
    }

    search_query = type_queries.get(
        place_type,
        f"{query} in {location} 2024"
    )

    raw_results = _web_search_raw(search_query, max_results=6)

    places = []
    for r in raw_results:
        title = r.get("title", "").strip()
        snippet = r.get("snippet", "").strip()
        url = r.get("url", "")

        if not title or len(title) < 3:
            continue

        # Extract structured data
        price = _extract_price(snippet) or _extract_price(title)
        rating = _extract_rating(snippet) or _extract_rating(title)

        # Clean title
        title = re.sub(
            r'\s*[-|]\s*(tripadvisor|booking\.com|hotels\.com|'
            r'expedia|yelp|google).*$',
            '', title, flags=re.IGNORECASE
        ).strip()

        place = {
            "name": title[:80],
            "description": snippet[:250],
            "location": location,
            "url": url,
            "source": "real web data",
        }

        if price:
            place["price"] = price
        if rating:
            place["rating"] = rating

        # Add type-specific fields
        if place_type == "hotel":
            place["type"] = "hotel"
        elif place_type == "restaurant":
            place["cuisine"] = _extract_cuisine(snippet)
        elif place_type == "activity":
            place["duration"] = _extract_duration(snippet)

        places.append(place)

    # If we got good web results return them
    if len(places) >= 2:
        return {
            "query": query,
            "location": location,
            "type": place_type,
            "places": places,
            "source": "real web search",
            "note": "Prices may vary - verify on booking sites"
        }

    # Fallback to local database
    console.print(
        f"  [dim yellow]Web places unavailable for {location}, "
        f"using local data[/dim yellow]"
    )
    from agent.tools import places_search as local_places
    return local_places(query, location, place_type)


def _extract_cuisine(text: str) -> str:
    """Extract cuisine type from text."""
    cuisines = [
        "Italian", "French", "Japanese", "Chinese", "Indian",
        "Mexican", "Thai", "Mediterranean", "American", "Greek",
        "Spanish", "Turkish", "Lebanese", "Korean", "Vietnamese",
        "Seafood", "Vegetarian", "Vegan", "Steakhouse", "Pizza",
        "Sushi", "BBQ", "Fast Food", "Cafe", "Bistro",
        "Continental", "Street Food", "Fusion", "International"
    ]
    text_lower = text.lower()
    for cuisine in cuisines:
        if cuisine.lower() in text_lower:
            return cuisine
    return "International"


def _extract_duration(text: str) -> str:
    """Extract activity duration from text."""
    patterns = [
        r'(\d+(?:\.\d+)?)\s*hours?',
        r'half\s+day',
        r'full\s+day',
        r'(\d+)\s*(?:to|-)\s*(\d+)\s*hours?',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(0)
    return "Varies"


# ─── TOOL 3: Real Weather ─────────────────────────────────────────────────────

def weather_fetch(location: str, days: int = 5) -> dict:
    """
    Get REAL weather using Open-Meteo API.
    Completely free - no API key needed.
    Accurate forecast for any city worldwide.
    """
    console.print(f"  [dim]🌤 weather_fetch (real): {location}[/dim]")

    try:
        # Step 1: Geocode location
        geo_url = (
            "https://geocoding-api.open-meteo.com/v1/search"
            f"?name={requests.utils.quote(location)}"
            "&count=1&language=en&format=json"
        )
        geo_resp = SESSION.get(geo_url, timeout=8)
        geo_data = geo_resp.json()

        if not geo_data.get("results"):
            raise ValueError(f"Location not found: {location}")

        loc = geo_data["results"][0]
        lat = loc["latitude"]
        lon = loc["longitude"]
        city_name = loc.get("name", location)
        country = loc.get("country", "")
        timezone = loc.get("timezone", "auto")

        # Step 2: Get forecast
        forecast_days = min(max(days, 1), 7)
        weather_url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={lat}&longitude={lon}"
            "&daily=temperature_2m_max,temperature_2m_min,"
            "precipitation_probability_max,weathercode,"
            "windspeed_10m_max,uv_index_max"
            "&temperature_unit=fahrenheit"
            f"&timezone={timezone}"
            f"&forecast_days={forecast_days}"
        )

        weather_resp = SESSION.get(weather_url, timeout=8)
        weather_data = weather_resp.json()

        if "error" in weather_data:
            raise ValueError(weather_data.get("reason", "Weather API error"))

        daily = weather_data.get("daily", {})
        dates = daily.get("time", [])
        max_temps = daily.get("temperature_2m_max", [])
        min_temps = daily.get("temperature_2m_min", [])
        rain_chances = daily.get("precipitation_probability_max", [])
        weather_codes = daily.get("weathercode", [])
        wind_speeds = daily.get("windspeed_10m_max", [])
        uv_indices = daily.get("uv_index_max", [])

        forecast = []
        for i in range(len(dates)):
            try:
                date_obj = datetime.strptime(dates[i], "%Y-%m-%d")
                date_display = date_obj.strftime("%A, %b %d")
            except Exception:
                date_display = dates[i]

            code = weather_codes[i] if i < len(weather_codes) else 0
            condition = _wmo_to_condition(code)

            day_data = {
                "date": date_display,
                "condition": condition,
                "high": (
                    round(max_temps[i])
                    if i < len(max_temps) and max_temps[i] is not None
                    else "N/A"
                ),
                "low": (
                    round(min_temps[i])
                    if i < len(min_temps) and min_temps[i] is not None
                    else "N/A"
                ),
                "rain_chance": (
                    rain_chances[i]
                    if i < len(rain_chances) and rain_chances[i] is not None
                    else 0
                ),
            }

            if i < len(wind_speeds) and wind_speeds[i] is not None:
                day_data["wind_mph"] = round(wind_speeds[i])
            if i < len(uv_indices) and uv_indices[i] is not None:
                day_data["uv_index"] = round(uv_indices[i])

            forecast.append(day_data)

        # Build packing tips
        packing = _get_packing_tips(forecast)

        return {
            "city": f"{city_name}, {country}".strip(", "),
            "latitude": lat,
            "longitude": lon,
            "forecast": forecast,
            "packing_tips": packing,
            "source": "Open-Meteo (real data)",
            "days_fetched": len(forecast)
        }

    except requests.exceptions.ConnectionError:
        console.print(
            "  [yellow]Weather API unreachable - using local data[/yellow]"
        )
        from agent.tools import weather_fetch as local_weather
        return local_weather(location, days)

    except requests.exceptions.Timeout:
        console.print(
            "  [yellow]Weather API timeout - using local data[/yellow]"
        )
        from agent.tools import weather_fetch as local_weather
        return local_weather(location, days)

    except Exception as e:
        console.print(
            f"  [yellow]Weather error: {str(e)[:50]} - using local data[/yellow]"
        )
        from agent.tools import weather_fetch as local_weather
        return local_weather(location, days)


def _wmo_to_condition(code: int) -> str:
    """Convert WMO weather code to readable condition."""
    code_map = {
        0: "Clear sky ☀️",
        1: "Mostly clear 🌤",
        2: "Partly cloudy ⛅",
        3: "Overcast ☁️",
        45: "Foggy 🌫",
        48: "Icy fog 🌫",
        51: "Light drizzle 🌦",
        53: "Drizzle 🌦",
        55: "Heavy drizzle 🌧",
        61: "Light rain 🌧",
        63: "Rain 🌧",
        65: "Heavy rain 🌧",
        71: "Light snow 🌨",
        73: "Snow 🌨",
        75: "Heavy snow ❄️",
        77: "Snow grains ❄️",
        80: "Rain showers 🌦",
        81: "Heavy showers 🌧",
        82: "Violent showers ⛈",
        85: "Snow showers 🌨",
        86: "Heavy snow showers ❄️",
        95: "Thunderstorm ⛈",
        96: "Thunderstorm with hail ⛈",
        99: "Thunderstorm with heavy hail ⛈",
    }
    return code_map.get(code, f"Mixed conditions (code {code})")


def _get_packing_tips(forecast: list) -> list:
    """Generate packing recommendations from forecast."""
    tips = set()
    all_conditions = " ".join(
        str(d.get("condition", "")) for d in forecast
    ).lower()
    all_rain = [
        d.get("rain_chance", 0) for d in forecast
        if isinstance(d.get("rain_chance"), (int, float))
    ]
    avg_rain = sum(all_rain) / len(all_rain) if all_rain else 0
    all_highs = [
        d.get("high") for d in forecast
        if isinstance(d.get("high"), (int, float))
    ]
    avg_high = sum(all_highs) / len(all_highs) if all_highs else 70

    if avg_rain > 40 or "rain" in all_conditions:
        tips.add("☂️ Umbrella / rain jacket essential")
    if avg_high < 50:
        tips.add("🧥 Heavy winter coat required")
        tips.add("🧤 Gloves and warm layers")
    elif avg_high < 65:
        tips.add("🧣 Light jacket / layers recommended")
    elif avg_high > 85:
        tips.add("🕶️ Sunglasses and sunscreen (SPF 50+)")
        tips.add("👕 Light, breathable clothing")
    if "snow" in all_conditions:
        tips.add("👢 Waterproof snow boots")
    if "thunderstorm" in all_conditions:
        tips.add("⚡ Check forecast daily - avoid outdoor activities")
    tips.add("💊 Travel insurance and basic first aid kit")

    return list(tips)


# ─── TOOL 4: Flight Search ────────────────────────────────────────────────────

def flight_search(
    origin: str,
    destination: str,
    date: str = "",
    passengers: int = 1
) -> dict:
    """
    Search for real flight price ranges.
    Uses web search to find current pricing.
    Falls back to local data if unavailable.
    """
    console.print(
        f"  [dim]✈ flight_search (real): {origin} → {destination}[/dim]"
    )

    date_str = date or datetime.now().strftime("%Y-%m-%d")

    # Build targeted search queries
    queries = [
        f"flights from {origin} to {destination} cheapest price 2024",
        f"{origin} to {destination} flight ticket price skyscanner",
        f"cheapest airline {origin} {destination}",
    ]

    all_results = []
    for q in queries[:2]:  # Try 2 queries max
        results = _web_search_raw(q, max_results=4)
        all_results.extend(results)
        if len(all_results) >= 4:
            break

    # Parse flight data from results
    flights = []
    seen_airlines = set()

    for result in all_results:
        snippet = result.get("snippet", "")
        title = result.get("title", "")
        combined = f"{title} {snippet}"

        # Extract price
        price_text = _extract_price(combined)
        if not price_text:
            continue

        try:
            price_num = float(
                re.sub(r'[₹$,]', '', price_text)
            )
            # Sanity check price range
            if not (50 <= price_num <= 50000):
                continue
        except ValueError:
            continue

        # Extract airline
        airline_patterns = [
            r'(Air India|IndiGo|SpiceJet|Vistara|GoAir|'
            r'AirAsia India|Blue Dart)',
            r'(United|Delta|American|Southwest|JetBlue|Spirit)',
            r'(Lufthansa|Air France|KLM|British Airways|Emirates)',
            r'(Singapore Airlines|Cathay Pacific|Japan Airlines|ANA)',
            r'(Qatar Airways|Turkish Airlines|Etihad|Swiss)',
        ]

        airline = "Various Airlines"
        for ap in airline_patterns:
            match = re.search(ap, combined, re.IGNORECASE)
            if match:
                airline = match.group(1)
                break

        if airline in seen_airlines:
            continue
        seen_airlines.add(airline)

        # Extract duration if mentioned
        duration_match = re.search(
            r'(\d+h\s*\d*m|\d+\s*hours?)',
            combined, re.IGNORECASE
        )
        duration = duration_match.group(0) if duration_match else "Varies"

        # Detect stops
        stops_text = "direct"
        if re.search(r'1\s*stop|one\s*stop', combined, re.IGNORECASE):
            stops_text = "1 stop"
        elif re.search(r'2\s*stops?|two\s*stops?', combined, re.IGNORECASE):
            stops_text = "2 stops"
        elif re.search(r'non.?stop|direct', combined, re.IGNORECASE):
            stops_text = "direct"

        flights.append({
            "airline": airline,
            "price": price_num * passengers,
            "price_display": f"{price_text} × {passengers}" if passengers > 1 else price_text,
            "origin": origin,
            "destination": destination,
            "duration": duration,
            "stops": stops_text,
            "date": date_str,
            "source": "real web data",
            "note": "Verify exact price on airline website"
        })

    if len(flights) >= 2:
        # Sort by price
        flights.sort(key=lambda x: x.get("price", 99999))
        return {
            "origin": origin,
            "destination": destination,
            "date": date_str,
            "passengers": passengers,
            "flights": flights[:5],
            "source": "real web search",
            "disclaimer": (
                "Prices are estimates. "
                "Book directly on airline/skyscanner for exact fares."
            )
        }

    # Fallback to local data
    console.print(
        "  [dim yellow]Using local flight data as fallback[/dim yellow]"
    )
    from agent.tools import flight_search as local_flights
    return local_flights(origin, destination, date, passengers)


# ─── TOOL 5: Budget Tracker ───────────────────────────────────────────────────

# Import directly from local tools (budget is always local/stateful)
from agent.tools import (
    budget_tracker,
    BudgetTrackerState,
    _budget_state
)


# ─── TOOL 6: Exchange Rate ────────────────────────────────────────────────────

def exchange_rate(
    from_currency: str = "USD",
    to_currency: str = "INR"
) -> dict:
    """
    Get real exchange rates using Frankfurter API.
    Completely free - no API key needed.
    """
    console.print(
        f"  [dim]💱 exchange_rate: {from_currency} → {to_currency}[/dim]"
    )

    try:
        url = (
            f"https://api.frankfurter.app/latest"
            f"?from={from_currency.upper()}"
            f"&to={to_currency.upper()}"
        )
        resp = SESSION.get(url, timeout=6)
        data = resp.json()

        rate = data.get("rates", {}).get(to_currency.upper())
        if not rate:
            raise ValueError("Rate not found in response")

        return {
            "from_currency": from_currency.upper(),
            "to_currency": to_currency.upper(),
            "rate": rate,
            "date": data.get("date", datetime.now().strftime("%Y-%m-%d")),
            "example": (
                f"1 {from_currency.upper()} = "
                f"{rate:.2f} {to_currency.upper()}"
            ),
            "source": "Frankfurter API (real data)"
        }

    except requests.exceptions.ConnectionError:
        console.print(
            "  [yellow]Exchange rate API unreachable - using fallback[/yellow]"
        )
        return _fallback_exchange_rate(from_currency, to_currency)

    except Exception as e:
        console.print(
            f"  [yellow]Exchange rate error: {str(e)[:40]}[/yellow]"
        )
        return _fallback_exchange_rate(from_currency, to_currency)


def _fallback_exchange_rate(from_curr: str, to_curr: str) -> dict:
    """Hardcoded fallback rates when API unavailable."""
    fallback_rates = {
        ("USD", "INR"): 83.50,
        ("USD", "EUR"): 0.92,
        ("USD", "GBP"): 0.79,
        ("USD", "JPY"): 149.50,
        ("USD", "CHF"): 0.90,
        ("EUR", "INR"): 90.80,
        ("EUR", "USD"): 1.09,
        ("GBP", "USD"): 1.27,
        ("INR", "USD"): 0.012,
    }
    rate = fallback_rates.get(
        (from_curr.upper(), to_curr.upper()), 1.0
    )
    return {
        "from_currency": from_curr.upper(),
        "to_currency": to_curr.upper(),
        "rate": rate,
        "date": datetime.now().strftime("%Y-%m-%d"),
        "example": f"1 {from_curr.upper()} = {rate:.2f} {to_curr.upper()}",
        "source": "Fallback rates (approximate)",
        "note": "Connect to internet for real-time rates"
    }


# ─── General Purpose Search ───────────────────────────────────────────────────

def general_search(query: str) -> dict:
    """
    Handle any general query that doesn't fit
    specific travel tools. Uses web search directly.
    """
    console.print(f"  [dim]🔍 general_search: '{query[:60]}'[/dim]")

    results = _web_search_raw(query, max_results=4)

    if results:
        return {
            "query": query,
            "type": "general",
            "results": results,
            "source": "web search"
        }

    return {
        "query": query,
        "type": "general",
        "results": [],
        "error": "No results found",
        "source": "web search"
    }


# ─── Tool Registry ────────────────────────────────────────────────────────────

WEB_TOOL_REGISTRY = {
    "web_search": web_search,
    "places_search": places_search,
    "weather_fetch": weather_fetch,
    "flight_search": flight_search,
    "budget_tracker": budget_tracker,
    "exchange_rate": exchange_rate,
    "general_search": general_search,
}

WEB_TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "Search the web for real travel information, "
                "news, prices, guides about any destination worldwide"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query"
                    },
                    "location": {
                        "type": "string",
                        "description": "Location context (optional)"
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "places_search",
            "description": (
                "Search for real hotels, restaurants, or activities "
                "at any location worldwide with actual prices"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "What to search for"
                    },
                    "location": {
                        "type": "string",
                        "description": "City or area name"
                    },
                    "place_type": {
                        "type": "string",
                        "enum": ["hotel", "restaurant", "activity"],
                        "description": "Type of place to search"
                    }
                },
                "required": ["query", "location", "place_type"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "weather_fetch",
            "description": (
                "Get REAL weather forecast for any city worldwide. "
                "Uses Open-Meteo - accurate and free."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "location": {
                        "type": "string",
                        "description": "City name"
                    },
                    "days": {
                        "type": "integer",
                        "description": "Forecast days (1-7)",
                        "default": 5
                    }
                },
                "required": ["location"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "flight_search",
            "description": (
                "Search for real flight prices between two cities. "
                "Returns actual price ranges from web."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "origin": {
                        "type": "string",
                        "description": "Departure city"
                    },
                    "destination": {
                        "type": "string",
                        "description": "Arrival city"
                    },
                    "date": {
                        "type": "string",
                        "description": "Travel date YYYY-MM-DD"
                    },
                    "passengers": {
                        "type": "integer",
                        "description": "Number of passengers",
                        "default": 1
                    }
                },
                "required": ["origin", "destination"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "budget_tracker",
            "description": (
                "Track travel budget - set total, add expenses, "
                "check remaining balance"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["set_budget", "add_expense", "get_status"],
                        "description": "Action to perform"
                    },
                    "category": {
                        "type": "string",
                        "description": "Expense category"
                    },
                    "amount": {
                        "type": "number",
                        "description": "Amount in currency"
                    },
                    "description": {
                        "type": "string",
                        "description": "Description of expense"
                    },
                    "total_budget": {
                        "type": "number",
                        "description": "Total budget when setting"
                    }
                },
                "required": ["action"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "exchange_rate",
            "description": (
                "Get real currency exchange rates between any two currencies"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "from_currency": {
                        "type": "string",
                        "description": "Source currency code e.g. USD, INR, EUR"
                    },
                    "to_currency": {
                        "type": "string",
                        "description": "Target currency code e.g. INR, USD, EUR"
                    }
                },
                "required": ["from_currency", "to_currency"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "general_search",
            "description": (
                "Search web for any general query - "
                "visa requirements, safety info, "
                "local customs, travel tips, anything"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Any search query"
                    }
                },
                "required": ["query"]
            }
        }
    },
]


# ─── Execute Tool ─────────────────────────────────────────────────────────────

def execute_web_tool(tool_name: str, tool_args: dict) -> Any:
    """
    Execute a web tool by name.
    Falls back to local tools if web tool fails.
    Always returns something - never crashes.
    """
    # Clean args - remove None values
    tool_args = {
        k: v for k, v in tool_args.items()
        if v is not None
    }

    # Try web tool first
    if tool_name in WEB_TOOL_REGISTRY:
        try:
            result = WEB_TOOL_REGISTRY[tool_name](**tool_args)
            return result
        except TypeError as e:
            # Wrong arguments - try with cleaned args
            console.print(
                f"  [yellow]Tool arg error ({tool_name}): {e}[/yellow]"
            )
            # Try with only required args
            try:
                if tool_name == "web_search":
                    return web_search(tool_args.get("query", ""))
                elif tool_name == "weather_fetch":
                    return weather_fetch(tool_args.get("location", ""))
                elif tool_name == "places_search":
                    return places_search(
                        tool_args.get("query", ""),
                        tool_args.get("location", ""),
                        tool_args.get("place_type", "hotel")
                    )
            except Exception:
                pass
        except Exception as e:
            console.print(
                f"  [red]Web tool error ({tool_name}): "
                f"{str(e)[:60]}[/red]"
            )

    # Fall back to local tools
    try:
        from agent.tools import execute_tool as local_execute
        return local_execute(tool_name, tool_args)
    except Exception as e:
        return {
            "error": f"Tool {tool_name} failed: {str(e)[:100]}",
            "tool": tool_name,
            "fallback": "Please try rephrasing your request"
        }