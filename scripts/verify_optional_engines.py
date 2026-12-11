from __future__ import annotations

import argparse
import asyncio
import json
from importlib.metadata import version


async def verify_ragas() -> dict:
    from ragas.metrics.collections import ExactMatch

    metric = ExactMatch()
    result = await metric.ascore(response="Paris", reference="Paris")
    return {
        "engine": "ragas",
        "version": version("ragas"),
        "importOk": True,
        "metric": metric.name,
        "score": float(result.value),
    }


def verify_deepeval() -> dict:
    from deepeval.metrics import (
        ArgumentCorrectnessMetric,
        ExactMatchMetric,
        GEval,
        StepEfficiencyMetric,
        TaskCompletionMetric,
        ToolCorrectnessMetric,
    )
    from deepeval.test_case import LLMTestCase

    metric = ExactMatchMetric(threshold=0.5)
    metric.measure(
        LLMTestCase(
            input="capital?",
            actual_output="Paris",
            expected_output="Paris",
        )
    )
    return {
        "engine": "deepeval",
        "version": version("deepeval"),
        "importOk": True,
        "metric": metric.__name__,
        "score": metric.score,
        "success": metric.success,
        "agentMetrics": [
            TaskCompletionMetric.__name__,
            ToolCorrectnessMetric.__name__,
            ArgumentCorrectnessMetric.__name__,
            StepEfficiencyMetric.__name__,
            GEval.__name__,
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("engine", choices=["ragas", "deepeval"])
    args = parser.parse_args()
    result = asyncio.run(verify_ragas()) if args.engine == "ragas" else verify_deepeval()
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
