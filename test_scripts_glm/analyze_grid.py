"""
Analyze Stage 3 grids to understand different configurations.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from main import get_client, load_environment
from game_simulation.game_state import GameState
from visualizers.board import print_state


def analyze_grid(task_id: str, stage: int = 3):
    """Analyze a grid and return its characteristics."""
    load_environment()
    client = get_client()

    task = client.get_task(stage, task_id)
    state = GameState(task.level)

    # Count resource nodes by type
    stone_nodes = []
    iron_nodes = []

    for node in state.board.resource_nodes:
        resource = getattr(node, "resource", None)
        for attr in ("resource_type", "type", "resource", "resourceType"):
            if hasattr(node, attr):
                resource = getattr(node, attr)
                break
        if resource == "STONE" or str(resource) == "STONE":
            stone_nodes.append((node.x, node.y))
        elif resource == "IRON_ORE" or str(resource) == "IRON_ORE":
            iron_nodes.append((node.x, node.y))

    base_pos = (state.base.x, state.base.y)

    # Calculate distances from base
    def manhattan(a, b):
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    stone_distances = [manhattan(base_pos, s) for s in stone_nodes]
    iron_distances = [manhattan(base_pos, i) for i in iron_nodes]

    # Check for obstacles (PLANNED_ROAD tiles in odd patterns)
    grid = state.board.grid
    width = state.board.width
    height = state.board.height

    planned_road_count = 0
    for y in range(height):
        for x in range(width):
            tile = grid[y][x]
            if hasattr(tile, "name") and tile.name == "PLANNED_ROAD":
                planned_road_count += 1
            elif str(tile) == "PLANNED_ROAD":
                planned_road_count += 1

    result = {
        "task_id": task_id,
        "max_turns": task.level.max_turns,
        "goal": task.level.level_goal.target_resources,
        "board_size": f"{width}x{height}",
        "stone_nodes": len(stone_nodes),
        "iron_nodes": len(iron_nodes),
        "stone_distances": stone_distances,
        "iron_distances": iron_distances,
        "min_stone_dist": min(stone_distances) if stone_distances else 0,
        "min_iron_dist": min(iron_distances) if iron_distances else 0,
        "planned_roads": planned_road_count,
        "base_pos": base_pos,
    }

    return result


def classify_grid_type(result: dict) -> str:
    """Classify grid as Type 1 (simple) or Type 2 (complex)."""
    # Type 1: Close resources, fewer obstacles
    # Type 2: Distant resources or many obstacles

    min_stone = result["min_stone_dist"]
    min_iron = result["min_iron_dist"]
    planned = result["planned_roads"]
    max_turns = result["max_turns"]

    # Heuristic classification
    if min_stone <= 4 and min_iron <= 6 and planned < 10:
        return "Type 1 (Simple)"
    elif min_iron > 8 or planned > 15:
        return "Type 2 (Distant/Obstacle)"
    else:
        return "Type 1/2 (Medium)"


def print_analysis(result: dict):
    """Print formatted analysis."""
    grid_type = classify_grid_type(result)

    print(f"\n{'='*50}")
    print(f"Task: {result['task_id']}")
    print(f"Classification: {grid_type}")
    print(f"{'='*50}")
    print(f"Board: {result['board_size']}, Max Turns: {result['max_turns']}")
    print(f"Goal: {result['goal']}")
    print(f"Base: {result['base_pos']}")
    print(f"Stone nodes: {result['stone_nodes']} (distances: {result['stone_distances']})")
    print(f"Iron nodes: {result['iron_nodes']} (distances: {result['iron_distances']})")
    print(f"Planned roads: {result['planned_roads']}")
    print(f"Min stone distance: {result['min_stone_dist']}")
    print(f"Min iron distance: {result['min_iron_dist']}")


def analyze_all_stage3():
    """Analyze all Stage 3 tasks."""
    load_environment()
    client = get_client()

    tasks_resp = client.get_tasks(3)
    tasks = tasks_resp.tasks

    if not tasks:
        print("No tasks found for Stage 3")
        return

    print(f"\nAnalyzing {len(tasks)} Stage 3 tasks...")

    results = []
    for i, task_summary in enumerate(tasks):
        task_id = task_summary.id
        print(f"\n[{i+1}/{len(tasks)}] Analyzing {task_id}...")

        try:
            result = analyze_grid(task_id, 3)
            results.append(result)
            print_analysis(result)
        except Exception as e:
            print(f"Error analyzing {task_id}: {e}")

    # Summary
    print(f"\n{'='*60}")
    print("SUMMARY")
    print("="*60)

    type1 = [r for r in results if "Type 1" in classify_grid_type(r)]
    type2 = [r for r in results if "Type 2" in classify_grid_type(r)]
    medium = [r for r in results if "Medium" in classify_grid_type(r)]

    print(f"Type 1 (Simple): {len(type1)} tasks")
    print(f"Type 1/2 (Medium): {len(medium)} tasks")
    print(f"Type 2 (Complex): {len(type2)} tasks")

    print("\nType 1 tasks:")
    for r in type1:
        print(f"  {r['task_id']}: stone={r['min_stone_dist']}, iron={r['min_iron_dist']}")

    print("\nType 2 tasks:")
    for r in type2:
        print(f"  {r['task_id']}: stone={r['min_stone_dist']}, iron={r['min_iron_dist']}, planned={r['planned_roads']}")


def main():
    if len(sys.argv) > 1:
        task_id = sys.argv[1]
        stage = int(sys.argv[2]) if len(sys.argv) > 2 else 3
        result = analyze_grid(task_id, stage)
        print_analysis(result)
    else:
        analyze_all_stage3()


if __name__ == "__main__":
    main()