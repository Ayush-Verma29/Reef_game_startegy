import heapq
from typing import Generator

from .base_strategy import BaseStrategy
from game_simulation.actions import (
    BaseAction,
    BuildAction,
    ExtractAction,
    TransferAction,
    ProduceAction,
    ClaimWinAction,
)
from game_simulation.game_types import StructureType, ResourceType, TerrainType

class Stage3Strategy(BaseStrategy):
    def __init__(self, game_state):
        super().__init__(game_state)
        self._claimed = False

    # -----------------------------
    # Pathfinding
    # -----------------------------
    def _get_path(
        self,
        start: tuple[int, int],
        target: tuple[int, int],
        state,
        resource_node_coords: set[tuple[int, int]],
    ) -> list[tuple[int, int]]:
        width = len(state.board.grid[0])
        height = len(state.board.grid)

        open_set: list[tuple[float, int, tuple[int, int], list[tuple[int, int]]]] = [(0.0, 0, start, [start])]
        visited: dict[tuple[int, int], float] = {}
        counter = 0

        while open_set:
            cost, _, curr, path = heapq.heappop(open_set)
            if curr == target:
                return path

            if curr in visited and visited[curr] <= cost:
                continue
            visited[curr] = cost

            for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                nx, ny = curr[0] + dx, curr[1] + dy
                if not (0 <= nx < width and 0 <= ny < height):
                    continue

                neighbor = (nx, ny)

                if neighbor != target and neighbor in resource_node_coords:
                    continue

                struct = state.get_structure_at(nx, ny)
                if struct and neighbor != target and neighbor != start:
                    if struct.type != StructureType.ROAD:
                        continue

                # CRITICAL FIX: Check if terrain itself is a pre-built road
                is_road_struct = struct is not None and struct.type == StructureType.ROAD
                is_terrain_road = False
                is_planned = False
                
                try:
                    terrain_val = state.board.grid[ny][nx]
                    if hasattr(terrain_val, "name") and terrain_val.name == "ROAD": 
                        is_terrain_road = True
                    elif hasattr(TerrainType, "ROAD") and terrain_val == TerrainType.ROAD: 
                        is_terrain_road = True
                    elif str(terrain_val).endswith(".ROAD"): 
                        is_terrain_road = True
                        
                    is_planned = terrain_val == getattr(TerrainType, "PLANNED_ROAD", None)
                except Exception:
                    pass

                if is_road_struct or is_terrain_road or neighbor == target:
                    step_cost = 0.001
                elif is_planned:
                    step_cost = 0.99
                else:
                    step_cost = 1.0

                counter += 1
                heapq.heappush(open_set, (cost + step_cost, counter, neighbor, path + [neighbor]))

        return []

    def generate_more_turn_actions(self) -> Generator[BaseAction, None, None]:
        if self._claimed:
            return

        state = self.game_state
        base_pos = (state.base.x, state.base.y)

        goal_iron = state.goal_resources.get(ResourceType.IRON, 0)
        if state.base.storage.at_least(state.goal_resources):
            self._claimed = True
            yield ClaimWinAction(x=base_pos[0], y=base_pos[1])
            return

        width = len(state.board.grid[0])
        height = len(state.board.grid)

        def node_resource_type(node):
            for attr in ("resource_type", "type", "resource", "resourceType"):
                if hasattr(node, attr):
                    return getattr(node, attr)
            return None

        resource_node_coords: set[tuple[int, int]] = {(n.x, n.y) for n in getattr(state.board, "resource_nodes", [])}

        resource_nodes_typed: dict[tuple[int, int], ResourceType] = {}
        for n in getattr(state.board, "resource_nodes", []):
            rt = node_resource_type(n)
            if rt is not None:
                resource_nodes_typed[(n.x, n.y)] = rt

        ore_nodes = [pos for pos, r in resource_nodes_typed.items() if r == ResourceType.IRON_ORE]
        if not ore_nodes:
            return

        planned_structures: set[tuple[int, int]] = set(state.structures.keys())
        available_stone = state.base.storage.get(ResourceType.STONE, 0)

        def is_in_bounds(p: tuple[int, int]) -> bool:
            return 0 <= p[0] < width and 0 <= p[1] < height

        def struct_at(p: tuple[int, int]):
            return state.get_structure_at(p[0], p[1])

        def is_type(p: tuple[int, int], t: StructureType) -> bool:
            st = struct_at(p)
            return st is not None and getattr(st, "type", None) == t
            
        def is_existing_road(p: tuple[int, int]) -> bool:
            st = struct_at(p)
            if st is not None and getattr(st, "type", None) == StructureType.ROAD:
                return True
            try:
                terrain = state.board.grid[p[1]][p[0]]
                if hasattr(terrain, "name") and terrain.name == "ROAD": return True
                if hasattr(TerrainType, "ROAD") and terrain == TerrainType.ROAD: return True
                if str(terrain).endswith(".ROAD"): return True
            except Exception:
                pass
            return False

        def inv_amount(p: tuple[int, int], res: ResourceType) -> int:
            st = struct_at(p)
            storage = getattr(st, "storage", None) if st else None
            return storage[res] if storage is not None else 0

        def get_path(a: tuple[int, int], b: tuple[int, int]) -> list[tuple[int, int]]:
            return self._get_path(a, b, state, resource_node_coords)

        def path_len(a: tuple[int, int], b: tuple[int, int]) -> int:
            p = get_path(a, b)
            return len(p) if p else 10**9

        def has_adjacent_planned_structure(p: tuple[int, int]) -> bool:
            x, y = p
            for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                if (x + dx, y + dy) in planned_structures:
                    return True
            return False

        def can_build_at(p: tuple[int, int]) -> bool:
            if p in planned_structures:
                return False
            if struct_at(p) is not None:
                return False
            return has_adjacent_planned_structure(p)

        def build_roads_on_path(pth: list[tuple[int, int]], max_roads: int | None = None):
            nonlocal available_stone

            if not pth:
                return

            built = 0
            for p in pth[1:-1]:
                if max_roads is not None and built >= max_roads:
                    break

                if p in resource_node_coords:
                    break

                # Bypass build logic if tile is already a road
                if is_existing_road(p):
                    planned_structures.add(p) 
                    continue

                st = struct_at(p)
                if st is not None:
                    break

                if p in planned_structures:
                    continue

                if available_stone < 1:
                    break

                if not has_adjacent_planned_structure(p):
                    break

                available_stone -= 1
                planned_structures.add(p)
                built += 1
                yield BuildAction(x=p[0], y=p[1], structure_type=StructureType.ROAD)

        stone_nodes = [pos for pos, r in resource_nodes_typed.items() if r == ResourceType.STONE]
        s_positions = sorted(stone_nodes, key=lambda p: path_len(base_pos, p))[:2]

        ore_positions = sorted(ore_nodes, key=lambda p: path_len(base_pos, p))[:1]
        m_pos = ore_positions[0] if ore_positions else None
        if not m_pos: return

        def valid_transfer_len_only(pth: list[tuple[int, int]]) -> bool:
            return bool(pth) and len(pth) >= 3

        def smelter_tile_ok(p: tuple[int, int]) -> bool:
            if not is_in_bounds(p) or p == base_pos or p in resource_node_coords:
                return False
            st = struct_at(p)
            return st is None or st.type == StructureType.SMELTER

        def score_smelter(p: tuple[int, int]):
            if not m_pos: return None
            mp = get_path(m_pos, p)
            bp = get_path(base_pos, p)
            if not (valid_transfer_len_only(mp) and valid_transfer_len_only(bp)):
                return None
            return (len(mp), len(bp), len(mp) + len(bp))

        smelter_candidates = []
        for y in range(height):
            for x in range(width):
                p = (x, y)
                if not smelter_tile_ok(p):
                    continue
                sc = score_smelter(p)
                if sc is None:
                    continue
                smelter_candidates.append((sc, p))

        smelter_candidates.sort(key=lambda x: x[0])
        best_smelters = [p for sc, p in smelter_candidates[:2]]

        max_turns = getattr(state, "max_turns", None)
        if max_turns is not None:
            MAX_ROADS_PER_TURN = 50
            ORE_BUFFER_CAP = 10 

            def trace_yield(action):
                return action

            # --- PHASE 1: Priority Build Queue ---
            build_targets = []
            for s_pos in s_positions[:2]:
                build_targets.append((s_pos, StructureType.STONE_QUARRY, 10))
            if m_pos:
                build_targets.append((m_pos, StructureType.IRON_MINE, 15))
            for best_smelter in best_smelters:
                build_targets.append((best_smelter, StructureType.SMELTER, 20))

            for pos, stype, cost in build_targets:
                is_built = pos in planned_structures or is_type(pos, stype)
                
                b_path = get_path(base_pos, pos)
                for a in build_roads_on_path(b_path, max_roads=MAX_ROADS_PER_TURN):
                    yield trace_yield(a)

                if stype == StructureType.SMELTER and m_pos:
                    m2s = get_path(m_pos, pos)
                    for a in build_roads_on_path(m2s, max_roads=MAX_ROADS_PER_TURN):
                        yield trace_yield(a)

                if not is_built:
                    if available_stone >= cost and can_build_at(pos):
                        available_stone -= cost
                        planned_structures.add(pos)
                        yield trace_yield(BuildAction(x=pos[0], y=pos[1], structure_type=stype))
                        continue 
                    else:
                        break 

            # --- PHASE 2: Unblocked Operations ---
            for s_pos in s_positions:
                if is_type(s_pos, StructureType.STONE_QUARRY):
                    s_local = struct_at(s_pos)
                    if s_local is not None and not getattr(s_local, 'extracted_this_turn', False):
                        yield trace_yield(ExtractAction(x=s_pos[0], y=s_pos[1]))
                    
                    s_amt = inv_amount(s_pos, ResourceType.STONE)
                    if s_amt > 0:
                        quarry_to_base = get_path(s_pos, base_pos)
                        if valid_transfer_len_only(quarry_to_base):
                            yield trace_yield(TransferAction(path=quarry_to_base, resource=ResourceType.STONE, amount=s_amt))

            if is_type(m_pos, StructureType.IRON_MINE):
                m_local = struct_at(m_pos)
                if m_local is not None and not getattr(m_local, 'extracted_this_turn', False):
                    yield trace_yield(ExtractAction(x=m_pos[0], y=m_pos[1]))

                avail_ore = inv_amount(m_pos, ResourceType.IRON_ORE)
                for best_smelter in best_smelters:
                    if is_type(best_smelter, StructureType.SMELTER) and avail_ore > 0:
                        ore_in_s = inv_amount(best_smelter, ResourceType.IRON_ORE)
                        need = max(0, ORE_BUFFER_CAP - ore_in_s)
                        
                        # Increased batched transfer limit for throughput
                        send = min(10, avail_ore, need) 

                        if send > 0:
                            mine_to_smelter = get_path(m_pos, best_smelter)
                            if valid_transfer_len_only(mine_to_smelter):
                                yield trace_yield(TransferAction(path=mine_to_smelter, resource=ResourceType.IRON_ORE, amount=send))
                                avail_ore -= send

            for best_smelter in best_smelters:
                if is_type(best_smelter, StructureType.SMELTER):
                    s_local = struct_at(best_smelter)
                    if (
                        s_local is not None
                        and not getattr(s_local, 'produced_this_turn', False)
                        and s_local.storage.get(ResourceType.IRON_ORE, 0) >= 1
                    ):
                        yield trace_yield(ProduceAction(x=best_smelter[0], y=best_smelter[1]))

                    iron_amt = inv_amount(best_smelter, ResourceType.IRON)
                    if iron_amt > 0:
                        smelter_to_base = get_path(best_smelter, base_pos)
                        if valid_transfer_len_only(smelter_to_base):
                            yield trace_yield(TransferAction(path=smelter_to_base, resource=ResourceType.IRON, amount=iron_amt))

            if state.base.storage.at_least(state.goal_resources):
                self._claimed = True
                yield trace_yield(ClaimWinAction(x=base_pos[0], y=base_pos[1]))

            return