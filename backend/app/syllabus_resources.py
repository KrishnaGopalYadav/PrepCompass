"""Curated crosswalk from syllabus nodes to reusable study sources.

Links are navigation/relevance hints, not endorsements or syllabus completeness claims.
Only source IDs already present in the curated resource registry are returned.
"""
from app import db as sqlite3
from datetime import datetime, timezone


# node_id, topic_id, source_id, relevance, rationale
LINKS = [
    ("cse-pre-current", "gs.history_culture.modern_india", "pib", "high", "Use official releases for current national policy and programme context."),
    ("cse-pre-current", "gs.international_relations.bilateral", "mea", "high", "Use official statements for bilateral and multilateral developments."),
    ("cse-pre-current", "gs.polity_governance.governance", "upsc-notifications", "medium", "Track official examination notices and policy documents."),
    ("cse-pre-history", "gs.history_culture.ancient_india", "ncert-textbooks", "high", "Build the historical foundation from NCERT textbooks."),
    ("cse-pre-history", "gs.history_culture.modern_india", "ncert-textbooks", "high", "Use NCERT as a foundation; supplement with primary archival sources."),
    ("cse-pre-geography", "gs.geography.physical_geography", "ncert-textbooks", "high", "Core physical geography concepts and diagrams."),
    ("cse-pre-geography", "gs.geography.indian_geography", "data-gov-in", "medium", "Official datasets for population, resources and regional indicators."),
    ("cse-pre-geography", "gs.geography.physical_geography", "imd", "high", "Official meteorological and climate observations."),
    ("cse-pre-polity", "gs.polity_governance.constitution", "indiacode", "high", "Primary text of Central Acts and amendments."),
    ("cse-pre-polity", "gs.polity_governance.executive_judiciary", "supreme-court", "high", "Primary judgments and constitutional interpretation."),
    ("cse-pre-polity", "gs.polity_governance.governance", "prs", "medium", "Secondary legislative analysis; verify against primary law."),
    ("cse-pre-economy", "gs.economy.macro", "economic-survey", "high", "Official macroeconomic analysis and sector chapters."),
    ("cse-pre-economy", "gs.economy.banking", "rbi-publications", "high", "Monetary policy, banking and financial stability publications."),
    ("cse-pre-economy", "gs.economy.public_finance", "indiabudget", "high", "Union Budget documents and fiscal statements."),
    ("cse-pre-environment", "gs.environment.biodiversity", "moefcc", "high", "Official biodiversity, conservation and environmental policy material."),
    ("cse-pre-environment", "gs.environment.forests", "fsi-isfr", "high", "Forest cover, tree cover and related official assessment material."),
    ("cse-pre-science", "gs.science_technology.space", "isro", "high", "Official space missions and science/technology updates."),
    ("cse-mains-gs1", "gs.history_culture.art_architecture", "ncert-textbooks", "high", "Foundation reading for culture, history and society."),
    ("cse-mains-gs2", "gs.polity_governance.governance", "prs", "medium", "Legislative briefs and policy analysis; corroborate with primary sources."),
    ("cse-mains-gs2", "gs.polity_governance.constitution", "supreme-court", "high", "Primary constitutional judgments and case law."),
    ("cse-mains-gs3", "gs.economy.public_finance", "indiabudget", "high", "Budget, expenditure and fiscal policy evidence."),
    ("cse-mains-gs3", "gs.environment.climate", "moefcc", "high", "Climate policy, commitments and environmental governance."),
    ("cse-mains-gs3", "gs.security_disaster.disaster_risk", "imd", "medium", "Official climate and hazard bulletins for disaster context."),
    ("cse-mains-gs4", "gs.ethics.ethics_foundations", "prs", "low", "Use as contextual case material, not as an ethics syllabus authority."),
    ("ifos-forestry-silvi", "ifos.forestry.silviculture", "icfre-nirantar", "high", "Research and technical publications relevant to silviculture."),
    ("ifos-forestry-agro", "ifos.forestry.agroforestry", "moefcc", "high", "Official forestry, social forestry and agroforestry programmes."),
    ("ifos-forestry-soils", "ifos.forestry.forest_soils", "icfre-nirantar", "high", "Research material on forest soils, watershed and restoration."),
    ("ifos-forestry-mgmt", "ifos.forestry.forest_management", "fsi-isfr", "high", "Forest assessment data and management context."),
    ("ifos-forestry-protect", "ifos.forestry.forest_protection", "moefcc", "high", "Forest protection, wildlife and conservation policy."),
    ("ifos-forestry-protect", "ifos.forestry.wildlife_biology", "moefcc", "high", "Official wildlife conservation material."),
    ("ifos-forestry-law", "ifos.forestry.forest_law", "indiacode", "high", "Primary legal texts; check amendments and commencement."),
    ("ifos-geology-general", "ifos.geology.general_geology", "ncert-textbooks", "medium", "Foundation concepts; optional syllabus requires specialist texts too."),
    ("ifos-geology-geomorph", "ifos.geology.geomorphology", "isro", "medium", "Remote sensing and geospatial mission context."),
    ("pcs-pre-gs1", "gs.history_culture.regional_history", "up-gov", "medium", "Official Uttar Pradesh state context and department information."),
    ("pcs-pre-gs1", "gs.geography.up_geography", "data-gov-in", "medium", "Official datasets that can support state and district context."),
    ("pcs-mains-gs5", "gs.polity_governance.up_governance", "up-gov", "high", "Primary Uttar Pradesh government policies, departments and schemes."),
    ("pcs-mains-gs5", "gs.social_justice.welfare", "up-gov", "high", "State welfare programme and implementation context."),
    ("pcs-mains-gs6", "gs.economy.up_economy", "up-budget", "high", "Uttar Pradesh budget and fiscal documents."),
    ("pcs-mains-gs6", "gs.economy.up_economy", "up-economic-survey", "high", "State economic review; confirm edition and publication year."),
    ("pcs-mains-gs6", "gs.environment.up_ecology", "moefcc", "medium", "Use official environment policy alongside UP-specific sources."),
    ("acf-main-gs1", "gs.environment.forests", "fsi-isfr", "high", "Forest and tree-cover data for forest-service context."),
    ("acf-main-gs1", "gs.environment.biodiversity", "moefcc", "high", "Official biodiversity and conservation policy material."),
    ("acf-main-gs2", "gs.geography.up_geography", "up-gov", "medium", "State geography and administrative context."),
]


