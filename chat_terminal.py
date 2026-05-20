"""
Terminal Chat Interface
=======================
Talk directly to the Travel Agent from VS Code terminal.
No browser needed - pure terminal conversation.

Run: python chat_terminal.py
"""

import os
import sys
import time
from datetime import datetime
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.markdown import Markdown
from rich.text import Text
from rich.prompt import Prompt
from rich.spinner import Spinner
from rich.live import Live

console = Console()


# ── Welcome Banner ────────────────────────────────────────────────────────────

def print_welcome():
    console.print()
    console.print(Panel(
        """[bold cyan]🌍 AI Travel Concierge[/bold cyan]
[dim]Powered by Context Compression Module + Groq LLaMA3[/dim]

[green]I can help you with:[/green]
  ✈  Flight searches & booking advice
  🏨  Hotel recommendations for any budget
  🍽  Restaurant suggestions (with dietary awareness)
  🎯  Activities & attraction planning
  💰  Budget tracking & alerts
  🌤  Weather forecasts & packing tips
  🗺  Multi-city trip logistics

[yellow]Special capabilities:[/yellow]
  🧠  Remembers your preferences across the entire conversation
  ⚠️  Never forgets allergies or dietary restrictions
  💸  Tracks your budget in real-time
  🔄  Handles plan changes gracefully
  🔗  Connects facts from distant parts of our conversation

[dim]Type 'help' for commands | 'quit' to exit | 'memory' to see what I remember[/dim]""",
        title="[bold]Welcome to Your Personal Travel Agent[/bold]",
        border_style="cyan",
        padding=(1, 2)
    ))
    console.print()


def print_help():
    console.print(Panel(
        """[bold]Available Commands:[/bold]

  [cyan]help[/cyan]          - Show this help message
  [cyan]memory[/cyan]        - Show what the agent currently remembers
  [cyan]stats[/cyan]         - Show compression statistics
  [cyan]budget[/cyan]        - Show current budget status
  [cyan]reset[/cyan]         - Start a fresh conversation
  [cyan]save[/cyan]          - Save current session to file
  [cyan]history[/cyan]       - Show recent conversation turns
  [cyan]quit / exit[/cyan]   - Exit the chat

[bold]Example conversations to try:[/bold]

  [green]Basic trip planning:[/green]
  "I want to plan a 7-day trip to Japan with a $3000 budget"

  [green]Test memory (allergy):[/green]
  First say: "I'm severely allergic to shellfish"
  Later say: "Find restaurants in the Tsukiji area"

  [green]Test budget tracking:[/green]
  "My budget is $2500. Book flights for $590 and hotel for $400"
  Then: "What's my remaining budget?"

  [green]Test pivot/stale detection:[/green]
  "Plan a Bali beach vacation"
  Then: "Actually scratch Bali, let's do Switzerland instead"
  Then: "Summarize my trip"

  [green]Test constraint enforcement:[/green]
  "I want a relaxing trip, max 2 activities per day"
  Then: "Book all 15 activities we discussed"

  [green]Test logistics reasoning:[/green]
  "I have a meeting in Paris on Wednesday at 2pm near the Eiffel Tower"
  Then: "When should I take the train to Amsterdam?" """,
        title="[bold]Help & Commands[/bold]",
        border_style="yellow",
        padding=(1, 2)
    ))


# ── Thinking Animation ────────────────────────────────────────────────────────

def show_thinking():
    """Show animated thinking indicator."""
    with Live(
        Text("🤔 Thinking...", style="dim italic"),
        refresh_per_second=4,
        transient=True
    ):
        time.sleep(0.3)


# ── Response Formatter ────────────────────────────────────────────────────────

