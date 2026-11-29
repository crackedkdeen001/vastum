"""REVERSAL: BE-RULE-01 (cancels the original), BE-RULE-08, BE-API-13."""
from tests.support.factories import headers_for, make_user
from tests.support.ledger_helpers import ago, event, item_on_hand, post_ok, stock_in


async def _reverse(client, headers, event_id, note="Logged by mistake"):
    body = {} if note is None else {"note": note}
    return await client.post(f"/api/v1/events/{event_id}/reverse", json=body, headers=headers)


async def _usage(client, headers, item, quantity=4, **fields):
    return (await post_ok(client, headers, event("USAGE", item, quantity, **fields)))[0]


async def test_be_rule_08_reversing_usage_restores_on_hand(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    usage = await _usage(client, admin_headers, drug)

    # Act
    response = await _reverse(client, admin_headers, usage["id"])

    # Assert
    assert response.status_code == 201
    reversal = response.json()
    assert (reversal["type"], reversal["reverses_event_id"], reversal["status"]) == (
        "REVERSAL", usage["id"], "ACCEPTED")
    assert reversal["note"] == "Logged by mistake"
    assert await item_on_hand(client, admin_headers, drug) == 10


async def test_be_rule_08_reversing_stock_in_removes_its_stock(client, admin_headers, drug):
    # Arrange
    created = await stock_in(client, admin_headers, drug, 10)

    # Act
    response = await _reverse(client, admin_headers, created["id"])

    # Assert
    assert response.status_code == 201
    assert await item_on_hand(client, admin_headers, drug) == 0


async def test_be_rule_08_reversing_count_adjust_undoes_the_difference(client, admin_headers,
                                                                       drug):
    # Arrange
    created = await stock_in(client, admin_headers, drug, 10)
    count = (await post_ok(client, admin_headers,
                           event("COUNT_ADJUST", drug, 6, batch_id=created["batch_id"])))[0]

    # Act
    await _reverse(client, admin_headers, count["id"])

    # Assert
    assert await item_on_hand(client, admin_headers, drug) == 10


async def test_be_rule_08_logger_can_reverse_own_event(client, admin_headers, logger_headers,
                                                       drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    usage = await _usage(client, logger_headers, drug)

    # Act
    response = await _reverse(client, logger_headers, usage["id"])

    # Assert
    assert response.status_code == 201


async def test_be_rule_08_logger_cannot_reverse_someone_elses_event(client, db, facility,
                                                                    admin_headers,
                                                                    logger_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    colleague = headers_for(await make_user(db, facility, "logger"))
    usage = await _usage(client, colleague, drug)

    # Act
    response = await _reverse(client, logger_headers, usage["id"])

    # Assert
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    assert await item_on_hand(client, admin_headers, drug) == 6


async def test_be_rule_08_admin_can_reverse_anyones_event(client, admin_headers, logger_headers,
                                                          drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    usage = await _usage(client, logger_headers, drug)

    # Act
    response = await _reverse(client, admin_headers, usage["id"])

    # Assert
    assert response.status_code == 201


async def test_be_rule_08_viewer_cannot_reverse(client, admin_headers, viewer_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    usage = await _usage(client, admin_headers, drug)

    # Act
    response = await _reverse(client, viewer_headers, usage["id"])

    # Assert
    assert response.status_code == 403


async def test_be_rule_08_event_cannot_be_reversed_twice(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    usage = await _usage(client, admin_headers, drug)
    await _reverse(client, admin_headers, usage["id"])

    # Act
    response = await _reverse(client, admin_headers, usage["id"])

    # Assert
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ALREADY_REVERSED"
    assert await item_on_hand(client, admin_headers, drug) == 10


async def test_be_rule_08_reversal_window_is_30_days(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10, occurred_at=ago(days=40))
    payload = event("USAGE", drug, 1)
    payload["occurred_at"] = ago(days=31)
    usage = (await post_ok(client, admin_headers, payload))[0]

    # Act
    response = await _reverse(client, admin_headers, usage["id"])

    # Assert
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "REVERSAL_WINDOW_CLOSED"


async def test_be_rule_08_reversal_requires_a_note(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    usage = await _usage(client, admin_headers, drug)

    # Act
    missing = await _reverse(client, admin_headers, usage["id"], note=None)
    blank = await _reverse(client, admin_headers, usage["id"], note="   ")

    # Assert
    assert missing.status_code == 422
    assert blank.status_code == 422


async def test_be_rule_08_a_reversal_cannot_be_reversed(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    usage = await _usage(client, admin_headers, drug)
    reversal = (await _reverse(client, admin_headers, usage["id"])).json()

    # Act
    response = await _reverse(client, admin_headers, reversal["id"])

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_be_rule_08_a_rejected_event_cannot_be_reversed(client, admin_headers, drug):
    # Arrange
    rejected = await _usage(client, admin_headers, drug, quantity=5)  # no stock -> rejected
    assert rejected["status"] == "REJECTED"

    # Act
    response = await _reverse(client, admin_headers, rejected["id"])

    # Assert
    assert response.status_code == 422


async def test_be_rule_08_reversal_cannot_push_stock_below_zero(client, admin_headers, drug):
    # Arrange
    created = await stock_in(client, admin_headers, drug, 10)
    await _usage(client, admin_headers, drug, quantity=8)

    # Act
    response = await _reverse(client, admin_headers, created["id"])

    # Assert
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    assert await item_on_hand(client, admin_headers, drug) == 2


async def test_be_api_13_unknown_or_foreign_event_is_not_found(client, admin_headers,
                                                               other_admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    usage = await _usage(client, admin_headers, drug)

    # Act
    foreign = await _reverse(client, other_admin_headers, usage["id"])
    missing = await _reverse(client, admin_headers, "00000000-0000-0000-0000-000000000000")

    # Assert
    assert foreign.status_code == 404
    assert missing.status_code == 404


async def test_be_rule_08_reversal_posted_as_event_is_stored_rejected_with_reason(
        client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    usage = await _usage(client, admin_headers, drug)
    await _reverse(client, admin_headers, usage["id"])
    payload = event("REVERSAL", drug, 4, reverses_event_id=usage["id"], note="again")

    # Act
    events = await post_ok(client, admin_headers, payload)

    # Assert
    assert (events[0]["status"], events[0]["reject_reason"]) == ("REJECTED", "ALREADY_REVERSED")


async def test_be_rule_08_reversal_posted_as_event_is_accepted(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    usage = await _usage(client, admin_headers, drug)
    payload = event("REVERSAL", drug, 4, reverses_event_id=usage["id"], note="offline fix")

    # Act
    events = await post_ok(client, admin_headers, payload)

    # Assert
    assert events[0]["status"] == "ACCEPTED"
    assert await item_on_hand(client, admin_headers, drug) == 10
