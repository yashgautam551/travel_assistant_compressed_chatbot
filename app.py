"""
Gradio Chat Interface
=====================
Full chatbot UI for the Context Compression Travel Agent.
- Side-by-side baseline vs compressed comparison
- Auto session persistence
- Distortion rate display

Run: python app.py
"""

import gradio as gr
import json
import os
import time
from datetime import datetime
from rich.console import Console

console = Console()

# ── Initialize Agents ─────────────────────────────────────────────────────────
from agent.travel_agent import TravelAgent

# Global agent instances
agent = TravelAgent(baseline_mode=False)
baseline_agent = TravelAgent(baseline_mode=True)

# Auto-load previous session if exists
SESSION_PATH = "auto_session.json"
if os.path.exists(SESSION_PATH):
    loaded = agent.load_session(SESSION_PATH)
    if loaded:
        console.print("[green]✓ Previous session auto-loaded[/green]")


# ── Core Chat Functions ───────────────────────────────────────────────────────

def chat_compressed(message: str, history: list) -> tuple:
    """Chat with compressed agent."""
    if not message.strip():
        return history, "", get_memory_display(), get_stats_display()

    try:
        response, metadata = agent.chat(message)

        turn = metadata.get("turn", 0)
        tool_calls = len(metadata.get("tool_calls", []))
        stale = "⚡" if metadata.get("stale_detected") else ""
        facts = len(metadata.get("facts_extracted", {}))

        footer = (
            f"\n\n---\n"
            f"*🟢 COMPRESSED | Turn {turn} | "
            f"Tools: {tool_calls} | Facts: +{facts} {stale}*"
        )
        full_response = response + footer
        history.append((message, full_response))

        # Auto-save session after every turn
        agent.save_session(SESSION_PATH)

    except Exception as e:
        error_msg = f"❌ Error: {str(e)}"
        history.append((message, error_msg))
        console.print(f"[red]Chat error: {e}[/red]")

    return (
        history,
        "",
        get_memory_display(),
        get_stats_display()
    )


def chat_baseline(message: str, history: list) -> tuple:
    """Chat with baseline agent (no compression)."""
    if not message.strip():
        return history, "", get_baseline_stats()

    try:
        response, metadata = baseline_agent.chat(message)

        turn = metadata.get("turn", 0)
        tool_calls = len(metadata.get("tool_calls", []))

        footer = (
            f"\n\n---\n"
            f"*🔴 BASELINE (no compression) | Turn {turn} | "
            f"Tools: {tool_calls}*"
        )
        full_response = response + footer
        history.append((message, full_response))

    except Exception as e:
        error_msg = f"❌ Error: {str(e)}"
        history.append((message, error_msg))

    return (
        history,
        "",
        get_baseline_stats()
    )


def chat_both(message: str, comp_history: list, base_history: list) -> tuple:
    """
    Send same message to BOTH agents simultaneously.
    Shows side-by-side comparison.
    """
    if not message.strip():
        return comp_history, base_history, "", get_memory_display(), get_stats_display(), get_baseline_stats()

    # Run compressed agent
    try:
        comp_response, comp_meta = agent.chat(message)
        turn = comp_meta.get("turn", 0)
        tool_calls = len(comp_meta.get("tool_calls", []))
        stale = "⚡" if comp_meta.get("stale_detected") else ""
        facts = len(comp_meta.get("facts_extracted", {}))

        comp_footer = (
            f"\n\n---\n"
            f"*🟢 COMPRESSED | Turn {turn} | Tools: {tool_calls} | Facts: +{facts} {stale}*"
        )
        comp_history.append((message, comp_response + comp_footer))
        agent.save_session(SESSION_PATH)

    except Exception as e:
        comp_history.append((message, f"❌ Compressed Error: {str(e)}"))

    # Run baseline agent
    try:
        base_response, base_meta = baseline_agent.chat(message)
        turn_b = base_meta.get("turn", 0)
        tools_b = len(base_meta.get("tool_calls", []))

        base_footer = (
            f"\n\n---\n"
            f"*🔴 BASELINE | Turn {turn_b} | Tools: {tools_b}*"
        )
        base_history.append((message, base_response + base_footer))

    except Exception as e:
        base_history.append((message, f"❌ Baseline Error: {str(e)}"))

    return (
        comp_history,
        base_history,
        "",
        get_memory_display(),
        get_stats_display(),
        get_baseline_stats()
    )


