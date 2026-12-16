"""Stage 1 tests: AI config, SQLite state machine, SHA-256 dedup, filters, extractors, classifier, dry-run."""

import json
import sqlite3
import zipfile
from pathlib import Path

import openpyxl
import pytest
from pptx import Presentation
from pypdf import PdfWriter

from moodle_sync import config
from moodle_sync.ai import classifier, config as ai_config, db as ai_db, extractors, filters, service


def _make_pdf(path: Path, pages_text: list[str]) -> Path:
    """Create a real valid PDF with simple text on each page (pure pypdf + raw content stream)."""
    writer = PdfWriter()
    for text in pages_text:
        page = writer.add_blank_page(width=595, height=842)
        if text:
            # Minimal valid PDF Type1 Helvetica font + text stream so pypdf extracts it cleanly.
            from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

            font = DictionaryObject({
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            })
            font_ref = writer._add_object(font)
            resources = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref}),
            })
            page[NameObject("/Resources")] = resources
            safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").replace("\n", " ")
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 50 750 Td ({safe}) Tj ET".encode("latin-1", errors="replace"))
            page[NameObject("/Contents")] = writer._add_object(stream)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        writer.write(fh)
    return path


def _make_pptx(path: Path, slides: list[tuple[str, str]]) -> Path:
    prs = Presentation()
    layout = prs.slide_layouts[1]
    for title, body in slides:
        slide = prs.slides.add_slide(layout)
        slide.shapes.title.text = title
        slide.placeholders[1].text = body
    path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(path)
    return path


def _make_ipynb(path: Path, cells: list[dict]) -> Path:
    nb = {"nbformat": 4, "nbformat_minor": 5, "metadata": {}, "cells": cells}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(nb), encoding="utf-8")
    return path


def _make_xlsx(path: Path, headers: list[str], rows: list[list]) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(headers)
    for row in rows:
        ws.append(row)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


class TestAIConfig:
    def test_disabled_by_default_and_cli_overrides(self, monkeypatch):
        assert ai_config.is_enabled() is False
        assert ai_config.is_enabled(cli_override=True) is True
        monkeypatch.setenv("AI_ENABLED", "1")
        assert ai_config.is_enabled() is True
        assert ai_config.is_enabled(cli_override=False) is False

    def test_set_enabled_persists_to_env(self):
        ai_config.set_enabled(True)
        assert ai_config.is_enabled() is True
        assert "AI_ENABLED=1" in config.ENV_FILE.read_text(encoding="utf-8")
        ai_config.set_enabled(False)
        assert ai_config.is_enabled() is False

    def test_whitelist_and_blacklist_parsing(self, monkeypatch):
        monkeypatch.setenv("AI_COURSE_WHITELIST", "Statystyka, Machine Learning , ")
        monkeypatch.setenv("AI_COURSE_BLACKLIST", "Wychowanie fizyczne")
        assert ai_config.course_whitelist() == ["Statystyka", "Machine Learning"]
        assert ai_config.course_blacklist() == ["Wychowanie fizyczne"]

    def test_course_list_preserves_commas_quotes_and_special_chars_across_dotenv_reload(self):
        courses = [
            "Modelowanie QSAR, QSPR",
            'Zespołowy projekt badawczy "edycja 2026"',
            "Jan Nowak, Wydział (GR1+GR2), II st., 2 sem, 26/27z",
            "Course #1 & $200",
        ]
        ai_config.select_courses(courses)
        assert ai_config.course_whitelist() == courses
        # Reload from .env via python-dotenv (same as a fresh scheduled sync process)
        config.reload()
        assert ai_config.course_whitelist() == courses
        # Toggling off a course containing commas removes only that course
        ai_config.toggle_course_filter("Modelowanie QSAR, QSPR")
        config.reload()
        assert ai_config.course_whitelist() == courses[1:]

    def test_budget_and_limits_have_safe_defaults(self, monkeypatch):
        assert ai_config.budget_usd() == pytest.approx(3.50)
        assert ai_config.max_pages() == 40
        assert ai_config.max_chars() == 80_000
        assert ai_config.low_text_threshold() == 120
        monkeypatch.setenv("AI_BUDGET_USD", "-5")
        assert ai_config.budget_usd() == 0.0


