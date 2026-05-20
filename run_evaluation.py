"""
Evaluation Runner
=================
Run this to evaluate the context compression system.

Usage:
  python run_evaluation.py                    
  python run_evaluation.py --compare          
  python run_evaluation.py --test test_a_forgotten_allergy
  python run_evaluation.py --list             
"""

import sys
import argparse
import time
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule

console = Console()


def main():
    parser = argparse.ArgumentParser(
        description="Evaluate Context Compression Agent"
    )
    parser.add_argument(
        "--compare",
        action="store_true",
        help="Compare compressed vs baseline"
    )
    parser.add_argument(
        "--test",
        type=str,
        help="Run specific test ID"
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List available tests"
    )
    parser.add_argument(
        "--save",
        type=str,
        default="evaluation_results.json",
        help="Save path for results"
    )
    args = parser.parse_args()

    console.print(Panel(
        "[bold cyan]Context Compression AI Agent - Evaluation Suite[/bold cyan]\n"
        "Testing: Memory Retention | Stale Detection | "
        "Cross-Reference Reasoning | Budget Tracking | Constraint Enforcement",
        border_style="cyan"
    ))

    from evaluation.evaluator import AgentEvaluator, TEST_CONVERSATIONS

    evaluator = AgentEvaluator()

    # List tests
    if args.list:
        console.print("\n[bold]Available Tests:[/bold]")
        for test_id, test_def in TEST_CONVERSATIONS.items():
            turns = len(test_def["turns"])
            assertions = len(test_def["assertions"])
            console.print(
                f"\n  [cyan]{test_id}[/cyan]"
                f"\n    Name       : {test_def['name']}"
                f"\n    Description: {test_def['description']}"
                f"\n    Turns      : {turns}"
                f"\n    Assertions : {assertions}"
            )
        return

    # Determine which tests to run
    if args.test:
        test_ids = [args.test]
        if args.test not in TEST_CONVERSATIONS:
            console.print(f"[red]Unknown test: {args.test}[/red]")
            console.print(
                f"Available: {list(TEST_CONVERSATIONS.keys())}"
            )
            return
    else:
        test_ids = list(TEST_CONVERSATIONS.keys())

    console.print(
        f"\n[bold]Running {len(test_ids)} test(s)...[/bold]"
    )
    start_time = time.time()

    if args.compare:
        console.print(
            "[yellow]Running FULL COMPARISON "
            "(compressed + baseline)[/yellow]"
        )
        console.print(
            "[dim]This will take several minutes...[/dim]\n"
        )
        results = evaluator.run_comparison(test_ids=test_ids)
    else:
        console.print(
            "[green]Running COMPRESSED agent only[/green]"
        )
        console.print(
            "[dim]Use --compare to also run baseline[/dim]\n"
        )
        results = evaluator.run_compressed_only(test_ids=test_ids)

    total_time = time.time() - start_time

    # Save results
    evaluator.save_results(args.save)

    # Print report
    console.rule("[bold]FINAL REPORT[/bold]")
    report = evaluator.generate_report()
    console.print(report)

    console.print(
        f"\n[bold green]"
        f"Evaluation complete in {total_time:.1f}s"
        f"[/bold green]"
    )
    console.print(
        f"[dim]Full results saved to: {args.save}[/dim]"
    )


if __name__ == "__main__":
    main()