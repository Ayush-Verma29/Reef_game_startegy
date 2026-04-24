"""
Test script for Stage 3 refined strategy.
Tests against different grid types to ensure robustness.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from main import get_client, load_environment
from game_simulation.game_state import GameState
from strategies.stage3_refined import Stage3RefinedStrategy
from visualizers.board import print_state


def test_strategy_on_task(stage: int, task_id: str, verbose: bool = True):
    """Test the refined strategy on a specific task."""
    load_environment()
    client = get_client()

    task = client.get_task(stage, task_id)
    initial_state = GameState(task.level)

    if verbose:
        print(f"\n{'='*60}")
        print(f"Task: {task_id}")
        print(f"Goal: {task.level.level_goal.target_resources}")
        print(f"Max turns: {task.level.max_turns}")
        print(f"Initial stone: {initial_state.base.storage.get('STONE', 0)}")
        print_state(initial_state)

    strategy = Stage3RefinedStrategy(initial_state)

    try:
        strategy.generate_plan()
        plan = strategy.plan

        if verbose:
            print(f"\nPlan generated: {len(plan)} turns")
            for i, turn in enumerate(plan):
                print(f"  Turn {i}: {len(turn)} actions")
                for a in turn[:5]:  # Show first 5 actions
                    print(f"    {a}")
                if len(turn) > 5:
                    print(f"    ... and {len(turn) - 5} more")

        # Check if goal is satisfied
        final_base = strategy.game_state.base
        goal_met = final_base.storage.at_least(initial_state.goal_resources)

        if verbose:
            print(f"\nGoal met: {goal_met}")
            print(f"Final base inventory: {dict(final_base.storage)}")

        return {
            "success": goal_met,
            "turns": len(plan),
            "max_turns": task.level.max_turns,
            "plan": plan,
        }

    except Exception as e:
        if verbose:
            print(f"\nStrategy failed: {e}")
            import traceback
            traceback.print_exc()
        return {"success": False, "error": str(e)}


def simulate_grid_type_1():
    """
    Simulate a simple grid (Type 1) with close resources.
    """
    print("\n" + "="*60)
    print("Testing Grid Type 1 (Simple/Close Resources)")
    print("="*60)

    # This would be a real task ID from the server
    # For now, we'll use a placeholder
    print("Note: Run with actual task IDs from the server")
    print("Example: uv run python test_scripts_glm/test_stage3_refined.py <task_id>")


def simulate_grid_type_2():
    """
    Simulate a complex grid (Type 2) with obstacles and distant resources.
    """
    print("\n" + "="*60)
    print("Testing Grid Type 2 (Obstacles/Distant Resources)")
    print("="*60)

    print("Note: Run with actual task IDs from the server")


def main():
    if len(sys.argv) > 1:
        task_id = sys.argv[1]
        stage = int(sys.argv[2]) if len(sys.argv) > 2 else 3
        result = test_strategy_on_task(stage, task_id)
        print(f"\nResult: {'PASS' if result.get('success') else 'FAIL'}")
    else:
        # Run all test types
        simulate_grid_type_1()
        simulate_grid_type_2()

        print("\n" + "="*60)
        print("To test with real tasks, run:")
        print("  uv run python test_scripts_glm/test_stage3_refined.py <task_id> [stage]")
        print("="*60)


if __name__ == "__main__":
    main()