
import sys
import os

# Add the project root to sys.path
sys.path.append(os.getcwd())

from game_simulation.game_state import GameState
from api_client.models import LevelDefinition, LevelBoard, LevelGoal, ResourceNode, Structure
from strategies.stage3_solver import Stage3Strategy
from game_simulation.game_types import ResourceType, StructureType

def reproduce():
    # Mock level definition based on failed_grid3.txt
    # Base at (3, 0)
    # Iron at (9, 2), (4, 5)
    # Stone at (8, 6), (0, 7)
    # Roads exist as seen in grid
    
    board = LevelBoard(
        width=11,
        height=8,
        grid=[["GRASS" for _ in range(11)] for _ in range(8)],
        resource_nodes=[
            ResourceNode(resource="IRON_ORE", x=9, y=2),
            ResourceNode(resource="IRON_ORE", x=4, y=5),
            ResourceNode(resource="STONE", x=8, y=6),
            ResourceNode(resource="STONE", x=0, y=7),
        ]
    )
    
    # Fill in roads from grid
    roads = [
        (3,1), (3,2), (3,3), (3,4), (3,5), (3,6), (4,6), (5,6), (6,6), (7,6),
        (8,2), (8,3), (8,4), (8,5), (3,7), (2,7), (1,7)
    ]
    structures = [Structure(type="BASE", x=3, y=0, storage={"STONE": 10})]
    for rx, ry in roads:
        structures.append(Structure(type="ROAD", x=rx, y=ry))
        
    level = LevelDefinition(
        spec_number=1,
        max_turns=100,
        board=board,
        structures=structures,
        level_goal=LevelGoal(target_structure_type="BASE", target_resources={"IRON": 10})
    )
    
    state = GameState(level)
    print(f"Structures in state: {state.structures}")
    for pos, s in state.structures.items():
        print(f"  {pos}: {type(s)} {s.type}")
    
    strategy = Stage3Strategy(state)
    
    print("--- Turn 1 ---")
    strategy.generate_next_turn()
    print(f"Turn 1 actions: {[str(a) for a in strategy.plan[0]]}")
    print(f"Base stone after Turn 1: {state.base.storage.get(ResourceType.STONE)}")
    
    print("--- Turn 2 ---")
    try:
        strategy.generate_next_turn()
        print(f"Turn 2 actions: {[str(a) for a in strategy.plan[1]]}")
    except Exception as e:
        print(f"Turn 2 failed: {e}")

if __name__ == "__main__":
    reproduce()
