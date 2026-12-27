import pytest

from app.generation.answer import CLARIFY, NOT_FOUND, PARTIAL, SUPPORTED, answer, finalise
from app.ingestion.chunk import Chunk
from app.ingestion.pipeline import build_or_load
from app.retrieval.search import Hit, search


def hit(n, page, section, text):
    lines = [[t, 60, 100 + 20 * i, 500, 115 + 20 * i] for i, t in enumerate(text.split("\n"))]
    return Hit(Chunk(f"p{page:03d}-01", "d.pdf", page, str(page - 1), section, text, lines), 0.6, 1.0, n)


HITS = [
    hit(1, 95, "PC208 Machine Learning", "Course Title: Machine Learning\nNumber of Credits: 3 (L: 3, T: 0, P: 0)"),
    hit(2, 65, "HSMC Universal Human Values", "The course has 28 lectures and 14 tutorials in 5 modules."),
    hit(3, 96, "PC208 Machine Learning", "Text Books:\nJeeva Jose, Introduction to Machine Learning, Khanna Book Publishing Company"),
]


def run(draft, question="?"):
    return finalise(draft, HITS, question)


def test_supported_answer_gets_the_true_page():
    r = run("The Machine Learning course has 3 credits [1].")
    assert r["status"] == SUPPORTED and [s["page"] for s in r["sources"]] == [95]
    assert r["sources"][0]["printed_page"] == "94" and "Credits: 3" in r["sources"][0]["quote"]


def test_a_citation_that_does_not_exist_never_reaches_the_reader():
    r = run("The Machine Learning course has 3 credits [9].")
    assert r["invalid_citations"] == [9] and "[9]" not in r["answer"]
    assert [s["page"] for s in r["sources"]] == [95]


def test_wrong_citation_is_moved_to_the_passage_that_says_it():
    r = run("The course has 28 lectures and 14 tutorials [1].")
    assert r["status"] == SUPPORTED and r["sources"][0]["page"] == 65 and "moved" in r["notes"][0]


def test_invented_number_is_marked():
    r = run("The Machine Learning course has 3 credits [1]. It has 28 lectures and 99 tutorials [2].")
    assert r["status"] == PARTIAL and r["unsupported"] and any("99" in n for n in r["notes"])


def test_answer_without_any_support_is_withheld():
    r = run("The annual tuition fee is 85000 rupees.")
    assert r["status"] == NOT_FOUND and r["sources"] == [] and "85000" not in r["answer"]


@pytest.mark.parametrize("draft", [
    "NOT_FOUND", "Not_found.", "", "Interpretation: NOT_FOUND\n\nThe information does not mention such a course.",
    "The provided passages do not state who teaches the course.",
    "The Quantum Computing course is not listed. The closest course is Machine Learning with 3 credits [1].",
])
def test_refusals_look_the_same_to_the_reader(draft):
    r = run(draft)
    assert r["status"] == NOT_FOUND and r["sources"] == []


def test_a_guess_from_a_book_title_is_withheld():
    r = run("Interpretation: The professor who teaches the Machine Learning course at IIT Hyderabad is Jeeva Jose. [3]")
    assert r["status"] == NOT_FOUND and "Jose" not in r["answer"]


@pytest.mark.parametrize("draft", ["The professor for Machine Learning at IIT Hyderabad is Jeeva Jose [3].",
                                   "Machine Learning is offered in Semester VIII with 3 credits [1]."])
def test_names_are_checked_like_numbers(draft):
    assert run(draft)["status"] == NOT_FOUND


def test_other_words_for_the_same_fact_are_fine():
    r = finalise("One hour of practical work per week is worth 0.5 credit [1].",
                 [hit(1, 15, "STRUCTURE", "1 Hr. Practical (P) per week | 0.5 Credit")], "?")
    assert r["status"] == SUPPORTED


def test_partial_answer_says_what_is_missing():
    r = run("The Machine Learning course has 3 credits [1].\nNot stated: who teaches it.")
    assert r["status"] == PARTIAL and "Not stated: who teaches it." in r["answer"]


def test_numbered_list_with_marks_in_front():
    r = run("The facts are:\n1. [1] Machine Learning has 3 credits\n2. [2] 28 lectures and 14 tutorials")
    assert r["status"] == SUPPORTED and [s["page"] for s in r["sources"]] == [95, 65]
    assert r["answer"].splitlines()[1] == "1. Machine Learning has 3 credits [1]"


