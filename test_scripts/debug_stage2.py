import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import get_client, load_environment
from game_simulation.game_state import GameState
from strategies.stage2_solver import Stage2Strategy

def check_map():
    load_environment()
    client = get_client()
    task = client.get_task(2, '67483ada-211a-4899-ab3b-34b52f50eff0')
    state = GameState(task.level)
    print(f"Max turns: {state.max_turns}")
    print(f"Goal: {state.goal_resources}")
    print(f"Starting stone: {state.base.storage.get('STONE', 0)}")
    
    s = Stage2Strategy(state)
    s._initialize_targets(state)
    for t in s.targets:
        node, path, type, cost = t
        print(f"Target: {type.name} at ({node.x},{node.y}) - Built cost: {cost}, Path length: {len(path)}, Path stone cost: {s._path_cost((state.base.x, state.base.y), (node.x, node.y), state)}")

    print("\n--- Plan Simulation ---")
    for turn in range(13):
        try:
            s.game_state.executed_turns = turn
            s.generate_next_turn()
            actions = s.plan[-1]
            print(f"Turn {turn+1}: {len(actions)} actions")
            for a in actions:
                print(f"  {a}")
        except Exception as e:
            print(f"Exception on turn {turn+1}: {e}")
            break

if __name__ == '__main__':
    check_map()