def ensure_syllabus_resource_schema(database_path: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(database_path) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS syllabus_node_resource_links (
            node_id TEXT NOT NULL REFERENCES syllabus_nodes(node_id) ON DELETE CASCADE,
            topic_id TEXT NOT NULL,
            source_id TEXT NOT NULL REFERENCES resource_sources(source_id) ON DELETE CASCADE,
            relevance TEXT NOT NULL CHECK(relevance IN ('low','medium','high')),
            rationale TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY(node_id, topic_id, source_id)
        )""")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_syllabus_resource_links_node ON syllabus_node_resource_links(node_id)")
        for node_id, topic_id, source_id, relevance, rationale in LINKS:
            connection.execute("""INSERT INTO syllabus_node_resource_links
                (node_id,topic_id,source_id,relevance,rationale,updated_at)
                VALUES(?,?,?,?,?,?)
                ON CONFLICT(node_id,topic_id,source_id) DO UPDATE SET
                  relevance=excluded.relevance,rationale=excluded.rationale,updated_at=excluded.updated_at""",
                (node_id, topic_id, source_id, relevance, rationale, now))
        connection.commit()


def list_node_resources(database_path: str, node_ids: list[str],
                       topic_ids_by_node: dict[str, str] | None = None) -> dict[str, list[dict]]:
    if not node_ids:
        return {}
    topic_map = topic_ids_by_node or {}
    topic_ids = sorted({topic_id for topic_id in topic_map.values() if topic_id})
    node_placeholders = ",".join("?" for _ in node_ids)
    topic_clause = ""
    params = list(node_ids)
    if topic_ids:
        topic_placeholders = ",".join("?" for _ in topic_ids)
        topic_clause = f" OR l.topic_id IN ({topic_placeholders})"
        params.extend(topic_ids)
    with sqlite3.connect(database_path) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(f"""SELECT l.node_id,l.topic_id,l.relevance,l.rationale,
                s.source_id,s.title,s.source_type,s.canonical_url,s.landing_url,s.authority_level
            FROM syllabus_node_resource_links l
            JOIN resource_sources s ON s.source_id=l.source_id AND s.enabled=1
            WHERE l.node_id IN ({node_placeholders}){topic_clause}
            ORDER BY CASE l.relevance WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, s.title""",
            params).fetchall()
        result: dict[str, list[dict]] = {node_id: [] for node_id in node_ids}
        for row in rows:
            item = dict(row)
            if row["node_id"] in result:
                result[row["node_id"]].append(item)
            for target_node, topic_id in topic_map.items():
                if row["topic_id"] == topic_id and item not in result[target_node]:
                    result[target_node].append(item)
    return result
