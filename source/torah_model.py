#!/usr/bin/python
# -*- coding: utf-8 -*-

"""Classes describing the object model of a sefer torah or tikkun."""

import re

from lxml import etree


class TeXAble(object):

	def to_tex(self, kavlar_config):
		"""Returns tex code for this element."""
		msg = (
			'%s does not implement to_tex' %
			self.__class__.__name__)
		raise NotImplementedError(msg)


class XmlAble(object):
	"""Interface for items in the hierarchy that can be made to/from XML."""

	def add_to_xml_tree(self, xml_elt):
		"""Append thyself to this container element as appropriate."""
		msg = (
			'%s does not implement add_to_xml_tree' %
			self.__class__.__name__)
		raise NotImplementedError(msg)

	@classmethod
	def from_xml_elt(cls, xml_elt):
		"""Construct thyself from this XML element.

		Should not recurse on the DOM tree!
		"""
		msg = (
			'%s does not implement from_xml_elt' %
			self.__class__.__name__)
		raise NotImplementedError(msg)


class Stream(XmlAble, TeXAble):
	"""Interface for elements well-represented as a stream of children."""

	def append_to_stream(self, elt):
		self.stream.append(elt)

	@property
	def iter_stream(self):
		return iter(self.stream)

	def add_stream_to_xml_tree(self, xml_elt):
		"""Elements in the stream must implement XmlAble."""
		for child in self.iter_stream:
			child.add_to_xml_tree(xml_elt)

	def get_stream_tex(self, kavlar_config):
		"""Returns a list of unicode strings of TeX code."""
		kc = kavlar_config
		return [c.to_tex(kc) for c in self.stream]


class Torah(Stream):
	"""Ordered stream of Sefarim."""
	def __init__(self):
		self.stream = []

	def to_xml_elt(self):
		self_xml = etree.Element(
			self.__class__.__name__)
		self.add_stream_to_xml_tree(self_xml)
		return self_xml

	def add_to_xml_tree(self, xml_elt):
		self_xml = self.to_xml_elt()
		xml_elt.append(self_xml)

	@classmethod
	def from_xml_elt(cls, xml_elt):
		return cls()

	def to_tex(self, kavlar_config):
		# Header and footer handled by caller.
		# As such, no required formatting for Torah elements.
		kc = kavlar_config
		l = self.get_stream_tex(kc)
		return ''.join(l)


class Sefer(Stream):
	"""Which of the books, e.g. Genesis, Exodus etc."""
	def __init__(self, name, sefer_idx, sefer_id):
		"""Initialize.

		Args:
			name: the name of the Sefer (Hebrew).
			sefer_idx: the index of the Sefer in the compilation.
			sefer_id: a unique identifier for this sefer.
		"""
		self.name = name
		self.sefer_idx = sefer_idx
		self.sefer_id = sefer_id
		self.stream = []

	def __unicode__(self):
		return self.name

	def __str__(self):
		return self.name

	def append_to_stream(self, elt):
		self.stream.append(elt)

	def add_to_xml_tree(self, xml_elt):
		self_xml = etree.Element(
			self.__class__.__name__,
			id=self.sefer_id, index=str(self.sefer_idx), name=self.name)
		self.add_stream_to_xml_tree(self_xml)
		xml_elt.append(self_xml)

	@classmethod
	def from_xml_elt(cls, xml_elt):
		attributes = xml_elt.attrib
		sefer_idx = int(attributes["index"])
		sefer_id = attributes["id"]
		sefer_name = attributes["name"]
		return cls(sefer_name, sefer_idx, sefer_id)

	def to_tex(self, kavlar_config):
		kc = kavlar_config
		tex = r"\section{%s}" % self.name + "\n"

		l = [tex]
		l.extend(self.get_stream_tex(kc))
		return ''.join(l)


