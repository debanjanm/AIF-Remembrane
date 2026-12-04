"""Fact-extraction eval: does MemoryExtractor keep what matters and skip the rest?

    python -m evals.extraction [--data evals/data/extraction.jsonl] [--model anthropic/claude-3.5-haiku]

Needs OPENROUTER_API_KEY (costs a few cents: one call per case). Each case in the JSONL has a
conversation, `expect` (a list of facts; a fact counts as recalled when some extracted fact
contains ALL its keywords, case-insensitive), `forbid` (strings that must not appear in any
extracted fact: stale values and hallucinations) and, for chit-chat, `expect_empty`.

Reports fact recall, forbidden-string hits, and how often chit-chat wrongly produced facts.
Output: a table plus artifacts/extraction_eval.json. Scoring is keyword-based on purpose: cheap,
deterministic and easy to read, but it will miss paraphrases, so read the misses.
"""

import argparse
import asyncio
import json
from pathlib import Path

from ai.models.memory import MemoryScope
from ai.models.message import Message, Role
from ai.pipeline.extractor import MemoryExtractor

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA = ROOT / "evals" / "data" / "extraction.jsonl"


def load_cases(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def to_messages(lines: list[str]) -> list[Message]:
    out = []
    for line in lines:
        who, _, text = line.partition(": ")
        out.append(Message(role=Role.USER if who.strip().lower() == "user" else Role.ASSISTANT, content=text))
    return out


def score_case(case: dict, facts: list[str]) -> dict:
    low = [f.lower() for f in facts]
    # a fact is recalled if ONE extracted fact holds all keywords (not spread across facts)
    recalled = [any(all(k.lower() in f for k in kws) for f in low) for kws in case["expect"]]
    forbidden = [w for w in case.get("forbid", []) if any(w.lower() in f for f in low)]
    return {"id": case["id"], "facts": facts, "expected": len(recalled), "recalled": sum(recalled),
            "missed": [kws for kws, ok in zip(case["expect"], recalled) if not ok],
            "forbidden_hits": forbidden, "empty_case": bool(case.get("expect_empty")),
            "spurious": bool(case.get("expect_empty")) and bool(facts)}


def summarize(results: list[dict]) -> dict:
    exp = sum(r["expected"] for r in results)
    empties = [r for r in results if r["empty_case"]]
    return {
        "cases": len(results), "facts_expected": exp, "facts_recalled": sum(r["recalled"] for r in results),
        "recall": round(sum(r["recalled"] for r in results) / exp, 3) if exp else None,
        "forbidden_hits": sum(len(r["forbidden_hits"]) for r in results),
        "chitchat_cases": len(empties), "chitchat_with_spurious_facts": sum(r["spurious"] for r in empties),
    }


async def run(cases: list[dict], extractor: MemoryExtractor) -> list[dict]:
    scope = MemoryScope(user_id="eval")
    results = []
    for case in cases:
        facts = await extractor.extract(to_messages(case["conversation"]), scope)
        results.append(score_case(case, [f.content for f in facts]))
    return results


async def main_async(args) -> None:
    from ai.clients.openrouter import OpenRouterClient
    from ai.config.settings import Settings

    settings = Settings()
    if args.model:
        settings.llm_model = args.model
    async with OpenRouterClient(settings) as llm:
        results = await run(load_cases(args.data), MemoryExtractor(llm))
    s = summarize(results)
    for r in results:
        print(f"{r['id']:<14} recalled {r['recalled']}/{r['expected']}"
              + (f"  FORBIDDEN {r['forbidden_hits']}" if r["forbidden_hits"] else "")
              + ("  SPURIOUS" if r["spurious"] else ""))
    print(f"\nrecall {s['recall']}  ({s['facts_recalled']}/{s['facts_expected']}), forbidden hits {s['forbidden_hits']}, "
          f"chit-chat with facts {s['chitchat_with_spurious_facts']}/{s['chitchat_cases']}")
    out = ROOT / "artifacts" / "extraction_eval.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"summary": s, "results": results}, indent=2))
    print(f"results: {out}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA)
    ap.add_argument("--model", help="override LLM_MODEL for this run")
    asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    main()
