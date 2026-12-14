import os
import sys
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv(override=True)

# Allow importing modules from src/
sys.path.append(os.path.join(os.path.dirname(__file__), "src"))
from advisor import AssemblyGuidanceAdvisor

st.set_page_config(
    page_title="Assembly Guidance GraphRAG Advisor",
    page_icon="🔧",
    layout="wide",
)


@st.cache_resource
def get_advisor():
    return AssemblyGuidanceAdvisor()


def fetch_recent_decisions(advisor: AssemblyGuidanceAdvisor, limit: int = 10) -> pd.DataFrame:
    cypher = """
    MATCH (d:AuthorDecision)
    OPTIONAL MATCH (d)-[:GROUNDED_IN]->(s:Step)
    RETURN toString(d.timestamp) AS timestamp,
           d.decisionType AS decision,
           d.aiRecommendedDisplay AS aiDisplay,
           d.finalDisplay AS finalDisplay,
           d.finalVisualization AS finalViz,
           d.overrideReason AS reason,
           collect(s.stepId) AS evidenceSteps,
           left(d.queryStepText, 70) AS stepSnippet
    ORDER BY timestamp DESC
    LIMIT $limit
    """
    records, _, _ = advisor.retriever.driver.execute_query(
        cypher,
        limit=limit,
        database_=os.environ["NEO4J_DATABASE"],
    )
    return pd.DataFrame([dict(r) for r in records])


advisor = get_advisor()

# --- Header ---
st.title("🔧 Assembly Guidance GraphRAG Advisor")
st.caption(
    "Ontology-grounded decision support powered by Neo4j AuraDB (2,316 assembly steps) "
    "with explainable ergonomic guardrails and human-in-the-loop override logging."
)

# --- Sidebar: Settings, Write Guard & Presets ---
with st.sidebar:
    st.header("Settings")
    top_k = st.slider("Retrieved Graph Neighbors (Top-K)", min_value=3, max_value=10, value=5)

    st.divider()
    st.subheader("Write Access")
    entered_pin = st.text_input("Author PIN (optional)", type="password")
    expected_pin = os.environ.get("AUTHOR_PIN", "")
    can_write_db = bool(expected_pin) and (entered_pin == expected_pin)

    if can_write_db:
        st.success("Live AuraDB write unlocked.")
    else:
        st.caption("Demo Mode: decisions stay in your browser session (read-only AuraDB).")

    st.divider()
    st.subheader("Quick Test Steps")
    presets = {
        "Delicate Ribbon Cable": (
            "Carefully peel up the foil tape and use a spudger to disconnect "
            "the delicate ribbon cable from the logic board socket."
        ),
        "Tiny Screw (HMD Guardrail)": (
            "Use a Y0 tri-point screwdriver to remove the four tiny 2mm screws "
            "securing the smartphone logic board."
        ),
        "Adhesive Separation": (
            "Apply adhesive remover along the edges and slide plastic cards "
            "underneath the battery to pry it loose from the chassis."
        ),
    }
    for label, text in presets.items():
        if st.button(label, use_container_width=True):
            st.session_state["step_input"] = text

# --- Main Input ---
step_text = st.text_area(
    "Paste a new assembly or disassembly step:",
    key="step_input",
    height=100,
    placeholder="e.g., Use a spudger to lift the display data cable straight up from its socket on the logic board.",
)

if st.button("Analyze Step with GraphRAG", type="primary"):
    if not step_text.strip():
        st.warning("Please enter an assembly step first.")
    else:
        with st.spinner("Querying Neo4j AuraDB vector index + ontology graph..."):
            st.session_state["last_result"] = advisor.advise(step_text.strip(), top_k=top_k)

