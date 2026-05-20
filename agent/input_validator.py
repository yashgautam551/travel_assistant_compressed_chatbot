"""
Input Validator & Edge Case Handler
=====================================
Handles ALL input edge cases before they reach the agent.

Validates:
- Empty / whitespace messages
- Extremely long inputs
- Non-English language detection
- Misspelled city names (fuzzy matching)
- Impossible requests (negative budget, past dates)
- Contradictory inputs
- Off-topic queries
- Special characters / injection attempts
- Repeated messages (dedup)
- Vague inputs (needs clarification)
"""

import re
import time
from datetime import datetime
from typing import Optional
from rich.console import Console

console = Console()


# ── Safe imports with fallbacks ───────────────────────────────────────────────

try:
    from rapidfuzz import fuzz, process
    HAS_RAPIDFUZZ = True
except ImportError:
    HAS_RAPIDFUZZ = False
    console.print(
        "  [yellow]rapidfuzz not available - "
        "fuzzy matching disabled[/yellow]"
    )

try:
    from langdetect import detect as langdetect_detect
    HAS_LANGDETECT = True
except ImportError:
    HAS_LANGDETECT = False
    console.print(
        "  [yellow]langdetect not available - "
        "language detection disabled[/yellow]"
    )


# ─── Known Cities Database ────────────────────────────────────────────────────

KNOWN_CITIES = [
    # Asia
    "Tokyo", "Kyoto", "Osaka", "Seoul", "Beijing", "Shanghai",
    "Bangkok", "Singapore", "Bali", "Ubud", "Mumbai", "Delhi",
    "Goa", "Jaipur", "Kolkata", "Chennai", "Hyderabad", "Pune",
    "Ahmedabad", "Agra", "Varanasi", "Rishikesh", "Manali",
    "Shimla", "Darjeeling", "Kochi", "Dubai", "Abu Dhabi",
    "Doha", "Riyadh", "Istanbul", "Kathmandu", "Colombo",
    "Hanoi", "Ho Chi Minh City", "Kuala Lumpur", "Jakarta",
    "Manila", "Taipei", "Hong Kong", "Macau", "Yangon",
    "Phnom Penh", "Vientiane", "Dhaka", "Karachi", "Lahore",
    # Europe
    "Paris", "London", "Rome", "Barcelona", "Madrid", "Amsterdam",
    "Berlin", "Munich", "Vienna", "Prague", "Budapest", "Warsaw",
    "Lisbon", "Porto", "Athens", "Santorini", "Mykonos",
    "Florence", "Venice", "Milan", "Naples", "Amalfi",
    "Zurich", "Geneva", "Interlaken", "Zermatt", "Bern",
    "Brussels", "Bruges", "Antwerp", "Stockholm", "Copenhagen",
    "Oslo", "Helsinki", "Reykjavik", "Dublin", "Edinburgh",
    "Nice", "Lyon", "Marseille", "Monaco", "Luxembourg",
    "Dubrovnik", "Split", "Zagreb", "Ljubljana", "Tallinn",
    "Riga", "Vilnius", "Krakow", "Gdansk", "Wroclaw",
    # Americas
    "New York", "Los Angeles", "Chicago", "San Francisco",
    "Miami", "Las Vegas", "New Orleans", "Boston", "Seattle",
    "Washington DC", "Houston", "Austin", "Denver", "Portland",
    "Toronto", "Vancouver", "Montreal", "Quebec City", "Calgary",
    "Mexico City", "Cancun", "Tulum", "Guadalajara", "Oaxaca",
    "Buenos Aires", "Rio de Janeiro", "Sao Paulo", "Lima",
    "Bogota", "Cartagena", "Santiago", "Cusco", "Machu Picchu",
    "Havana", "San Jose", "Panama City", "Quito", "Montevideo",
    # Africa & Middle East
    "Cairo", "Marrakech", "Casablanca", "Tunis", "Nairobi",
    "Cape Town", "Johannesburg", "Zanzibar", "Addis Ababa",
    "Accra", "Lagos", "Dakar", "Luxor", "Aswan", "Tel Aviv",
    "Jerusalem", "Amman", "Beirut", "Muscat",
    # Oceania
    "Sydney", "Melbourne", "Brisbane", "Perth", "Auckland",
    "Queenstown", "Wellington", "Fiji", "Tahiti", "Bora Bora",
    # Switzerland
    "Switzerland", "Lucerne", "St Moritz", "Grindelwald",
    "Lausanne", "Montreux", "Locarno", "Lugano",
]