def format_agent_response(response: str, metadata: dict) -> None:
    """Print agent response in a nicely formatted panel."""

    # Extract metadata
    turn = metadata.get("turn", 0)
    tool_calls = metadata.get("tool_calls", [])
    stale = metadata.get("stale_detected", False)
    facts = metadata.get("facts_extracted", {})
    mode = metadata.get("mode", "compressed")

    # Build status line
    status_parts = []
    status_parts.append(f"Turn {turn}")

    if tool_calls:
        tool_names = [t.get("tool", "") for t in tool_calls]
        status_parts.append(f"🔧 Used: {', '.join(tool_names)}")

    if facts:
        fact_list = list(facts.keys())
        status_parts.append(f"🧠 Learned: {', '.join(fact_list)}")

    if stale:
        status_parts.append("⚡ Old context invalidated")

    # Token savings
    comp_stats = metadata.get("compression_stats", {})
    tokens_saved = comp_stats.get("tokens_saved", 0)
    if tokens_saved > 0:
        status_parts.append(f"🗜 Saved {tokens_saved:,} tokens")

    status_line = " | ".join(status_parts)

    # Print response
    console.print()
    console.print(Panel(
        response,
        title=f"[bold green]🤖 Travel Agent[/bold green]",
        subtitle=f"[dim]{status_line}[/dim]",
        border_style="green",
        padding=(1, 2)
    ))
    console.print()


def format_user_message(message: str) -> None:
    """Print user message."""
    console.print()
    console.print(Panel(
        f"[white]{message}[/white]",
        title="[bold blue]👤 You[/bold blue]",
        border_style="blue",
        padding=(0, 2)
    ))


# ── Memory Display ────────────────────────────────────────────────────────────

def display_memory(agent) -> None:
    """Display current memory state."""
    snapshot = agent.get_memory_snapshot()
    console.print(Panel(
        snapshot,
        title="[bold magenta]🧠 Current Memory State[/bold magenta]",
        border_style="magenta",
        padding=(1, 2)
    ))


def display_stats(agent) -> None:
    """Display compression statistics."""
    comp_stats = agent.tool_compressor.get_compression_stats()
    assembly_stats = agent.assembler.get_assembly_stats()
    mem_stats = agent.memory.get_compression_stats()

    # Distortion rate
    facts_extracted = mem_stats.get("facts_extracted", 0)
    facts_stored = mem_stats.get("facts_stored", 0)
    facts_invalidated = mem_stats.get("facts_invalidated", 0)

    distortion = (facts_invalidated / facts_extracted * 100) if facts_extracted > 0 else 0
    retention = (facts_stored / facts_extracted * 100) if facts_extracted > 0 else 100
    omission = max(0, (facts_extracted - facts_stored) / facts_extracted * 100) if facts_extracted > 0 else 0

    stats_text = f"""
[cyan]═══ COMPRESSION STATS ═══[/cyan]
Tool calls compressed  : {comp_stats.get('total_calls', 0)}
Original tokens        : {comp_stats.get('total_original_tokens', 0):,}
Compressed tokens      : {comp_stats.get('total_compressed_tokens', 0):,}
Tokens saved           : [green]{comp_stats.get('tokens_saved', 0):,}[/green]
Avg compression ratio  : [green]{comp_stats.get('avg_compression_ratio', 0):.0%}[/green]

[cyan]═══ CONTEXT WINDOW ═══[/cyan]
Avg tokens per turn    : {assembly_stats.get('avg_tokens_per_turn', 0)}
Max tokens seen        : {assembly_stats.get('max_tokens', 0)}
Token limit            : {assembly_stats.get('token_limit', 0)}
Avg utilization        : {assembly_stats.get('avg_utilization_pct', 0)}%
Total assemblies       : {assembly_stats.get('total_assemblies', 0)}

[cyan]═══ MEMORY STATS ═══[/cyan]
Facts extracted        : {facts_extracted}
Facts stored           : {facts_stored}
Facts invalidated      : {facts_invalidated}
Critical constraints   : {mem_stats.get('critical_constraints', 0)}
Semantic chunks        : {agent.retriever.get_index_size()}
Buffer turns           : {agent.buffer.get_turn_count()}

[cyan]═══ QUALITY METRICS ═══[/cyan]
Retention rate         : [green]{retention:.1f}%[/green]
Distortion rate        : [{'red' if distortion > 10 else 'green'}]{distortion:.1f}%[/{'red' if distortion > 10 else 'green'}]
Omission rate          : [{'red' if omission > 10 else 'green'}]{omission:.1f}%[/{'red' if omission > 10 else 'green'}]
"""
    console.print(Panel(
        stats_text,
        title="[bold yellow]📊 Compression Statistics[/bold yellow]",
        border_style="yellow",
        padding=(1, 2)
    ))


