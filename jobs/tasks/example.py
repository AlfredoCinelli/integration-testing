"""Example of a Lakeflow job task."""

from pyspark.sql import SparkSession


def run(
    *,
    spark: SparkSession,
    param1: str,
) -> dict[str, object] | None:
    """
    Example of a Lakeflow job task.

    Args:
        spark (SparkSession): The Spark session.
        param1 (str): An example parameter.

    Returns:
        dict[str, object] | None: A dictionary containing the result of the task as task values or None if no result is produced.
    """
    # Example logic for the task
    result = {
        "message": f"Task executed with param1: {param1}"
    }  # The key-value pairs are saved as task values
    return result
