"""Rich Message builder — escaping, structure, streaming chunks (pure)."""
from aiogram.types import InputRichMessage

from app.bot.rich import Rich, chunks_from_parts, esc


def test_esc_escapes_html():
    assert esc("<b>&") == "&lt;b&gt;&amp;"
    assert esc(None) == ""


def test_rich_build_structure():
    r = Rich().heading("Title").paragraph("p <x>").list(["a", "b"])
    h = r.build()
    assert "<b>Title</b>" in h
    assert "&lt;x&gt;" in h  # caller content escaped
    assert "<ul><li>a</li><li>b</li></ul>" in h


def test_to_input_uses_html():
    inp = Rich().paragraph("hi").to_input()
    assert isinstance(inp, InputRichMessage)
    assert inp.html and inp.markdown is None


def test_chunks_grow_cumulatively():
    ch = chunks_from_parts(["<b>A</b>", "<ul><li>1</li></ul>", "<i>c</i>"])
    assert ch[0] == "<b>A</b>"
    assert ch[1] == "<b>A</b>\n<ul><li>1</li></ul>"
    assert ch[2].endswith("<i>c</i>")
    assert len(ch) == 3


def test_chunks_empty_returns_blank():
    assert chunks_from_parts([]) == [""]
