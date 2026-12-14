import os
from dotenv import load_dotenv
from neo4j import GraphDatabase
from sentence_transformers import SentenceTransformer

load_dotenv(override=True)

URI = os.environ["NEO4J_URI"]
AUTH = (os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"])
DATABASE = os.environ["NEO4J_DATABASE"]
MODEL_NAME = "all-MiniLM-L6-v2"


class AssemblyGraphRetriever:
    def __init__(self):
        self.model = SentenceTransformer(MODEL_NAME)
        self.driver = GraphDatabase.driver(URI, auth=AUTH)

    def close(self):
        self.driver.close()

    def retrieve_similar_steps(self, step_text: str, top_k: int = 5) -> list[dict]:
        """Hybrid GraphRAG retrieval: Vector search + 1-hop Cypher ontology traversal."""
        query_embedding = self.model.encode(
            step_text, normalize_embeddings=True
        ).tolist()

        cypher = """
        CALL db.index.vector.queryNodes('step_text_embeddings', $top_k, $embedding)
        YIELD node AS s, score
        OPTIONAL MATCH (s)-[:REQUIRES_LEVEL]->(gl:GuidanceLevel)
        OPTIONAL MATCH (s)-[:RECOMMENDED_DISPLAY]->(gd:GuidanceDisplay)
        OPTIONAL MATCH (s)-[:HAS_FRAME]->(fr:FrameOfReference)
        OPTIONAL MATCH (s)-[:USES_TRACKER]->(tr:Tracker)
        OPTIONAL MATCH (s)-[:RECOMMENDED_VIZ]->(viz:Visualization)
        OPTIONAL MATCH (s)-[:USES_TOOL]->(t:Tool)
        OPTIONAL MATCH (s)-[:HAS_VERB]->(sv:StepVerb)
        OPTIONAL MATCH (g:ProductGuide)-[:HAS_STEP]->(s)
        RETURN s.stepId AS stepId,
               round(score, 4) AS similarity,
               s.textRaw AS textRaw,
               s.stepWarning AS stepWarning,
               gl.guidanceLevel AS guidanceLevel,
               gd.guidanceDisplay AS guidanceDisplay,
               fr.frameOfReference AS frameOfReference,
               tr.tracker AS tracker,
               collect(DISTINCT viz.visualization) AS visualizations,
               collect(DISTINCT t.tool) AS tools,
               collect(DISTINCT sv.stepVerb) AS verbs,
               collect(DISTINCT g.title)[0] AS sampleGuide,
               collect(DISTINCT g.wc)[0] AS guideWC
        ORDER BY similarity DESC
        """

        records, _, _ = self.driver.execute_query(
            cypher,
            top_k=top_k,
            embedding=query_embedding,
            database_=DATABASE,
        )
        return [dict(r) for r in records]


if __name__ == "__main__":
    retriever = AssemblyGraphRetriever()
    try:
        test_step = (
            "Carefully peel up the foil tape and use a spudger to disconnect "
            "the delicate ribbon cable from the logic board socket."
        )
        print(f"Query Step:\n  \"{test_step}\"\n")
        results = retriever.retrieve_similar_steps(test_step, top_k=5)

        for i, r in enumerate(results, 1):
            print(f"--- Match #{i} | StepId: {r['stepId']} | Similarity: {r['similarity']} ---")
            print(f"  Guide:   {r['sampleGuide']} (WC: {r['guideWC']})")
            print(f"  Text:    {r['textRaw'][:110]}...")
            print(
                f"  Guidance:{r['guidanceLevel']} | Display: {r['guidanceDisplay']} "
                f"| Frame: {r['frameOfReference']} | Viz: {r['visualizations']}"
            )
            print(f"  Tools:   {r['tools']} | Verbs: {r['verbs']} | Warning: {r['stepWarning']}\n")
    finally:
        retriever.close()