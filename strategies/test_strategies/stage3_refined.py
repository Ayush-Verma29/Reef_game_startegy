"""
Refined Stage 3 Strategy with turn optimization.

Key improvements:
1. Efficient road building using planned roads
2. Turn-aware planning to meet deadlines
3. Prioritized build order based on distance
4. Batched transfers for throughput
"""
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


class Stage3RefinedStrategy(BaseStrategy):
    """Optimized strategy for Stage 3 with turn management."""

    ACTION_LOOP_LIMIT = 200  # Allow more actions per turn

    def __init__(self, game_state):
        super().__init__(game_state)
        self._claimed = False

    def _get_path(
        self,
        start: tuple[int, int],
        target: tuple[int, int],
        state,
        resource_node_coords: set[tuple[int, int]],
    ) -> list[tuple[int, int]]:
        """A* pathfinder that avoids resource nodes and prefers existing/planned roads."""
        width = len(state.board.grid[0])
        height = len(state.board.grid)

        open_set: list[tuple[float, int, tuple[int, int], list[tuple[int, int]]]] = [
            (0.0, 0, start, [start])
        ]
        visited: dict[tuple[int, int], float] = {}
        counter = 0

        def heuristic(a: tuple[int, int], b: tuple[int, int]) -> float:
            return abs(a[0] - b[0]) + abs(a[1] - b[1])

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

                # Skip resource nodes unless target
                if neighbor != target and neighbor in resource_node_coords:
                    continue

                # Check structures
                struct = state.get_structure_at(nx, ny)
                if struct and neighbor != target and neighbor != start:
                    if struct.type != StructureType.ROAD:
                        continue

                # Cost calculation
                is_road = struct is not None and struct.type == StructureType.ROAD
                is_planned = False
                try:
                    tile = state.board.grid[ny][nx]
                    is_planned = tile == TerrainType.PLANNED_ROAD
                except Exception:
                    pass

                if is_road or neighbor == target:
                    step_cost = 0.001
                elif is_planned:
                    step_cost = 0.01  # Much cheaper for planned roads
                else:
                    step_cost = 1.0

                new_cost = cost + step_cost
                counter += 1
                heapq.heappush(open_set, (new_cost, counter, neighbor, path + [neighbor]))

        return []

    def generate_more_turn_actions(self) -> Generator[BaseAction, None, None]:
        if self._claimed:
            return

        state = self.game_state
        base_pos = (state.base.x, state.base.y)
        max_turns = getattr(state, "max_turns", 50)
        turns_used = len(self.plan)
        turns_left = max_turns - turns_used

        # Win condition check
        if state.base.storage.at_least(state.goal_resources):
            self._claimed = True
            yield ClaimWinAction(x=base_pos[0], y=base_pos[1])
            return

        width = len(state.board.grid[0])
        height = len(state.board.grid)

        # Parse resource nodes
        def node_resource_type(node):
            for attr in ("resource_type", "type", "resource", "resourceType"):
                if hasattr(node, attr):
                    return getattr(node, attr)
            return None

        resource_node_coords: set[tuple[int, int]] = {
            (n.x, n.y) for n in getattr(state.board, "resource_nodes", [])
        }

        resource_nodes_typed: dict[tuple[int, int], ResourceType] = {}
        for n in getattr(state.board, "resource_nodes", []):
            rt = node_resource_type(n)
            if rt is not None:
                resource_nodes_typed[(n.x, n.y)] = rt

        stone_nodes = [
            pos for pos, r in resource_nodes_typed.items() if r == ResourceType.STONE
        ]
        ore_nodes = [
            pos for pos, r in resource_nodes_typed.items() if r == ResourceType.IRON_ORE
        ]

        if not ore_nodes:
            return

        # Planning state tracking
        planned_structures: set[tuple[int, int]] = set(state.structures.keys())
        available_stone = state.base.storage.get(ResourceType.STONE, 0)

        # Helpers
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
            if p in planned_structures:
                return False
            if struct_at(p) is not None:
                return False
            return has_adjacent_planned_structure(p)

        def is_existing_road(p: tuple[int, int]) -> bool:
            st = struct_at(p)
            if st is not None and st.type == StructureType.ROAD:
                return True
            try:
                tile = state.board.grid[p[1]][p[0]]
                return tile == TerrainType.PLANNED_ROAD
            except Exception:
                return False

        def build_roads_on_path(pth: list[tuple[int, int]], max_roads: int | None = None):
            """Build roads along path, using planned roads when available."""
            nonlocal available_stone

            if not pth:
                return

            built = 0
            for p in pth[1:-1]:
                if max_roads is not None and built >= max_roads:
                    break

                if p in resource_node_coords:
                    break

                # Skip if already a road or planned road
                if is_existing_road(p):
                    planned_structures.add(p)
                    continue

                st = struct_at(p)
                if st is not None:
                    if st.type == StructureType.ROAD:
                        planned_structures.add(p)
                        continue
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

        def valid_transfer_path(pth: list[tuple[int, int]]) -> bool:
            if not pth or len(pth) < 3:
                return False
            for p in pth[1:-1]:
                if p in planned_structures:
                    continue
                st = struct_at(p)
                if st is None or st.type != StructureType.ROAD:
                    return False
            return True

        # Sort resources by distance
        s_positions = sorted(stone_nodes, key=lambda p: path_len(base_pos, p))[:2]
        m_positions = sorted(ore_nodes, key=lambda p: path_len(base_pos, p))[:2]

        # Find smelter positions - prefer near base and mine
        def smelter_tile_ok(p: tuple[int, int]) -> bool:
            if p == base_pos or p in resource_node_coords:
                return False
            st = struct_at(p)
            return st is None or st.type == StructureType.SMELTER

        smelter_candidates = []
        primary_mine = m_positions[0] if m_positions else None

        if primary_mine:
            for y in range(height):
                for x in range(width):
                    p = (x, y)
                    if not smelter_tile_ok(p):
                        continue
                    mp = get_path(primary_mine, p)
                    bp = get_path(base_pos, p)
                    if mp and len(mp) >= 3 and bp and len(bp) >= 3:
                        smelter_candidates.append((len(mp) + len(bp), p))

        smelter_candidates.sort(key=lambda x: x[0])
        best_smelters = [p for _, p in smelter_candidates[:2]]

        # If no good smelter position found, try adjacent to base
        if not best_smelters:
            for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                p = (base_pos[0] + dx, base_pos[1] + dy)
                if smelter_tile_ok(p):
                    best_smelters.append(p)
                    if len(best_smelters) >= 2:
                        break

        # Track what's built
        quarries_built = [s for s in s_positions if is_type(s, StructureType.STONE_QUARRY)]
        mines_built = [m for m in m_positions if is_type(m, StructureType.IRON_MINE)]
        smelters_built = [s for s in best_smelters if is_type(s, StructureType.SMELTER)]

        # Phase 1: Build stone quarries and extract stone
        for s_pos in s_positions[:2]:  # Build up to 2 quarries
            s_path = get_path(base_pos, s_pos)
            if not s_path:
                continue

            # Build roads
            for a in build_roads_on_path(s_path):
                yield a

            # Build quarry if we have stone
            if not is_type(s_pos, StructureType.STONE_QUARRY):
                if available_stone >= 10 and can_build_at(s_pos):
                    available_stone -= 10
                    planned_structures.add(s_pos)
                    yield BuildAction(x=s_pos[0], y=s_pos[1], structure_type=StructureType.STONE_QUARRY)

            # Extract and transfer if quarry is operational
            if is_type(s_pos, StructureType.STONE_QUARRY):
                s_local = struct_at(s_pos)
                if s_local and not getattr(s_local, "extracted_this_turn", False):
                    yield ExtractAction(x=s_pos[0], y=s_pos[1])

                s_amt = inv_amount(s_pos, ResourceType.STONE)
                if s_amt > 0:
                    q_path = get_path(s_pos, base_pos)
                    if q_path and len(q_path) >= 3:
                        yield TransferAction(path=q_path, resource=ResourceType.STONE, amount=s_amt)
                        available_stone += s_amt

        # Phase 2: Build iron mine(s)
        for m_pos in m_positions[:2]:
            m_path = get_path(base_pos, m_pos)
            if not m_path:
                continue

            for a in build_roads_on_path(m_path):
                yield a

            if not is_type(m_pos, StructureType.IRON_MINE):
                if available_stone >= 15 and can_build_at(m_pos):
                    available_stone -= 15
                    planned_structures.add(m_pos)
                    yield BuildAction(x=m_pos[0], y=m_pos[1], structure_type=StructureType.IRON_MINE)

        # Phase 3: Build smelters and connect to mines
        for smelter_pos in best_smelters[:1]:  # Build at least one smelter first
            b2s = get_path(base_pos, smelter_pos)
            if b2s:
                for a in build_roads_on_path(b2s):
                    yield a

            # Connect mine to smelter
            for m_pos in mines_built or [m for m in m_positions if is_type(m, StructureType.IRON_MINE)][:1]:
                m2s = get_path(m_pos, smelter_pos)
                if m2s:
                    for a in build_roads_on_path(m2s):
                        yield a

            if not is_type(smelter_pos, StructureType.SMELTER):
                if available_stone >= 20 and can_build_at(smelter_pos):
                    available_stone -= 20
                    planned_structures.add(smelter_pos)
                    yield BuildAction(x=smelter_pos[0], y=smelter_pos[1], structure_type=StructureType.SMELTER)

        # Phase 4: Operate extraction and production
        # Extract ore from operational mines
        for m_pos in m_positions:
            if is_type(m_pos, StructureType.IRON_MINE):
                m_local = struct_at(m_pos)
                if m_local and not getattr(m_local, "extracted_this_turn", False):
                    yield ExtractAction(x=m_pos[0], y=m_pos[1])

        # Transfer ore to smelters
        for m_pos in m_positions:
            if not is_type(m_pos, StructureType.IRON_MINE):
                continue

            avail_ore = inv_amount(m_pos, ResourceType.IRON_ORE)
            if avail_ore <= 0:
                continue

            for smelter_pos in best_smelters:
                if not is_type(smelter_pos, StructureType.SMELTER):
                    continue

                ore_in_s = inv_amount(smelter_pos, ResourceType.IRON_ORE)
                need = max(0, 10 - ore_in_s)  # Buffer up to 10 ore
                send = min(avail_ore, need, 5)

                if send <= 0:
                    continue

                m2s = get_path(m_pos, smelter_pos)
                if m2s and len(m2s) >= 3:
                    yield TransferAction(path=m2s, resource=ResourceType.IRON_ORE, amount=send)
                    avail_ore -= send

        # Produce iron in smelters
        for smelter_pos in best_smelters:
            if not is_type(smelter_pos, StructureType.SMELTER):
                continue

            s_local = struct_at(smelter_pos)
            if (
                s_local
                and not getattr(s_local, "produced_this_turn", False)
                and s_local.storage.get(ResourceType.IRON_ORE, 0) >= 1
            ):
                yield ProduceAction(x=smelter_pos[0], y=smelter_pos[1])

        # Transfer iron to base
        for smelter_pos in best_smelters:
            if not is_type(smelter_pos, StructureType.SMELTER):
                continue

            iron_amt = inv_amount(smelter_pos, ResourceType.IRON)
            if iron_amt > 0:
                s2b = get_path(smelter_pos, base_pos)
                if s2b and len(s2b) >= 3:
                    yield TransferAction(path=s2b, resource=ResourceType.IRON, amount=iron_amt)

        # Final win check
        if state.base.storage.at_least(state.goal_resources):
            self._claimed = True
            yield ClaimWinAction(x=base_pos[0], y=base_pos[1])