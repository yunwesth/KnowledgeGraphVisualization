// POC 4 — parameterized queries for the three dashboard questions.
// Parsed by run_queries.py: blocks start with "// @setup <name>" or "// @query <name>".
// Never select a standard by code alone outside tests: codes repeat across jurisdictions.

// @setup idx_framework_jur_subj
CREATE INDEX idx_framework_jur_subj IF NOT EXISTS FOR (f:StandardsFramework) ON (f.jurisdiction, f.academicSubject)

// @setup idx_item_jurisdiction
CREATE INDEX idx_item_jurisdiction IF NOT EXISTS FOR (s:StandardsFrameworkItem) ON (s.jurisdiction)

// @setup idx_item_code
CREATE INDEX idx_item_code IF NOT EXISTS FOR (s:StandardsFrameworkItem) ON (s.statementCode)

// ---------------------------------------------------------------------------
// Q1 — browse standards by jurisdiction + subject (+ grade, domain, status)
// $status / $grade / $domain may be null. Grade is filtered after anchoring
// because list membership cannot use an index.
// ---------------------------------------------------------------------------

// @query Q1_browse
MATCH (f:StandardsFramework {jurisdiction: $jurisdiction, academicSubject: $subject})
WHERE $status IS NULL OR f.adoptionStatus = $status
MATCH p = (f)-[:hasChild*1..10]->(s:StandardsFrameworkItem)
WHERE s.normalizedStatementType = 'Standard'
  AND ($grade IS NULL OR $grade IN s.gradeLevel)
WITH f, s, [n IN nodes(p)[1..-1] | coalesce(n.statementCode, n.name, left(n.description, 60))] AS ancestors
WHERE $domain IS NULL OR any(a IN ancestors WHERE toLower(a) CONTAINS toLower($domain))
RETURN s.identifier AS id, f.name AS framework, f.adoptionStatus AS status,
       s.statementCode AS code, left(s.description, 160) AS description,
       s.gradeLevel AS grade, ancestors
ORDER BY code
LIMIT $limit

// @query Q1_count
MATCH (f:StandardsFramework {jurisdiction: $jurisdiction, academicSubject: $subject})
WHERE $status IS NULL OR f.adoptionStatus = $status
MATCH p = (f)-[:hasChild*1..10]->(s:StandardsFrameworkItem)
WHERE s.normalizedStatementType = 'Standard'
  AND ($grade IS NULL OR $grade IN s.gradeLevel)
WITH s, [n IN nodes(p)[1..-1] | coalesce(n.statementCode, n.name, left(n.description, 60))] AS ancestors
WHERE $domain IS NULL OR any(a IN ancestors WHERE toLower(a) CONTAINS toLower($domain))
RETURN count(DISTINCT s) AS total

// ---------------------------------------------------------------------------
// Q2 — learning components behind a standard
// ---------------------------------------------------------------------------

// Helper: find the exact standard(s) behind a (jurisdiction, code) pair, best-supported first.
// @query Find_standard
MATCH (s:StandardsFrameworkItem {jurisdiction: $jurisdiction, statementCode: $code})
RETURN s.identifier AS id,
       count { (s)<-[:supports]-(:LearningComponent) } AS components,
       count { (s)-[:hasStandardAlignment]->() } AS aligned
ORDER BY components DESC, aligned DESC
LIMIT 20

// @query Q2_count
MATCH (s:StandardsFrameworkItem {identifier: $id})
RETURN count { (s)<-[:supports]-(:LearningComponent) } AS components

// One row per supporting component (none -> zero rows), with its mastery thresholds if any.
// @query Q2_components
MATCH (s:StandardsFrameworkItem {identifier: $id})<-[:supports]-(lc:LearningComponent)
WITH s, lc ORDER BY lc.identifier LIMIT $limit
OPTIONAL MATCH (lc)-[:hasMasteryThreshold]->(mt:MasteryThreshold)
RETURN s.identifier AS standard_id, lc.identifier AS lc_id, left(lc.description, 200) AS description,
       collect(mt {.gradeLevel, .alignedItemCount, .masteryThreshold50, .masteryThreshold67}) AS mastery

// Reverse: every standard (across jurisdictions) one component supports.
// @query Q2_reverse
MATCH (lc:LearningComponent {identifier: $id})-[:supports]->(s:StandardsFrameworkItem)
RETURN s.identifier AS id, s.jurisdiction AS jurisdiction, s.statementCode AS code,
       left(s.description, 120) AS description
ORDER BY jurisdiction, code
LIMIT $limit

// ---------------------------------------------------------------------------
// Q3 — progression / prerequisite path (Common Core math only, via alignment)
// Two steps: resolve anchors, then expand a bounded subgraph. Never enumerate paths.
// ---------------------------------------------------------------------------

// A Multi-State item is its own anchor; a state item anchors to what it aligns with.
// @query Q3_anchors
MATCH (s:StandardsFrameworkItem {identifier: $id})
OPTIONAL MATCH (s)-[:hasStandardAlignment]->(a:StandardsFrameworkItem)
WITH s, collect(DISTINCT a) AS aligned
WITH CASE WHEN s.jurisdiction = 'Multi-State' THEN [s] ELSE aligned END AS anchors
UNWIND anchors AS anchor
RETURN anchor.identifier AS anchor_id, anchor.statementCode AS code,
       anchor.academicSubject AS subject,
       EXISTS { (anchor)-[:buildsTowards]-() } AS in_progression

// Distinct nodes/edges forward (builds toward) and backward (prerequisites), depth- and node-capped.
// NOTE: apoc.path.subgraphAll returns EVERY relationship between the collected nodes (e.g. relatesTo),
// not just the traversed type, so edges are filtered to buildsTowards here.
// @query Q3_progression
MATCH (a:StandardsFrameworkItem {identifier: $anchor})
CALL apoc.path.subgraphAll(a, {relationshipFilter: 'buildsTowards>', maxLevel: $depth, limit: $node_cap})
YIELD nodes AS f_nodes, relationships AS f_rels
CALL apoc.path.subgraphAll(a, {relationshipFilter: '<buildsTowards', maxLevel: $depth, limit: $node_cap})
YIELD nodes AS b_nodes, relationships AS b_rels
RETURN [n IN f_nodes | n {.identifier, .statementCode, .gradeLevel}] AS forward_nodes,
       [r IN f_rels WHERE type(r) = 'buildsTowards' | [startNode(r).identifier, endNode(r).identifier]] AS forward_edges,
       [n IN b_nodes | n {.identifier, .statementCode, .gradeLevel}] AS backward_nodes,
       [r IN b_rels WHERE type(r) = 'buildsTowards' | [startNode(r).identifier, endNode(r).identifier]] AS backward_edges

// @query Q3_shortest
MATCH (a:StandardsFrameworkItem {identifier: $from}), (b:StandardsFrameworkItem {identifier: $to})
MATCH p = shortestPath((a)-[:buildsTowards*..12]->(b))
RETURN [n IN nodes(p) | n.statementCode] AS chain, length(p) AS hops
