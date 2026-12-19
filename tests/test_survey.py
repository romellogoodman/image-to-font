"""Survey and cut on drawn pages: the cases any-image input adds to the foundry's."""

import numpy as np
from PIL import Image, ImageDraw

from foundry.cut import add, cut, label, printed_text, reading_tokens, split_overhang, survey, survey_page
from foundry.face import Face


def _page(draw, size=(900, 400)):
    im = Image.new("L", size, 255)
    draw(ImageDraw.Draw(im))
    return im


def _overhang(d):
    """A hook over a ring: their columns overlap, their ink does not touch."""
    d.rectangle((100, 50, 140, 350), fill=0)        # stem
    d.rectangle((140, 50, 260, 80), fill=0)         # arm reaching right, over the ring
    d.ellipse((200, 150, 400, 350), fill=0)         # ring, starting under the arm
    d.ellipse((250, 200, 350, 300), fill=255)


def test_side_by_side_pieces_are_two_letters():
    rec = survey_page(_page(_overhang), min_line_height=100)
    assert len(rec["lines"]) == 1
    boxes = rec["lines"][0]["letters"]
    assert len(boxes) == 2
    assert boxes[0]["x"] + boxes[0]["w"] > boxes[1]["x"]          # the boxes overlap, as the letters do


def test_stacked_pieces_stay_one_letter():
    def dotted(d):
        d.rectangle((100, 150, 140, 350), fill=0)
        d.ellipse((95, 60, 145, 110), fill=0)                      # the dot of an i
    rec = survey_page(_page(dotted), min_line_height=100)
    assert len(rec["lines"][0]["letters"]) == 1


def test_a_speck_does_not_split_a_letter():
    sub = np.zeros((200, 200), dtype=bool)
    sub[20:180, 20:120] = True
    sub[100:103, 150:153] = True
    assert split_overhang(sub, 0, 12) == [(0, 200)]


def test_a_chip_beside_a_letter_does_not_split_it():
    """The worn arm of a T: a piece broken off the side, far smaller than the letter."""
    sub = np.zeros((200, 200), dtype=bool)
    sub[10:190, 60:200] = True                      # the letter
    sub[10:40, 0:50] = True                         # a detached piece of its arm, 6% of its ink
    assert split_overhang(sub, 0, 12) == [(0, 200)]


def test_cut_leaves_the_neighbour_out(tmp_path):
    src = tmp_path / "in.png"
    _page(_overhang).save(src)
    f = Face(tmp_path / "p")
    add(f, str(src), scale=1.0)
    survey(f, 1, min_line_height=100)
    label(f, 1, 1, "fo", "main")
    infos = {i["glyph"]: i for i in cut(f)["cut"]}
    assert infos["f"]["components"] == 1 and infos["o"]["components"] == 1
    assert infos["f"]["ink_width_px"] == 161 and infos["o"]["ink_width_px"] == 201


def test_add_prepares_any_image(tmp_path):
    src = tmp_path / "dark.png"
    im = Image.new("RGB", (300, 80), (20, 20, 24))
    ImageDraw.Draw(im).rectangle((40, 20, 60, 60), fill=(240, 240, 240))
    im.save(src)
    f = Face(tmp_path / "p")
    rec = add(f, str(src), source="a screenshot")
    assert "inverted" in rec["prepared"] and rec["scale"] > 1
    page = np.asarray(Image.open(f.specimen(1)))
    assert page.mean() > 128                                       # dark letters on light now
    assert f.load()["source"]["pages"][0]["source"] == "a screenshot"
    assert (f.specimens / "page0001_original.png").exists()


def test_reading_tokens_and_escapes():
    assert reading_tokens("Pre[ci]ous ~ 82") == ["P", "r", "e", "[ci]", "o", "u", "s", "~", "8", "2"]
    assert reading_tokens(r"Why\? ?") == ["W", "h", "y", "\\?", "?"]          # a real question mark, then an unreadable box
    assert printed_text(r"Pre[ci]ous ~ 82 Why\?") == "Precious  82 Why?"
