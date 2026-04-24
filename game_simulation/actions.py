"""
Game actions for the Recruitment Game Server.

Provides strongly typed action classes for game simulation.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING
from dataclasses import dataclass


if TYPE_CHECKING:
    from api_client.models import Action

    from game_simulation.game_state import GameState

from game_simulation.game_types import HasPosition, ResourceType, StructureType

class BaseAction(ABC):
    """Abstract base class for all game actions."""

    @property
    @abstractmethod
    def action_type(self) -> str:
        """The action type identifier."""
        pass

    @abstractmethod
    def to_api_action(self) -> Action:
        """Convert this action to an API action."""
        pass

    @abstractmethod
    def apply(self, game_state: GameState) -> None:
        """Apply this action to the game state."""
        pass
class ProduceAction(BaseAction):
    """PRODUCE action: Run production cycles based on the structure's recipe."""

    def __init__(self, x: int, y: int):
        self.x = x
        self.y = y

    @property
    def action_type(self) -> str:
        return "PRODUCE"

    def to_api_action(self) -> Action:
        from api_client.models import Action

        return Action(action="PRODUCE", args={"x": self.x, "y": self.y})

    def __str__(self) -> str:
        return f"PRODUCE at ({self.x},{self.y})"

    def apply(self, game_state: GameState) -> None:
        """Apply this PRODUCE action to the game state."""
        structure = game_state.get_structure_at(self.x, self.y)
        if structure and hasattr(structure, 'produce'):
            structure.produce()


class BuildAction(BaseAction):
    """BUILD action: Build a structure at specified coordinates."""

    def __init__(self, x: int, y: int, structure_type: StructureType):
        self.x = x
        self.y = y
        self.type = structure_type

    @property
    def action_type(self) -> str:
        return "BUILD"

    def to_api_action(self) -> Action:
        from api_client.models import Action

        return Action(action="BUILD", args={"x": self.x, "y": self.y, "type": self.type.value})

    def __str__(self) -> str:
        return f"BUILD {self.type.value} at ({self.x},{self.y})"

    def apply(self, game_state: GameState) -> None:
        """Apply this BUILD action to the game state (server-aligned)."""
        from game_simulation.structure_mixins import BuildableStructure
        def has_adjacent_owned_structure(game_state, x, y):
            for dx, dy in [(0,1),(0,-1),(1,0),(-1,0)]:
                s = game_state.get_structure_at(x+dx, y+dy)
                if s is not None:
                    return True
            return False
        # 1) Cannot build if tile already occupied
        if game_state.get_structure_at(self.x, self.y) is not None:
            raise ValueError(f"Cannot build at ({self.x},{self.y}): tile already has a structure.")
        # 1.5) Must be adjacent (4-neighborhood) to an existing player structure
        # (Server rule: "Must be adjacent to existing player structure")
        if not has_adjacent_owned_structure(game_state, self.x, self.y):
            raise ValueError("Must be adjacent to existing player structure")

        # Resource node rule:
        # - Roads/smelters cannot be built on resource nodes
        # - Quarries/mines MUST be built on their matching resource node
        node_type = None
        for n in getattr(game_state.board, "resource_nodes", []):
            if n.x == self.x and n.y == self.y:
                # get the node's resource type robustly
                for attr in ("resource_type", "type", "resource", "resourceType"):
                    if hasattr(n, attr):
                        node_type = getattr(n, attr)
                        break
                break

        if node_type is not None:
            if self.type == StructureType.ROAD or self.type == StructureType.SMELTER:
                raise ValueError(f"Cannot build {self.type.value} on resource node at ({self.x},{self.y}).")

            if self.type == StructureType.STONE_QUARRY and node_type != ResourceType.STONE:
                raise ValueError(
                    f"Cannot build STONE_QUARRY at ({self.x},{self.y}): resource node is {node_type}, expected STONE."
                )

            if self.type == StructureType.IRON_MINE and node_type != ResourceType.IRON_ORE:
                raise ValueError(
                    f"Cannot build IRON_MINE at ({self.x},{self.y}): resource node is {node_type}, expected IRON_ORE."
                )
        else:
            # Non-resource tile: cannot place extraction structures
            if self.type == StructureType.STONE_QUARRY:
                raise ValueError(f"Cannot build STONE_QUARRY at ({self.x},{self.y}): not a STONE resource node.")
            if self.type == StructureType.IRON_MINE:
                raise ValueError(f"Cannot build IRON_MINE at ({self.x},{self.y}): not an IRON_ORE resource node.")

        # 3) Create structure instance to read cost
        from .structures import RoadStructure, StoneQuarryStructure, BaseStructure
        from game_simulation.structures import IronMineStructure, SmelterStructure

        if self.type == StructureType.ROAD:
            structure = RoadStructure(x=self.x, y=self.y)
        elif self.type == StructureType.STONE_QUARRY:
            structure = StoneQuarryStructure(x=self.x, y=self.y)
        elif self.type == StructureType.IRON_MINE:
            structure = IronMineStructure(x=self.x, y=self.y)
        elif self.type == StructureType.SMELTER:
            structure = SmelterStructure(x=self.x, y=self.y)
        elif self.type == StructureType.BASE:
            raise ValueError("Cannot build BASE")
        else:
            raise ValueError(f"Unknown structure type: {self.type}")

        # 4) Enforce cost availability (no negatives)
        base = game_state.base
        if not base.storage.at_least(structure.build_cost):
            # structure.build_cost is an Inventory; base.storage is Inventory
            raise ValueError(
                f"Insufficient resources to build {self.type.value} at ({self.x},{self.y}). "
                f"Need {structure.build_cost}, have {base.storage}"
            )

        base.storage.subtract_in_place(structure.build_cost)

        # 5) Add the structure
        game_state.add_structure(structure)


