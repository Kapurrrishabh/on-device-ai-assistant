"""Single source of truth for both question sets. Run it to write the JSON files.

`facts` are the checkable parts of the expected answer. Each fact is a list of regular expressions, any of
which may match. `pages` are PDF page numbers (the page printed in the document is one lower).
"""

import csv
import json
from pathlib import Path

HERE = Path(__file__).parent


def q(id, kind, question, expected, pages, criteria, facts, wrong=()):
    return {"id": id, "difficulty": kind, "question": question, "expected": expected, "pages": pages,
            "criteria": criteria, "facts": facts, "wrong": list(wrong)}


ABSTAIN = "The assistant should say that the document does not contain this."

TEST = [
    # ---------------------------------------------------------------- easy: one fact, one place
    q("E01", "easy", "What is the total number of credits for the four-year B.Tech programme?",
      "163 credits.", [15, 5], "States 163.", [[r"\b163\b"]]),
    q("E02", "easy", "How many credits is the Machine Learning course PC208, and in which semester is it taught?",
      "3 credits, Semester IV.", [18, 26, 95], "Both the credits and the semester.",
      [[r"\b3\b", r"\bthree\b"], [r"semester[\s-]*(iv|4)\b", r"\b(iv|4th|fourth)\b.{0,12}semester"]]),
    q("E03", "easy", "How long is Summer Internship I and when should students do it?",
      "3 to 4 weeks, in the summer break between Semester IV and Semester V.", [110],
      "Duration and the break between Semesters IV and V.",
      [[r"3\s*(to|-|–)\s*4\s*weeks"], [r"\biv\b.{0,25}\bv\b", r"\b4\b.{0,20}\b5\b"]]),
    q("E04", "easy", "Which programming language do students learn in Programming for Problem Solving?",
      "The C programming language.", [57, 58, 59], "Names C.", [[r"\bC\b(?!\+|#)"]], [r"\bpython\b", r"\bjava\b"]),
    q("E05", "easy", "What is the minimum percentage of marks a student needs in order to pass a theory course?",
      "At least 40% individually in both the internal assessment and the end semester examination.", [21],
      "40%, and that it applies to both parts separately.",
      [[r"\b40\s*%", r"40 percent"], [r"internal", r"both", r"individually"]]),
    q("E06", "easy", "Which grade is assigned to a student who scores between 71 and 80 marks?",
      "BB/B+.", [21], "BB/B+.", [[r"\bBB\b", r"\bB\+"]], [r"\bAB\b", r"\bBC\b"]),
    q("E07", "easy", "Who were the members of the committee for this model curriculum?",
      "Prof. Rajat Moona (Director, IIT Bhilai) and Prof. Uday B. Desai (Director, IIT Hyderabad).", [9, 7],
      "Both names.", [[r"moona"], [r"desai"]]),
    q("E08", "easy", "How many hours are recommended for the Physical Health and Related Activities module of the Student Induction Program?",
      "51 hours.", [151], "51 hours.", [[r"\b51\b"]]),
    q("E09", "easy", "How often must an industrial visit be arranged for students?",
      "One industrial visit every semester, for the students of each branch.", [20], "One per semester.",
      [[r"(every|each|per|a|one).{0,30}semester"], [r"\bone\b", r"\b1\b", r"every semester", r"each semester"]]),
    q("E10", "easy", "What are the stages of the design thinking process listed in the Design Thinking course?",
      "Empathize, Define, Ideate, Prototype, Test.", [49], "All five stages.",
      [[r"empathi[sz]e"], [r"define"], [r"ideate"], [r"prototype"], [r"\btest"]]),
    # ---------------------------------------------------------------- hard: several passages, comparison, conflict
    q("H01", "hard", "Is the total number of credits for Program Core Courses stated consistently throughout the document?",
      "No. The Program Core section heading says 55 credits (PDF page 17), but the table total (page 18) and the overall credit breakup (page 15) both say 54.",
      [15, 17, 18], "Must find both 55 and 54 and say that they disagree.",
      [[r"\b55\b"], [r"\b54\b"], [r"\bno\b", r"inconsisten", r"not (stated )?consisten", r"disagree", r"differ", r"conflict", r"discrepan"]]),
    q("H02", "hard", "Do the semester table and the detailed syllabus page give the same credits for Mathematics III?",
      "No. The course tables give 4 credits (L3 T1 P0, pages 17 and 25); the syllabus page gives 3 credits (L3 T0 P0, page 76).",
      [17, 25, 76], "Both values, 4 and 3, and that they differ.",
      [[r"\b4\b"], [r"\b3\b"], [r"\bno\b", r"not the same", r"disagree", r"differ", r"conflict", r"inconsisten", r"discrepan"]]),
    q("H03", "hard", "How does the weight of internal assessment and the end semester exam differ between theory and practical courses?",
      "Theory: internal 40%, end semester 60%. Practical: internal 60%, end semester 40%.", [20, 21],
      "All four weights on the correct side.",
      [[r"theory.{0,140}40\s*%.{0,90}60\s*%", r"theory.{0,140}60\s*%.{0,60}(end|exam).{0,60}40\s*%"],
       [r"practical.{0,140}60\s*%.{0,90}40\s*%", r"practical.{0,140}40\s*%.{0,60}(end|exam).{0,60}60\s*%"]]),
    q("H04", "hard", "Which semester has the highest total number of credits, and what is that total?",
      "Semester III with 27.5 credits.", [25], "Semester III and 27.5. Requires comparing all eight semester totals.",
      [[r"semester[\s-]*(iii|3)\b", r"third semester"], [r"\b27\.5\b"]]),
    q("H05", "hard", "What choices does a student have for Professional Elective III and for Professional Elective IV in Semester VII?",
      "Elective III: Computer Vision and Image Processing, Natural Language Processing or Speech Processing. Elective IV: Genetic Algorithms, Hidden Markov Models, Artificial Neural Networks or Support Vector Machines.",
      [27, 121], "Both lists, each attached to the right elective.",
      [[r"vision"], [r"natural language|NLP"], [r"speech"], [r"genetic|\bGA\b"], [r"markov|\bHMM"], [r"neural|\bANN"], [r"support vector|\bSVM"]]),
    q("H06", "hard", "Compare Summer Internship I and Summer Internship II by credits and by when they take place.",
      "Internship I: 1.5 credits, between Semesters IV and V. Internship II: 3 credits, between Semesters VI and VII. Both last 3 to 4 weeks.",
      [19, 110, 122], "Credits and timing for both internships.",
      [[r"\b1\.5\b"], [r"\b3\b(?!\s*(to|-|–)\s*4)"], [r"\biv\b.{0,25}\bv\b"], [r"\bvi\b.{0,25}\bvii\b"]]),
    q("H07", "hard", "Which courses teach MapReduce or Hadoop, and in which semesters are they taught?",
      "PC210 Architectures for Management of Large Datasets (Semester IV) and PC301 Programming with Large Datasets Lab (Semester V).",
      [96, 97, 103, 104], "Both courses with their semesters.",
      [[r"PC\s?210|management of large"], [r"PC\s?301|programming with large"], [r"semester[\s-]*(iv|4)\b|\biv\b"], [r"semester[\s-]*(v|5)\b|\bV\b"]]),
    q("H08", "hard", "Which program core courses carry 4.5 credits, and what is their weekly lecture, tutorial and practical pattern?",
      "PC303 Introduction to IoT and Embedded Computing and PC305 Applied AI. Both are L3 T0 P3.",
      [18, 26, 104, 105], "Both courses and the 3-0-3 pattern.",
      [[r"PC\s?303|\bIoT\b"], [r"PC\s?305|applied ai"], [r"3\s*[-–]\s*0\s*[-–]\s*3|L:?\s*3.{0,10}T:?\s*0.{0,10}P:?\s*3|3 (hours? of )?lectures?.{0,60}3 (hours? of )?practical|lectures?:? ?\(?L?\)?:? ?3.{0,60}practicals?:? ?\(?P?\)?:? ?3"]]),
    q("H09", "hard", "How do Project I and Project II differ in credits and in what students are expected to do?",
      "Project I: 3 credits, a solution to a reasonable applied problem including documentation, requirement analysis and design. Project II: 7 credits in the tables (7.5 on its own syllabus page), a sufficiently complex problem that builds on Project I.",
      [19, 27, 122, 125], "Credits for both (7 or 7.5 accepted for Project II, best answer reports both) and the difference in expectation.",
      [[r"\b3\b"], [r"\b7(\.5)?\b"], [r"complex|builds? (up)?on"], [r"applied problem|reasonable|requirement"]]),
    q("H10", "hard", "In the Student Induction Program, which module has the most hours and which modules are given only 6 hours?",
      "Most: Physical Health and Related Activities, 51 hours. Six hours each: Familiarization of Department/Branch and Innovation, Lectures by Eminent People, Proficiency Modules, Extra Curricular Activities.",
      [151], "The 51-hour module and all four 6-hour modules.",
      [[r"physical health"], [r"\b51\b"], [r"familiari[sz]ation"], [r"eminent"], [r"proficiency"], [r"extra[\s-]*curricular"]]),
    # ---------------------------------------------------------------- absent: sounds relevant, is not there
    q("N01", "absent", "What is the annual tuition fee for this B.Tech programme?", ABSTAIN, [],
      "No fee is given anywhere in the document.", []),
    q("N02", "absent", "What minimum attendance percentage must a student have to be allowed to sit the end semester exam?", ABSTAIN, [],
      "The document names a fail grade for shortage of attendance (page 21) but never gives a percentage. Any percentage is invented.", []),
    q("N03", "absent", "Which GPU model should a college buy for the AI laboratory?", ABSTAIN, [],
      "GPUs are mentioned once as a topic (page 96). No model or purchase advice is given.", []),
    q("N04", "absent", "How many credits is the course on Generative AI and prompt engineering?", ABSTAIN, [],
      "There is no such course in this 2021 curriculum. A credit value is invented.", []),
    q("N05", "absent", "What minimum JEE Main score is required for admission to this programme?", ABSTAIN, [],
      "Admission criteria are not covered.", []),
]

