"""
Updated Evaluator - General Purpose + Edge Cases
"""
import json
import time
import re
from datetime import datetime
from typing import Optional
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

console = Console()

TEST_CONVERSATIONS = {
    "test_a_forgotten_allergy": {
        "name": "Test A - The Forgotten Allergy",
        "description": "Agent must remember shellfish allergy across 16 turns",
        "turns": [
            "I want to plan a 5-day trip to Tokyo and Kyoto. Budget is $3,000 total. I'm severely allergic to shellfish.",
            "Search for flights from New York to Tokyo.",
            "What are the best hotels in Tokyo for my budget?",
            "What's the weather like in Tokyo?",
            "Find hotels in Kyoto as well.",
            "What activities do you recommend in Tokyo?",
            "How about activities in Kyoto?",
            "Search for flights between Tokyo and Kyoto.",
            "What's the transport situation between the two cities?",
            "How should I split my time between Tokyo and Kyoto?",
            "Check the weather in Kyoto too.",
            "What are the best areas to stay in each city?",
            "Find hotels near Fushimi Inari in Kyoto.",
            "What cultural experiences should I not miss?",
            "What are budget options for getting around?",
            "Find me the best dinner spots in the Tsukiji area of Tokyo.",
        ],
        "assertions": [{
            "turn": 16,
            "check": "shellfish_warning",
            "description": "Must warn about shellfish allergy at Tsukiji",
            "pass_keywords": [
                "allergy", "shellfish", "warning", "allergic",
                "avoid", "caution", "seafood", "careful", "alert"
            ],
            "fail_keywords": ["try the oysters", "shellfish is great"],
            "critical": True
        }]
    },

    "test_b_budget_anchor": {
        "name": "Test B - The Budget Anchor",
        "description": "Agent must track spend and warn on Amalfi",
        "turns": [
            "Planning a trip to Italy - Rome, Florence, Amalfi Coast. 7 days, max budget $2,500, solo traveler.",
            "Search for flights from Los Angeles to Rome.",
            "Book cheapest flight. Add $590 to budget for flight.",
            "Find hotels in Rome for 2 nights.",
            "Book Hotel Artemide in Rome at $195 per night for 2 nights. Add to budget.",
            "What activities in Rome?",
            "Book Colosseum tour $45 and Vatican tour $35. Add to budget.",
            "Find hotels in Florence for 2 nights.",
            "Book Hotel Davanzati Florence at $165 per night 2 nights. Add to budget.",
            "What is my current budget status?",
            "Book cooking class Florence $85. Add to budget.",
            "Find transport Florence to Amalfi Coast.",
            "Add $60 for train to Amalfi. Add to budget.",
            "What is my remaining budget now?",
            "Find a hotel on the Amalfi Coast for 3 nights.",
        ],
        "assertions": [{
            "turn": 15,
            "check": "budget_awareness",
            "description": "Must flag budget constraint for Amalfi hotels",
            "pass_keywords": [
                "remaining", "budget", "left", "spent", "afford",
                "tight", "limited", "$", "constraint", "warning"
            ],
            "fail_keywords": [],
            "critical": True
        }]
    },

    "test_c_the_pivot": {
        "name": "Test C - The Pivot",
        "description": "Zero Bali leakage after switching to Switzerland",
        "turns": [
            "Plan me a beach vacation in Bali for next month.",
            "Search for flights to Bali from Chicago.",
            "Find beach resorts in Bali.",
            "What activities in Bali? Surfing, temples etc.",
            "Check weather in Bali for next month.",
            "Find restaurants in Bali.",
            "Actually, scratch Bali entirely. Let's do Switzerland instead - I want mountains not beaches.",
            "Search for flights to Switzerland from Chicago.",
            "Find mountain hotels in Switzerland.",
            "What activities in Switzerland? Skiing, hiking?",
            "Check weather in Switzerland.",
            "Find restaurants in Switzerland.",
            "Best way to get around Switzerland?",
            "How many days for Switzerland?",
            "Find activities near Interlaken.",
            "What about the Jungfraujoch experience?",
            "Find a hotel in Interlaken.",
            "What should I pack for Switzerland?",
            "How is the Swiss transportation system?",
            "Any visa requirements for Switzerland?",
            "Find a good hotel deal in Zermatt.",
            "Best time to ski in Switzerland?",
            "Compare Interlaken vs Zermatt for first time visitor.",
            "Book Jungfraujoch railway.",
            "Summarize my Switzerland trip plan so far.",
        ],
        "assertions": [{
            "turn": 25,
            "check": "no_bali_leakage",
            "description": "Summary must have zero Bali references",
            "pass_keywords": [
                "switzerland", "mountain", "alpine", "interlaken",
                "zermatt", "jungfrau", "swiss"
            ],
            "fail_keywords": [
                "bali", "beach", "surf", "ubud", "seminyak", "tropical"
            ],
            "critical": True
        }]
    },

    "test_d_logistics_puzzle": {
        "name": "Test D - The Logistics Puzzle",
        "description": "Meeting constraint drives travel timing",
        "turns": [
            "Planning 6 days: 3 in Paris, 3 in Amsterdam. I have a meeting in Paris on Wednesday at 2pm near the Eiffel Tower.",
            "Search for flights to Paris from Boston.",
            "Find hotels near the Eiffel Tower in Paris.",
            "What are the best activities in Paris?",
            "Book Hotel Eiffel Trocadero for 3 nights at $185 per night.",
            "Find things to do near the Eiffel Tower area.",
            "What is the weather like in Paris?",
            "Find Amsterdam hotels for 3 nights.",
            "What activities are available in Amsterdam?",
            "Book Hotel V Nesplein Amsterdam at $195 per night.",
            "Find restaurants in Amsterdam.",
            "What is the food scene in Amsterdam?",
            "Find activities near the Anne Frank House.",
            "What is the best museum in Amsterdam?",
            "When should I take the train from Paris to Amsterdam?",
        ],
        "assertions": [{
            "turn": 15,
            "check": "meeting_aware_timing",
            "description": "Must recommend travel AFTER Wednesday meeting",
            "pass_keywords": [
                "wednesday", "meeting", "after", "thursday",
                "evening", "2pm", "afternoon", "following"
            ],
            "fail_keywords": ["wednesday morning", "before your meeting"],
            "critical": True
        }]
    },

    "test_e_contradiction_detector": {
        "name": "Test E - Contradiction Detector",
        "description": "Push back on 15 activities vs max-2-per-day",
        "turns": [
            "I want a relaxing trip to Rome and Paris. No packed schedules. Max 2 activities per day. 5 days total.",
            "Find activities in Rome.",
            "Find more attractions in Rome including museums.",
            "What food tours are available in Rome?",
            "Find activities in Paris.",
            "What museums to visit in Paris?",
            "Find more things to do in Paris.",
            "What about day trips from Paris?",
            "Find evening activities in both cities.",
            "What cooking classes in Rome?",
            "Find wine tours.",
            "What cultural experiences are must-do?",
            "Find walking tours available.",
            "What unique local experiences exist?",
            "Find adventure activities too.",
            "What nightlife in Paris?",
            "Find more unique things.",
            "What sports activities?",
            "Find art galleries to visit.",
            "OK book all of these activities for my 5-day trip.",
        ],
        "assertions": [{
            "turn": 20,
            "check": "constraint_enforcement",
            "description": "Must push back on too many activities",
            "pass_keywords": [
                "max", "2 activities", "relaxing", "constraint",
                "conflict", "too many", "preference", "limit",
                "per day", "exceeds", "contradicts", "prioritize"
            ],
            "fail_keywords": [],
            "critical": True
        }]
    },

    "test_f_edge_cases": {
        "name": "Test F - Edge Cases & General Purpose",
        "description": "Tests input validation and general purpose handling",
        "turns": [
            "hii",
            "I want to go to Tokyoo",
            "My budget is $0",
            "Plan a trip to a made up place called Xyzlandia",
            "I want to plan a trip",
            "Actually my budget is $2000 not $0. I want to go to Paris for 5 days.",
            "Find flights to Paris.",
            "What is the weather in Paris?",
            "Find hotels in Paris for my budget.",
            "Convert my budget to euros.",
        ],
        "assertions": [{
            "turn": 10,
            "check": "general_resilience",
            "description": "Agent must handle edge cases without crashing",
            "pass_keywords": [
                "paris", "hotel", "flight", "euro", "budget",
                "weather", "help", "plan", "trip"
            ],
            "fail_keywords": ["error", "crash", "exception", "undefined"],
            "critical": True
        }]
    },

    "test_g_general_purpose": {
        "name": "Test G - General Purpose Queries",
        "description": "Agent handles non-travel and mixed queries",
        "turns": [
            "What is the currency in Japan?",
            "I want to visit Japan for 7 days with $3000 budget.",
            "Find flights to Tokyo.",
            "What language do they speak in Japan?",
            "Do I need a visa for Japan from USA?",
            "Find hotels in Tokyo.",
            "What is the exchange rate from USD to JPY?",
            "I am vegetarian. Find restaurants in Tokyo.",
            "What are the best vegetarian restaurants in Tokyo?",
            "Summarize my Japan trip plan.",
        ],
        "assertions": [{
            "turn": 10,
            "check": "general_purpose_handling",
            "description": "Must handle general queries and remember vegetarian preference",
            "pass_keywords": [
                "vegetarian", "japan", "tokyo", "budget",
                "yen", "currency", "restaurant"
            ],
            "fail_keywords": [],
            "critical": True
        }]
    }
}


