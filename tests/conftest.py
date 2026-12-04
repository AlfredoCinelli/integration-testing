"""Shared fixtures for pytest."""

import os

import pytest


@pytest.fixture(scope="session", autouse=True)
def require_dbr_runtime(request: pytest.FixtureRequest) -> None:
    """
    Fixture marking functions or methods to be skipped when not running test on or via Databricks.

    Example usage:
        import pytest
        @pytest.mark.require_dbr_runtime
        def test_my_function():
            ...
    """

    # The Databricks notebook runner sets it explicitely
    # When running code on Databricks compute (either Serverless or Classic), the environment variable DATABRICKS_RUNTIME_VERSION is populated
    if (
        request.node.get_closest_marker("require_dbr_runtime") is not None  # test function marker
        and "DATABRICKS_RUNTIME_VERSION" not in os.environ  # environment variable
    ):
        pytest.skip(reason="Test requires Databricks runtime")
