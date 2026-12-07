import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.scaffold_module import (
    class_name,
    route_collection_name,
    scaffold_module,
    validate_module_name,
)

ROOT = Path(__file__).resolve().parent.parent


def _write_api(path: Path) -> None:
    """Write a representative ``app/api.py`` fixture."""
    path.parent.mkdir(parents=True)
    path.write_text(
        "from fastapi import APIRouter\n\n"
        "from app.modules.system import router as system_router\n"
        "from app.modules.user import router as user_router\n\n"
        "# Versioned API router\n"
        "v1_router = APIRouter()\n"
        "v1_router.include_router(user_router)\n\n"
        "# Top-level API router with version prefix\n"
        'api_router = APIRouter(prefix="/api/v1")\n'
        "api_router.include_router(v1_router)\n\n"
        "# System routes stay at root (health, ready, root page)\n"
        "system_router_root = system_router\n"
    )


def test_scaffold_module_creates_files_and_registers_router(
    tmp_path: Path,
) -> None:
    """A new module gets scaffolded and mounted in ``api.py``."""
    _write_api(tmp_path / "app" / "api.py")

    scaffold_module(root=tmp_path, module="order_item")

    module_dir = tmp_path / "app" / "modules" / "order_item"
    assert (module_dir / "__init__.py").read_text() == (
        "from app.modules.order_item.routes import router\n\n"
        '__all__ = ["router"]\n'
    )
    # The router carries the shared RFC 9457 error responses, so a new
    # module documents its error bodies without hand-written boilerplate.
    assert (module_dir / "routes.py").read_text() == (
        "from fastapi import APIRouter\n\n"
        "from app.core.openapi import DEFAULT_ERROR_RESPONSES\n\n"
        "router = APIRouter(\n"
        '    prefix="/order_items",\n'
        '    tags=["order_items"],\n'
        "    responses=DEFAULT_ERROR_RESPONSES,\n"
        ")\n"
    )
    # Stubs are minimally working (not empty), with PascalCase classes.
    assert (
        "class OrderItemRepository:"
        in (module_dir / "repository.py").read_text()
    )
    assert "class OrderItemService:" in (module_dir / "service.py").read_text()
    assert (
        "class OrderItemBase(SQLModel):"
        in (module_dir / "schemas.py").read_text()
    )
    assert (
        "class OrderItemNotFoundError(NotFoundError):"
        in (module_dir / "exceptions.py").read_text()
    )
    # models.py stays a documented empty stub (a real table needs a
    # migration), so it has no class definition.
    models_text = (module_dir / "models.py").read_text()
    assert not any(
        line.startswith("class ") for line in models_text.splitlines()
    )
    assert models_text.startswith('"""')

    test_dir = tmp_path / "tests" / "modules" / "order_item"
    assert test_dir.is_dir()
    test_text = (test_dir / "test_routes.py").read_text()
    assert "def test_order_items_router_has_prefix() -> None:" in test_text
    assert 'assert router.prefix == "/order_items"' in test_text
    # Exercises every stub layer, so the new module keeps 100% coverage.
    service_test = (test_dir / "test_service.py").read_text()
    assert "async def test_order_item_layers_wire_together(" in service_test
    for layer in ("exceptions", "repository", "schemas", "service"):
        assert f"from app.modules.order_item.{layer} import" in service_test

    api_text = (tmp_path / "app" / "api.py").read_text()
    assert (
        "from app.modules.order_item import router as order_item_router"
        in api_text
    )
    assert "v1_router.include_router(order_item_router)" in api_text

    # A scaffolded module must satisfy the docs-coverage gate it ships
    # with, which requires a reference page for every feature module.
    reference = tmp_path / "docs" / "api" / "order_item.md"
    assert reference.is_file()
    page = reference.read_text()
    assert page.startswith("# Order Item\n")
    for layer in ("models", "schemas", "repository", "service"):
        assert f"::: app.modules.order_item.{layer}" in page
    # Routes stay hand-written — no docstring carries an HTTP contract.
    assert "::: app.modules.order_item.routes" not in page
    assert page.rstrip().endswith("route follows")


def test_scaffold_module_adds_the_page_to_the_nav(tmp_path: Path) -> None:
    """The reference page is registered in the Reference nav section.

    A page nobody can navigate to is not documentation, and
    `test_docs_coverage.py` fails the gate on one that is missing.
    """
    _write_api(tmp_path / "app" / "api.py")
    (tmp_path / "zensical.toml").write_text(
        "[project]\nnav = [\n"
        '    { "Reference" = [\n'
        '        "api/overview.md",\n'
        '        { "User" = "api/user.md" },\n'
        "    ]},\n]\n"
    )

    scaffold_module(root=tmp_path, module="order_item")

    nav = (tmp_path / "zensical.toml").read_text()
    assert '{ "Order Item" = "api/order_item.md" },' in nav
    # It lands inside the Reference block, after the last api/ entry.
    assert nav.index("api/order_item.md") > nav.index("api/user.md")
    assert nav.index("api/order_item.md") < nav.index("]},")


def test_scaffold_module_without_a_nav_still_succeeds(tmp_path: Path) -> None:
    """A project whose nav was restructured still scaffolds.

    The page is written either way; only the nav entry is skipped, so a
    missing or reorganised `zensical.toml` cannot break `just new`.
    """
    _write_api(tmp_path / "app" / "api.py")

    scaffold_module(root=tmp_path, module="order_item")

    assert (tmp_path / "docs" / "api" / "order_item.md").is_file()


def test_scaffold_module_refuses_existing_module(tmp_path: Path) -> None:
    """Existing modules are not overwritten."""
    _write_api(tmp_path / "app" / "api.py")
    (tmp_path / "app" / "modules" / "product").mkdir(parents=True)

    with pytest.raises(FileExistsError):
        scaffold_module(root=tmp_path, module="product")


@pytest.mark.parametrize(
    "module",
    ["Product", "order-item", "_private", "order__item"],
)
def test_validate_module_name_rejects_invalid_names(module: str) -> None:
    """Only snake_case package names are accepted."""
    with pytest.raises(ValueError):
        validate_module_name(module)


@pytest.mark.parametrize(
    ("module", "collection"),
    [
        ("product", "products"),
        ("company", "companies"),
        ("address", "addresses"),
        ("order_item", "order_items"),
    ],
)
def test_route_collection_name_pluralizes_last_segment(
    module: str,
    collection: str,
) -> None:
    """Route collection names use a simple plural form."""
    assert route_collection_name(module) == collection


@pytest.mark.parametrize(
    ("module", "expected"),
    [
        ("product", "Product"),
        ("order_item", "OrderItem"),
        ("user", "User"),
    ],
)
def test_class_name_pascal_cases_module(module: str, expected: str) -> None:
    """Class prefixes are the PascalCase form of the module name."""
    assert class_name(module) == expected


def test_scaffold_module_satisfies_import_linter(tmp_path: Path) -> None:
    """A freshly scaffolded module passes every architectural contract."""
    shutil.copytree(
        ROOT / "app",
        tmp_path / "app",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    shutil.copy2(ROOT / "pyproject.toml", tmp_path / "pyproject.toml")

    scaffold_module(root=tmp_path, module="order_item")

    lint_imports = shutil.which(
        "lint-imports", path=str(Path(sys.executable).parent)
    )
    assert lint_imports is not None
    result = subprocess.run(
        [lint_imports, "--no-logo", "--no-cache"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
