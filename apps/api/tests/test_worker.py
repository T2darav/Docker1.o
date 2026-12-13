import json
import logging

import pytest
from arq.connections import ArqRedis

from app.logging import JsonFormatter
from app.worker import WorkerSettings, report_queue_depth


async def test_queue_depth_is_a_cloudwatch_metric(
    redis: ArqRedis, caplog: pytest.LogCaptureFixture
) -> None:
    await redis.enqueue_job("send_welcome_email", "x")
    with caplog.at_level(logging.INFO, logger="app.worker"):
        await report_queue_depth({"redis": redis})

    # CloudWatch reads Embedded Metric Format straight from the JSON log line.
    line = json.loads(JsonFormatter().format(caplog.records[-1]))
    [directive] = line["_aws"]["CloudWatchMetrics"]
    assert directive["Metrics"] == [{"Name": "QueueDepth", "Unit": "Count"}]
    assert directive["Dimensions"] == [["Environment"]]
    assert (line["QueueDepth"], line["Environment"]) == (1, "test")


def test_worker_registers_every_job() -> None:
    names = {f.__name__ for f in WorkerSettings.functions}
    assert names == {"send_welcome_email", "run_store_buildout"}
