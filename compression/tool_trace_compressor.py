"""
Tool Trace Compressor
=====================
Compresses verbose tool outputs into dense, agent-readable summaries.

Problem it solves:
- A flight search returns 2000+ tokens of raw JSON
- A hotel search dumps 50 options with full descriptions
- A weather API returns hourly data for 7 days
- After 10 tool calls, context is 80% tool noise

Solution:
- Extract only the signal: top options, key numbers, decisions
- Compress to target token budget (default 200 tokens per tool call)
- Preserve enough for agent to make good decisions
- Track what was compressed so agent knows data exists
"""

import json
import re
from typing import Any, Optional
from rich.console import Console

import config

console = Console()


# ─── Tool Result Models ─────────────────────────────────────────────────────────

class CompressedToolResult:
    """Compressed version of a tool result."""

    def __init__(
        self,
        tool_name: str,
        original_tokens: int,
        compressed_text: str,
        top_picks: list,
        key_numbers: dict,
        metadata: dict = None
    ):
        self.tool_name = tool_name
        self.original_tokens = original_tokens
        self.compressed_text = compressed_text
        self.top_picks = top_picks
        self.key_numbers = key_numbers
        self.metadata = metadata or {}

    @property
    def compressed_tokens(self) -> int:
        try:
            import tiktoken
            enc = tiktoken.get_encoding("cl100k_base")
            return len(enc.encode(self.compressed_text))
        except Exception:
            return len(self.compressed_text.split())

    @property
    def compression_ratio(self) -> float:
        if self.original_tokens == 0:
            return 1.0
        return 1 - (self.compressed_tokens / self.original_tokens)

    def to_context_string(self) -> str:
        return self.compressed_text


# ─── Main Compressor ────────────────────────────────────────────────────────────

