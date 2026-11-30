from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, select

from verve_backend.models import Exercise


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
            "repetitions": 5,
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
    assert (
        client.patch(item_path, headers=owner, json={value_field: None}).status_code
        == 400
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
    if resource == "exercise_weights":
        assert response.json()["repetitions"] == 5
        patch["repetitions"] = None
    response = client.patch(item_path, headers=owner, json=patch)
    assert response.status_code == 200
    assert response.json()[value_field] == value + 5
    if resource == "exercise_weights":
        assert response.json()["repetitions"] is None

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

    response = client.patch(item_path, headers=headers, json={"repetitions": 8})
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
