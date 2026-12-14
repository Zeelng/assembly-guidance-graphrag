# Assembly Guidance GraphRAG Advisor

[![Streamlit App](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://ar-dwis-guidance-graphrag.streamlit.app/)

**Live Interactive Demo:** [Launch Assembly Guidance GraphRAG Advisor](https://ar-dwis-guidance-graphrag.streamlit.app/) *(Demo Mode is read-only by default; click any Quick Test Step in the sidebar to run live Neo4j AuraDB retrieval.)*

An ontology-grounded **GraphRAG** decision support system for High-Mix, Low-Volume (HMLV) manual assembly authoring, powered by **Neo4j AuraDB** and **Streamlit** with empirical ergonomic guardrails and a closed-loop **Human-in-the-Loop** override audit trail.

---

## Why This System Exists

In HMLV electronics assembly, authoring Augmented Reality (AR) work instructions for every step is economically impractical—and rigid AR overlays can even increase cognitive load on simple tasks. Analysis of the underlying knowledge graph confirms a **selective-AR** distribution:

* **93.1%** (`2,122` steps) of labeled assembly steps are served by standard **Monitor** guidance.
* **6.9%** (`157` steps) require **AR on Head-Mounted Display (`ARonHMD`)**, concentrated in delicate prying/adhesive separation (`adhesive remover`: 50.0% AR rate, `plastic cards`: 35.0%) and proprietary precision tools (`y0 tri-point screwdriver`: 44.4%).
* **24.8%** (`39` of `157`) of `ARonHMD` steps have no structured `:Tool` or `:StepVerb` edges—their risk signals live inside unstructured instruction text (e.g., fragile ribbon cables, foil tape, logic board sockets).

Pure graph-structure link prediction struggles on sparse-edge steps. This prototype upgrades the workflow to **Hybrid GraphRAG**: combining local semantic vector search (`all-MiniLM-L6-v2`, 384-dim) with 1-hop Cypher ontology traversal, empirical ergonomic guardrails, and persistent human override logging.

---

## Architecture

```text
Instruction Author (Streamlit UI)
        │
        ▼
[1] Hybrid GraphRAG Retriever (src/graph_retriever.py)
    ├── Embeds new step text locally (all-MiniLM-L6-v2)
    ├── Vector search over 2,316 :Step nodes in Neo4j AuraDB
    └── 1-hop Cypher traversal (GuidanceDisplay, GuidanceLevel,
        Visualization, Tool, StepVerb, StepWarning, ProductGuide WC)
        │
        ▼
[2] Explainable Advisor & Guardrails (src/advisor.py)
    ├── Similarity-weighted consensus recommendation + traceable StepIds
    └── Empirical ergonomic guardrails (small fasteners, confined spaces,
        delicate ribbon cables/adhesives)
        │
        ▼
[3] Human-in-the-Loop Audit Loop (app.py -> Neo4j AuraDB)
    └── Author Approves or Overrides with rationale
        Writes (:AuthorDecision)-[:GROUNDED_IN]->(:Step) back to AuraDB
```

---

## Knowledge Graph Schema (Neo4j AuraDB)

* **Nodes:** `2,316` `:Step`, `195` `:ProductGuide`, `70` `:Tool`, `30` `:StepVerb`, `5` `:Visualization`, `3` `:GuidanceLevel`, `2` `:GuidanceDisplay`, `2` `:FrameOfReference`, `2` `:Tracker`, plus live `:AuthorDecision` audit nodes.
* **Key Relationships:** `HAS_STEP`, `REQUIRES_LEVEL`, `RECOMMENDED_DISPLAY`, `RECOMMENDED_VIZ`, `HAS_FRAME`, `USES_TRACKER`, `USES_TOOL`, `HAS_VERB`, and `GROUNDED_IN`.

---

## Run Locally

1. Clone the repository and create a virtual environment:
   ```bash
   python -m venv venv
   # Windows: .\venv\Scripts\Activate.ps1
   # macOS/Linux: source venv/bin/activate
   pip install -r requirements.txt
   ```
2. Create a `.env` file in the project root with your Neo4j AuraDB credentials:
   ```env
   NEO4J_URI=neo4j+s://<your-instance>.databases.neo4j.io
   NEO4J_USERNAME=<your-username>
   NEO4J_PASSWORD=<your-password>
   NEO4J_DATABASE=<your-database>
   ```
3. Launch the Streamlit interface:
   ```bash
   python -m streamlit run app.py
   ```

---

## Related Publications & Companion Project

* **Companion Project (Human Factors & LMM Learning Curves):** [ar-dwis-human-factors-analysis](https://zeelng.github.io/ar-dwis-human-factors-analysis/)
* Gan, Z. L., Musa, S. N., & Yap, H. J. (2025). Machine learning on assembly guidance system ontology for manufacturing assembly. *Proceedings of the Institution of Mechanical Engineers, Part B: Journal of Engineering Manufacture*. https://doi.org/10.1177/09544054251395468
* Gan, Z. L., Musa, S. N., & Yap, H. J. (2023). A review of the high-mix, low-volume manufacturing industry. *Applied Sciences*, 13(3), 1687. https://doi.org/10.3390/app13031687