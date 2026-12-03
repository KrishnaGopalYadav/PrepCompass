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

    # Additional taxonomy links used by the granular CSE/IFoS syllabus expansion.
    ("cse-pre-history", "gs.history_culture.medieval_india", "ncert-textbooks", "high", "Foundation reading for medieval Indian history; supplement with specialist sources."),
    ("cse-mains-gs1", "gs.history_culture.post_independence", "ncert-textbooks", "medium", "Foundation reading for post-independence themes; supplement with authoritative histories."),
    ("cse-mains-gs1", "gs.history_culture.world_history", "ncert-textbooks", "medium", "Foundation reading for world-history concepts; supplement with dedicated world-history texts."),
    ("cse-pre-geography", "gs.geography.resources", "data-gov-in", "medium", "Official datasets for natural resources, industries and regional indicators."),
    ("cse-pre-polity", "gs.polity_governance.parliament", "parliament", "high", "Primary parliamentary proceedings, bills and institutional information."),
    ("cse-pre-polity", "gs.polity_governance.local_government", "up-gov", "medium", "Use state and local-government portals for institutional examples; supplement with Union sources."),
    ("cse-pre-polity", "gs.polity_governance.rights", "indiacode", "high", "Primary statutory texts relevant to rights and governance."),
    ("cse-pre-economy", "gs.economy.employment", "mospi-reports", "high", "Official statistical publications for employment, poverty and social indicators."),
    ("cse-pre-economy", "gs.social_justice.demography", "mospi-reports", "high", "Official demographic and social statistics; check survey vintage and methodology."),
    ("cse-pre-environment", "gs.environment.ecology", "moefcc", "high", "Official ecosystem, biodiversity and conservation policy resources."),
    ("cse-mains-gs1", "gs.social_justice.vulnerable_groups", "niti-reports", "medium", "Policy research and development indicators; corroborate with primary data."),
    ("cse-mains-gs2", "gs.polity_governance.federalism", "prs", "medium", "Legislative and federal-policy analysis; corroborate with constitutional texts."),
    ("cse-mains-gs3", "gs.economy.agriculture", "moa", "high", "Official agriculture policy, schemes and sector reports."),
    ("cse-mains-gs3", "gs.economy.industry", "data-gov-in", "medium", "Official industrial and infrastructure datasets where available."),
    ("cse-mains-gs3", "gs.science_technology.emerging", "isro", "medium", "Official technology and space programme material; supplement other technology domains."),
    ("cse-mains-gs3", "gs.environment.pollution", "moefcc", "high", "Official pollution, environmental regulation and impact-assessment material."),
    ("cse-mains-gs3", "gs.security_disaster.internal_security", "mha", "high", "Official internal-security policy and institutional material."),
    ("cse-mains-gs4", "gs.ethics.attitude", "ncert-textbooks", "low", "Use as a foundational conceptual reference, not a complete ethics preparation source."),
    ("cse-mains-gs4", "gs.ethics.public_service", "cag", "medium", "Audit reports provide grounded examples for accountability and public-service probity."),
    ("cse-mains-gs4", "gs.ethics.case_studies", "cag", "low", "Audit findings can inform practice cases; construct responses using the official ethics syllabus."),
    ("ifos-forestry-mgmt", "ifos.forestry.mensuration", "icfre-nirantar", "high", "Research and technical publications relevant to forest inventory and mensuration."),

    ("cse-csat-comprehension", "gs.csat.comprehension", "ncert-textbooks", "medium", "Foundational reading practice; calibrate difficulty and format against official CSAT papers."),
    ("cse-csat-interpersonal", "gs.csat.interpersonal_communication", "ncert-textbooks", "low", "Conceptual reading support only; the official syllabus heading is broad and does not prescribe a separate textbook."),
    ("cse-csat-reasoning", "gs.csat.logical_reasoning", "ncert-textbooks", "medium", "Foundational quantitative and reasoning concepts; practise with official CSAT papers."),
    ("cse-csat-decision", "gs.csat.decision_making", "upsc-notifications", "low", "Official notice anchors the scope; use official past papers to understand question style."),
    ("cse-csat-mental", "gs.csat.general_mental_ability", "ncert-textbooks", "medium", "Foundational mathematics and reasoning concepts at the prescribed level."),
    ("cse-csat-numeracy", "gs.csat.numeracy_data_interpretation", "ncert-textbooks", "high", "Class X-level mathematics foundations; pair with official CSAT question papers."),
    ("cse-pre-science-physics", "gs.general_science.physics", "ncert-textbooks", "high", "School-level physics foundations; editorial breakdown of the broad General Science heading."),
    ("cse-pre-science-chemistry", "gs.general_science.chemistry", "ncert-textbooks", "high", "School-level chemistry foundations; not an additional official syllabus clause."),
    ("cse-pre-science-biology", "gs.general_science.biology", "ncert-textbooks", "high", "School-level biology foundations and basic life-science concepts."),
    ("cse-pre-science-health", "gs.general_science.human_health", "ncert-textbooks", "medium", "Foundational human biology and health concepts; verify current factual claims with primary health sources."),
    ("cse-pre-science-biotech", "gs.general_science.biotechnology", "ncert-textbooks", "medium", "Introductory biotechnology concepts; use originating scientific agencies for current developments."),
    ("cse-pre-science-space", "gs.general_science.space_science", "isro", "high", "Official ISRO mission and space-science material, supplemented by school-level foundations."),
    ("cse-pre-science-everyday", "gs.general_science.everyday_science", "ncert-textbooks", "medium", "School-level scientific principles applied to everyday contexts."),
    ("ifos-forestry-silvi-seed", "ifos.forestry.silviculture", "icfre-nirantar", "high", "Technical forestry research and publications relevant to seed technology and tree improvement."),
    ("ifos-forestry-silvi-tending", "ifos.forestry.silviculture", "icfre-nirantar", "high", "Forestry institute material relevant to nursery, regeneration and tending practices."),
    ("ifos-forestry-agro-tribal", "ifos.forestry.agroforestry", "moefcc", "high", "Official social forestry, community participation and agroforestry policy material."),
    ("ifos-forestry-soils-hydro", "ifos.forestry.forest_soils", "icfre-nirantar", "high", "Technical research on forest hydrology, soil conservation and watershed management."),
    ("ifos-forestry-ecology", "ifos.forestry.silviculture", "fsi-isfr", "high", "Forest type, cover and ecosystem assessment context from official forest assessment publications."),
    ("ifos-forestry-tree-improvement", "ifos.forestry.silviculture", "icfre-nirantar", "high", "Forestry research relevant to tree improvement, genetics and seed systems."),
    ("ifos-forestry-management-remote", "ifos.forestry.forest_management", "fsi-isfr", "high", "Official forest inventory and geospatial assessment material relevant to monitoring and planning."),
    ("ifos-forestry-management-engineering", "ifos.forestry.forest_management", "icfre-nirantar", "medium", "Technical forestry publications for forest operations and engineering context."),
    ("ifos-forestry-utilisation", "ifos.forestry.mensuration", "icfre-nirantar", "medium", "Technical publications on forest produce, measurement and utilisation."),
    ("ifos-forestry-protection-pests", "ifos.forestry.forest_protection", "moefcc", "high", "Official forest protection and conservation policy; supplement with technical pathology references."),
    ("ifos-forestry-wildlife-habitat", "ifos.forestry.wildlife_biology", "moefcc", "high", "Official wildlife conservation, protected-area and habitat policy material."),
    ("ifos-forestry-economics", "ifos.forestry.forest_economics", "icfre-nirantar", "medium", "Technical forestry research and reports relevant to forest economics and valuation."),
    ("ifos-forestry-legislation", "ifos.forestry.forest_law", "indiacode", "high", "Primary statutory texts; verify amendments, commencement and applicable rules."),

    ("ifos-geology-earth-origin", "ifos.geology.earth_origin", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-solar-meteorites", "ifos.geology.solar_system_meteorites", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-interior-age", "ifos.geology.earth_interior_age", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-volcanology", "ifos.geology.volcanology", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-seismology", "ifos.geology.seismology", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-plate-tectonics", "ifos.geology.plate_tectonics", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-weathering", "ifos.geology.weathering_mass_wasting", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-landforms", "ifos.geology.landforms_drainage", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-cycles", "ifos.geology.geomorphic_cycles", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-india-geomorph", "ifos.geology.india_geomorphology", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-remote-sensing", "ifos.geology.remote_sensing_gis", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-mapping", "ifos.geology.geologic_mapping", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-stress-strain", "ifos.geology.stress_strain", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-folds-faults", "ifos.geology.folds_faults", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-fabrics", "ifos.geology.foliations_joints_unconformities", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-fossil-preservation", "ifos.geology.fossil_preservation", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-microfossils", "ifos.geology.microfossils", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-fossil-groups", "ifos.geology.fossil_groups", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-vertebrate-evolution", "ifos.geology.vertebrate_evolution", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-gondwana", "ifos.geology.gondwana_siwalik", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-strat-classification", "ifos.geology.stratigraphic_classification", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-precambrian", "ifos.geology.precambrian_india", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-phanerozoic", "ifos.geology.phanerozoic_india", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-indian-tectonics", "ifos.geology.indian_tectonics_himalaya", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-aquifers", "ifos.geology.groundwater_aquifers", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-groundwater-management", "ifos.geology.groundwater_exploration_management", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-engineering-hazards", "ifos.geology.engineering_geology_landslides", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-mineralogy-crystals", "ifos.geology.crystal_systems_xray", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-mineralogy-optical", "ifos.geology.optical_mineralogy", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-mineralogy-silicates", "ifos.geology.silicate_minerals", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-petrology-magma", "ifos.geology.magma_generation_differentiation", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-petrology-igneous", "ifos.geology.igneous_petrography", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-petrology-metamorphic", "ifos.geology.metamorphic_facies", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-petrology-granulites", "ifos.geology.indian_granulite_terrains", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-sediment-processes", "ifos.geology.sediment_processes", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-sediment-facies", "ifos.geology.facies_provenance", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-sediment-basins", "ifos.geology.indian_sedimentary_basins", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-economic-ore", "ifos.geology.ore_deposit_genesis", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-economic-india", "ifos.geology.indian_mineral_deposits", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-economic-fuels", "ifos.geology.coal_petroleum", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-economic-policy", "ifos.geology.mineral_policy_conservation", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-mining-prospecting", "ifos.geology.geological_prospecting", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-mining-sampling", "ifos.geology.sampling_reserve_estimation", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-mining-beneficiation", "ifos.geology.mining_beneficiation", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-geochem-earth", "ifos.geology.cosmochemistry_earth_composition", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-geochem-crystal", "ifos.geology.crystal_chemistry_thermodynamics", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-geochem-hazards", "ifos.geology.environmental_hazards", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
    ("ifos-geology-geochem-pollution", "ifos.geology.pollution_legislation", "gsi-geoscience", "high", "Official Geological Survey of India publications, maps and geoscience datasets; check document-level access and reuse terms."),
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
