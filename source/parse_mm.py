#!/usr/bin/python
# -*- coding: utf-8 -*-

"""Parses Mechon Mamre text into a torah model hierarchy.

Note that the Mechon Mamre HTML files are hand-generated. Their conventions
are not consistent between the various filetypes that you download from their
server. This code is tested with the "Hebrew with cantillation marks" files,
which were downloaded on 09/20/2016 and are checked into
	../data/mamre.cantillation/
"""

import re
import torah_model

from bs4 import BeautifulSoup, NavigableString
from bs4.element import Comment


class MechonMamreParser(object):
	
	def __init__(self):
		pass

	PARASHA_PATTERN = re.compile(r'({.})')
	VARIANT_PATTERN = re.compile(
		r'(?<![\u0591-\u05bd\u05bf-\u05f4\u200c\u200d])'
		r'([א-ת]+)([ \t]+)\(([\u0591-\u05f4\u200c\u200d ]+)\)')

	@classmethod
	def split_on_variants(cls, text):
		"""Preserve the source's unpointed written form and reading."""
		ret = []
		start = 0
		for match in cls.VARIANT_PATTERN.finditer(text):
			plain = text[start:match.start()]
			if '(' in plain or ')' in plain:
				raise ValueError("Unrecognized parenthesized source text: %r" % text)
			if plain:
				ret.append(torah_model.TextFragment(plain))
			ret.append(torah_model.KetivQere(*match.groups()))
			start = match.end()
		plain = text[start:]
		if '(' in plain or ')' in plain:
			raise ValueError("Unrecognized parenthesized source text: %r" % text)
		if plain:
			ret.append(torah_model.TextFragment(plain))
		return ret

	@classmethod
	def split_on_parsha_delimiter(cls, text):
		"""Returns a list of TextFragments and ParashaDelimiters.

		"""
		ms = re.split(cls.PARASHA_PATTERN, text)
		ret = []
		for sub_s in ms:
			if cls.PARASHA_PATTERN.fullmatch(sub_s):
				delim = sub_s.strip('{}')
				try:
					pdelim = torah_model.ParashaDelimiter.from_letter_code(delim)
				except KeyError as exc:
					raise ValueError("Unknown paragraph delimiter: %s" % sub_s) from exc
				ret.append(pdelim)
			elif sub_s:
				if '{' in sub_s or '}' in sub_s:
					raise ValueError("Malformed paragraph delimiter: %r" % sub_s)
				ret.extend(cls.split_on_variants(sub_s))
		return ret

	@staticmethod
	def get_tag_name(node):
		"""Given a generic BeautifulSoup node, returns the tag name."""
		if getattr(node, 'name', None):
			return node.name.lower()
		return None

	def parse_sefer_filename(self, fname, sefer_idx=0):
		"""Parses the Mechon Mamre file pointed to by f.

		Args:
			fname: path to Mechon Mamre file.
		"""
		with open(fname, 'r', encoding='utf-8') as f:
			return self.parse_sefer_file(f, sefer_idx)

	def parse_sefer_file(self, f, sefer_idx=0):
		"""Parses the Mechon Mamre sefer file pointed to by f.

		Args:
			f: file handle to Mechon Mamre file.
		"""

		parsed = BeautifulSoup(f, 'lxml')
		if parsed.body is None:
			raise ValueError("Source has no HTML body")
		body = [
			child for child in parsed.body.children
			if not (isinstance(child, NavigableString)
					and not isinstance(child, Comment) and not str(child).strip())
		]
		if (not body or body[0].name != 'h1' or
				any(child.name != 'p' for child in body[1:])):
			raise ValueError("Unrecognized book-page body structure")
		for paragraph in body[1:]:
			children = [
				child for child in paragraph.children
				if not (isinstance(child, NavigableString)
						and not isinstance(child, Comment) and not str(child).strip())
			]
			if paragraph.attrs or not children or children[0].name != 'b':
				raise ValueError("Source paragraph does not start with a verse marker")
		sefer_id = 'sefer_%d' % sefer_idx
		sefer = torah_model.Sefer(body[0].text, sefer_idx, sefer_id)

		perek_idx = -1
		pasuk_idx = -1
		current_perek = None
		perek_pasuk_children = parsed.find_all(name='b')
		if not perek_pasuk_children:
			raise ValueError("Source has no verse markers")

		for i, pp in enumerate(perek_pasuk_children):
			if (pp.parent.name != 'p' or pp.attrs or len(pp.contents) != 1
					or not isinstance(pp.contents[0], NavigableString)):
				raise ValueError("Unrecognized verse marker: %s" % pp)
			perek_str, pasuk_str = pp.text.split(',')

			# May need to open a new perek.
			if (current_perek is None or
				current_perek.perek != perek_str):
				perek_idx += 1
				pasuk_idx = -1  # Reset pasuk counter
				perek_id = 'perek_%d:%d' % (sefer_idx, perek_idx)
				current_perek = torah_model.Perek(
					perek_str, perek_idx, perek_id)
				sefer.append_to_stream(current_perek)

			# Mark the start of a new pasuk.
			pasuk_idx += 1
			pasuk_id = 'pasuk_%d:%d:%d' % (sefer_idx, perek_idx, pasuk_idx)
			# TODO: how do we handle the case the petuha/setumah
			# come in the middle of a pasuk?
			current_pasuk = torah_model.PasukStart(
				pasuk_str, pasuk_idx, pasuk_id)
			current_perek.append_to_stream(current_pasuk)

			# A <br> can occur inside a verse; only the next verse ends it.
			sib = pp.next_sibling
			current_pasuk_fragment = torah_model.PasukFragment(pasuk_id)
			while sib:
				tag_name = self.get_tag_name(sib)
				if tag_name == 'b':
					break
				try:
					if isinstance(sib, Comment):
						raise ValueError("Unexpected HTML comment in verse")
					elif isinstance(sib, NavigableString):
						children = self.split_on_parsha_delimiter(str(sib))
					elif tag_name == 'br' and not sib.attrs:
						children = [torah_model.SourceBreak()]
					elif tag_name in ('big', 'small') and not sib.attrs:
						if len(sib.contents) != 1 or not isinstance(sib.contents[0], NavigableString):
							raise ValueError("Unexpected nested formatting")
						if any(c in sib.text for c in '{}()'):
							raise ValueError("Unexpected annotation inside formatting")
						children = [torah_model.FormattedText.from_tag_name(
							sib.text, tag_name)]
					elif (tag_name == 'a' and set(sib.attrs) == {'href', 'title'}
						  and sib.text == '*' and len(sib.contents) == 1
						  and isinstance(sib.contents[0], NavigableString)):
						children = [torah_model.SourceAnnotation(
							sib.text, sib['href'], sib['title'])]
					else:
						raise ValueError("Unrecognized source markup: %s" % sib)
				except ValueError as exc:
					raise ValueError("%s (%s,%s): %s" %
									 (sefer_id, perek_str, pasuk_str, exc)) from exc
				for child in children:
					current_pasuk_fragment.append_to_stream(child)

				# Move to next sibling
				sib = sib.next_sibling
			current_perek.append_to_stream(current_pasuk_fragment)

		return sefer

	def parse_torah_files(self, fs):
		"""Parses a list of Sefer files into a Torah object."""
		t = torah_model.Torah()
		for i, f in enumerate(fs):
			sefer = self.parse_sefer_file(f, sefer_idx=i)
			t.append_to_stream(sefer)
		return t

	def parse_torah_filenames(self, fnames):
		"""Parses a list of Sefer files into a Torah object."""
		t = torah_model.Torah()
		for i, fname in enumerate(fnames):
			sefer = self.parse_sefer_filename(fname, sefer_idx=i)
			t.append_to_stream(sefer)
		return t