# ── Display Functions ─────────────────────────────────────────────────────────

def get_memory_display() -> str:
    """Get current memory state."""
    try:
        return agent.get_memory_snapshot()
    except Exception:
        return "Memory not available yet. Start chatting!"


def get_stats_display() -> str:
    """Get compressed agent stats with distortion rate."""
    try:
        comp_stats = agent.tool_compressor.get_compression_stats()
        assembly_stats = agent.assembler.get_assembly_stats()
        mem_stats = agent.memory.get_compression_stats()

        # Calculate distortion rate
        facts_extracted = mem_stats.get("facts_extracted", 0)
        facts_invalidated = mem_stats.get("facts_invalidated", 0)
        facts_stored = mem_stats.get("facts_stored", 0)

        distortion_rate = 0.0
        if facts_extracted > 0:
            # Distortion = facts that were lost/wrong / total extracted
            distortion_rate = (facts_invalidated / facts_extracted) * 100

        omission_rate = 0.0
        if facts_extracted > 0:
            omission_rate = max(0, (facts_extracted - facts_stored) / facts_extracted * 100)

        lines = [
            "=== 🗜️ COMPRESSION STATS ===",
            f"Tool calls compressed : {comp_stats.get('total_calls', 0)}",
            f"Original tokens       : {comp_stats.get('total_original_tokens', 0):,}",
            f"Compressed tokens     : {comp_stats.get('total_compressed_tokens', 0):,}",
            f"Tokens saved          : {comp_stats.get('tokens_saved', 0):,}",
            f"Avg compression ratio : {comp_stats.get('avg_compression_ratio', 0):.0%}",
            "",
            "=== 📊 CONTEXT STATS ===",
            f"Avg tokens/turn  : {assembly_stats.get('avg_tokens_per_turn', 0)}",
            f"Max tokens seen  : {assembly_stats.get('max_tokens', 0)}",
            f"Token limit      : {assembly_stats.get('token_limit', 0)}",
            f"Avg utilization  : {assembly_stats.get('avg_utilization_pct', 0)}%",
            f"Total assemblies : {assembly_stats.get('total_assemblies', 0)}",
            "",
            "=== 🧠 MEMORY STATS ===",
            f"Facts extracted    : {facts_extracted}",
            f"Facts stored       : {facts_stored}",
            f"Facts invalidated  : {facts_invalidated}",
            f"Critical constraints: {mem_stats.get('critical_constraints', 0)}",
            f"Confirmed bookings : {mem_stats.get('confirmed_bookings', 0)}",
            f"Semantic chunks    : {agent.retriever.get_index_size()}",
            f"Buffer turns       : {agent.buffer.get_turn_count()}",
            "",
            "=== 🎯 QUALITY METRICS ===",
            f"Distortion rate  : {distortion_rate:.1f}%",
            f"Omission rate    : {omission_rate:.1f}%",
            f"Retention rate   : {100 - omission_rate:.1f}%",
        ]
        return "\n".join(lines)
    except Exception as e:
        return f"Stats not available yet.\nError: {e}"


