from app.rag.retriever import retrieve_context


def test_retrieve_context_returns_runbook_results(monkeypatch):
    def mock_search_documents(query, limit=3):
        return [
            {
                "content": "Check Docker service status.",
                "metadata": {
                    "source": "docker-runbook.md",
                    "page": 1,
                },
                "distance": 0.2,
            }
        ]

    monkeypatch.setattr(
        "app.rag.retriever.search_documents",
        mock_search_documents,
    )

    result = retrieve_context("Docker connection error")

    assert "docker-runbook.md" in result
    assert "Check Docker service status." in result
    assert "Page: 1" in result


def test_retrieve_context_returns_message_when_no_results(monkeypatch):
    monkeypatch.setattr(
        "app.rag.retriever.search_documents",
        lambda query, limit=3: [],
    )

    result = retrieve_context("unknown incident")

    assert result == "No relevant runbook found in the knowledge base."


def test_retrieve_context_handles_multiple_results(monkeypatch):
    def mock_search_documents(query, limit=3):
        return [
            {
                "content": "Check CPU usage.",
                "metadata": {"source": "linux-runbook.md"},
                "distance": 0.1,
            },
            {
                "content": "Check memory usage.",
                "metadata": {"source": "memory-runbook.md"},
                "distance": 0.2,
            },
        ]

    monkeypatch.setattr(
        "app.rag.retriever.search_documents",
        mock_search_documents,
    )

    result = retrieve_context("server issue")

    assert "[Runbook Result 1]" in result
    assert "[Runbook Result 2]" in result
    assert "Check CPU usage." in result
    assert "Check memory usage." in result


def test_retrieve_context_passes_limit_to_search(monkeypatch):
    captured = {}

    def mock_search_documents(query, limit=3):
        captured["query"] = query
        captured["limit"] = limit
        return []

    monkeypatch.setattr(
        "app.rag.retriever.search_documents",
        mock_search_documents,
    )

    retrieve_context("connection timeout", limit=5)

    assert captured["query"] == "connection timeout"
    assert captured["limit"] == 5
