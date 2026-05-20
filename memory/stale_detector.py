"""
Stale Context Detector
======================
Detects when user wants to invalidate previous information.
Uses keyword matching + LLM-based intent classification.

Critical for the "The Pivot" test case - when user says
"Actually, scratch Bali entirely" we need to detect and
invalidate all Bali-related context.
"""

import re
from typing import List, Tuple
from rich.console import Console
import config

console = Console()


class StaleContextDetector:
    """
    Detects invalidation intents and identifies what to forget.
    """

    INVALIDATION_PATTERNS = [
        r"scratch\s+(?:that|this)",
        r"forget\s+(?:about\s+)?(.+)",
        r"actually[,\s]+(.+)",
        r"instead[,\s]+(.+)",
        r"cancel\s+(?:the\s+)?(.+)",
        r"change\s+(?:my\s+)?(?:mind|the\s+(.+))",
        r"never\s+mind",
        r"ignore\s+(?:what\s+I\s+said\s+about\s+)?(.+)",
        r"not\s+anymore",
        r"switch\s+to\s+(.+)",
        r"let['']s\s+do\s+(.+)\s+instead",
        r"scrap\s+(?:that|this)",
        r"drop\s+(?:the\s+)?(.+)",
        r"remove\s+(?:the\s+)?(.+)",
        r"clear\s+(?:the\s+)?(.+)",
    ]

    def __init__(self):
        self.recent_invalidations: List[dict] = []

    def detect_invalidation(self, user_message: str, turn: int) -> Tuple[bool, List[str], str]:
        """
        Analyze user message for invalidation intent.
        Returns: (is_invalidation, items_to_forget, reason)
        """
        message_lower = user_message.lower()

        # Check for explicit invalidation keywords
        is_invalidation = any(
            keyword in message_lower
            for keyword in config.STALE_INVALIDATION_KEYWORDS
        )

        if not is_invalidation:
            return False, [], ""

        # Extract what to forget using patterns
        items_to_forget = []
        for pattern in self.INVALIDATION_PATTERNS:
            matches = re.finditer(pattern, message_lower, re.IGNORECASE)
            for match in matches:
                # Extract captured groups (the thing to forget)
                if match.groups():
                    items_to_forget.extend([g.strip() for g in match.groups() if g])

        # If no specific item captured, mark whole recent context as stale
        if not items_to_forget:
            items_to_forget = ["recent_plan"]

        reason = f"User indicated change of mind at turn {turn}"

        self.recent_invalidations.append({
            "turn": turn,
            "message": user_message,
            "items": items_to_forget,
            "timestamp": turn
        })

        console.print(f"  [red]🗑 Stale Detector:[/red] Invalidation detected - forgetting: {items_to_forget}")
        return True, items_to_forget, reason

    def should_invalidate_destination(self, message: str, current_destinations: List[str]) -> List[str]:
        """Check if user is cancelling specific destinations."""
        to_remove = []
        message_lower = message.lower()

        for dest in current_destinations:
            if dest.lower() in message_lower and any(word in message_lower for word in ["scratch", "cancel", "drop", "remove", "forget", "instead"]):
                to_remove.append(dest)

        return to_remove

    def get_invalidated_domains(self, turn_window: int = 5) -> List[str]:
        """Get list of recently invalidated topics."""
        recent = [inv for inv in self.recent_invalidations if inv["turn"] >= turn_window]
        domains = []
        for inv in recent:
            domains.extend(inv["items"])
        return list(set(domains))

    def is_stale_reference(self, content: str, turn_age: int) -> bool:
        """
        Check if content references things that were recently invalidated.
        """
        if turn_age < 3:  # Recent content is never stale
            return False

        invalidated = self.get_invalidated_domains()
        content_lower = content.lower()

        for item in invalidated:
            if item.lower() in content_lower and item != "recent_plan":
                return True
        return False