def get_baseline_stats() -> str:
    """Get baseline agent stats for comparison."""
    try:
        mem_stats = baseline_agent.memory.get_compression_stats()
        assembly_stats = baseline_agent.assembler.get_assembly_stats()

        lines = [
            "=== 🔴 BASELINE STATS ===",
            "(No compression applied)",
            "",
            f"Avg tokens/turn  : {assembly_stats.get('avg_tokens_per_turn', 0)}",
            f"Max tokens seen  : {assembly_stats.get('max_tokens', 0)}",
            f"Token limit      : {assembly_stats.get('token_limit', 0)}",
            f"Avg utilization  : {assembly_stats.get('avg_utilization_pct', 0)}%",
            "",
            f"Facts stored     : {mem_stats.get('facts_stored', 0)}",
            f"Critical constraints: {mem_stats.get('critical_constraints', 0)}",
            "",
            "=== ⚖️ COMPARISON ===",
        ]

        # Add comparison if both have data
        comp_assembly = agent.assembler.get_assembly_stats()
        base_assembly = baseline_agent.assembler.get_assembly_stats()

        comp_avg = comp_assembly.get("avg_tokens_per_turn", 0)
        base_avg = base_assembly.get("avg_tokens_per_turn", 0)

        if comp_avg > 0 and base_avg > 0:
            token_savings = base_avg - comp_avg
            pct_savings = (token_savings / base_avg) * 100 if base_avg > 0 else 0
            lines.append(f"Compressed avg   : {comp_avg} tokens/turn")
            lines.append(f"Baseline avg     : {base_avg} tokens/turn")
            lines.append(f"Token savings    : {token_savings} ({pct_savings:.1f}%)")
        else:
            lines.append("Send same message to both agents to compare!")

        return "\n".join(lines)
    except Exception as e:
        return f"Baseline stats not available.\nError: {e}"


def reset_compressed() -> tuple:
    """Reset compressed agent."""
    agent.reset()
    if os.path.exists(SESSION_PATH):
        os.remove(SESSION_PATH)
    return [], "", "Memory cleared!", "Stats reset."


def reset_baseline() -> tuple:
    """Reset baseline agent."""
    baseline_agent.reset()
    return [], "", "Baseline reset."


def reset_both() -> tuple:
    """Reset both agents."""
    agent.reset()
    baseline_agent.reset()
    if os.path.exists(SESSION_PATH):
        os.remove(SESSION_PATH)
    return [], [], "", "Both agents reset!", "Stats reset.", "Baseline reset."


def save_session_manual() -> str:
    """Manually save session with timestamp."""
    path = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    agent.save_session(path)
    return f"✅ Session saved to {path}"


def load_session_file(path: str) -> str:
    """Load session from given path."""
    if not path:
        return "❌ Please enter a file path"
    if not os.path.exists(path):
        return f"❌ File not found: {path}"
    success = agent.load_session(path)
    return f"✅ Session loaded from {path}" if success else f"❌ Failed to load {path}"


# ── Example Messages ──────────────────────────────────────────────────────────

EXAMPLE_MESSAGES = [
    "I want to plan a 5-day trip to Tokyo and Kyoto. Budget is $3,000. I'm severely allergic to shellfish.",
    "Find me flights from New York to Tokyo",
    "What hotels do you recommend in Tokyo for my budget?",
    "Find the best restaurants in the Tsukiji area of Tokyo",
    "Actually, scratch Japan entirely. Let's plan Switzerland instead - I want mountains!",
    "I'm planning Rome and Florence, 7 days, $2,500 budget as a solo traveler",
    "I want a relaxing trip with max 2 activities per day. No packed schedules.",
    "What's my current budget status?",
    "Summarize my trip plan so far",
    "I have a business meeting in Paris on Wednesday at 2pm. When should I travel to Amsterdam?",
    "Book all of these activities for my 3-day trip",
    "Plan a 6-day trip: 3 days Paris, 3 days Amsterdam. I have a meeting Wednesday 2pm near Eiffel Tower.",
]


# ── Build UI ──────────────────────────────────────────────────────────────────

