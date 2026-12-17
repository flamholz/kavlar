import io
import unittest

from lxml import etree
from bs4 import BeautifulSoup

from kavlar import KavlarCompiler
from parse_mm import MechonMamreParser
from parse_xml_torah import XmlTorahParser
from torah_model import (
	FormattedText, KetivQere, ParashaDelimiter, PasukFragment,
	SourceAnnotation, SourceBreak, Torah,
)


def source_text(fragment):
	"""Reconstruct the content and explicit breaks of a verse."""
	letters = {value: key for key, value in ParashaDelimiter.CODE_MAP.items()}
	parts = []
	for child in fragment.stream:
		if isinstance(child, KetivQere):
			parts.append(child.ketiv + child.separator + '(' + child.qere + ')')
		elif isinstance(child, ParashaDelimiter):
			parts.append('{' + letters[child.kind] + '}')
		elif isinstance(child, SourceBreak):
			parts.append('<br>')
		elif isinstance(child, SourceAnnotation):
			parts.append(child.text)
		else:
			parts.append(child.text)
	return ''.join(parts)


def verse(sefer, chapter, verse_index):
	fragments = [
		child for child in sefer.stream[chapter - 1].stream
		if isinstance(child, PasukFragment)
	]
	return fragments[verse_index - 1]


