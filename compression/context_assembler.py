# """
# Context Assembler
# =================
# The brain of the compression system.
# Assembles the final context window sent to the LLM on every turn.

# Architecture:
# ┌─────────────────────────────────────────────────┐
# │              FINAL CONTEXT WINDOW                │
# ├─────────────────────────────────────────────────┤
# │ 1. SYSTEM PROMPT (agent instructions)   ~500 tok │
# │ 2. CRITICAL FACTS (structured memory)   ~400 tok │
# │ 3. BUDGET STATUS (always fresh)         ~150 tok │
# │ 4. RELEVANT HISTORY (semantic retrieval)~500 tok │
# │ 5. RECENT TURNS (episodic buffer)      ~2000 tok │
# │ 6. TOOL RESULTS (compressed)           ~1000 tok │
# │ TOTAL TARGET: ~4500/6000 tokens                  │
# └─────────────────────────────────────────────────┘

# Without compression: raw history = 10000+ tokens
# With compression: structured assembly = ~4500 tokens
# """

import tiktoken
from rich.console import Console
from rich.panel import Panel

import config
from memory.structured_memory import StructuredMemoryManager
from memory.episodic_buffer import EpisodicBuffer
from memory.stale_detector import StaleContextDetector
from compression.tool_trace_compressor import ToolTraceCompressor
from compression.semantic_retriever import SemanticRetriever

console = Console()


