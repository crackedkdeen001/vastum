"""TRANSFER: BE-RULE-01 (no change to facility on-hand)."""
import pytest

from tests.support.ledger_helpers import event, item_on_hand, post_ok, stock_in


async def test_be_rule_01_transfer_does_not_change_facility_on_hand(client, admin_headers, drug,
                                                                    pharmacy, emergency):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)

    # Act
    events = await post_ok(client, admin_headers, event(
        "TRANSFER", drug, 4, department_id=pharmacy, to_department_id=emergency))

    # Assert
    assert events[0]["status"] == "ACCEPTED"
    assert events[0]["to_department_id"] == str(emergency.id)
    assert await item_on_hand(client, admin_headers, drug) == 10


@pytest.mark.parametrize("which", ["missing_to", "missing_from", "same"])
async def test_be_rule_05_transfer_needs_two_different_departments(client, admin_headers, drug,
                                                                   pharmacy, emergency, which):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    fields = {"missing_to": {"department_id": pharmacy},
              "missing_from": {"to_department_id": emergency},
              "same": {"department_id": pharmacy, "to_department_id": pharmacy}}[which]

    # Act
    events = await post_ok(client, admin_headers, event("TRANSFER", drug, 1, **fields))

    # Assert
    assert (events[0]["status"], events[0]["reject_reason"]) == ("REJECTED", "VALIDATION_ERROR")


async def test_be_rule_05_transfer_above_on_hand_is_insufficient(client, admin_headers, drug,
                                                                 pharmacy, emergency):
    # Arrange
    await stock_in(client, admin_headers, drug, 3)

    # Act
    events = await post_ok(client, admin_headers, event(
        "TRANSFER", drug, 4, department_id=pharmacy, to_department_id=emergency))

    # Assert
    assert events[0]["reject_reason"] == "INSUFFICIENT_STOCK"
