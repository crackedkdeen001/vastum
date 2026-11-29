async def test_health_returns_ok_with_db(client):
    # Arrange
    url = "/api/v1/health"

    # Act
    response = await client.get(url)

    # Assert
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}
