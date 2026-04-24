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
        """
        Grid pathfinder that:
        - Avoids resource nodes unless it's the target.
        - Treats existing ROAD structures as very cheap.
        - Treats PLANNED_ROAD terrain as slightly cheaper than normal.
        - Avoids non-road structures as intermediates.
        """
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

                # cannot route through resource nodes (unless it's the endpoint)
                if neighbor != target and neighbor in resource_node_coords:
                    continue

                struct = state.get_structure_at(nx, ny)
                if struct and neighbor != target and neighbor != start:
                    if struct.type != StructureType.ROAD:
                        continue

                is_road = struct is not None and struct.type == StructureType.ROAD
                is_planned = state.board.grid[ny][nx] == TerrainType.PLANNED_ROAD

                if is_road or neighbor == target:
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

        # --- claim win if already satisfied ---
        goal_iron = state.goal_resources.get(ResourceType.IRON, 0)
        if state.base.storage.at_least(state.goal_resources):
            self._claimed = True
            yield ClaimWinAction(x=base_pos[0], y=base_pos[1])
            return

        width = len(state.board.grid[0])
        height = len(state.board.grid)

        # ---------------------------------------------------------
        # Resource nodes: consistent coords set + typed map
        # ---------------------------------------------------------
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

        # ---------------------------------------------------------
        # Planning state (IMPORTANT):
        # model sequential application inside this planned action list
        # ---------------------------------------------------------
        planned_structures: set[tuple[int, int]] = set(state.structures.keys())

        available_stone = state.base.storage.get(ResourceType.STONE, 0)

        # ---------------- helpers ----------------
        def is_in_bounds(p: tuple[int, int]) -> bool:
            return 0 <= p[0] < width and 0 <= p[1] < height

        def struct_at(p: tuple[int, int]):
            return state.get_structure_at(p[0], p[1])

        def is_type(p: tuple[int, int], t: StructureType) -> bool:
            st = struct_at(p)
            return st is not None and getattr(st, "type", None) == t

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
            # must be empty in real state AND not already planned
            if p in planned_structures:
                return False
            if struct_at(p) is not None:
                return False
            # engine adjacency rule (but against planned set for sequential builds)
            return has_adjacent_planned_structure(p)

        def build_roads_on_path(pth: list[tuple[int, int]], max_roads: int | None = None):
            """
            Build contiguous roads along the path, respecting:
            - cannot build on resource nodes
            - each build must be adjacent to planned_structures (sequential legality)
            """
            nonlocal available_stone

            if not pth:
                return

            built = 0
            for p in pth[1:-1]:
                if max_roads is not None and built >= max_roads:
                    break

                # never build roads on resource nodes (engine rule)
                if p in resource_node_coords:
                    break

                # if there's an existing structure:
                # - if it's a road, chain can continue
                # - otherwise path is blocked
                st = struct_at(p)
                if st is not None:
                    if st.type == StructureType.ROAD:
                        planned_structures.add(p)  # treat as connected
                        continue
                    break

                if p in planned_structures:
                    continue

                if available_stone < 1:
                    break

                if not has_adjacent_planned_structure(p):
                    break

                # plan road
                available_stone -= 1
                planned_structures.add(p)
                built += 1
                yield BuildAction(x=p[0], y=p[1], structure_type=StructureType.ROAD)

        # =========================================================
        # Choose stone mines closest to base
        # =========================================================
        stone_nodes = [pos for pos, r in resource_nodes_typed.items() if r == ResourceType.STONE]
        s_positions = sorted(stone_nodes, key=lambda p: path_len(base_pos, p))[:2]

        # =========================================================
        # Choose mines closest to base
        # =========================================================
        ore_positions = sorted(ore_nodes, key=lambda p: path_len(base_pos, p))[:1]
        m_pos = ore_positions[0] if ore_positions else None

        if not m_pos:
            return

        # =========================================================
        # Choose smelter location near base or mine
        # =========================================================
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

        if not best_smelters:
            return

        # =========================================================
        # Short-horizon behavior
        # =========================================================
        max_turns = getattr(state, "max_turns", None)
        if max_turns is not None:
            MAX_ROADS_PER_TURN = 50
            ORE_BUFFER_CAP = 5

            any_action = False
            
            def trace_yield(action):
                return action
            
            # --- 1) Connect and build Smelters First (if possible and optimal) ---
            smelters_built = 0
            for best_smelter in best_smelters:
                b2s = get_path(base_pos, best_smelter)
                for a in build_roads_on_path(b2s, max_roads=MAX_ROADS_PER_TURN):
                    any_action = True
                    yield trace_yield(a)

                if available_stone >= 20 and can_build_at(best_smelter):
                    available_stone -= 20
                    planned_structures.add(best_smelter)
                    any_action = True
                    yield trace_yield(BuildAction(x=best_smelter[0], y=best_smelter[1], structure_type=StructureType.SMELTER))
                    
                if best_smelter in planned_structures or is_type(best_smelter, StructureType.SMELTER):
                    smelters_built += 1

            # --- 2) Connect and build Stone Quarries ---
            quarries_built = 0
            for s_pos in s_positions:
                s_path = get_path(base_pos, s_pos)
                for a in build_roads_on_path(s_path, max_roads=MAX_ROADS_PER_TURN):
                    any_action = True
                    yield trace_yield(a)

                if available_stone >= 10 and can_build_at(s_pos):
                    available_stone -= 10
                    planned_structures.add(s_pos)
                    any_action = True
                    yield trace_yield(BuildAction(x=s_pos[0], y=s_pos[1], structure_type=StructureType.STONE_QUARRY))

                if s_pos in planned_structures or is_type(s_pos, StructureType.STONE_QUARRY):
                    quarries_built += 1
                
                if is_type(s_pos, StructureType.STONE_QUARRY):
                    s_local = struct_at(s_pos)
                    if s_local is not None and not getattr(s_local, 'extracted_this_turn', False):
                        any_action = True
                        yield trace_yield(ExtractAction(x=s_pos[0], y=s_pos[1]))
                    
                    s_amt = inv_amount(s_pos, ResourceType.STONE)
                    if s_amt > 0:
                        quarry_to_base = get_path(s_pos, base_pos)
                        if valid_transfer_len_only(quarry_to_base):
                            any_action = True
                            yield trace_yield(TransferAction(path=quarry_to_base, resource=ResourceType.STONE, amount=s_amt))

            # --- 3) Connect and build Iron Mine ---
            iron_mine_built = is_type(m_pos, StructureType.IRON_MINE)
            if not iron_mine_built and (quarries_built > 0 or available_stone > 15):
                m_path = get_path(base_pos, m_pos)
                for a in build_roads_on_path(m_path, max_roads=MAX_ROADS_PER_TURN):
                    any_action = True
                    yield trace_yield(a)

                if available_stone >= 15 and can_build_at(m_pos):
                    available_stone -= 15
                    planned_structures.add(m_pos)
                    any_action = True
                    yield trace_yield(BuildAction(x=m_pos[0], y=m_pos[1], structure_type=StructureType.IRON_MINE))
                    iron_mine_built = True
                    
            # --- 4) Connect Iron Mine to Smelters ---
            if iron_mine_built and smelters_built > 0:
                for best_smelter in best_smelters:
                    if best_smelter in planned_structures or is_type(best_smelter, StructureType.SMELTER):
                        m2s = get_path(m_pos, best_smelter)
                        for a in build_roads_on_path(m2s, max_roads=MAX_ROADS_PER_TURN):
                            any_action = True
                            yield trace_yield(a)

            # --- 5) Operate IRON_MINE and SMELTERS ---
            if is_type(m_pos, StructureType.IRON_MINE):
                m_local = struct_at(m_pos)
                if m_local is not None and not getattr(m_local, 'extracted_this_turn', False):
                    any_action = True
                    yield trace_yield(ExtractAction(x=m_pos[0], y=m_pos[1]))

            if is_type(m_pos, StructureType.IRON_MINE):
                avail_ore = inv_amount(m_pos, ResourceType.IRON_ORE)
                for best_smelter in best_smelters:
                    if is_type(best_smelter, StructureType.SMELTER):
                        ore_in_s = inv_amount(best_smelter, ResourceType.IRON_ORE)
                        need = max(0, ORE_BUFFER_CAP - ore_in_s)
                        send = min(2, avail_ore, need)

                        if send > 0:
                            mine_to_smelter = get_path(m_pos, best_smelter)
                            if valid_transfer_len_only(mine_to_smelter):
                                any_action = True
                                yield trace_yield(TransferAction(path=mine_to_smelter, resource=ResourceType.IRON_ORE, amount=send))
                                avail_ore -= send

            for best_smelter in best_smelters:
                if is_type(best_smelter, StructureType.SMELTER):
                    s_local = struct_at(best_smelter)
                    if (
                        s_local is not None
                        and getattr(s_local, 'type', None) == StructureType.SMELTER
                        and not getattr(s_local, 'produced_this_turn', False)
                        and s_local.storage.get(ResourceType.IRON_ORE, 0) >= 1
                    ):
                        any_action = True
                        yield trace_yield(ProduceAction(x=best_smelter[0], y=best_smelter[1]))

                    iron_amt = inv_amount(best_smelter, ResourceType.IRON)
                    if iron_amt > 0:
                        smelter_to_base = get_path(best_smelter, base_pos)
                        if valid_transfer_len_only(smelter_to_base):
                            any_action = True
                            yield trace_yield(TransferAction(path=smelter_to_base, resource=ResourceType.IRON, amount=iron_amt))

            
            if state.base.storage.at_least(state.goal_resources):
                self._claimed = True
                any_action = True
                yield trace_yield(ClaimWinAction(x=base_pos[0], y=base_pos[1]))

            return

        # Long horizon not implemented in this snippet
        return