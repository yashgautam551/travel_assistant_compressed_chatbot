"""
Structured Memory Module
========================
Stores and manages critical facts extracted from conversation:
- User preferences (dietary restrictions, budget, travel style)
- Trip constraints (dates, cities, must-haves)
- Budget tracking (spent vs remaining)
- Invalidated/stale facts (things user changed their mind about)

This is the CORE of context compression - instead of keeping raw
conversation history, we extract and store structured facts.
"""

import json
import time
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field
from rich.console import Console
from rich.table import Table

console = Console()


# ─── Data Models ───────────────────────────────────────────────────────────────

class Preference(BaseModel):
    """A single user preference or constraint."""
    key: str                          # e.g. "dietary_restriction", "budget"
    value: Any                        # e.g. "shellfish allergy", 3000
    category: str                     # e.g. "health", "finance", "style"
    confidence: float = 1.0           # How confident we are this is still valid
    turn_stated: int = 0              # Which conversation turn this was stated
    turn_updated: int = 0             # Last time this was updated
    is_active: bool = True            # False = user overrode/cancelled this
    source_text: str = ""             # Original text that stated this fact
    importance: str = "high"          # "critical", "high", "medium", "low"


class BudgetEntry(BaseModel):
    """Tracks a single spend event."""
    category: str                     # "flights", "hotels", "food", etc.
    amount: float
    description: str
    turn: int
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())


class TripPlan(BaseModel):
    """Core trip structure."""
    destinations: list[str] = []
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    duration_days: Optional[int] = None
    travelers: int = 1
    trip_style: Optional[str] = None  # "relaxing", "adventure", "cultural"
    is_finalized: bool = False


class StructuredMemory(BaseModel):
    """
    The complete structured memory store.
    This replaces raw conversation history with organized facts.
    """
    # Core trip info
    trip: TripPlan = Field(default_factory=TripPlan)

    # User preferences - keyed by preference category
    preferences: dict[str, Preference] = {}

    # Budget tracking
    total_budget: Optional[float] = None
    budget_entries: list[BudgetEntry] = []
    currency: str = "USD"

    # Critical constraints (allergies, medical, mobility)
    critical_constraints: list[str] = []

    # Items explicitly cancelled/overridden by user
    invalidated_items: list[dict] = []

    # Booked/confirmed items
    confirmed_bookings: list[dict] = []

    # Pending decisions user hasn't resolved
    open_questions: list[str] = []

    # Session metadata
    turn_count: int = 0
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    last_updated: str = Field(default_factory=lambda: datetime.now().isoformat())

    # Compression stats
    facts_extracted: int = 0
    facts_invalidated: int = 0

    @property
    def budget_spent(self) -> float:
        return sum(e.amount for e in self.budget_entries)

    @property
    def budget_remaining(self) -> float:
        if self.total_budget is None:
            return float('inf')
        return self.total_budget - self.budget_spent

    @property
    def budget_utilization_pct(self) -> float:
        if self.total_budget is None or self.total_budget == 0:
            return 0.0
        return (self.budget_spent / self.total_budget) * 100


# ─── Memory Manager ────────────────────────────────────────────────────────────