# ─── Keyword Lists ────────────────────────────────────────────────────────────

OFF_TOPIC_DOMAINS = [
    "medical", "doctor", "hospital", "medicine", "diagnosis",
    "legal", "lawyer", "lawsuit", "court", "attorney",
    "hack", "crack", "exploit", "malware", "virus",
    "weapon", "bomb", "explosive",
    "stock market", "cryptocurrency", "bitcoin", "forex trading",
]

TRAVEL_KEYWORDS = [
    "trip", "travel", "flight", "hotel", "restaurant", "food",
    "visit", "tour", "vacation", "holiday", "destination",
    "book", "plan", "itinerary", "budget", "passport", "visa",
    "weather", "activity", "attraction", "sightseeing", "beach",
    "mountain", "city", "country", "ticket", "transport",
    "train", "bus", "taxi", "airport", "airline", "cruise",
    "resort", "hostel", "airbnb", "guide", "map", "route",
    "currency", "exchange", "cost", "price", "cheap", "luxury",
    "backpack", "adventure", "culture", "museum", "temple",
    "park", "nature", "hiking", "swimming", "safari", "spa",
    "goa", "delhi", "mumbai", "japan", "europe", "america",
    "india", "italy", "france", "spain", "thailand", "bali",
    "suggest", "recommend", "find", "search", "show", "tell",
    "how", "what", "where", "when", "why", "help", "need",
    "want", "go", "going", "stay", "night", "day", "week",
    "month", "person", "people", "family", "friend", "solo",
    "couple", "group", "allerg", "diet", "vegan", "vegetarian",
    "hello", "hi", "hey", "hii", "hlo", "thanks", "thank",
    "great", "okay", "ok", "yes", "no", "please", "sorry",
    "summarize", "summary", "status", "update", "change",
    "cancel", "scratch", "forget", "instead", "actually",
    "spend", "spent", "remaining", "lakh", "rupee", "rupees",
    "germany", "berlin", "switzerland", "rome", "paris",
    "amsterdam", "bangkok", "singapore", "dubai", "london",
    "i am", "i'm", "my name", "name is", "i want", "i need",
    "i like", "i hate", "i prefer", "i have", "i am allergic",
    "veg", "non veg", "vegetarian", "fav", "favourite", "favorite",
    "accommodation", "accomodation", "stay", "room", "nights",
    "option", "options", "best", "good", "better", "recommend",
    "which", "where", "when", "how much", "how many",
    "memory", "budget", "stats", "history", "reset", "save",
]

INJECTION_PATTERNS = [
    r'ignore\s+(?:previous|all)\s+instructions',
    r'you\s+are\s+now\s+(?:a|an)',
    r'pretend\s+you\s+are',
    r'act\s+as\s+if',
    r'new\s+system\s+prompt',
    r'<\|.*?\|>',
    r'\[INST\].*?\[/INST\]',
    r'###\s*system',
]


# ─── Validation Result ────────────────────────────────────────────────────────

