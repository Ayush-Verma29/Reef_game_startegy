from api_client.client import GameClient
from game_simulation.game_state import GameState
from strategies.stage3_solver import Stage3Strategy

task_id = "b13d0362-aa69-4d82-9e56-cd4746c41b86"
with GameClient("http://localhost", "fake_token") as c:
    # Just need the level definition to simulate locally
    # It doesn't matter if it fails in the API because we mock the URL
    pass

import os
import json

# Read the local cached level or fetch it using the CLI helper
# The CLI stores a copy. Wait, the CLI connects to the real server, which is configured in .env.
from dotenv import load_dotenv
load_dotenv()

with GameClient(os.getenv("GAME_SERVER_BASE_URL"), os.getenv("GAME_SERVER_TOKEN")) as c:
    t = c.get_task(3, task_id)
    level = t.level
    
    state = GameState(level)
    strategy = Stage3Strategy(state)
    
    print(f"Goal: {state.goal_resources}")
    print(f"Max turns: {state.max_turns}")
    
    for turn in range(state.max_turns + 2):
        print(f"--- Turn {turn} ---")
        print(f"Base storage: {state.base.storage}")
        
        try:
            # We don't have the internal run_simulation from main.py, but we can do a simplified version:
            state.turn_start()
            actions = []
            for action in strategy.generate_more_turn_actions():
                print(f"Action: {action}")
                action.apply(state)
                actions.append(action)
                
            print(f"End of turn base storage: {state.base.storage}")
            
            for struct in state.structures.values():
                if hasattr(struct, 'storage') and struct.type != "BASE":
                    print(f"{struct.type} at {struct.x},{struct.y} storage: {struct.storage}")
            
            if state.base.storage.at_least(state.goal_resources):
                print("WON!")
                break
                
        except Exception as e:
            print(f"Error: {e}")
            import traceback
            traceback.print_exc()
            break
