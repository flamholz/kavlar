"""Ordinary-prose control, not a test of automatic typesetting."""

import json
import os
from pathlib import Path
import re
import sys
import unicodedata
import unittest

from mam_prototype import MAM_REVISION, check_checkout, serialize_stream
from mam_tikkun_slice import CONTROL_ANCHORS, compile_fixed_lines, fixed_lines


TIKKUN_REVISION = "57ba104e8de055cf92d3cf6aa91245bd92b34d60"
TIKKUN_FILE = "src/data/pages/torah/1.json"
ANCHORS = CONTROL_ANCHORS


def control_words(text):
	"""Ignore Hebrew points, cantillation and separators, but retain word boundaries."""
	decomposed = unicodedata.normalize("NFD", text)
	unpointed = ''.join(c for c in decomposed if not unicodedata.combining(c))
	words = [word for word in re.split(r"[\s־׃]+", unpointed.strip()) if word]
	if not words or any(not re.fullmatch(r"[א-ת]+", word) for word in words):
		raise ValueError("Unexpected content in ordinary-prose control: %r" % text)
	return words


def projected_lines(stream):
	"""Select control lines by independently recorded, exclusive token anchors."""
	positions = {}
	for index, token in enumerate(stream):
		address = tuple(token["address"])
		if address in positions:
			raise ValueError("Duplicate projected token address: %r" % (address,))
		positions[address] = index
	try:
		starts = [positions[address] for address in ANCHORS]
	except KeyError as exc:
		raise ValueError("Missing control anchor: %r" % (exc.args[0],)) from exc
	if any(a >= b for a, b in zip(starts, starts[1:])):
		raise ValueError("Control anchors are out of order")
	return [stream[start:end] for start, end in zip(starts, starts[1:])]


class TikkunControlTest(unittest.TestCase):
	def test_control_normalization_preserves_word_boundaries(self):
		self.assertEqual(["ויאמר", "אלהים", "יהי", "אור"],
						 control_words("וַיֹּ֣אמֶר אֱלֹהִ֔ים יְהִ֥י־אֽוֹר׃"))
		with self.assertRaisesRegex(ValueError, "Unexpected content"):
			control_words("אור #(פ)")

	def test_missing_anchors_are_reported(self):
		with self.assertRaisesRegex(ValueError, "Missing control anchor"):
			projected_lines([{"address": list(ANCHORS[0]), "text": "א"}])

	def test_control_addresses_define_exclusive_line_ranges(self):
		stream = [{"address": list(address), "text": "א"} for address in ANCHORS]
		stream.insert(1, {"address": [1, 1, 6, 2], "text": "ב"})
		lines = projected_lines(stream)
		self.assertEqual([["א", "ב"], ["א"], ["א"], ["א"]],
						 [[token["text"] for token in line] for line in lines])

	def test_fixed_lines_reject_unexpected_source_layout_gaps(self):
		from enum import Enum

		class Gap(Enum):
			PETUHAH = "petuhah"
			SETUMAH = "setumah"

		class Token:
			def __init__(self, address, text, before=(), after=()):
				self.address = address
				self.text = text
				self.before = before
				self.after = after

		tokens = [
			Token(ANCHORS[0], "א", (Gap.PETUHAH,)),
			Token((1, 1, 6, 2), "ב", (Gap.SETUMAH,)),
			Token(ANCHORS[1], "ג", (" ",)),
		]
		with self.assertRaisesRegex(ValueError, "Unexpected source layout gap"):
			fixed_lines(tokens, ANCHORS[:2])

	def test_fixed_lines_preserve_source_separators_and_compile(self):
		from enum import Enum

		class Gap(Enum):
			PETUHAH = "petuhah"

		class Token:
			def __init__(self, address, text, before=(), after=()):
				self.address = address
				self.text = text
				self.before = before
				self.after = after

		tokens = [
			Token((1, 1, 1, 1), "א", (Gap.PETUHAH,), ("־",)),
			Token((1, 1, 1, 2), "ב", (), ("׃",)),
			Token((1, 1, 2, 1), "ג"),
			Token((1, 1, 2, 2), "ד", (" ",)),
			Token((1, 1, 2, 3), "ה"),
		]
		lines = fixed_lines(
			tokens,
			((1, 1, 1, 1), (1, 1, 2, 2), (1, 1, 2, 3)),
		)
		self.assertEqual(["א־ב׃ ג", "ד"], lines)
		tex = compile_fixed_lines(lines)
		self.assertIn(r"\begin{document}", tex)
		self.assertIn(r"\end{document}", tex)
		self.assertEqual(2, tex.count(r"\noindent\mbox{"))

	@unittest.skipUnless(
		os.environ.get("KAVLAR_MAM_BASICS") and os.environ.get("KAVLAR_TIKKUN_IO"),
		"Set KAVLAR_MAM_BASICS and KAVLAR_TIKKUN_IO for the pinned control",
	)
	def test_projected_ordinary_prose_matches_tikkun_lines(self):
		mam = check_checkout(Path(os.environ["KAVLAR_MAM_BASICS"]), MAM_REVISION,
							 ["py", "MAM-parsed/plus"])
		tikkun = check_checkout(Path(os.environ["KAVLAR_TIKKUN_IO"]), TIKKUN_REVISION,
								[TIKKUN_FILE])
		sys.path.insert(0, str(mam / "py"))
		try:
			from torah_breaks.projection import read_torah
			streams = read_torah(mam / "MAM-parsed")
		finally:
			sys.path.pop(0)
		control = json.loads((tikkun / TIKKUN_FILE).read_text(encoding="utf-8"))
		self.assertEqual(42, len(control))
		for reading, tokens in streams.items():
			lines = projected_lines(serialize_stream(tokens))
			for line_number, (line, reference) in enumerate(zip(lines, control[7:11]), 8):
				with self.subTest(reading=reading, column=1, line=line_number):
					self.assertFalse(reference["isPetucha"])
					self.assertEqual(1, len(reference["text"]))
					self.assertEqual(1, len(reference["text"][0]))
					expected = control_words(reference["text"][0][0])
					actual = [word for token in line for word in control_words(token["text"])]
					self.assertEqual(expected, actual)
					# The first token follows a petuhah; none of the control
					# lines may contain an internal source-layout gap.
					if line_number == 8:
						self.assertIn({"gap": "petuhah"}, line[0]["before"])
					gaps = [
						part["gap"] for index, token in enumerate(line)
						for location in ("before", "after")
						for part in token[location]
						if isinstance(part, dict)
						and not (line_number == 8 and index == 0 and location == "before")
					]
					self.assertEqual([], gaps)

		# The compiler slice explicitly selects the pointed qere stream and
		# preserves the four reference line assignments in generated LaTeX.
		qere_lines = fixed_lines(streams["qere"])
		tex = compile_fixed_lines(qere_lines)
		self.assertEqual(4, tex.count(r"\noindent\mbox{"))
		rendered = re.findall(r"\\noindent\\mbox\{(.*?)\}\\par", tex)
		self.assertEqual(4, len(rendered))
		for line, reference in zip(rendered, control[7:11], strict=True):
			self.assertEqual(control_words(reference["text"][0][0]),
							 control_words(line))
		self.assertIn("Genesis 1:6-8", tex)


if __name__ == "__main__":
	unittest.main()
