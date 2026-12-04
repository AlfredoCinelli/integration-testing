"""Load job task files and publish optional Databricks task values."""

from __future__ import annotations

import importlib.util
import json
import logging
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from types import ModuleType
from typing import Protocol

logger = logging.getLogger(__name__)
_TASKS_DIR = Path(__file__).resolve().parents[1] / "tasks"


def _load_task_module(task_name: str) -> ModuleType:
    """Load ``jobs/tasks/<task_name>.py`` relative to the runner directory."""
    if not task_name.isidentifier():
        raise ValueError(f"Task name must be a Python module name, got {task_name!r}")

    module_path = _TASKS_DIR / f"{task_name}.py"
    if not module_path.is_file():
        raise ModuleNotFoundError(
            f"No task module {task_name!r}; expected a Python file at {module_path}"
        )

    module_name = f"_databricks_job_task_{task_name}"
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load task module from {module_path}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(module_name, None)
        raise
    return module


class WidgetUtils(Protocol):
    """Notebook widget operations used by the runner."""

    def text(self, name: str, default_value: str) -> None: ...

    def get(self, name: str) -> str: ...


class TaskValueUtils(Protocol):
    """Databricks task-value setter used by the runner."""

    def set(self, *, key: str, value: object) -> None: ...


class JobUtils(Protocol):
    """Databricks Jobs utilities exposed through dbutils."""

    taskValues: TaskValueUtils


class NotebookUtils(Protocol):
    """Subset of Databricks dbutils used by the notebook entry point."""

    widgets: WidgetUtils
    jobs: JobUtils


def run_task(
    task_name: str,
    parameters: Mapping[str, object],
    *,
    spark: object | None = None,
) -> object:
    """Load the matching job task file and invoke its ``run`` function."""
    task_module = _load_task_module(task_name)
    run = getattr(task_module, "run", None)
    if not callable(run):
        raise TypeError(f"Task module {task_module.__name__!r} must define run(**parameters)")
    if spark is not None:
        return run(spark=spark, **parameters)
    return run(**parameters)


def publish_task_values(
    result: object,
    set_task_value: Callable[[str, object], object],
) -> None:
    """Publish each item in an optional task result mapping.

    ``None`` means the task has no outputs. Values must be JSON-serializable,
    as required by Databricks task values.
    """
    if result is None:
        return
    if not isinstance(result, Mapping):
        raise TypeError("A task must return a mapping of task-value names to values, or None")

    for key, value in result.items():
        if not isinstance(key, str) or not key:
            raise TypeError("Task-value names must be non-empty strings")
        try:
            json.dumps(value, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise TypeError(f"Task value {key!r} must be JSON-serializable") from exc
        set_task_value(key, value)


def log_task_parameters(task_name: str, parameters: Mapping[str, object]) -> None:
    """Log parameter names without exposing their values."""
    logger.info("Task %s parameter names: %s", task_name, ", ".join(sorted(parameters)))


def run_notebook_task(dbutils: NotebookUtils, spark: object | None = None) -> None:
    """Read notebook widgets, run the selected task, and publish its outputs."""

    dbutils.widgets.text("task_name", "example")
    dbutils.widgets.text("parameters_json", '{"name": "Databricks", "env": "dev"}')
    task_name = dbutils.widgets.get("task_name")
    parameters = json.loads(dbutils.widgets.get("parameters_json"))
    if not isinstance(parameters, Mapping):
        raise TypeError("parameters_json must decode to a JSON object")
    log_task_parameters(task_name, parameters)

    result = run_task(task_name, parameters, spark=spark)

    def set_task_value(key: str, value: object) -> None:
        dbutils.jobs.taskValues.set(key=key, value=value)

    publish_task_values(result, set_task_value)
