from fastapi.testclient import TestClient


def _create(
    client: TestClient, headers: dict[str, str], kind: str, value: int, measured_at: str
) -> str:
    response = client.post(
        "/measurements/personal_metrics",
        headers=headers,
        json={"kind": kind, "value": value, "measured_at": measured_at},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_records_rank_personal_metrics_and_follow_changes(
    client: TestClient, temp_user_token: str, user2_token: str
) -> None:
    owner = {"Authorization": f"Bearer {temp_user_token}"}
    other = {"Authorization": f"Bearer {user2_token}"}
    assert client.get("/highlights/measurements", headers=owner).json() == {"data": {}}
    ids = [
        _create(client, owner, "body_weight", value, "2026-03-01T10:00:00Z")
        for value in (80, 70, 75, 65)
    ]
    _create(client, owner, "cycling_ftp", 200, "2026-03-01T10:00:00Z")
    _create(client, owner, "cycling_ftp", 250, "2026-03-01T10:00:00Z")
    data = client.get("/highlights/measurements", headers=owner).json()["data"]
    assert [r["value"] for r in data["body_weight"]] == [65, 70, 75]
    assert [r["value"] for r in data["cycling_ftp"]] == [250, 200]
    assert [r["rank"] for r in data["body_weight"]] == [1, 2, 3]
    other_data = client.get("/highlights/measurements", headers=other).json()["data"]
    assert all(
        record["measurement_id"] not in ids
        for records in other_data.values()
        for record in records
    )
    assert data["body_weight"][0] == {
        "metric": "body_weight",
        "rank": 1,
        "scope": "lifetime",
        "year": None,
        "value": 65,
        "measured_at": "2026-03-01T10:00:00Z",
        "source": "manual",
        "measurement_id": ids[3],
        "activity_id": None,
        "exercise_id": None,
    }
    assert (
        client.patch(
            "/measurements/personal_metrics/body_weight/direction",
            headers=owner,
            params={"direction": "higher"},
        ).status_code
        == 204
    )
    assert (
        client.patch(
            f"/measurements/personal_metrics/{ids[0]}",
            headers=owner,
            json={"value": 90},
        ).status_code
        == 200
    )
    assert (
        client.delete(
            f"/measurements/personal_metrics/{ids[1]}", headers=owner
        ).status_code
        == 204
    )
    data = client.get("/highlights/measurements", headers=owner).json()["data"]
    assert [r["value"] for r in data["body_weight"]] == [90, 75, 65]


def test_records_year_uses_local_boundaries_and_breaks_ties(
    client: TestClient, temp_user_token: str
) -> None:
    headers = {"Authorization": f"Bearer {temp_user_token}"}
    _create(client, headers, "body_weight", 1, "2025-12-31T22:59:59Z")
    first = _create(client, headers, "body_weight", 70, "2025-12-31T23:00:00Z")
    second = _create(client, headers, "body_weight", 70, "2025-12-31T23:00:00Z")
    latest = _create(client, headers, "body_weight", 70, "2026-12-31T22:59:59Z")
    _create(client, headers, "body_weight", 1, "2026-12-31T23:00:00Z")
    response = client.get(
        "/highlights/measurements", headers=headers, params={"year": 2026}
    )
    assert response.status_code == 200
    records = response.json()["data"]["body_weight"]
    assert [r["measurement_id"] for r in records] == [
        latest,
        *sorted([first, second], reverse=True),
    ]
    assert all(r["scope"] == "yearly" and r["year"] == 2026 for r in records)
    for invalid_year in (1999, 9999):
        assert (
            client.get(
                "/highlights/measurements",
                headers=headers,
                params={"year": invalid_year},
            ).status_code
            == 422
        )