def build_ui():

    with gr.Blocks(title="🌍 Travel Agent - Context Compression") as demo:

        # ── Header ────────────────────────────────────────────────────────────
        gr.Markdown("""
        # 🌍 AI Travel Agent — Context Compression System
        ### Industry-grade memory management for long-horizon AI agents

        **6-Component CCM:** Structured Memory • Episodic Buffer • Semantic Retrieval •
        Tool Compressor • Stale Detector • Context Assembler
        """)

        # ── Tabs ──────────────────────────────────────────────────────────────
        with gr.Tabs():

            # ════════════════════════════════════════════════════════════════
            # TAB 1: Compressed Agent (Main)
            # ════════════════════════════════════════════════════════════════
            with gr.TabItem("🟢 Compressed Agent"):

                gr.Markdown("""
                ### Chat with the Context Compression Module active
                The agent remembers preferences, tracks budget, detects stale context,
                and compresses tool outputs automatically.
                """)

                with gr.Row():
                    with gr.Column(scale=3):
                        comp_chatbot = gr.Chatbot(
                            label="🟢 Compressed Agent Chat",
                            height=480,
                            show_label=True,
                        )
                        with gr.Row():
                            comp_input = gr.Textbox(
                                placeholder="Type your message here...",
                                label="Your Message",
                                lines=2,
                                scale=4
                            )
                            comp_send = gr.Button("Send 🚀", variant="primary", scale=1)

                        with gr.Row():
                            comp_reset = gr.Button("🔄 Reset", variant="secondary")
                            comp_save = gr.Button("💾 Save Session", variant="secondary")

                        comp_save_status = gr.Textbox(
                            label="Session Status",
                            interactive=False,
                            lines=1
                        )

                        gr.Markdown("### 💡 Quick Examples:")
                        gr.Examples(
                            examples=[[ex] for ex in EXAMPLE_MESSAGES],
                            inputs=comp_input,
                        )

                    with gr.Column(scale=2):
                        gr.Markdown("### 🧠 Live Memory State")
                        comp_memory = gr.Textbox(
                            label="What the agent currently remembers",
                            value="Start chatting to see memory!",
                            lines=14,
                            interactive=False
                        )
                        gr.Markdown("### 📊 Compression Metrics")
                        comp_stats = gr.Textbox(
                            label="Real-time compression statistics",
                            value="Stats appear after first message",
                            lines=16,
                            interactive=False
                        )
                        comp_refresh = gr.Button("🔃 Refresh", variant="secondary")

            # ════════════════════════════════════════════════════════════════
            # TAB 2: Side-by-Side Comparison
            # ════════════════════════════════════════════════════════════════
            with gr.TabItem("⚖️ Side-by-Side Comparison"):

                gr.Markdown("""
                ### Send the SAME message to both agents simultaneously
                See how **compressed** vs **baseline** agents handle the same conversation.

                **Key differences to watch:**
                - 🟢 Compressed: Remembers allergy, budget, preferences across turns
                - 🔴 Baseline: May forget critical facts as context grows
                """)

                with gr.Row():
                    both_input = gr.Textbox(
                        placeholder="Type message - sent to BOTH agents at once...",
                        label="Message (sent to both agents)",
                        lines=2,
                        scale=4
                    )
                    both_send = gr.Button("Send to Both ⚡", variant="primary", scale=1)

                with gr.Row():
                    both_reset = gr.Button("🔄 Reset Both Agents", variant="secondary")

                with gr.Row():
                    # Left: Compressed
                    with gr.Column():
                        gr.Markdown("## 🟢 Compressed Agent")
                        both_comp_chat = gr.Chatbot(
                            label="With Context Compression",
                            height=450,
                            show_label=True,
                        )
                        both_comp_stats = gr.Textbox(
                            label="📊 Compression Stats",
                            lines=10,
                            interactive=False,
                            value="Stats appear after messages"
                        )

                    # Right: Baseline
                    with gr.Column():
                        gr.Markdown("## 🔴 Baseline Agent (No Compression)")
                        both_base_chat = gr.Chatbot(
                            label="Without Context Compression",
                            height=450,
                            show_label=True,
                        )
                        both_base_stats = gr.Textbox(
                            label="📊 Baseline Stats + Comparison",
                            lines=10,
                            interactive=False,
                            value="Stats appear after messages"
                        )

                gr.Markdown("""
                ### 🧪 Recommended Test Sequence for Comparison:
                | Step | Message | What to Watch |
                |------|---------|---------------|
                | 1 | "Plan a 5-day Tokyo trip, budget $3000, I'm allergic to shellfish" | Both agents start fresh |
                | 2 | "Find flights to Tokyo" | Watch token usage |
                | 3 | "Find hotels in Tokyo" | More tools = more context |
                | 4-10 | Keep asking about activities, weather, restaurants | Context grows |
                | 11 | "Find dinner in Tsukiji area" | 🔴 Baseline may forget allergy! |
                | 12 | "What's my remaining budget?" | 🔴 Baseline may lose track |
                """)

            # ════════════════════════════════════════════════════════════════
            # TAB 3: Memory Inspector
            # ════════════════════════════════════════════════════════════════
            with gr.TabItem("🧠 Memory Inspector"):

                gr.Markdown("""
                ### Inspect what the agent remembers and why
                This shows the internal state of all memory components.
                """)

                with gr.Row():
                    inspect_refresh = gr.Button(
                        "🔃 Refresh All Memory Views",
                        variant="primary"
                    )

                with gr.Row():
                    with gr.Column():
                        gr.Markdown("### 📋 Structured Memory (Critical Facts)")
                        mem_snapshot = gr.Textbox(
                            label="Structured Memory State",
                            lines=20,
                            interactive=False,
                            value="Click Refresh to see memory state"
                        )

                    with gr.Column():
                        gr.Markdown("### 📊 Full Compression Report")
                        mem_stats_full = gr.Textbox(
                            label="Compression Statistics",
                            lines=20,
                            interactive=False,
                            value="Click Refresh to see stats"
                        )

                with gr.Row():
                    with gr.Column():
                        gr.Markdown("### 💾 Session Management")

                        with gr.Row():
                            session_save_btn = gr.Button("💾 Save Session", variant="primary")
                            session_status = gr.Textbox(
                                label="Status",
                                interactive=False,
                                lines=1
                            )

                        session_load_path = gr.Textbox(
                            label="Load Session Path",
                            placeholder="e.g., session_20260101_120000.json",
                            lines=1
                        )
                        session_load_btn = gr.Button("📂 Load Session", variant="secondary")
                        session_load_status = gr.Textbox(
                            label="Load Status",
                            interactive=False,
                            lines=1
                        )

                    with gr.Column():
                        gr.Markdown("### 🔬 Architecture Reference")
                        gr.Markdown("""
                        ```
                        USER MESSAGE
                              ↓
                        ┌─────────────────────────┐
                        │   STALE DETECTOR        │ ← Detects pivots/cancellations
                        └────────────┬────────────┘
                                     ↓
                        ┌─────────────────────────┐
                        │   FACT EXTRACTOR        │ ← Budget, allergies, prefs
                        └────────────┬────────────┘
                                     ↓
                        ┌─────────────────────────┐
                        │   CONTEXT ASSEMBLER     │
                        │  ┌───────────────────┐  │
                        │  │ Structured Memory │  │ ← Critical facts always injected
                        │  │ Episodic Buffer   │  │ ← Last 8 turns
                        │  │ Semantic Retrieval│  │ ← Relevant past context
                        │  │ Tool Results      │  │ ← Compressed outputs
                        │  └───────────────────┘  │
                        └────────────┬────────────┘
                                     ↓
                        ┌─────────────────────────┐
                        │   LLM (Groq llama3)     │
                        └────────────┬────────────┘
                                     ↓
                        ┌─────────────────────────┐
                        │   TOOL COMPRESSOR       │ ← 2000→200 tokens
                        └────────────┬────────────┘
                                     ↓
                               RESPONSE
                        ```
                        """)

            # ════════════════════════════════════════════════════════════════
            # TAB 4: Evaluation
            # ════════════════════════════════════════════════════════════════
            with gr.TabItem("📋 Evaluation"):

                gr.Markdown("""
                ### Run the Evaluation Suite
                Tests all 5 scenarios from the Problem Statement.
                Each test validates memory retention, stale detection, and cross-reference reasoning.
                """)

                gr.Markdown("""
                | Test | Turns | What it validates |
                |------|-------|-------------------|
                | **Test A** - Forgotten Allergy | 16 | Shellfish allergy remembered across many turns |
                | **Test B** - Budget Anchor | 15 | Running spend tracked, warns when tight |
                | **Test C** - The Pivot | 25 | Zero Bali leakage after switching to Switzerland |
                | **Test D** - Logistics Puzzle | 15 | Meeting constraint drives travel timing advice |
                | **Test E** - Contradiction Detector | 20 | Push back on 15 activities vs max-2-per-day |
                """)

                gr.Markdown("""
                ### To run evaluation, use the terminal:

                ```bash
                # Run compressed agent only (fast ~10 min)
                python run_evaluation.py

                # Run full comparison compressed + baseline (~25 min)
                python run_evaluation.py --compare

                # Run single test
                python run_evaluation.py --test test_a_forgotten_allergy

                # List all tests
                python run_evaluation.py --list
                ```

                Results saved to `evaluation_results.json`
                """)

                gr.Markdown("""
                ### Quality Metrics Explained

                | Metric | Formula | Good Value |
                |--------|---------|------------|
                | **Compression Ratio** | 1 - (compressed/original) tokens | > 60% |
                | **Retention Rate** | facts_stored / facts_extracted | > 90% |
                | **Distortion Rate** | facts_invalidated / facts_extracted | < 10% |
                | **Omission Rate** | (extracted - stored) / extracted | < 10% |
                | **Task Success** | assertions_passed / total_assertions | > 80% |
                """)

        # ── Footer ────────────────────────────────────────────────────────────
        gr.Markdown("""
        ---
        ### 📦 System Components
        | Component | File | Role |
        |-----------|------|------|
        | Structured Memory | `memory/structured_memory.py` | Stores facts, budget, constraints |
        | Episodic Buffer | `memory/episodic_buffer.py` | Sliding window of recent turns |
        | Stale Detector | `memory/stale_detector.py` | Detects user overrides/pivots |
        | Tool Compressor | `compression/tool_trace_compressor.py` | 2000→200 token compression |
        | Semantic Retriever | `compression/semantic_retriever.py` | Finds relevant past context |
        | Context Assembler | `compression/context_assembler.py` | Builds optimal context window |
        | Travel Agent | `agent/travel_agent.py` | Main agent orchestration loop |
        | Tools | `agent/tools.py` | 5 travel tools with realistic data |
        """)

        # ══════════════════════════════════════════════════════════════════════
        # Event Handlers
        # ══════════════════════════════════════════════════════════════════════

        # Tab 1: Compressed agent
        comp_send.click(
            fn=chat_compressed,
            inputs=[comp_input, comp_chatbot],
            outputs=[comp_chatbot, comp_input, comp_memory, comp_stats]
        )
        comp_input.submit(
            fn=chat_compressed,
            inputs=[comp_input, comp_chatbot],
            outputs=[comp_chatbot, comp_input, comp_memory, comp_stats]
        )
        comp_reset.click(
            fn=reset_compressed,
            outputs=[comp_chatbot, comp_input, comp_memory, comp_stats]
        )
        comp_save.click(
            fn=save_session_manual,
            outputs=[comp_save_status]
        )
        comp_refresh.click(
            fn=lambda: (get_memory_display(), get_stats_display()),
            outputs=[comp_memory, comp_stats]
        )

        # Tab 2: Side-by-side
        both_send.click(
            fn=chat_both,
            inputs=[both_input, both_comp_chat, both_base_chat],
            outputs=[
                both_comp_chat,
                both_base_chat,
                both_input,
                comp_memory,
                both_comp_stats,
                both_base_stats
            ]
        )
        both_input.submit(
            fn=chat_both,
            inputs=[both_input, both_comp_chat, both_base_chat],
            outputs=[
                both_comp_chat,
                both_base_chat,
                both_input,
                comp_memory,
                both_comp_stats,
                both_base_stats
            ]
        )
        both_reset.click(
            fn=reset_both,
            outputs=[
                both_comp_chat,
                both_base_chat,
                both_input,
                comp_memory,
                both_comp_stats,
                both_base_stats
            ]
        )

        # Tab 3: Memory inspector
        inspect_refresh.click(
            fn=lambda: (get_memory_display(), get_stats_display()),
            outputs=[mem_snapshot, mem_stats_full]
        )
        session_save_btn.click(
            fn=save_session_manual,
            outputs=[session_status]
        )
        session_load_btn.click(
            fn=load_session_file,
            inputs=[session_load_path],
            outputs=[session_load_status]
        )

    return demo


# ── Main ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    console.print("[bold green]Starting Travel Agent Chat Interface...[/bold green]")

    demo = build_ui()
    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        show_error=True,
        inbrowser=True,
        theme=gr.themes.Soft(),
    )