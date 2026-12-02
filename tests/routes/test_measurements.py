from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session, col, select

from verve_backend.models import Exercise, ValueDirection


@pytest.fixture
def lower_weight_direction(db: Session, active_exercise_id: str) -> Iterator[None]:
    exercise = db.get(Exercise, UUID(active_exercise_id))
    assert exercise is not None
    original_direction = exercise.weight_direction
    exercise.weight_direction = ValueDirection.LOWER
    db.commit()
    yield
    exercise.weight_direction = original_direction
    db.commit()


@pytest.mark.parametrize("resource", ["personal_metrics", "exercise_weights"])
def test_measurement_write_lifecycle(
    client: TestClient,
    temp_user_token: str,
    user2_token: str,
    active_exercise_id: str,
    resource: str,
) -> None:
    path = f"/measurements/{resource}"
    owner = {"Authorization": f"Bearer {temp_user_token}"}
    other_user = {"Authorization": f"Bearer {user2_token}"}
    measured_at = "2026-11-29T10:00:00+01:00"
    if resource == "personal_metrics":
        value_field, value = "value", 240
        initial = {"kind": "cycling_ftp", value_field: value}
    else:
        value_field, value = "weight", 65
        initial = {
            "exercise_id": active_exercise_id,
            value_field: value,
        }

    response = client.post(
        path, headers=owner, json={**initial, "measured_at": measured_at}
    )
    assert response.status_code == 201
    created = response.json()
    assert created["measured_at"] == "2026-11-29T09:00:00Z"
    assert created[value_field] == value
    assert "user_id" not in created
    item_path = f"{path}/{created['id']}"

    assert (
        client.patch(
            item_path, headers=other_user, json={value_field: value + 5}
        ).status_code
        == 404
    )
    assert client.delete(item_path, headers=other_user).status_code == 404
    fields = (
        ("measured_at", "kind", "value")
        if resource == "personal_metrics"
        else ("measured_at", "exercise_id", "weight")
    )
    for field in fields:
        assert (
            client.patch(item_path, headers=owner, json={field: None}).status_code
            == 422
        )
    response = client.patch(item_path, headers=owner, json={})
    assert response.status_code == 200
    assert response.json() == created

    response = client.patch(
        item_path, headers=owner, json={"measured_at": "2026-11-30T09:00:00Z"}
    )
    assert response.status_code == 200
    assert response.json()[value_field] == value
    assert response.json()["measured_at"] == "2026-11-30T09:00:00Z"

    patch: dict[str, int | None] = {value_field: value + 5}
    response = client.patch(item_path, headers=owner, json=patch)
    assert response.status_code == 200
    assert response.json()[value_field] == value + 5

    response = client.delete(item_path, headers=owner)
    assert response.status_code == 204
    assert response.content == b""
    assert client.delete(item_path, headers=owner).status_code == 404


def test_exercise_weight_rejects_unknown_exercise_on_create_or_change(
    client: TestClient, temp_user_token: str, active_exercise_id: str
) -> None:
    headers = {"Authorization": f"Bearer {temp_user_token}"}
    path = "/measurements/exercise_weights"
    unknown_id = str(uuid4())
    payload = {"measured_at": "2026-11-29T09:00:00Z", "weight": 50}
    response = client.post(
        path, headers=headers, json={**payload, "exercise_id": unknown_id}
    )
    assert response.status_code == 404

    response = client.post(
        path, headers=headers, json={**payload, "exercise_id": active_exercise_id}
    )
    assert response.status_code == 201
    item_path = f"{path}/{response.json()['id']}"
    response = client.patch(
        item_path, headers=headers, json={"exercise_id": unknown_id, "weight": 99}
    )
    assert response.status_code == 404

    response = client.patch(item_path, headers=headers, json={"weight": 50})
    assert response.status_code == 200
    assert response.json()["exercise_id"] == active_exercise_id
    assert response.json()["weight"] == 50


def test_exercise_weight_can_keep_but_cannot_select_an_inactive_exercise(
    client: TestClient,
    db: Session,
    temp_user_token: str,
    active_exercise_id: str,
) -> None:
    headers = {"Authorization": f"Bearer {temp_user_token}"}
    path = "/measurements/exercise_weights"
    payload = {"measured_at": "2026-11-29T09:00:00Z", "weight": 50}
    original_id = UUID(active_exercise_id)
    replacement_id = db.exec(
        select(Exercise.id)
        .where(col(Exercise.is_active).is_(True), col(Exercise.id) != original_id)
        .limit(1)
    ).one()

    response = client.post(
        path, headers=headers, json={**payload, "exercise_id": active_exercise_id}
    )
    assert response.status_code == 201
    item_path = f"{path}/{response.json()['id']}"
    exercise = db.get(Exercise, original_id)
    assert exercise is not None
    exercise.is_active = False
    db.commit()
    try:
        response = client.post(
            path, headers=headers, json={**payload, "exercise_id": active_exercise_id}
        )
        assert response.status_code == 404

        response = client.patch(
            item_path,
            headers=headers,
            json={"exercise_id": active_exercise_id, "weight": 55},
        )
        assert response.status_code == 200
        assert response.json()["exercise_id"] == active_exercise_id
        assert response.json()["weight"] == 55

        response = client.patch(
            item_path, headers=headers, json={"exercise_id": str(replacement_id)}
        )
        assert response.status_code == 200
        assert response.json()["exercise_id"] == str(replacement_id)

        response = client.patch(
            item_path, headers=headers, json={"exercise_id": active_exercise_id}
        )
        assert response.status_code == 404
    finally:
        exercise.is_active = True
        db.commit()


