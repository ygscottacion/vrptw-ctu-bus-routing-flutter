"""Focused tests for the isolated CTU Sweep + Dijkstra benchmark mode."""
from pathlib import Path
import importlib.util


MODULE_PATH = Path(__file__).resolve().parents[1] / "data" / "ctu_algorithms_benchmark.py"
SPEC = importlib.util.spec_from_file_location("ctu_algorithms_benchmark", MODULE_PATH)
benchmark = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(benchmark)


def test_sweep_dijkstra_keeps_station_coverage_and_reports_diagnostics():
    scenario = next(item for item in benchmark.SCENARIOS if item["name"] == "CTU-High")
    stations, capacities, distances, times = benchmark.build_case(scenario)
    initial = benchmark.sweep_initial(stations, capacities)
    routes, diagnostics = benchmark.SweepDijkstra(stations, capacities, distances, times).run(initial)
    assert sorted(benchmark._coverage_ids(routes)) == sorted(benchmark._coverage_ids(initial))
    assert diagnostics["dijkstra_diagnostics"]["graph_type"] == "complete_haversine"
    assert diagnostics["dijkstra_diagnostics"]["shortest_path_algorithm"] == "dijkstra"


def test_dijkstra_only_runner_does_not_return_other_solvers():
    result = benchmark.run_dijkstra(iterations=100, runs=1, seed=100, scenario_name="CTU-Low")
    scenario = result["scenarios"][0]
    assert result["benchmark"] == "standalone CTU Sweep plus Dijkstra only"
    assert set(scenario) >= {"sweep_initial", "dijkstra"}
    assert "tabu" not in scenario and "alns" not in scenario and "gvns" not in scenario