class Perek(Stream):
	"""A chapter marker. Contains text fragments and various markers."""
	def __init__(self, perek, perek_idx, perek_id):
		"""Initialize.

		Args:
			perek: the Hebrew perek demarcation.
			perek_idx: the index of the perek in the sefer.
			perek_id: a unique identifier for this perek.
		"""
		self.perek = perek
		self.perek_idx = perek_idx
		self.perek_id = perek_id
		self.stream = []

	def __unicode__(self):
		return self.perek

	def __str__(self):
		return self.perek

	def add_to_xml_tree(self, xml_elt):
		self_xml = etree.Element(
			self.__class__.__name__,
			id=self.perek_id, index=str(self.perek_idx), perek=self.perek)
		self.add_stream_to_xml_tree(self_xml)
		xml_elt.append(self_xml)

	@classmethod
	def from_xml_elt(cls, xml_elt):
		attributes = xml_elt.attrib
		perek_idx = int(attributes["index"])
		perek_id = attributes["id"]
		perek = attributes["perek"]
		return cls(perek, perek_idx, perek_id)

	def to_tex(self, kavlar_config):
		# For now the perek is silent.
		kc = kavlar_config
		l = self.get_stream_tex(kc)
		return ''.join(l)


class PasukStart(XmlAble, TeXAble):
	"""Demarcates the start of a new verse."""
	def __init__(self, pasuk, pasuk_idx, pasuk_id):
		"""Initialize.

		Args:
			pasuk: the Hebrew pasuk demarcation.
			pasuk_idx: the index of the pasuk in the perek.
			pasuk_id: a unique identifier for this pasuk.
		"""
		self.pasuk = pasuk
		self.pasuk_idx = pasuk_idx
		self.pasuk_id = pasuk_id

	def __unicode__(self):
		return self.perek

	def __str__(self):
		return self.perek

	def add_to_xml_tree(self, xml_elt):
		self_xml = etree.Element(
			self.__class__.__name__,
			id=self.pasuk_id, index=str(self.pasuk_idx), pasuk=self.pasuk)
		xml_elt.append(self_xml)

	@classmethod
	def from_xml_elt(cls, xml_elt):
		attributes = xml_elt.attrib
		pasuk_idx = int(attributes["index"])
		pasuk_id = attributes["id"]
		pasuk = attributes["pasuk"]
		return cls(pasuk, pasuk_idx, pasuk_id)

	def to_tex(self, kavlar_config):
		# For now the pasuk start is just whitespace.
		return ' '


class PasukFragment(Stream):

	def __init__(self, pasuk_id):
		"""A fragment of a verse.

		Usually contains the whole verse, except in weird scenarios
		where the verse is split by a ParashaDelimiter. Markup may be
		included in the verse text by means of mixing TextFragments
		with FormattedText entities.
		
		Args:
			pasuk_id: the id of the pasuk this fragment belongs to.
		"""
		self.pasuk_id = pasuk_id
		self.stream = []

	def add_to_xml_tree(self, xml_elt):
		self_xml = etree.Element(
			self.__class__.__name__, pasuk_id=self.pasuk_id)
		self.add_stream_to_xml_tree(self_xml)
		xml_elt.append(self_xml)

	@classmethod
	def from_xml_elt(cls, xml_elt):
		attributes = xml_elt.attrib
		pasuk_id = attributes["pasuk_id"]
		return cls(pasuk_id)

	def to_tex(self, kavlar_config):
		# For now the pasuk is silent.
		kc = kavlar_config
		l = self.get_stream_tex(kc)
		return ''.join(l)


class TextFragment(XmlAble, TeXAble):
	"""A fragment of text contained within a sefer."""

	def __init__(self, text):
		"""A fragment of a verse.

		Usually contains the whole verse, except in scenarios where
		there is some markup inside the verse for formatting, e.g.
		large and small letters.
		
		Args:
			text: the Hebrew text of the the verse fragment.
				May not include markup. It will be escaped.
		"""
		self.text = text

	def __unicode__(self):
		return self.text

	def __str__(self):
		return self.text

	def add_to_xml_tree(self, xml_elt):
		self_xml = etree.Element(self.__class__.__name__)
		self_xml.text = self.text
		xml_elt.append(self_xml)

	@classmethod
	def from_xml_elt(cls, xml_elt):
		text = xml_elt.text
		return cls(text)

	def to_tex(self, kavlar_config):
		return re.sub(r'[\t\r\n ]+', ' ', self.text)