def display_budget(agent) -> None:
    """Display current budget status."""
    budget_summary = agent.memory.get_budget_summary()
    mem = agent.memory.memory

    if mem.total_budget is None:
        console.print(Panel(
            "[dim]No budget set yet.\nTell me your total budget to start tracking![/dim]",
            title="[bold yellow]💰 Budget Status[/bold yellow]",
            border_style="yellow"
        ))
        return

    remaining = mem.budget_remaining
    utilization = mem.budget_utilization_pct

    color = "green" if utilization < 70 else "yellow" if utilization < 90 else "red"
    bar_filled = int(utilization / 5)
    bar_empty = 20 - bar_filled
    progress_bar = f"[{color}]{'█' * bar_filled}[/{color}]{'░' * bar_empty}"

    budget_display = f"""
{budget_summary}

Budget Usage: {progress_bar} {utilization:.1f}%

[{'green' if remaining > 0 else 'red'}]
{'✅ On budget!' if remaining > 0 else '❌ OVER BUDGET!'}
Remaining: ${remaining:,.0f}
[/{'green' if remaining > 0 else 'red'}]
"""
    console.print(Panel(
        budget_display,
        title="[bold yellow]💰 Live Budget Tracker[/bold yellow]",
        border_style=color,
        padding=(1, 2)
    ))


def display_history(agent) -> None:
    """Display recent conversation turns from buffer."""
    turns = agent.buffer.turns

    if not turns:
        console.print("[dim]No conversation history yet.[/dim]")
        return

    console.print(Panel(
        "\n".join([
            f"[{'blue' if t.role == 'user' else 'green' if t.role == 'assistant' else 'cyan'}]"
            f"[Turn {t.turn_number}] {t.role.upper()}:[/{'blue' if t.role == 'user' else 'green' if t.role == 'assistant' else 'cyan'}] "
            f"{t.content[:150]}{'...' if len(t.content) > 150 else ''}"
            for t in turns[-6:]
        ]),
        title="[bold]📜 Recent Conversation (last 6 turns)[/bold]",
        border_style="dim",
        padding=(1, 2)
    ))


# ── Main Chat Loop ────────────────────────────────────────────────────────────