def test_measurement_history_and_overview_follow_manual_changes(
    client: TestClient, temp_user_token: str, user2_token: str
) -> None:
    owner = {"Authorization": f"Bearer {temp_user_token}"}
    other = {"Authorization": f"Bearer {user2_token}"}
    path = "/measurements/personal_metrics"
    older = client.post(
        path,
        headers=owner,
        json={
            "kind": "body_weight",
            "value": 70,
            "measured_at": "2026-01-01T10:00:00+01:00",
        },
    ).json()
    newer = client.post(
        path,
        headers=owner,
        json={
            "kind": "body_weight",
            "value": 72,
            "measured_at": "2026-01-02T09:00:00Z",
        },
    ).json()
    client.post(
        path,
        headers=other,
        json={
            "kind": "body_weight",
            "value": 90,
            "measured_at": "2026-01-03T09:00:00Z",
        },
    )
    history = client.get(
        "/measurements/personal_metrics/body_weight/history", headers=owner
    )
    assert history.status_code == 200
    assert history.json()["direction"] == "lower"
    assert [point["value"] for point in history.json()["data"]] == [70, 72]
    assert history.json()["data"][0]["measured_at"] == "2026-01-01T09:00:00Z"
    overview = client.get("/measurements/overview", headers=owner)
    assert overview.status_code == 200
    assert overview.json()["data"][0]["direction"] == "lower"
    assert overview.json()["data"][0]["latest"]["measurement_id"] == newer["id"]
    client.delete(f"{path}/{newer['id']}", headers=owner)
    assert (
        client.get("/measurements/overview", headers=owner).json()["data"][0]["latest"][
            "measurement_id"
        ]
        == older["id"]
    )


def test_exercise_history_combines_snapshots_and_manual_measurements(
    client: TestClient,
    db: Session,
    temp_user_token: str,
    temp_user_id: UUID,
    user2_token: str,
    active_exercise_id: str,
    lower_weight_direction: None,
) -> None:
    from datetime import datetime, timedelta, timezone

    from verve_backend.models import Activity

    activity = Activity(
        user_id=temp_user_id,
        timezone="Europe/Berlin",
        start=datetime(2026, 1, 1, 9, tzinfo=timezone.utc),
        duration=timedelta(hours=1),
        distance=None,
        type_id=1,
        sub_type_id=None,
        name="Strength",
    )
    db.add(activity)
    db.commit()
    activity_id = str(activity.id)
    headers = {"Authorization": f"Bearer {temp_user_token}"}
    history_path = f"/measurements/exercise_weights/{active_exercise_id}/history"
    template = client.post(
        "/strength_training/exercise_plans",
        headers=headers,
        json={
            "name": "Measurements test",
            "entries": [
                {"exercise_id": active_exercise_id, "weight": weight}
                for weight in (None, 0, 40, 50)
            ],
        },
    )
    assert template.status_code == 201
    result = client.get(history_path, headers=headers)
    assert result.status_code == 200
    assert result.json()["data"] == []
    assert result.json()["direction"] == "lower"

    activity_plan_path = f"/strength_training/activity_exercise_plans/{activity_id}"
    snapshot = client.post(
        activity_plan_path, headers=headers, params={"plan_id": template.json()["id"]}
    )
    assert snapshot.status_code == 201
    heaviest = next(
        entry for entry in snapshot.json()["entries"] if entry["weight"] == 50
    )
    manual = client.post(
        "/measurements/exercise_weights",
        headers=headers,
        json={
            "exercise_id": active_exercise_id,
            "weight": 0,
            "measured_at": "2026-01-01T10:00:00+01:00",
        },
    )
    assert manual.status_code == 201
    manual_id = manual.json()["id"]
    result = client.get(history_path, headers=headers)
    assert result.status_code == 200
    assert result.json()["direction"] == "lower"
    points = result.json()["data"]
    assert [(p["source"], p["value"]) for p in points] == [
        ("activity", 50),
        ("manual", 0),
    ]
    assert points[0]["activity_id"] == activity_id
    assert points[0]["measurement_id"] is None
    assert points[1]["measurement_id"] == manual_id
    assert points[1]["activity_id"] is None
    assert all(p["measured_at"] == "2026-01-01T09:00:00Z" for p in points)
    overview = client.get("/measurements/overview", headers=headers).json()["data"]
    assert overview[0]["latest"]["measurement_id"] == manual_id
    assert overview[0]["direction"] == "lower"

    other = {"Authorization": f"Bearer {user2_token}"}
    result = client.get(history_path, headers=other)
    assert result.status_code == 200
    for point in result.json()["data"]:
        assert point["activity_id"] != activity_id
        assert point["measurement_id"] != manual_id
    result = client.get("/measurements/overview", headers=other)
    assert result.status_code == 200
    for item in result.json()["data"]:
        assert item["latest"]["activity_id"] != activity_id
        assert item["latest"]["measurement_id"] != manual_id

    result = client.patch(
        f"{activity_plan_path}/entry",
        headers=headers,
        json={"entry_id": heaviest["id"], "weight": 30},
    )
    assert result.status_code == 200
    result = client.get(history_path, headers=headers)
    assert [point["value"] for point in result.json()["data"]] == [40, 0]

    assert client.delete(activity_plan_path, headers=headers).status_code == 204
    result = client.get(history_path, headers=headers)
    assert [point["measurement_id"] for point in result.json()["data"]] == [manual_id]


