import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import get_client, load_environment
from game_simulation.game_state import GameState
from strategies.stage3_solver import Stage3Strategy
from game_simulation.actions import supported_action_types

def debug_task(task_id):
    load_environment()
    client = get_client()
    
    # In stage 3
    task = client.get_task(3, task_id)
    initial_state = GameState(task.level)
    
    print(f"Goal: {task.level.level_goal.target_resources}")
    print(f"Initial stone: {initial_state.base.storage.get('STONE', 0)}")
    
    strategy = Stage3Strategy(initial_state)
    strategy.supported_actions = supported_action_types()
    
    for turn in range(30):
        try:
            strategy.game_state.executed_turns = turn
            strategy.generate_next_turn()
            actions = strategy.plan[-1]
            print(f"Turn {turn}: {len(actions)} actions")
            for a in actions:
                print(f"  {a}")
        except Exception as e:
            print(f"Exception on turn {turn}: {e}")
            import traceback
            traceback.print_exc()
            break

if __name__ == '__main__':
    debug_task('8a9bb4ac-f380-46fb-96ba-8c2011be107b')