class IngestionTest(unittest.TestCase):
	def setUp(self):
		self.parser = MechonMamreParser()

	def parse_fixture(self, content):
		html = '<html><body><h1>ספר</h1><p>' + content + '</p></body></html>'
		return self.parser.parse_sefer_file(io.StringIO(html))

	def test_preserves_breaks_annotations_variants_and_inline_whitespace(self):
		sefer = self.parse_fixture(
			'<b>א,א</b> לפני {פ}<br>אחרי '
			'<a href="alternate" title="reading">*</a> '
			'<big>בְּ</big>המשך אֶת־כתיב (קְרִי מִלִּים) סוף'
			'<b>א,ב</b> הבא')
		fragment = verse(sefer, 1, 1)
		self.assertEqual(
			' לפני {פ}<br>אחרי * בְּהמשך אֶת־כתיב (קְרִי מִלִּים) סוף',
			source_text(fragment))
		annotation = next(c for c in fragment.stream if isinstance(c, SourceAnnotation))
		self.assertEqual(('*', 'alternate', 'reading'),
						 (annotation.text, annotation.href, annotation.title))
		self.assertEqual(1, sum(isinstance(c, SourceBreak) for c in fragment.stream))
		self.assertEqual(1, sum(isinstance(c, FormattedText) for c in fragment.stream))
		variant = next(c for c in fragment.stream if isinstance(c, KetivQere))
		self.assertEqual(('כתיב', ' ', 'קְרִי מִלִּים'),
						 (variant.ketiv, variant.separator, variant.qere))
		self.assertEqual(' הבא', source_text(verse(sefer, 1, 2)))

	def test_real_verses_continue_after_internal_break(self):
		genesis = self.parser.parse_sefer_filename('../data/mamre.cantillation/c01.htm')
		numbers = self.parser.parse_sefer_filename('../data/mamre.cantillation/c04.htm')
		deuteronomy = self.parser.parse_sefer_filename('../data/mamre.cantillation/c05.htm')
		self.assertIn('וַיִּֽהְי֥וּ בְנֵֽי־יַעֲקֹ֖ב שְׁנֵ֥ים עָשָֽׂר׃',
					  source_text(verse(genesis, 35, 22)))
		self.assertIn('וַיֹּ֤אמֶר יְהוָה֙ אֶל־מֹשֶׁ֔ה',
					  source_text(verse(numbers, 26, 1)))
		self.assertIn('וַתִּשְׁכַּ֖ח אֵ֥ל מְחֹֽלְלֶֽךָ׃',
					  source_text(verse(deuteronomy, 32, 18)))
		self.assertIsInstance(verse(genesis, 35, 22).stream[1], SourceAnnotation)

	def test_real_written_and_read_forms_are_separate(self):
		genesis = self.parser.parse_sefer_filename('../data/mamre.cantillation/c01.htm')
		fragment = verse(genesis, 8, 17)
		variant = next(c for c in fragment.stream if isinstance(c, KetivQere))
		self.assertEqual(('הוצא', 'הַיְצֵ֣א'), (variant.ketiv, variant.qere))
		self.assertIn('הוצא (הַיְצֵ֣א)', source_text(fragment))

	def test_full_corpus_round_trips_new_xml_without_losing_source(self):
		filenames = ['../data/mamre.cantillation/c0%d.htm' % i for i in range(1, 6)]
		torah = self.parser.parse_torah_filenames(filenames)
		xml = etree.tostring(torah.to_xml_elt(), encoding='utf-8', pretty_print=True)
		restored = XmlTorahParser().parse_xml_file(io.BytesIO(xml))
		self.assertEqual(xml, etree.tostring(
			restored.to_xml_elt(), encoding='utf-8', pretty_print=True))
		self.assertEqual(source_text(verse(torah.stream[0], 35, 22)),
						 source_text(verse(restored.stream[0], 35, 22)))

	def test_full_corpus_verse_contents_match_source(self):
		for i in range(1, 6):
			filename = '../data/mamre.cantillation/c0%d.htm' % i
			with open(filename, encoding='utf-8') as f:
				html = BeautifulSoup(f, 'lxml')
			sefer = self.parser.parse_sefer_filename(filename)
			fragments = [
				child for chapter in sefer.stream for child in chapter.stream
				if isinstance(child, PasukFragment)
			]
			markers = html.find_all('b')
			self.assertEqual(len(markers), len(fragments))
			for marker, fragment in zip(markers, fragments):
				parts = []
				for sibling in marker.next_siblings:
					if sibling.name == 'b':
						break
					if sibling.name == 'br':
						parts.append('<br>')
					elif sibling.name:
						parts.append(sibling.get_text())
					else:
						parts.append(str(sibling))
				with self.subTest(book=i, verse=marker.get_text()):
					self.assertEqual(''.join(parts), source_text(fragment))

	def test_variant_cannot_be_silently_rendered_as_scroll_text(self):
		sefer = self.parse_fixture('<b>א,א</b> כתיב (קְרִי)')
		torah = Torah()
		torah.append_to_stream(sefer)
		with self.assertRaisesRegex(ValueError, 'Ketiv/qere selection'):
			KavlarCompiler.default_instance().compile_torah_model(torah)

	def test_source_line_whitespace_does_not_create_tex_paragraphs(self):
		for ending in ('\n', ' {פ}<br>\n'):
			with self.subTest(ending=ending):
				sefer = self.parse_fixture('<b>א,א</b> אחד' + ending +
										   '<b>א,ב</b> שני')
				tex = sefer.stream[0].to_tex(KavlarCompiler.default_instance().config)
				self.assertNotRegex(tex, r'\n[ \t]*\n')

	def test_unrecognized_source_markup_and_variants_fail_with_location(self):
		for content in (
			'<span>טקסט</span>',
			'<a href="text" title="reading">טקסט</a>',
			'<big>טקסט {פ}</big>',
			'כתיב (unrecognized)',
			'כָּתָב (קְרִי)',
			'טקסט {x}',
			'טקסט {פ',
		):
			with self.subTest(content=content):
				with self.assertRaisesRegex(ValueError, r'sefer_0 \(א,א\)'):
					self.parse_fixture('<b>א,א</b> ' + content)

	def test_unmarked_paragraph_continuation_is_not_discarded(self):
		html = ('<html><body><h1>ספר</h1><p><b>א,א</b> אחד</p>'
				'<p>המשך</p><p><b>א,ב</b> שני</p></body></html>')
		with self.assertRaisesRegex(ValueError, 'does not start with a verse marker'):
			self.parser.parse_sefer_file(io.StringIO(html))


if __name__ == '__main__':
	unittest.main()
