"""Sweep-cluster route ordering guided by Dijkstra for Solomon Reverse-Pickup."""
from __future__ import annotations

import copy
import heapq
from dataclasses import dataclass
from typing import Any

from .reverse_pickup_evaluator import ReversePickupEvaluator

Solution = list[list[dict[str, Any]]]


@dataclass(frozen=True)
class DijkstraDiagnostics:
    graph_type: str
    shortest_path_algorithm: str
    construction_rule: str
    dijkstra_runs: int
    shortest_path_cache_hits: int
    stations_served: int
    routes_reordered: int
    routes_retained_as_sweep: int
    stop_reason: str


class SweepDijkstraOptimizer:
    """Keep Sweep clusters; improve only route order when safely beneficial."""

    def __init__(self, evaluator: ReversePickupEvaluator) -> None:
        self.evaluator = evaluator
        self.nodes = evaluator.nodes
        self._cost_cache: dict[str, dict[str, float]] = {}
        self._dijkstra_runs = 0
        self._cache_hits = 0

    def _dijkstra_from(self, source_id: str) -> dict[str, float]:
        if source_id in self._cost_cache:
            self._cache_hits += 1
            return self._cost_cache[source_id]
        self._dijkstra_runs += 1
        source_index = self.evaluator.index[source_id]
        costs = [float("inf")] * len(self.nodes)
        costs[source_index] = 0.0
        queue: list[tuple[float, int]] = [(0.0, source_index)]
        while queue:
            current_cost, current_index = heapq.heappop(queue)
            if current_cost != costs[current_index]:
                continue
            for neighbor_index, edge_cost in enumerate(self.evaluator.matrix[current_index]):
                candidate_cost = current_cost + edge_cost
                if candidate_cost < costs[neighbor_index]:
                    costs[neighbor_index] = candidate_cost
                    heapq.heappush(queue, (candidate_cost, neighbor_index))
        result = {node["id"]: costs[index] for index, node in enumerate(self.nodes)}
        self._cost_cache[source_id] = result
        return result

    def shortest_path_cost(self, source: dict[str, Any], target: dict[str, Any]) -> float:
        return self._dijkstra_from(source["id"])[target["id"]]

    def _order_sweep_route(self, sweep_route: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
        """Order exactly the stations already assigned by Sweep.

        ``None`` means greedy ordering became stuck, so the caller retains the
        original feasible Sweep route rather than returning a partial route.
        """
        remaining = {station["id"]: station for station in sweep_route}
        ordered: list[dict[str, Any]] = []
        current = self.evaluator.depot
        while remaining:
            costs = self._dijkstra_from(current["id"])
            candidates: list[tuple[float, int, str, dict[str, Any]]] = []
            for station in remaining.values():
                if self.evaluator.evaluate_route([*ordered, station]).is_feasible:
                    candidates.append((costs[station["id"]], int(station["time_window_end"]), station["id"], station))
            if not candidates:
                return None
            _, _, _, selected = min(candidates, key=lambda item: item[:3])
            ordered.append(selected)
            remaining.pop(selected["id"])
            current = selected
        return ordered

    def optimize(self, initial_routes: Solution) -> tuple[Solution, DijkstraDiagnostics]:
        expected_ids = [station["id"] for route in initial_routes for station in route]
        if len(expected_ids) != len(set(expected_ids)):
            raise ValueError("Sweep solution has duplicate Solomon stations")
        routes: Solution = []
        reordered_count = retained_count = 0
        for sweep_route in initial_routes:
            original = list(sweep_route)
            candidate = self._order_sweep_route(original)
            original_eval = self.evaluator.evaluate_route(original)
            if candidate is None:
                routes.append(copy.deepcopy(original))
                retained_count += 1
                continue
            candidate_eval = self.evaluator.evaluate_route(candidate)
            if candidate_eval.is_feasible and candidate_eval.route_distance < original_eval.route_distance:
                routes.append(candidate)
                reordered_count += 1
            else:
                routes.append(copy.deepcopy(original))
                retained_count += 1
        actual_ids = [station["id"] for route in routes for station in route]
        if sorted(actual_ids) != sorted(expected_ids) or len(actual_ids) != len(set(actual_ids)):
            raise ValueError("Sweep + Dijkstra lost or duplicated a Solomon station")
        return routes, DijkstraDiagnostics(
            graph_type="complete_euclidean",
            shortest_path_algorithm="dijkstra",
            construction_rule="nearest_feasible_within_sweep_route",
            dijkstra_runs=self._dijkstra_runs,
            shortest_path_cache_hits=self._cache_hits,
            stations_served=len(actual_ids),
            routes_reordered=reordered_count,
            routes_retained_as_sweep=retained_count,
            stop_reason="sweep_route_ordering_complete",
        )