class StructuredMemoryManager:
    """
    Manages the structured memory store.
    Provides methods to:
    - Extract facts from conversation turns
    - Update/invalidate facts
    - Query relevant facts for context injection
    - Serialize/deserialize for persistence
    """

    def __init__(self):
        self.memory = StructuredMemory()
        self._change_log: list[dict] = []

    # ── Preference Management ──────────────────────────────────────────────────

    def set_preference(
        self,
        key: str,
        value: Any,
        category: str = "general",
        source_text: str = "",
        importance: str = "high",
        turn: int = 0
    ) -> None:
        """Store or update a user preference."""
        old_value = None
        if key in self.memory.preferences:
            old_value = self.memory.preferences[key].value

        pref = Preference(
            key=key,
            value=value,
            category=category,
            source_text=source_text,
            importance=importance,
            turn_stated=turn if key not in self.memory.preferences else self.memory.preferences[key].turn_stated,
            turn_updated=turn,
            is_active=True
        )
        self.memory.preferences[key] = pref
        self.memory.facts_extracted += 1
        self.memory.last_updated = datetime.now().isoformat()

        # Log the change
        self._change_log.append({
            "action": "SET_PREFERENCE",
            "key": key,
            "old_value": old_value,
            "new_value": value,
            "turn": turn,
            "timestamp": datetime.now().isoformat()
        })

        console.print(f"  [green]✓ Memory:[/green] Stored preference: {key} = {value}")

    def invalidate_preference(self, key: str, reason: str = "", turn: int = 0) -> bool:
        """Mark a preference as no longer valid."""
        if key in self.memory.preferences:
            self.memory.preferences[key].is_active = False
            self.memory.preferences[key].confidence = 0.0
            self.memory.facts_invalidated += 1

            self.memory.invalidated_items.append({
                "type": "preference",
                "key": key,
                "value": self.memory.preferences[key].value,
                "reason": reason,
                "turn": turn
            })
            console.print(f"  [yellow]⚡ Memory:[/yellow] Invalidated preference: {key} (reason: {reason})")
            return True
        return False

    def add_critical_constraint(self, constraint: str, turn: int = 0) -> None:
        """Add a critical constraint (allergy, medical need, hard limit)."""
        if constraint not in self.memory.critical_constraints:
            self.memory.critical_constraints.append(constraint)
            self.memory.facts_extracted += 1
            console.print(f"  [red]⚠ Memory:[/red] Critical constraint added: {constraint}")

    # ── Budget Management ──────────────────────────────────────────────────────

    def set_total_budget(self, amount: float, currency: str = "USD", turn: int = 0) -> None:
        """Set the user's total budget."""
        self.memory.total_budget = amount
        self.memory.currency = currency
        self.set_preference(
            key="total_budget",
            value=amount,
            category="finance",
            importance="critical",
            turn=turn
        )
        console.print(f"  [cyan]💰 Budget:[/cyan] Total budget set to {currency} {amount:,.0f}")

    def add_spend(
        self,
        category: str,
        amount: float,
        description: str,
        turn: int = 0
    ) -> dict:
        """Record a spend event and return budget status."""
        entry = BudgetEntry(
            category=category,
            amount=amount,
            description=description,
            turn=turn
        )
        self.memory.budget_entries.append(entry)

        status = {
            "spent": self.memory.budget_spent,
            "remaining": self.memory.budget_remaining,
            "utilization_pct": self.memory.budget_utilization_pct,
            "over_budget": self.memory.budget_remaining < 0
        }

        color = "red" if status["over_budget"] else "green"
        console.print(
            f"  [{color}]💸 Budget:[/{color}] Spent {amount:,.0f} on {category}. "
            f"Remaining: {status['remaining']:,.0f} / {self.memory.total_budget or '?'}"
        )
        return status

    # ── Trip Management ────────────────────────────────────────────────────────

    def update_trip(self, **kwargs) -> None:
        """Update trip plan fields."""
        for key, value in kwargs.items():
            if hasattr(self.memory.trip, key):
                setattr(self.memory.trip, key, value)
                console.print(f"  [blue]✈ Trip:[/blue] {key} = {value}")

    def add_destination(self, city: str) -> None:
        """Add a city to the trip."""
        if city not in self.memory.trip.destinations:
            self.memory.trip.destinations.append(city)
            console.print(f"  [blue]📍 Trip:[/blue] Added destination: {city}")

    def clear_destinations(self, reason: str = "") -> None:
        """Clear all destinations (user pivoted trip)."""
        old = self.memory.trip.destinations.copy()
        self.memory.invalidated_items.append({
            "type": "destinations",
            "value": old,
            "reason": reason
        })
        self.memory.trip.destinations = []
        self.memory.facts_invalidated += len(old)
        console.print(f"  [yellow]🔄 Trip:[/yellow] Cleared destinations: {old} -> (reason: {reason})")

    # ── Booking Management ─────────────────────────────────────────────────────

    def add_booking(self, booking_type: str, details: dict, turn: int = 0) -> None:
        """Record a confirmed booking."""
        self.memory.confirmed_bookings.append({
            "type": booking_type,
            "details": details,
            "turn": turn,
            "timestamp": datetime.now().isoformat()
        })
        console.print(f"  [green]✅ Booked:[/green] {booking_type} - {details.get('name', details)}")

    # ── Query Methods ──────────────────────────────────────────────────────────

    def get_active_preferences(self, category: Optional[str] = None) -> dict[str, Preference]:
        """Get all active (non-invalidated) preferences."""
        active = {k: v for k, v in self.memory.preferences.items() if v.is_active}
        if category:
            active = {k: v for k, v in active.items() if v.category == category}
        return active

    def get_critical_facts(self) -> str:
        """
        Generate a compact string of critical facts for context injection.
        This is what gets injected into the compressed context.
        """
        facts = []

        # Trip basics
        if self.memory.trip.destinations:
            facts.append(f"DESTINATIONS: {', '.join(self.memory.trip.destinations)}")
        if self.memory.trip.duration_days:
            facts.append(f"DURATION: {self.memory.trip.duration_days} days")
        if self.memory.trip.travelers > 1:
            facts.append(f"TRAVELERS: {self.memory.trip.travelers}")

        # Budget
        if self.memory.total_budget:
            facts.append(
                f"BUDGET: {self.memory.currency} {self.memory.total_budget:,.0f} total | "
                f"Spent: {self.memory.budget_spent:,.0f} | "
                f"Remaining: {self.memory.budget_remaining:,.0f}"
            )

        # Critical constraints (ALWAYS first in context)
        for constraint in self.memory.critical_constraints:
            facts.append(f"⚠️ CRITICAL CONSTRAINT: {constraint}")

        # Active preferences by importance
        for importance in ["critical", "high", "medium"]:
            prefs = {
                k: v for k, v in self.get_active_preferences().items()
                if v.importance == importance
            }
            for key, pref in prefs.items():
                facts.append(f"PREFERENCE [{importance.upper()}] {key}: {pref.value}")

        # Invalidated items (things to NOT suggest)
        if self.memory.invalidated_items:
            invalid_summary = []
            for item in self.memory.invalidated_items[-5:]:  # Last 5 invalidations
                if item["type"] == "destinations":
                    invalid_summary.append(f"CANCELLED destination: {item['value']}")
                elif item["type"] == "preference":
                    invalid_summary.append(f"OVERRIDDEN: {item['key']} was {item['value']}")
            if invalid_summary:
                facts.append("INVALIDATED (DO NOT USE): " + " | ".join(invalid_summary))

        # Confirmed bookings summary
        if self.memory.confirmed_bookings:
            booking_summary = []
            for b in self.memory.confirmed_bookings:
                name = b["details"].get("name", b["type"])
                cost = b["details"].get("cost", "")
                booking_summary.append(f"{b['type']}: {name}" + (f" (${cost})" if cost else ""))
            facts.append("CONFIRMED BOOKINGS: " + " | ".join(booking_summary))

        return "\n".join(facts)

    def get_budget_summary(self) -> str:
        """Get a formatted budget summary."""
        if self.memory.total_budget is None:
            return "No budget set."

        lines = [
            f"Total Budget: {self.memory.currency} {self.memory.total_budget:,.0f}",
            f"Total Spent:  {self.memory.currency} {self.memory.budget_spent:,.0f} ({self.memory.budget_utilization_pct:.1f}%)",
            f"Remaining:    {self.memory.currency} {self.memory.budget_remaining:,.0f}",
        ]
        if self.memory.budget_entries:
            lines.append("Breakdown:")
            for entry in self.memory.budget_entries:
                lines.append(f"  - {entry.category}: {self.memory.currency} {entry.amount:,.0f} ({entry.description})")

        return "\n".join(lines)

    # ── Serialization ──────────────────────────────────────────────────────────

    def to_dict(self) -> dict:
        return self.memory.model_dump()

    def from_dict(self, data: dict) -> None:
        self.memory = StructuredMemory(**data)

    def save(self, path: str) -> None:
        """Persist memory to disk."""
        with open(path, 'w') as f:
            json.dump(self.to_dict(), f, indent=2, default=str)
        console.print(f"  [dim]💾 Memory saved to {path}[/dim]")

    def load(self, path: str) -> bool:
        """Load memory from disk."""
        try:
            with open(path, 'r') as f:
                data = json.load(f)
            self.from_dict(data)
            console.print(f"  [dim]📂 Memory loaded from {path}[/dim]")
            return True
        except FileNotFoundError:
            return False
        except Exception as e:
            console.print(f"  [red]Memory load error: {e}[/red]")
            return False

    # ── Display ────────────────────────────────────────────────────────────────

    def display_memory_table(self) -> None:
        """Print a rich table of current memory state."""
        table = Table(title="📋 Structured Memory State", show_header=True, header_style="bold cyan")
        table.add_column("Category", style="cyan", width=20)
        table.add_column("Key", style="white", width=25)
        table.add_column("Value", style="green", width=35)
        table.add_column("Status", style="yellow", width=10)

        # Trip info
        if self.memory.trip.destinations:
            table.add_row("Trip", "Destinations", ", ".join(self.memory.trip.destinations), "✅ Active")
        if self.memory.trip.duration_days:
            table.add_row("Trip", "Duration", f"{self.memory.trip.duration_days} days", "✅ Active")

        # Budget
        if self.memory.total_budget:
            table.add_row(
                "Budget",
                "Total / Spent / Left",
                f"{self.memory.total_budget:,.0f} / {self.memory.budget_spent:,.0f} / {self.memory.budget_remaining:,.0f}",
                "✅ Active"
            )

        # Constraints
        for c in self.memory.critical_constraints:
            table.add_row("⚠️ CRITICAL", "Constraint", c, "🔴 Must Follow")

        # Preferences
        for key, pref in self.memory.preferences.items():
            status = "✅ Active" if pref.is_active else "❌ Invalid"
            table.add_row("Preference", key, str(pref.value), status)

        console.print(table)

    def get_compression_stats(self) -> dict:
        """Return stats about compression effectiveness."""
        return {
            "facts_stored": len(self.memory.preferences) + len(self.memory.critical_constraints),
            "facts_extracted": self.memory.facts_extracted,
            "facts_invalidated": self.memory.facts_invalidated,
            "budget_entries": len(self.memory.budget_entries),
            "confirmed_bookings": len(self.memory.confirmed_bookings),
            "invalidated_items": len(self.memory.invalidated_items),
            "critical_constraints": len(self.memory.critical_constraints),
        }