def main():
    """Main terminal chat loop."""

    # Print welcome
    print_welcome()

    # Initialize agent
    console.print("[dim]Initializing Travel Agent...[/dim]")

    try:
        from agent.travel_agent import TravelAgent
        agent = TravelAgent(baseline_mode=False)
    except Exception as e:
        console.print(f"[red]Failed to initialize agent: {e}[/red]")
        console.print("[yellow]Make sure your .env file has GROQ_API_KEY set[/yellow]")
        sys.exit(1)

    # Auto-load session if exists
    SESSION_PATH = "auto_session.json"
    if os.path.exists(SESSION_PATH):
        loaded = agent.load_session(SESSION_PATH)
        if loaded:
            console.print("[dim]✓ Previous session restored[/dim]")

    # Opening message from agent
    console.print(Panel(
        """👋 Hello! I'm your AI Travel Concierge, powered by an advanced Context Compression system.

I'm here to help you plan the perfect trip — whether it's a quick weekend getaway or an epic multi-city adventure!

To get started, just tell me:
  • [cyan]Where would you like to go?[/cyan]
  • [cyan]How many days do you have?[/cyan]  
  • [cyan]What's your budget?[/cyan]
  • [cyan]Any dietary restrictions or preferences?[/cyan]

Or just say something like:
[green]"I want to plan a 7-day trip to Japan with a $4000 budget. I'm allergic to shellfish."[/green]

What adventure are we planning today? 🗺""",
        title="[bold green]🤖 Travel Agent[/bold green]",
        border_style="green",
        padding=(1, 2)
    ))
    console.print()

    # ── Main Loop ──────────────────────────────────────────────────────────────
    while True:
        try:
            # Get user input
            user_input = Prompt.ask("[bold blue]You[/bold blue]").strip()

            if not user_input:
                continue

            # ── Handle Commands ────────────────────────────────────────────────

            if user_input.lower() in ["quit", "exit", "bye", "goodbye"]:
                agent.save_session(SESSION_PATH)
                console.print(Panel(
                    "👋 Goodbye! Your session has been saved.\n"
                    "Come back anytime to continue planning your trip!",
                    border_style="cyan"
                ))
                break

            elif user_input.lower() == "help":
                print_help()
                continue

            elif user_input.lower() == "memory":
                display_memory(agent)
                continue

            elif user_input.lower() == "stats":
                display_stats(agent)
                continue

            elif user_input.lower() == "budget":
                display_budget(agent)
                continue

            elif user_input.lower() == "history":
                display_history(agent)
                continue

            elif user_input.lower() == "reset":
                confirm = Prompt.ask(
                    "[yellow]Reset conversation? All memory will be cleared (y/n)[/yellow]"
                )
                if confirm.lower() == "y":
                    agent.reset()
                    if os.path.exists(SESSION_PATH):
                        os.remove(SESSION_PATH)
                    console.print("[green]✓ Conversation reset! Starting fresh.[/green]")
                continue

            elif user_input.lower() == "save":
                path = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                agent.save_session(path)
                console.print(f"[green]✓ Session saved to {path}[/green]")
                continue

            # ── Normal Chat ────────────────────────────────────────────────────

            # Show user message
            format_user_message(user_input)

            # Show thinking animation
            console.print("[dim italic]🤔 Thinking...[/dim italic]")

            start_time = time.time()

            # Get response
            try:
                response, metadata = agent.chat(user_input)
                latency = time.time() - start_time

                # Add latency to metadata for display
                metadata["latency"] = latency

                # Auto-save after each turn
                agent.save_session(SESSION_PATH)

            except Exception as e:
                console.print(f"[red]Error getting response: {e}[/red]")
                console.print("[yellow]Please try again[/yellow]")
                continue

            # Display response
            format_agent_response(response, metadata)

            # Show quick memory reminder if important facts were extracted
            facts = metadata.get("facts_extracted", {})
            if facts:
                fact_items = []
                if "budget" in facts:
                    fact_items.append(f"💰 Budget: ${facts['budget']:,.0f}")
                if "dietary" in facts:
                    fact_items.append(f"⚠️ Dietary: {facts['dietary']}")
                if "destinations" in facts:
                    fact_items.append(f"📍 Added: {', '.join(facts['destinations'])}")
                if "duration" in facts:
                    fact_items.append(f"📅 Duration: {facts['duration']} days")
                if "style" in facts:
                    fact_items.append(f"✨ Style: {facts['style']}")
                if "activity_limit" in facts:
                    fact_items.append(f"🎯 Max activities/day: {facts['activity_limit']}")

                if fact_items:
                    console.print(
                        f"[dim]  🧠 Memory updated → {' | '.join(fact_items)}[/dim]"
                    )

            # Show stale detection notice
            if metadata.get("stale_detected"):
                console.print(
                    "[dim yellow]  ⚡ Old context detected and cleared[/dim yellow]"
                )

            # Show latency
            console.print(
                f"[dim]  ⏱ Response in {metadata.get('latency', 0):.1f}s[/dim]"
            )

        except KeyboardInterrupt:
            console.print("\n[yellow]Interrupted. Type 'quit' to exit properly.[/yellow]")
            continue

        except EOFError:
            break


# ── Entry Point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    main()