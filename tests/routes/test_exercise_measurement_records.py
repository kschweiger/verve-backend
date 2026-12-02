from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from verve_backend.models import Activity, Exercise, ValueDirection


@pytest.fixture
def higher_weight_direction(db: Session, active_exercise_id: str) -> Iterator[None]:
    exercise = db.get(Exercise, UUID(active_exercise_id))
    assert exercise is not None
    original_direction = exercise.weight_direction
    exercise.weight_direction = ValueDirection.HIGHER
    db.commit()
    yield
    exercise.weight_direction = original_direction
    db.commit()


def test_exercise_records_use_direction_and_refresh_after_snapshot_changes(
    client: TestClient,
    db: Session,
    temp_user_token: str,
    temp_user_id: UUID,
    user2_token: str,
    active_exercise_id: str,
) -> None:
    headers = {"Authorization": f"Bearer {temp_user_token}"}
    exercise = db.get(Exercise, UUID(active_exercise_id))
    assert exercise is not None
    original_direction = exercise.weight_direction
    exercise.weight_direction = ValueDirection.LOWER
    activity = Activity(
        user_id=temp_user_id,
        timezone="Europe/Berlin",
        start=datetime(2026, 1, 1, 9, tzinfo=timezone.utc),
        duration=timedelta(hours=1),
        distance=None,
        type_id=1,
        sub_type_id=None,
        name="Strength records",
    )
    db.add(activity)
    db.commit()
    try:
        template = client.post(
            "/strength_training/exercise_plans",
            headers=headers,
            json={
                "name": "Records",
                "entries": [
                    {"exercise_id": active_exercise_id, "weight": weight}
                    for weight in (None, 25, 15)
                ],
            },
        )
        assert template.status_code == 201
        assert (
            "exercise_weight"
            not in client.get("/highlights/measurements", headers=headers).json()[
                "data"
            ]
        )
        path = f"/strength_training/activity_exercise_plans/{activity.id}"
        snapshot = client.post(
            path, headers=headers, params={"plan_id": template.json()["id"]}
        )
        assert snapshot.status_code == 201
        entries = snapshot.json()["entries"]
        result = client.get("/highlights/measurements", headers=headers)
        assert result.status_code == 200
        records = result.json()["data"]["exercise_weight"]
        assert [(r["value"], r["source"], r["rank"]) for r in records] == [
            (15, "activity", 1)
        ]
        assert records[0]["activity_id"] == str(activity.id)
        assert records[0]["measurement_id"] is None
        history = client.get(
            f"/measurements/exercise_weights/{active_exercise_id}/history",
            headers=headers,
        )
        assert history.json()["data"][0]["value"] == 25
        other = client.get(
            "/highlights/measurements",
            headers={"Authorization": f"Bearer {user2_token}"},
        )
        assert all(
            r["activity_id"] != str(activity.id)
            for r in other.json()["data"].get("exercise_weight", [])
        )
        entry = next(entry for entry in entries if entry["weight"] == 15)
        assert (
            client.patch(
                f"{path}/entry",
                headers=headers,
                json={"entry_id": entry["id"], "weight": 30},
            ).status_code
            == 200
        )
        assert (
            client.get("/highlights/measurements", headers=headers).json()["data"][
                "exercise_weight"
            ][0]["value"]
            == 25
        )
        exercise.weight_direction = ValueDirection.HIGHER
        db.commit()
        assert (
            client.get("/highlights/measurements", headers=headers).json()["data"][
                "exercise_weight"
            ][0]["value"]
            == 30
        )
        assert client.delete(path, headers=headers).status_code == 204
        assert (
            "exercise_weight"
            not in client.get("/highlights/measurements", headers=headers).json()[
                "data"
            ]
        )
    finally:
        exercise.weight_direction = original_direction
        db.commit()


def test_exercise_records_rank_manual_ties_and_limit_to_three(
    client: TestClient,
    temp_user_token: str,
    active_exercise_id: str,
    higher_weight_direction: None,
) -> None:
    headers = {"Authorization": f"Bearer {temp_user_token}"}
    path = "/measurements/exercise_weights"
    measurements = []
    for value, measured_at in [
        (0, "2026-01-01T09:00:00Z"),
        (10, "2026-01-02T09:00:00Z"),
        (10, "2026-01-03T09:00:00Z"),
        (20, "2026-01-04T09:00:00Z"),
    ]:
        response = client.post(
            path,
            headers=headers,
            json={
                "exercise_id": active_exercise_id,
                "weight": value,
                "measured_at": measured_at,
            },
        )
        assert response.status_code == 201
        measurements.append(response.json())
    response = client.get("/highlights/measurements", headers=headers)
    assert response.status_code == 200
    records = response.json()["data"]["exercise_weight"]
    assert [(r["value"], r["rank"], r["measurement_id"]) for r in records] == [
        (20, 1, measurements[3]["id"]),
        (10, 2, measurements[2]["id"]),
        (10, 3, measurements[1]["id"]),
    ]
    assert (
        client.delete(f"{path}/{measurements[3]['id']}", headers=headers).status_code
        == 204
    )
    records = client.get("/highlights/measurements", headers=headers).json()["data"][
        "exercise_weight"
    ]
    assert [(r["value"], r["rank"]) for r in records] == [(10, 1), (10, 2), (0, 3)]


def test_exercise_records_filter_local_year_before_ranking_both_sources(
    client: TestClient,
    db: Session,
    temp_user_token: str,
    temp_user_id: UUID,
    active_exercise_id: str,
) -> None:
    headers = {"Authorization": f"Bearer {temp_user_token}"}
    assert (
        client.patch(
            "/users/me/timezone",
            headers=headers,
            params={"timezone_name": "Europe/Berlin"},
        ).status_code
        == 200
    )
    for timestamp, weight in [
        ("2025-12-31T23:30:00Z", 10),
        ("2026-12-31T23:30:00Z", 100),
    ]:
        response = client.post(
            "/measurements/exercise_weights",
            headers=headers,
            json={
                "exercise_id": active_exercise_id,
                "weight": weight,
                "measured_at": timestamp,
            },
        )
        assert response.status_code == 201
    for start, weight in [
        (datetime(2025, 12, 31, 23, 45, tzinfo=timezone.utc), 20),
        (datetime(2026, 12, 31, 23, 45, tzinfo=timezone.utc), 200),
    ]:
        activity = Activity(
            user_id=temp_user_id,
            timezone="Europe/Berlin",
            start=start,
            duration=timedelta(hours=1),
            distance=None,
            type_id=1,
            sub_type_id=None,
            name="Year boundary",
        )
        db.add(activity)
        db.commit()
        response = client.post(
            f"/strength_training/activity_exercise_plans/{activity.id}/exercises",
            headers=headers,
            json={"exercise_id": active_exercise_id, "weight": weight},
        )
        assert response.status_code == 201
    response = client.get(
        "/highlights/measurements", headers=headers, params={"year": 2026}
    )
    assert response.status_code == 200
    records = response.json()["data"]["exercise_weight"]
    assert {(record["source"], record["value"]) for record in records} == {
        ("manual", 10),
        ("activity", 20),
    }
    assert [record["rank"] for record in records] == [1, 2]
