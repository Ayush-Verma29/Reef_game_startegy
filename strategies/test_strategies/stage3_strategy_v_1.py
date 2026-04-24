from collections import deque
from typing import Generator
from .base_strategy import BaseStrategy
from game_simulation.actions import (
    BaseAction, BuildAction, ExtractAction, TransferAction, ProduceAction, ClaimWinAction,
)
from game_simulation.game_types import StructureType, ResourceType


class Stage3Strategy(BaseStrategy):
    def __init__(self, game_state):
        super().__init__(game_state)
        self._claimed = False

    def _find_path(self, start, end, state):
        width  = len(state.board.grid[0])
        height = len(state.board.grid)
        def passable(pos):
            x, y = pos
            if not (0 <= x < width and 0 <= y < height): return False
            if pos == start or pos == end: return True
            st = state.get_structure_at(x, y)
            if st is not None:
                return getattr(st, "type", None) == StructureType.ROAD
            try:
                t = str(state.board.grid[y][x])
                return t.endswith(".ROAD") or t.endswith(".PLANNED_ROAD")
            except: return False
        queue = deque([(start, [start])])
        visited = {start}
        while queue:
            curr, path = queue.popleft()
            if curr == end: return path
            x, y = curr
            for dx, dy in [(0,1),(0,-1),(1,0),(-1,0)]:
                nb = (x+dx, y+dy)
                if nb not in visited and passable(nb):
                    visited.add(nb)
                    queue.append((nb, path + [nb]))
        return []

    def generate_more_turn_actions(self) -> Generator[BaseAction, None, None]:
        if self._claimed:
            return

        state    = self.game_state
        base_pos = (state.base.x, state.base.y)

        if state.base.storage.at_least(state.goal_resources):
            self._claimed = True
            yield ClaimWinAction(x=base_pos[0], y=base_pos[1])
            return

        M  = (10, 6)
        S1 = (9, 8)
        S2 = (10, 11)

        # Check what's at key positions
        print(f"\n=== PATH DEBUG T{state.executed_turns+1} ===")
        for pos in [(10,7),(10,8),(10,9),(10,10),(10,11),(9,8),(9,9)]:
            s = state.get_structure_at(pos[0], pos[1])
            try:
                t = str(state.board.grid[pos[1]][pos[0]])
            except:
                t = "OOB"
            print(f"  {pos}: struct={s}, terrain={t}")

        p_m_s1 = self._find_path(M, S1, state)
        p_m_s2 = self._find_path(M, S2, state)
        p_s1_b = self._find_path(S1, base_pos, state)
        p_s2_b = self._find_path(S2, base_pos, state)
        print(f"  mine→S1: {p_m_s1}")
        print(f"  mine→S2: {p_m_s2}")
        print(f"  S1→base: {p_s1_b}")
        print(f"  S2→base: {p_s2_b}")
        print(f"=== END PATH DEBUG ===\n")

        if False:
            yield