class ContextAssembler:
    """
    Assembles compressed, prioritized context for each LLM call.
    This sits between the agent and the LLM.
    """

    # Token budgets for each context section
    BUDGET = {
        "system_prompt": 600,
        "critical_facts": 500,
        "budget_status": 200,
        "semantic_retrieval": 600,
        "recent_turns": 2500,
        "tool_results": 1200,
        "safety_margin": 400,
    }

    def __init__(
        self,
        memory_manager: StructuredMemoryManager,
        episodic_buffer: EpisodicBuffer,
        stale_detector: StaleContextDetector,
        tool_compressor: ToolTraceCompressor,
        semantic_retriever: "SemanticRetriever"
    ):
        self.memory = memory_manager
        self.buffer = episodic_buffer
        self.stale_detector = stale_detector
        self.tool_compressor = tool_compressor
        self.retriever = semantic_retriever

        self.assembly_log: list[dict] = []
        self._baseline_mode = False  # For A/B comparison

    def set_baseline_mode(self, enabled: bool):
        """
        Switch to baseline mode (no compression).
        Used for before/after comparison.
        """
        self._baseline_mode = enabled
        mode = "BASELINE (no compression)" if enabled else "COMPRESSED"
        console.print(f"  [bold]Context Mode: {mode}[/bold]")

    def assemble_context(self, current_query: str, system_prompt: str) -> list[dict]:
        """
        Build the complete message list for the LLM.
        Returns: list of {role, content} dicts ready for API call.
        """
        if self._baseline_mode:
            return self._assemble_baseline(system_prompt)

        return self._assemble_compressed(current_query, system_prompt)

    def _assemble_compressed(self, current_query: str, system_prompt: str) -> list[dict]:
        """
        Build intelligently compressed context.
        Each section has a token budget.
        """
        sections = []
        token_usage = {}

        # ── Section 1: System Prompt ───────────────────────────────────────────
        system_content = system_prompt
        token_usage["system"] = self._count_tokens(system_content)

        # ── Section 2: Critical Facts Block ───────────────────────────────────
        critical_facts = self.memory.get_critical_facts()
        if critical_facts:
            facts_block = f"""
# ╔══════════════════════════════════════════════════╗
# ║         PERSISTENT MEMORY - ALWAYS FOLLOW        ║
# ╚══════════════════════════════════════════════════╝
# {critical_facts}
# ══════════════════════════════════════════════════"""
            sections.append(("critical_facts", facts_block))
            token_usage["critical_facts"] = self._count_tokens(facts_block)

        # ── Section 3: Budget Status (if budget exists) ────────────────────────
        if self.memory.memory.total_budget is not None:
            budget_text = self.memory.get_budget_summary()
            budget_block = f"\n[LIVE BUDGET TRACKER]\n{budget_text}\n"
            sections.append(("budget", budget_block))
            token_usage["budget"] = self._count_tokens(budget_block)

        # ── Section 4: Semantically Retrieved History ──────────────────────────
        retrieved = self.retriever.retrieve(current_query, top_k=config.SEMANTIC_TOP_K)
        if retrieved:
            retrieved_block = "\n[RELEVANT PAST CONTEXT - Semantically Retrieved]\n"
            retrieved_block += "\n---\n".join(retrieved)
            retrieved_block += "\n"
            sections.append(("retrieved", retrieved_block))
            token_usage["retrieved"] = self._count_tokens(retrieved_block)

        # ── Section 5: Recent Episodic Buffer ──────────────────────────────────
        recent_context = self.buffer.get_recent_context(
            max_tokens=self.BUDGET["recent_turns"]
        )
        if recent_context:
            sections.append(("recent", recent_context))
            token_usage["recent"] = self._count_tokens(recent_context)

        # ── Assemble Final System Message ──────────────────────────────────────
        combined_context = system_content + "\n\n"
        combined_context += "\n".join(content for _, content in sections)

        total_tokens = self._count_tokens(combined_context)

        # Log assembly stats
        self.assembly_log.append({
            "query": current_query[:50],
            "total_tokens": total_tokens,
            "sections": token_usage,
            "turn": self.buffer.current_turn_number
        })

        self._print_assembly_summary(token_usage, total_tokens)

        # Build message list from buffer turns
        messages = [{"role": "system", "content": combined_context}]

        # Add recent turns from buffer as actual messages
        for turn in self.buffer.turns[-6:]:  # Last 6 turns as messages
            if turn.role in ("user", "assistant"):
                messages.append({
                    "role": turn.role,
                    "content": turn.content
                })

        return messages

    def _assemble_baseline(self, system_prompt: str) -> list[dict]:
        """
        BASELINE: Naive context stuffing.
        Dumps entire raw history without compression.
        Used for comparison to show degradation.
        """
        messages = [{"role": "system", "content": system_prompt}]

        # Dump ALL turns uncompressed
        for turn in self.buffer.turns:
            if turn.role in ("user", "assistant"):
                messages.append({
                    "role": turn.role,
                    "content": turn.original_content or turn.content
                })

        total_tokens = sum(self._count_tokens(m["content"]) for m in messages)
        console.print(f"  [red]⚠ BASELINE MODE: {total_tokens} tokens (uncompressed)[/red]")

        return messages

    def _print_assembly_summary(self, token_usage: dict, total: int):
        """Print a clean summary of context assembly."""
        max_tokens = config.MAX_CONTEXT_TOKENS
        pct = (total / max_tokens) * 100
        color = "green" if pct < 70 else "yellow" if pct < 90 else "red"

        parts = " | ".join(f"{k}: {v}" for k, v in token_usage.items())
        console.print(
            f"  [dim]Context assembled:[/dim] [{color}]{total}/{max_tokens} tokens ({pct:.0f}%)[/{color}] | {parts}"
        )

    def _count_tokens(self, text: str) -> int:
        try:
            enc = tiktoken.get_encoding("cl100k_base")
            return len(enc.encode(text))
        except Exception:
            return len(text.split())

    def get_assembly_stats(self) -> dict:
        """Return aggregated assembly statistics."""
        if not self.assembly_log:
            return {}

        avg_tokens = sum(a["total_tokens"] for a in self.assembly_log) / len(self.assembly_log)
        max_tokens = max(a["total_tokens"] for a in self.assembly_log)
        min_tokens = min(a["total_tokens"] for a in self.assembly_log)

        return {
            "total_assemblies": len(self.assembly_log),
            "avg_tokens_per_turn": round(avg_tokens),
            "max_tokens": max_tokens,
            "min_tokens": min_tokens,
            "token_limit": config.MAX_CONTEXT_TOKENS,
            "avg_utilization_pct": round((avg_tokens / config.MAX_CONTEXT_TOKENS) * 100, 1)
        }