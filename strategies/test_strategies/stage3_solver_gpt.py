import heapq
from typing import Generator, Iterable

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
        Dijkstra-ish pathfinder on the grid.

        Notes:
        - Avoid resource nodes unless it's the target (since roads/smelters can't be built there).
        - Avoid non-road structures as intermediates.
        - Prefer existing built roads heavily.
        - Slightly prefer PLANNED_ROAD terrain over plain grass.
        """
        width = len(state.board.grid[0])
        height = len(state.board.grid)

        open_set: list[tuple[float, int, tuple[int, int], list[tuple[int, int]]]] = [(0.0, 0, start, [start])]
        best_cost: dict[tuple[int, int], float] = {}
        counter = 0

        while open_set:
            cost, _, curr, path = heapq.heappop(open_set)
            if curr == target:
                return path
            if curr in best_cost and best_cost[curr] <= cost:
                continue
            best_cost[curr] = cost

            for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                nx, ny = curr[0] + dx, curr[1] + dy
                if not (0 <= nx < width and 0 <= ny < height):
                    continue

                nxt = (nx, ny)

                # block resource nodes unless we're going to the target itself
                if nxt != target and nxt in resource_node_coords:
                    continue

                st = state.get_structure_at(nx, ny)
                if st is not None and nxt != start and nxt != target:
                    if st.type != StructureType.ROAD:
                        continue

                is_built_road = st is not None and st.type == StructureType.ROAD
                is_planned_road = state.board.grid[ny][nx] == TerrainType.PLANNED_ROAD

                if is_built_road or nxt == target:
                    step_cost = 0.001
                elif is_planned_road:
                    step_cost = 0.99
                else:
                    step_cost = 1.0

                counter += 1
                heapq.heappush(open_set, (cost + step_cost, counter, nxt, path + [nxt]))

        return []

    # -----------------------------
    # Main strategy
    # -----------------------------
    def generate_more_turn_actions(self) -> Generator[BaseAction, None, None]:
        if self._claimed:
            return

        state = self.game_state
        base_pos = (state.base.x, state.base.y)

        goal_iron = state.goal_resources.get(ResourceType.IRON, 0)
        if goal_iron and state.base.storage.get(ResourceType.IRON, 0) >= goal_iron:
            self._claimed = True
            yield ClaimWinAction(x=base_pos[0], y=base_pos[1])
            return

        width = len(state.board.grid[0])
        height = len(state.board.grid)

        # ---------- resource nodes (consistent sets) ----------
        def node_resource_type(node):
            for attr in ("resource_type", "type", "resource", "resourceType"):
                if hasattr(node, attr):
                    return getattr(node, attr)
            return None

        all_nodes = list(getattr(state.board, "resource_nodes", []) or [])
        resource_node_coords: set[tuple[int, int]] = {(n.x, n.y) for n in all_nodes}

        resource_nodes_typed: dict[tuple[int, int], ResourceType] = {}
        for n in all_nodes:
            rt = node_resource_type(n)
            if rt is not None:
                resource_nodes_typed[(n.x, n.y)] = rt

        ore_nodes = [pos for pos, rt in resource_nodes_typed.items() if rt == ResourceType.IRON_ORE]
        if not ore_nodes:
            return

        # ---------- planning state (sequential-in-turn) ----------
        # This is the key: actions execute in order, so once we yield a BuildAction,
        # later builds in the same turn can be adjacent to it.
        planned_structures: set[tuple[int, int]] = set(state.structures.keys())

        # planning heuristic only (engine will enforce true costs)
        available_stone = state.base.storage.get(ResourceType.STONE, 0)

        # ---------- helpers ----------
        def in_bounds(p: tuple[int, int]) -> bool:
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

        def can_build_here(p: tuple[int, int]) -> bool:
            if p in planned_structures:
                return False
            if struct_at(p) is not None:
                return False
            return has_adjacent_planned_structure(p)

        def build_roads_on_path(pth: list[tuple[int, int]], max_roads: int | None = None) -> Iterable[BaseAction]:
            """
            Build a contiguous chain of roads along pth (excluding endpoints).

            If we hit an unbuildable tile (resource node / blocked by non-road structure /
            not adjacent to planned structures), we break: can't continue past a gap.
            """
            nonlocal available_stone

            if not pth:
                return
            built = 0

            for p in pth[1:-1]:
                if max_roads is not None and built >= max_roads:
                    break

                # cannot build roads on resource nodes
                if p in resource_node_coords:
                    break

                st = struct_at(p)
                if st is not None:
                    # road already exists -> fine, keep chain connected
                    if st.type == StructureType.ROAD:
                        planned_structures.add(p)
                        continue
                    # some other structure blocks the chain
                    break

                if available_stone < 1:
                    break

                if not can_build_here(p):
                    break

                # plan + yield
                available_stone -= 1
                planned_structures.add(p)
                built += 1
                yield BuildAction(x=p[0], y=p[1], structure_type=StructureType.ROAD)

        def valid_transfer_path(pth: list[tuple[int, int]]) -> bool:
            return bool(pth) and len(pth) >= 3

        # =========================================================
        # Choose mine closest to base
        # =========================================================
        mine_pos = min(ore_nodes, key=lambda p: path_len(base_pos, p))

        # =========================================================
        # Choose smelter position: not on node/base; prefer close to mine
        # =========================================================
        def smelter_tile_ok(p: tuple[int, int]) -> bool:
            if not in_bounds(p) or p == base_pos or p in resource_node_coords:
                return False
            st = struct_at(p)
            return st is None or st.type == StructureType.SMELTER

        def smelter_score(p: tuple[int, int]):
            mp = get_path(mine_pos, p)
            bp = get_path(base_pos, p)
            if not (valid_transfer_path(mp) and valid_transfer_path(bp)):
                return None
            # prioritize mine proximity, then base proximity
            return (len(mp), len(bp), len(mp) + len(bp))

        best_smelter = None
        best_score = None
        for y in range(height):
            for x in range(width):
                p = (x, y)
                if not smelter_tile_ok(p):
                    continue
                sc = smelter_score(p)
                if sc is None:
                    continue
                if best_score is None or sc < best_score:
                    best_score = sc
                    best_smelter = p

        if best_smelter is None:
            return

        # =========================================================
        # Short horizon plan (<= 8 turns)
        # =========================================================
        max_turns = getattr(state, "max_turns", None)
        if max_turns is not None and max_turns <= 8:
            MAX_ROADS_PER_TURN = 50
            ORE_BUFFER_CAP = 2

            emitted_any = False

            # (A) Build roads base -> mine, then mine
            p_b_m = get_path(base_pos, mine_pos)
            for a in build_roads_on_path(p_b_m, max_roads=MAX_ROADS_PER_TURN):
                emitted_any = True
                yield a

            if available_stone >= 15 and can_build_here(mine_pos):
                available_stone -= 15
                planned_structures.add(mine_pos)
                emitted_any = True
                yield BuildAction(x=mine_pos[0], y=mine_pos[1], structure_type=StructureType.IRON_MINE)

            # (B) Build roads to smelter (from base and mine), then smelter
            p_b_s = get_path(base_pos, best_smelter)
            p_m_s = get_path(mine_pos, best_smelter)

            for a in build_roads_on_path(p_b_s, max_roads=MAX_ROADS_PER_TURN):
                emitted_any = True
                yield a
            for a in build_roads_on_path(p_m_s, max_roads=MAX_ROADS_PER_TURN):
                emitted_any = True
                yield a

            if available_stone >= 20 and can_build_here(best_smelter):
                available_stone -= 20
                planned_structures.add(best_smelter)
                emitted_any = True
                yield BuildAction(x=best_smelter[0], y=best_smelter[1], structure_type=StructureType.SMELTER)

            # (C) Operate extract/transfer/produce/transfer
            if is_type(mine_pos, StructureType.IRON_MINE):
                m = struct_at(mine_pos)
                if m is not None and not m.extracted_this_turn:
                    emitted_any = True
                    yield ExtractAction(x=mine_pos[0], y=mine_pos[1])

            if is_type(mine_pos, StructureType.IRON_MINE) and is_type(best_smelter, StructureType.SMELTER):
                # move ore -> smelter, keeping small buffer
                avail_ore = inv_amount(mine_pos, ResourceType.IRON_ORE)
                ore_in_s = inv_amount(best_smelter, ResourceType.IRON_ORE)
                need = max(0, ORE_BUFFER_CAP - ore_in_s)
                send = min(2, avail_ore, need)

                if send > 0:
                    p = get_path(mine_pos, best_smelter)
                    if valid_transfer_path(p):
                        emitted_any = True
                        yield TransferAction(path=p, resource=ResourceType.IRON_ORE, amount=send)

                s = struct_at(best_smelter)
                if s is not None and (not s.produced_this_turn) and s.storage[ResourceType.IRON_ORE] >= 1:
                    emitted_any = True
                    yield ProduceAction(x=best_smelter[0], y=best_smelter[1])

                iron_amt = inv_amount(best_smelter, ResourceType.IRON)
                if iron_amt > 0:
                    p = get_path(best_smelter, base_pos)
                    if valid_transfer_path(p):
                        emitted_any = True
                        yield TransferAction(path=p, resource=ResourceType.IRON, amount=iron_amt)

            # (D) Claim if satisfied
            if goal_iron and state.base.storage.get(ResourceType.IRON, 0) >= goal_iron:
                self._claimed = True
                emitted_any = True
                yield ClaimWinAction(x=base_pos[0], y=base_pos[1])

            # (E) Guarantee at least one action if nothing else happened
            # to avoid "No actions generated" strategy failure.
            if not emitted_any:
                # try to expand one road adjacent to base
                for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                    p = (base_pos[0] + dx, base_pos[1] + dy)
                    if in_bounds(p) and p not in resource_node_coords and available_stone >= 1 and can_build_here(p):
                        yield BuildAction(x=p[0], y=p[1], structure_type=StructureType.ROAD)
                        return

            return

        # If not short horizon: keep old logic or implement later
        return