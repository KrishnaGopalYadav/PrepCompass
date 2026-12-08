from app.knowledge_rag import _postgres_retrieval_params


def test_postgres_retrieval_parameters_follow_sql_placeholder_order():
    # SQL placeholders appear in this order: rank query, owner scope, exam,
    # stage, then the WHERE-clause query.
    assert _postgres_retrieval_params(17, "upsc_ifos", "mains", "forest ecology") == [
        "forest ecology", 17, "upsc_ifos", "mains", "forest ecology"
    ]


def test_postgres_retrieval_parameters_without_optional_scope():
    assert _postgres_retrieval_params(17, None, None, "polity") == [
        "polity", 17, "polity"
    ]