def test_personal_directions_are_independent_and_user_scoped(
    client: TestClient,
    db: Session,
    temp_user_token: str,
    temp_user_id: UUID,
    user2_token: str,
) -> None:
    owner = {"Authorization": f"Bearer {temp_user_token}"}
    other = {"Authorization": f"Bearer {user2_token}"}
    settings_path = "/users/me/settings"
    defaults = {"body_weight": "lower", "cycling_ftp": "higher"}
    stored = (
        db.connection()
        .execute(
            text(
                "SELECT personal_metric_directions FROM user_settings "
                "WHERE user_id = :user_id"
            ),
            {"user_id": temp_user_id},
        )
        .scalar_one()
    )
    assert stored == defaults
    assert (
        client.get(settings_path, headers=owner).json()["settings"][
            "personal_metric_directions"
        ]
        == defaults
    )
    for kind, default in defaults.items():
        result = client.get(
            f"/measurements/personal_metrics/{kind}/history", headers=owner
        )
        assert result.json() == {"direction": default, "data": []}

    for kind, direction in (("body_weight", "higher"), ("cycling_ftp", "lower")):
        response = client.patch(
            f"/measurements/personal_metrics/{kind}/direction",
            headers=owner,
            params={"direction": direction},
        )
        assert response.status_code == 204
        assert response.content == b""
        result = client.get(
            f"/measurements/personal_metrics/{kind}/history", headers=owner
        )
        assert result.json()["direction"] == direction
        assert (
            client.get(
                f"/measurements/personal_metrics/{kind}/history", headers=other
            ).json()["direction"]
            != direction
        )
        response = client.post(
            "/measurements/personal_metrics",
            headers=owner,
            json={"kind": kind, "value": 70, "measured_at": "2026-01-01T09:00:00Z"},
        )
        assert response.status_code == 201

    assert client.get(settings_path, headers=owner).json()["settings"][
        "personal_metric_directions"
    ] == {"body_weight": "higher", "cycling_ftp": "lower"}
    overview = client.get("/measurements/overview", headers=owner).json()["data"]
    assert {item["kind"]: item["direction"] for item in overview} == {
        "body_weight": "higher",
        "cycling_ftp": "lower",
    }
    assert (
        client.get(settings_path, headers=other).json()["settings"][
            "personal_metric_directions"
        ]
        == defaults
    )


def test_personal_direction_rejects_an_invalid_value(
    client: TestClient, temp_user_token: str
) -> None:
    headers = {"Authorization": f"Bearer {temp_user_token}"}
    response = client.patch(
        "/measurements/personal_metrics/body_weight/direction",
        headers=headers,
        params={"direction": "neutral"},
    )
    assert response.status_code == 422
    history = client.get(
        "/measurements/personal_metrics/body_weight/history", headers=headers
    )
    assert history.json()["direction"] == "lower"


def test_history_rejects_invalid_identifiers(
    client: TestClient, user1_token: str
) -> None:
    headers = {"Authorization": f"Bearer {user1_token}"}
    assert (
        client.get(
            "/measurements/personal_metrics/exercise_weight/history", headers=headers
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/measurements/exercise_weights/invalid/history", headers=headers
        ).status_code
        == 422
    )
    assert client.get("/measurements/history", headers=headers).status_code == 404


def test_history_rejects_unknown_exercise(client: TestClient, user1_token: str) -> None:
    response = client.get(
        f"/measurements/exercise_weights/{uuid4()}/history",
        headers={"Authorization": f"Bearer {user1_token}"},
    )
    assert response.status_code == 404
