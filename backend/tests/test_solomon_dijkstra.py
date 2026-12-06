from pathlib import Path

from app.services.student_routing.solomon.benchmark_runner import _resolve_raw_instance
from app.services.student_routing.solomon.dijkstra_benchmark_runner import run_instance
from app.services.student_routing.solomon.sweep_dijkstra_optimizer import SweepDijkstraOptimizer
from app.services.student_routing.solomon.reverse_pickup_evaluator import ReversePickupEvaluator
from app.services.student_routing.solomon.reverse_pickup_transformer import transform_reverse_pickup
from app.services.student_routing.solomon.solomon_parser import parse_solomon_instance


BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _evaluator() -> ReversePickupEvaluator:
    return ReversePickupEvaluator(transform_reverse_pickup(parse_solomon_instance(
        _resolve_raw_instance(BACKEND_ROOT, "C101")
    )))


def test_dijkstra_complete_euclidean_costs_match_matrix():
    evaluator = _evaluator()
    optimizer = SweepDijkstraOptimizer(evaluator)
    for left_index in (0, 1, 30):
        for right_index in (0, 2, 70):
            left, right = evaluator.nodes[left_index], evaluator.nodes[right_index]
            assert optimizer.shortest_path_cost(left, right) == evaluator.matrix[left_index][right_index]
            assert evaluator.matrix[left_index][right_index] == evaluator.matrix[right_index][left_index]
    assert all(evaluator.matrix[index][index] == 0.0 for index in range(len(evaluator.nodes)))


def test_sweep_dijkstra_c101_writes_complete_result():
    result = run_instance("C101", seed=100, backend_root=BACKEND_ROOT)
    ids = [stop["source_customer_id"] for route in result["routes"] for stop in route["stops"]]
    assert result["algorithm"] == "sweep_dijkstra"
    assert sorted(ids) == list(range(1, 101))
    assert len(ids) == len(set(ids))
    assert result["dijkstra_diagnostics"]["graph_type"] == "complete_euclidean"
    assert result["dijkstra_diagnostics"]["shortest_path_algorithm"] == "dijkstra"
    assert result["dijkstra_diagnostics"]["construction_rule"] == "nearest_feasible_within_sweep_route"
    if result["is_feasible"]:
        assert result["capacity_violations"] == result["time_window_violations"] == 0
        assert result["depot_window_violations"] == result["fleet_violations"] == 0
