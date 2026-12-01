"""BE-API-40: facility details, read by everyone, edited by admins."""
import pytest


async def test_be_api_40_every_role_reads_its_own_facility(client, facility, admin_headers,
                                                           logger_headers, viewer_headers,
                                                           other_admin_headers):
    # Act
    responses = [await client.get("/api/v1/facility", headers=h)
                 for h in (admin_headers, logger_headers, viewer_headers)]
    other = await client.get("/api/v1/facility", headers=other_admin_headers)

    # Assert
    assert {r.status_code for r in responses} == {200}
    body = responses[0].json()
    assert body["id"] == str(facility.id) and body["name"] == facility.name
    assert body["timezone"] == "Africa/Lagos" and body["currency"] == "NGN"
    assert other.json()["id"] != str(facility.id)


async def test_be_api_40_admin_updates_facility_details(client, admin_headers):
    # Arrange
    body = {"name": "Lagos General", "state": "Lagos", "lga": "Ikeja", "system_code": "NGA-R01"}

    # Act
    response = await client.patch("/api/v1/facility", json=body, headers=admin_headers)

    # Assert
    assert response.status_code == 200, response.text
    assert {k: response.json()[k] for k in body} == body
    again = (await client.get("/api/v1/facility", headers=admin_headers)).json()
    assert again["system_code"] == "NGA-R01"


async def test_be_api_40_a_partial_update_keeps_other_fields(client, admin_headers):
    # Arrange
    await client.patch("/api/v1/facility", json={"state": "Lagos", "lga": "Ikeja"},
                       headers=admin_headers)

    # Act
    response = await client.patch("/api/v1/facility", json={"lga": None},
                                  headers=admin_headers)

    # Assert
    assert response.status_code == 200, response.text
    assert response.json()["state"] == "Lagos" and response.json()["lga"] is None


@pytest.mark.parametrize("body", [
    {"name": ""}, {"name": None}, {"name": "x" * 201}, {"system_code": "x" * 33},
    {"timezone": "UTC"}, {"currency": "USD"}, {},
])
async def test_be_api_40_invalid_updates_are_refused(client, admin_headers, body):
    # Act
    response = await client.patch("/api/v1/facility", json=body, headers=admin_headers)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_be_api_40_only_admins_update(client, logger_headers, viewer_headers):
    # Act
    by_logger = await client.patch("/api/v1/facility", json={"name": "X"},
                                   headers=logger_headers)
    by_viewer = await client.patch("/api/v1/facility", json={"name": "X"},
                                   headers=viewer_headers)

    # Assert
    assert by_logger.status_code == 403 and by_viewer.status_code == 403
