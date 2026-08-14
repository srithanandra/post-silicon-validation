"""Knowledge Agent — finds the relevant material.

Thin agent wrapper over the KnowledgeBase retrieval, plus a convenience the
generative agents call directly via ctx.kb. As a run step it warms the index
and records what the corpus can offer for the run's intent; as a handle it
answers ad-hoc queries with grounded, citation-carrying context.
"""
from __future__ import annotations

from .base import Agent, RunContext, StepOutput, StepRecord
from .knowledge_base import KnowledgeBase


class KnowledgeAgent(Agent):
    name = "knowledge"

    def run(self, ctx: RunContext, step: StepRecord) -> StepOutput:
        kb: KnowledgeBase = ctx.kb or KnowledgeBase()
        query = step.params.get("query") or ctx.blackboard.get("intent") or "device identification"
        hit = kb.search(query, k=step.params.get("k", 5))
        ctx.blackboard["kb_context"] = hit["context"]
        ctx.log(f"retrieved {len(hit['results'])} chunks for '{query}'", step.id)
        return StepOutput.ok(
            f"knowledge: {len(hit['results'])} chunk(s) for '{query}'",
            payload={"sources": [r["source"] for r in hit["results"]],
                     "top_score": hit["results"][0]["score"] if hit["results"] else 0},
        )
