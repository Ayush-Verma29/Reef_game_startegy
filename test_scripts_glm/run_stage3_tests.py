"""
Comprehensive test runner for Stage 3 strategies.
Fetches tasks from the server and tests each one.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from main import get_client, load_environment
from game_simulation.game_state import GameState
from strategies.stage3_refined import Stage3RefinedStrategy
from strategies.stage3_solver import Stage3Strategy
from visualizers.board import print_state


def run_test(strategy_class, strategy_name: str, stage: int, task_id: str, verbose: bool = False):
    """Run a single test and return results."""
    load_environment()
    client = get_client()

    task = client.get_task(stage, task_id)
    initial_state = GameState(task.level)

    if verbose:
        print(f"\n{'='*60}")
        print(f"Testing {strategy_name} on task {task_id}")
        print(f"Goal: {task.level.level_goal.target_resources}")
        print(f"Max turns: {task.level.max_turns}")
        print_state(initial_state)

    strategy = strategy_class(initial_state)

    try:
        strategy.generate_plan()
        plan = strategy.plan

        final_base = strategy.game_state.base
        goal_met = final_base.storage.at_least(initial_state.goal_resources)

        return {
            "strategy": strategy_name,
            "task_id": task_id,
            "success": goal_met,
            "turns_used": len(plan),
            "max_turns": task.level.max_turns,
        }

    except Exception as e:
        return {
            "strategy": strategy_name,
            "task_id": task_id,
            "success": False,
            "error": str(e),
        }


def run_all_stage3_tasks(strategy_name: str = "refined", verbose: bool = False):
    """Run all Stage 3 tasks and report results."""
    load_environment()
    client = get_client()

    strategy_class = Stage3RefinedStrategy if strategy_name == "refined" else Stage3Strategy

    print(f"\n{'='*60}")
    print(f"Running all Stage 3 tasks with {strategy_name} strategy")
    print("="*60)

    # Get all tasks for stage 3
    tasks_resp = client.get_tasks(3)
    tasks = tasks_resp.tasks

    if not tasks:
        print("No tasks found for Stage 3")
        return

    results = []
    passed = 0
    failed = 0

    for task_summary in tasks:
        task_id = task_summary.id
        print(f"\nTesting task {task_id}...", end=" ")

        result = run_test(strategy_class, strategy_name, 3, task_id, verbose=False)
        results.append(result)

        if result.get("success"):
            print(f"PASSED ({result.get('turns_used')} turns)")
            passed += 1
        else:
            error = result.get("error", "")
            turns = result.get("turns_used", "?")
            print(f"FAILED (turns: {turns}, error: {error[:50] if error else 'max turns'})")
            failed += 1

            if verbose:
                # Re-run with verbose output for failed tasks
                run_test(strategy_class, strategy_name, 3, task_id, verbose=True)

    print(f"\n{'='*60}")
    print(f"Results: {passed} passed, {failed} failed")
    print("="*60)

    return results


def compare_strategies(task_id: str, stage: int = 3):
    """Compare original vs refined strategy on a specific task."""
    load_environment()

    print(f"\n{'='*60}")
    print(f"Comparing strategies on task {task_id}")
    print("="*60)

    # Test original
    print("\n--- Original Strategy ---")
    orig_result = run_test(Stage3Strategy, "original", stage, task_id, verbose=True)

    # Test refined
    print("\n--- Refined Strategy ---")
    refined_result = run_test(Stage3RefinedStrategy, "refined", stage, task_id, verbose=True)

    print(f"\n{'='*60}")
    print("Comparison:")
    print(f"  Original: {'PASS' if orig_result.get('success') else 'FAIL'} ({orig_result.get('turns_used', '?')} turns)")
    print(f"  Refined:  {'PASS' if refined_result.get('success') else 'FAIL'} ({refined_result.get('turns_used', '?')} turns)")
    print("="*60)


def main():
    if len(sys.argv) > 1:
        if sys.argv[1] == "--all":
            strategy = sys.argv[2] if len(sys.argv) > 2 else "refined"
            run_all_stage3_tasks(strategy, verbose=False)
        elif sys.argv[1] == "--compare":
            task_id = sys.argv[2] if len(sys.argv) > 2 else None
            if task_id:
                compare_strategies(task_id)
            else:
                print("Usage: python run_stage3_tests.py --compare <task_id>")
        else:
            task_id = sys.argv[1]
            stage = int(sys.argv[2]) if len(sys.argv) > 2 else 3
            run_test(Stage3RefinedStrategy, "refined", stage, task_id, verbose=True)
    else:
        print("Usage:")
        print("  python run_stage3_tests.py <task_id> [stage]       # Test single task")
        print("  python run_stage3_tests.py --all [refined|original]  # Test all stage 3 tasks")
        print("  python run_stage3_tests.py --compare <task_id>      # Compare strategies")


if __name__ == "__main__":
    main()