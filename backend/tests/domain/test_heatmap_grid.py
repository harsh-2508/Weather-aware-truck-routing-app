"""Unit tests for heatmap corridor grid generation and pure-domain isolation."""

import ast
from pathlib import Path

from apps.routing.domain.heatmap_grid import generate_corridor_grid
from apps.routing.domain.models import Coordinate


def test_corridor_grid_stays_bounded_under_400_points() -> None:
    # ~1,000-mile corridor across 2 routes
    route1 = [Coordinate(lat=41.8, lng=-87.6 - i * 0.5) for i in range(36)]
    route2 = [Coordinate(lat=40.5, lng=-87.6 - i * 0.5) for i in range(36)]
    points = generate_corridor_grid(
        [route1, route2], buffer_mi=25.0, initial_spacing_mi=15.0, max_points=400
    )
    assert 20 < len(points) <= 400


def test_domain_modules_have_no_django_or_http_imports() -> None:
    domain_dir = Path(__file__).resolve().parents[2] / "apps" / "routing" / "domain"
    forbidden_prefixes = ("django", "rest_framework", "httpx", "requests", "urllib")
    for py_file in domain_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(forbidden_prefixes), f"{py_file}: {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(forbidden_prefixes), f"{py_file}: {node.module}"
