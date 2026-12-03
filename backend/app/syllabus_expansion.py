"""Granular, taxonomy-linked syllabus study nodes.

Editorial decomposition of official 2026 UPSC CSE and IFoS syllabus headings.
These nodes aid planning; they are not official numbering or verbatim subclauses.
"""
from datetime import datetime, timezone
from app import db as sqlite3

EXPANSIONS = [
    # node_id, parent_id, taxonomy_topic_id, title, description, sort_order
    ("cse-pre-history-ancient","cse-pre-history","gs.history_culture.ancient_india","Ancient Indian history","Ancient Indian history as a study subdivision of the official History of India heading.",1),
    ("cse-pre-history-medieval","cse-pre-history","gs.history_culture.medieval_india","Medieval Indian history","Medieval Indian history as a study subdivision of the official History of India heading.",2),
    ("cse-pre-history-modern","cse-pre-history","gs.history_culture.modern_india","Modern Indian history and national movement","Modern Indian history and the national movement.",3),
    ("cse-pre-geography-physical","cse-pre-geography","gs.geography.physical_geography","Physical geography","Physical geography concepts and processes applied to India and the world.",1),
    ("cse-pre-geography-social","cse-pre-geography","gs.geography.indian_geography","Social geography","Population, settlement and social dimensions of geography.",2),
    ("cse-pre-geography-economic","cse-pre-geography","gs.geography.resources","Economic geography","Resources, production and economic activities in India and the world.",3),
    ("cse-pre-polity-constitution","cse-pre-polity","gs.polity_governance.constitution","Constitutional framework","Constitutional framework within Indian Polity and Governance.",1),
    ("cse-pre-polity-parliament","cse-pre-polity","gs.polity_governance.parliament","Political system and legislatures","Political system, Parliament and state legislatures.",2),
    ("cse-pre-polity-local","cse-pre-polity","gs.polity_governance.local_government","Panchayati Raj and local governance","Panchayati Raj and local governance.",3),
    ("cse-pre-polity-rights","cse-pre-polity","gs.polity_governance.rights","Public policy and rights issues","Public policy and rights issues.",4),
    ("cse-pre-economy-development","cse-pre-economy","gs.economy.macro","Sustainable development","Sustainable development and related economic and social development themes.",1),
    ("cse-pre-economy-poverty","cse-pre-economy","gs.economy.employment","Poverty and inclusion","Poverty, inclusion and inequality.",2),
    ("cse-pre-economy-demography","cse-pre-economy","gs.social_justice.demography","Demographics and social sector","Demographics and social sector initiatives.",3),
    ("cse-pre-environment-ecology","cse-pre-environment","gs.environment.ecology","General environmental ecology","General environmental ecology; no subject specialisation implied by the official heading.",1),
    ("cse-pre-environment-biodiversity","cse-pre-environment","gs.environment.biodiversity","Biodiversity and conservation","Biodiversity and conservation.",2),
    ("cse-pre-environment-climate","cse-pre-environment","gs.environment.climate","Climate change","Climate change.",3),
    ("cse-mains-gs1-culture","cse-mains-gs1","gs.history_culture.art_architecture","Indian culture","Salient aspects of art forms, literature and architecture from ancient to modern times.",1),
    ("cse-mains-gs1-modern","cse-mains-gs1","gs.history_culture.modern_india","Modern Indian history","Modern Indian history from the middle of the eighteenth century until the present, significant events, personalities and issues.",2),
    ("cse-mains-gs1-freedom","cse-mains-gs1","gs.history_culture.modern_india","Freedom struggle","The freedom struggle, its various stages and important contributors from different parts of the country.",3),
    ("cse-mains-gs1-postind","cse-mains-gs1","gs.history_culture.post_independence","Post-independence consolidation","Post-independence consolidation and reorganisation within the official syllabus scope.",4),
    ("cse-mains-gs1-world","cse-mains-gs1","gs.history_culture.world_history","World history","World history since the eighteenth century, including industrial revolution, world wars, national boundaries, colonisation, decolonisation and political philosophies.",5),
    ("cse-mains-gs1-society","cse-mains-gs1","gs.social_justice.vulnerable_groups","Indian society","Indian society, diversity, role of women, population, poverty, urbanisation and social empowerment.",6),
    ("cse-mains-gs1-geography","cse-mains-gs1","gs.geography.physical_geography","World physical geography","World physical geography, natural resources and location factors for primary, secondary and tertiary industries.",7),
    ("cse-mains-gs2-constitution","cse-mains-gs2","gs.polity_governance.constitution","Constitution and basic structure","Constitutional history, evolution, features, amendments, significant provisions and basic structure.",1),
    ("cse-mains-gs2-federalism","cse-mains-gs2","gs.polity_governance.federalism","Federalism and devolution","Union-State functions, federal challenges and devolution of powers and finances to local levels.",2),
    ("cse-mains-gs2-parliament","cse-mains-gs2","gs.polity_governance.parliament","Parliament and state legislatures","Structure, functioning, conduct of business, powers and privileges of Parliament and State Legislatures.",3),
    ("cse-mains-gs2-executive","cse-mains-gs2","gs.polity_governance.executive_judiciary","Executive and judiciary","Structure, organisation and functioning of the Executive and Judiciary; ministries, departments and pressure groups.",4),
    ("cse-mains-gs2-bodies","cse-mains-gs2","gs.polity_governance.rights","Constitutional and statutory bodies","Appointment to constitutional posts and powers, functions and responsibilities of constitutional and statutory bodies.",5),
    ("cse-mains-gs2-governance","cse-mains-gs2","gs.polity_governance.governance","Governance and accountability","Government policies, development processes, NGOs, SHGs, transparency, accountability, e-governance and citizen charters.",6),
    ("cse-mains-gs2-socialjustice","cse-mains-gs2","gs.social_justice.welfare","Social justice and welfare","Welfare schemes, vulnerable sections, health, education, human resources, poverty and hunger.",7),
    ("cse-mains-gs2-ir","cse-mains-gs2","gs.international_relations.bilateral","International relations","India and its neighbourhood, bilateral and global groupings, agreements, institutions and diaspora.",8),
    ("cse-mains-gs3-economy","cse-mains-gs3","gs.economy.macro","Indian economy and planning","Indian economy, planning, resource mobilisation, growth, development, employment and inclusive growth.",1),
    ("cse-mains-gs3-budget","cse-mains-gs3","gs.economy.public_finance","Government budgeting","Government budgeting.",2),
    ("cse-mains-gs3-agriculture","cse-mains-gs3","gs.economy.agriculture","Agriculture and food management","Crops, cropping patterns, irrigation, storage, transport, marketing, e-technology, subsidies, MSP, PDS, buffer stocks, food security and animal rearing.",3),
    ("cse-mains-gs3-food","cse-mains-gs3","gs.economy.agriculture","Food processing and land reforms","Food processing industries, supply chains, land reforms and agricultural infrastructure.",4),
    ("cse-mains-gs3-industry","cse-mains-gs3","gs.economy.industry","Industry and infrastructure","Effects of liberalisation, industrial policy, infrastructure and investment models.",5),
    ("cse-mains-gs3-science","cse-mains-gs3","gs.science_technology.emerging","Science and technology","Developments, achievements, applications, indigenisation, IT, space, robotics, nanotechnology, biotechnology and intellectual property rights.",6),
    ("cse-mains-gs3-environment","cse-mains-gs3","gs.environment.pollution","Environment and conservation","Conservation, environmental pollution and degradation, environmental impact assessment and disaster management.",7),
    ("cse-mains-gs3-security","cse-mains-gs3","gs.security_disaster.internal_security","Internal security","Extremism, communication networks, cyber security, money laundering, border security and security forces.",8),
    ("cse-mains-gs4-ethics","cse-mains-gs4","gs.ethics.ethics_foundations","Ethics and human interface","Ethics and human interface, dimensions of ethics, human values and lessons from leaders, reformers and administrators.",1),
    ("cse-mains-gs4-attitude","cse-mains-gs4","gs.ethics.attitude","Attitude and aptitude","Attitude, aptitude, foundational civil-service values, emotional intelligence and moral thinkers.",2),
    ("cse-mains-gs4-publicservice","cse-mains-gs4","gs.ethics.public_service","Public service values and probity","Public service values, ethics in public administration, probity and codes of ethics and conduct.",3),
    ("cse-mains-gs4-case","cse-mains-gs4","gs.ethics.case_studies","Case studies","Case studies on the syllabus themes.",4),
    ("ifos-forestry-silvi-regeneration","ifos-forestry-silvi","ifos.forestry.silviculture","Regeneration and nursery techniques","Natural and artificial regeneration, seed collection, nursery techniques, planting and tending as study subdivisions of the official Forestry syllabus.",1),
    ("ifos-forestry-silvi-systems","ifos-forestry-silvi","ifos.forestry.silviculture","Forest types and silvicultural systems","Forest types, silvicultural systems and their application.",2),
    ("ifos-forestry-agro-systems","ifos-forestry-agro","ifos.forestry.agroforestry","Agroforestry and social forestry systems","Agroforestry, social forestry, farm forestry and joint forest management.",1),
    ("ifos-forestry-soil-properties","ifos-forestry-soils","ifos.forestry.forest_soils","Forest soil properties and conservation","Forest soil properties, erosion, soil conservation and watershed management.",1),
    ("ifos-forestry-mgmt-plans","ifos-forestry-mgmt","ifos.forestry.forest_management","Working plans and sustainable management","Working plans, sustainable forest management and management objectives.",1),
    ("ifos-forestry-mgmt-inventory","ifos-forestry-mgmt","ifos.forestry.mensuration","Forest mensuration and inventory","Forest inventory, mensuration and yield assessment.",2),
    ("ifos-forestry-protect-fire","ifos-forestry-protect","ifos.forestry.forest_protection","Forest fire and protection","Forest fire, prevention, control and forest protection.",1),
    ("ifos-forestry-protect-wildlife","ifos-forestry-protect","ifos.forestry.wildlife_biology","Wildlife biology and management","Wildlife biology, habitat and management.",2),
    ("ifos-forestry-law-policy","ifos-forestry-law","ifos.forestry.forest_law","Forest policy, economics and legislation","Forest policy, economics, utilisation and legislation.",1),

    # CSE CSAT: editorial study subdivisions of the official Paper-II headings.
    ("cse-csat-comprehension","cse-csat","gs.csat.comprehension","Reading comprehension","Passage comprehension, inference, central idea, tone and evidence-based interpretation as study subdivisions of the official comprehension heading.",1),
    ("cse-csat-interpersonal","cse-csat","gs.csat.interpersonal_communication","Interpersonal and communication skills","Interpersonal situations, communication barriers, listening, feedback and effective communication.",2),
    ("cse-csat-reasoning","cse-csat","gs.csat.logical_reasoning","Logical reasoning and analytical ability","Statements, arguments, assumptions, conclusions, syllogisms, arrangements, relations and analytical reasoning.",3),
    ("cse-csat-decision","cse-csat","gs.csat.decision_making","Decision making and problem solving","Structured problem definition, constraints, alternatives, consequences and decision selection.",4),
    ("cse-csat-mental","cse-csat","gs.csat.general_mental_ability","General mental ability","Patterns, series, classification, spatial reasoning and basic quantitative reasoning.",5),
    ("cse-csat-numeracy","cse-csat","gs.csat.numeracy_data_interpretation","Basic numeracy and data interpretation","Number systems, arithmetic, ratios, percentages, averages, orders of magnitude, charts, graphs, tables and data sufficiency at the prescribed Class X level.",6),
    ("cse-pre-science-physics","cse-pre-science","gs.general_science.physics","Basic physics","Motion, force, energy, heat, light, sound, electricity, magnetism and applications in everyday life.",1),
    ("cse-pre-science-chemistry","cse-pre-science","gs.general_science.chemistry","Basic chemistry","Matter, atoms, molecules, elements, compounds, reactions, acids and bases, materials and chemistry in daily life.",2),
    ("cse-pre-science-biology","cse-pre-science","gs.general_science.biology","Basic biology","Cell biology, genetics, evolution, plant and animal systems, physiology and basic life processes.",3),
    ("cse-pre-science-health","cse-pre-science","gs.general_science.human_health","Human health and disease","Nutrition, immunity, communicable and non-communicable diseases, public-health technologies and prevention.",4),
    ("cse-pre-science-biotech","cse-pre-science","gs.general_science.biotechnology","Biotechnology and applied life sciences","Core biotechnology concepts, vaccines, diagnostics, genetic applications and bio-safety at a general-awareness level.",5),
    ("cse-pre-science-space","cse-pre-science","gs.general_science.space_science","Space and astronomy fundamentals","Solar system, satellites, launch systems, space applications and major scientific missions at a general-awareness level.",6),
    ("cse-pre-science-everyday","cse-pre-science","gs.general_science.everyday_science","Science in everyday life","Common scientific principles behind household materials, agriculture, energy, communications and emerging applications.",7),
    ("ifos-forestry-silvi-seed","ifos-forestry-silvi","ifos.forestry.silviculture","Seed production and seed technology","Seed collection, seed quality, storage, treatment and propagation as study subdivisions of the official tree-improvement and silviculture scope.",3),
    ("ifos-forestry-silvi-tending","ifos-forestry-silvi","ifos.forestry.silviculture","Nursery, planting and tending operations","Nursery practice, site preparation, planting, regeneration, tending and stand improvement.",4),
    ("ifos-forestry-agro-tribal","ifos-forestry-agro","ifos.forestry.agroforestry","Social forestry, tribal context and participatory management","Social and farm forestry, community participation, tribal context and joint forest management.",2),
    ("ifos-forestry-soils-hydro","ifos-forestry-soils","ifos.forestry.forest_soils","Forest hydrology and watershed processes","Water relations in forest ecosystems, catchments, watershed treatment and soil-water conservation.",2),
    ("ifos-forestry-ecology","ifos-forestry-silvi","ifos.forestry.silviculture","Forest ecology and forest types","Forest ecosystem structure, ecological succession, forest types and ecological principles relevant to silviculture.",5),
    ("ifos-forestry-tree-improvement","ifos-forestry-silvi","ifos.forestry.silviculture","Tree improvement and genetics","Variation, provenance, selection, breeding, seed orchards and tree improvement principles.",6),
    ("ifos-forestry-management-remote","ifos-forestry-mgmt","ifos.forestry.forest_management","Remote sensing, GIS and forest surveying","Forest survey methods, remote sensing, GIS, mapping and their use in forest planning and monitoring.",3),
    ("ifos-forestry-management-engineering","ifos-forestry-mgmt","ifos.forestry.forest_management","Forest engineering and operations","Forest roads, harvesting systems, transport and engineering considerations in forest operations.",4),
    ("ifos-forestry-utilisation","ifos-forestry-mgmt","ifos.forestry.mensuration","Forest resources and utilisation","Major and minor forest produce, wood properties, harvesting, processing and sustainable utilisation.",5),
    ("ifos-forestry-protection-pests","ifos-forestry-protect","ifos.forestry.forest_protection","Forest pests, diseases and grazing impacts","Biotic and abiotic injuries, forest pathology, pests, diseases, grazing and protective measures.",3),
    ("ifos-forestry-wildlife-habitat","ifos-forestry-protect","ifos.forestry.wildlife_biology","Wildlife ecology, habitat and conservation","Wildlife populations, habitat ecology, protected-area management, human-wildlife interactions and conservation.",4),
    ("ifos-forestry-economics","ifos-forestry-law","ifos.forestry.forest_economics","Forest economics and valuation","Forest valuation, costs and benefits, forest-based livelihoods, markets and economic principles for forest management.",2),
    ("ifos-forestry-legislation","ifos-forestry-law","ifos.forestry.forest_law","Forest policy, legislation and institutions","Forest policy, institutional framework, conservation legislation and legal provisions relevant to forests and wildlife.",3),

]


