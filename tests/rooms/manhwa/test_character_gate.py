"""Tests for the character-consistency gate (pola Agent Comic Kit + OpenManga):
a character may only be generated after at least one of its references is
approved by the Owner. Draft references block prompt building and rendering;
approved references are the only ones sent to the image model."""

import pytest

from novelos.db import Project, session_scope
from novelos.rooms.manhwa import characters as chars
from novelos.rooms.manhwa.agents import artist


class FakeImage:
    """Records the reference bytes handed to generate()."""

    def __init__(self):
        self.seen_refs = None

    def generate(self, prompt, references, size):
        self.seen_refs = list(references)
        return b"FAKEPNG"


def _project(s):
    p = Project(slug="gate-test", name="Gate Test", genre="drama", project_type="manhwa")
    s.add(p)
    s.flush()
    return p


def _rehan(s, project):
    return chars.create_character(
        s, project, "REHAN", "Rehan Ardianto",
        identity={"usia": "34 tahun", "tubuh": "kurus, tinggi 178cm",
                  "rambut": "hitam pendek", "wajah": "tirus",
                  "ciri_khas": "bekas luka bakar di lengan kanan bawah",
                  "latar": "eks-dosen teori permainan"},
        outfits={"default": "baju tahanan abu-abu"}, state={})


def _santoso(s, project):
    return chars.create_character(
        s, project, "SANTOSO", "Santoso",
        identity={"usia": "56 tahun", "rambut": "botak", "tubuh": "berperut buncit",
                  "ciri_khas": "kumis tebal, tangan gemetar, diabetes",
                  "latar": "sipir senior"},
        outfits={"default": "seragam sipir hijau"}, state={})


def _frame(**overrides):
    base = dict(scene_no=1, frame_no=1, frame_total=1, moment="Wajah Rehan, mata menghitung",
                shot="close-up", action="Wajah Rehan dari dekat.", characters=["REHAN"],
                expression="tenang", setting="Sel Blok C-7.", emphasis="besar")
    base.update(overrides)
    return artist.Frame(**base)


def test_gate_blocks_when_reference_still_draft(studio):
    with session_scope(studio.factory) as s:
        rehan = _rehan(s, _project(s))
        chars.add_reference(s, studio.storage, rehan, b"DRAFT-REF", kind="reference")
        with pytest.raises(ValueError, match="REHAN"):
            artist.build_frame_prompt("", _frame(), [rehan], s=s)


def test_gate_allows_after_approve_and_prompt_keeps_ref_line_and_block(studio):
    with session_scope(studio.factory) as s:
        rehan = _rehan(s, _project(s))
        ref = chars.add_reference(s, studio.storage, rehan, b"REF", kind="reference")
        assert ref.status == "draft"  # new references never pass silently
        chars.approve_reference(s, ref)
        assert ref.status == "approved"
        prompt = artist.build_frame_prompt("", _frame(), [rehan], s=s)
        assert "Referensi karakter: gambar yang di-attach (Rehan Ardianto)" in prompt
        assert "CHARACTER:REHAN Rehan Ardianto" in prompt  # locked identity from Agent 2
        assert "bekas luka bakar di lengan kanan bawah" in prompt


def test_approved_references_returns_only_approved(studio):
    with session_scope(studio.factory) as s:
        rehan = _rehan(s, _project(s))
        draft = chars.add_reference(s, studio.storage, rehan, b"DRAFT", kind="reference")
        approved = chars.add_reference(s, studio.storage, rehan, b"OK", kind="reference")
        assert chars.approved_references(s, rehan) == []
        chars.approve_reference(s, approved)
        assert chars.approved_references(s, rehan) == [approved]
        assert draft.status == "draft"


def test_gate_blocks_when_one_of_two_characters_unapproved(studio):
    with session_scope(studio.factory) as s:
        project = _project(s)
        rehan = _rehan(s, project)
        santoso = _santoso(s, project)
        chars.approve_reference(s, chars.add_reference(s, studio.storage, rehan, b"R", kind="reference"))
        chars.add_reference(s, studio.storage, santoso, b"S", kind="reference")  # stays draft
        frame = _frame(characters=["REHAN", "SANTOSO"], moment="Dua pria, berhadapan")
        with pytest.raises(ValueError, match="SANTOSO"):
            artist.build_frame_prompt("", frame, [rehan, santoso], s=s)


def test_render_uses_approved_references_only(studio):
    with session_scope(studio.factory) as s:
        rehan = _rehan(s, _project(s))
        chars.add_reference(s, studio.storage, rehan, b"DRAFT-BYTES", kind="reference")
        chars.approve_reference(
            s, chars.add_reference(s, studio.storage, rehan, b"APPROVED-BYTES", kind="reference"))
        fake = FakeImage()
        png, paths = artist.render(fake, studio.storage, "prompt", [rehan], (720, 1280), s=s)
        assert png == b"FAKEPNG"
        assert fake.seen_refs == [b"APPROVED-BYTES"]  # draft bytes never reach the model
        assert len(paths) == 1
        # Without a session, old behaviour is kept (all references, no gate).
        fake2 = FakeImage()
        artist.render(fake2, studio.storage, "prompt", [rehan], (720, 1280))
        assert sorted(fake2.seen_refs) == [b"APPROVED-BYTES", b"DRAFT-BYTES"]


def test_gate_allows_empty_cast(studio):
    with session_scope(studio.factory) as s:
        frame = _frame(characters=[], moment="Sel kosong")
        prompt = artist.build_frame_prompt("", frame, [], s=s)
        assert "Referensi karakter: tidak ada" in prompt


def test_batch_prompts_enforce_gate(studio):
    with session_scope(studio.factory) as s:
        project = _project(s)
        rehan = _rehan(s, project)
        ref = chars.add_reference(s, studio.storage, rehan, b"R", kind="reference")  # draft
        from novelos.db import Panel
        panels = [Panel(episode_id=1, index=0, scene_no=1,
                        spec={"description": "Rehan duduk menulis.", "camera": "medium shot",
                              "emotion": "tenang", "characters": ["REHAN"], "location": "Sel"},
                        dialog=[])]
        with pytest.raises(ValueError, match="REHAN"):
            artist.scene_frame_batches("", panels, {"REHAN": rehan}, s=s)
        chars.approve_reference(s, ref)
        batches = artist.scene_frame_batches("", panels, {"REHAN": rehan}, s=s)
        assert len(batches) == 1 and len(batches[0].prompts) == 1
        assert "CHARACTER:REHAN Rehan Ardianto" in batches[0].prompts[0]
