I have investigated the issue with the Stage 2 solver and fixed the bottleneck. The solver is now able to successfully complete the tasks within the 16
  turn limit.

  Root Causes of the Bottleneck:
   1. Single Extractor Constraint: The solver was only targeting and building exactly one STONE_QUARRY and one IRON_MINE. Since the iron mine can only
      extract 5 ores per turn, mining with a single extractor over 16 turns yields a maximum of 80 iron ore, whereas the goal in Stage 2 often requires
      over 250 iron ore.
   2. Missing Road Construction: The solver incorrectly skipped building ROAD structures on tiles it deemed "natural highways." However, the remote game
      engine enforces a rule that any new structure must be adjacent to an existing player-built structure, causing submissions to fail if they skipped
      connecting tiles.
   3. Invalid Paths: The pathfinding algorithm was sometimes routing through other resource nodes, leading to overlapping construction commands and failed
      building steps.

  Fixes Applied:
   - Multiple Extractors: Modified strategies/stage2_solver.py to identify and target up to 4 closest stone nodes, and all available iron nodes. This
     allows parallel mining, drastically increasing your per-turn production rate to comfortably hit the quota.
   - Explicit Road Building: Corrected the logic to ensure that a ROAD structure is explicitly built along the entire path (even on tiles evaluated as
     "highways" during pathfinding), satisfying the game engine's adjacency constraints.
   - Pathing Corrections: Updated _get_path to restrict the shortest path algorithm from moving through nodes occupied by other resources.
   - Turn Limits: Handled a bug that could cause an infinite generation loop on the turn where the win condition was met by cleanly toggling a
     self._claimed boolean flag.

  I have executed uv run python main.py advance stage2_solver and the modified solver successfully completed the Stage 2 tasks. You should be able to run
  it now without running out of turns!

  ##################################stage3###############################################
  normal building of the rads didn't work 
  i am now using a supply chain pipeline to build the road in the grid.
  here is the phase 2 code for that:
  # --- PHASE 2: SYNCHRONOUS PIPELINE LOGISTICS ---
        
        # STEP A: ALL EXTRACTION (Get materials out of the ground)
        for pos, dest, path, struct_type, cost, output_res in self.targets:
            structure = state.get_structure_at(*pos)
            if structure and struct_type in [StructureType.STONE_QUARRY, StructureType.IRON_MINE]:
                if not getattr(structure, 'extracted_this_turn', False):
                    yield ExtractAction(x=pos[0], y=pos[1])

        # STEP B: RAW MATERIAL TRANSFERS (Move Stone to Base, Ore to Smelters)
        for pos, dest, path, struct_type, cost, output_res in self.targets:
            structure = state.get_structure_at(*pos)
            if structure and struct_type in [StructureType.STONE_QUARRY, StructureType.IRON_MINE]:
                # Quick road check
                road_complete = all(state.get_structure_at(p[0], p[1]) and state.get_structure_at(p[0], p[1]).type == StructureType.ROAD for p in path[1:-1])
                
                if road_complete:
                    for res_type in [ResourceType.STONE, ResourceType.IRON_ORE]:
                        amt = structure.storage.get(res_type, 0)
                        if amt > 0:
                            yield TransferAction(path=path[::-1], resource=res_type, amount=amt)

        # STEP C: ALL PRODUCTION (Smelters just received Ore, produce Iron instantly!)
        for pos, dest, path, struct_type, cost, output_res in self.targets:
            structure = state.get_structure_at(*pos)
            if structure and struct_type == StructureType.SMELTER:
                ore = structure.storage.get(ResourceType.IRON_ORE, 0)
                if ore >= 1 and not getattr(structure, 'produced_this_turn', False):
                    yield ProduceAction(x=pos[0], y=pos[1])

        # STEP D: FINISHED GOODS TRANSFERS (Move new Iron from Smelter to Base)
        for pos, dest, path, struct_type, cost, output_res in self.targets:
            structure = state.get_structure_at(*pos)
            if structure and struct_type == StructureType.SMELTER:
                road_complete = all(state.get_structure_at(p[0], p[1]) and state.get_structure_at(p[0], p[1]).type == StructureType.ROAD for p in path[1:-1])
                if road_complete:
                    iron_amt = structure.storage.get(ResourceType.IRON, 0)
                    if iron_amt > 0:
                        yield TransferAction(path=path[::-1], resource=ResourceType.IRON, amount=iron_amt)