"""
Travel Agent - Main Agent Brain (Updated)
==========================================
Now includes:
- Real web search integration
- Input validation & edge case handling
- Hardened error recovery
- General purpose query handling
- Rate limit recovery
- Hybrid data (web + local fallback)
- Smart tool usage (skip tools for simple greetings)
"""

import json
import re
import time
import os
from typing import Optional
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule

import config
from memory.structured_memory import StructuredMemoryManager
from memory.episodic_buffer import EpisodicBuffer
from memory.stale_detector import StaleContextDetector
from compression.tool_trace_compressor import ToolTraceCompressor
from compression.context_assembler import ContextAssembler
from compression.semantic_retriever import SemanticRetriever
from agent.input_validator import InputValidator

console = Console()

# ── Tool Selection (Web vs Local) ─────────────────────────────────────────────

USE_REAL_WEB = os.getenv("USE_REAL_WEB", "true").lower() == "true"

if USE_REAL_WEB:
    try:
        from agent.web_tools import (
            WEB_TOOL_DEFINITIONS as TOOL_DEFINITIONS,
            execute_web_tool as execute_tool
        )
        console.print("  [green]✓ Real web search enabled[/green]")
    except ImportError as e:
        console.print(f"  [yellow]Web tools unavailable: {e}[/yellow]")
        from agent.tools import TOOL_DEFINITIONS, execute_tool
else:
    from agent.tools import TOOL_DEFINITIONS, execute_tool
    console.print("  [dim]Using local rule-based tools[/dim]")


# ─── System Prompt ────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are an expert AI travel concierge helping users plan
trips anywhere in the world. You have real web search tools for flights,
hotels, restaurants, activities, weather and currency exchange.

CRITICAL RULES - NEVER VIOLATE:
1. ALWAYS remember and apply dietary restrictions / allergies stated earlier
2. ALWAYS track budget - warn when approaching or exceeding limits
3. NEVER recommend items conflicting with user constraints
4. When user changes plans - COMPLETELY abandon old plans, no leakage
5. Cross-reference information across the entire conversation
6. Proactively flag conflicts (e.g. "This conflicts with your shellfish allergy")
7. For relaxed trip styles, enforce activity limits the user stated
8. Always mention budget impact when recommending paid options
9. If user asks general questions, answer helpfully
10. Handle any destination worldwide
11. NEVER show raw function calls like <function=...> in responses
12. ALWAYS execute tools silently and show only the results to user
13. When user states budget in rupees, ALWAYS work in rupees throughout
14. If budget is stated as X lakhs, convert: 1 lakh = 100,000 rupees