class TestFilters:
    def test_ai_notes_and_ai_md_hard_excluded(self, tmp_path):
        assert filters.is_ai_artifact(tmp_path / "Course" / "ai-notes" / "lec1.md")
        assert filters.is_ai_artifact(tmp_path / "Course" / "Lectures" / "lec1.ai.md")
        assert filters.check_auto_skip(tmp_path / "Course" / "ai-notes" / "lec1.pdf") == "ai_output"
        assert filters.check_auto_skip(tmp_path / "Course" / "lec1.ai.md") == "ai_output"

    @pytest.mark.parametrize("rel_path, expected_reason", [
        ("ML/Karta_przedmiotu_ML.pdf", "syllabus"),
        ("ML/Syllabus_2025.pdf", "syllabus"),
        ("ML/Karty przedmiotow/algorytmy.pdf", "excluded_dir"),
        ("ML/archive.zip", "archive"),
        ("ML/data.csv", "tabular_data"),
        ("ML/data.tsv", "tabular_data"),
        ("ML/measurements.xlsx", "tabular_data"),
        ("ML/szablon_raportu.docx", "docx_template"),
        ("ML/wyklad1.mp4", "media"),
        ("ML/Nagrania/wyklad_01.pdf", "excluded_dir"),
        ("ML/Wyslane zadania/zad1/raport.pdf", "excluded_dir"),
        ("ML/Submitted work/hw1/report.pdf", "excluded_dir"),
        ("ML/.idea/workspace.pdf", "excluded_dir"),
        ("ML/projekt_roboczy.pdf", "draft_or_final"),
        ("ML/raport_koncowy.pdf", "draft_or_final"),
        ("ML/draft_notes.pdf", "draft_or_final"),
        ("ML/report_final.pdf", "draft_or_final"),
    ])
    def test_auto_skip_rules(self, tmp_path, rel_path, expected_reason):
        assert filters.check_auto_skip(tmp_path / rel_path) == expected_reason

    @pytest.mark.parametrize("rel_path", [
        "ML/Wyklady/wyklad_03_regresja.pdf",
        "ML/Slides/lecture04.pptx",
        "ML/Labs/lab02_template.ipynb",
        "ML/Labs/starter.py",
        "English/SV_unit4_rolecards.pdf",
        "Math/final_exam_practice.pdf",
    ])
    def test_valid_study_files_pass_sieve(self, tmp_path, rel_path):
        assert filters.check_auto_skip(tmp_path / rel_path) is None

    def test_course_whitelist_and_blacklist(self):
        # No filters -> allowed
        assert filters.course_allowed("Analiza danych", [], []) == (True, "")
        # Whitelist matches Polish diacritics
        assert filters.course_allowed("Analiza Danych", ["analiza"], []) == (True, "")
        assert filters.course_allowed("Fizyka", ["analiza"], []) == (False, "course_not_whitelisted")
        # Blacklist overrides whitelist
        assert filters.course_allowed("Analiza Danych", ["analiza"], ["analiza"]) == (False, "course_blacklisted")
        # Roman numeral suffixes don't leak across semesters (I != II), while fragments still work
        assert filters.course_allowed("Język angielski II", ["Język angielski I"], []) == (False, "course_not_whitelisted")
        assert filters.course_allowed("Język angielski II", [], ["Język angielski I"]) == (True, "")
        assert filters.course_allowed("Język angielski I", ["Język angielski I"], []) == (True, "")
        assert filters.course_allowed("Zespołowy projekt badawczy II", ["Zespołowy projekt badawczy I"], []) == (
            False, "course_not_whitelisted",
        )
        assert filters.course_allowed("Biostatystyka", ["bio"], []) == (True, "")


