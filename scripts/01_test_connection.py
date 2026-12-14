import os
from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv(override=True)

URI = os.environ["NEO4J_URI"]
AUTH = (os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"])
DATABASE = os.environ.get("NEO4J_DATABASE")

print(f"URI:      {URI}")
print(f"Username: {AUTH[0]}")
print(f"Database: {DATABASE}\n")

if not DATABASE:
    raise ValueError("NEO4J_DATABASE was not found in .env — check that .env is saved in the project root.")

with GraphDatabase.driver(URI, auth=AUTH) as driver:
    driver.verify_connectivity()
    records, _, _ = driver.execute_query(
        """
        MATCH (n)
        RETURN labels(n)[0] AS label, count(n) AS total
        ORDER BY total DESC
        """,
        database_=DATABASE,
    )

    print(f"Connected to AuraDB ({DATABASE}) successfully!\n")
    for r in records:
        print(f"  {r['label']:18s}: {r['total']}")