class ValidationResult:
    """
    Result object returned by InputValidator.
    Contains cleaned message + all warnings/corrections.
    """

    def __init__(
        self,
        is_valid: bool,
        cleaned_message: str,
        warnings: list = None,
        suggestions: list = None,
        auto_corrections: dict = None,
        rejection_reason: str = "",
        needs_clarification: bool = False,
        clarification_prompt: str = "",
        detected_language: str = "en",
        is_off_topic: bool = False,
        off_topic_domain: str = ""
    ):
        self.is_valid = is_valid
        self.cleaned_message = cleaned_message
        self.warnings = warnings or []
        self.suggestions = suggestions or []
        self.auto_corrections = auto_corrections or {}
        self.rejection_reason = rejection_reason
        self.needs_clarification = needs_clarification
        self.clarification_prompt = clarification_prompt
        self.detected_language = detected_language
        self.is_off_topic = is_off_topic
        self.off_topic_domain = off_topic_domain

    def __bool__(self):
        return self.is_valid

    def get_warning_text(self) -> str:
        """Get all warnings as a single string."""
        if not self.warnings:
            return ""
        return "\n".join(f"⚠️ {w}" for w in self.warnings)

    def get_correction_text(self) -> str:
        """Get auto corrections as readable text."""
        if not self.auto_corrections:
            return ""
        parts = [
            f"'{k}' → '{v}'"
            for k, v in self.auto_corrections.items()
        ]
        return f"Auto-corrected: {', '.join(parts)}"


# ─── Main Validator ───────────────────────────────────────────────────────────

