"""Helpers for installing dependencies and running pytests tests on Databricks clusters."""

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol


class NotebookWidgets(Protocol):
    """Protocol for Databricks notebook widgets."""

    def text(self, name: str, default_value: str, label: str) -> None: ...

    def get(self, name: str) -> str: ...

    def dropdown(
        self,
        name: str,
        default_value: str,
        choices: list[str],
        label: str,
    ) -> None: ...


def root_from_notebook() -> Path:
    """
    Get the root path of the project from the notebook's location.

    Returns:
        Path: The root path of the project.
    """
    project_root = Path.cwd().parent
    pyproject_file_path = project_root / "pyproject.toml"
    if not pyproject_file_path.is_file():
        raise FileNotFoundError(f"Could not find pyproject.toml at {pyproject_file_path}")
    return project_root


def resolve_dependency_group(
    dependency_groups: Mapping[str, object],
    group_name: str,
    pyproject_path: Path,
    stack: tuple[str, ...] = (),
) -> list[str]:
    """
    Resolve a dependency group from the pyproject.toml file (included nested groups).

    Args:
        dependency_groups (Mapping[str, object]): The dependency group mapping.
        group_name (str): The name of the dependency group to resolve.
        pyproject_path (Path): The path to the pyproject.toml file.
        stack (tuple[str, ...]): TBD

    Returns:
        list[str]: A list of resolved dependencies.
    """
    if group_name in stack:
        raise ValueError(f"Circular dependency detected: {' -> '.join(stack + (group_name,))}")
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
                ),
            )
        else:
            raise ValueError(f"Unsupported dependency group entry in {group_name!r}: {item!r}.")
        return requirements
