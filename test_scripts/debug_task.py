import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import get_client, load_environment
from game_simulation.game_state import GameState
from strategies.stage2_solver import Stage2Strategy

def debug_task(task_id):
    load_environment()
    client = get_client()
    task = client.get_task(2, task_id)
    initial_state = GameState(task.level)
    
    print(f"Goal: {task.level.level_goal.target_resources}")
    print(f"Initial stone: {initial_state.base.storage.get('STONE', 0)}")
    
    strategy = Stage2Strategy(initial_state)
    
    for turn in range(20):
        try:
            strategy.game_state.executed_turns = turn
            strategy.generate_next_turn()
            actions = strategy.plan[-1]
            print(f"Turn {turn+1}: {len(actions)} actions")
            for a in actions:
                print(f"  {a}")
        except Exception as e:
            print(f"Exception on turn {turn+1}: {e}")
            break

if __name__ == '__main__':
    debug_task('acd12c9f-ae93-4837-9e7c-54a0e0d1c234')
