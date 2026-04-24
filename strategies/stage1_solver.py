import heapq
from typing import Generator
from .base_strategy import BaseStrategy
from game_simulation.actions import BaseAction, BuildAction, ExtractAction, TransferAction, ClaimWinAction
from game_simulation.structures import StructureType, ResourceType
from visualizers.board import TerrainType 

class PlannedPathStrategy(BaseStrategy):
    def __init__(self, game_state):
        super().__init__(game_state)
        self._claimed = False
        self._initialized = False
        self.target_routes = []
        self._base_pos = None

    def _initialize_plan(self, state):
        """Uses Dijkstra to map optimal routes, favoring planned roads and bypassing obstacles."""
        if self._initialized: return
        self._initialized = True
        
        board = state.board
        self._base_pos = (state.base.x, state.base.y)
        width = len(board.grid[0])
        height = len(board.grid)
        
        stone_nodes = {(n.x, n.y) for n in board.resource_nodes if n.resource == ResourceType.STONE}
        planned_roads = {(x, y) for y, row in enumerate(board.grid) 
                         for x, tile in enumerate(row) if tile == TerrainType.PLANNED_ROAD.value}

        for target in stone_nodes:
            # pq stores: (cumulative_cost, current_node, path_array)
            pq = [(0, self._base_pos, [])]
            visited = set()
            best_path = None

            while pq:
                cost, current, path = heapq.heappop(pq)

                if current in visited: continue
                visited.add(current)

                if current == target:
                    best_path = path
                    break

                for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                    nx, ny = current[0] + dx, current[1] + dy
                    neighbor = (nx, ny)

                    if 0 <= nx < width and 0 <= ny < height:
                        if neighbor not in visited:
                            if neighbor == target:
                                # Target reached! (Cost doesn't matter for the final step)
                                heapq.heappush(pq, (cost + 1, neighbor, path + [neighbor]))
                            elif neighbor in stone_nodes:
                                # ABSOLUTE RULE: Cannot drive through other stone nodes!
                                continue 
                            elif neighbor in planned_roads:
                                # Cheap Highway
                                heapq.heappush(pq, (cost + 1, neighbor, path + [neighbor]))
                            else:
                                # Expensive Grass Bypass
                                heapq.heappush(pq, (cost + 10, neighbor, path + [neighbor]))

            if best_path:
                # The build route is the path minus the actual target node at the end
                build_route = best_path[:-1]
                self.target_routes.append((target, build_route))

        # Sort routes by their physical length so we build the closest quarries first
        self.target_routes.sort(key=lambda x: len(x[1]))

    def generate_more_turn_actions(self) -> Generator[BaseAction, None, None]:
        if self._claimed: return

        state = self.game_state
        self._initialize_plan(state)

        # 1. BUILD PHASE (Strict Priority Queue)
        for target_pos, route in self.target_routes:
            if state.get_structure_at(*target_pos):
                continue # Target operational, check the next one

            route_complete = True
            
            # A. Build missing roads
            for r_pos in route:
                if not state.get_structure_at(*r_pos):
                    if state.base.storage.get(ResourceType.STONE, 0) >= 1:
                        yield BuildAction(x=r_pos[0], y=r_pos[1], structure_type=StructureType.ROAD)
                    else:
                        route_complete = False
                        break # Out of funds for roads

            # B. Check if route is complete, then build Quarry
            if route_complete and all(state.get_structure_at(*p) for p in route):
                if state.base.storage.get(ResourceType.STONE, 0) >= 10:
                    yield BuildAction(x=target_pos[0], y=target_pos[1], structure_type=StructureType.STONE_QUARRY)
                else:
                    break # BUDGET PROTECTION: Wait to save up 10 stone
            else:
                break # Route not done, don't waste stone on farther targets yet

        # 2. EXTRACT & TRANSFER
        for target_pos, route in self.target_routes:
            quarry = state.get_structure_at(*target_pos)
            if quarry and quarry.type == StructureType.STONE_QUARRY:
                
                # Mine
                if not quarry.extracted_this_turn:
                    yield ExtractAction(x=target_pos[0], y=target_pos[1])
                    quarry = state.get_structure_at(*target_pos) # Refresh state

                # Transfer using the exact continuous Dijkstra route
                amount = quarry.storage.get(ResourceType.STONE, 0)
                if amount > 0:
                    transfer_path = [target_pos] + list(reversed(route)) + [self._base_pos]
                    
                    path_valid = all(state.get_structure_at(*p) for p in route)
                    if path_valid and len(transfer_path) >= 3:
                        yield TransferAction(path=transfer_path, resource=ResourceType.STONE, amount=amount)

        # 3. CLAIM WIN
        if state.base.storage.at_least(state.goal_resources):
            self._claimed = True
            yield ClaimWinAction(x=self._base_pos[0], y=self._base_pos[1])