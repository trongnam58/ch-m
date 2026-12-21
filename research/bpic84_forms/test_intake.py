"""Round 01 importer checks with invented labels only."""

import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from research.bpic84_forms import intake as forms


def fake_synthetic():
    return re.sub(
        r"(?m)^(\[\d\d\] R\d\d [A-D] \| ).*$",
        r"\g<1>KQ T | Rà soát B0 | Căn cứ 5(1) | Công bố S | ID -",
        forms.SYN.read_text(encoding="utf-8"),
    ).encode("utf-8")


class TestIntake(unittest.TestCase):
    def test_alias_and_minimal_sets(self):
        self.assertEqual(
            forms.proofs("C,A / B,A", set("ABC"), True), [["A", "B"], ["A", "C"]]
        )
        for ids in ["X", "A,A", "A,B/B,A", "A/A,B", "A,", "-", ""]:
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                forms.proofs(ids, set("ABC"), True)

    def test_shifted_or_incomplete(self):
        src = forms.SYN.read_bytes()
        filled = fake_synthetic()
        for bad in (
            filled.replace(b"[24]", b"[21]"),
            filled.replace(b"O_Create Offer", b"O_Create Other"),
            filled.replace(b"KQ T", b"KQ ?"),
            src,
        ):
            with self.assertRaises(ValueError):
                forms.answers(src, bad)

    def test_question_then_world(self):
        src = forms.SYN.read_bytes()
        filled = b"\xef\xbb\xbf" + fake_synthetic().replace(b"\n", b"\r\n")
        fields = forms.answers(src, filled)
        fields["19"][0] = "K"
        fields["24"][0] = "M"
        last = forms.import_synthetic(src, fields)[-1]["worlds"]
        self.assertEqual(last[2]["expected"][0]["status"], "INACTIVE")
        self.assertEqual(last[3]["expected"][1]["status"], "CONFLICT")
        fields["01"][-2:] = ["E", "T3"]
        with self.assertRaises(ValueError):
            forms.import_synthetic(src, fields)

    def test_real_uses_only_supplied_fields(self):
        template = (
            "\n".join(
                f"H{i:02d}  |  R20  |  Test  |  2/3 dòng\n"
                "  E01 [+]  data\n  E02 [-]  data\n"
                f"[H{i:02d}]  KQ ___  |  ID nội bộ ___  |  Gửi ___  |  ID gửi ___"
                for i in range(1, 25)
            )
            + "\n"
            + "\n".join(f"H{i:02d} {i:016x}" for i in range(1, 25))
        ).encode()
        filled = re.sub(
            rb"___(.*?)___(.*?)___(.*?)___", rb"D\g<1>E01\g<2>E\g<3>=", template
        )
        fields = forms.answers(template, filled)
        row = forms.import_real(template, fields)[0]
        self.assertEqual(row["proofs"], [["E01"]])
        self.assertNotIn("follow_up", row)
        fields["H01"][1] = "E02"
        with self.assertRaises(ValueError):
            forms.import_real(template, fields)

    def test_do_not_write_partial_input(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / forms.SYN.name).write_bytes(fake_synthetic())
            with self.assertRaises(FileNotFoundError):
                forms.run(root, root / "out")
            self.assertFalse((root / "out").exists())
