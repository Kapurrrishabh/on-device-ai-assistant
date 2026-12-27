import json

import pymupdf
import pytest

from app.config import Settings
from app.errors import DocumentError, EmbeddingError
from app.ingestion.chunk import chunk_pages
from app.ingestion.extract import extract_pages
from app.ingestion.pipeline import build_or_load
from app.retrieval.index import file_sha256
from evaluation.run import on_page

from .conftest import PAGES, ROOT, make_pdf

AICTE = ROOT / "data" / "documents" / "AICTE_BTech_CSE_AI_DS_Model_Curriculum_2021.pdf"


@pytest.fixture(scope="module")
def curriculum():
    return extract_pages(AICTE)


def test_the_document_is_the_one_in_the_metadata():
    about = json.loads((ROOT / "data" / "document_metadata.json").read_text())
    assert file_sha256(AICTE) == about["sha256"]
    with pymupdf.open(AICTE) as document:
        assert document.page_count == about["pages"] == 157 >= 40


def test_every_page_is_read_and_keeps_both_page_numbers(curriculum):
    assert [p.number for p in curriculum] == list(range(1, 158))
    assert curriculum[14].printed == "14" and curriculum[94].printed == "94"


def test_running_header_is_removed(curriculum):
    assert not any("AICTE Model Curriculum for UG Degree Course" in e.text for p in curriculum for e in p.elements)


def test_table_rows_explain_themselves(curriculum):
    rows = [e.text for e in curriculum[17].elements if e.kind == "row"]
    assert any("PC208" in r and "Machine Learning" in r and "Semester: IV" in r and "Credits: 3" in r for r in rows)


def test_chunks_keep_page_and_course(curriculum):
    chunks = chunk_pages(curriculum, AICTE.name)
    assert len({c.id for c in chunks}) == len(chunks) and all(1 <= c.page <= 157 for c in chunks)
    found = [c for c in chunks if c.page == 95 and "PC208" in c.section]
    assert found and all("Machine Learning" in c.section for c in found)


def test_every_passage_really_stands_on_its_page(curriculum):
    """Checked against the raw PDF text, not against our own extraction."""
    with pymupdf.open(AICTE) as document:
        wrong = [c.id for c in chunk_pages(curriculum, AICTE.name) if not on_page(document, c.page, c.text)]
    assert wrong == []


def test_chunk_size_and_overlap(tmp_path):
    lines = [f"Sentence number {i} says something of its own about topic {i}." for i in range(35)]
    pages = extract_pages(make_pdf(tmp_path / "long.pdf", [lines]), workers=1)
    chunks = chunk_pages(pages, "long.pdf", size=400, overlap=120)
    assert len(chunks) > 3 and all(len(c.text) <= 400 for c in chunks)
    first, second = ([line[0] for line in c.lines] for c in chunks[:2])
    assert second[0] in first and second[-1] not in first               # some lines are repeated, new ones follow


def test_duplicates_are_merged_and_their_pages_kept(tmp_path):
    same = ["Note: students may choose any open elective offered by the university."]
    pages = extract_pages(make_pdf(tmp_path / "same.pdf", [same, same, same]), workers=1)
    [only] = chunk_pages(pages, "same.pdf")
    assert only.page == 1 and only.also_on_pages == [2, 3]


@pytest.mark.parametrize("content, message", [(None, "not found"), (b"%PDF-1.7 broken", "damaged|no pages"), (b"", "damaged")])
def test_missing_and_damaged_files(tmp_path, content, message):
    path = tmp_path / "x.pdf"
    if content is not None:
        path.write_bytes(content)
    with pytest.raises(DocumentError, match=message):
        extract_pages(path)


def test_scan_without_text(tmp_path):
    document = pymupdf.open()
    document.new_page()
    document.save(tmp_path / "scan.pdf")
    with pytest.raises(DocumentError, match="no readable text"):
        extract_pages(tmp_path / "scan.pdf")


def test_password(tmp_path):
    document = pymupdf.open()
    document.new_page().insert_text((50, 50), "secret")
    document.save(tmp_path / "locked.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    with pytest.raises(DocumentError, match="password"):
        extract_pages(tmp_path / "locked.pdf")


def test_index_is_reused_after_a_restart_and_rebuilt_when_damaged(setup):
    settings, ollama, _ = setup
    first, reused = build_or_load(settings, ollama)
    assert not reused and first.manifest["pages"] == len(PAGES)
    again, reused = build_or_load(settings, ollama)
    assert reused and [c.id for c in again.chunks] == [c.id for c in first.chunks]
    next(settings.index_path.glob("*/vectors.npy")).write_bytes(b"broken")
    _, reused = build_or_load(settings, ollama)
    assert not reused


def test_other_settings_get_an_index_of_their_own(setup):
    settings, ollama, _ = setup
    build_or_load(settings, ollama)
    other = Settings(**{**settings.__dict__, "chunk_size": 500})
    assert build_or_load(other, ollama)[1] is False


def test_failed_embedding_leaves_no_index(setup):
    settings, ollama, fake = setup
    fake.fail_embedding = True
    with pytest.raises(EmbeddingError):
        build_or_load(settings, ollama)
    assert not list(settings.index_path.glob("*/manifest.json"))
