"""The extraction eval's scoring and loading, with no LLM."""
from evals.extraction import DEFAULT_DATA, load_cases, score_case, summarize, to_messages


def test_dataset_is_well_formed():
    cases = load_cases(DEFAULT_DATA)
    assert len(cases) >= 10 and len({c["id"] for c in cases}) == len(cases)
    for c in cases:
        assert c["conversation"] and ("expect" in c) and all(isinstance(k, list) for k in c["expect"])


def test_to_messages_splits_roles():
    msgs = to_messages(["User: hi there", "Assistant: hello"])
    assert [m.role.value for m in msgs] == ["user", "assistant"] and msgs[0].content == "hi there"


def test_score_requires_all_keywords_in_one_fact_and_flags_forbidden():
    case = {"id": "x", "expect": [["spark", "scala"], ["pune"]], "forbid": ["java"]}
    r = score_case(case, ["The user writes Spark jobs in Scala.", "The user also likes Java."])
    assert (r["recalled"], r["expected"]) == (1, 2) and r["forbidden_hits"] == ["java"]
    split = score_case(case, ["The user uses Spark.", "The user uses Scala."])
    assert split["recalled"] == 0


def test_summary_counts_spurious_chitchat():
    ok = score_case({"id": "a", "expect": [["x"]]}, ["x"])
    chat = score_case({"id": "b", "expect": [], "expect_empty": True}, ["The user said hi"])
    s = summarize([ok, chat])
    assert s["recall"] == 1.0 and s["chitchat_with_spurious_facts"] == 1
