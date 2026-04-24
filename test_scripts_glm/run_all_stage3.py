"""
Run Stage 3 tests with the refined strategy.
Usage:
  uv run python test_scripts_glm/run_all_stage3.py              # Run all Stage 3 tasks
  uv run python test_scripts_glm/run_all_stage3.py --compare     # Compare with original
  uv run python test_scripts_glm/run_all_stage3.py <task_id>     # Run specific task
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from main import get_client, load_environment, solve_with_strategy, get_strategy_class
from game_simulation.game_state import GameState
from visualizers.board import print_state


def run_single_task(task_id: str, stage: int = 3, strategy_name: str = "stage3_refined"):
    """Run a single task with detailed output."""
    load_environment()
    client = get_client()
    strategy_cls = get_strategy_class(strategy_name)

    task = client.get_task(stage, task_id)
    print(f"\n{'='*60}")
    print(f"Task: {task_id}")
    print(f"Stage: {stage}")
    print(f"Goal: {task.level.level_goal.target_resources}")
    print(f"Max turns: {task.level.max_turns}")
    print(f"Strategy: {strategy_name}")
    print("="*60)

    initial_state = GameState(task.level)
    print_state(initial_state)

    result, strategy, _ = solve_with_strategy(
        client,
        stage,
        task,
        strategy_cls,
        initial_state=initial_state,
        show_board=False,
        show_plan=True,
        plan_step=False,
        confirm_submit=False,
        show_response=True,
        print_failure_message=True,
    )

    if result and result.ok:
        print(f"\n✓ SUCCESS - Goal achieved!")
    else:
        print(f"\n✗ FAILED")

    return result


def run_all_stage3(strategy_name: str = "stage3_refined"):
    """Run all Stage 3 tasks and report results."""
    load_environment()
    client = get_client()
    strategy_cls = get_strategy_class(strategy_name)

    print(f"\n{'='*60}")
    print(f"Running all Stage 3 tasks with {strategy_name}")
    print("="*60)

    tasks_resp = client.get_tasks(3)
    tasks = tasks_resp.tasks

    if not tasks:
        print("No tasks found for Stage 3")
        return

    results = []
    passed = 0
    failed = 0

    for i, task_summary in enumerate(tasks):
        task_id = task_summary.id
        print(f"\n[{i+1}/{len(tasks)}] Testing {task_id}...", end=" ")

        task = client.get_task(3, task_id)
        initial_state = GameState(task.level)

        try:
            result, strategy, _ = solve_with_strategy(
                client,
                3,
                task,
                strategy_cls,
                initial_state=initial_state,
                show_board=False,
                show_plan=False,
                plan_step=False,
                confirm_submit=False,
                show_response=False,
                print_failure_message=False,
            )

            success = result is not None and result.ok
            turns_used = len(strategy.plan) if strategy else 0

            if success:
                print(f"PASSED ({turns_used} turns)")
                passed += 1
            else:
                print(f"FAILED (turns: {turns_used})")
                failed += 1

            results.append({
                "task_id": task_id,
                "success": success,
                "turns_used": turns_used,
                "max_turns": task.level.max_turns,
            })

        except Exception as e:
            print(f"ERROR: {e}")
            failed += 1
            results.append({
                "task_id": task_id,
                "success": False,
                "error": str(e),
            })

    print(f"\n{'='*60}")
    print(f"Results: {passed} passed, {failed} failed")
    print("="*60)

    # Print summary
    for r in results:
        status = "✓" if r.get("success") else "✗"
        turns = r.get("turns_used", "?")
        max_t = r.get("max_turns", "?")
        print(f"  {status} {r['task_id']}: {turns}/{max_t} turns")

    return results


def compare_strategies(task_id: str, stage: int = 3):
    """Compare original and refined strategies on a task."""
    print(f"\n{'='*60}")
    print(f"Comparing strategies on task {task_id}")
    print("="*60)

    print("\n--- Original Strategy (stage3_solver) ---")
    run_single_task(task_id, stage, "stage3_solver")

    print("\n--- Refined Strategy (stage3_refined) ---")
    run_single_task(task_id, stage, "stage3_refined")


def main():
    if len(sys.argv) > 1:
        if sys.argv[1] == "--all":
            strategy = sys.argv[2] if len(sys.argv) > 2 else "stage3_refined"
            run_all_stage3(strategy)
        elif sys.argv[1] == "--compare":
            task_id = sys.argv[2] if len(sys.argv) > 2 else None
            if task_id:
                compare_strategies(task_id)
            else:
                print("Usage: python run_all_stage3.py --compare <task_id>")
        else:
            task_id = sys.argv[1]
            stage = int(sys.argv[2]) if len(sys.argv) > 2 else 3
            strategy = sys.argv[3] if len(sys.argv) > 3 else "stage3_refined"
            run_single_task(task_id, stage, strategy)
    else:
        print("Usage:")
        print("  python run_all_stage3.py              # Run all Stage 3 tasks")
        print("  python run_all_stage3.py --all       # Same as above")
        print("  python run_all_stage3.py <task_id>    # Run specific task")
        print("  python run_all_stage3.py --compare <task_id>  # Compare strategies")
        print("\nAvailable strategies: stage3_refined, stage3_solver, stage3_strategy_claude")


if __name__ == "__main__":
    main()