RESPONSE STYLE:
- Be warm, conversational and genuinely helpful
- Use specific prices, ratings and practical details
- Flag warnings clearly with emojis
- Keep responses focused and actionable
- NEVER show XML or function call syntax to user
- Always show actual results not function placeholders"""


# ─── Simple Message Detector ──────────────────────────────────────────────────

SIMPLE_MESSAGE_WORDS = [
    "hii", "hi", "hello", "hey", "hlo", "greetings",
    "thanks", "thank you", "thankyou", "thx",
    "ok", "okay", "k", "fine", "sure", "great",
    "bye", "goodbye", "exit", "quit",
    "yes", "no", "yep", "nope", "yeah", "nah",
    "good", "nice", "cool", "wow", "amazing",
]


def _is_simple_message(message: str) -> bool:
    """
    Detect simple greetings/acknowledgements that
    do NOT need tool calls.
    Prevents 'Failed to call a function' errors.
    """
    msg_lower = message.lower().strip()
    words = msg_lower.split()

    # Very short messages
    if len(words) <= 3:
        if any(w in msg_lower for w in SIMPLE_MESSAGE_WORDS):
            return True

    # Pure greeting
    if msg_lower in SIMPLE_MESSAGE_WORDS:
        return True

    return False


# ─── Fact Extractor ───────────────────────────────────────────────────────────

class FactExtractor:
    """
    Extracts structured facts from user messages.
    Handles general purpose queries too.
    """

    BUDGET_PATTERNS = [
        # Lakh patterns (Indian budget) - check FIRST
        r'(\d+(?:\.\d+)?)\s*lakh(?:s)?\s*(?:rupees?|inr|rs)?',
        r'(\d+(?:\.\d+)?)\s*lac\s*(?:rupees?|inr|rs)?',
        # Dollar patterns
        r'\$\s*([0-9,]+(?:\.[0-9]+)?)\s*(?:total|budget|max|overall)?',
        r'budget\s+(?:is\s+|of\s+)?\$?\s*([0-9,]+)',
        r'max(?:imum)?\s+(?:budget\s+)?\$?\s*([0-9,]+)',
        r'spend\s+(?:up\s+to\s+)?\$?\s*([0-9,]+)',
        r'([0-9,]+)\s*(?:dollars?|usd)',
        # Rupee patterns
        r'rs\.?\s*([0-9,]+)|₹\s*([0-9,]+)',
        r'([0-9,]+)\s*(?:rupees?|inr)',
    ]

    DIETARY_KEYWORDS = {
        "shellfish": (
            "SHELLFISH ALLERGY - Never recommend shellfish, "
            "seafood markets, or dishes containing shellfish"
        ),
        "seafood": "SEAFOOD ALLERGY - Avoid all seafood dishes",
        "nut": "NUT ALLERGY - Avoid all nut-containing foods",
        "peanut": (
            "PEANUT ALLERGY - Strictly avoid peanuts "
            "and peanut products"
        ),
        "gluten": "GLUTEN FREE - No gluten-containing foods",
        "dairy": "DAIRY FREE - No dairy or lactose products",
        "vegetarian": "VEGETARIAN - No meat or fish dishes",
        "vegan": "VEGAN - No animal products whatsoever",
        "halal": "HALAL ONLY - Only halal certified food",
        "kosher": "KOSHER ONLY - Only kosher certified food",
        "lactose": "LACTOSE INTOLERANT - No dairy products",
        "veg": "VEGETARIAN - No meat or fish dishes",
    }

    STYLE_PATTERNS = {
        "relaxing": [
            r'relax', r'laid.back', r'slow', r'peaceful',
            r'chill', r'no\s+rush', r'easy.going', r'leisurely'
        ],
        "adventure": [
            r'adventur', r'thrill', r'extreme', r'active',
            r'sport', r'hiking', r'trekking', r'climbing'
        ],
        "cultural": [
            r'cultur', r'histor', r'museum', r'art',
            r'traditional', r'heritage', r'architecture'
        ],
        "luxury": [
            r'luxury', r'luxurious', r'5.star', r'high.end',
            r'premium', r'first.class', r'exclusive'
        ],
        "budget": [
            r'budget', r'cheap', r'affordable', r'backpack',
            r'hostel', r'save\s+money', r'economical'
        ],
        "romantic": [
            r'romantic', r'honeymoon', r'anniversary',
            r'couple', r'intimate'
        ],
        "family": [
            r'family', r'kids', r'children', r'family.friendly'
        ],
    }

    def extract(
        self,
        message: str,
        turn: int,
        memory: StructuredMemoryManager
    ) -> dict:
        """Extract all facts from user message."""
        extracted = {}
        message_lower = message.lower()

        # ── Budget ────────────────────────────────────────────────────────────
        for pattern in self.BUDGET_PATTERNS:
            match = re.search(pattern, message_lower)
            if match:
                try:
                    amount_str = next(
                        g for g in match.groups() if g is not None
                    )
                    amount = float(amount_str.replace(',', ''))

                    # Convert lakh to actual amount
                    if 'lakh' in pattern or 'lac' in pattern:
                        amount = amount * 100000

                    if 1 <= amount <= 100000000:
                        memory.set_total_budget(amount, turn=turn)
                        try:
                            if USE_REAL_WEB:
                                from agent.web_tools import _budget_state
                            else:
                                from agent.tools import _budget_state
                            _budget_state.reset(amount)
                        except Exception:
                            pass
                        extracted["budget"] = amount
                        break
                except (ValueError, StopIteration):
                    continue

        # ── Dietary / Allergies ───────────────────────────────────────────────
        for keyword, constraint in self.DIETARY_KEYWORDS.items():
            patterns = [
                f"allergic to {keyword}",
                f"{keyword} allerg",
                f"i am {keyword}",
                f"i'm {keyword}",
                f"no {keyword}",
                f"avoid {keyword}",
                f"{keyword} free",
                f"i have {keyword}",
                f"am {keyword}",
                keyword,
            ]
            if any(p in message_lower for p in patterns):
                memory.add_critical_constraint(constraint, turn=turn)
                extracted["dietary"] = keyword
                break

        # ── Destinations ──────────────────────────────────────────────────────
        from agent.input_validator import KNOWN_CITIES
        found_destinations = []

        for city in KNOWN_CITIES:
            if city.lower() in message_lower:
                found_destinations.append(city)

        countries = [
            "india", "japan", "italy", "france", "spain",
            "thailand", "indonesia", "switzerland", "germany",
            "greece", "turkey", "egypt", "morocco", "australia",
            "usa", "america", "canada", "brazil", "peru",
            "mexico", "vietnam", "cambodia", "nepal", "sri lanka",
            "england", "scotland", "ireland", "portugal",
            "netherlands", "belgium", "austria", "czech",
            "hungary", "poland", "sweden", "norway", "denmark",
            "finland", "russia", "china", "korea", "taiwan",
            "malaysia", "philippines", "singapore", "myanmar",
            "bangladesh", "pakistan", "iran", "iraq", "jordan",
            "israel", "saudi", "uae", "qatar", "kuwait",
            "south africa", "kenya", "tanzania", "ethiopia",
            "ghana", "nigeria", "senegal", "morocco", "tunisia",
            "new zealand", "fiji", "maldives", "seychelles",
        ]

        for country in countries:
            if country in message_lower:
                country_title = country.title()
                if country_title not in found_destinations:
                    found_destinations.append(country_title)

        if found_destinations:
            for dest in found_destinations[:5]:
                memory.add_destination(dest)
            extracted["destinations"] = found_destinations

        # ── Duration ──────────────────────────────────────────────────────────
        duration_patterns = [
            r'(\d+)\s*(?:day|night)s?',
            r'(\d+)\s*weeks?',
            r'(\d+)\s*months?',
            r'for\s+(\d+)\s*(?:day|night|week)',
        ]
        for pattern in duration_patterns:
            match = re.search(pattern, message_lower)
            if match:
                try:
                    amount = int(match.group(1))
                    if "week" in match.group(0):
                        amount *= 7
                    elif "month" in match.group(0):
                        amount *= 30
                    if 1 <= amount <= 365:
                        memory.update_trip(duration_days=amount)
                        extracted["duration"] = amount
                        break
                except (ValueError, IndexError):
                    continue

        # ── Trip Style ────────────────────────────────────────────────────────
        for style, patterns in self.STYLE_PATTERNS.items():
            if any(re.search(p, message_lower) for p in patterns):
                memory.set_preference(
                    key="trip_style",
                    value=style,
                    category="style",
                    source_text=message[:100],
                    importance="high",
                    turn=turn
                )
                memory.update_trip(trip_style=style)
                extracted["style"] = style
                break

        # ── Activity Limit ────────────────────────────────────────────────────
        activity_patterns = [
            r'max(?:imum)?\s+(\d+)\s+activit',
            r'no\s+more\s+than\s+(\d+)\s+activit',
            r'only\s+(\d+)\s+(?:thing|activit)',
            r'(\d+)\s+activit.*per\s+day',
            r'(\d+)\s+activities?\s+(?:a|per)\s+day',
        ]
        for pattern in activity_patterns:
            match = re.search(pattern, message_lower)
            if match:
                try:
                    limit = int(match.group(1))
                    memory.set_preference(
                        key="max_activities_per_day",
                        value=limit,
                        category="style",
                        source_text=message[:100],
                        importance="high",
                        turn=turn
                    )
                    extracted["activity_limit"] = limit
                    break
                except (ValueError, IndexError):
                    continue

        # ── Travelers ─────────────────────────────────────────────────────────
        if any(w in message_lower for w in [
            "solo", "alone", "just me", "by myself",
            "travelling alone", "traveling alone"
        ]):
            memory.update_trip(travelers=1)
            memory.set_preference(
                key="solo_traveler",
                value=True,
                category="logistics",
                turn=turn
            )
            extracted["travelers"] = 1
        elif any(w in message_lower for w in [
            "couple", "two of us", "just us two",
            "partner", "spouse", "wife", "husband"
        ]):
            memory.update_trip(travelers=2)
            extracted["travelers"] = 2
        else:
            traveler_patterns = [
                r'(\d+)\s+(?:people|persons?|travelers?)',
                r'group\s+of\s+(\d+)',
                r'family\s+of\s+(\d+)',
            ]
            for pattern in traveler_patterns:
                match = re.search(pattern, message_lower)
                if match:
                    try:
                        count = int(match.group(1))
                        if 1 <= count <= 100:
                            memory.update_trip(travelers=count)
                            extracted["travelers"] = count
                            break
                    except (ValueError, IndexError):
                        continue

        # ── Schedule Constraints ──────────────────────────────────────────────
        meeting_patterns = [
            (
                r'(?:meeting|appointment|event|conference)\s+'
                r'(?:in\s+\w+\s+)?on\s+(\w+day)'
                r'(?:\s+at\s+([\d:]+\s*[ap]m))?'
            ),
            r'(?:have\s+to\s+be|must\s+be)\s+in\s+(\w+)\s+by\s+(\w+)',
        ]
        for pattern in meeting_patterns:
            match = re.search(pattern, message_lower)
            if match:
                groups = [g for g in match.groups() if g]
                if groups:
                    constraint = (
                        f"FIXED SCHEDULE: Meeting/appointment on "
                        f"{' '.join(groups)} - cannot travel this time"
                    )
                    memory.add_critical_constraint(
                        constraint, turn=turn
                    )
                    extracted["schedule_constraint"] = (
                        ' '.join(groups)
                    )
                    break

        # ── Currency Preference ───────────────────────────────────────────────
        currency_map = {
            "inr": "INR", "rupee": "INR", "rupees": "INR",
            "₹": "INR", "lakh": "INR", "lac": "INR",
            "dollar": "USD", "usd": "USD",
            "euro": "EUR", "eur": "EUR",
            "£": "GBP", "pound": "GBP", "gbp": "GBP",
            "¥": "JPY", "yen": "JPY", "jpy": "JPY",
        }
        for keyword, currency_code in currency_map.items():
            if keyword in message_lower:
                memory.set_preference(
                    key="preferred_currency",
                    value=currency_code,
                    category="finance",
                    turn=turn
                )
                extracted["currency"] = currency_code
                break

        if extracted:
            console.print(
                f"  [green]📊 Facts extracted:[/green] {extracted}"
            )

        return extracted


# ─── Main Agent ───────────────────────────────────────────────────────────────

class TravelAgent:
    """
    Main travel agent with full context compression,
    real web search, and hardened edge case handling.
    """

    def __init__(self, baseline_mode: bool = False):
        # ── CCM Components ────────────────────────────────────────────────────
        self.memory = StructuredMemoryManager()
        self.buffer = EpisodicBuffer(
            max_turns=config.EPISODIC_BUFFER_SIZE,
            max_tokens_per_turn=1500
        )
        self.stale_detector = StaleContextDetector()
        self.tool_compressor = ToolTraceCompressor()
        self.retriever = SemanticRetriever()
        self.assembler = ContextAssembler(
            memory_manager=self.memory,
            episodic_buffer=self.buffer,
            stale_detector=self.stale_detector,
            tool_compressor=self.tool_compressor,
            semantic_retriever=self.retriever
        )
        self.fact_extractor = FactExtractor()
        self.validator = InputValidator()

        # ── LLM Client ────────────────────────────────────────────────────────
        self.baseline_mode = baseline_mode
        self.assembler.set_baseline_mode(baseline_mode)
        self._init_llm_client()

        # ── State ─────────────────────────────────────────────────────────────
        self.turn_count = 0
        self.total_tokens_used = 0
        self.rate_limit_wait_until = 0
        self.conversation_history = []

        console.print(Panel(
            f"[bold green]Travel Agent Initialized[/bold green]\n"
            f"Mode: {'🔴 BASELINE' if baseline_mode else '🟢 COMPRESSED'}\n"
            f"Provider: {config.AI_PROVIDER.upper()} | "
            f"Model: {config.get_active_model()}\n"
            f"Web Search: {'✓ Enabled' if USE_REAL_WEB else '✗ Local only'}",
            title="🌍 Travel Concierge",
            border_style="green"
        ))

    def _init_llm_client(self):
        """Initialize LLM client."""
        if config.AI_PROVIDER == "groq":
            from groq import Groq
            self.client = Groq(api_key=config.GROQ_API_KEY)
        else:
            from openai import OpenAI
            self.client = OpenAI(api_key=config.OPENAI_API_KEY)

    def chat(self, user_message: str) -> tuple:
        """
        Process user message and return response.
        Returns: (response_text, metadata_dict)
        """
        self.turn_count += 1
        console.rule(f"[bold]Turn {self.turn_count}[/bold]")

        # ── Step 1: Validate Input ────────────────────────────────────────────
        validation = self.validator.validate(
            user_message, self.turn_count
        )

        if not validation.is_valid:
            return validation.clarification_prompt, {
                "turn": self.turn_count,
                "mode": "compressed",
                "validation_failed": True,
                "reason": validation.rejection_reason,
                "facts_extracted": {},
                "stale_detected": False,
                "tool_calls": [],
                "memory_stats": self.memory.get_compression_stats(),
                "buffer_turns": self.buffer.get_turn_count(),
                "retriever_chunks": self.retriever.get_index_size(),
                "compression_stats": (
                    self.tool_compressor.get_compression_stats()
                ),
                "assembly_stats": self.assembler.get_assembly_stats(),
            }

        cleaned_message = validation.cleaned_message

        warning_prefix = ""
        if validation.auto_corrections:
            corrections = ", ".join(
                f"'{k}'→'{v}'"
                for k, v in validation.auto_corrections.items()
            )
            warning_prefix += f"[Auto-corrected: {corrections}]\n"

        if validation.warnings:
            for w in validation.warnings:
                console.print(f"  [yellow]⚠ {w}[/yellow]")

        console.print(
            f"[bold blue]User:[/bold blue] {cleaned_message[:100]}"
        )

        # ── Step 2: Check Rate Limit ──────────────────────────────────────────
        if time.time() < self.rate_limit_wait_until:
            wait_remaining = int(
                self.rate_limit_wait_until - time.time()
            )
            return (
                f"⏳ Rate limit active. "
                f"Please wait {wait_remaining} more seconds.\n"
                f"Your conversation is saved. "
                f"Type 'memory' to see what I remember!",
                {
                    "turn": self.turn_count,
                    "rate_limited": True,
                    "facts_extracted": {},
                    "stale_detected": False,
                    "tool_calls": [],
                    "memory_stats": self.memory.get_compression_stats(),
                    "buffer_turns": self.buffer.get_turn_count(),
                    "retriever_chunks": self.retriever.get_index_size(),
                    "compression_stats": (
                        self.tool_compressor.get_compression_stats()
                    ),
                    "assembly_stats": self.assembler.get_assembly_stats(),
                }
            )

        # ── Step 3: Detect Stale Context ──────────────────────────────────────
        is_invalidation, items_to_forget, reason = (
            self.stale_detector.detect_invalidation(
                cleaned_message, self.turn_count
            )
        )
        if is_invalidation:
            self._handle_invalidation(
                cleaned_message, items_to_forget, reason
            )

        # ── Step 4: Extract Facts ─────────────────────────────────────────────
        extracted = self.fact_extractor.extract(
            cleaned_message, self.turn_count, self.memory
        )

        # ── Step 5: Handle Clarification ──────────────────────────────────────
        if validation.needs_clarification and not extracted:
            self.buffer.add_user_message(cleaned_message)
            self.buffer.add_assistant_message(
                validation.clarification_prompt
            )
            return validation.clarification_prompt, {
                "turn": self.turn_count,
                "mode": "compressed",
                "needs_clarification": True,
                "facts_extracted": {},
                "stale_detected": False,
                "tool_calls": [],
                "memory_stats": self.memory.get_compression_stats(),
                "buffer_turns": self.buffer.get_turn_count(),
                "retriever_chunks": self.retriever.get_index_size(),
                "compression_stats": (
                    self.tool_compressor.get_compression_stats()
                ),
                "assembly_stats": self.assembler.get_assembly_stats(),
            }

        # ── Step 6: Add to Buffer & Index ─────────────────────────────────────
        self.buffer.add_user_message(
            cleaned_message,
            mark_important=is_invalidation or bool(extracted)
        )
        self.retriever.add_turn(
            "user", cleaned_message, self.turn_count
        )

        # ── Step 7: Assemble Compressed Context ───────────────────────────────
        messages = self.assembler.assemble_context(
            cleaned_message, SYSTEM_PROMPT
        )

        # ── Step 8: LLM Tool Loop ─────────────────────────────────────────────
        response_text, tool_calls_made = self._llm_tool_loop(
            messages, cleaned_message
        )

        if warning_prefix and response_text:
            response_text = warning_prefix + response_text

        # ── Step 9: Update Buffer & Index ─────────────────────────────────────
        self.buffer.add_assistant_message(response_text)
        self.retriever.add_turn(
            "assistant", response_text, self.turn_count
        )

        # ── Step 10: Update Memory ─────────────────────────────────────────────
        self.memory.memory.turn_count = self.turn_count

        metadata = {
            "turn": self.turn_count,
            "mode": "baseline" if self.baseline_mode else "compressed",
            "facts_extracted": extracted,
            "stale_detected": is_invalidation,
            "tool_calls": tool_calls_made,
            "memory_stats": self.memory.get_compression_stats(),
            "buffer_turns": self.buffer.get_turn_count(),
            "retriever_chunks": self.retriever.get_index_size(),
            "compression_stats": (
                self.tool_compressor.get_compression_stats()
            ),
            "assembly_stats": self.assembler.get_assembly_stats(),
            "validation_warnings": validation.warnings,
            "auto_corrections": validation.auto_corrections,
        }

        return response_text, metadata

    def _handle_invalidation(
        self,
        message: str,
        items: list,
        reason: str
    ):
        """Handle user overriding previous plans."""
        console.print(
            f"  [red bold]🔄 INVALIDATION: {items}[/red bold]"
        )
        message_lower = message.lower()

        to_remove = self.stale_detector.should_invalidate_destination(
            message, self.memory.memory.trip.destinations
        )
        for dest in to_remove:
            if dest in self.memory.memory.trip.destinations:
                self.memory.memory.trip.destinations.remove(dest)
                console.print(
                    f"  [red]Removed destination: {dest}[/red]"
                )

        pivot_words = [
            "scratch", "forget", "instead", "let's do",
            "switch to", "change to", "actually", "scrap",
            "changed my mind", "no longer", "cancel"
        ]
        if any(w in message_lower for w in pivot_words):
            self.memory.clear_destinations(reason=reason)
            self.buffer.summaries = [
                s for s in self.buffer.summaries
                if not any(
                    item.lower() in s.lower()
                    for item in items
                    if item != "recent_plan" and len(item) > 3
                )
            ]

        for key in list(self.memory.memory.preferences.keys()):
            for item in items:
                if (item.lower() in key.lower() or
                        item.lower() in str(
                            self.memory.memory.preferences[key].value
                        ).lower()):
                    self.memory.invalidate_preference(
                        key, reason=reason, turn=self.turn_count
                    )

    def _llm_tool_loop(
        self,
        messages: list,
        user_message: str
    ) -> tuple:
        """
        LLM tool calling loop with full error handling.
        Handles rate limits, timeouts, model errors.
        """
        tool_calls_made = []
        max_iterations = 6
        current_messages = messages.copy()

        # ── Detect if simple message (no tools needed) ────────────────────────
        use_tools = not _is_simple_message(user_message)

        for iteration in range(max_iterations):
            response = None
            max_retries = 3

            for attempt in range(max_retries):
                try:
                    # Smart tool usage - skip tools for simple messages
                    # response = self.client.chat.completions.create(
                    #     model=config.get_active_model(),
                    #     messages=current_messages,
                    #     tools=TOOL_DEFINITIONS if use_tools else None,
                    #     tool_choice="auto" if use_tools else None,
                    #     temperature=0.7,
                    #     max_tokens=1000,
                    # )
                    response = self.client.chat.completions.create(
                        model=config.get_active_model(),
                        messages=current_messages,
                        tools=TOOL_DEFINITIONS if use_tools else None,
                        tool_choice="auto" if use_tools else "none",
                        temperature=0.7,
                        max_tokens=1000,
                    )
                    break  # Success

                except Exception as e:
                    error_str = str(e)

                    # ── Rate Limit ────────────────────────────────────────────
                    if (
                        "rate_limit" in error_str.lower() or
                        "429" in error_str
                    ):
                        wait_match = re.search(
                            r'try again in (\d+)m(\d+(?:\.\d+)?)s',
                            error_str
                        )
                        if wait_match:
                            wait_mins = int(wait_match.group(1))
                            wait_secs = float(wait_match.group(2))
                            total_wait = wait_mins * 60 + wait_secs
                        else:
                            wait_match2 = re.search(
                                r'try again in (\d+(?:\.\d+)?)s',
                                error_str
                            )
                            total_wait = (
                                float(wait_match2.group(1))
                                if wait_match2 else 60
                            )

                        if total_wait > 30:
                            self.rate_limit_wait_until = (
                                time.time() + total_wait
                            )
                            wait_mins_d = int(total_wait // 60)
                            wait_secs_d = int(total_wait % 60)
                            return (
                                f"⏳ Daily token limit reached.\n\n"
                                f"Please wait "
                                f"{wait_mins_d}m {wait_secs_d}s.\n\n"
                                f"Quick fix: Change .env to:\n"
                                f"GROQ_MODEL=llama-3.1-8b-instant\n\n"
                                f"✅ Session saved. "
                                f"Type 'memory' when you return!",
                                tool_calls_made
                            )
                        else:
                            console.print(
                                f"  [yellow]Rate limit. "
                                f"Waiting {total_wait:.0f}s...[/yellow]"
                            )
                            time.sleep(total_wait + 1)
                            continue

                    # ── Failed to call function error ─────────────────────────
                    elif "failed to call a function" in error_str.lower():
                        console.print(
                            "  [yellow]Tool call error - "
                            "retrying without tools...[/yellow]"
                        )
                        # Retry without tools
                        try:
                            response = (
                                self.client.chat.completions.create(
                                    model=config.get_active_model(),
                                    messages=current_messages,
                                    tools=None,
                                    tool_choice=None,
                                    temperature=0.7,
                                    max_tokens=1000,
                                )
                            )
                            use_tools = False  # Disable for rest
                            break
                        except Exception:
                            pass
                        continue

                    # ── Model Decommissioned ──────────────────────────────────
                    elif "model_decommissioned" in error_str:
                        return (
                            "❌ Model discontinued.\n"
                            "Update .env: "
                            "GROQ_MODEL=llama-3.1-8b-instant",
                            tool_calls_made
                        )

                    # ── Connection Error ──────────────────────────────────────
                    elif (
                        "connection" in error_str.lower() or
                        "timeout" in error_str.lower()
                    ):
                        if attempt < max_retries - 1:
                            wait = (attempt + 1) * 3
                            console.print(
                                f"  [yellow]Connection issue. "
                                f"Retrying in {wait}s...[/yellow]"
                            )
                            time.sleep(wait)
                            continue
                        else:
                            return (
                                "❌ Connection error. "
                                "Check your internet and try again.",
                                tool_calls_made
                            )

                    # ── Context Too Long ──────────────────────────────────────
                    elif (
                        "context" in error_str.lower() and
                        "length" in error_str.lower()
                    ):
                        console.print(
                            "  [yellow]Context too long - trimming...[/yellow]"
                        )
                        if len(current_messages) > 3:
                            current_messages = (
                                [current_messages[0]] +
                                current_messages[-3:]
                            )
                            continue
                        else:
                            return (
                                "Conversation too long. "
                                "Type 'reset' to start fresh!",
                                tool_calls_made
                            )

                    # ── Auth Error ────────────────────────────────────────────
                    elif (
                        "auth" in error_str.lower() or
                        "401" in error_str
                    ):
                        return (
                            "❌ API key error. "
                            "Check GROQ_API_KEY in .env file.",
                            tool_calls_made
                        )

                    # ── Generic Error ─────────────────────────────────────────
                    else:
                        console.print(
                            f"  [red]LLM Error: {error_str[:100]}[/red]"
                        )
                        if attempt < max_retries - 1:
                            time.sleep(2)
                            continue
                        return (
                            "I encountered an error. "
                            "Please rephrase your request.",
                            tool_calls_made
                        )

            if response is None:
                return (
                    "Failed to get response. Please try again.",
                    tool_calls_made
                )

            choice = response.choices[0]

            # ── Handle Tool Calls ─────────────────────────────────────────────
            if (
                choice.finish_reason == "tool_calls" and
                choice.message.tool_calls
            ):
                n_tools = len(choice.message.tool_calls)
                console.print(
                    f"  [cyan]🔧 Tool calls: {n_tools}[/cyan]"
                )

                current_messages.append({
                    "role": "assistant",
                    "content": choice.message.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments
                            }
                        }
                        for tc in choice.message.tool_calls
                    ]
                })

                for tool_call in choice.message.tool_calls:
                    tool_name = tool_call.function.name

                    try:
                        tool_args = json.loads(
                            tool_call.function.arguments
                        )
                    except json.JSONDecodeError:
                        tool_args = {}

                    tool_args = self._validate_tool_args(
                        tool_name, tool_args
                    )

                    console.print(
                        f"  [cyan]  → {tool_name}({tool_args})[/cyan]"
                    )

                    try:
                        raw_result = execute_tool(tool_name, tool_args)
                    except Exception as e:
                        raw_result = {
                            "error": str(e),
                            "tool": tool_name,
                            "note": "Tool failed - using fallback"
                        }

                    query_context = tool_args.get(
                        "query", tool_args.get("location", "")
                    )

                    try:
                        compressed = self.tool_compressor.compress(
                            tool_name, raw_result, query_context
                        )
                    except Exception:
                        from compression.tool_trace_compressor import (
                            CompressedToolResult
                        )
                        compressed = CompressedToolResult(
                            tool_name=tool_name,
                            original_tokens=100,
                            compressed_text=str(raw_result)[:500],
                            top_picks=[],
                            key_numbers={}
                        )

                    if (
                        tool_name == "budget_tracker" and
                        isinstance(raw_result, dict)
                    ):
                        if (
                            raw_result.get("amount") and
                            raw_result.get("category")
                        ):
                            self.memory.add_spend(
                                category=raw_result["category"],
                                amount=raw_result["amount"],
                                description=raw_result.get(
                                    "description", ""
                                ),
                                turn=self.turn_count
                            )

                    self.buffer.add_tool_result(
                        tool_name,
                        compressed.to_context_string()
                    )
                    self.retriever.add_turn(
                        "tool",
                        f"[{tool_name}] "
                        f"{compressed.to_context_string()[:200]}",
                        self.turn_count
                    )

                    current_messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": compressed.to_context_string()
                    })

                    tool_calls_made.append({
                        "tool": tool_name,
                        "args": tool_args,
                        "original_tokens": compressed.original_tokens,
                        "compressed_tokens": compressed.compressed_tokens,
                        "compression_ratio": compressed.compression_ratio
                    })

                continue

            # ── Final Response ────────────────────────────────────────────────
            final_text = (
                choice.message.content or
                "I couldn't generate a response. Please try again."
            )
            console.print(
                f"  [green]✓ Response ({len(final_text)} chars)[/green]"
            )
            return final_text, tool_calls_made

        return (
            "Reached max processing steps. Try a simpler request.",
            tool_calls_made
        )

    def _validate_tool_args(self, tool_name: str, args: dict) -> dict:
        """Validate and clean tool arguments."""
        if "location" in args:
            location = str(args["location"]).strip()
            if not location or location == "None":
                args["location"] = "unknown"
            else:
                args["location"] = location[:100]

        if "query" in args:
            query = str(args["query"]).strip()
            if not query:
                args["query"] = f"information about {tool_name}"
            else:
                args["query"] = query[:200]

        if "amount" in args:
            try:
                args["amount"] = abs(float(args["amount"]))
            except (ValueError, TypeError):
                args["amount"] = 0

        if "total_budget" in args:
            try:
                args["total_budget"] = abs(
                    float(args["total_budget"])
                )
                if args["total_budget"] == 0:
                    args["total_budget"] = 1000
            except (ValueError, TypeError):
                args["total_budget"] = 1000

        if "passengers" in args:
            try:
                passengers = int(args["passengers"])
                args["passengers"] = max(1, min(passengers, 50))
            except (ValueError, TypeError):
                args["passengers"] = 1

        if "days" in args:
            try:
                days = int(args["days"])
                args["days"] = max(1, min(days, 7))
            except (ValueError, TypeError):
                args["days"] = 5

        if "place_type" in args:
            valid_types = ["hotel", "restaurant", "activity"]
            if args["place_type"] not in valid_types:
                args["place_type"] = "hotel"

        if "action" in args and tool_name == "budget_tracker":
            valid_actions = [
                "set_budget", "add_expense", "get_status"
            ]
            if args["action"] not in valid_actions:
                args["action"] = "get_status"

        return args

    def get_memory_snapshot(self) -> str:
        """Get formatted memory state."""
        facts = self.memory.get_critical_facts()
        budget = self.memory.get_budget_summary()
        stats = self.memory.get_compression_stats()
        validator_stats = self.validator.get_session_stats()

        return (
            f"=== MEMORY SNAPSHOT ===\n"
            f"{facts}\n\n"
            f"=== BUDGET ===\n"
            f"{budget}\n\n"
            f"=== COMPRESSION STATS ===\n"
            f"Facts Stored: {stats['facts_stored']}\n"
            f"Facts Extracted: {stats['facts_extracted']}\n"
            f"Facts Invalidated: {stats['facts_invalidated']}\n"
            f"Critical Constraints: {stats['critical_constraints']}\n"
            f"Buffer Turns: {self.buffer.get_turn_count()}\n"
            f"Semantic Chunks: {self.retriever.get_index_size()}\n\n"
            f"=== SESSION STATS ===\n"
            f"Total Messages: {validator_stats['total_messages']}\n"
            f"Unique Messages: {validator_stats['unique_messages']}\n"
            f"Web Search: {'Enabled' if USE_REAL_WEB else 'Disabled'}\n"
        )

    def reset(self):
        """Reset agent for fresh conversation."""
        self.memory = StructuredMemoryManager()
        self.buffer.clear()
        self.retriever.clear()
        self.validator = InputValidator()
        self.turn_count = 0
        self.rate_limit_wait_until = 0
        self.conversation_history = []
        console.print(
            "[yellow]Agent reset - fresh conversation[/yellow]"
        )

    def save_session(self, path: str = "session.json"):
        """Save session to disk."""
        self.memory.save(path)

    def load_session(self, path: str = "session.json") -> bool:
        """Load session from disk."""
        return self.memory.load(path)