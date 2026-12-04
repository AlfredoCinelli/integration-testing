# Databricks notebook source
# ruff: noqa: F821  # Databricks-provided globals (e.g., dbutils, spark).
# ty: ignore[unresolved-reference]

from task_runner import run_notebook_task

run_notebook_task(dbutils, spark)