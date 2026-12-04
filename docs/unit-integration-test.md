# INTRO

This note is aimed at collecting info about how to properly perform integration-tests in Databricks with also concepts about unit-tests.

## INDICE

- [Material](#material)
- [Content](#content)

## MATERIAL

The main material of the notes comes from:

- [Integration Testing for Lakeflow Jobs with Pytest and Databricks Connect](https://community.databricks.com/t5/technical-blog/integration-testing-for-lakeflow-jobs-with-pytest-and-databricks/ba-p/141683)
- [From Experiment to Prod: Lakeflow Spark Declarative Pipelines Testing Blueprint](https://community.databricks.com/t5/technical-blog/from-experiment-to-prod-lakeflow-spark-declarative-pipelines/ba-p/164292)


## CONTENT

### Overview

Databricks Lakeflow Job and Pipelines offer a managed tool(s) to desing and operate workflows and data pipelines at scale. As pipeline complexity grows, testing becomes more important for a smooth and predictable production behaviour.
With Databricks Automation Bundles (DABs), setting up CI/CD and automated testing on Databricks has become easier.

There are different layer of testing:

- Unit Tests validate indiviudal pieces of software like functions, classes or transformation and should run fast, cheap and locally (e.g., in an IDE or CI). The previous characteristics make unit test a great tool to develop reliably and within a quick development cycle. However, there are certain Databricks capabilities (e.g., new features) that are note yet available in OSS Spark, Delta or Unity Catalog. Morevoer, unit test are not meant to test interaction with external systems like REST APIs, Databases and so on (leading to patching and mocking).

- Component Tests asses how multiple units (i.e., functions, classes and transformations) collaborate within a single bounded component.

- Integration Tests validates complete workflows running on Databricks, assessing that data dependencies, configurations and platform features behave correctly end-to-end in testing environments.

- Acceptance Tests validate business requirements and scalability in production-like environments

### Integration Testing Approaches

There are mainly two approaches when it comes to Integration Testing Lakeflow jobs in Databricks, which is critical for CI/CD maturity, devs productivity and increasing confidence when deploying solutions to production.
The two approaches are Databricks workflow-based integration testing and local integration tests with tools like Pytest.

#### Approach 1: Databricks Lakeflow Jobs for Integration Testing

In this approach tests are implemented via Databricks notebooks or Python scripts, orchestrated and scheduled via Databricks Lakeflow Jobs. Therefore, tests run within the Databricks (cloud) environment, hence accessing cluster, data and job code directly. This approach requires developer to deploy two jobs for each pipeline:; a main job and a dedicated integration test job. The main job implements the logic and needed operations, whereas the integration test one orchestrates test notebooks/scripts to setup environments and resources, execute tests, validate results and tear down environments and resources.

This approach is made of several phases:
- Setup task: Create isolated test resources (e.g., catalogs, schemas, tables, ecc) and populate with test (dummy) data
- Trigger task: Run the main Lakeflow job within the test environment with test resouces via the testing job
- Validation task: Assert expected outcomes and validate data quality
- Teardown task: Clean up test resources to prevent catalog/workspace clutter

Usually, the integratin testing job is deployed and run in specific environments (e.g., test/acceptance) via CI/CD process. The main job must be parametrized, allowing all environment-dependent values (e.g., catalogs, schemas, tables, paths, ecc) to be configurable via parameters. The CI agent is responsible for deploying, executing and validating integration test, hence determinibg if the build is successful or a failure.

This approach has several drawbacks, mainly due to the necessity of creating and deploying a secondary job alongside the main one. More in detail:
- Define a proper setup and teardown logic
- Define the secondary testing job with proper task
- Deploy both jobs in the proper test environment (locally or via CI agent)
- Polling and parsing job results

Moreover, this approach slows down the feedback loop during both testing and development (context switching breaks the dev flow).

#### Approach 2: Using Pytest for Integration Testing

In this approach, test are written locally via Pytest via any IDE. Test leverage Databricks Connect to establish a remote execution on Databricks Cluster while orchestrating on local machine or CI agent. Integration tests are written via Pytest using its capabilities of setting up and tearing down resources via fixtures, triggering the job to be tested and validating results via Pytest assertations.

The usual worklfow is the following:
- Test Setup: Pytest fixtures use Databricks Connect ot create test-specific resources (via [databricks-labs-pytester](https://github.com/databrickslabs/pytester)) using a Databricks cluster within an isolated environment
- Job Execution: The Lakeflow job is triggered to run on Databricks, using test data and environment
- Result Validation: After job completion, Pytest assertations query results via Databricks Connect, hence validating outputs, data and business logic
- Teardown: Test fixtures clean up resources, removing test-created catalogs, schemas and tables for workspace hygiene

The main job tested, as for the first approach, must be parametrized for all environments with test-specific values configured during test execution to ensure isolation and dedicated test resources. Tests can be execute locally or via a CI agent without deploying any additional job and leveraging Pytest reporting capabilities.

This approach provides several benefits:
- Rapid Development and Iteration: Tests are developed, executed and debugged locally with no additional deployments
- Tight Feedback Loops: Devs see results in the IDE without the need to switch between different tools and UI
- Pytest Ecosystem: Access to fixtures for complex setup and teardown logic, test parametrization (marker), powerful assertations, and plenty of plugins
- Remote Execution: Still executing within a Databricks environment leveraging Databricks Connect remote execution

#### Approach 2: Deep Dive

In this section a blueprint is explained, which is based on a pytest-driven framework to run integration test. Every test case follows a standardized structure focused on reproducibility, isolation

The main Phases are:

1. Setup Phase: Create a new ephemeral Unity Catalog schemas and volumes required for each test run, so that each run is consistent and independent of prior or parallel executions (schema and volume creation privilegies/grants are required).

2. Trigger Phase: Invoke the deployed Workflow via the Workspace Client, initiated from within a Pytest fixture. Support parametrization to test different pipeline configurations, allowing each test to run in paralle and isolation (i.e., in its own UC schema). The trigger simulates a production job, validating orchestration logic and Databricks dependencies that local Spark test cannot achieve

3. Assertation and Cleanup Phase: After workflow completion, assertations validate results like record counts and values in Delta or records to specific snapshot (also leveraging `pyspark.testing assertDataFrameEqual` method). Then cleanup logic tears down ephemeral resources.

This blends the consistent validation or real Databricks runtime behaviour with speed and productivity of local development and testing.

#### Approach 2: Orchestrating Tests with `databricks-labs-pytester`

The `databricks-labs-pytester` package is a valuable library for orchestrating integration tests with Databricks. It enhances Pytest by providing native Databricks capabilities for resource management, Spark session handling and test isolation.

It offers several benefits:

- Pre-built fixtures handle environment setup, such as the creation of ephemeral Unity Catalog schemas and volumes required for tests
- Workspace integration exposes convenient APIs (through the ws fixture) to trigger and monitor Databricks workflows
- Lifecycle consistency guarantees clean setup and teardown execution even when tests fail

Below an example:

```python
import pytest
from databricks.sdk.service.jobs import RunResultState

@pytest.mark.integration_test # mark it to run it separately (upon registration)
def test_job(
    spark, # SparkSession fixture via Databricks Connect to run Spark commands on Databricks Compute
    make_schema, # fixture to create an ephemeral schema for testing
    ws, # fixture to access the Databricks Workspace Client (upon authN)
    job_id, # custom fixture to 
) -> None:
    catalog_name = "main"

    # Create ephemeral schema
    schema_name = make_schema(catalog_name=catalog_name).name

    # Trigger Databricks Job via Workspace Client fixture
    run_wait = ws.jobs.run_now(
        job_id=job_id,
        python_params=[catalog_name, schema_name],
    )

    # Wait for completion and validate output
    run_result = run_wait.result()
    result_status = run_result.state.result_state
    assert result_state == RunResultState.SUCCESS # want job to run successfully

    # Validate saved table (can also leverage pyspark.testing assertDataFrameEqual on a ref dataset)

    output_df = spark.read.table(f"{catalog_name}.{schema_name}.my_table")
    assert output_df.count() > 0 # with dataframe assertation from Pyspark more useful tests can be done

@pytest.fixture
def job_id(ws, request):
    """Fixture to retrieve the latest Job ID given a Job name."""
    job_name = request.config.getoption("--job-name") # option to be registered in conftest.py as parsed option
    job_id = next(
        (job.job_id for job in ws.jobs.list() if job.settings.name == job_name), None
    )
    if job_id is None:
        raise ValueError(f"Job '{job_name}' not found.")
    
    return job_id
```

### Databricks Connect

Databricks Connect powers the actual Spark execution on any Databricks compute, including Serverless.
Databricks Serverless is a good option due to its instant spin up which is critical for fast test completion.

Through Databricks Connect, tests:

- Operate natively with Unity Catalog assets on Databricks
- Execute Spark operations remotely on Databricks runtime/environment
- Maintain parity with prod config without managing any local Spark clusters

### Managing Python Environments via uv

Unit and Integration tests depend on different Spark and Databricks runtime contexts. Uv allows to manage it with ease, hence enforing dependency isolation accross dependency groups in the pyproject.toml.
See [here](https://docs.databricks.com/aws/en/dev-tools/databricks-connect/requirements) for versions compatibility of `databricks-connect`.

An example is:

```toml
[dependency-groups]

dev = [
    "databricks-connect==17.1.0", # choose version based on Databricks compute one
]
unit-tests = [
    "pyspark>=4.0.0,<5.0.0", # it breaks with databricks-connect within same env
    "pytest>=8.3.4",
]
integration-tests = [
    "pytest>=8.3.4",
    "databricks-labs-pytester",
]
```

The usage patterns are:

Run Integration tests (installs only integration-tests group):

```bash
uv sync --only-group integration-tests dev
uv run python -m pytest -rsx -m integration_test --job-name="job-to-test"
```

Run Unit tests:

```bash
uv sync --only-group unit-tests
uv run python -m pytest -m unit_test
```

Uv allows easy and flexible management of virtual environments at runtime too and pytest allows to select just dedicated tests via marker. Therefore, this setting allows to test accross multiple layers while maintaining a single and consistent repo.

Databricks-labs-pytester leverage databricks-connect to supply the spark fixture, when not installed then a local installation of pyspark is needed with custom fixture with JDK installation to run Spark (e.g., via Docker image).

To properly use pytester some environment variables need to be set up:

- `DATABRICKS_HOST`=your-host # host of the Databricsk environment
- `DATABRICKS_CLUSTER_ID`=cluster-id # Databricks compute identifier (set auto to use Serverless)
- `DATABRICKS_WAREHOUSE_ID`=warehouse-id # Databricks warehouse identifier to run fixture using it for SQL queries