def seed_syllabus_expansions(database_path: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(database_path) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(syllabus_nodes)")}
        if "taxonomy_topic_id" not in columns:
            conn.execute("ALTER TABLE syllabus_nodes ADD COLUMN taxonomy_topic_id TEXT NOT NULL DEFAULT ''")
        for node_id, parent_id, topic_id, title, description, order in EXPANSIONS:
            parent = conn.execute(
                "SELECT exam_id, source_id, stage, paper_code FROM syllabus_nodes WHERE node_id=?",
                (parent_id,),
            ).fetchone()
            if not parent:
                raise ValueError("Missing parent syllabus node: " + parent_id)
            exam_id, source_id, stage, paper_code = parent[0], parent[1], parent[2], parent[3]
            locator = (
                "2026 CSE Examination Notice, Appendix I, Section III; editorial study subdivision of the official heading"
                if exam_id == "upsc_cse"
                else "2026 IFoS Examination Notice, Appendix I, Section III; editorial study subdivision of the official heading"
            )
            conn.execute(
                """INSERT OR IGNORE INTO syllabus_nodes
                (node_id,exam_id,source_id,parent_node_id,stage,paper_code,title,description,sort_order,node_type,source_locator,taxonomy_topic_id)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (node_id, exam_id, source_id, parent_id, stage, paper_code, title, description, order, "subtopic", locator, topic_id),
            )
        conn.commit()
