import sys
import os

# Add the parent directory to the path so we can import from game_simulation
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from game_simulation.game_types import TerrainType
from strategies.stage2_solver import Stage2Strategy

print("Successfully imported Stage2Strategy and TerrainType")
print(f"TerrainType.PLANNED_ROAD value is: {TerrainType.PLANNED_ROAD}")
