import os

# Gunakan dummy API key agar import agent tidak membutuhkan API key asli.
os.environ.setdefault("GEMINI_API_KEY", "test-key-for-unit-tests")

from langchain_core.messages import HumanMessage, AIMessage
from app import agent as agent_module


def test_ask_agent_passes_message_and_history(monkeypatch):
    captured = {}

    class FakeAgent:
        def invoke(self, payload):
            captured["messages"] = payload["messages"]
            return {
                "messages": [
                    AIMessage(content="Incident berhasil dianalisis.")
                ]
            }

    monkeypatch.setattr(agent_module, "agent", FakeAgent())

    history = [
        {"role": "user", "content": "Halo"},
        {"role": "assistant", "content": "Halo, ada yang bisa dibantu?"},
    ]

    result = agent_module.ask_agent("Analisis Docker error", history)

    assert result == "Incident berhasil dianalisis."
    assert len(captured["messages"]) == 3
    assert isinstance(captured["messages"][0], HumanMessage)
    assert isinstance(captured["messages"][1], AIMessage)
    assert captured["messages"][-1].content == "Analisis Docker error"


def test_ask_agent_limits_history_to_last_ten_messages(monkeypatch):
    captured = {}

    class FakeAgent:
        def invoke(self, payload):
            captured["messages"] = payload["messages"]
            return {
                "messages": [
                    AIMessage(content="History diterima.")
                ]
            }

    monkeypatch.setattr(agent_module, "agent", FakeAgent())

    history = [
        {"role": "user", "content": f"Message {i}"}
        for i in range(12)
    ]

    agent_module.ask_agent("Pesan terbaru", history)

    assert len(captured["messages"]) == 11
    assert captured["messages"][0].content == "Message 2"
    assert captured["messages"][-1].content == "Pesan terbaru"


def test_ask_agent_extracts_text_from_list_response(monkeypatch):
    class FakeAgent:
        def invoke(self, payload):
            return {
                "messages": [
                    AIMessage(content=[
                        {"type": "text", "text": "Analisis incident."},
                        {"type": "image", "image": "ignored"},
                        {"type": "text", "text": "Periksa service."},
                    ])
                ]
            }

    monkeypatch.setattr(agent_module, "agent", FakeAgent())

    result = agent_module.ask_agent("Analisis log", [])

    assert result == "Analisis incident.\nPeriksa service."


def test_ask_agent_handles_non_text_response(monkeypatch):
    class FakeMessage:
        content = 123

    class FakeAgent:
        def invoke(self, payload):
            return {"messages": [FakeMessage()]}

    monkeypatch.setattr(agent_module, "agent", FakeAgent())

    result = agent_module.ask_agent("Analisis log", [])

    assert result == "Agent tidak menghasilkan jawaban teks."