class ClaimWinAction(BaseAction):
    """CLAIM_WIN action: Claim victory at specified coordinates."""

    def __init__(self, x: int, y: int):
        self.x = x
        self.y = y

    @property
    def action_type(self) -> str:
        return "CLAIM_WIN"

    def to_api_action(self) -> Action:
        from api_client.models import Action

        return Action(action="CLAIM_WIN", args={"x": self.x, "y": self.y})

    def __str__(self) -> str:
        return f"CLAIM_WIN at ({self.x},{self.y})"

    def apply(self, game_state: GameState) -> None:
        """Apply this CLAIM_WIN action to the game state."""
        # This action doesn't modify the game state, just marks victory


class ExtractAction(BaseAction):
    """MINE action: Extract resources at the structure's rate.

    Notes from rules:
    - Extracts up to the structure's rate per activation.
    - Output stored in the mining structure; transfer to a BaseOnly structure to spend on BUILD.
    - Each structure can be activated at most once per turn.
    """

    def __init__(self, x: int, y: int):
        self.x = x
        self.y = y

    @property
    def action_type(self) -> str:
        return "MINE"

    def to_api_action(self) -> Action:
        from api_client.models import Action

        return Action(action="MINE", args={"x": self.x, "y": self.y})

    def __str__(self) -> str:
        return f"MINE at ({self.x},{self.y})"

    def apply(self, game_state: GameState) -> None:
        """Apply this MINE action to the game state."""
        from .structures import ExtractionStructure, StorageStructure

        structure = game_state.get_structure_at(self.x, self.y)

        assert isinstance(structure, ExtractionStructure), f"Cannot mine on non-extraction structure: {structure}"
        assert isinstance(structure, StorageStructure), f"Cannot mine on non-storage structure: {structure}"

        structure.storage.add(structure.extracted_resource, structure.rate)
        structure.extracted_this_turn = True


class TransferAction(BaseAction):
    """TRANSFER action: Move resources along a path.

    Path constraints per stage1 rules:
    - path is list of [x, y] coordinates.
    - first and last must be Storage structures; intermediates must be Transport structures.
    - length must be at least 3 (source -> transport(s) -> destination).
    """

    def __init__(self, path: list[HasPosition], resource: ResourceType, amount: int):
        self.path = path
        self.resource = resource
        self.amount = amount

    @property
    def action_type(self) -> str:
        return "TRANSFER"

    def to_api_action(self) -> Action:
        from api_client.models import Action

        return Action(
            action="TRANSFER",
            args={"path": [[x, y] for x, y in self.path], "resource": self.resource.value, "amount": self.amount},
        )

    def __str__(self) -> str:
        start, end = self.path[0], self.path[-1]
        return f"TRANSFER {self.amount} {self.resource.value} ({start[0]},{start[1]})→({end[0]},{end[1]})"

    def apply(self, game_state: GameState) -> None:
        """Apply this TRANSFER action to the game state, enforcing server rules."""
        from game_simulation.structure_mixins import StorageStructure, TransportStructure

        # --- basic validation ---
        assert isinstance(self.path, list) and len(self.path) >= 3, (
            f"Transfer path must have length >= 3 (source->road->dest). Got: {self.path}"
        )
        assert self.path[0] != self.path[-1], f"Invalid transfer path (same endpoints): {self.path}"
        assert isinstance(self.amount, int) and self.amount > 0, f"Transfer amount must be positive. Got: {self.amount}"

        source_pos = self.path[0]
        dest_pos = self.path[-1]

        source_struct = game_state.get_structure_at(*source_pos)
        dest_struct = game_state.get_structure_at(*dest_pos)

        assert isinstance(source_struct, StorageStructure), (
            f"Source must be a StorageStructure at {source_pos}, got: {source_struct}"
        )
        assert isinstance(dest_struct, StorageStructure), (
            f"Destination must be a StorageStructure at {dest_pos}, got: {dest_struct}"
        )

        # --- intermediate validation: must all be TransportStructure (ROAD) ---
        for mid in self.path[1:-1]:
            mid_struct = game_state.get_structure_at(*mid)
            assert isinstance(mid_struct, TransportStructure), (
                f"Transfer path intermediate must be TransportStructure (ROAD). "
                f"At {mid} got: {mid_struct}"
            )

        # --- resource availability (server-style: error if insufficient) ---
        available = source_struct.storage[self.resource]  # Inventory returns 0 if missing
        if available < self.amount:
            raise ValueError(
                f"Insufficient {self.resource.value} at source {source_pos}: need {self.amount}, have {available}"
            )

        # --- move resources ---
        source_struct.storage.remove(self.resource, self.amount)
        dest_struct.storage.add(self.resource, self.amount)


AnyAction = BuildAction | ClaimWinAction | ExtractAction | TransferAction | ProduceAction

# Mapping used for capability checks and possible factory helpers.
ACTION_TYPE_MAP: dict[str, type[BaseAction]] = {
    "BUILD": BuildAction,
    "CLAIM_WIN": ClaimWinAction,
    "MINE": ExtractAction,
    "TRANSFER": TransferAction,
    "PRODUCE": ProduceAction,
}


def supported_action_types() -> set[str]:
    """Return action identifiers implemented by the solver."""
    return set(ACTION_TYPE_MAP.keys())
