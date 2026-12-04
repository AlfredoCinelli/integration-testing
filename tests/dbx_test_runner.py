"""Helpers for installing dependencies and running pytests tests on Databricks clusters."""


import os
import shlex
import sys
import tomllib
import uuid
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Protocol

from loguru import logger


class NotebookWidgets(Protocol):
    """The widget methods used by the test notebook."""

    def text(self, name: str, default_value: str, label: str = "") -> None: ...

    def dropdown(
        self,
        name: str,
        default_value: str,
        choices: list[str],
        label: str = "",
    ) -> None: ...

    def get(self, name: str) -> str: ...


def project_root_from_notebook() -> Path:
    """Find the project root for a notebook under ``notebooks/``."""
    project_root = Path.cwd().parent
    pyproject_path = project_root / "pyproject.toml"
    if not pyproject_path.is_file():
        raise FileNotFoundError(f"Could not find project pyproject.toml at {pyproject_path}")
    return project_root


def resolve_dependency_group(
    dependency_groups: Mapping[str, object],
    group_name: str,
    pyproject_path: Path,
    stack: tuple[str, ...] = (),
) -> list[str]:
    """Resolve PEP 735 dependency groups, including nested ``include-group`` entries."""
    if group_name in stack:
        chain = " -> ".join((*stack, group_name))
        raise ValueError(f"Circular dependency-group inclusion: {chain}")
    if group_name not in dependency_groups:
        raise KeyError(f"Dependency group {group_name!r} is not defined in {pyproject_path}")

    group = dependency_groups[group_name]
    if not isinstance(group, list):
        raise TypeError(f"Dependency group {group_name!r} must be a list in {pyproject_path}")

    requirements: list[str] = []
    for item in group:
        if isinstance(item, str):
            requirements.append(item)
        elif isinstance(item, dict) and "include-group" in item:
            included_group = item["include-group"]
            if not isinstance(included_group, str):
                raise TypeError(f"Invalid include-group entry in {group_name!r}: {item!r}")
            requirements.extend(
                resolve_dependency_group(
                    dependency_groups,
                    included_group,
                    pyproject_path,
                    (*stack, group_name),
                )
            )
        else:
            raise ValueError(
                f"Unsupported dependency-group entry in {group_name!r}: {item!r}"
            )
    return requirements


def install_dev_dependencies(
    project_root: Path,
    run_line_magic: Callable[[str, str], object],
) -> None:
    """Install the ``dev`` dependency group through Databricks' ``%pip`` magic."""
    pyproject_path = project_root / "pyproject.toml"
    if not pyproject_path.is_file():
        raise FileNotFoundError(f"Could not find project pyproject.toml at {pyproject_path}")

    pyproject = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    dependency_groups = pyproject.get("dependency-groups", {})
    requirements = resolve_dependency_group(dependency_groups, "dev", pyproject_path)
    if not requirements:
        raise ValueError(f"Dependency group 'dev' is empty in {pyproject_path}")

    pip_args = "install " + " ".join(shlex.quote(requirement) for requirement in requirements)
    logger.info("Installing {} dev dependencies from {}", len(requirements), pyproject_path)
    run_line_magic("pip", pip_args)


def mark_databricks_runtime_environment() -> None:
    """Set the test marker for notebooks running on Databricks through an IDE."""
    os.environ["DATABRICKS_RUNTIME_ENVIRONMENT"] = "true"


def _coverage_file() -> Path:
    """Find a writable location for coverage data and return its file path."""
    coverage_file = Path("/tmp/.coverage")
    try:
        coverage_file.unlink(missing_ok=True)
        probe = Path("/tmp") / f".coverage-write-probe-{uuid.uuid4().hex}"
        probe.touch()
        probe.unlink()
        return coverage_file
    except OSError as exc:
        logger.warning("Cannot reuse /tmp/.coverage ({}); selecting another location", exc)

    for folder in (Path("/local_disk0/tmp"), Path.home()):
        try:
            folder.mkdir(parents=True, exist_ok=True)
            probe = folder / f".coverage-write-probe-{uuid.uuid4().hex}"
            probe.touch()
            probe.unlink()
            return folder / f".coverage-{uuid.uuid4().hex}"
        except OSError:
            continue

    raise RuntimeError("Could not find a writable location for the coverage data file")


def run_databricks_tests(dbutils: NotebookWidgets) -> None:
    """Configure notebook widgets/environment and run pytest, failing the notebook on errors."""
    import pytest

    dbutils.widgets.text("test_path", "tests", "Test path (relative to project root)")
    dbutils.widgets.text("pytest_args", "", "Extra pytest args (e.g. -k parser)")
    dbutils.widgets.dropdown("coverage", "true", ["true", "false"], "Collect coverage")

    test_path = dbutils.widgets.get("test_path")
    pytest_args = shlex.split(dbutils.widgets.get("pytest_args"))
    collect_coverage = dbutils.widgets.get("coverage").casefold() == "true"
    project_root = project_root_from_notebook()

    # Some Databricks notebook workflows (including IDE-triggered runs) do not
    # populate this runtime marker, even though dbutils is available.
    mark_databricks_runtime_environment()

    # Avoid __pycache__ writes on the Workspace filesystem.
    sys.dont_write_bytecode = True
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    if collect_coverage:
        os.environ["COVERAGE_FILE"] = str(_coverage_file())
    else:
        os.environ.pop("COVERAGE_FILE", None)

    os.chdir(project_root)
    src_dir = project_root / "src"
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))

    # Re-running this notebook re-imports project/test modules for accurate coverage
    # and to pick up source edits made since the previous run.
    for module_name in tuple(sys.modules):
        if module_name.split(".")[0] in {"yolo_sign_recognition", "tests"}:
            del sys.modules[module_name]

    args = [test_path, "--color=no", "-p", "no:sugar", *pytest_args]
    if collect_coverage:
        args.extend(["--cov=src/yolo_sign_recognition", "--cov-report=term"])

    logger.info("Project root: {}", project_root)
    logger.info("pytest {}", shlex.join(args))
    exit_code = pytest.main(args)
    logger.info("pytest exit code: {}", int(exit_code))
    if exit_code != pytest.ExitCode.OK:
        raise RuntimeError(f"Unit tests failed (exit code {int(exit_code)})")
    logger.success("All unit tests passed")