# --- Display Results ---
if "last_result" in st.session_state:
    res = st.session_state["last_result"]
    rec = res["recommendation"]

    st.divider()
    st.subheader("1. GraphRAG Recommendation")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Display Mode", rec["guidanceDisplay"])
    c2.metric("Guidance Level", rec["guidanceLevel"])
    c3.metric("Visualization", rec["visualization"])
    c4.metric(
        "Consensus / Similarity",
        f"{rec['displayConfidence']*100:.0f}%",
        delta=f"Avg sim: {rec['avgSimilarity']}",
    )

    st.info(res["rationale"])

    # Ergonomic Guardrails
    if res["ergonomicFlags"]:
        st.subheader("2. Ergonomic Guardrail Alerts")
        for flag in res["ergonomicFlags"]:
            msg = f"**{flag['ruleId']}** *(matched: {', '.join(flag['matchedKeywords'])})* — {flag['message']}"
            if flag["severity"] == "Warning":
                st.warning(msg)
            else:
                st.info(msg)

    # Traceable Graph Evidence
    st.subheader("3. Traceable AuraDB Graph Evidence")
    ev_df = pd.DataFrame(res["evidence"])
    display_cols = [
        "stepId",
        "similarity",
        "sampleGuide",
        "guideWC",
        "guidanceDisplay",
        "guidanceLevel",
        "visualizations",
        "tools",
        "stepWarning",
        "textRaw",
    ]
    st.dataframe(ev_df[display_cols], use_container_width=True, hide_index=True)

    # --- Human-in-the-Loop Override Panel ---
    st.divider()
    st.subheader("4. Human-in-the-Loop Author Decision")
    if can_write_db:
        st.caption(
            "Live Mode: decisions are persisted as (:AuthorDecision)-[:GROUNDED_IN]->(:Step) nodes in AuraDB."
        )
    else:
        st.caption(
            "Demo Mode: test Approve/Override safely in your browser session without modifying the live AuraDB graph."
        )

    col_a, col_b = st.columns(2)
    with col_a:
        decision_type = st.radio("Decision", ["Approve", "Override"], horizontal=True)
        final_display = st.selectbox(
            "Final Display Mode",
            ["Monitor", "ARonHMD"],
            index=0 if rec["guidanceDisplay"] == "Monitor" else 1,
        )
    with col_b:
        viz_options = ["Photograph", "Drawing", "Video", "AuxiliaryModelARViz", "ProductModelARViz"]
        default_viz_idx = viz_options.index(rec["visualization"]) if rec["visualization"] in viz_options else 0
        final_viz = st.selectbox("Final Visualization", viz_options, index=default_viz_idx)
        override_reason = st.text_input(
            "Rationale / Override Reason",
            value="Confirmed graph consensus" if decision_type == "Approve" else "",
            placeholder="e.g., HMD lowers visibility for small screws; AR tracking unreliable on heatsink",
        )

    button_label = "Save Decision to AuraDB" if can_write_db else "Log Decision (Demo Mode)"
    if st.button(button_label, type="secondary"):
        evidence_ids = [int(n["stepId"]) for n in res["evidence"]]
        reason_text = override_reason.strip() or "No reason provided"

        if can_write_db:
            decision_id = advisor.log_human_decision(
                step_text=res["queryStep"],
                ai_display=rec["guidanceDisplay"],
                final_display=final_display,
                final_viz=final_viz,
                decision_type=decision_type,
                override_reason=reason_text,
                evidence_step_ids=evidence_ids,
            )
            st.success(f"Persisted **{decision_type}** decision to AuraDB (Decision ID: `{decision_id}`).")
        else:
            st.session_state.setdefault("demo_decisions", []).insert(0, {
                "timestamp": "Session (Demo)",
                "decision": decision_type,
                "aiDisplay": rec["guidanceDisplay"],
                "finalDisplay": final_display,
                "finalViz": final_viz,
                "reason": reason_text,
                "evidenceSteps": evidence_ids,
                "stepSnippet": res["queryStep"][:70],
            })
            st.info(
                f"Logged **{decision_type}** in Demo Mode (local browser session only). "
                "Enter the Author PIN in the sidebar to persist to AuraDB."
            )

# --- Audit Log Viewer ---
st.divider()
st.subheader("Recent Author Decisions (Session + AuraDB Audit Trail)")
try:
    log_df = fetch_recent_decisions(advisor, limit=10)
    demo_df = pd.DataFrame(st.session_state.get("demo_decisions", []))

    if not demo_df.empty and not log_df.empty:
        combined_df = pd.concat([demo_df, log_df], ignore_index=True)
    elif not demo_df.empty:
        combined_df = demo_df
    else:
        combined_df = log_df

    if combined_df.empty:
        st.caption("No decisions logged yet. Analyze a step above and log a decision.")
    else:
        st.dataframe(combined_df, use_container_width=True, hide_index=True)
except Exception as e:
    st.error(f"Could not fetch audit log: {e}")