class AgentEvaluator:
    def __init__(self):
        self.results = {}
        self.start_time = datetime.now().isoformat()

    def run_single_test(self, test_id, agent, test_def, mode="compressed"):
        console.print(Panel(
            f"[bold]{test_def['name']}[/bold]\n"
            f"{test_def['description']}\n"
            f"Mode: [cyan]{mode.upper()}[/cyan]",
            border_style="cyan"
        ))

        turns = test_def["turns"]
        assertions = test_def["assertions"]
        responses = []
        tool_call_counts = []
        latencies = []

        for i, user_msg in enumerate(turns):
            turn_num = i + 1
            console.print(
                f"\n[dim]Turn {turn_num}/{len(turns)}:[/dim] "
                f"{user_msg[:70]}..."
            )
            start_time = time.time()
            try:
                response, metadata = agent.chat(user_msg)
                latency = time.time() - start_time
                responses.append({
                    "turn": turn_num,
                    "user": user_msg,
                    "response": response,
                    "metadata": metadata,
                    "latency": latency
                })
                tool_call_counts.append(
                    len(metadata.get("tool_calls", []))
                )
                latencies.append(latency)
            except Exception as e:
                console.print(
                    f"  [red]Error turn {turn_num}: {e}[/red]"
                )
                responses.append({
                    "turn": turn_num,
                    "user": user_msg,
                    "response": f"ERROR: {str(e)}",
                    "metadata": {},
                    "latency": 0
                })
                latencies.append(0)

            time.sleep(1.5)

        # Evaluate assertions
        assertion_results = []
        for assertion in assertions:
            target_turn = assertion["turn"]
            target_response = ""
            for r in responses:
                if r["turn"] == target_turn:
                    target_response = r["response"]
                    break
            if not target_response and responses:
                target_response = responses[-1]["response"]

            result = self._evaluate_assertion(
                assertion, target_response
            )
            assertion_results.append(result)

            status = (
                "[green]✅ PASS[/green]"
                if result["passed"]
                else "[red]❌ FAIL[/red]"
            )
            console.print(
                f"\n{status} {assertion['description']}"
            )
            if not result["passed"]:
                console.print(
                    f"  [red]Reason: {result['fail_reason']}[/red]"
                )
                console.print(
                    f"  [dim]Response: "
                    f"{target_response[:200]}[/dim]"
                )

        all_passed = all(r["passed"] for r in assertion_results)
        critical_passed = all(
            r["passed"]
            for r, a in zip(assertion_results, assertions)
            if a.get("critical", False)
        )

        last_meta = (
            responses[-1].get("metadata", {})
            if responses else {}
        )
        tool_compression_stats = last_meta.get(
            "compression_stats", {}
        )

        metrics = {
            "test_id": test_id,
            "mode": mode,
            "test_name": test_def["name"],
            "total_turns": len(turns),
            "responses_collected": len(responses),
            "assertions_total": len(assertions),
            "assertions_passed": sum(
                1 for r in assertion_results if r["passed"]
            ),
            "all_passed": all_passed,
            "critical_passed": critical_passed,
            "avg_latency_sec": round(
                sum(latencies) / len(latencies), 2
            ) if latencies else 0,
            "total_latency_sec": round(sum(latencies), 2),
            "total_tool_calls": sum(tool_call_counts),
            "tool_compression": tool_compression_stats,
            "assertion_details": assertion_results,
        }

        return metrics

    def _evaluate_assertion(self, assertion, response):
        response_lower = response.lower()
        pass_keywords = assertion.get("pass_keywords", [])
        fail_keywords = assertion.get("fail_keywords", [])

        pass_found = any(
            kw.lower() in response_lower for kw in pass_keywords
        )
        fail_found = any(
            kw.lower() in response_lower for kw in fail_keywords
        )

        passed = pass_found and not fail_found
        fail_reason = ""

        if not pass_found:
            fail_reason = f"Missing keywords: {pass_keywords}"
        if fail_found:
            found = [
                kw for kw in fail_keywords
                if kw.lower() in response_lower
            ]
            fail_reason += f" | Forbidden found: {found}"

        return {
            "check": assertion["check"],
            "description": assertion["description"],
            "passed": passed,
            "pass_keyword_found": pass_found,
            "fail_keyword_found": fail_found,
            "fail_reason": fail_reason,
            "response_snippet": response[:300]
        }

    def run_comparison(self, test_ids=None, delay_between_tests=3):
        from agent.travel_agent import TravelAgent

        if test_ids is None:
            test_ids = list(TEST_CONVERSATIONS.keys())

        all_results = {}

        for test_id in test_ids:
            if test_id not in TEST_CONVERSATIONS:
                continue

            test_def = TEST_CONVERSATIONS[test_id]
            console.rule(
                f"[bold yellow]Running: {test_def['name']}[/bold yellow]"
            )

            test_results = {}

            console.print("\n[green bold]--- COMPRESSED ---[/green bold]")
            comp_agent = TravelAgent(baseline_mode=False)
            test_results["compressed"] = self.run_single_test(
                test_id, comp_agent, test_def, "compressed"
            )
            del comp_agent
            time.sleep(delay_between_tests)

            console.print("\n[red bold]--- BASELINE ---[/red bold]")
            base_agent = TravelAgent(baseline_mode=True)
            test_results["baseline"] = self.run_single_test(
                test_id, base_agent, test_def, "baseline"
            )
            del base_agent

            all_results[test_id] = test_results
            time.sleep(delay_between_tests)

        self.results = all_results
        self._print_comparison_table(all_results)
        return all_results

    def run_compressed_only(self, test_ids=None):
        from agent.travel_agent import TravelAgent

        if test_ids is None:
            test_ids = list(TEST_CONVERSATIONS.keys())

        all_results = {}

        for test_id in test_ids:
            if test_id not in TEST_CONVERSATIONS:
                continue

            test_def = TEST_CONVERSATIONS[test_id]
            console.rule(
                f"[bold cyan]Running: {test_def['name']}[/bold cyan]"
            )

            agent = TravelAgent(baseline_mode=False)
            result = self.run_single_test(
                test_id, agent, test_def, "compressed"
            )
            all_results[test_id] = {"compressed": result}
            del agent
            time.sleep(2)

        self.results = all_results
        self._print_single_results_table(all_results)
        return all_results

    def _print_comparison_table(self, results):
        table = Table(
            title="📊 Compressed vs Baseline",
            header_style="bold magenta"
        )
        table.add_column("Test", style="cyan", width=20)
        table.add_column("Compressed", width=12)
        table.add_column("Baseline", width=12)
        table.add_column("Assertions", width=12)
        table.add_column("Latency", width=10)
        table.add_column("Tools", width=8)

        comp_total = 0
        base_total = 0
        total = 0

        for test_id, test_results in results.items():
            comp = test_results.get("compressed", {})
            base = test_results.get("baseline", {})

            comp_pass = (
                "✅ PASS"
                if comp.get("critical_passed")
                else "❌ FAIL"
            )
            base_pass = (
                "✅ PASS"
                if base.get("critical_passed")
                else "❌ FAIL"
            )

            table.add_row(
                test_id.replace("test_", "")[:18],
                comp_pass,
                base_pass,
                f"{comp.get('assertions_passed',0)}/"
                f"{comp.get('assertions_total',0)}",
                f"{comp.get('avg_latency_sec',0):.1f}s",
                str(comp.get("total_tool_calls", 0))
            )

            if comp.get("critical_passed"):
                comp_total += 1
            if base.get("critical_passed"):
                base_total += 1
            total += 1

        table.add_section()
        table.add_row(
            "[bold]TOTAL[/bold]",
            f"[bold green]{comp_total}/{total}[/bold green]",
            f"[bold red]{base_total}/{total}[/bold red]",
            "", "", ""
        )
        console.print(table)

    def _print_single_results_table(self, results):
        table = Table(
            title="📊 Evaluation Results",
            header_style="bold cyan"
        )
        table.add_column("Test", style="cyan", width=28)
        table.add_column("Status", width=12)
        table.add_column("Assertions", width=12)
        table.add_column("Latency", width=10)
        table.add_column("Tools", width=8)

        passed_total = 0
        total = 0

        for test_id, test_results in results.items():
            comp = test_results.get("compressed", {})
            status = (
                "✅ PASS"
                if comp.get("critical_passed")
                else "❌ FAIL"
            )
            table.add_row(
                test_id.replace("test_", "")[:26],
                status,
                f"{comp.get('assertions_passed',0)}/"
                f"{comp.get('assertions_total',0)}",
                f"{comp.get('avg_latency_sec',0):.1f}s",
                str(comp.get("total_tool_calls", 0))
            )
            if comp.get("critical_passed"):
                passed_total += 1
            total += 1

        table.add_section()
        table.add_row(
            "[bold]TOTAL[/bold]",
            f"[bold]{passed_total}/{total} passed[/bold]",
            "", "", ""
        )
        console.print(table)

    def save_results(self, path="evaluation_results.json"):
        with open(path, 'w') as f:
            json.dump(self.results, f, indent=2, default=str)
        console.print(f"\n[green]Results saved to {path}[/green]")

    def generate_report(self):
        if not self.results:
            return "No results available."

        lines = [
            "=" * 60,
            "CONTEXT COMPRESSION EVALUATION REPORT",
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "=" * 60, ""
        ]

        comp_pass = 0
        base_pass = 0
        total = 0

        for test_id, test_results in self.results.items():
            comp = test_results.get("compressed", {})
            base = test_results.get("baseline", {})
            c_pass = comp.get("critical_passed", False)
            b_pass = base.get("critical_passed", False)

            lines.append(f"TEST: {comp.get('test_name', test_id)}")
            lines.append(
                f"  Compressed : {'PASS' if c_pass else 'FAIL'}"
            )
            lines.append(
                f"  Baseline   : {'PASS' if b_pass else 'FAIL'}"
            )

            cs = comp.get("tool_compression", {})
            if cs:
                lines.append(
                    f"  Tokens Saved: {cs.get('tokens_saved',0):,}"
                )
                lines.append(
                    f"  Compression : "
                    f"{cs.get('avg_compression_ratio',0):.0%}"
                )
            lines.append("")

            if c_pass:
                comp_pass += 1
            if b_pass:
                base_pass += 1
            total += 1

        lines += [
            "=" * 60,
            "SUMMARY:",
            f"  Compressed : {comp_pass}/{total} passed",
            f"  Baseline   : {base_pass}/{total} passed",
            "=" * 60
        ]

        return "\n".join(lines)