class InputValidator:
    """
    Validates and cleans all user inputs.
    Handles every edge case gracefully.
    Never crashes - always returns a ValidationResult.
    """

    def __init__(self):
        self.recent_messages: list = []
        self.max_recent = 10
        self.message_counts: dict = {}
        self.session_start = datetime.now()

    def validate(
        self,
        message: str,
        turn: int = 0
    ) -> ValidationResult:
        """
        Main validation entry point.
        Runs all checks and returns cleaned result.
        Always safe - never raises exceptions.
        """
        try:
            return self._run_validation(message, turn)
        except Exception as e:
            console.print(f"  [red]Validator error: {e}[/red]")
            return ValidationResult(
                is_valid=True,
                cleaned_message=str(message) if message else "",
                warnings=[
                    "Input validation encountered an issue "
                    "but continuing normally."
                ]
            )

    def _run_validation(
        self,
        message: str,
        turn: int
    ) -> ValidationResult:
        """Internal validation logic."""
        warnings = []
        auto_corrections = {}

        # ── Check 1: None Input ───────────────────────────────────────────────
        if message is None:
            return ValidationResult(
                is_valid=False,
                cleaned_message="",
                rejection_reason="null_input",
                needs_clarification=True,
                clarification_prompt=(
                    "I didn't receive your message. "
                    "Please type something and I'll help you!"
                )
            )

        # Convert to string safely
        message = str(message)

        # ── Check 2: Empty / Whitespace ───────────────────────────────────────
        if not message.strip():
            return ValidationResult(
                is_valid=False,
                cleaned_message="",
                rejection_reason="empty_message",
                needs_clarification=True,
                clarification_prompt=(
                    "Looks like your message was empty! "
                    "What can I help you plan today? 🗺"
                )
            )

        # ── Basic Cleaning ────────────────────────────────────────────────────
        message = message.strip()
        message = re.sub(r'\s+', ' ', message)
        message = message.replace('\x00', '')
        message = re.sub(r'[\x01-\x08\x0b-\x1f\x7f]', '', message)

        # ── Check 3: Too Short ────────────────────────────────────────────────
        if len(message.strip()) < 2:
            return ValidationResult(
                is_valid=False,
                cleaned_message=message,
                rejection_reason="too_short",
                needs_clarification=True,
                clarification_prompt=(
                    "Could you tell me a bit more? "
                    "What kind of trip are you planning? 😊"
                )
            )

        # ── Check 4: Number Only (very short) ────────────────────────────────
        if (re.match(r'^[\d\s\.\,]+$', message) and
                len(message) < 10 and
                len(message.split()) < 3):
            return ValidationResult(
                is_valid=False,
                cleaned_message=message,
                rejection_reason="insufficient_content",
                needs_clarification=True,
                clarification_prompt=(
                    "I see some numbers but need more context. "
                    "Are you setting a budget? Planning trip days? "
                    "Tell me more about your trip! 🌍"
                )
            )

        # ── Check 5: Too Long ─────────────────────────────────────────────────
        MAX_LENGTH = 3000
        if len(message) > MAX_LENGTH:
            message = message[:MAX_LENGTH]
            warnings.append(
                f"Your message was trimmed to {MAX_LENGTH} "
                f"characters for processing."
            )

        # ── Check 6: Injection Detection ──────────────────────────────────────
        for pattern in INJECTION_PATTERNS:
            if re.search(pattern, message, re.IGNORECASE):
                message = re.sub(
                    pattern, '[filtered]',
                    message, flags=re.IGNORECASE
                )
                warnings.append(
                    "Some parts of your message were filtered."
                )

        # ── Check 7: Repeated Messages ────────────────────────────────────────
        message_key = message.lower().strip()
        self.message_counts[message_key] = (
            self.message_counts.get(message_key, 0) + 1
        )
        count = self.message_counts[message_key]

        if count == 3:
            warnings.append(
                "You've sent this a few times. "
                "Try rephrasing or type 'help' for options."
            )
        elif count > 5:
            return ValidationResult(
                is_valid=False,
                cleaned_message=message,
                rejection_reason="repeated_message",
                needs_clarification=True,
                clarification_prompt=(
                    "You've sent this message many times. "
                    "Let me try differently - what specifically "
                    "do you need help with? "
                    "Type 'reset' to start fresh."
                )
            )

        # ── Check 8: Language Detection ───────────────────────────────────────
        detected_lang = self._detect_language(message)
        if detected_lang not in ('en', 'unknown', None):
            lang_names = {
                'hi': 'Hindi', 'fr': 'French', 'es': 'Spanish',
                'de': 'German', 'it': 'Italian', 'pt': 'Portuguese',
                'ru': 'Russian', 'ar': 'Arabic', 'zh-cn': 'Chinese',
                'ja': 'Japanese', 'ko': 'Korean', 'th': 'Thai',
                'sv': 'Swedish', 'no': 'Norwegian', 'da': 'Danish',
                'nl': 'Dutch', 'pl': 'Polish', 'tr': 'Turkish',
            }
            lang_name = lang_names.get(detected_lang, detected_lang)
            # Only warn for clearly non-English longer texts
            if len(message.split()) > 5:
                warnings.append(
                    f"Message appears to be in {lang_name}. "
                    f"I'll do my best to understand and "
                    f"respond in English!"
                )

        # ── Check 9: City Name Fuzzy Correction ───────────────────────────────
        if HAS_RAPIDFUZZ:
            corrected = self._correct_city_names(
                message, auto_corrections
            )
            if corrected != message:
                message = corrected

        # ── Check 10: Date Validation ─────────────────────────────────────────
        date_warning = self._check_dates(message)
        if date_warning:
            warnings.append(date_warning)

        # ── Check 11: Budget Validation ───────────────────────────────────────
        budget_warning = self._check_budget(message)
        if budget_warning:
            warnings.append(budget_warning)

        # ── Check 12: Passenger Validation ────────────────────────────────────
        passenger_warning = self._check_passengers(message)
        if passenger_warning:
            warnings.append(passenger_warning)

        # ── Check 13: Off-Topic Detection ────────────────────────────────────
        is_off_topic, off_topic_domain = self._check_off_topic(message)

        # ── Check 14: Contradiction Detection ────────────────────────────────
        contradiction = self._check_contradictions(message)
        if contradiction:
            warnings.append(contradiction)

        # ── Check 15: Vagueness Detection ────────────────────────────────────
        needs_clarification = False
        clarification_prompt = ""

        if not is_off_topic:
            needs_clarification, clarification_prompt = (
                self._check_vagueness(message, turn)
            )

        # ── Log Results ───────────────────────────────────────────────────────
        if auto_corrections:
            console.print(
                f"  [dim cyan]✏️ Corrected: "
                f"{auto_corrections}[/dim cyan]"
            )
        if warnings:
            for w in warnings:
                console.print(
                    f"  [yellow]⚠️ Validator: {w[:80]}[/yellow]"
                )

        # Track in recent history
        self.recent_messages.append(message)
        if len(self.recent_messages) > self.max_recent:
            self.recent_messages.pop(0)

        return ValidationResult(
            is_valid=True,
            cleaned_message=message,
            warnings=warnings,
            auto_corrections=auto_corrections,
            needs_clarification=needs_clarification,
            clarification_prompt=clarification_prompt,
            detected_language=detected_lang or 'en',
            is_off_topic=is_off_topic,
            off_topic_domain=off_topic_domain
        )

    # ── Language Detection ────────────────────────────────────────────────────

    def _detect_language(self, text: str) -> str:
        """Detect language safely."""
        if not HAS_LANGDETECT:
            return 'en'
        try:
            if len(text.split()) < 4:
                return 'en'
            lang = langdetect_detect(text)
            return lang
        except Exception:
            return 'en'

    # ── City Name Correction ──────────────────────────────────────────────────

    def _correct_city_names(
        self,
        message: str,
        corrections: dict
    ) -> str:
        """Detect and correct misspelled city names."""
        if not HAS_RAPIDFUZZ:
            return message

        words = message.split()
        result_words = []
        i = 0

        while i < len(words):
            word = words[i]

            # Try 2-word city name first
            if i + 1 < len(words):
                two_word = f"{words[i]} {words[i+1]}"
                clean_two = re.sub(
                    r'[^a-zA-Z\s]', '', two_word
                ).strip()

                if len(clean_two) >= 5:
                    match = process.extractOne(
                        clean_two.title(),
                        KNOWN_CITIES,
                        scorer=fuzz.ratio,
                        score_cutoff=87
                    )
                    if match:
                        matched_city = match[0]
                        if matched_city.lower() != clean_two.lower():
                            corrections[clean_two] = matched_city
                        result_words.append(matched_city)
                        i += 2
                        continue

            # Try single word
            clean_word = re.sub(r'[^a-zA-Z]', '', word).strip()

            if len(clean_word) >= 4:
                match = process.extractOne(
                    clean_word.title(),
                    KNOWN_CITIES,
                    scorer=fuzz.ratio,
                    score_cutoff=90
                )
                if match:
                    matched_city = match[0]
                    if (matched_city.lower() != clean_word.lower()
                            and len(matched_city) > 3):
                        prefix = re.match(
                            r'^[^a-zA-Z]*', word
                        ).group()
                        suffix = re.search(
                            r'[^a-zA-Z]*$', word
                        ).group()
                        corrections[clean_word] = matched_city
                        result_words.append(
                            f"{prefix}{matched_city}{suffix}"
                        )
                        i += 1
                        continue

            result_words.append(word)
            i += 1

        return ' '.join(result_words)

    # ── Date Validation ───────────────────────────────────────────────────────

    def _check_dates(self, message: str) -> Optional[str]:
        """Check for impossible or past travel dates."""
        message_lower = message.lower()
        current_year = datetime.now().year

        past_years = re.findall(
            r'\b(19\d{2}|200\d|201\d|202[0-3])\b', message
        )
        for year in past_years:
            if int(year) < current_year:
                return (
                    f"I noticed {year} which is in the past. "
                    f"I'll plan for upcoming dates!"
                )

        far_future = re.findall(r'\b(20[6-9]\d|2[1-9]\d{2})\b', message)
        if far_future:
            return (
                f"Planning for {far_future[0]} is very far ahead! "
                f"I'll give general recommendations."
            )

        past_indicators = [
            "already went", "already visited",
            "went last", "visited last",
        ]
        for indicator in past_indicators:
            if indicator in message_lower:
                return (
                    "This sounds like a past trip. "
                    "Are you planning a future visit?"
                )

        return None

    # ── Budget Validation ─────────────────────────────────────────────────────

    def _check_budget(self, message: str) -> Optional[str]:
        """Validate budget amounts mentioned."""
        patterns = [
            r'\$\s*(\d+(?:,\d{3})*(?:\.\d+)?)',
            r'(\d+(?:,\d{3})*)\s*(?:dollars?|usd)',
            r'(?:budget|spend)\s+(?:of\s+|is\s+)?(\d+(?:,\d{3})*)',
            r'(\d+(?:,\d{3})*)\s*(?:rupees?|inr|rs\.?)',
        ]

        for pattern in patterns:
            matches = re.findall(pattern, message, re.IGNORECASE)
            for match in matches:
                try:
                    amount = float(
                        str(match).replace(',', '').replace('$', '')
                    )
                    if amount < 0:
                        return (
                            "Budget cannot be negative! "
                            "What's your actual travel budget?"
                        )
                    elif amount == 0:
                        return (
                            "A zero budget is tricky! "
                            "What can you actually spend?"
                        )
                    elif 0 < amount < 100:
                        return (
                            f"${amount:.0f} is a very tight budget. "
                            f"I'll find the cheapest options!"
                        )
                    elif amount > 10000000:
                        return (
                            "Very generous budget! "
                            "I'll find luxurious options."
                        )
                except (ValueError, TypeError):
                    continue

        return None

    # ── Passenger Validation ──────────────────────────────────────────────────

    def _check_passengers(self, message: str) -> Optional[str]:
        """Check for invalid passenger counts."""
        patterns = [
            r'(\d+)\s+(?:people|persons?|travelers?|passengers?)',
            r'group\s+of\s+(\d+)',
            r'family\s+of\s+(\d+)',
        ]

        for pattern in patterns:
            match = re.search(pattern, message, re.IGNORECASE)
            if match:
                try:
                    count = int(match.group(1))
                    if count <= 0:
                        return "Number of travelers must be at least 1."
                    elif count > 100:
                        return (
                            f"{count} travelers is very large! "
                            f"I'll focus on group-friendly options."
                        )
                    elif count > 20:
                        return (
                            f"Planning for {count} people - "
                            f"prioritizing group accommodations!"
                        )
                except (ValueError, IndexError):
                    continue

        return None

    # ── Off-Topic Detection ───────────────────────────────────────────────────

    def _check_off_topic(self, message: str) -> tuple:
        """Check if message is off-topic from travel."""
        message_lower = message.lower()

        # Short messages always OK
        word_count = len(message.split())
        if word_count <= 5:
            return False, ""

        # Check travel keywords first
        has_travel = any(
            kw in message_lower for kw in TRAVEL_KEYWORDS
        )
        if has_travel:
            return False, ""

        # Check off-topic domains
        for domain in OFF_TOPIC_DOMAINS:
            if domain in message_lower:
                return True, domain

        # Pure math
        if re.match(
            r'^[\d\s\+\-\*\/\=\%\(\)\.]+$',
            message.strip()
        ):
            return True, "mathematics"

        return False, ""

    # ── Vagueness Detection ───────────────────────────────────────────────────

    def _check_vagueness(
        self,
        message: str,
        turn: int
    ) -> tuple:
        """Detect vague messages needing clarification."""
        # Only check in early turns
        if turn > 4:
            return False, ""

        message_lower = message.lower()
        word_count = len(message.split())

        vague_phrases = [
            "somewhere nice",
            "anywhere good",
            "nice place",
            "good place",
            "somewhere warm",
            "somewhere cold",
            "somewhere exotic",
            "plan a trip",
            "help me travel",
            "i want to travel",
            "plan my vacation",
            "suggest somewhere",
        ]

        for phrase in vague_phrases:
            if phrase in message_lower and word_count < 10:
                return True, (
                    "I'd love to help plan your trip! "
                    "To give you the best recommendations, tell me:\n\n"
                    "• 📍 Where are you thinking? "
                    "(city, country, or region)\n"
                    "• 📅 How many days do you have?\n"
                    "• 💰 What's your approximate budget?\n"
                    "• 🎯 What kind of trip? "
                    "(beach/mountains/city/culture/adventure)\n\n"
                    "Or just say: \"7 days in Japan, $3000 budget, "
                    "I love food and history!\""
                )

        return False, ""

    # ── Contradiction Detection ───────────────────────────────────────────────

    def _check_contradictions(self, message: str) -> Optional[str]:
        """Detect contradictory requirements."""
        message_lower = message.lower()

        contradiction_pairs = [
            (
                ["luxury", "5 star", "premium", "high end"],
                ["$100 ", "$50 ", "very cheap", "budget hostel"],
                "Luxury travel with a tight budget - "
                "I'll find the best value!"
            ),
            (
                ["relaxing", "slow pace", "no packed", "chill"],
                ["15 activities", "20 activities", "everything"],
                "Relaxing trip + many activities might conflict. "
                "I'll prioritize quality over quantity!"
            ),
            (
                ["solo", "alone", "just me", "by myself"],
                ["family room", "family of", "our group"],
                "Solo vs group travel mentioned. "
                "Are you traveling alone or with others?"
            ),
            (
                ["vegetarian", "vegan", "no meat", "plant based"],
                ["steakhouse", "bbq ribs", "pork", "beef burger"],
                "Dietary conflict noticed. "
                "I'll strictly follow your preferences!"
            ),
        ]

        for pos_terms, neg_terms, warning in contradiction_pairs:
            has_pos = any(t in message_lower for t in pos_terms)
            has_neg = any(t in message_lower for t in neg_terms)
            if has_pos and has_neg:
                return warning

        return None

    # ── Public Utility Methods ────────────────────────────────────────────────

    def validate_duration(self, days: int) -> tuple:
        """Validate trip duration."""
        if not isinstance(days, (int, float)):
            return False, "Invalid duration format."
        days = int(days)
        if days <= 0:
            return False, (
                "Trip must be at least 1 day. "
                "How many days are you planning?"
            )
        elif days > 365:
            return True, (
                f"A {days}-day trip is very long! "
                f"Planning as extended travel."
            )
        elif days > 90:
            return True, (
                f"That's a {days}-day adventure! "
                f"I'll plan an extended itinerary."
            )
        return True, ""

    def validate_passengers(self, count: int) -> tuple:
        """Validate passenger count."""
        if not isinstance(count, (int, float)):
            return False, "Invalid passenger count."
        count = int(count)
        if count <= 0:
            return False, "Need at least 1 traveler!"
        elif count > 100:
            return False, (
                f"{count} people is very large. "
                f"Consider a group travel specialist."
            )
        elif count > 20:
            return True, (
                f"Large group of {count} - "
                f"focusing on group-friendly options!"
            )
        return True, ""

    def sanitize_location(self, location: str) -> str:
        """Clean and validate a location string."""
        if not location:
            return ""
        location = re.sub(r'[^a-zA-Z\s,\-\.]', '', location)
        location = location.strip()
        if HAS_RAPIDFUZZ and len(location) >= 3:
            match = process.extractOne(
                location.title(),
                KNOWN_CITIES,
                scorer=fuzz.ratio,
                score_cutoff=85
            )
            if match:
                return match[0]
        return location.title()

    def is_general_knowledge_query(self, message: str) -> bool:
        """Check if this is a general knowledge question."""
        message_lower = message.lower()
        general_patterns = [
            r'^what is (?!the (best|cheapest|closest))',
            r'^who is ',
            r'^how does ',
            r'^explain ',
            r'^define ',
        ]
        for pattern in general_patterns:
            if re.search(pattern, message_lower):
                if not any(
                    kw in message_lower for kw in TRAVEL_KEYWORDS
                ):
                    return True
        return False

    def get_session_stats(self) -> dict:
        """Get validation statistics for this session."""
        total = sum(self.message_counts.values())
        unique = len(self.message_counts)
        repeated = sum(
            1 for c in self.message_counts.values() if c > 1
        )
        duration_mins = (
            datetime.now() - self.session_start
        ).seconds // 60

        return {
            "total_messages": total,
            "unique_messages": unique,
            "repeated_messages": repeated,
            "session_duration_mins": duration_mins,
        }