def test_a_name_with_dots_is_not_cut_into_sentences():
    r = finalise("The members were Prof. Rajat Moona and Prof. Uday B. Desai [1].",
                 [hit(1, 9, "Committee for Model Curriculum", "Member Name: Prof. Rajat Moona\nMember Name: Prof. Uday B. Desai")], "?")
    assert r["answer"] == "The members were Prof. Rajat Moona and Prof. Uday B. Desai. [1]" or r["answer"].endswith("Desai [1]."), r["answer"]
    assert r["answer"].count("[1]") == 1


def test_vague_question_is_asked_back():
    r = run("CLARIFY: Which course do you mean?")
    assert r["status"] == CLARIFY and r["answer"] == "Which course do you mean?"


def test_far_away_question_does_not_reach_the_model(setup):
    settings, ollama, fake = setup
    index, _ = build_or_load(settings, ollama)
    *_, final = answer("zebra quantum volcano", index, ollama, settings)
    assert final["status"] == NOT_FOUND and final["retrieval"]["gated"] and fake.chats == []


def test_full_path_with_evidence(setup):
    settings, ollama, fake = setup
    index, _ = build_or_load(settings, ollama)
    fake.reply = "A student may borrow four books for fourteen days [1]."
    *_, final = answer("How many books may a student borrow?", index, ollama, settings)
    assert final["status"] == SUPPORTED and final["sources"][0]["page"] == 1
    assert "four books" in final["sources"][0]["quote"] and final["timing"]["total_s"] >= 0
    assert final["memory"]["peak_total_mb"] > 0
    sent = fake.chats[0]["messages"][1]["content"]
    assert "page" not in sent.lower().split("question:")[0]            # the model never sees a page number


def test_keyword_search_finds_what_vectors_rank_lower(setup):
    settings, ollama, _ = setup
    index, _ = build_or_load(settings, ollama)
    question = "hostel gate"
    for mode in ("dense", "hybrid"):
        hits = search(index, question, ollama.embed([question], "query")[0], 3, mode)
        assert hits[0].chunk.page == 2 and len({h.chunk.id for h in hits}) == len(hits)


@pytest.mark.parametrize("used, reloads", [(2900, []), (3400, [0, "15m"])])
def test_memory_collected_by_the_model_server_is_given_back(setup, monkeypatch, used, reloads):
    settings, ollama, fake = setup
    index, _ = build_or_load(settings, ollama)
    monkeypatch.setattr("app.generation.answer.snapshot", lambda: {"ollama_mb": used})
    fake.reply = "The hostel gate closes at 10 pm every night [1]."
    *_, final = answer("When does the hostel gate close?", index, ollama, settings)
    assert final["status"] == SUPPORTED and fake.reloads == reloads


CORE = [hit(1, 17, "PROGRAM CORE COURSES [PC]", "PROGRAM CORE COURSES [PC]\n(i) Number of Program Core Courses: 16\n(ii) Credits: 55"),
        hit(2, 18, "PROGRAM CORE COURSES [PC]", "Course Code: PC306 | Course Title: Computer Networks | Credits: 4\nTotal Credits | Credits: 54")]


def test_finding_a_contradiction_is_not_a_refusal():
    r = finalise("The total for Program Core Courses is stated as 55 in Passage [1], but the credits listed in Passage [2] are 54. "
                 "Therefore, the document does not state this value consistently.", CORE, "Is the total stated consistently?")
    assert r["status"] == PARTIAL and "55" in r["answer"] and "54" in r["answer"] and "consistently" in r["answer"]
    assert [s["page"] for s in r["sources"]] == [17, 18] and "assage" not in r["answer"]
    assert r["answer"].startswith("The total for Program Core Courses is stated as 55 in [1], but the credits listed in [2] are 54.")


def test_list_with_named_passages_is_read_like_marks():
    tables = [hit(1, 25, "SEMESTER II", "TOTAL | L: 14 | T: 3 | P: 13 | Credit: 23.5"), hit(2, 25, "SEMESTER III", "TOTAL | Weekly Hours: 31 | C: 27.5")]
    r = finalise("* Semester II (Passage [1]): 23.5 credits\n* Semester III (Passage [2]): 27.5 credits\n\n"
                 "Interpretation: The highest total is in Semester III with 27.5 credits [2].", tables, "Which semester has most credits?")
    assert r["status"] == PARTIAL and "27.5" in r["answer"] and "assage" not in r["answer"]


def test_a_conclusion_alone_is_still_withheld():
    assert finalise("Therefore, the document is not consistent.", CORE, "?")["status"] == NOT_FOUND
