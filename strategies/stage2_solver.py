import heapq
from typing import Generator
from .base_strategy import BaseStrategy
from game_simulation.actions import BaseAction, BuildAction, ExtractAction, TransferAction, ClaimWinAction
from game_simulation.game_types import StructureType, ResourceType, TerrainType

class Stage2Strategy(BaseStrategy):
    def __init__(self, game_state):
        super().__init__(game_state)
        self._highway_terrain = None

    # def _get_highway_terrain(self, state):
    #     if self._highway_terrain is None:
    #         self._highway_terrain = state.board.grid[9][3]
    #     return self._highway_terrain

    def _get_path(self, start, target, state):
        open_set = [(0, 0, start, [start])]
        visited = {}
        width = len(state.board.grid[0])
        height = len(state.board.grid)
        
        resource_nodes = {(n.x, n.y) for n in state.board.resource_nodes}
        # highway_terrain = self._get_highway_terrain(state)

        while open_set:
            cost, _, curr, path = heapq.heappop(open_set)
            if curr == target: return path

            if curr in visited and visited[curr] <= cost:
                continue
            visited[curr] = cost

            for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                nx, ny = curr[0] + dx, curr[1] + dy
                if 0 <= nx < width and 0 <= ny < height:
                    neighbor = (nx, ny)
                    if neighbor != target and neighbor in resource_nodes:
                        continue

                    struct = state.get_structure_at(nx, ny)
                    is_road = struct and struct.type == StructureType.ROAD
                    is_base = (nx == state.base.x and ny == state.base.y)
                    is_target = (neighbor == target)
                    is_natural_highway = state.board.grid[ny][nx] == TerrainType.PLANNED_ROAD

                    if is_road or is_base or is_target:
                        step_cost = 0.001
                    elif is_natural_highway:
                        step_cost = 0.5
                    else:
                        step_cost = 1
                    
                    heapq.heappush(open_set, (cost + step_cost, id(nx), neighbor, path + [neighbor]))
        return []

    def _path_cost(self, start, target, state):
        path = self._get_path(start, target, state)
        if not path: return 9999
        cost = 0
        for p in path[1:-1]:
            struct = state.get_structure_at(p[0], p[1])
            if not (struct and struct.type == StructureType.ROAD):
                cost += 1
        return cost

    def _initialize_targets(self, state):
        if hasattr(self, 'all_targets_initialized') and self.all_targets_initialized: return
        
        base_pos = (state.base.x, state.base.y)
        stones = [n for n in state.board.resource_nodes if n.resource == ResourceType.STONE]
        irons = [n for n in state.board.resource_nodes if n.resource == ResourceType.IRON_ORE]
        
        self.targets = []
        
        stones.sort(key=lambda n: self._path_cost(base_pos, (n.x, n.y), state))
        irons.sort(key=lambda n: self._path_cost(base_pos, (n.x, n.y), state))
        
        current_stone = state.base.storage.get(ResourceType.STONE, 0)
        iron_goal = state.goal_resources.get(ResourceType.IRON_ORE, 0)
        stone_goal = state.goal_resources.get(ResourceType.STONE, 0)
        
        if iron_goal == 0:
            # PURE STONE GOAL: Only build stone quarries!
            for s in stones:
                path = self._get_path(base_pos, (s.x, s.y), state)
                if path:
                    self.targets.append((s, path, StructureType.STONE_QUARRY, 10))
        elif irons:
            turns_left = getattr(state, 'max_turns', 20) - getattr(state, 'executed_turns', 0)
            
            # Sort irons by distance
            irons_with_cost = []
            for i in irons:
                dist = self._path_cost(base_pos, (i.x, i.y), state)
                irons_with_cost.append((i, dist))
                
            irons_with_cost.sort(key=lambda x: x[1])
            
            mines_needed = 0
            projected_iron = 0
            estimated_stone_needed = 0
            
            for i, dist in irons_with_cost:
                mines_needed += 1
                
                # Stone needed = distance for roads + 15 for mine
                estimated_stone_needed += dist + 15
                
                # Active turns = Total turns - turns to build road - 1 turn to build mine
                # Adding an extra -1 buffer because building multiple things slows everything down
                active_turns = max(0, turns_left - dist - 2)
                projected_iron += active_turns * 5
                
                if projected_iron >= iron_goal:
                    break
            
            # IMPORTANT: Are we *truly* able to blitz?
            # We need to make sure we don't just "afford" the stone cost, but can also actually build everything 
            # in the turns we have left and still hit the iron goal comfortably. 
            
            closest_iron_cost = irons_with_cost[0][1] + 15
            
            if current_stone > estimated_stone_needed + 15 and projected_iron > iron_goal and len(stones) > 0:
                # We have HUGE excess stone. We can full blitz safely.
                for i, _ in irons_with_cost[:mines_needed]:
                    path = self._get_path(base_pos, (i.x, i.y), state)
                    if path:
                        self.targets.append((i, path, StructureType.IRON_MINE, 15))
                        
                # Fallback stones
                for s in stones[:2]:
                    if not any(t[0] == s for t in self.targets):
                        path = self._get_path(base_pos, (s.x, s.y), state)
                        if path:
                            self.targets.append((s, path, StructureType.STONE_QUARRY, 10))
            else:
                # BOOTSTRAP MODE: Not enough cash. Build Stone first.
                
                # Put up to 6 stones in the queue first. We need HUGE economy to parallel build iron.
                for s in stones[:6]:
                    path = self._get_path(base_pos, (s.x, s.y), state)
                    if path:
                        self.targets.append((s, path, StructureType.STONE_QUARRY, 10))
                
                # Only queue the minimum necessary iron mines to win, don't overbuild and drain stone.
                # If we don't calculate mines_needed properly for a bootstrap phase, let's estimate 
                # we need max 7 mines for 100 iron or we queue them all if goal is huge.
                safe_mines_needed = min(len(irons_with_cost), max(1, (iron_goal + 15) // 15)) 
                
                # Sort the selected safe mines to prioritize building the closest ones first
                selected_irons = [i[0] for i in irons_with_cost[:safe_mines_needed]]
                for i in selected_irons:
                    path = self._get_path(base_pos, (i.x, i.y), state)
                    if path:
                        self.targets.append((i, path, StructureType.IRON_MINE, 15))
                        
        self.all_targets_initialized = True

    def generate_more_turn_actions(self) -> Generator[BaseAction, None, None]:
        if getattr(self, '_claimed', False): return
        state = self.game_state
        base_pos = (state.base.x, state.base.y)

        if state.base.storage.at_least(state.goal_resources):
            self._claimed = True
            yield ClaimWinAction(x=base_pos[0], y=base_pos[1])
            return

        self._initialize_targets(state)
        
        # --- THE FATAL BUG FIX: Track the budget locally! ---
        simulated_stone = state.base.storage.get(ResourceType.STONE, 0)
        
        # PHASE 1: BUILD
        for node, path, struct_type, cost in self.targets:
            pos = (node.x, node.y)
            extractor = state.get_structure_at(*pos)
            if extractor and extractor.type == struct_type:
                continue
            
            road_complete = True
            for p in path[1:-1]:
                struct = state.get_structure_at(p[0], p[1])
                if not (struct and struct.type == StructureType.ROAD):
                    if simulated_stone >= 1:
                        yield BuildAction(x=p[0], y=p[1], structure_type=StructureType.ROAD)
                        simulated_stone -= 1 # MUST DECREMENT
                    else:
                        road_complete = False
                        break
                        
            if not road_complete:
                break 
                
            if not state.get_structure_at(*pos):
                if simulated_stone >= cost:
                    yield BuildAction(x=pos[0], y=pos[1], structure_type=struct_type)
                    simulated_stone -= cost # MUST DECREMENT
                else:
                    break 

        # PHASE 2: EXTRACT & TRANSFER
        for node, path, struct_type, _ in self.targets:
            pos = (node.x, node.y)
            extractor = state.get_structure_at(*pos)
            
            if extractor and extractor.type == struct_type:
                if not extractor.extracted_this_turn:
                    yield ExtractAction(x=pos[0], y=pos[1])
                    extractor = state.get_structure_at(*pos)
                
                road_complete = True
                for p in path[1:-1]:
                    struct = state.get_structure_at(p[0], p[1])
                    if not (struct and struct.type == StructureType.ROAD):
                        road_complete = False
                        break
                        
                amount = extractor.storage.get(node.resource, 0)
                if amount > 0 and road_complete:
                    yield TransferAction(path=path[::-1], resource=ResourceType(node.resource), amount=amount)