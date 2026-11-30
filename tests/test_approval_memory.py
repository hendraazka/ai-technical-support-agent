import pytest
import sqlite3

from app import memory


@pytest.fixture
def approval_db(tmp_path, monkeypatch):
    db_path = tmp_path / "test_approvals.db"
    monkeypatch.setattr(memory, "DB_PATH", db_path)
    memory.initialize_database()
    return db_path


def test_create_approval_starts_as_pending(approval_db):
    approval_id = memory.create_approval(
        chat_id=12345,
        requested_by=67890,
        action="Restart Docker container",
    )

    approval = memory.get_approval(approval_id)

    assert approval["chat_id"] == 12345
    assert approval["requested_by"] == 67890
    assert approval["action"] == "Restart Docker container"
    assert approval["status"] == "pending"
    assert approval["decided_by"] is None


def test_approve_pending_request(approval_db):
    approval_id = memory.create_approval(
        12345, 67890, "Restart Docker container"
    )

    result = memory.decide_approval(
        approval_id, 11111, "approved"
    )

    approval = memory.get_approval(approval_id)

    assert result is True
    assert approval["status"] == "approved"
    assert approval["decided_by"] == 11111
    assert approval["decided_at"] is not None


def test_reject_pending_request(approval_db):
    approval_id = memory.create_approval(
        12345, 67890, "Restart Docker container"
    )

    result = memory.decide_approval(
        approval_id, 11111, "rejected"
    )

    approval = memory.get_approval(approval_id)

    assert result is True
    assert approval["status"] == "rejected"
    assert approval["decided_by"] == 11111


def test_cannot_decide_request_twice(approval_db):
    approval_id = memory.create_approval(
        12345, 67890, "Restart Docker container"
    )

    first = memory.decide_approval(
        approval_id, 11111, "approved"
    )

    second = memory.decide_approval(
        approval_id, 22222, "rejected"
    )

    approval = memory.get_approval(approval_id)

    assert first is True
    assert second is False
    assert approval["status"] == "approved"
    assert approval["decided_by"] == 11111


def test_reject_invalid_decision(approval_db):
    approval_id = memory.create_approval(
        12345, 67890, "Restart Docker container"
    )

    with pytest.raises(ValueError):
        memory.decide_approval(
            approval_id, 11111, "execute"
        )


def test_reject_empty_action(approval_db):
    with pytest.raises(ValueError):
        memory.create_approval(
            12345, 67890, " "
        )


def test_get_nonexistent_approval(approval_db):
    assert memory.get_approval(99999) is None

def test_get_approval_history_returns_latest_first(approval_db):
    first_id = memory.create_approval(
        12345, 67890, "Check CPU usage"
    )

    second_id = memory.create_approval(
        12345, 67890, "Restart Docker container"
    )

    history = memory.get_approval_history(12345)

    assert len(history) == 2
    assert history[0]["id"] == second_id
    assert history[1]["id"] == first_id


def test_get_approval_history_filters_by_chat_id(approval_db):
    memory.create_approval(
        12345, 67890, "Check CPU usage"
    )

    memory.create_approval(
        99999, 88888, "Restart Docker container"
    )

    history = memory.get_approval_history(12345)

    assert len(history) == 1
    assert history[0]["requested_by"] == 67890
    assert history[0]["action"] == "Check CPU usage"


def test_get_approval_history_respects_limit(approval_db):
    first_id = memory.create_approval(
        12345, 67890, "Check CPU usage"
    )

    second_id = memory.create_approval(
        12345, 67890, "Check RAM usage"
    )

    third_id = memory.create_approval(
        12345, 67890, "Check disk usage"
    )

    history = memory.get_approval_history(
        chat_id=12345,
        limit=2,
    )

    assert len(history) == 2
    assert history[0]["id"] == third_id
    assert history[1]["id"] == second_id
    assert first_id not in [item["id"] for item in history]


def test_create_approval_records_requested_event(approval_db):
    approval_id = memory.create_approval(
        12345, 67890, "Check CPU usage"
    )

    events = memory.get_approval_events(12345, approval_id)

    assert len(events) == 1
    assert events[0]["event_type"] == "requested"
    assert events[0]["actor_id"] == 67890


def test_decision_records_approval_event(approval_db):
    approval_id = memory.create_approval(
        12345, 67890, "Restart Docker"
    )

    memory.decide_approval(approval_id, 11111, "approved")

    events = memory.get_approval_events(12345, approval_id)

    assert len(events) == 2
    assert events[1]["event_type"] == "approved"
    assert events[1]["actor_id"] == 11111


def test_cannot_modify_or_delete_audit_event(approval_db):
    approval_id = memory.create_approval(
        12345, 67890, "Check CPU usage"
    )

    with sqlite3.connect(approval_db) as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("""
                UPDATE approval_events
                SET actor_id = 99999
                WHERE approval_id = ?
            """, (approval_id,))

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("""
                DELETE FROM approval_events
                WHERE approval_id = ?
            """, (approval_id,))


def test_approval_events_are_isolated_by_chat(approval_db):
    approval_id = memory.create_approval(
        12345, 67890, "Check CPU usage"
    )

    events = memory.get_approval_events(99999, approval_id)

    assert events == []
