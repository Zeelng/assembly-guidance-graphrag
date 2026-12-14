import os
from dotenv import load_dotenv
from neo4j import GraphDatabase
from sentence_transformers import SentenceTransformer

load_dotenv(override=True)

URI = os.environ["NEO4J_URI"]
AUTH = (os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"])
DATABASE = os.environ["NEO4J_DATABASE"]

MODEL_NAME = "all-MiniLM-L6-v2"   # 384-dimensional, free, runs locally
BATCH_SIZE = 200

print(f"Loading embedding model ({MODEL_NAME})...")
model = SentenceTransformer(MODEL_NAME)

with GraphDatabase.driver(URI, auth=AUTH) as driver:
    driver.verify_connectivity()

    # 1. Create the vector index in AuraDB (if not already present)
    driver.execute_query(
        """
        CREATE VECTOR INDEX step_text_embeddings IF NOT EXISTS
        FOR (s:Step) ON (s.embedding)
        OPTIONS {indexConfig: {
            `vector.dimensions`: 384,
            `vector.similarity_function`: 'cosine'
        }}
        """,
        database_=DATABASE,
    )
    print("Vector index 'step_text_embeddings' ready.")

    # 2. Fetch all 2,316 steps from AuraDB
    records, _, _ = driver.execute_query(
        """
        MATCH (s:Step)
        WHERE s.textRaw IS NOT NULL
        RETURN s.stepId AS stepId, s.textRaw AS textRaw
        ORDER BY s.stepId
        """,
        database_=DATABASE,
    )
    print(f"Fetched {len(records)} steps. Generating embeddings...")

    # 3. Compute embeddings locally in one fast batch
    step_ids = [r["stepId"] for r in records]
    texts = [r["textRaw"] for r in records]
    embeddings = model.encode(texts, show_progress_bar=True, normalize_embeddings=True)

    # 4. Write embeddings back to AuraDB in batches of 200
    rows = [
        {"stepId": sid, "embedding": emb.tolist()}
        for sid, emb in zip(step_ids, embeddings)
    ]

    for i in range(0, len(rows), BATCH_SIZE):
        batch = rows[i : i + BATCH_SIZE]
        driver.execute_query(
            """
            UNWIND $rows AS row
            MATCH (s:Step {stepId: row.stepId})
            CALL db.create.setNodeVectorProperty(s, 'embedding', row.embedding)
            """,
            rows=batch,
            database_=DATABASE,
        )
        print(f"  Uploaded {min(i + BATCH_SIZE, len(rows))} / {len(rows)} embeddings...")

    # 5. Verify index status
    idx_records, _, _ = driver.execute_query(
        "SHOW VECTOR INDEXES YIELD name, state, populationPercent RETURN name, state, populationPercent",
        database_=DATABASE,
    )
    print("\nVector Index Status:")
    for r in idx_records:
        print(f"  {r['name']} | state={r['state']} | population={r['populationPercent']}%")