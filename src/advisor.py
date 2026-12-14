import os
import json
from collections import defaultdict
from dotenv import load_dotenv
from graph_retriever import AssemblyGraphRetriever

load_dotenv(override=True)


# Empirical ergonomic guardrails derived from thesis Chapter 7 & Appendix B
ERGONOMIC_GUARDRAILS = [
    {
        "id": "HMD_SMALL_PARTS",
        "keywords": ["tiny", "small screw", "pentalobe", "tri-point", "2mm", "3mm", "micro", "smartphone"],
        "severity": "Warning",
        "message": "Small component / close working distance detected: HMD bulk can reduce visibility and tracking stability. Prefer Monitor (Digital Manual / On-Screen AR).",
        "suggest_display": "Monitor",
    },
    {
        "id": "HMD_CONFINED_SPACE",
        "keywords": ["inside the chassis", "confined", "heatsink", "underneath", "behind the board"],
        "severity": "Warning",
        "message": "Confined workspace or reflective/occluded geometry detected: HMD head-tracking may be unreliable. Verify before assigning ARonHMD.",
        "suggest_display": "Monitor",
    },
    {
        "id": "DELICATE_RIBBON_OR_ADHESIVE",
        "keywords": ["ribbon", "flex cable", "foil tape", "adhesive", "spudger", "socket", "antenna cable"],
        "severity": "Caution",
        "message": "Delicate connector/adhesive maneuver detected: high damage risk. Even if neighbors default to Photograph/Monitor, consider Video or On-Screen AR callouts.",
        "suggest_display": None,
    },
]


class AssemblyGuidanceAdvisor:
    def __init__(self):
        self.retriever = AssemblyGraphRetriever()

    def close(self):
        self.retriever.close()

    def _weighted_vote(self, neighbors: list[dict], field: str, is_list: bool = False):
        scores = defaultdict(float)
        total_weight = 0.0
        for n in neighbors:
            w = float(n.get("similarity", 0.0))
            val = n.get(field)
            if is_list and isinstance(val, list):
                for item in val:
                    if item:
                        scores[item] += w
                        total_weight += w
            elif val:
                scores[val] += w
                total_weight += w

        if not scores:
            return "Unknown", 0.0
        best_label, best_score = max(scores.items(), key=lambda kv: kv[1])
        confidence = round(best_score / total_weight, 3) if total_weight > 0 else 0.0
        return best_label, confidence

    def _check_guardrails(self, step_text: str) -> list[dict]:
        text_lower = step_text.lower()
        triggered = []
        for rule in ERGONOMIC_GUARDRAILS:
            hits = [kw for kw in rule["keywords"] if kw in text_lower]
            if hits:
                triggered.append({
                    "ruleId": rule["id"],
                    "severity": rule["severity"],
                    "matchedKeywords": hits,
                    "message": rule["message"],
                    "suggestDisplay": rule["suggest_display"],
                })
        return triggered

    def advise(self, step_text: str, top_k: int = 5) -> dict:
        neighbors = self.retriever.retrieve_similar_steps(step_text, top_k=top_k)

        display, disp_conf = self._weighted_vote(neighbors, "guidanceDisplay")
        level, lvl_conf = self._weighted_vote(neighbors, "guidanceLevel")
        frame, _ = self._weighted_vote(neighbors, "frameOfReference")
        viz, viz_conf = self._weighted_vote(neighbors, "visualizations", is_list=True)

        guardrails = self._check_guardrails(step_text)

        # Apply hard ergonomic guardrail if HMD was recommended on small/confined parts
        guardrail_applied = False
        for g in guardrails:
            if g["suggestDisplay"] == "Monitor" and display == "ARonHMD":
                display = "Monitor"
                frame = "ScreenFixed"
                guardrail_applied = True

        evidence_ids = [n["stepId"] for n in neighbors]
        avg_sim = round(
            sum(n["similarity"] for n in neighbors) / len(neighbors), 3
        ) if neighbors else 0.0

        rationale = (
            f"Grounded in top-{len(neighbors)} similar AuraDB steps "
            f"(StepIds: {evidence_ids}, avg similarity {avg_sim}). "
            f"Graph consensus recommends {display} ({disp_conf*100:.0f}% vote) "
            f"with {viz} at {level}."
        )
        if guardrail_applied:
            rationale += " Ergonomic guardrail downgraded ARonHMD to Monitor due to visibility/tracking risk."

        return {
            "queryStep": step_text,
            "recommendation": {
                "guidanceDisplay": display,
                "guidanceLevel": level,
                "visualization": viz,
                "frameOfReference": frame,
                "displayConfidence": disp_conf,
                "avgSimilarity": avg_sim,
                "guardrailApplied": guardrail_applied,
            },
            "ergonomicFlags": guardrails,
            "rationale": rationale,
            "evidence": neighbors,
        }

    def log_human_decision(
        self,
        step_text: str,
        ai_display: str,
        final_display: str,
        final_viz: str,
        decision_type: str,
        override_reason: str,
        evidence_step_ids: list[int],
    ) -> str:
        """Write an Approve/Override audit node back into Neo4j AuraDB."""
        cypher = """
        CREATE (d:AuthorDecision {
            decisionId: randomUUID(),
            timestamp: datetime(),
            queryStepText: $step_text,
            aiRecommendedDisplay: $ai_display,
            finalDisplay: $final_display,
            finalVisualization: $final_viz,
            decisionType: $decision_type,
            overrideReason: $override_reason
        })
        WITH d
        UNWIND $evidence_ids AS sid
        MATCH (s:Step {stepId: sid})
        MERGE (d)-[:GROUNDED_IN]->(s)
        RETURN d.decisionId AS decisionId
        """
        records, _, _ = self.retriever.driver.execute_query(
            cypher,
            step_text=step_text,
            ai_display=ai_display,
            final_display=final_display,
            final_viz=final_viz,
            decision_type=decision_type,
            override_reason=override_reason,
            evidence_ids=evidence_step_ids,
            database_=os.environ["NEO4J_DATABASE"],
        )
        return records[0]["decisionId"]


if __name__ == "__main__":
    advisor = AssemblyGuidanceAdvisor()
    try:
        sample = (
            "Carefully peel up the foil tape and use a spudger to disconnect "
            "the delicate ribbon cable from the logic board socket."
        )
        result = advisor.advise(sample, top_k=5)
        print("\n=== RECOMMENDATION ===")
        print(json.dumps(result["recommendation"], indent=2))
        print("\n=== ERGONOMIC FLAGS ===")
        print(json.dumps(result["ergonomicFlags"], indent=2))
        print("\n=== RATIONALE ===")
        print(result["rationale"])
    finally:
        advisor.close()