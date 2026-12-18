"""Experimental MAM-to-LaTeX vertical slice for one fixed prose passage."""

from pathlib import Path

import kavlar
import tex_templating
from mam_prototype import serialize_stream
from torah_model import Sefer, Torah


# Genesis 1:6-8, tikkun.io column 1 lines 8-11. The final address is exclusive.
CONTROL_ANCHORS = (
	(1, 1, 6, 1), (1, 1, 6, 9), (1, 1, 7, 6),
	(1, 1, 7, 14), (1, 1, 8, 5),
)


def fixed_lines(tokens, anchors=CONTROL_ANCHORS):
	"""Select and serialize token intervals using explicit exclusive anchors."""
	stream = serialize_stream(tokens)
	positions = {}
	for index, token in enumerate(stream):
		address = tuple(token["address"])
		if address in positions:
			raise ValueError("Duplicate projected token address: %r" % (address,))
		positions[address] = index

	try:
		starts = [positions[tuple(address)] for address in anchors]
	except KeyError as exc:
		raise ValueError("Missing fixed-layout anchor: %r" % (exc.args[0],)) from exc
	if any(start >= end for start, end in zip(starts, starts[1:])):
		raise ValueError("Fixed-layout anchors are out of order")

	lines = []
	for line_index, (start, end) in enumerate(zip(starts, starts[1:])):
		selected = stream[start:end]
		if line_index == 0 and selected[0]["before"] != [{"gap": "petuhah"}]:
			raise ValueError("Expected petuhah before the first control line")

		parts = []
		previous_address = None
		for token_index, token in enumerate(selected):
			for location in ("before", "after"):
				items = token[location]
				initial_petuhah = (
					line_index == 0 and token_index == 0 and
					location == "before" and items == [{"gap": "petuhah"}])
				if any(isinstance(part, dict) for part in items) and not initial_petuhah:
					raise ValueError(
						"Unexpected source layout gap at %r" % (token["address"],))

			address = tuple(token["address"])
			if token_index:
				before = "".join(token["before"])
				if (address[:3] != previous_address[:3] and
						not before and not parts[-1].endswith((" ", "־"))):
					parts.append(" ")
				parts.append(before)
			parts.append(token["text"])
			parts.extend(token["after"])
			previous_address = address

		lines.append("".join(parts))
	return lines


class _FixedLayoutLine:
	def __init__(self, text):
		self.text = text

	def to_tex(self, _config):
		escaped = tex_templating.escape_tex(self.text)
		return r"\noindent\mbox{%s}\par" % escaped + "\n"


def compile_fixed_lines(lines):
	"""Compile fixed lines as a complete experimental LaTeX document."""
	torah = Torah()
	sefer = Sefer("Genesis 1:6-8", 1, "genesis-1-6-8")
	for line in lines:
		sefer.append_to_stream(_FixedLayoutLine(line))
	torah.append_to_stream(sefer)

	config = kavlar.KavlarConfig.default_config()
	config.set(
		"templates", "template_path",
		str(Path(__file__).resolve().parent / "templates"))
	return kavlar.KavlarCompiler(config).compile_torah_model(torah)
