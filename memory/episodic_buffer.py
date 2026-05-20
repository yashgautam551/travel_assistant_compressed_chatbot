"""
Episodic Buffer Module
======================
Maintains the sliding window of recent conversation turns.
Acts as "working memory" - raw recent interactions before compression.

Key features:
- Fixed-size buffer (default: last 8 turns)
- Automatic summarization when buffer gets full
- Token counting for precise context management
- Priority tagging for important turns (user corrections, tool results)
"""

import json
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
import tiktoken
from rich.console import Console

console = Console()


class ConversationTurn(BaseModel):
    """A single turn in the conversation."""
    turn_number: int
    role: str  # "user" or "assistant" or "tool"
    content: str
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())
    token_count: int = 0
    is_important: bool = False  # User corrections, key decisions
    is_tool_result: bool = False
    tool_name: Optional[str] = None
    compressed: bool = False  # If this turn was summarized/compressed
    original_content: Optional[str] = None  # Keep original if compressed

    def __post_init__(self):
        if self.token_count == 0:
            self.token_count = count_tokens(self.content)


def count_tokens(text: str, model: str = "gpt-4") -> int:
    """Count tokens in text."""
    try:
        encoding = tiktoken.encoding_for_model(model)
    except KeyError:
        encoding = tiktoken.get_encoding("cl100k_base")
    return len(encoding.encode(text))


class EpisodicBuffer:
    """
    Sliding window buffer for recent conversation.
    When full, compresses oldest turns into summaries.
    """

    def __init__(self, max_turns: int = 8, max_tokens_per_turn: int = 1500):
        self.max_turns = max_turns
        self.max_tokens_per_turn = max_tokens_per_turn
        self.turns: list[ConversationTurn] = []
        self.current_turn_number = 0
        self.summaries: list[str] = []  # Compressed old turns

    def add_user_message(self, content: str, mark_important: bool = False) -> ConversationTurn:
        """Add user message to buffer."""
        self.current_turn_number += 1
        turn = ConversationTurn(
            turn_number=self.current_turn_number,
            role="user",
            content=content,
            is_important=mark_important
        )
        self._add_turn(turn)
        return turn

    def add_assistant_message(self, content: str) -> ConversationTurn:
        """Add assistant response to buffer."""
        self.current_turn_number += 1
        turn = ConversationTurn(
            turn_number=self.current_turn_number,
            role="assistant",
            content=content
        )
        self._add_turn(turn)
        return turn

    def add_tool_result(self, tool_name: str, content: str) -> ConversationTurn:
        """Add tool execution result."""
        self.current_turn_number += 1

        # Compress tool results immediately if too long
        original_content = content
        compressed = False

        if count_tokens(content) > self.max_tokens_per_turn:
            content = self._compress_tool_output(tool_name, content)
            compressed = True

        turn = ConversationTurn(
            turn_number=self.current_turn_number,
            role="tool",
            content=content,
            is_tool_result=True,
            tool_name=tool_name,
            compressed=compressed,
            original_content=original_content if compressed else None
        )
        self._add_turn(turn)
        return turn

    def _compress_tool_output(self, tool_name: str, content: str) -> str:
        """Compress verbose tool output."""
        lines = content.split('\n')
        if len(lines) > 10:
            # Keep first 5 and last 3 lines, indicate truncation
            compressed = '\n'.join(lines[:5]) + f"\n... [{len(lines)-8} lines truncated] ...\n" + '\n'.join(lines[-3:])
            return f"[{tool_name} result - compressed]: {compressed}"
        return content

    def _add_turn(self, turn: ConversationTurn):
        """Add turn and manage buffer size."""
        self.turns.append(turn)

        # If buffer exceeds max_turns, compress oldest
        if len(self.turns) > self.max_turns:
            self._compress_oldest_turn()

    def _compress_oldest_turn(self):
        """Move oldest turn to summary, keep essence."""
        if not self.turns:
            return

        oldest = self.turns.pop(0)

        # Don't compress if it's important - move to structured memory instead
        if oldest.is_important:
            self.summaries.append(f"[Turn {oldest.turn_number}] IMPORTANT: {oldest.content[:200]}...")
        elif oldest.is_tool_result:
            # Tool results get ultra-compressed
            self.summaries.append(f"[Turn {oldest.turn_number}] Tool '{oldest.tool_name}' executed")
        else:
            # Regular turn - brief summary
            content = oldest.content[:150] + "..." if len(oldest.content) > 150 else oldest.content
            self.summaries.append(f"[Turn {oldest.turn_number}] {oldest.role}: {content}")

    def mark_last_turn_important(self, reason: str = ""):
        """Mark the last turn as important (user correction, key decision)."""
        if self.turns:
            self.turns[-1].is_important = True
            console.print(f"  [yellow]📌 Marked turn {self.turns[-1].turn_number} as important[/yellow] {reason}")

    def get_recent_context(self, max_tokens: int = 3000) -> str:
        """
        Get recent conversation formatted for LLM context.
        Returns most recent turns up to token limit.
        """
        context_parts = []

        # First add summaries of older turns if any
        if self.summaries:
            context_parts.append("=== Previous Conversation Summary ===")
            context_parts.extend(self.summaries[-3:])  # Last 3 summaries
            context_parts.append("=== Recent Conversation ===")

        # Add recent turns
        total_tokens = 0
        recent_turns = []

        for turn in reversed(self.turns):
            turn_text = f"{turn.role.upper()}: {turn.content}"
            turn_tokens = count_tokens(turn_text)

            if total_tokens + turn_tokens > max_tokens:
                break

            recent_turns.insert(0, turn_text)
            total_tokens += turn_tokens

        context_parts.extend(recent_turns)
        return "\n\n".join(context_parts)

    def get_turn_count(self) -> int:
        return len(self.turns)

    def get_total_tokens(self) -> int:
        return sum(t.token_count for t in self.turns)

    def clear(self):
        """Clear buffer (e.g., user wants fresh start)."""
        self.turns = []
        self.summaries = []
        console.print("  [yellow]🗑 Episodic buffer cleared[/yellow]")

    def to_dict(self) -> dict:
        return {
            "turns": [t.model_dump() for t in self.turns],
            "summaries": self.summaries,
            "current_turn_number": self.current_turn_number,
            "max_turns": self.max_turns
        }