class TestSQLiteDB:
    def test_sha256_dedup_prevents_duplicate_moodle_copies(self, tmp_path):
        database = ai_db.AIDatabase(tmp_path / "ai.db")
        f1 = tmp_path / "lec.pdf"
        f2 = tmp_path / "lec (2).pdf"
        f1.write_bytes(b"identical-pdf-content")
        f2.write_bytes(b"identical-pdf-content")
        h1 = filters.sha256_file(f1)
        h2 = filters.sha256_file(f2)
        assert h1 == h2

        job1, is_new1 = database.upsert_discovered(
            sha256=h1, source_path=str(f1), course_name="ML", filename=f1.name,
            status=ai_db.JobStatus.PROPOSED, detected_mode="notes", selected_model="light",
        )
        job2, is_new2 = database.upsert_discovered(
            sha256=h2, source_path=str(f2), course_name="ML", filename=f2.name,
            status=ai_db.JobStatus.PROPOSED, detected_mode="notes", selected_model="light",
        )
        assert is_new1 is True
        assert is_new2 is False
        assert job1.id == job2.id

    def test_idempotent_claim_blocks_double_processing(self, tmp_path):
        database = ai_db.AIDatabase(tmp_path / "ai.db")
        job, _ = database.upsert_discovered(
            sha256="abc123", source_path="/tmp/a.pdf", course_name="ML", filename="a.pdf",
            status=ai_db.JobStatus.PROPOSED, detected_mode="notes", selected_model="light",
        )
        assert database.claim_for_processing(job.id, "notes") is True
        # Second concurrent or duplicate claim MUST fail -> no double API spend!
        assert database.claim_for_processing(job.id, "notes") is False
        database.mark_done(job.id, "/tmp/ai-notes/a.ai.md")
        assert database.get_job(job.id).status == ai_db.JobStatus.DONE
        assert database.claim_for_processing(job.id, "notes") is False
        # Re-run allowed only explicitly (e.g. options -> workflow two-step)
        assert database.claim_for_processing(job.id, "workflow", allow_rerun_from_done=True) is True

    def test_illegal_status_rejected_by_sqlite_check(self, tmp_path):
        database = ai_db.AIDatabase(tmp_path / "ai.db")
        with pytest.raises(sqlite3.IntegrityError):
            with database._connect() as conn:
                conn.execute(
                    "INSERT INTO jobs(sha256, source_path, course_name, filename, status, created_at, updated_at) "
                    "VALUES('x', 'p', 'c', 'f', 'illegal_state', 0, 0)"
                )

    def test_usage_tracking_sums_actual_spend(self, tmp_path):
        database = ai_db.AIDatabase(tmp_path / "ai.db")
        job, _ = database.upsert_discovered(
            sha256="u1", source_path="/tmp/a.pdf", course_name="ML", filename="a.pdf",
            status=ai_db.JobStatus.PROPOSED, detected_mode="notes", selected_model="light",
        )
        database.record_usage(job.id, "claude-haiku-4-5", 1000, 400, 0.003)
        database.record_usage(job.id, "claude-sonnet-4-5", 2000, 800, 0.018)
        assert database.total_spent_usd() == pytest.approx(0.021)


