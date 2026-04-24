

#failed 

def _bfs_path(self, start, goal, allowed_tiles):
        """Dynamic BFS to find a valid route home for each truck."""
        queue = [[start]]
        visited = {start}
        while queue:
            path = queue.pop(0)
            current = path[-1]
            if current == goal:
                return path
            for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                neighbor = (current[0] + dx, current[1] + dy)
                if neighbor == goal:
                    return path + [neighbor]
                if neighbor in allowed_tiles and neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(path + [neighbor])
        return []

#tried again with frontier expansion.


def _bfs_path(self, start, goal, allowed_tiles):
        """Simple BFS that strictly travels on built roads to reach the base."""
        queue = [[start]]
        visited = {start}
        while queue:
            path = queue.pop(0)
            current = path[-1]
            if current == goal: return path
            
            for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                neighbor = (current[0] + dx, current[1] + dy)
                if neighbor == goal:
                    return path + [neighbor]
                if neighbor in allowed_tiles and neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(path + [neighbor])
        return []
    
#weighted dijstra algorithm that prefers roads but can consider unbuilt tiles if they are the only option.
# using heapq for priority queue management.

# The "Blitz vs. Bootstrap" Check
from collections import deque
from typing import Generator
from .base_strategy import BaseStrategy
from game_simulation.actions import BaseAction, BuildAction, ExtractAction, TransferAction, ClaimWinAction
from game_simulation.game_types import StructureType, ResourceType

