#!/usr/bin/python
# -*- coding: utf-8 -*-

import unittest

from lxml import etree
from os import path
from kavlar import KavlarCompiler
from parse_xml_torah import XmlTorahParser
from torah_model import Perek, TextFragment
from torah_model import Sefer, PasukStart


class XmlTorahParserTest(unittest.TestCase):

	def test_parse_shemot(self):
		fname = '../data/xml_torah/shemot.xml'
		compiler = KavlarCompiler.default_instance()

		parser = XmlTorahParser()
		root = parser.parse_xml_filename(fname)

		tex = compiler.compile_torah_model(root)
		self.assertIn(r'\begin{document}', tex)
		self.assertIn(r'\end{document}', tex)


if __name__ == '__main__':
	unittest.main()