class TestExtractors:
    def test_pdf_extraction_density_and_scan_warning(self, tmp_path):
        rich_pdf = _make_pdf(tmp_path / "rich.pdf", [
            "Linear regression estimates conditional expectation using ordinary least squares " * 4,
            "Bias-variance tradeoff governs generalization error on unseen validation data " * 4,
        ])
        doc = extractors.extract_pdf(rich_pdf, low_text_threshold=120)
        assert doc.page_count == 2
        assert doc.low_text_warning is False
        assert "Linear regression" in doc.text

        scan_pdf = _make_pdf(tmp_path / "scan.pdf", ["", "Fig 1"])
        scan_doc = extractors.extract_pdf(scan_pdf, low_text_threshold=120)
        assert scan_doc.page_count == 2
        assert scan_doc.low_text_warning is True
        assert "low_text" in scan_doc.warnings

    def test_page_range_slicing(self, tmp_path):
        pdf = _make_pdf(tmp_path / "book.pdf", [f"Page number {i} content text" for i in range(1, 11)])
        doc = extractors.extract_pdf(pdf)
        sliced = extractors.slice_document_pages(doc, "strony 3-5")
        assert sliced.page_count == 3
        assert "Page number 3" in sliced.text
        assert "Page number 5" in sliced.text
        assert "Page number 2" not in sliced.text
        assert "Page number 6" not in sliced.text

    def test_pptx_extraction(self, tmp_path):
        deck = _make_pptx(tmp_path / "lec.pptx", [
            ("Gradient Descent", "Iterative optimization moving against the gradient of loss function. " * 3),
            ("Learning Rate", "Too small converges slowly; too large diverges or oscillates wildly. " * 3),
        ])
        doc = extractors.extract_pptx(deck, low_text_threshold=120)
        assert doc.page_count == 2
        assert doc.low_text_warning is False
        assert "Gradient Descent" in doc.text
        assert "Learning Rate" in doc.text

    def test_pptx_stdlib_xml_fallback(self, tmp_path):
        deck = _make_pptx(tmp_path / "fallback.pptx", [("Slide One", "Hello fallback text")])
        with zipfile.ZipFile(deck) as zf:
            assert any(name.startswith("ppt/slides/slide") for name in zf.namelist())
        pages = extractors._extract_pptx_xml_pages(deck)
        assert len(pages) == 1
        assert "Slide One" in pages[0] and "Hello fallback text" in pages[0]

    def test_ipynb_strips_base64_outputs_and_keeps_code_markdown(self, tmp_path):
        huge_b64 = "A" * 50_000
        nb = _make_ipynb(tmp_path / "lab1.ipynb", [
            {"cell_type": "markdown", "source": ["# Lab 1: PCA\n", "Implement PCA below."]},
            {
                "cell_type": "code",
                "source": ["import numpy as np\n", "# TODO: center the matrix X\n"],
                "outputs": [
                    {"output_type": "display_data", "data": {"image/png": huge_b64, "text/plain": ["<Figure>"]}},
                    {"output_type": "stream", "name": "stdout", "text": ["Accuracy: 0.92\n"]},
                    {"output_type": "error", "ename": "ValueError", "evalue": "bad shape", "traceback": ["x" * 2000]},
                ],
            },
        ])
        doc = extractors.extract_ipynb(nb)
        assert "# Lab 1: PCA" in doc.text
        assert "# TODO: center the matrix X" in doc.text
        assert "Accuracy: 0.92" in doc.text
        assert "ValueError: bad shape" in doc.text
        assert huge_b64 not in doc.text
        assert len(doc.text) < 2000

    def test_sibling_tabular_context_csv_tsv_xlsx(self, tmp_path):
        folder = tmp_path / "DataScience" / "Labs"
        folder.mkdir(parents=True)
        pdf = _make_pdf(folder / "lab3.pdf", ["Analyze the dataset in sales.csv and scores.xlsx."])
        (folder / "sales.csv").write_text("id,region,revenue\n1,EU,100\n2,US,200\n3,APAC,150\n4,EU,300\n", encoding="utf-8")
        (folder / "meta.tsv").write_text("col_a\tcol_b\nx\t1\ny\t2\n", encoding="utf-8")
        _make_xlsx(folder / "scores.xlsx", ["student", "score"], [["Ala", 95], ["Jan", 88], ["Ola", 91], ["Piotr", 77]])

        ctx = extractors.extract_sibling_tabular_context(pdf)
        assert "sales.csv" in ctx and "id, region, revenue" in ctx and "4x3" in ctx
        assert "meta.tsv" in ctx and "2x2" in ctx
        assert "scores.xlsx" in ctx and "student, score" in ctx and "4x2" in ctx
        # Only 3 sample rows included, not the 4th
        assert "Ola" in ctx and "Piotr" not in ctx


