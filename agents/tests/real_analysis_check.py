"""Opt-in real-file test: python -m unittest agents.tests.real_analysis_check -v.

Not collected by routine test_*.py discovery. Fails clearly if files are absent;
never falls back to synthetic data, downloads data, or invokes Ollama.
"""

import os
from unittest import TestCase

from agents.analysis_adapter import adapt_analysis_result
from agents.real_analysis import ANALYSIS, DATASET, load_inputs, reproduce


class RealAnalysisCheck(TestCase):
    def test_supplied_files_and_backend_reproducibility(self):
        dataset, analysis = load_inputs(os.environ.get("AEROTRACE_DATASET", DATASET),
                                        os.environ.get("AEROTRACE_ANALYSIS", ANALYSIS))
        backend = adapt_analysis_result(dataset, analysis)
        self.assertIsNone(backend.context().details["episode_id"])
        self.assertTrue(reproduce(dataset, analysis))