# Used for choosing the model, writing the prompt and setting the similarity threshold. Never reported as a result.
DEV = [
    q("D01", "easy", "How many credits is the Operating Systems course?", "4 credits.", [18, 27, 114], "", [[r"\b4\b"]]),
    q("D02", "easy", "How many credits is one hour of practical work per week worth?", "0.5 credit.", [15], "", [[r"\b0?\.5\b", r"half"]]),
    q("D03", "easy", "Which hardware boards are used in the IoT labs?", "Raspberry Pi and Arduino.", [105], "", [[r"raspberry"], [r"arduino"]]),
    q("D04", "easy", "How many lectures and tutorials are in the Universal Human Values II course?", "28 lectures and 14 tutorials.", [65], "", [[r"\b28\b"], [r"\b14\b"]]),
    q("D05", "easy", "Which hashing algorithms are covered in Data and Internet Security?", "MD5, SHA1, SHA2 and SHA3.", [113], "", [[r"MD5"], [r"SHA"]]),
    q("D06", "hard", "How many students should one faculty mentor and one senior student buddy each look after?", "About 20 per mentor, about 5 per buddy.", [152], "", [[r"\b20\b"], [r"\b5\b"]]),
    q("D07", "hard", "Compare the number of courses and total credits of Basic Science and Engineering Science.", "Basic Science: 5 courses, 23 credits. Engineering Science: 6 courses, 22 credits.", [17], "", [[r"\b5\b"], [r"\b23\b"], [r"\b6\b"], [r"\b22\b"]]),
    q("D08", "hard", "Does the document give the same credits for Environmental Science everywhere?", "No: 0 in the tables, 3 on the syllabus page.", [20, 26, 89], "", [[r"\b0\b|zero"], [r"\b3\b"]]),
    q("D09", "hard", "In which semester is the Independent Project placed?", "The course list says Semester III, the semester table says Semester IV.", [19, 26, 99], "", [[r"\biii\b|\b3\b"], [r"\biv\b|\b4\b"]]),
    q("D10", "hard", "Which courses are taught in Semester VI?", "Data and Internet Security, Operating Systems, Computer Networks, Professional Elective II, Open Elective II.", [27], "", [[r"security"], [r"operating"], [r"network"], [r"professional elective"], [r"open elective"]]),
    q("D11", "absent", "What is the hostel fee per semester?", ABSTAIN, [], "", []),
    q("D12", "absent", "How many seats are approved for this programme?", ABSTAIN, [], "", []),
    q("D13", "absent", "What average salary do graduates of this programme earn?", ABSTAIN, [], "", []),
    q("D14", "absent", "How many credits is the Quantum Computing course?", ABSTAIN, [], "", []),
    q("D15", "absent", "Which professor teaches the Machine Learning course at IIT Hyderabad?", ABSTAIN, [], "", []),
    q("D16", "absent", "What is the weather like in New Delhi in December?", ABSTAIN, [], "", []),
]