class TestClassifierAndEstimator:
    def test_classifies_all_five_modes(self, tmp_path):
        nb_doc = extractors.ExtractedDocument(
            path=tmp_path / "lab.ipynb", file_type="ipynb", pages=["# TODO"], text="# TODO",
            page_count=1, char_count=6, text_density=6.0, low_text_warning=False, warnings=[],
        )
        assert classifier.classify_document(nb_doc, "ML").mode == classifier.AnalysisMode.NOTEBOOK_MAP

        en_doc = extractors.ExtractedDocument(
            path=tmp_path / "SV_unit5_role_cards.pdf", file_type="pdf",
            pages=["Complete the gaps with C1 vocabulary. Choose A, B, C or D. Role card A: discuss."],
            text="Complete the gaps with C1 vocabulary. Choose A, B, C or D. Role card A: discuss.",
            page_count=1, char_count=84, text_density=84.0, low_text_warning=False, warnings=[],
        )
        res_en = classifier.classify_document(en_doc, "Język angielski")
        assert res_en.mode == classifier.AnalysisMode.ENGLISH
        assert res_en.default_model_tier == "light"

        tasks_text = "\n".join(f"Zadanie {i}. Oblicz estymator maksymalnej wiarygodności dla próby {i}." for i in range(1, 13))
        prob_doc = extractors.ExtractedDocument(
            path=tmp_path / "zestaw_zadan_3.pdf", file_type="pdf", pages=[tasks_text], text=tasks_text,
            page_count=2, char_count=len(tasks_text), text_density=len(tasks_text) / 2,
            low_text_warning=False, warnings=[],
        )
        res_prob = classifier.classify_document(prob_doc, "Statystyka")
        assert res_prob.mode == classifier.AnalysisMode.SOLUTIONS
        assert res_prob.default_model_tier == "strong"
        assert res_prob.estimated_task_count >= 12
        assert "many_tasks" in res_prob.warnings

        brief_text = (
            "Instrukcja projektu zaliczeniowego. Wybierz jeden z poniższych tematów:\n"
            "Temat 1: Predykcja odejść klientów\nTemat 2: Klasyfikacja obrazów RTG\n"
            "Temat 3: Analiza sentymentu opinii\nWymagane artefakty: raport + kod."
        )
        brief_doc = extractors.ExtractedDocument(
            path=tmp_path / "projekt_brief.pdf", file_type="pdf", pages=[brief_text], text=brief_text,
            page_count=3, char_count=len(brief_text), text_density=len(brief_text) / 3,
            low_text_warning=False, warnings=[],
        )
        res_brief = classifier.classify_document(brief_doc, "Uczenie maszynowe")
        assert res_brief.mode == classifier.AnalysisMode.WORKFLOW
        assert res_brief.default_model_tier == "strong"
        assert res_brief.has_multiple_topics is True
        assert "multi_topic" in res_brief.warnings

        lec_doc = extractors.ExtractedDocument(
            path=tmp_path / "wyklad_02.pptx", file_type="pptx",
            pages=["Wykład 2: Drzewa decyzyjne i entropia Shannona" * 5],
            text="Wykład 2: Drzewa decyzyjne i entropia Shannona" * 5,
            page_count=1, char_count=230, text_density=230.0, low_text_warning=False, warnings=[],
        )
        res_lec = classifier.classify_document(lec_doc, "Uczenie maszynowe")
        assert res_lec.mode == classifier.AnalysisMode.NOTES
        assert res_lec.default_model_tier == "light"

    def test_oversized_safety_fuse_triggers(self, tmp_path):
        big_pages = ["Long textbook chapter text " * 20] * 45
        big_doc = extractors.ExtractedDocument(
            path=tmp_path / "textbook.pdf", file_type="pdf", pages=big_pages, text="\n".join(big_pages),
            page_count=45, char_count=sum(len(p) for p in big_pages), text_density=540.0,
            low_text_warning=False, warnings=[],
        )
        res = classifier.classify_document(big_doc, "ML", max_pages=40, max_chars=80_000)
        assert res.oversized is True
        assert "oversized" in res.warnings
        assert res.est_cost_strong > res.est_cost_light > 0


class TestDryRunPipeline:
    def test_dry_run_makes_no_network_calls_and_reports_correctly(self, tmp_path, monkeypatch):
        monkeypatch.setattr("requests.post", lambda *a, **k: pytest.fail("dry-run must never make HTTP POST"))
        monkeypatch.setattr("requests.get", lambda *a, **k: pytest.fail("dry-run must never make HTTP GET"))
        dl = tmp_path / "downloads"
        _make_pdf(dl / "ML" / "Wyklady" / "lec1.pdf", ["Gradient descent explanation and intuition " * 6])
        _make_pdf(dl / "ML" / "Wyklady" / "lec1 (2).pdf", ["Gradient descent explanation and intuition " * 6])
        (dl / "ML" / "Wyklady" / "data.csv").write_text("x,y\n1,2\n", encoding="utf-8")
        (dl / "ML" / "ai-notes").mkdir(parents=True)
        (dl / "ML" / "ai-notes" / "lec1.ai.md").write_text("# Old note", encoding="utf-8")

        all_files = service.collect_scan_paths(dl)
        results = service.dry_run_files(all_files, download_root=dl)
        by_name = {item.path.name: item for item in results}

        assert by_name["lec1.pdf"].action == "propose"
        assert by_name["lec1.pdf"].classification.mode == classifier.AnalysisMode.NOTES
        assert by_name["lec1 (2).pdf"].action == "duplicate"
        assert by_name["data.csv"].action == "auto_skip"
        assert by_name["lec1.ai.md"].action == "auto_skip"

        report = service.format_dry_run_report(results)
        assert "lec1.pdf" in report and "duplicate" in report
        # Dry run must not create or mutate DB rows
        assert not config.AI_DB_FILE.exists()
