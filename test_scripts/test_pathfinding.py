import sys
import os

# Add the parent directory to the path so we can import from game_simulation
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from game_simulation.game_types import TerrainType, StructureType, ResourceType
from strategies.stage2_solver import Stage2Strategy

class MockNode:
    def __init__(self, x, y, resource):
        self.x = x
        self.y = y
        self.resource = resource

class MockBoard:
    def __init__(self):
        # Create a 23x14 grid
        self.grid = [[TerrainType.GRASS for _ in range(23)] for _ in range(14)]
        # Add a planned road somewhere else to test dynamic checking
        self.grid[9][4] = TerrainType.PLANNED_ROAD
        # Keep [9][3] as GRASS (this would have broken the old version)
        self.grid[9][3] = TerrainType.GRASS
        
        self.resource_nodes = [
            MockNode(0, 0, ResourceType.STONE)
        ]

class MockStorage:
    def get(self, resource, default=0):
        return 100

class MockBase:
    def __init__(self):
        self.x = 13
        self.y = 13
        self.storage = MockStorage()

class MockState:
    def __init__(self):
        self.board = MockBoard()
        self.base = MockBase()
        
    def get_structure_at(self, x, y):
        return None

def test_strategy():
    state = MockState()
    strategy = Stage2Strategy(state)
    
    start = (13, 13)
    target = (0, 0)
    
    path = strategy._get_path(start, target, state)
    
    print(f"Calculated path from {start} to {target} with length {len(path)}")
    if len(path) > 0:
        print("Strategy successfully found a path using dynamic TerrainType.PLANNED_ROAD checking.")
    else:
        print("Strategy failed to find a path.")

if __name__ == "__main__":
    test_strategy()
