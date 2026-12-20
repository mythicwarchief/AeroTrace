"""Synthetic API tests for asynchronous investigation orchestration.

All persisted datasets, analyses and reports in these tests are synthetic.
The agent pipeline is patched with a deterministic async fake so no Ollama,
Bedrock or network calls are made.
"""

from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from fastapi.testclient import TestClient

from ml.data_processing.models import InvestigationJob, utc_now
from ml.data_processing.storage import DataPaths
from services.api.app.config import Settings
from services.api.app.investigation_jobs import run_investigation_job
from services.api.app.main import create_app
from services.api.app.repositories import InvestigationJobRepository
from tests.synthetic_fixtures import (
    BASE_TIME,
    TEST_BBOX,
    TEST_REGION,
    seed_all,
)

WINDOW = {
    "start_time": "2026-12-15T00:00:00Z",
    "end_time": "2026-12-15T04:00:00Z",
}


def make_settings(paths: DataPaths) -> Settings:
    return Settings(
        data_dir=paths.root,
        region=TEST_REGION,
        region_bbox=TEST_BBOX.as_tuple(),
        region_center=(28.6139, 77.2090),
        log_level="CRITICAL",
        firms_map_key=None,
        cdsapi_key=None,
        cdsapi_url=None,
        cdsapi_rc=None,
        openaq_api_key=None,
    )


class _FakeReport:
    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = payload
        self.modes: list[str] = []

    def model_dump(self, *, mode: str = "json") -> dict[str, object]:
        self.modes.append(mode)
        return json.loads(json.dumps(self._payload))


def approved_report_payload(
    *, investigation_id: str, episode_id: str, analysis_id: str, dataset_id: str
) -> dict[str, object]:
    return {
        "schema_version": "internal-report-v1",
        "publication_status": "internal_only",
        "investigation_id": investigation_id,
        "episode_id": episode_id,
        "synthetic": False,
        "mode": "qualified",
        "execution_status": "completed",
        "execution_error": None,
        "scope": {
            "region": TEST_REGION,
            "time_window": {"start_time": WINDOW["start_time"], "end_time": WINDOW["end_time"]},
            "interval": "hourly",
        },
        "summary": "Synthetic approved report for API integration testing.",
        "conclusion": "Synthetic evidence does not establish attribution.",
        "integrity": {
            "channels": {},
            "observation_gates": {},
            "backend_analysis": {
                "analysis_id": analysis_id,
                "dataset_id": dataset_id,
            },
        },
        "findings": [],
        "hypotheses": {},
        "claims": [
            {
                "claim_id": "claim_synth_001",
                "status": "verified",
                "text": "Synthetic verified claim.",
            }
        ],
        "evidence": [],
        "supporting_evidence": [],
        "contradictory_evidence": [],
        "shared_dependencies": {},
        "missing_evidence": ["Synthetic missing evidence."],
        "evidence_states": {"firms": "unknown"},
        "uncertainties": ["Synthetic uncertainty."],
        "limitations": ["Synthetic limitation."],
        "verification": {
            "status": "passed_with_rejections",
            "verifier_version": "1.1",
            "checked_at": "2026-12-17T10:30:00Z",
            "accepted_claim_ids": ["claim_synth_001"],
            "rejected_claim_ids": [],
            "review_required_claim_ids": [],
            "issues": {},
        },
        "execution_metadata": {"synthetic_test": True},
    }


class InvestigationApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tempdir.name)
        self.paths = DataPaths(self.root / "data")
        self.paths.ensure_directories()
        self.settings = make_settings(self.paths)
        self.app = create_app(self.settings)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.client.close()
        self._tempdir.cleanup()

    def _persist_analysis(self, **overrides: object) -> dict[str, object]:
        seed_all(self.paths)
        payload = {**WINDOW, **overrides}
        response = self.client.post("/api/v1/analysis/runs", json=payload)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def _fake_agent(
        self,
        captured: dict[str, object],
        report_payload: dict[str, object],
        report_holder: list[_FakeReport],
    ):
        async def fake_investigate_analysis(
            dataset, analysis, **kwargs
        ):  # type: ignore[no-untyped-def]
            job = InvestigationJobRepository(self.paths).load(kwargs["investigation_id"])
            captured["job_status_during_run"] = job.status if job is not None else None
            captured["dataset"] = dataset
            captured["analysis"] = analysis
            captured["kwargs"] = kwargs
            bound_report = dict(report_payload)
            bound_report["investigation_id"] = kwargs["investigation_id"]
            report = _FakeReport(bound_report)
            report_holder.append(report)
            return SimpleNamespace(
                report=report,
                draft={"raw_draft": "DO_NOT_EXPOSE_RAW_DRAFT"},
                verification={"raw_verification": "DO_NOT_EXPOSE_UNVERIFIED_CLAIMS"},
                backend_audit={"raw_audit": "DO_NOT_EXPOSE_BACKEND_AUDIT"},
                timing={"total_ms": 1.0},
            )

        return fake_investigate_analysis

    def test_create_and_complete_investigation_exposes_only_approved_report(self) -> None:
        analysis_body = self._persist_analysis()
        analysis_id = str(analysis_body["analysis_id"])
        dataset_id = str(analysis_body["dataset_id"])
        episode_id = str(analysis_body["episodes"][0]["episode_id"])  # type: ignore[index]
        analysis_file = self.paths.analysis_file(analysis_id)
        analysis_bytes_before = analysis_file.read_bytes()

        captured: dict[str, object] = {}
        report_payload = approved_report_payload(
            investigation_id="inv_placeholder",
            episode_id=episode_id,
            analysis_id=analysis_id,
            dataset_id=dataset_id,
        )
        report_holder: list[_FakeReport] = []
        fake = self._fake_agent(captured, report_payload, report_holder)

        with mock.patch(
            "agents.analysis_adapter.investigate_analysis", new=fake
        ), mock.patch(
            "ml.feature_engineering.analysis.run_deterministic_analysis",
            side_effect=AssertionError("analysis must not be rerun"),
        ), mock.patch(
            "ml.data_processing.investigation.build_investigation_dataset",
            side_effect=AssertionError("ingestion/dataset assembly must not be rerun"),
        ):
            response = self.client.post(
                "/api/v1/investigations",
                json={
                    "analysis_id": analysis_id,
                    "episode_id": episode_id,
                    "investigation_scope": {
                        "region": TEST_REGION,
                        "include_meteorology": True,
                    },
                },
            )

        self.assertEqual(response.status_code, 202, response.text)
        queued_body = response.json()
        investigation_id = queued_body["investigation_id"]
        self.assertTrue(investigation_id.startswith("inv_"))
        self.assertEqual(
            response.headers["location"], f"/api/v1/investigations/{investigation_id}"
        )
        self.assertEqual(queued_body["status"], "queued")
        self.assertEqual(queued_body["analysis_id"], analysis_id)
        self.assertEqual(queued_body["dataset_id"], dataset_id)
        self.assertEqual(queued_body["episode_id"], episode_id)
        self.assertEqual(
            queued_body["investigation_scope"],
            {
                "region": TEST_REGION,
                "include_meteorology": True,
                "include_transport": True,
                "include_fire_evidence": True,
                "include_satellite_evidence": False,
            },
        )
        self.assertIsNone(queued_body["started_at"])
        self.assertIsNone(queued_body["completed_at"])
        self.assertIsNone(queued_body["error"])

        # The fake binds the approved report to the generated investigation ID.
        expected_report = dict(report_payload)
        expected_report["investigation_id"] = investigation_id
        self.assertEqual(captured["job_status_during_run"], "running")
        captured_dataset = captured["dataset"]
        captured_analysis = captured["analysis"]
        captured_kwargs = captured["kwargs"]
        assert captured_dataset is not None and captured_analysis is not None
        assert isinstance(captured_kwargs, dict)
        self.assertEqual(captured_dataset.dataset_id, dataset_id)  # type: ignore[attr-defined]
        self.assertEqual(captured_analysis.analysis_id, analysis_id)  # type: ignore[attr-defined]
        self.assertEqual(captured_kwargs["investigation_id"], investigation_id)
        self.assertEqual(captured_kwargs["episode_id"], episode_id)
        self.assertIs(captured_kwargs["synthetic"], False)
        self.assertEqual(captured_kwargs["config"].max_tokens, 1024)
        self.assertEqual(report_holder[0].modes, ["json"])

        status_response = self.client.get(f"/api/v1/investigations/{investigation_id}")
        self.assertEqual(status_response.status_code, 200)
        status_body = status_response.json()
        self.assertEqual(status_body["status"], "completed")
        self.assertIsNotNone(status_body["started_at"])
        self.assertIsNotNone(status_body["completed_at"])
        self.assertIsNone(status_body["error"])
        self.assertEqual(status_body["investigation_id"], investigation_id)
        self.assertEqual(status_body["analysis_id"], analysis_id)
        self.assertEqual(status_body["episode_id"], episode_id)

        results_response = self.client.get(
            f"/api/v1/investigations/{investigation_id}/results"
        )
        report_response = self.client.get(
            f"/api/v1/investigations/{investigation_id}/report"
        )
        self.assertEqual(results_response.status_code, 200)
        self.assertEqual(report_response.status_code, 200)
        self.assertEqual(results_response.json(), expected_report)
        self.assertEqual(report_response.json(), expected_report)
        for response_text in (results_response.text, report_response.text):
            self.assertNotIn("DO_NOT_EXPOSE_RAW_DRAFT", response_text)
            self.assertNotIn("DO_NOT_EXPOSE_UNVERIFIED_CLAIMS", response_text)
            self.assertNotIn("DO_NOT_EXPOSE_BACKEND_AUDIT", response_text)

        job_file = self.paths.investigation_job_file(investigation_id)
        report_file = self.paths.investigation_report_file(investigation_id)
        self.assertTrue(job_file.is_file())
        self.assertTrue(report_file.is_file())
        persisted_report = json.loads(report_file.read_text(encoding="utf-8"))
        self.assertEqual(persisted_report, expected_report)
        job_text = job_file.read_text(encoding="utf-8")
        self.assertNotIn("DO_NOT_EXPOSE_RAW_DRAFT", job_text)
        self.assertNotIn("DO_NOT_EXPOSE_BACKEND_AUDIT", job_text)
        self.assertEqual(analysis_file.read_bytes(), analysis_bytes_before)
        # Investigation state is kept separate from ingestion jobs.
        self.assertFalse(self.paths.job_file(investigation_id).exists())

    def test_polling_states_and_conflict_errors(self) -> None:
        analysis_body = self._persist_analysis()
        analysis_id = str(analysis_body["analysis_id"])
        dataset_id = str(analysis_body["dataset_id"])
        episode_id = str(analysis_body["episodes"][0]["episode_id"])  # type: ignore[index]

        async def noop_background_task(*args, **kwargs):  # type: ignore[no-untyped-def]
            await asyncio.sleep(0)

        with mock.patch(
            "services.api.app.routers.investigations.run_investigation_job",
            new=noop_background_task,
        ):
            response = self.client.post(
                "/api/v1/investigations",
                json={"analysis_id": analysis_id, "episode_id": episode_id},
            )
        self.assertEqual(response.status_code, 202)
        investigation_id = response.json()["investigation_id"]

        queued = self.client.get(f"/api/v1/investigations/{investigation_id}")
        self.assertEqual(queued.status_code, 200)
        self.assertEqual(queued.json()["status"], "queued")
        for suffix in ("results", "report"):
            conflict = self.client.get(
                f"/api/v1/investigations/{investigation_id}/{suffix}",
                headers={"X-Request-ID": f"req_queued_{suffix}"},
            )
            self.assertEqual(conflict.status_code, 409)
            body = conflict.json()["error"]
            self.assertEqual(body["code"], "INVESTIGATION_NOT_COMPLETE")
            self.assertEqual(body["request_id"], f"req_queued_{suffix}")
            self.assertEqual(body["details"]["status"], "queued")
            self.assertEqual(body["details"]["investigation_id"], investigation_id)

        repository = InvestigationJobRepository(self.paths)
        job = repository.load(investigation_id)
        assert job is not None
        repository.save(
            job.model_copy(
                update={
                    "status": "running",
                    "started_at": utc_now(),
                    "updated_at": utc_now(),
                }
            )
        )
        running = self.client.get(f"/api/v1/investigations/{investigation_id}")
        self.assertEqual(running.status_code, 200)
        self.assertEqual(running.json()["status"], "running")
        for suffix in ("results", "report"):
            conflict = self.client.get(
                f"/api/v1/investigations/{investigation_id}/{suffix}"
            )
            self.assertEqual(conflict.status_code, 409)
            self.assertEqual(
                conflict.json()["error"]["code"], "INVESTIGATION_NOT_COMPLETE"
            )
            self.assertEqual(conflict.json()["error"]["details"]["status"], "running")

        report_payload = approved_report_payload(
            investigation_id=investigation_id,
            episode_id=episode_id,
            analysis_id=analysis_id,
            dataset_id=dataset_id,
        )
        captured: dict[str, object] = {}
        report_holder: list[_FakeReport] = []
        fake = self._fake_agent(captured, report_payload, report_holder)
        with mock.patch(
            "services.api.app.investigation_jobs.investigate_analysis", new=fake
        ):
            asyncio.run(
                run_investigation_job(
                    self.settings, self.paths, investigation_id, "req_manual_run"
                )
            )

        completed = self.client.get(f"/api/v1/investigations/{investigation_id}")
        self.assertEqual(completed.json()["status"], "completed")
        results = self.client.get(f"/api/v1/investigations/{investigation_id}/results")
        report = self.client.get(f"/api/v1/investigations/{investigation_id}/report")
        self.assertEqual(results.status_code, 200)
        self.assertEqual(report.status_code, 200)
        self.assertEqual(results.json(), report_payload)
        self.assertEqual(report.json(), report_payload)

    def test_failed_investigation_persists_error_and_returns_conflict(self) -> None:
        analysis_body = self._persist_analysis()
        analysis_id = str(analysis_body["analysis_id"])
        episode_id = str(analysis_body["episodes"][0]["episode_id"])  # type: ignore[index]

        async def failing_agent(*args, **kwargs):  # type: ignore[no-untyped-def]
            raise RuntimeError("VERY_SECRET_INTERNAL_DETAIL")

        with mock.patch(
            "agents.analysis_adapter.investigate_analysis", new=failing_agent
        ):
            response = self.client.post(
                "/api/v1/investigations",
                json={"analysis_id": analysis_id, "episode_id": episode_id},
                headers={"X-Request-ID": "req_create_failure"},
            )
        self.assertEqual(response.status_code, 202)
        investigation_id = response.json()["investigation_id"]

        status_response = self.client.get(f"/api/v1/investigations/{investigation_id}")
        self.assertEqual(status_response.status_code, 200)
        status_body = status_response.json()
        self.assertEqual(status_body["status"], "failed")
        self.assertIsNotNone(status_body["started_at"])
        self.assertIsNotNone(status_body["completed_at"])
        self.assertEqual(status_body["error"]["code"], "INVESTIGATION_FAILED")
        self.assertEqual(status_body["error"]["request_id"], "req_create_failure")
        self.assertEqual(status_body["error"]["details"], {"reason": "RuntimeError"})
        self.assertNotIn("VERY_SECRET_INTERNAL_DETAIL", status_response.text)

        self.assertFalse(
            self.paths.investigation_report_file(investigation_id).exists()
        )
        for suffix in ("results", "report"):
            conflict = self.client.get(
                f"/api/v1/investigations/{investigation_id}/{suffix}",
                headers={"X-Request-ID": f"req_get_failure_{suffix}"},
            )
            self.assertEqual(conflict.status_code, 409)
            error = conflict.json()["error"]
            self.assertEqual(error["code"], "INVESTIGATION_FAILED")
            self.assertEqual(error["request_id"], f"req_get_failure_{suffix}")
            self.assertEqual(error["details"]["status"], "failed")
            self.assertEqual(error["details"]["error"]["code"], "INVESTIGATION_FAILED")
            self.assertNotIn("VERY_SECRET_INTERNAL_DETAIL", conflict.text)

    def test_non_completed_report_never_completes_job_or_saves_report(self) -> None:
        analysis_body = self._persist_analysis()
        analysis_id = str(analysis_body["analysis_id"])
        episode_id = str(analysis_body["episodes"][0]["episode_id"])  # type: ignore[index]
        for execution_status, verification_status in (
            ("incomplete", "passed"),
            ("failed", "passed"),
            ("blocked", "passed"),
            ("cancelled", "passed"),
            ("completed", "failed"),
        ):
            with self.subTest(
                execution_status=execution_status,
                verification_status=verification_status,
            ):

                async def not_completed_agent(
                    dataset, analysis, **kwargs
                ):  # type: ignore[no-untyped-def]
                    payload = approved_report_payload(
                        investigation_id=kwargs["investigation_id"],
                        episode_id=kwargs["episode_id"],
                        analysis_id=analysis.analysis_id,
                        dataset_id=dataset.dataset_id,
                    )
                    payload["execution_status"] = execution_status
                    payload["verification"]["status"] = verification_status  # type: ignore[index]
                    return SimpleNamespace(
                        report=_FakeReport(payload),
                        draft={"raw_draft": "DO_NOT_EXPOSE_RAW_DRAFT"},
                        verification={
                            "raw_verification": "DO_NOT_EXPOSE_UNVERIFIED_CLAIMS"
                        },
                        backend_audit={"raw_audit": "DO_NOT_EXPOSE_BACKEND_AUDIT"},
                    )

                with mock.patch(
                    "agents.analysis_adapter.investigate_analysis",
                    new=not_completed_agent,
                ):
                    response = self.client.post(
                        "/api/v1/investigations",
                        json={"analysis_id": analysis_id, "episode_id": episode_id},
                        headers={"X-Request-ID": "req_not_completed"},
                    )
                self.assertEqual(response.status_code, 202, response.text)
                investigation_id = response.json()["investigation_id"]
                status_response = self.client.get(
                    f"/api/v1/investigations/{investigation_id}"
                )
                self.assertEqual(status_response.status_code, 200)
                status_body = status_response.json()
                self.assertEqual(status_body["status"], "failed")
                self.assertEqual(
                    status_body["error"]["code"], "INVESTIGATION_FAILED"
                )
                self.assertEqual(
                    status_body["error"]["details"],
                    {"reason": "investigation_not_completed"},
                )
                self.assertFalse(
                    self.paths.investigation_report_file(investigation_id).exists()
                )
                for suffix in ("results", "report"):
                    conflict = self.client.get(
                        f"/api/v1/investigations/{investigation_id}/{suffix}"
                    )
                    self.assertEqual(conflict.status_code, 409)
                    error = conflict.json()["error"]
                    self.assertEqual(error["code"], "INVESTIGATION_FAILED")
                    self.assertEqual(error["details"]["status"], "failed")
                    for text in (status_response.text, conflict.text):
                        for marker in (
                            "DO_NOT_EXPOSE",
                            "Synthetic approved report",
                            "Synthetic limitation",
                        ):
                            self.assertNotIn(marker, text)

    def test_validation_unknown_ids_and_invalid_episode_analysis_pairing(self) -> None:
        missing = self.client.post("/api/v1/investigations", json={})
        self.assertEqual(missing.status_code, 422)
        self.assertEqual(missing.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertIn("request_id", missing.json()["error"])

        analysis_body = self._persist_analysis()
        analysis_id = str(analysis_body["analysis_id"])
        episode_id = str(analysis_body["episodes"][0]["episode_id"])  # type: ignore[index]

        missing_episode = self.client.post(
            "/api/v1/investigations", json={"analysis_id": analysis_id}
        )
        self.assertEqual(missing_episode.status_code, 422)
        self.assertEqual(missing_episode.json()["error"]["code"], "VALIDATION_ERROR")

        unexpected = self.client.post(
            "/api/v1/investigations",
            json={
                "analysis_id": analysis_id,
                "episode_id": episode_id,
                "unknown_field": True,
            },
        )
        self.assertEqual(unexpected.status_code, 422)

        unknown_analysis = self.client.post(
            "/api/v1/investigations",
            json={"analysis_id": "analysis_missing", "episode_id": episode_id},
        )
        self.assertEqual(unknown_analysis.status_code, 404)
        self.assertEqual(unknown_analysis.json()["error"]["code"], "NOT_FOUND")

        unknown_episode = self.client.post(
            "/api/v1/investigations",
            json={"analysis_id": analysis_id, "episode_id": "episode_missing"},
        )
        self.assertEqual(unknown_episode.status_code, 422)
        error = unknown_episode.json()["error"]
        self.assertEqual(error["code"], "VALIDATION_ERROR")
        self.assertIn(episode_id, error["details"]["available_episode_ids"])

        # A second persisted analysis has a distinct episode ID.
        other_body = self._persist_analysis(
            config={"pm25_episode_threshold_ugm3": 70.0, "min_affected_stations": 2}
        )
        other_analysis_id = str(other_body["analysis_id"])
        other_episode_id = str(other_body["episodes"][0]["episode_id"])  # type: ignore[index]
        self.assertNotEqual(other_episode_id, episode_id)
        crossed = self.client.post(
            "/api/v1/investigations",
            json={"analysis_id": analysis_id, "episode_id": other_episode_id},
        )
        self.assertEqual(crossed.status_code, 422)
        self.assertEqual(crossed.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(crossed.json()["error"]["details"]["analysis_id"], analysis_id)
        self.assertEqual(
            crossed.json()["error"]["details"]["available_episode_ids"], [episode_id]
        )
        self.assertTrue(
            self.paths.analysis_file(other_analysis_id).is_file(),
        )

        for path in (
            "/api/v1/investigations/inv_missing",
            "/api/v1/investigations/inv_missing/results",
            "/api/v1/investigations/inv_missing/report",
            "/api/v1/investigations/..%2Fescape",
        ):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 404, path)
            self.assertEqual(response.json()["error"]["code"], "NOT_FOUND")
            self.assertIn("request_id", response.json()["error"])

    def test_missing_persisted_dataset_returns_data_unavailable(self) -> None:
        analysis_body = self._persist_analysis()
        analysis_id = str(analysis_body["analysis_id"])
        dataset_id = str(analysis_body["dataset_id"])
        episode_id = str(analysis_body["episodes"][0]["episode_id"])  # type: ignore[index]
        self.paths.investigation_dataset_file(dataset_id).unlink()

        response = self.client.post(
            "/api/v1/investigations",
            json={"analysis_id": analysis_id, "episode_id": episode_id},
        )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "DATA_UNAVAILABLE")
        self.assertEqual(response.json()["error"]["details"]["dataset_id"], dataset_id)

    def test_persistence_across_app_instances_and_durable_job_records(self) -> None:
        analysis_body = self._persist_analysis()
        analysis_id = str(analysis_body["analysis_id"])
        dataset_id = str(analysis_body["dataset_id"])
        episode_id = str(analysis_body["episodes"][0]["episode_id"])  # type: ignore[index]

        captured: dict[str, object] = {}
        report_holder: list[_FakeReport] = []
        report_payload = approved_report_payload(
            investigation_id="inv_placeholder",
            episode_id=episode_id,
            analysis_id=analysis_id,
            dataset_id=dataset_id,
        )
        fake = self._fake_agent(captured, report_payload, report_holder)
        with mock.patch(
            "agents.analysis_adapter.investigate_analysis", new=fake
        ):
            response = self.client.post(
                "/api/v1/investigations",
                json={"analysis_id": analysis_id, "episode_id": episode_id},
            )
        self.assertEqual(response.status_code, 202)
        investigation_id = response.json()["investigation_id"]
        expected_report = dict(report_payload)
        expected_report["investigation_id"] = investigation_id

        # Persisted state survives a new application instance reading the data root.
        self.client.close()
        second_app = create_app(make_settings(self.paths))
        with TestClient(second_app) as second_client:
            status_response = second_client.get(
                f"/api/v1/investigations/{investigation_id}"
            )
            self.assertEqual(status_response.status_code, 200)
            self.assertEqual(status_response.json()["status"], "completed")
            self.assertEqual(
                status_response.json()["analysis_id"], analysis_id
            )
            self.assertEqual(
                second_client.get(
                    f"/api/v1/investigations/{investigation_id}/report"
                ).json(),
                expected_report,
            )
            self.assertEqual(
                second_client.get(
                    f"/api/v1/investigations/{investigation_id}/results"
                ).json(),
                expected_report,
            )
        self.client = TestClient(self.app)

    def test_investigation_job_model_is_separate_from_ingestion_job(self) -> None:
        # Guard against accidental reuse of the ingestion job schema/path.
        job = InvestigationJob(
            investigation_id="inv_synthetic_separate",
            analysis_id="analysis_synthetic",
            dataset_id="dataset_synthetic",
            episode_id="episode_synthetic",
            status="queued",
            created_at=utc_now(),
            updated_at=utc_now(),
        )
        repository = InvestigationJobRepository(self.paths)
        repository.save(job)
        self.assertTrue(self.paths.investigation_job_file(job.investigation_id).is_file())
        self.assertFalse(self.paths.job_file(job.investigation_id).exists())
        loaded = repository.load(job.investigation_id)
        assert loaded is not None
        self.assertEqual(loaded.investigation_id, job.investigation_id)
        self.assertEqual(loaded.status, "queued")
        # The stored payload uses investigation fields, not ingestion job fields.
        payload = json.loads(
            self.paths.investigation_job_file(job.investigation_id).read_text(
                encoding="utf-8"
            )
        )
        self.assertNotIn("job_id", payload)
        self.assertNotIn("job_type", payload)
        self.assertIn("analysis_id", payload)


if __name__ == "__main__":
    unittest.main()
