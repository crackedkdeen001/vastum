"""BE-0: one error shape for all errors."""
from fastapi import APIRouter
from pydantic import BaseModel

from app.core.errors import AppError


class _Body(BaseModel):
    quantity: int


def _add_test_routes(app):
    router = APIRouter()

    @router.post("/_test/validate")
    def validate(body: _Body):
        return body

    @router.get("/_test/app-error")
    def app_error():
        raise AppError("INSUFFICIENT_STOCK", "Not enough stock", status=409,
                       details={"on_hand": 3})

    @router.get("/_test/boom")
    def boom():
        raise RuntimeError("secret internal detail")

    app.include_router(router, prefix="/api/v1")


def _assert_error_shape(body: dict, code: str):
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "details"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]
    assert isinstance(body["error"]["details"], dict)


async def test_be0_unknown_route_returns_not_found_shape(client):
    # Arrange
    url = "/api/v1/does-not-exist"

    # Act
    response = await client.get(url)

    # Assert
    assert response.status_code == 404
    _assert_error_shape(response.json(), "NOT_FOUND")


async def test_be0_request_validation_returns_validation_error_shape(app, client):
    # Arrange
    _add_test_routes(app)

    # Act
    response = await client.post("/api/v1/_test/validate", json={"quantity": "lots"})

    # Assert
    assert response.status_code == 422
    body = response.json()
    _assert_error_shape(body, "VALIDATION_ERROR")
    fields = [e["field"] for e in body["error"]["details"]["fields"]]
    assert "quantity" in fields


async def test_be0_app_error_renders_code_message_details(app, client):
    # Arrange
    _add_test_routes(app)

    # Act
    response = await client.get("/api/v1/_test/app-error")

    # Assert
    assert response.status_code == 409
    body = response.json()
    _assert_error_shape(body, "INSUFFICIENT_STOCK")
    assert body["error"]["details"] == {"on_hand": 3}


async def test_be0_unhandled_exception_returns_internal_error_without_leak(app, client):
    # Arrange
    _add_test_routes(app)

    # Act
    response = await client.get("/api/v1/_test/boom")

    # Assert
    assert response.status_code == 500
    _assert_error_shape(response.json(), "INTERNAL_ERROR")
    assert "secret internal detail" not in response.text


async def test_be0_method_not_allowed_uses_error_shape(client):
    # Arrange
    url = "/api/v1/health"

    # Act
    response = await client.delete(url)

    # Assert
    assert response.status_code == 405
    _assert_error_shape(response.json(), "METHOD_NOT_ALLOWED")
