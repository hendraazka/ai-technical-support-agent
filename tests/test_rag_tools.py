from app.rag.tools import search_runbook


def test_search_runbook_delegates_to_retriever(monkeypatch):
    captured = {}

    def mock_retrieve_context(query):
        captured["query"] = query
        return "Runbook: Restart Docker service."

    monkeypatch.setattr(
        "app.rag.tools.retrieve_context",
        mock_retrieve_context,
    )

    result = search_runbook.invoke({
        "query": "Docker connection timeout"
    })

    assert captured["query"] == "Docker connection timeout"
    assert result == "Runbook: Restart Docker service."


def test_search_runbook_returns_retriever_response(monkeypatch):
    expected = "No relevant runbook found in the knowledge base."

    monkeypatch.setattr(
        "app.rag.tools.retrieve_context",
        lambda query: expected,
    )

    result = search_runbook.invoke({
        "query": "unknown incident"
    })

    assert result == expected
