import heapq
import logging
from typing import Generator, List, Tuple, Set, Dict

from .base_strategy import BaseStrategy
from game_simulation.actions import (
    BaseAction, BuildAction, ExtractAction, TransferAction, ProduceAction, ClaimWinAction
)
from game_simulation.game_types import StructureType, ResourceType, TerrainType

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

class Stage3Strategy(BaseStrategy):
    def __init__(self, game_state):
        super().__init__(game_state)
        self._claimed = False

    # ==========================================
    # MAIN PIPELINE
    # ==========================================
    def generate_more_turn_actions(self) -> Generator[BaseAction, None, None]:
        if self._claimed: return

        self.state = self.game_state
        self.base_pos = (self.state.base.x, self.state.base.y)
        self.available_stone = self.state.base.storage.get(ResourceType.STONE, 0)
        
        # Track BOTH Iron and Iron Ore
        self.goal_iron = self.state.goal_resources.get(ResourceType.IRON, 0)
        self.goal_iron_ore = self.state.goal_resources.get(ResourceType.IRON_ORE, 0)
        self.current_iron = self.state.base.storage.get(ResourceType.IRON, 0)
        self.current_iron_ore = self.state.base.storage.get(ResourceType.IRON_ORE, 0)
        
        turn_idx = getattr(self.state, "executed_turns", 0)
        
        # ==========================================
        # THE TRI-STATE WIN CHECKER
        # ==========================================
        stone_goal = self.state.goal_resources.get(ResourceType.STONE, 0)
        
        stone_met = (stone_goal == 0) or (self.available_stone >= stone_goal)
        iron_met = (self.goal_iron == 0) or (self.current_iron >= self.goal_iron)
        ore_met = (self.goal_iron_ore == 0) or (self.current_iron_ore >= self.goal_iron_ore)
        
        has_visible_goal = (stone_goal > 0 or self.goal_iron > 0 or self.goal_iron_ore > 0)
        
        # 1. Visible Goals
        if stone_met and iron_met and ore_met and has_visible_goal:
            logger.info("Visible goal reached! Returning home to claim the win.")
            yield ClaimWinAction(x=self.state.base.x, y=self.state.base.y)
            self._claimed = True
            return
            
        # 2. Hidden Goals
        if not has_visible_goal:
            max_turns = getattr(self.state, 'max_turns', 16)
            if turn_idx >= max_turns - 1:
                logger.info(f"Hidden goal map! Claiming win with {self.available_stone} Stone!")
                yield ClaimWinAction(x=self.state.base.x, y=self.state.base.y)
                self._claimed = True
                return
        # ==========================================

        materials = self._step1_analyze_grid()
        
        optimal_paths, smelter_spots, mine_hub = self._step3_find_optimal_paths(materials)

        if self._step5_claim_win_check():
            logger.info("Goal reached! Returning home to claim the win.")
            self._claimed = True
            yield ClaimWinAction(x=self.base_pos[0], y=self.base_pos[1])
            return

        yield from self._step4_collect_materials(materials, optimal_paths, smelter_spots)

    # ==========================================
    # STEP IMPLEMENTATIONS
    # ==========================================
    def _step1_analyze_grid(self) -> Dict[str, List[Tuple[int, int]]]:
        materials = {'STONE': [], 'IRON_ORE': []}
        for node in getattr(self.state.board, "resource_nodes", []):
            res_type = self._get_node_resource_type(node)
            if res_type == ResourceType.STONE: materials['STONE'].append((node.x, node.y))
            elif res_type == ResourceType.IRON_ORE: materials['IRON_ORE'].append((node.x, node.y))
        return materials

    def _step3_find_optimal_paths(self, materials):
        optimal_paths = {}
        for target in materials['STONE'] + materials['IRON_ORE']:
            optimal_paths[target] = self._calculate_silver_path(self.base_pos, target)
            
        valid_ores = [p for p in materials['IRON_ORE'] if optimal_paths.get(p)]
        if valid_ores:
            valid_ores.sort(key=lambda p: self._path_build_cost(optimal_paths[p]))
            mine_hub = valid_ores[0]
        else:
            mine_hub = self.base_pos
            
        smelter_spots = self._find_smelter_spots(mine_hub)
        for spot in smelter_spots:
            optimal_paths[spot] = self._calculate_silver_path(self.base_pos, spot)
            
        return optimal_paths, smelter_spots, mine_hub

    def _step4_collect_materials(self, materials, optimal_paths, smelter_spots):
        yield from self._build_infrastructure(materials, optimal_paths, smelter_spots)
        yield from self._extract_resources(materials)
        yield from self._process_iron(smelter_spots)
        yield from self._transfer_to_base(smelter_spots)

    def _step5_claim_win_check(self) -> bool:
        return self.state.base.storage.at_least(self.state.goal_resources)

    # ==========================================
    # A* PATHFINDING ALGORITHM
    # ==========================================
    def _calculate_silver_path(self, start, target) -> List[Tuple[int, int]]:
        width, height = len(self.state.board.grid[0]), len(self.state.board.grid)
        def heuristic(a, b): return abs(a[0] - b[0]) + abs(a[1] - b[1])
        
        open_set = [(0.0 + heuristic(start, target), 0, start, [start])]
        g_scores = {start: 0.0}
        counter = 0
        resource_coords = {(n.x, n.y) for n in getattr(self.state.board, "resource_nodes", [])}

        while open_set:
            _, _, curr, path = heapq.heappop(open_set)
            
            if curr == target: 
                if len(path) < 3: continue 
                return path
                
            for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                nx, ny = curr[0] + dx, curr[1] + dy
                if not (0 <= nx < width and 0 <= ny < height): continue
                neighbor = (nx, ny)
                
                if neighbor != target and neighbor in resource_coords: continue
                if neighbor == self.base_pos and neighbor != target and neighbor != start: continue
                
                struct = self.state.get_structure_at(nx, ny)
                terrain = self.state.board.grid[ny][nx]
                
                is_built_road = struct is not None and struct.type == StructureType.ROAD
                is_silver_road = terrain == TerrainType.PLANNED_ROAD
                
                # Priority: Built (0.1) > Silver (1.0) > Green Grass (5.0)
                if is_built_road or neighbor == target: step_cost = 0.1
                elif is_silver_road: step_cost = 1.0
                else: step_cost = 5.0
                
                tentative_g_score = g_scores[curr] + step_cost
                
                if neighbor == target:
                    counter += 1
                    heapq.heappush(open_set, (tentative_g_score, counter, neighbor, path + [neighbor]))
                    continue

                if neighbor not in g_scores or tentative_g_score < g_scores[neighbor]:
                    g_scores[neighbor] = tentative_g_score
                    f_score = tentative_g_score + heuristic(neighbor, target)
                    counter += 1
                    heapq.heappush(open_set, (f_score, counter, neighbor, path + [neighbor]))
        return []

    # ==========================================
    # LOGISTICS & OPERATIONS
    # ==========================================
    def _build_infrastructure(self, materials, optimal_paths, smelter_spots):
        planned = set(self.state.structures.keys())
        
        # valid_stones = [p for p in materials['STONE'] if optimal_paths.get(p)]
        # closest_stone = sorted(valid_stones, key=lambda p: self._path_build_cost(optimal_paths[p]))
        
        # valid_ores = [p for p in materials['IRON_ORE'] if optimal_paths.get(p)]
        # closest_ore = sorted(valid_ores, key=lambda p: self._path_build_cost(optimal_paths[p]))
        
        # EXPLICIT FILTERING to avoid length-0 path bugs
        valid_stones = [p for p in materials['STONE'] if optimal_paths.get(p)]
        # Target absolute physical proximity to guarantee queue stability
        closest_stone = sorted(valid_stones, key=lambda p: abs(p[0] - self.base_pos[0]) + abs(p[1] - self.base_pos[1]))
        
        valid_ores = [p for p in materials['IRON_ORE'] if optimal_paths.get(p)]
        # Target absolute physical proximity to guarantee queue stability
        closest_ore = sorted(valid_ores, key=lambda p: abs(p[0] - self.base_pos[0]) + abs(p[1] - self.base_pos[1]))
        
        # # ==========================================
        # # THE 300-IRON HYPER-QUEUE
        # # ==========================================
        # build_queue = []
        
        # # 1. 5-Quarry Overdrive (25 Stone/turn)
        # for i in range(min(5, len(closest_stone))):
        #     build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[i]))
            
        # # 2. Pipeline 1
        # if len(closest_ore) > 0: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[0]))
        # for i in range(min(4, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 3. Pipeline 2
        # if len(closest_ore) > 1: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[1]))
        # for i in range(4, min(8, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 4. Pipeline 3
        # if len(closest_ore) > 2: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[2]))
        # for i in range(8, min(12, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 5. Pipeline 4 & Spam
        # if len(closest_ore) > 3: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[3]))
        # for i in range(12, min(25, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))
        # # ==========================================
        # # ==========================================
        # # THE INTERLACED HYPER-QUEUE
        # # ==========================================
        # build_queue = []
        
        # # 1. Fast Economy Boot (3 Quarries = 15 Stone/turn)
        # for i in range(min(3, len(closest_stone))):
        #     build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[i]))
            
        # # 2. Pipeline 1 (Get Iron flowing instantly on Turn 3)
        # if len(closest_ore) > 0: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[0]))
        # for i in range(min(2, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 3. Secure Late-Game Economy (Quarries 4 & 5)
        # for i in range(3, min(5, len(closest_stone))):
        #     build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[i]))

        # # 4. Finish Pipeline 1 & Start Pipeline 2
        # for i in range(2, min(4, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))
        # if len(closest_ore) > 1: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[1]))
        # for i in range(4, min(8, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 5. Pipeline 3
        # if len(closest_ore) > 2: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[2]))
        # for i in range(8, min(12, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 6. Pipeline 4 & Spam
        # if len(closest_ore) > 3: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[3]))
        # for i in range(12, min(30, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))
        # # ==========================================
        # # ==========================================
        # # THE AVALANCHE QUEUE
        # # ==========================================
        # build_queue = []
        
        # # 1. Core Economy (3 Quarries = 15 Stone/turn)
        # for i in range(min(3, len(closest_stone))):
        #     build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[i]))
            
        # # 2. First Pipeline (1 Mine -> 2 Smelters)
        # if len(closest_ore) > 0: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[0]))
        # for i in range(min(2, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 3. 4th Quarry + 2nd Mine (Huge mid-game jump)
        # if len(closest_stone) > 3: build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[3]))
        # if len(closest_ore) > 1: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[1]))
        
        # # 4. Scale Processors for 2 Mines
        # for i in range(2, min(5, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 5. 3rd Mine
        # if len(closest_ore) > 2: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[2]))
        # for i in range(5, min(9, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 6. 4th Mine & Uncapped Spam
        # if len(closest_ore) > 3: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[3]))
        # for i in range(9, min(25, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))
        # # ==========================================
        # # ==========================================
        # # THE ABSOLUTE STABILITY QUEUE
        # # ==========================================
        # build_queue = []
        
        # # 1. Fast Economy Boot (3 Quarries = 15 Stone/turn)
        # for i in range(min(3, len(closest_stone))):
        #     build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[i]))
            
        # # 2. Pipeline 1 (Get Iron flowing instantly)
        # if len(closest_ore) > 0: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[0]))
        # for i in range(min(3, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 3. Secure Late-Game Economy (4th Quarry)
        # if len(closest_stone) > 3: build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[3]))

        # # 4. Pipeline 2
        # if len(closest_ore) > 1: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[1]))
        # for i in range(3, min(7, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 5. Pipeline 3
        # if len(closest_ore) > 2: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[2]))
        # for i in range(7, min(12, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 6. Pipeline 4 & Spam
        # if len(closest_ore) > 3: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[3]))
        # for i in range(12, min(30, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))
        # # ==========================================
        # # ==========================================
        # # THE GOLDEN RATIO QUEUE (2.5 Smelters per Mine) ------------------WORKED VERY WELL !!!!!!!!!
        # # ==========================================
        # build_queue = []
        
        # # 1. 4-Quarry Monolith (20 Stone/turn = 1 Smelter EVERY turn)
        # for i in range(min(4, len(closest_stone))):
        #     build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[i]))
            
        # # 2. Pipeline 1 (1 Mine perfectly feeds 2 Smelters)
        # if len(closest_ore) > 0: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[0]))
        # for i in range(min(2, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 3. Pipeline 2 (2nd Mine comes online just in time for Smelters 3, 4, 5)
        # if len(closest_ore) > 1: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[1]))
        # for i in range(2, min(5, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 4. Pipeline 3
        # if len(closest_ore) > 2: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[2]))
        # for i in range(5, min(8, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 5. Pipeline 4 & Spam
        # if len(closest_ore) > 3: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[3]))
        # for i in range(8, min(25, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))
        # # ==========================================
        # # ==========================================
        # # THE 3-TO-1 OVERDRIVE QUEUE --------------- didn't WORK XXXXXXXXXX
        # # ==========================================
        # build_queue = []
        
        # # 1. 4-Quarry Monolith (20 Stone/turn = 1 Smelter EVERY turn)
        # for i in range(min(4, len(closest_stone))):
        #     build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[i]))
            
        # # 2. Pipeline 1 (1 Mine feeds 3 Smelters to guarantee zero Ore backlog)
        # if len(closest_ore) > 0: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[0]))
        # for i in range(min(5, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 3. Pipeline 2 
        # if len(closest_ore) > 1: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[1]))
        # for i in range(3, min(6, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 4. Pipeline 3
        # if len(closest_ore) > 2: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[2]))
        # for i in range(6, min(9, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 5. Pipeline 4 & Spam
        # if len(closest_ore) > 3: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[3]))
        # for i in range(9, min(25, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))
        # # ==========================================
        # # ==========================================
        # # THE PERFECT 5-FOR-2 RATIO QUEUE
        # # ==========================================
        # build_queue = []
        
        # # 1. 4-Quarry Monolith (20 Stone/turn = 1 Smelter EVERY turn)
        # for i in range(min(4, len(closest_stone))):
        #     build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[i]))
            
        # # 2. Block 1: Mine 1 feeds exactly 2 Smelters
        # if len(closest_ore) > 0: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[0]))
        # for i in range(min(2, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 3. Block 2: Mine 2 brings the total to 5 Smelters
        # if len(closest_ore) > 1: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[1]))
        # for i in range(2, min(5, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 4. Block 3: Mine 3 feeds 2 more Smelters (Total 7)
        # if len(closest_ore) > 2: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[2]))
        # for i in range(5, min(7, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 5. Block 4: Mine 4 brings total to 10 Smelters
        # if len(closest_ore) > 3: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[3]))
        # for i in range(7, min(10, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 6. Mass Spam
        # if len(closest_ore) > 4: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[4]))
        # for i in range(10, min(30, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))
        # # ==========================================
        # # ==========================================
        # # THE 5-QUARRY DOUBLE-DROP QUEUE ------------------ WORKED VERY WELL !!!!!!!!! perfect!!
        # # ==========================================
        # build_queue = []
        
        # # 1. 5-Quarry Overdrive (25 Stone/turn = Bank extra stone for double-drops)
        # for i in range(min(5, len(closest_stone))):
        #     build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[i]))
            
        # # 2. Block 1 (Mine 1 feeds exactly 2 Smelters)
        # if len(closest_ore) > 0: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[0]))
        # for i in range(min(2, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 3. Block 2 (Mine 2 brings total to 5 Smelters)
        # if len(closest_ore) > 1: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[1]))
        # for i in range(2, min(5, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 4. Block 3 (Mine 3 brings total to 8 Smelters)
        # if len(closest_ore) > 2: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[2]))
        # for i in range(5, min(8, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 5. Block 4 (Mine 4 brings total to 12 Smelters)
        # if len(closest_ore) > 3: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[3]))
        # for i in range(8, min(12, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        # # 6. Block 5 & Mass Spam
        # if len(closest_ore) > 4: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[4]))
        # for i in range(12, min(30, len(smelter_spots))):
        #     build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))
        # # ==========================================
        # # ==========================================
        # # THE ADAPTIVE QUEUE --small check 
        # # ==========================================
        # build_queue = []
        
        # # Check if this is a Pure Stone map (No Iron needed, or no Iron exists)
        # if getattr(self, 'goal_iron', 0) == 0 or len(closest_ore) == 0:
        #     # MAXIMUM ROI: 18 Quarries continues the exponential scaling to crush 500 Stone
        #     for i in range(min(18, len(closest_stone))):
        #         build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[i]))
                
        # # Otherwise, execute the 5-Quarry Double-Drop for Iron maps
        # else:
        #     # 1. 5-Quarry Overdrive (25 Stone/turn = Bank extra stone for double-drops)
        #     for i in range(min(5, len(closest_stone))):
        #         build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[i]))
                
        #     # 2. Block 1 (Mine 1 feeds exactly 2 Smelters)
        #     if len(closest_ore) > 0: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[0]))
        #     for i in range(min(2, len(smelter_spots))):
        #         build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        #     # 3. Block 2 (Mine 2 brings total to 5 Smelters)
        #     if len(closest_ore) > 1: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[1]))
        #     for i in range(2, min(5, len(smelter_spots))):
        #         build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        #     # 4. Block 3 (Mine 3 brings total to 8 Smelters)
        #     if len(closest_ore) > 2: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[2]))
        #     for i in range(5, min(8, len(smelter_spots))):
        #         build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        #     # 5. Block 4 (Mine 4 brings total to 12 Smelters)
        #     if len(closest_ore) > 3: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[3]))
        #     for i in range(8, min(12, len(smelter_spots))):
        #         build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        #     # 6. Block 5 & Mass Spam
        #     if len(closest_ore) > 4: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[4]))
        #     for i in range(12, min(30, len(smelter_spots))):
        #         build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))
        # # ==========================================
        # # ==========================================
        # # THE ADAPTIVE QUEUE
        # # ==========================================
        # build_queue = []
        
        # # Check if this is a Pure Stone map (No Iron needed, or no Iron exists)
        # if getattr(self, 'goal_iron', 0) == 0 or len(closest_ore) == 0:
        #     # 1. Sort dynamically by true road cost to buy the cheapest, highest-ROI Quarries first
        #     profit_stones = sorted(valid_stones, key=lambda p: self._path_build_cost(optimal_paths[p]))
            
        #     # 2. Cap at 15 Quarries. The final edge nodes cost 20+ Stone to reach and actively drain your bank.
        #     for i in range(min(15, len(profit_stones))):
        #         build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, profit_stones[i]))
                
        # # Otherwise, execute the 5-Quarry Double-Drop for Iron maps
        # else:
        #     # 1. 5-Quarry Overdrive (25 Stone/turn = Bank extra stone for double-drops)
        #     for i in range(min(5, len(closest_stone))):
        #         build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[i]))
                
        #     # 2. Block 1 (Mine 1 feeds exactly 2 Smelters)
        #     if len(closest_ore) > 0: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[0]))
        #     for i in range(min(2, len(smelter_spots))):
        #         build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        #     # 3. Block 2 (Mine 2 brings total to 5 Smelters)
        #     if len(closest_ore) > 1: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[1]))
        #     for i in range(2, min(5, len(smelter_spots))):
        #         build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        #     # 4. Block 3 (Mine 3 brings total to 8 Smelters)
        #     if len(closest_ore) > 2: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[2]))
        #     for i in range(5, min(8, len(smelter_spots))):
        #         build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        #     # 5. Block 4 (Mine 4 brings total to 12 Smelters)
        #     if len(closest_ore) > 3: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[3]))
        #     for i in range(8, min(12, len(smelter_spots))):
        #         build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

        #     # 6. Block 5 & Mass Spam
        #     if len(closest_ore) > 4: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[4]))
        #     for i in range(12, min(30, len(smelter_spots))):
        #         build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))
        # # ==========================================
        # ==========================================
        # THE TRI-STATE ADAPTIVE QUEUE
        # ==========================================
        build_queue = []
        
        goal_iron = getattr(self, 'goal_iron', 0)
        goal_iron_ore = getattr(self, 'goal_iron_ore', 0)
        
        # STATE 1: PURE STONE
        if goal_iron == 0 and goal_iron_ore == 0:
            profit_stones = sorted(valid_stones, key=lambda p: self._path_build_cost(optimal_paths[p]))
            
            # DYNAMIC ROI CAP: Scale the economy based on how much time we have to profit
            max_t = getattr(self.state, 'max_turns', 16)
            if max_t <= 8:
                quarry_cap = 3   # Blitz maps (7-8 turns) - Stop spending immediately
            elif max_t <= 12:
                quarry_cap = 7   # Mid-length maps (11-12 turns)
            else:
                quarry_cap = 15  # Long maps (15+ turns) - Exponential scaling
                
            for i in range(min(quarry_cap, len(profit_stones))):
                build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, profit_stones[i]))
                
        # STATE 2: RAW IRON ORE (Smelters ruin the run!)
        elif goal_iron_ore > 0 and goal_iron == 0:
            for i in range(min(5, len(closest_stone))):
                build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[i]))
            for i in range(min(15, len(closest_ore))):
                build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[i]))
                
        # STATE 3: REFINED IRON (The 5-Quarry Double-Drop)
        else:
            for i in range(min(5, len(closest_stone))):
                build_queue.append(('QUARRY', StructureType.STONE_QUARRY, 10, closest_stone[i]))
                
            if len(closest_ore) > 0: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[0]))
            for i in range(min(2, len(smelter_spots))):
                build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

            if len(closest_ore) > 1: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[1]))
            for i in range(2, min(5, len(smelter_spots))):
                build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

            if len(closest_ore) > 2: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[2]))
            for i in range(5, min(8, len(smelter_spots))):
                build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

            if len(closest_ore) > 3: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[3]))
            for i in range(8, min(12, len(smelter_spots))):
                build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))

            if len(closest_ore) > 4: build_queue.append(('MINE', StructureType.IRON_MINE, 15, closest_ore[4]))
            for i in range(12, min(30, len(smelter_spots))):
                build_queue.append(('SMELTER', StructureType.SMELTER, 20, smelter_spots[i]))
        # ==========================================
        
        
        for label, struct_type, cost, target_pos in build_queue:
            if target_pos in planned and self._is_type(target_pos, struct_type): continue
            
            path = optimal_paths.get(target_pos, [])
            if not path: continue
            
            for pos in path[1:-1]:
                if pos == self.base_pos: continue 
                if pos not in planned:
                    if self._can_build_at(pos, planned) and self.available_stone >= 1:
                        self.available_stone -= 1
                        planned.add(pos)
                        logger.info(f"Building ROAD at {pos}")
                        yield BuildAction(x=pos[0], y=pos[1], structure_type=StructureType.ROAD)
                    else:
                        break 
            
            if target_pos not in planned and self._can_build_at(target_pos, planned) and self.available_stone >= cost:
                self.available_stone -= cost
                planned.add(target_pos)
                logger.info(f"Building {label} at {target_pos}")
                yield BuildAction(x=target_pos[0], y=target_pos[1], structure_type=struct_type)
                
            if target_pos not in planned: break

    def _extract_resources(self, materials):
        for res_type in ['STONE', 'IRON_ORE']:
            struct_enum = StructureType.STONE_QUARRY if res_type == 'STONE' else StructureType.IRON_MINE
            for pos in materials[res_type]:
                if self._is_type(pos, struct_enum):
                    st = self._struct_at(pos)
                    if not getattr(st, 'extracted_this_turn', False): yield ExtractAction(x=pos[0], y=pos[1])

    def _process_iron(self, smelter_spots):
        mines = [pos for pos, st in self.state.structures.items() if st.type == StructureType.IRON_MINE]
        smelters = [pos for pos, st in self.state.structures.items() if st.type == StructureType.SMELTER]
        
        in_flight_ore = {s_pos: 0 for s_pos in smelters}
        
        for m_pos in mines:
            ore_amount = self._inv_amount(m_pos, ResourceType.IRON_ORE)
            if ore_amount <= 0: continue
            
            local_smelters = sorted(smelters, key=lambda s: abs(s[0]-m_pos[0]) + abs(s[1]-m_pos[1]))
            for s_pos in local_smelters:
                path = self._calculate_silver_path(m_pos, s_pos)
                if self._is_path_built(path):
                    current_s_inv = self._inv_amount(s_pos, ResourceType.IRON_ORE) + in_flight_ore[s_pos]
                    
                    # FIX: Increased buffer to 3. Prevents Mines from holding onto Ore needlessly.
                    need = max(0, 2 - current_s_inv)
                    send = min(ore_amount, need)
                    
                    if send > 0:
                        yield TransferAction(path=path, resource=ResourceType.IRON_ORE, amount=send)
                        ore_amount -= send
                        in_flight_ore[s_pos] += send
                        if ore_amount <= 0: break

        for s_pos in smelters:
            st = self._struct_at(s_pos)
            if not getattr(st, 'produced_this_turn', False) and self._inv_amount(s_pos, ResourceType.IRON_ORE) >= 1:
                yield ProduceAction(x=s_pos[0], y=s_pos[1])

    def _transfer_to_base(self, smelter_spots):
        for pos, st in self.state.structures.items():
            # 1. Transfer Stone from Quarries
            if st.type == StructureType.STONE_QUARRY:
                amt = self._inv_amount(pos, ResourceType.STONE)
                if amt > 0:
                    path = self._calculate_silver_path(pos, self.base_pos)
                    if self._is_path_built(path): yield TransferAction(path=path, resource=ResourceType.STONE, amount=amt)
            
            # 2. Transfer Refined Iron from Smelters
            elif st.type == StructureType.SMELTER:
                amt = self._inv_amount(pos, ResourceType.IRON)
                if amt > 0:
                    path = self._calculate_silver_path(pos, self.base_pos)
                    if self._is_path_built(path): yield TransferAction(path=path, resource=ResourceType.IRON, amount=amt)
                    
            # 3. Transfer Raw Ore from Mines (ONLY if the goal demands it)
            elif st.type == StructureType.IRON_MINE and getattr(self, 'goal_iron_ore', 0) > 0:
                amt = self._inv_amount(pos, ResourceType.IRON_ORE)
                if amt > 0:
                    path = self._calculate_silver_path(pos, self.base_pos)
                    if self._is_path_built(path): yield TransferAction(path=path, resource=ResourceType.IRON_ORE, amount=amt)

    # ==========================================
    # HELPERS
    # ==========================================
    def _path_build_cost(self, path):
        if not path: return 999
        cost = 0
        for p in path[1:-1]:
            if p == self.base_pos: continue
            if not self._is_type(p, StructureType.ROAD):
                cost += 1
        return cost

    def _get_node_resource_type(self, node):
        for attr in ("resource_type", "type", "resource"):
            if hasattr(node, attr): return getattr(node, attr)
        return None
    def _struct_at(self, p): return self.state.get_structure_at(p[0], p[1])
    def _is_type(self, p, t):
        st = self._struct_at(p)
        return st is not None and getattr(st, "type", None) == t
    def _inv_amount(self, p, res):
        st = self._struct_at(p)
        return st.storage[res] if st and hasattr(st, "storage") else 0
    def _is_path_built(self, path):
        if not path or len(path) < 3: return False
        return all(self._is_type(p, StructureType.ROAD) for p in path[1:-1])
    def _can_build_at(self, p, planned_set):
        for dx, dy in [(0,1),(0,-1),(1,0),(-1,0)]:
            nx, ny = p[0]+dx, p[1]+dy
            if (nx, ny) == self.base_pos or (nx, ny) in planned_set: return True
        return False

    def _find_smelter_spots(self, mine_hub) -> List[Tuple[int, int]]:
        width, height = len(self.state.board.grid[0]), len(self.state.board.grid)
        spots = []
        resource_coords = {(n.x, n.y) for n in getattr(self.state.board, "resource_nodes", [])}
        
        for y in range(height):
            for x in range(width):
                p = (x, y)
                terrain = self.state.board.grid[y][x]
                
                if terrain == TerrainType.PLANNED_ROAD or p == self.base_pos or p in resource_coords: 
                    continue
                    
                struct = self._struct_at(p)
                if struct and struct.type != StructureType.SMELTER: 
                    continue
                
                # Spawn organically off any valid road network
                is_adjacent_to_road = False
                for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < width and 0 <= ny < height:
                        if self.state.board.grid[ny][nx] == TerrainType.PLANNED_ROAD or self._is_type((nx, ny), StructureType.ROAD):
                            is_adjacent_to_road = True
                            break
                            
                is_adjacent_to_base = (abs(x - self.base_pos[0]) + abs(y - self.base_pos[1]) == 1)
                
                if is_adjacent_to_road and not is_adjacent_to_base: 
                    spots.append(p)
                    
        # Cluster at the Base so finished Iron drops instantly
        spots.sort(key=lambda spot: abs(spot[0] - self.base_pos[0]) + abs(spot[1] - self.base_pos[1]))
        return spots