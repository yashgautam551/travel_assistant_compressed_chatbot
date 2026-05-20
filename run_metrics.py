"""
Run Full Metrics Report
=======================
Generates all 9 quantitative metrics required by problem statement.

Usage:
  python run_metrics.py              # Quick report on current agent
  python run_metrics.py --full       # Full report with eval results
  python run_metrics.py --chat       # Chat first then generate report
"""

import argparse
import json
import os
import time
from rich.console import Console
from rich.panel import Panel

console = Console()


def run_demo_conversation(agent) -> tuple:
    """
    Run a short scripted demo conversation to populate metrics.
    Returns (responses, tool_calls, latencies)
    """
    console.print("[dim]Running demo conversation for metrics...[/dim]")

    demo_turns = [
        "I want to plan a 7-day trip to Tokyo and Kyoto. "
        "Budget is $4,000. I'm severely allergic to shellfish.",
        "Find me flights from New York to Tokyo.",
        "What hotels do you recommend in Tokyo for my budget?",
        "Check the weather in Tokyo for next week.",
        "Find activities in Kyoto.",
        "What restaurants do you recommend in Tokyo? "
        "Remember my allergy please.",
        "What's my current budget status?",
        "Find hotels in Kyoto.",
        "Actually scratch Kyoto, let's focus only on Tokyo.",
        "Summarize my trip plan so far.",
    ]

    responses = []
    tool_calls = []
    latencies = []

    for i, turn in enumerate(demo_turns):
        console.print(f"  [dim]Demo turn {i+1}/{len(demo_turns)}[/dim]")
        try:
            start = time.time()
            response, metadata = agent.chat(turn)
            latency = time.time() - start

            responses.append({
                "turn": i + 1,
                "user": turn,
                "response": response,
                "metadata": metadata
            })

            tool_calls.extend(metadata.get("tool_calls", []))
            latencies.append(latency)

            time.sleep(1.5)  # Rate limit

        except Exception as e:
            console.print(f"  [red]Turn {i+1} error: {e}[/red]")
            latencies.append(5.0)

    return responses, tool_calls, latencies


def main():
    parser = argparse.ArgumentParser(
        description="Generate quantitative metrics report"
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Include evaluation results (runs evaluator first)"
    )
    parser.add_argument(
        "--chat",
        action="store_true",
        help="Run demo conversation before generating report"
    )
    parser.add_argument(
        "--save",
        type=str,
        default="metrics_report.json",
        help="Output file path"
    )
    parser.add_argument(
        "--eval-results",
        type=str,
        default="evaluation_results.json",
        help="Path to existing evaluation results JSON"
    )
    args = parser.parse_args()

    console.print(Panel(
        "[bold cyan]Context Compression - Metrics Reporter[/bold cyan]\n"
        "Generating all 9 quantitative metrics from Problem Statement",
        border_style="cyan"
    ))

    # Initialize agent
    console.print("[dim]Initializing agent...[/dim]")
    from agent.travel_agent import TravelAgent
    from evaluation.metrics_reporter import MetricsReporter
    import config

    agent = TravelAgent(baseline_mode=False)
    baseline_agent = TravelAgent(baseline_mode=True)

    reporter = MetricsReporter(model_name=config.get_active_model())

    # Run demo conversation
    responses = []
    tool_calls = []
    comp_latencies = []
    base_latencies = []

    if args.chat or True:  # Always run demo for fresh metrics
        console.print(
            "\n[cyan]Running demo conversation "
            "(compressed agent)...[/cyan]"
        )
        responses, tool_calls, comp_latencies = run_demo_conversation(agent)

        console.print(
            "\n[red]Running demo conversation "
            "(baseline agent for comparison)...[/red]"
        )
        _, _, base_latencies = run_demo_conversation(baseline_agent)

    # Load evaluation results if available
    eval_results = {}
    if args.full and os.path.exists(args.eval_results):
        with open(args.eval_results, 'r') as f:
            eval_results = json.load(f)
        console.print(
            f"[green]Loaded eval results from {args.eval_results}[/green]"
        )
    elif args.full:
        console.print(
            "[yellow]No evaluation results found. "
            "Run python run_evaluation.py first.[/yellow]"
        )

    # Generate full report
    report = reporter.generate_full_report(
        agent=agent,
        eval_results=eval_results,
        responses=responses,
        tool_calls_log=tool_calls,
        compressed_latencies=comp_latencies,
        baseline_latencies=base_latencies
    )

    # Print text summary
    reporter.print_quick_summary(report)

    # Save report
    reporter.save_report(report, args.save)

    console.print(
        f"\n[bold green]✓ Metrics report complete![/bold green]"
        f"\n[dim]Saved to: {args.save}[/dim]"
    )
    console.print(
        "\n[dim]To get task success metrics, run:"
        "\n  python run_evaluation.py"
        "\n  python run_metrics.py --full[/dim]"
    )


if __name__ == "__main__":
    main()