class FormattedText(TextFragment):
	BIG = -1
	SMALL = -2

	CODE_NAMES = {
		BIG: "Big",
		SMALL: "Small"
	}
	NAME_CODES = dict((n, c) for c, n in CODE_NAMES.items())

	def __init__(self, text, kind=None):
		super(FormattedText, self).__init__(text)
		assert kind in self.CODE_NAMES
		self.kind = kind

	@property
	def xml_name(self):
		return self.CODE_NAMES[self.kind]

	def add_to_xml_tree(self, xml_elt):
		self_xml = etree.Element(self.xml_name)
		self_xml.text = self.text
		xml_elt.append(self_xml)

	@classmethod
	def from_xml_elt(cls, xml_elt):
		tag = xml_elt.tag
		kind = cls.NAME_CODES[tag]
		return cls(xml_elt.text, kind)

	@classmethod
	def from_tag_name(cls, text, tag_name):
		kind = cls.NAME_CODES.get(tag_name.title())
		if kind is None:
			# Unrecognized formatting, return unformatted instance.
			return TextFragment(text)
		return cls(text, kind)

	def to_tex(self, kavlar_config):
		fmt = r'%s'
		if self.kind == self.BIG:
			fmt = r'{\Large %s}'
		elif self.kind == self.SMALL:
			fmt = r'{\Small %s}'
		return fmt % self.text


class KetivQere(XmlAble, TeXAble):
	"""A source-marked written form and its parenthesized reading."""

	def __init__(self, ketiv, separator, qere):
		self.ketiv = ketiv
		self.separator = separator
		self.qere = qere

	def add_to_xml_tree(self, xml_elt):
		xml_elt.append(etree.Element(
			"KetivQere", ketiv=self.ketiv, separator=self.separator,
			qere=self.qere))

	@classmethod
	def from_xml_elt(cls, xml_elt):
		return cls(xml_elt.attrib["ketiv"], xml_elt.attrib["separator"],
				   xml_elt.attrib["qere"])

	def to_tex(self, kavlar_config):
		raise ValueError("Ketiv/qere selection is not implemented; "
						 "the source text requires editorial review")


class SourceAnnotation(XmlAble, TeXAble):
	"""A source navigation marker, distinct from scripture."""

	def __init__(self, text, href, title):
		self.text = text
		self.href = href
		self.title = title

	def add_to_xml_tree(self, xml_elt):
		xml_elt.append(etree.Element(
			"SourceAnnotation", text=self.text, href=self.href, title=self.title))

	@classmethod
	def from_xml_elt(cls, xml_elt):
		return cls(xml_elt.attrib["text"], xml_elt.attrib["href"],
				   xml_elt.attrib["title"])

	def to_tex(self, kavlar_config):
		return ''


class SourceBreak(XmlAble, TeXAble):
	"""An HTML line break, preserved separately from a paragraph marker."""

	def add_to_xml_tree(self, xml_elt):
		xml_elt.append(etree.Element("SourceBreak"))

	@classmethod
	def from_xml_elt(cls, xml_elt):
		return cls()

	def to_tex(self, kavlar_config):
		return ' '


class ParashaDelimiter(XmlAble, TeXAble):
	PETUHA = -1
	SETUMA = -2
	BOOK_END = -3
	SHIRAH_LINE_BREAK = -4
	CODE_MAP = {
		u"פ": PETUHA,
		u"ס": SETUMA,
		u"ש": BOOK_END,
		u"ר": SHIRAH_LINE_BREAK
	}
	CODE_NAMES = {
		PETUHA: "Petuha",
		SETUMA: "Setumah",
		BOOK_END: "SeferEnd",
		SHIRAH_LINE_BREAK: "ShiratHayamLineBreak"
	}
	NAME_CODES = dict((n, c) for c, n in CODE_NAMES.items())

	def __init__(self, kind=None):
		assert kind in self.CODE_NAMES
		self.kind = kind

	@classmethod
	def from_letter_code(cls, letter_code):
		kind = cls.CODE_MAP[letter_code]
		return ParashaDelimiter(kind)

	def __str__(self):
		return '<%s />' % self.CODE_NAMES[self.kind]

	@property
	def xml_name(self):
		return self.CODE_NAMES[self.kind]

	def add_to_xml_tree(self, xml_elt):
		self_xml = etree.Element(self.xml_name)
		xml_elt.append(self_xml)

	@classmethod
	def from_xml_elt(cls, xml_elt):
		tag = xml_elt.tag
		kind = cls.NAME_CODES[tag]
		return cls(kind)

	def to_tex(self, kavlar_config):
		return r'\\' + "\n"