class Stage2Strategy(BaseStrategy):
    def __init__(self, game_state):
        super().__init__(game_state)
        self._claimed = False
        self._initialized = False
        self.targets = []
        self._base_pos = None

    def get_path_length(self, start, target, state):
        """Calculates the exact number of roads needed to reach a target."""
        q = deque([[start]])
        visited = {start}
        resource_positions = {(n.x, n.y) for n in state.board.resource_nodes}
        width = len(state.board.grid[0])
        height = len(state.board.grid)
        
        while q:
            path = q.popleft()
            curr = path[-1]
            
            for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                nx, ny = curr[0] + dx, curr[1] + dy
                neighbor = (nx, ny)
                if 0 <= nx < width and 0 <= ny < height:
                    if neighbor == target:
                        return len(path) - 1 # Exclude Base and Target from road count
                    if neighbor not in visited and neighbor not in resource_positions:
                        visited.add(neighbor)
                        q.append(path + [neighbor])
        return float('inf')

    def _initialize_targets(self, state):
        if self._initialized: return
        self._initialized = True
        
        board = state.board
        self._base_pos = (state.base.x, state.base.y)
        
        iron_nodes = [n for n in board.resource_nodes if n.resource == ResourceType.IRON_ORE]
        stone_nodes = [n for n in board.resource_nodes if n.resource == ResourceType.STONE]
        
        # Sort all nodes by absolute distance
        iron_nodes.sort(key=lambda n: self.get_path_length(self._base_pos, (n.x, n.y), state))
        stone_nodes.sort(key=lambda n: self.get_path_length(self._base_pos, (n.x, n.y), state))
        
        initial_stone = state.base.storage.get(ResourceType.STONE, 0)
        self.targets = []
        
        if iron_nodes:
            best_iron = iron_nodes[0]
            # Calculate EXACT cost: 1 per road + 15 for the Mine
            iron_cost = self.get_path_length(self._base_pos, (best_iron.x, best_iron.y), state) + 15
            
            if initial_stone >= iron_cost:
                # TRAP BYPASSED: We are rich! Skip the Stone economy and Blitz the Iron!
                self.targets.extend(iron_nodes)
            else:
                # NORMAL MAP: We are broke. We must Bootstrap.
                if stone_nodes:
                    self.targets.append(stone_nodes[0])
                self.targets.extend(iron_nodes)
        else:
            self.targets.extend(stone_nodes)

    def _bfs_from_network(self, network, target_pos, state):
        for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
            if (target_pos[0]+dx, target_pos[1]+dy) in network:
                return []
                
        q = deque()
        for start in network:
            q.append([start])
            
        visited = set(network)
        width = len(state.board.grid[0])
        height = len(state.board.grid)
        resource_positions = {(n.x, n.y) for n in state.board.resource_nodes}
        
        while q:
            path = q.popleft()
            current = path[-1]
            
            for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                nx, ny = current[0] + dx, current[1] + dy
                neighbor = (nx, ny)
                
                if 0 <= nx < width and 0 <= ny < height:
                    if neighbor == target_pos:
                        return path[1:] 
                    if neighbor not in visited and neighbor not in resource_positions:
                        visited.add(neighbor)
                        q.append(path + [neighbor])
        return []

    def _get_transfer_path(self, start, goal, allowed_tiles):
        q = deque([[start]])
        visited = {start}
        while q:
            path = q.popleft()
            current = path[-1]
            if current == goal: return path
            
            for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                neighbor = (current[0] + dx, current[1] + dy)
                if neighbor == goal:
                    return path + [neighbor]
                if neighbor in allowed_tiles and neighbor not in visited:
                    visited.add(neighbor)
                    q.append(path + [neighbor])
        return []

    def generate_more_turn_actions(self) -> Generator[BaseAction, None, None]:
        if self._claimed: return

        state = self.game_state
        self._initialize_targets(state)

        # 1. MAP ACTIVE COLONY
        network = {self._base_pos}
        for y, row in enumerate(state.board.grid):
            for x, _ in enumerate(row):
                struct = state.get_structure_at(x, y)
                if struct and struct.type in (StructureType.ROAD, StructureType.BASE):
                    network.add((x, y))

        # 2. BUILD PHASE
        for target in self.targets:
            target_pos = (target.x, target.y)
            if state.get_structure_at(*target_pos):
                continue 

            struct_type = StructureType.STONE_QUARRY if target.resource == ResourceType.STONE else StructureType.IRON_MINE
            struct_cost = 10 if target.resource == ResourceType.STONE else 15

            path_to_build = self._bfs_from_network(network, target_pos, state)
            
            route_complete = True
            for r_pos in path_to_build:
                if not state.get_structure_at(*r_pos):
                    if state.base.storage.get(ResourceType.STONE, 0) >= 1:
                        yield BuildAction(x=r_pos[0], y=r_pos[1], structure_type=StructureType.ROAD)
                        network.add(r_pos) 
                    else:
                        route_complete = False
                        break 

            if route_complete:
                if state.base.storage.get(ResourceType.STONE, 0) >= struct_cost:
                    yield BuildAction(x=target_pos[0], y=target_pos[1], structure_type=struct_type)
                else:
                    break # Strict budget check
            else:
                break 

        # 3. EXTRACT & TRANSFER
        allowed_tiles = network.copy()
        for target in self.targets:
            target_pos = (target.x, target.y)
            extractor = state.get_structure_at(*target_pos)
            
            if extractor and extractor.type in (StructureType.STONE_QUARRY, StructureType.IRON_MINE):
                if not extractor.extracted_this_turn:
                    yield ExtractAction(x=target_pos[0], y=target_pos[1])
                    extractor = state.get_structure_at(*target_pos) 

                for res_key in [ResourceType.STONE, ResourceType.IRON_ORE]:
                    amount = extractor.storage.get(res_key, 0)
                    if amount > 0:
                        transfer_path = self._get_transfer_path(target_pos, self._base_pos, allowed_tiles)
                        if transfer_path and len(transfer_path) >= 3:
                            yield TransferAction(path=transfer_path, resource=res_key, amount=amount)

        # 4. CLAIM WIN
        if state.base.storage.at_least(state.goal_resources):
            self._claimed = True
            yield ClaimWinAction(x=self._base_pos[0], y=self._base_pos[1])
    