"""POC 2: verify Neo4j connectivity, APOC, and persistence.

Usage (password comes from the environment, never argv):
  set -a; . ./.env; set +a
  .venv/bin/python pocs/poc2/connect_test.py write   # connect, APOC, write check node
  .venv/bin/python pocs/poc2/connect_test.py read    # confirm check node still exists
  .venv/bin/python pocs/poc2/connect_test.py clean   # delete check node
"""
import os
import sys

from neo4j import GraphDatabase

URI = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
USER = os.environ.get("NEO4J_USER", "neo4j")
PASSWORD = os.environ["NEO4J_PASSWORD"]
mode = sys.argv[1] if len(sys.argv) > 1 else "write"

with GraphDatabase.driver(URI, auth=(USER, PASSWORD)) as driver:
    driver.verify_connectivity()
    with driver.session() as s:
        if mode == "write":
            print("RETURN 1 ->", s.run("RETURN 1 AS x").single()["x"])
            print("Neo4j version ->", s.run(
                "CALL dbms.components() YIELD versions RETURN versions[0] AS v"
            ).single()["v"])
            print("APOC version ->", s.run("RETURN apoc.version() AS v").single()["v"])
            s.run("MERGE (n:Poc2Check {id: 'poc2'}) SET n.written = datetime()")
            print("wrote Poc2Check node")
        elif mode == "read":
            rec = s.run("MATCH (n:Poc2Check {id: 'poc2'}) RETURN n.written AS w").single()
            print("Poc2Check present ->", rec is not None, rec["w"] if rec else "")
            sys.exit(0 if rec else 1)
        elif mode == "clean":
            n = s.run(
                "MATCH (n:Poc2Check) DETACH DELETE n RETURN count(n) AS c"
            ).single()["c"]
            print("deleted Poc2Check nodes ->", n)