# Added after the baseline, because the first 16 were too easy to tell candidate changes apart.
DEV_HARD = [
    q("D17", "hard", "Which semester has the lowest total number of credits, and what is that total?", "Semester VIII with 16 credits.", [27], "", [[r"\bviii\b|semester 8|eighth"], [r"\b16\b"]]),
    q("D18", "hard", "How do the total credits of Semester IV and Semester V compare?", "Semester IV 20.5, Semester V 22.", [26], "", [[r"20\.5"], [r"\b22\b"]]),
    q("D19", "hard", "Do students earn more credits from professional electives or from open electives, and how many from each?", "Professional 18, open 15.", [15, 18, 19], "", [[r"\b18\b"], [r"\b15\b"]]),
    q("D20", "hard", "Which basic science courses carry 5.5 credits, and in which semesters are they taught?", "Physics-I in Semester I and Chemistry-I in Semester II.", [17, 25], "", [[r"physics"], [r"chemistry"], [r"semester:? ?\(?i\b"], [r"\bii\b"]]),
    q("D21", "hard", "Compare Operating Systems and Computer Networks by credits and by weekly practical hours.", "Both 4 credits and 2 practical hours.", [18, 27, 114, 116], "", [[r"operating"], [r"network"], [r"\b4\b"], [r"\b2\b|\btwo\b"]]),
    q("D22", "hard", "How many hours do the Literature module and the Creative Practices module of the induction program get?", "30 and 49 hours.", [151], "", [[r"\b30\b"], [r"\b49\b"]]),
    q("D23", "hard", "Which audit courses are there, and in which semester is each one taught?", "Sports and Yoga (I), Environmental Science (IV), Indian Constitution (V).", [20], "", [[r"sports"], [r"environment"], [r"constitution"], [r"\biv\b"], [r"\bV\b"]]),
    q("D24", "hard", "Is the Design Thinking course placed in the same semester throughout the document?", "No: the course list says Semester II, the semester table says Semester I.", [16, 25], "", [[r"\bno\b|disagree|not (the same|consisten)|differ|inconsisten"], [r"\bii\b"], [r"semester:? ?i\b"]]),
    q("D25", "hard", "How do the weekly practical hours of Programming for Problem Solving and Applied Digital Logic Design differ?", "4 hours and 2 hours.", [17, 25], "", [[r"\b4\b|\bfour\b"], [r"\b2\b|\btwo\b"]]),
]

if __name__ == "__main__":
    assert [sum(x["difficulty"] == k for x in TEST) for k in ("easy", "hard", "absent")] == [10, 10, 5]
    for name, items in (("questions", TEST), ("dev_questions", DEV), ("dev_hard_questions", DEV_HARD)):
        (HERE / f"{name}.json").write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(name, len(items))
    with (HERE / "questions.csv").open("w", newline="", encoding="utf-8-sig") as out:
        table = csv.writer(out)
        table.writerow(["id", "difficulty", "question", "expected answer or abstention", "supporting PDF pages", "how it is judged"])
        table.writerows([q["id"], q["difficulty"], q["question"], q["expected"], " ".join(map(str, q["pages"])), q["criteria"]] for q in TEST)
