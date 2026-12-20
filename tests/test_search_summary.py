import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "berlin-job-search" / "scripts"))

from search import SOURCE_FETCHERS, make_job, run_search


class SearchSummaryTests(unittest.TestCase):
    def search(self, rows, **options):
        jobs = [
            make_job("ats", "Engineer", name, "Berlin", "https://example.org/" + name,
                     description=text, remote=remote)
            for name, text, remote in rows
        ]
        with patch.dict(SOURCE_FETCHERS, {"ats": lambda _: (jobs, [])}):
            return run_search({"what": "Engineer", "sources": "ats", "stats": True, **options})

    def test_counts_use_the_returned_sample_including_unknowns(self):
        rows = [
            ("Alpha", "German is required. Salary: 60,000 EUR gross per year.", True),
            ("Alpha", "German is required. Salary: 60,000 EUR gross per year.", True),
            ("Beta", "We are hiring.", None),
            ("Gamma", "No German required.", False),
        ]
        with tempfile.TemporaryDirectory() as folder:
            options = {"limit": 2, "only_new": True, "seen_file": str(Path(folder) / "seen.json")}
            first = self.search(rows, **options)["meta"]["stats"]
            self.assertEqual(first["total"], 2)
            self.assertEqual(first["german"]["required"], 1)
            self.assertEqual(first["german"]["unknown"], 1)
            self.assertEqual(first["salary_disclosed"], 1)
            self.assertEqual(first["remote"], {"yes": 1, "no": 0, "unknown": 1})
            second = self.search(rows, **options)["meta"]["stats"]
            self.assertEqual(second["total"], 1)
            self.assertEqual(second["german"]["not_required"], 1)
            self.assertEqual(self.search(rows, **options)["meta"]["stats"]["total"], 0)

    def test_minimum_uses_confirmed_gross_lower_bound_not_advertised_ceiling(self):
        rows = [
            ("Floor", "Annual gross salary: EUR 55,000 per year.", None),
            ("Range", "Salary: 50,000-80,000 EUR gross per year.", None),
            ("Monthly", "Salary: 5,000 EUR gross per month.", None),
            ("Missing", "Salary negotiable.", None),
            ("Net", "Salary: 65,000 EUR net per year.", None),
            ("Hourly", "Salary: 50 EUR gross per hour.", None),
            ("Foreign", "Salary: 80,000 USD gross per year.", None),
        ]
        strict = self.search(rows, min_salary=55000)
        self.assertEqual([job["company"] for job in strict["jobs"]], ["Floor", "Monthly"])
        self.assertEqual(strict["meta"]["stats"]["total"], 2)
        broad = self.search(rows, min_salary=55000, include_unknown_salary=True)
        self.assertEqual([job["company"] for job in broad["jobs"]],
                         ["Floor", "Monthly", "Missing", "Net", "Hourly", "Foreign"])

    def test_invalid_filters_fail_before_fetch(self):
        for opts in ({"min_salary": 0}, {"min_salary": -10}, {"include_unknown_salary": True}):
            with self.subTest(opts=opts), self.assertRaisesRegex(ValueError, "--min-salary"):
                self.search([], **opts)
