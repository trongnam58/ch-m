import tempfile
import unittest
from pathlib import Path

import pandas as pd
from src.preprocessing.extract_process_schema import extract_bpic2017_schema


class TestExtractProcessSchema(unittest.TestCase):
    def setUp(self) -> None:
        self.project_root = Path(__file__).resolve().parents[1]
        self.xes_path = self.project_root / "datasets" / "BPI Challenge 2017.xes"
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output_path = Path(tmp.name) / "process_schema.json"
        self.cache_path = Path(tmp.name) / "events.parquet"
        dev = self.project_root / "results/loan/qa_v2_dev/dev.parquet"
        if dev.is_file():
            # Use the 125 public cases and never write a cache into the source folder.
            self.cache_path = dev
        elif not self.xes_path.is_file():
            self.skipTest("BPIC2017 dev Parquet and optional XES fixture unavailable")

    def test_schema_structure_and_domains(self) -> None:
        schema = extract_bpic2017_schema(
            self.xes_path,
            self.output_path,
            parquet_cache_path=self.cache_path,
        )
        self.assertTrue(self.output_path.exists())
        self.assertEqual(
            schema["dataset"], "BPI Challenge 2017 (Consumer Loan Process)"
        )

        # Kiểm tra 3 phân hệ hoạt động chính: Application, Offer, Workflow
        origins = schema["activities_by_origin"]
        self.assertIn("Application", origins)
        self.assertIn("Offer", origins)
        self.assertIn("Workflow", origins)

        # Kiểm tra một số hoạt động tiêu biểu
        self.assertIn("A_Create Application", origins["Application"])
        self.assertIn("O_Create Offer", origins["Offer"])
        self.assertIn("W_Validate application", origins["Workflow"])

        # Kiểm tra các thuộc tính mức Case và mức Event
        self.assertIn("case:RequestedAmount", schema["case_attributes"])
        self.assertIn("case:LoanGoal", schema["case_attributes"])
        self.assertIn("OfferedAmount", schema["event_attributes"])
        self.assertIn("CreditScore", schema["event_attributes"])
        self.assertIn("time:timestamp", schema["event_attributes"])
        self.assertEqual(
            schema["event_attributes"]["time:timestamp"]["type"], "Timestamp"
        )

        # Kiểm tra DFG transitions
        # The dev sample may have no pair above the production threshold of 500.
        df = pd.read_parquet(self.cache_path)
        df = df.sort_values(["case:concept:name", "time:timestamp"], kind="stable")
        nxt = df.groupby("case:concept:name")["concept:name"].shift(-1)
        counts = df.groupby([df["concept:name"], nxt.rename("next")]).size()
        expected = {
            (a, b): int(n) for (a, b), n in counts.items() if a != b and n >= 500
        }
        got = {(x["from"], x["to"]): x["count"] for x in schema["frequent_transitions"]}
        self.assertEqual(len(got), min(len(expected), 30))
        self.assertEqual(
            sorted(got.values(), reverse=True),
            sorted(expected.values(), reverse=True)[:30],
        )
        for pair, count in got.items():
            self.assertEqual(count, expected[pair])
        self.assertLessEqual(len(schema["frequent_transitions"]), 30)

    def test_transition_frequency_boundary(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            rows = [
                (
                    f"case-{n}",
                    activity,
                    "Application",
                    pd.Timestamp("2016-01-01", tz="UTC") + pd.Timedelta(seconds=i),
                )
                for n in range(500)
                for i, activity in enumerate(("A", "B", "C") if n < 499 else ("A", "B"))
            ]
            cache = Path(tmp) / "counts.parquet"
            pd.DataFrame(
                rows,
                columns=[
                    "case:concept:name",
                    "concept:name",
                    "EventOrigin",
                    "time:timestamp",
                ],
            ).to_parquet(cache)
            schema = extract_bpic2017_schema(
                self.xes_path, self.output_path, parquet_cache_path=cache
            )
            self.assertEqual(
                schema["frequent_transitions"], [{"from": "A", "to": "B", "count": 500}]
            )


class TestParquetCacheWrite(unittest.TestCase):
    """A failed cache write must not leave a partial file that later reads as a valid cache."""

    def test_failed_write_leaves_no_cache_file(self) -> None:
        from unittest import mock

        from src.preprocessing import extract_process_schema as eps

        with tempfile.TemporaryDirectory() as tmp:
            xes = Path(tmp) / "log.xes"
            xes.write_text("<log/>", encoding="utf-8")
            cache = Path(tmp) / "cache" / "events.parquet"
            frame = pd.DataFrame({"concept:name": ["A"]})

            def broken_write(self, path, *args, **kwargs):
                Path(path).write_bytes(b"PAR1-partial")
                raise OSError("disk full")

            with mock.patch.object(eps.pm4py, "read_xes", return_value=frame), mock.patch.object(
                pd.DataFrame, "to_parquet", broken_write
            ):
                result = eps.load_bpic2017_dataframe(xes, cache)

            self.assertEqual(list(result["concept:name"]), ["A"])
            self.assertFalse(cache.exists())
            self.assertEqual(list(cache.parent.iterdir()), [])

    def test_successful_write_creates_cache(self) -> None:
        from unittest import mock

        from src.preprocessing import extract_process_schema as eps

        with tempfile.TemporaryDirectory() as tmp:
            xes = Path(tmp) / "log.xes"
            xes.write_text("<log/>", encoding="utf-8")
            cache = Path(tmp) / "events.parquet"
            frame = pd.DataFrame({"concept:name": ["A", "B"]})
            with mock.patch.object(eps.pm4py, "read_xes", return_value=frame):
                eps.load_bpic2017_dataframe(xes, cache)
            self.assertEqual(list(pd.read_parquet(cache)["concept:name"]), ["A", "B"])
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["events.parquet", "log.xes"])


if __name__ == "__main__":
    unittest.main()
