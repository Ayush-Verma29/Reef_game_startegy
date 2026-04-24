import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import get_client, load_environment
from game_simulation.game_state import GameState
from strategies.stage2_solver import Stage2Strategy

def test():
    load_environment()
    client = get_client()
    task = client.get_task(3, '8ed0c2f5-aa28-4441-9545-630f24d5d03c')
    state = GameState(task.level)
    
    s = Stage2Strategy(state)
    s._initialize_targets(state)
    for t in s.targets:
        node, path, type, cost = t
        print(f"Target: {type.name} at ({node.x},{node.y}) - Built cost: {cost}, Path length: {len(path)}, Path stone cost: {s._path_cost((state.base.x, state.base.y), (node.x, node.y), state)}")

if __name__ == '__main__':
    test()
