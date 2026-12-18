import os
from pathlib import Path
import tempfile
import unittest

from mam_prototype import (
	Chapter, build_report, compare_chapters, osis_variant_refs, parse_mam, read_tf,
)


class MamPrototypeTest(unittest.TestCase):
	def test_markers_align_across_chapter_boundaries(self):
		left = {(1, 1): Chapter("אב"), (1, 2): Chapter("גד", [(0, "petuhah", "start")])}
		right = {(1, 1): Chapter("אב", [(2, "petuhah", "end")]), (1, 2): Chapter("גד")}
		result = compare_chapters(left, right)
		self.assertEqual([], result["marker_discrepancies"])
		right[1, 2].markers.append((1, "setumah", "verse"))
		result = compare_chapters(left, right)
		self.assertEqual("verse", result["marker_discrepancies"][0]["reference"])
		self.assertEqual(3, result["marker_discrepancies"][0]["book_letter_offset"])

	def test_excluded_song_boundaries_are_not_compared_as_paragraphs(self):
		left = {(2, 14): Chapter("אב", [(2, "petuhah", None)]),
				(2, 15): Chapter("גד")}
		right = {(2, 14): Chapter("אב"), (2, 15): Chapter("גד", [(1, "setumah", None)])}
		result = compare_chapters(left, right, {(2, 15)})
		self.assertEqual(1, result["skipped_marker_chapters"])
		self.assertEqual([], result["marker_discrepancies"])

	def test_mismatched_books_are_not_speculatively_aligned(self):
		left = {(1, 1): Chapter("אב", [(1, "petuhah", None)])}
		right = {(1, 1): Chapter("אג", [(1, "setumah", None)])}
		result = compare_chapters(left, right)
		self.assertEqual(["Genesis"], result["unequal_letter_books"])
		self.assertEqual([], result["marker_discrepancies"])
		with self.assertRaisesRegex(ValueError, "same set of chapters"):
			compare_chapters(left, {})

	def test_text_fabric_sparse_and_empty_values(self):
		with tempfile.TemporaryDirectory() as temp:
			path = Path(temp) / "feature.tf"
			path.write_text("@node\n@valueType=str\n\nא\n\n4\tב\n6-7\tג\n", encoding="utf-8")
			self.assertEqual({1: "א", 2: "", 4: "ב", 6: "ג", 7: "ג"}, read_tf(path))

	def test_osis_milestone_variants_are_not_confused_with_notes(self):
		xml = '''<osis xmlns="http://www.bibletechnologies.net/2003/OSIS/namespace">
		  <verse osisID="Gen.8.17" sID="Gen.8.17"/>
		  <seg type="x-ketiv">א</seg><seg type="x-qere">ב</seg>
		  <verse eID="Gen.8.17"/>
		  <verse osisID="Gen.8.18" sID="Gen.8.18"/>
		  <note type="variant">A note, not a tagged ketiv/qere pair</note>
		  <verse eID="Gen.8.18"/>
		  <verse osisID="Josh.1.1" sID="Josh.1.1"/>
		  <seg type="x-ketiv">א</seg><verse eID="Josh.1.1"/>
		</osis>'''
		with tempfile.TemporaryDirectory() as temp:
			path = Path(temp) / "mam.xml"
			path.write_text(xml, encoding="utf-8")
			self.assertEqual({(1, 8, 17)}, osis_variant_refs(path))

	def test_projection_keeps_gap_and_verse_positions(self):
		from dataclasses import dataclass
		from enum import Enum
		class Gap(Enum):
			PETUHAH = "petuhah"
		@dataclass
		class Token:
			address: tuple
			text: str
			before: tuple
			after: tuple
		chapters, verses = parse_mam([
			Token((1, 1, 1, 1), "א", (), ()),
			Token((1, 1, 1, 2), "ב", (Gap.PETUHAH,), ()),
		])
		self.assertEqual("אב", chapters[1, 1].text)
		self.assertEqual([(1, "petuhah", "Genesis 1:1")], chapters[1, 1].markers)
		self.assertEqual(["א", "ב"], verses[1, 1, 1])

	@unittest.skipUnless(os.environ.get("KAVLAR_MAM_BASICS") and os.environ.get("KAVLAR_MAM_TF"),
						 "Set KAVLAR_MAM_BASICS and KAVLAR_MAM_TF for corpus integration")
	def test_full_pinned_corpus(self):
		root = Path(__file__).resolve().parents[2]
		report = build_report(Path(os.environ["KAVLAR_MAM_BASICS"]),
							  Path(os.environ["KAVLAR_MAM_TF"]),
							  root / "data/mamre.cantillation")
		self.assertEqual(5844, report["projection"]["mam_verses"])
		self.assertEqual(304801, report["projection"]["hebrew_letters"])
		for source in ("mechon_mamre", "text_fabric"):
			self.assertEqual([], report[source]["unequal_letter_books"])
		self.assertIn("Genesis 14:2", report["text_fabric"]["variant_feature_refs"])
		self.assertNotIn("Genesis 14:2", report["mechon_mamre"]["explicit_variant_refs"])
		discrepancies = report["mechon_mamre"]["marker_discrepancies"]
		self.assertTrue(any(d["reference"] == "Leviticus 7:28" and d["side"] == "left_only"
							for d in discrepancies))


if __name__ == "__main__":
	unittest.main()