class ToolTraceCompressor:
    """
    Compresses tool outputs using tool-specific strategies.
    Each tool type has a custom compression handler.
    """

    def __init__(self):
        self.compression_stats: list[dict] = []

        # Map tool names to their compression handlers
        self.handlers = {
            "web_search": self._compress_web_search,
            "places_search": self._compress_places_search,
            "weather_fetch": self._compress_weather,
            "budget_tracker": self._compress_budget,
            "flight_search": self._compress_flight_search,
            "hotel_search": self._compress_hotel_search,
        }

    def compress(self, tool_name: str, raw_result: Any, query_context: str = "") -> CompressedToolResult:
        """
        Main compression entry point.
        Routes to appropriate handler based on tool name.
        """
        # Count original tokens
        raw_text = json.dumps(raw_result) if not isinstance(raw_result, str) else raw_result
        original_tokens = self._count_tokens(raw_text)

        # Skip compression if already small
        if original_tokens <= config.TOOL_SUMMARY_TARGET:
            return CompressedToolResult(
                tool_name=tool_name,
                original_tokens=original_tokens,
                compressed_text=raw_text,
                top_picks=[],
                key_numbers={}
            )

        # Route to handler
        handler = self.handlers.get(tool_name, self._compress_generic)
        result = handler(tool_name, raw_result, query_context)

        # Log compression stats
        self.compression_stats.append({
            "tool": tool_name,
            "original_tokens": original_tokens,
            "compressed_tokens": result.compressed_tokens,
            "ratio": result.compression_ratio
        })

        console.print(
            f"  [cyan]🔧 Compressed:[/cyan] {tool_name}: "
            f"{original_tokens} → {result.compressed_tokens} tokens "
            f"({result.compression_ratio:.0%} reduction)"
        )

        return result

    # ── Tool-Specific Handlers ─────────────────────────────────────────────────

    def _compress_web_search(self, tool_name: str, raw: Any, context: str) -> CompressedToolResult:
        """Compress web search results - keep top 3 results with key info."""
        if isinstance(raw, dict):
            results = raw.get("results", raw.get("items", [raw]))
        elif isinstance(raw, list):
            results = raw
        else:
            results = [{"title": "Search Result", "snippet": str(raw)}]

        original_tokens = self._count_tokens(json.dumps(raw))
        top_picks = []
        key_numbers = {}

        # Extract top 3 most relevant results
        compressed_parts = [f"[Web Search Results for: {context[:50]}]"]

        for i, result in enumerate(results[:3]):
            if isinstance(result, dict):
                title = result.get("title", result.get("name", f"Result {i+1}"))
                snippet = result.get("snippet", result.get("description", result.get("content", "")))
                url = result.get("url", result.get("link", ""))
                price = result.get("price", result.get("cost", ""))

                entry = f"{i+1}. {title}"
                if price:
                    entry += f" | Price: {price}"
                    key_numbers[f"price_{i}"] = price
                if snippet:
                    entry += f"\n   {snippet[:200]}"
                if url:
                    entry += f"\n   Source: {url[:80]}"

                compressed_parts.append(entry)
                top_picks.append({"title": title, "price": price, "snippet": snippet[:100]})
            else:
                compressed_parts.append(f"{i+1}. {str(result)[:200]}")

        if len(results) > 3:
            compressed_parts.append(f"... and {len(results) - 3} more results available")

        compressed_text = "\n".join(compressed_parts)

        return CompressedToolResult(
            tool_name=tool_name,
            original_tokens=original_tokens,
            compressed_text=compressed_text,
            top_picks=top_picks,
            key_numbers=key_numbers
        )

    def _compress_places_search(self, tool_name: str, raw: Any, context: str) -> CompressedToolResult:
        """Compress places/hotels/restaurants - extract name, rating, price, highlights."""
        if isinstance(raw, dict):
            places = raw.get("places", raw.get("results", raw.get("items", [raw])))
        elif isinstance(raw, list):
            places = raw
        else:
            places = [{"name": "Place", "description": str(raw)}]

        original_tokens = self._count_tokens(json.dumps(raw))
        top_picks = []
        key_numbers = {}

        compressed_parts = [f"[Places Search: {context[:50]}]"]

        for i, place in enumerate(places[:4]):  # Top 4 places
            if isinstance(place, dict):
                name = place.get("name", f"Place {i+1}")
                rating = place.get("rating", place.get("stars", "N/A"))
                price = place.get("price", place.get("price_per_night", place.get("price_range", "")))
                address = place.get("address", place.get("location", ""))
                highlights = place.get("highlights", place.get("amenities", place.get("cuisine", "")))
                desc = place.get("description", "")[:100]

                entry = f"{i+1}. {name}"
                if rating:
                    entry += f" | ⭐ {rating}"
                if price:
                    entry += f" | 💰 {price}"
                    if isinstance(price, (int, float)):
                        key_numbers[f"{name}_price"] = price
                if address:
                    entry += f" | 📍 {address[:50]}"
                if highlights:
                    if isinstance(highlights, list):
                        entry += f"\n   ✓ {', '.join(highlights[:3])}"
                    else:
                        entry += f"\n   ✓ {str(highlights)[:100]}"
                if desc:
                    entry += f"\n   {desc}"

                compressed_parts.append(entry)
                top_picks.append({
                    "name": name,
                    "rating": rating,
                    "price": price,
                    "address": address
                })

        if isinstance(places, list) and len(places) > 4:
            compressed_parts.append(f"... and {len(places) - 4} more options")

        compressed_text = "\n".join(compressed_parts)

        return CompressedToolResult(
            tool_name=tool_name,
            original_tokens=original_tokens,
            compressed_text=compressed_text,
            top_picks=top_picks,
            key_numbers=key_numbers
        )

    def _compress_weather(self, tool_name: str, raw: Any, context: str) -> CompressedToolResult:
        """Compress weather - keep daily summary, packing recommendations."""
        if isinstance(raw, dict):
            forecasts = raw.get("forecast", raw.get("daily", raw.get("days", [raw])))
            city = raw.get("city", raw.get("location", context))
        elif isinstance(raw, list):
            forecasts = raw
            city = context
        else:
            forecasts = [raw]
            city = context

        original_tokens = self._count_tokens(json.dumps(raw))
        top_picks = []
        key_numbers = {}

        compressed_parts = [f"[Weather Forecast: {city}]"]

        # Keep 5-day summary maximum
        for day_data in forecasts[:5]:
            if isinstance(day_data, dict):
                date = day_data.get("date", day_data.get("day", ""))
                high = day_data.get("high", day_data.get("max_temp", day_data.get("temp_high", "")))
                low = day_data.get("low", day_data.get("min_temp", day_data.get("temp_low", "")))
                condition = day_data.get("condition", day_data.get("description", day_data.get("summary", "")))
                rain = day_data.get("rain_chance", day_data.get("precipitation", ""))

                entry = f"• {date}: {condition}"
                if high and low:
                    entry += f" | {low}°-{high}°"
                elif high:
                    entry += f" | High: {high}°"
                if rain:
                    entry += f" | Rain: {rain}%"

                compressed_parts.append(entry)
                top_picks.append({"date": date, "condition": str(condition)})

        # Add packing recommendation
        all_conditions = " ".join([str(f.get("condition", "")) for f in forecasts[:5] if isinstance(f, dict)])
        packing = self._get_packing_recommendation(all_conditions)
        if packing:
            compressed_parts.append(f"📦 Packing: {packing}")

        compressed_text = "\n".join(compressed_parts)

        return CompressedToolResult(
            tool_name=tool_name,
            original_tokens=original_tokens,
            compressed_text=compressed_text,
            top_picks=top_picks,
            key_numbers=key_numbers
        )

    def _compress_budget(self, tool_name: str, raw: Any, context: str) -> CompressedToolResult:
        """Budget tracker - always keep full accuracy."""
        original_tokens = self._count_tokens(json.dumps(raw) if not isinstance(raw, str) else raw)

        if isinstance(raw, dict):
            total = raw.get("total_budget", raw.get("budget", 0))
            spent = raw.get("spent", raw.get("total_spent", 0))
            remaining = raw.get("remaining", total - spent if total else 0)
            entries = raw.get("entries", raw.get("breakdown", []))

            lines = [
                f"[Budget Status]",
                f"Total: ${total:,.0f} | Spent: ${spent:,.0f} | Remaining: ${remaining:,.0f}",
                f"Utilization: {(spent/total*100):.1f}%" if total else ""
            ]

            if entries:
                lines.append("Breakdown:")
                for entry in entries:
                    if isinstance(entry, dict):
                        cat = entry.get("category", "")
                        amt = entry.get("amount", 0)
                        lines.append(f"  - {cat}: ${amt:,.0f}")

            compressed_text = "\n".join(l for l in lines if l)
        else:
            compressed_text = str(raw)

        return CompressedToolResult(
            tool_name=tool_name,
            original_tokens=original_tokens,
            compressed_text=compressed_text,
            top_picks=[],
            key_numbers={"remaining": remaining if isinstance(raw, dict) else 0}
        )

    def _compress_flight_search(self, tool_name: str, raw: Any, context: str) -> CompressedToolResult:
        """Compress flight search - keep top 3 by price/duration."""
        if isinstance(raw, dict):
            flights = raw.get("flights", raw.get("results", [raw]))
        elif isinstance(raw, list):
            flights = raw
        else:
            flights = [raw]

        original_tokens = self._count_tokens(json.dumps(raw))
        top_picks = []
        key_numbers = {}

        compressed_parts = [f"[Flight Search: {context[:60]}]"]

        # Sort by price if available
        if flights and isinstance(flights[0], dict) and "price" in flights[0]:
            try:
                flights = sorted(flights, key=lambda x: float(str(x.get("price", 9999)).replace("$", "").replace(",", "")))
            except Exception:
                pass

        for i, flight in enumerate(flights[:3]):
            if isinstance(flight, dict):
                airline = flight.get("airline", flight.get("carrier", f"Flight {i+1}"))
                price = flight.get("price", flight.get("cost", ""))
                departure = flight.get("departure", flight.get("depart_time", ""))
                arrival = flight.get("arrival", flight.get("arrive_time", ""))
                duration = flight.get("duration", "")
                stops = flight.get("stops", flight.get("layovers", "direct"))

                entry = f"{i+1}. {airline}"
                if price:
                    entry += f" | 💰 {price}"
                    try:
                        key_numbers[f"flight_{i}_price"] = float(str(price).replace("$", "").replace(",", ""))
                    except Exception:
                        pass
                if departure and arrival:
                    entry += f" | {departure} → {arrival}"
                if duration:
                    entry += f" | ⏱ {duration}"
                if stops:
                    entry += f" | {'✈ Direct' if stops in ['direct', 0, '0'] else f'🔄 {stops} stop(s)'}"

                compressed_parts.append(entry)
                top_picks.append({"airline": airline, "price": str(price)})

        if len(flights) > 3:
            compressed_parts.append(f"... {len(flights) - 3} more options available")

        return CompressedToolResult(
            tool_name=tool_name,
            original_tokens=original_tokens,
            compressed_text="\n".join(compressed_parts),
            top_picks=top_picks,
            key_numbers=key_numbers
        )

    def _compress_hotel_search(self, tool_name: str, raw: Any, context: str) -> CompressedToolResult:
        """Compress hotel search - same as places but with nightly rate focus."""
        return self._compress_places_search(tool_name, raw, context)

    def _compress_generic(self, tool_name: str, raw: Any, context: str) -> CompressedToolResult:
        """Generic fallback compressor - truncate to target tokens."""
        raw_text = json.dumps(raw, indent=2) if not isinstance(raw, str) else raw
        original_tokens = self._count_tokens(raw_text)

        # Truncate to target
        words = raw_text.split()
        target_words = config.TOOL_SUMMARY_TARGET * 3 // 4
        if len(words) > target_words:
            compressed_text = " ".join(words[:target_words]) + f"\n... [{len(words) - target_words} words truncated from {tool_name} output]"
        else:
            compressed_text = raw_text

        return CompressedToolResult(
            tool_name=tool_name,
            original_tokens=original_tokens,
            compressed_text=compressed_text,
            top_picks=[],
            key_numbers={}
        )

    # ── Utilities ──────────────────────────────────────────────────────────────

    def _get_packing_recommendation(self, conditions: str) -> str:
        conditions_lower = conditions.lower()
        items = []
        if any(w in conditions_lower for w in ["rain", "storm", "shower", "wet"]):
            items.append("umbrella/raincoat")
        if any(w in conditions_lower for w in ["cold", "snow", "freezing", "chilly"]):
            items.append("warm layers/jacket")
        if any(w in conditions_lower for w in ["hot", "sunny", "humid", "warm"]):
            items.append("sunscreen/light clothing")
        if any(w in conditions_lower for w in ["wind", "breeze"]):
            items.append("windbreaker")
        return ", ".join(items) if items else "Standard travel attire"

    def _count_tokens(self, text: str) -> int:
        try:
            import tiktoken
            enc = tiktoken.get_encoding("cl100k_base")
            return len(enc.encode(str(text)))
        except Exception:
            return len(str(text).split())

    def get_compression_stats(self) -> dict:
        """Return overall compression statistics."""
        if not self.compression_stats:
            return {"total_calls": 0, "avg_reduction": 0, "tokens_saved": 0}

        total_original = sum(s["original_tokens"] for s in self.compression_stats)
        total_compressed = sum(s["compressed_tokens"] for s in self.compression_stats)
        avg_ratio = sum(s["ratio"] for s in self.compression_stats) / len(self.compression_stats)

        return {
            "total_calls": len(self.compression_stats),
            "total_original_tokens": total_original,
            "total_compressed_tokens": total_compressed,
            "tokens_saved": total_original - total_compressed,
            "avg_compression_ratio": avg_ratio,
            "per_tool": self.compression_stats
        }