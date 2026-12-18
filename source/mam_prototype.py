#!/usr/bin/env python3
"""Experimental MAM Torah projection and source comparison.

This is an audit tool, not a source for the LaTeX compiler.
"""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

from parse_mm import MechonMamreParser
from torah_model import KetivQere, ParashaDelimiter, PasukFragment, TextFragment


MAM_REVISION = "05a0f7355e8f0aeb818df3d21b286fe2c74a21f3"
TF_REVISION = "db38ddc918fd5d6e47a118f24545bd925975a597"
BOOKS = ("Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy")
MAM_FILES = ("A1-Genesis.json", "A2-Exodus.json", "A3-Levit.json",
			 "A4-Numbers.json", "A5-Deuter.json")
TF_FILES = ("oslots", "chapter", "verse", "g_cons_utf8", "trailer_utf8", "kq")
NAMESPACE = "{http://www.bibletechnologies.net/2003/OSIS/namespace}"


def letters(text):
	return ''.join(char for char in text if 'א' <= char <= 'ת')


def sha256(path):
	return hashlib.sha256(path.read_bytes()).hexdigest()


def check_checkout(path, revision, inputs):
	path = path.resolve()
	def git(*args):
		return subprocess.run(
			["git", "-C", str(path), *args], check=True, text=True,
			stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.strip()
	if git("rev-parse", "HEAD") != revision:
		raise ValueError("Unexpected revision in %s; expected %s" % (path, revision))
	if git("status", "--porcelain", "--untracked-files=all", "--", *inputs):
		raise ValueError("Modified or untracked comparison inputs in %s" % path)
	return path


@dataclass
class Chapter:
	text: str = ""
	# (offset in Hebrew letters, source-specific kind, reference)
	markers: list = field(default_factory=list)


def ref(book, chapter, verse):
	return "%s %d:%d" % (BOOKS[book - 1], chapter, verse)


def parse_mam(tokens):
	"""Project the upstream reader's token streams without claiming losslessness."""
	chapters = {}
	verses = defaultdict(list)
	for token in tokens:
		book, chapter, verse, _ = token.address
		key = (book, chapter)
		ch = chapters.setdefault(key, Chapter())
		for part in token.before:
			if not isinstance(part, str):
				ch.markers.append((len(ch.text), part.value, ref(book, chapter, verse)))
		text = letters(token.text)
		ch.text += text
		verses[book, chapter, verse].append(token.text)
		for part in token.after:
			if not isinstance(part, str):
				ch.markers.append((len(ch.text), part.value, ref(book, chapter, verse)))
	return chapters, verses


def parse_mm(directory):
	chapters, variants = {}, []
	parser = MechonMamreParser()
	for book in range(1, 6):
		sefer = parser.parse_sefer_filename(str(directory / ("c0%d.htm" % book)))
		for chapter, perek in enumerate(sefer.stream, 1):
			ch = chapters[book, chapter] = Chapter()
			verse = 0
			for fragment in perek.stream:
				if not isinstance(fragment, PasukFragment):
					continue
				verse += 1
				for item in fragment.stream:
					if isinstance(item, KetivQere):
						variants.append(ref(book, chapter, verse))
						ch.text += letters(item.ketiv)
					elif isinstance(item, TextFragment):
						ch.text += letters(item.text)
					elif isinstance(item, ParashaDelimiter):
						kinds = {item.PETUHA: "petuhah", item.SETUMA: "setumah"}
						if item.kind in kinds:
							ch.markers.append((len(ch.text), kinds[item.kind],
											   ref(book, chapter, verse)))
	return chapters, variants


def read_tf(path):
	"""Read a Text-Fabric feature, including implicit and explicit node numbers."""
	lines = path.read_text(encoding="utf-8").splitlines()
	try:
		lines = lines[lines.index("") + 1:]
	except ValueError as exc:
		raise ValueError("Missing Text-Fabric header separator: %s" % path) from exc
	result, node = {}, 0
	for line in lines:
		if "\t" in line:
			number, value = line.split("\t", 1)
			if "-" in number:
				start, end = map(int, number.split("-"))
				for current in range(start, end + 1):
					result[current] = value
				node = end
			else:
				node = int(number)
				result[node] = value
		else:
			node += 1
			result[node] = line
	return result


def bounds(value):
	start, _, end = value.partition("-")
	return int(start), int(end or start)


def parse_tf(directory):
	features = {name: read_tf(directory / (name + ".tf")) for name in TF_FILES}
	slots, chapters = features["oslots"], features["chapter"]
	result, variants = {}, set()
	for book in range(1, 6):
		book_start, book_end = bounds(slots[426562 + book])
		for node in range(426602, 427531):
			start, end = bounds(slots[node])
			if not book_start <= start <= book_end:
				continue
			chapter = int(chapters[node])
			ch = result[book, chapter] = Chapter()
			verse_ranges = []
			for verse_node in range(427531, 450733):
				vstart, vend = bounds(slots[verse_node])
				if start <= vstart <= end:
					verse = int(features["verse"][verse_node])
					verse_ranges.append((vstart, vend, verse))
					if any(slot in features["kq"] for slot in range(vstart, vend + 1)):
						variants.add((book, chapter, verse))
			verse_index = 0
			for slot in range(start, end + 1):
				while verse_index + 1 < len(verse_ranges) and slot > verse_ranges[verse_index][1]:
					verse_index += 1
				ch.text += letters(features["g_cons_utf8"].get(slot, ""))
				for char in features["trailer_utf8"].get(slot, ""):
					if char in "פס":
						ch.markers.append((len(ch.text),
										   "petuhah" if char == "פ" else "setumah",
										   ref(book, chapter, verse_ranges[verse_index][2])))
	return result, variants


def osis_variant_refs(path):
	"""Find explicitly tagged variants; MAM-morphhb uses BHS versification."""
	mapping = dict(zip(("Gen", "Exod", "Lev", "Num", "Deut"), range(1, 6)))
	types = {"x-ketiv", "x-qere", "x-ketiv-velo-qere", "x-qere-velo-ketiv"}
	active, found = None, set()
	for event, elt in ET.iterparse(path, events=("start", "end")):
		if event == "start" and elt.tag == NAMESPACE + "verse":
			if elt.get("sID"):
				parts = elt.get("osisID").split(".")
				active = (mapping[parts[0]], int(parts[1]), int(parts[2])) if parts[0] in mapping else None
			elif elt.get("eID"):
				active = None
		elif event == "end" and elt.tag == NAMESPACE + "seg" and active:
			if elt.get("type") in types:
				found.add(active)
		if event == "end":
			elt.clear()
	return found


def compare_chapters(left, right, ignored=None):
	"""Compare equal-letter books, so chapter-boundary markers align correctly."""
	ignored = ignored or set()
	if set(left) != set(right):
		raise ValueError("Sources do not contain the same set of chapters")
	discrepancies, unequal, skipped = [], [], 0
	for book in sorted({key[0] for key in left}):
		keys = sorted(key for key in left if key[0] == book)
		a_text = ''.join(left[key].text for key in keys)
		b_text = ''.join(right[key].text for key in keys)
		if a_text != b_text:
			unequal.append(BOOKS[book - 1])
			continue
		offset, excluded = 0, []
		source_markers = [defaultdict(list), defaultdict(list)]
		for key in keys:
			if key in ignored:
				excluded.append((offset, offset + len(left[key].text)))
				skipped += 1
			for index, source in enumerate((left[key], right[key])):
				for pos, kind, reference in source.markers:
					if kind in ("petuhah", "setumah"):
						source_markers[index][offset + pos, kind].append(reference)
			offset += len(left[key].text)
		for source in source_markers:
			for marker in list(source):
				if any(start <= marker[0] <= end for start, end in excluded):
					del source[marker]
		x, y = (Counter({key: len(refs) for key, refs in source.items()})
				for source in source_markers)
		for side, difference, source in (
				("left_only", x - y, source_markers[0]),
				("right_only", y - x, source_markers[1])):
			for (offset, kind), count in sorted(difference.items()):
				for reference in source[offset, kind][:count]:
					discrepancies.append({
						"book": BOOKS[book - 1], "reference": reference,
						"book_letter_offset": offset, "kind": kind, "side": side,
						"before": a_text[max(0, offset - 12):offset],
						"after": a_text[offset:offset + 12],
					})
	return {"unequal_letter_books": unequal, "skipped_marker_chapters": skipped,
			"marker_discrepancies": discrepancies}


def revision_input(path):
	return {"file": path.name, "sha256": sha256(path)}


def serialize_stream(tokens):
	return [
		{"address": list(t.address), "text": t.text,
		 "before": [p if isinstance(p, str) else {"gap": p.value} for p in t.before],
		 "after": [p if isinstance(p, str) else {"gap": p.value} for p in t.after]}
		for t in tokens
	]


def build_report(mam_path, tf_path, mm_path):
	mam_path = check_checkout(mam_path, MAM_REVISION,
							  ["py", "MAM-parsed/plus", "MAM-morphhb/MAPM.xml"])
	tf_path = check_checkout(tf_path, TF_REVISION, ["tf/1.0"])
	sys.path.insert(0, str(mam_path / "py"))
	try:
		from torah_breaks.projection import read_torah
		streams = read_torah(mam_path / "MAM-parsed")
	finally:
		sys.path.pop(0)
	mam, written = parse_mam(streams["ketiv"])
	_, reading = parse_mam(streams["qere"])
	mm, mm_variants = parse_mm(mm_path)
	tf, tf_variants = parse_tf(tf_path / "tf" / "1.0")
	if set(written) != set(reading):
		raise ValueError("MAM ketiv/qere verse coverage differs")
	reading_diffs = {
		key for key in written
		if letters(''.join(written[key])) != letters(''.join(reading[key]))
	}
	osis_variants = osis_variant_refs(mam_path / "MAM-morphhb" / "MAPM.xml")
	def references(values):
		return [ref(*key) for key in sorted(values)]
	excluded_versification = {(2, 20), (4, 25), (5, 5)}
	tf_comparable = {key for key in tf_variants if key[:2] not in excluded_versification}
	osis_comparable = {key for key in osis_variants if key[:2] not in excluded_versification}
	return {
		"schema": "kavlar-mam-audit-v1",
		"warning": "Experimental projection, not a verified edition or layout.",
		"provenance": {
			"mam_basics_revision": MAM_REVISION,
			"mam_license": "CC BY-SA 4.0; attribute Hebrew Wikisource; see MAM-parsed/LICENSE.md",
			"mam_files": [revision_input(mam_path / "MAM-parsed" / "plus" / f) for f in MAM_FILES],
			"mam_osis": revision_input(mam_path / "MAM-morphhb" / "MAPM.xml"),
			"text_fabric_revision": TF_REVISION,
			"text_fabric_files": [revision_input(tf_path / "tf" / "1.0" / (f + ".tf")) for f in TF_FILES],
			"mechon_mamre_files": [revision_input(mm_path / ("c0%d.htm" % n)) for n in range(1, 6)],
		},
		"projection": {
			"mam_verses": len(written), "ketiv_tokens": len(streams["ketiv"]),
			"qere_tokens": len(streams["qere"]),
			"hebrew_letters": sum(len(ch.text) for ch in mam.values()),
			"mam_gap_counts": dict(sorted(Counter(
				kind for ch in mam.values() for _, kind, _ in ch.markers).items())),
			"streams": {
				reading: serialize_stream(tokens)
				for reading, tokens in streams.items()
			},
		},
		"mechon_mamre": {
			**compare_chapters(mam, mm, {(2, 15), (5, 32)}),
			"explicit_variant_refs": mm_variants,
			"note": "left=MAM; right=Mechon Mamre. Songs excluded from marker comparison; other source markers require review.",
		},
		"text_fabric": {
			**compare_chapters(mam, tf),
			"variant_feature_refs": references(tf_variants),
			"note": "left=MAM parsed-plus; right=Text-Fabric. Text-Fabric trailers may omit layout markers.",
		},
		"variants": {
			"mam_verses_with_different_projected_letters": references(reading_diffs),
			"osis_explicit_variant_refs_bhs_numbering": references(osis_variants),
			"text_fabric_only_excluding_numbering_chapters": references(tf_comparable - osis_comparable),
			"osis_only_excluding_numbering_chapters": references(osis_comparable - tf_comparable),
			"text_fabric_refs_not_explicit_in_mechon_mamre": sorted(
				set(references(tf_comparable)) - set(mm_variants)),
			"mechon_mamre_explicit_refs_not_in_text_fabric": sorted(
				reference for reference in set(mm_variants) - set(references(tf_variants))
				if not reference.startswith(("Exodus 20:", "Numbers 25:", "Deuteronomy 5:"))),
			"note": "Lists are not directly comparable: projections can have same-letter variants, and OSIS uses BHS numbering.",
			"excluded_numbering_chapters": ["Exodus 20", "Numbers 25", "Deuteronomy 5"],
		},
	}


def main():
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--mam-basics", required=True, type=Path)
	parser.add_argument("--text-fabric", required=True, type=Path)
	parser.add_argument("--mechon-mamre", type=Path,
						default=Path(__file__).resolve().parent.parent / "data/mamre.cantillation")
	parser.add_argument("--output", required=True, type=Path)
	args = parser.parse_args()
	report = build_report(args.mam_basics, args.text_fabric, args.mechon_mamre)
	with args.output.open("w", encoding="utf-8") as output:
		json.dump(report, output, ensure_ascii=False, indent=2)
		output.write("\n")


if __name__ == "__main__":
	main()
