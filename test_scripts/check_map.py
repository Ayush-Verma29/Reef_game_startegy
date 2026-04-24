import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import get_client, load_environment
from game_simulation.game_state import GameState

def check_stuff():
    load_environment()
    client = get_client()
    task = client.get_task(2, 'acd12c9f-ae93-4837-9e7c-54a0e0d1c234')
    state = GameState(task.level)
    print(f"Max turns: {state.max_turns}")
    print(f"Goal: {state.goal_resources}")
    print(f"Starting stone: {state.base.storage.get('STONE', 0)}")
    
    for n in state.board.resource_nodes:
        print(f"Node at {n.x}, {n.y}: {n.resource}")

if __name__ == '__main__':
    check_stuff()
