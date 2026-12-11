import io
import json
from datetime import UTC, datetime, timedelta
from importlib import resources
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel
from pytest_mock import MockerFixture
from sqlmodel import Session, select

from verve_backend import crud
from verve_backend.core.meta_data import LapData, SetData, SwimmingMetaData, SwimStyle
from verve_backend.models import (
    ActivitiesPublic,
    Activity,
    ActivityCreate,
    ActivityHighlight,
    ActivityPublic,
    ActivityTag,
    ActivityTagCategory,
    ActivityType,
    EquipmentSet,
    Image,
    LocationCreate,
    RawTrackData,
    TrackPoint,
    UserPublic,
)


def test_activity_description_lifecycle(
    client: TestClient,
    temp_user_token: str,
    user2_token: str,
) -> None:
    headers = {"Authorization": f"Bearer {temp_user_token}"}
    description = "# Bergtour 🏔️\n\n" + "- Über den Grat **weiter**\n" * 100
    created = client.post(
        "/activity/",
        headers=headers,
        json={
            "start": "2025-01-01T10:00:00Z",
            "duration": "PT30M",
            "distance": 1.0,
            "type_id": 1,
            "sub_type_id": None,
            "name": "Bergtour",
            "description": description,
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["description"] == description
    path = f"/activity/{created.json()['id']}"

    other_headers = {"Authorization": f"Bearer {user2_token}"}
    assert client.get(path, headers=other_headers).status_code == 404
    assert (
        client.patch(
            path, headers=other_headers, json={"description": "Unberechtigt"}
        ).status_code
        == 404
    )

    detail = client.get(path, headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["description"] == description

    listing = client.get("/activity/", headers=headers)
    assert listing.status_code == 200, listing.text
    item = next(
        row for row in listing.json()["data"] if row["id"] == created.json()["id"]
    )
    assert "description" not in item

    replacement = "## Nachtrag\n\nSchnee am Gipfel"
    for patch, expected in (
        ({"description": replacement}, replacement),
        ({"name": "Umbenannt"}, replacement),
        ({"description": None}, None),
    ):
        updated = client.patch(path, headers=headers, json=patch)
        assert updated.status_code == 200, updated.text
        assert updated.json()["description"] == expected
        detail = client.get(path, headers=headers)
        assert detail.status_code == 200, detail.text
        assert detail.json()["description"] == expected


def test_get_activities(client: TestClient, user1_token: str) -> None:
    response = client.get(
        "/activity",
        headers={"Authorization": f"Bearer {user1_token}"},
    )
    assert response.status_code == 200
    data = ActivitiesPublic.model_validate(response.json())
    assert len(data.data) >= 1

    read_test_id = data.data[0].id
    response = client.get(
        f"/activity/{read_test_id}",
        headers={"Authorization": f"Bearer {user1_token}"},
    )
    assert response.status_code == 200
    assert response.json()["description"] is None


@pytest.mark.parametrize(
    ("start_text", "timezone_name", "expected_start"),
    [
        ("2025-01-01T00:30:00", None, datetime(2025, 1, 1, 8, 30, tzinfo=UTC)),
        (
            "2025-01-01T00:30:00",
            "Europe/Berlin",
            datetime(2024, 12, 31, 23, 30, tzinfo=UTC),
        ),
        (
            "2025-01-01T00:30:00+02:00",
            None,
            datetime(2024, 12, 31, 22, 30, tzinfo=UTC),
        ),
    ],
)
def test_create_activity_resolves_start_to_utc(
    client: TestClient,
    temp_user_token: str,
    start_text: str,
    timezone_name: str | None,
    expected_start: datetime,
) -> None:
    headers = {"Authorization": f"Bearer {temp_user_token}"}
    response = client.patch(
        "/users/me/timezone",
        headers=headers,
        params={"timezone_name": "America/Los_Angeles"},
    )
    assert response.status_code == 200

    response = client.post(
        "/activity",
        headers=headers,
        params={"timezone_name": timezone_name} if timezone_name else None,
        json={
            "start": start_text,
            "duration": 1800,
            "distance": 1.0,
            "type_id": 1,
            "sub_type_id": None,
            "name": "Timezone test",
        },
    )
    assert response.status_code == 200
    activity = ActivityPublic.model_validate(response.json())
    assert activity.start == expected_start
    assert activity.timezone == (timezone_name or "America/Los_Angeles")


@pytest.mark.parametrize(
    ("timezone_name", "expected_name"),
    [(None, "Afternoon Ride"), ("Europe/Berlin", "Night Ride")],
)
def test_create_activity_names_in_effective_timezone(
    client: TestClient,
    temp_user_token: str,
    timezone_name: str | None,
    expected_name: str,
) -> None:
    headers = {"Authorization": f"Bearer {temp_user_token}"}
    response = client.patch(
        "/users/me/timezone",
        headers=headers,
        params={"timezone_name": "America/Los_Angeles"},
    )
    assert response.status_code == 200

    params = {"locale": "en"}
    if timezone_name is not None:
        params["timezone_name"] = timezone_name
    response = client.post(
        "/activity",
        headers=headers,
        params=params,
        json={
            "start": "2025-01-01T00:30:00Z",
            "duration": 1800,
            "distance": 1.0,
            "type_id": 1,
            "sub_type_id": None,
            "name": None,
        },
    )
    assert response.status_code == 200
    assert ActivityPublic.model_validate(response.json()).name == expected_name


@pytest.mark.parametrize(
    ("timestamp", "timezone_name", "expected_start", "expected_name"),
    [
        (
            "2025-01-01T00:30:00",
            None,
            datetime(2024, 12, 31, 23, 30, tzinfo=UTC),
            "Night Ride",
        ),
        (
            "2025-01-01T00:30:00Z",
            None,
            datetime(2025, 1, 1, 0, 30, tzinfo=UTC),
            "Night Ride",
        ),
        (
            "2025-01-01T00:30:00",
            "Europe/Berlin",
            datetime(2024, 12, 31, 23, 30, tzinfo=UTC),
            "Night Ride",
        ),
    ],
)
def test_auto_gpx_resolves_track_times_to_utc(
    client: TestClient,
    db: Session,
    temp_user_token: str,
    timestamp: str,
    timezone_name: str | None,
    expected_start: datetime,
    expected_name: str,
    celery_eager: None,
) -> None:
    headers = {"Authorization": f"Bearer {temp_user_token}"}
    response = client.patch(
        "/users/me/timezone",
        headers=headers,
        params={"timezone_name": "America/Los_Angeles"},
    )
    assert response.status_code == 200

    later_timestamp = (
        "2025-01-01T00:40:00Z" if timestamp.endswith("Z") else "2025-01-01T00:40:00"
    )
    gpx = (
        '<gpx version="1.1" creator="test"><trk><trkseg>'
        f'<trkpt lat="48.0" lon="11.0"><time>{timestamp}</time></trkpt>'
        f'<trkpt lat="48.001" lon="11.001"><time>{later_timestamp}</time></trkpt>'
        "</trkseg></trk></gpx>"
    ).encode()
    response = client.post(
        "/activity/auto/",
        headers=headers,
        params={
            "type_id": 1,
            "locale": "en",
            **({"timezone_name": timezone_name} if timezone_name else {}),
        },
        files={"file": ("timezone.gpx", gpx, "application/gpx+xml")},
    )
    assert response.status_code == 200
    activity = ActivityPublic.model_validate(response.json())
    assert activity.start == expected_start
    assert activity.name == expected_name
    assert activity.timezone == (timezone_name or "Europe/Berlin")
    first_point = db.exec(
        select(TrackPoint).where(TrackPoint.activity_id == activity.id)
    ).first()
    assert first_point is not None
    assert first_point.time == expected_start


def test_auto_geojson_resolves_offsetless_track_times(
    client: TestClient,
    db: Session,
    temp_user_token: str,
    celery_eager: None,
) -> None:
    data = json.loads(
        resources.files("tests.resources").joinpath("processed_Walk.json").read_text()
    )
    data["properties"] = None
    for feature in data["features"]:
        feature["properties"]["coordTimes"] = [
            value.removesuffix("Z") for value in feature["properties"]["coordTimes"]
        ]

    response = client.post(
        "/activity/auto/",
        headers={"Authorization": f"Bearer {temp_user_token}"},
        params={"type_id": 2, "sub_type_id": 7, "timezone_name": "Europe/Berlin"},
        files={"file": ("Walk.json", json.dumps(data), "application/json")},
    )
    assert response.status_code == 200
    activity = ActivityPublic.model_validate(response.json())
    expected = datetime(2026, 1, 13, 14, 22, 2, tzinfo=UTC)
    assert activity.start == expected
    first_point = db.exec(
        select(TrackPoint).where(TrackPoint.activity_id == activity.id)
    ).first()
    assert first_point is not None
    assert first_point.time == expected


def test_get_activities_filters_by_user_local_period(
    db: Session, client: TestClient, temp_user_token: str, temp_user_id: UUID
) -> None:
    headers = {"Authorization": f"Bearer {temp_user_token}"}
    response = client.patch(
        "/users/me/timezone",
        headers=headers,
        params={"timezone_name": "America/Los_Angeles"},
    )
    assert response.status_code == 200

    starts = {
        "previous_year": datetime(2025, 1, 1, 7, 30, tzinfo=UTC),
        "new_year": datetime(2025, 1, 1, 8, 30, tzinfo=UTC),
        "march_start": datetime(2025, 3, 1, 8, 30, tzinfo=UTC),
        "march_end": datetime(2025, 4, 1, 6, 30, tzinfo=UTC),
        "april_start": datetime(2025, 4, 1, 7, 30, tzinfo=UTC),
    }
    db.add_all(
        Activity(
            timezone="Europe/Berlin",
            start=start,
            duration=timedelta(minutes=30),
            distance=1.0,
            moving_duration=timedelta(minutes=30),
            type_id=1,
            sub_type_id=None,
            name=name,
            user_id=temp_user_id,
        )
        for name, start in starts.items()
    )
    db.commit()

    for params, expected_names in [
        ({"year": 2024}, {"previous_year"}),
        ({"year": 2025, "month": 3}, {"march_start", "march_end"}),
        ({"year": 2025, "month": 4}, {"april_start"}),
    ]:
        response = client.get("/activity", headers=headers, params=params)
        assert response.status_code == 200
        activities = ActivitiesPublic.model_validate(response.json())
        assert {activity.name for activity in activities.data} == expected_names


def test_get_activities_tags(
    db: Session, client: TestClient, temp_user_token: str, temp_user_id: UUID
) -> None:
    cat = ActivityTagCategory(name="Some activity category", user_id=temp_user_id)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    tag_1 = ActivityTag(name="Tag 1", category_id=cat.id, user_id=temp_user_id)
    tag_2 = ActivityTag(name="Tag 2", category_id=cat.id, user_id=temp_user_id)
    db.add_all([tag_1, tag_2])
    db.commit()
    db.refresh(tag_1)
    db.refresh(tag_2)
    activity_1 = Activity(
        timezone="Europe/Berlin",
        start=datetime(2024, 1, 1, 10).astimezone(),
        duration=timedelta(minutes=30),
        distance=1.0,
        moving_duration=timedelta(minutes=25),
        type_id=1,
        sub_type_id=None,
        name="Some Name",
        user_id=temp_user_id,
    )
    activity_2 = Activity(
        timezone="Europe/Berlin",
        start=datetime(2024, 1, 5, 10).astimezone(),
        duration=timedelta(minutes=30),
        distance=2.0,
        moving_duration=timedelta(minutes=25),
        type_id=1,
        sub_type_id=None,
        name="Some Name",
        user_id=temp_user_id,
    )
    activity_3 = Activity(
        timezone="Europe/Berlin",
        start=datetime(2024, 1, 8, 10).astimezone(),
        duration=timedelta(minutes=30),
        distance=2.0,
        moving_duration=timedelta(minutes=25),
        type_id=1,
        sub_type_id=None,
        name="Some Name",
        user_id=temp_user_id,
    )

    activity_1.tags.append(tag_1)
    activity_2.tags.append(tag_2)
    db.add_all([activity_1, activity_2, activity_3])
    db.commit()
    db.refresh(activity_1)
    db.refresh(activity_2)
    db.refresh(activity_3)

    response = client.get(
        "/activity",
        headers={"Authorization": f"Bearer {temp_user_token}"},
    )

    assert response.status_code == 200
    data = ActivitiesPublic.model_validate(response.json())
    assert len(data.data) == 3

    response = client.get(
        "/activity",
        headers={"Authorization": f"Bearer {temp_user_token}"},
        params={"tag_id": tag_1.id},
    )

    assert response.status_code == 200
    data = ActivitiesPublic.model_validate(response.json())
    assert len(data.data) == 1

    response = client.get(
        "/activity",
        headers={"Authorization": f"Bearer {temp_user_token}"},
        params={"category_id": cat.id},
    )

    assert response.status_code == 200
    data = ActivitiesPublic.model_validate(response.json())
    assert len(data.data) == 2

    response = client.get(
        "/activity",
        headers={"Authorization": f"Bearer {temp_user_token}"},
        params={
            "tag_id": tag_1.id,
            "category_id": cat.id,
        },
    )

    assert response.status_code == 400


@pytest.mark.parametrize(
    ("params", "name", "type_id", "exp_name"),
    [
        ({}, None, 1, "Morning Ride"),
        ({}, None, 3, "Morning Activity"),
        ({"locale": "en"}, None, 1, "Morning Ride"),
        ({"locale": "de"}, "Schöne Ausfahrt", 1, "Schöne Ausfahrt"),
    ],
)
def test_create_activity_wo_name(
    client: TestClient,
    user1_token: str,
    params: dict[str, str],
    name: str | None,
    type_id: int,
    exp_name: str,
) -> None:
    activity_create = ActivityCreate(
        start=datetime(2024, 1, 1, 10).astimezone(),
        duration=timedelta(minutes=30),
        distance=1.0,
        moving_duration=timedelta(minutes=25),
        type_id=type_id,
        sub_type_id=None,
        name=name,
    )
    response = client.post(
        "/activity",
        json=activity_create.model_dump(exclude_unset=True, mode="json"),
        headers={"Authorization": f"Bearer {user1_token}"},
        params=params,
    )

    create_activity = ActivityPublic.model_validate(response.json())
    assert response.status_code == 200
    assert create_activity.name == exp_name


def test_auto_activity(
    mocker: MockerFixture,
    client: TestClient,
    user1_token: str,
) -> None:
    mock_delay = mocker.patch(
        "verve_backend.api.routes.activity.process_activity_highlights.delay"
    )
    with resources.files("tests.resources").joinpath("MyWhoosh_1.fit").open("rb") as f:
        fit_content = f.read()

    response = client.post(
        "/activity/auto/",
        headers={"Authorization": f"Bearer {user1_token}"},
        files={"file": ("MyWhoosh_1.fit", fit_content, "application/octet-stream")},
    )

    assert response.status_code == 200
    activity = ActivityPublic.model_validate(response.json())

    # Verify that activity was created with data from the FIT file
    assert activity.distance is not None
    assert activity.distance > 0
    assert activity.duration.total_seconds() > 0

    response_track = client.get(
        f"track/{activity.id}",
        headers={"Authorization": f"Bearer {user1_token}"},
    )

    assert response_track.status_code == 200
    raw_data = response_track.json()
    assert len(raw_data["data"]) > 0

    mock_delay.assert_called_once()
    call_args, call_kwargs = mock_delay.call_args

    assert len(call_args) == 0
    assert len(call_kwargs) == 2
    assert call_kwargs["activity_id"] == activity.id

    response = client.get(
        "/users/me", headers={"Authorization": f"Bearer {user1_token}"}
    )
    assert response.status_code == 200
    user = UserPublic.model_validate(response.json())

    assert call_kwargs["user_id"] == user.id


def test_auto_activity_e2e_with_eager_celery(
    client: TestClient,
    user2_token: str,
    db: Session,
    celery_eager,
) -> None:
    """
    An end-to-end test for the auto activity creation flow.

    By including the `celery_eager` fixture, we ensure that the highlight
    task runs immediately and blocks until completion before the API call returns.
    """
    # ARRANGE
    with resources.files("tests.resources").joinpath("MyWhoosh_1.fit").open("rb") as f:
        fit_content = f.read()

    # ACT: Call the API. The task will run synchronously in the same thread.
    response = client.post(
        "/activity/auto/",
        headers={"Authorization": f"Bearer {user2_token}"},
        files={"file": ("MyWhoosh_1.fit", fit_content, "application/octet-stream")},
    )
    assert response.status_code == 200
    activity_id = response.json()["id"]

    # ASSERT: Check the database for the results of the now-completed task.
    # Note: We use db_session here, which is the transactional session, to ensure
    # we see the results of the API call's transaction.
    highlights = db.exec(
        select(ActivityHighlight).where(ActivityHighlight.activity_id == activity_id)
    ).all()

    assert len(highlights) > 0
    # Example of a more specific check
    distance_highlight = next((h for h in highlights if h.metric == "distance"), None)
    assert distance_highlight is not None
    assert distance_highlight.value > 0


@pytest.mark.parametrize(
    ("update_data", "exp_values"),
    [
        (
            {"name": "new name"},
            {
                "name": "new name",
                "type_id": 1,
                "sub_type_id": 1,
                "meta_data": {},
                "distance": 1.0,
                "duration": timedelta(minutes=32),
                "moving_duration": timedelta(minutes=30),
            },
        ),
        (
            {"sub_type_id": None},
            {
                "name": "init name",
                "type_id": 1,
                "sub_type_id": None,
                "meta_data": {},
                "distance": 1.0,
                "duration": timedelta(minutes=32),
                "moving_duration": timedelta(minutes=30),
            },
        ),
        (
            {"sub_type_id": 2},
            {
                "name": "init name",
                "type_id": 1,
                "sub_type_id": 2,
                "meta_data": {},
                "distance": 1.0,
                "duration": timedelta(minutes=32),
                "moving_duration": timedelta(minutes=30),
            },
        ),
        (
            {"type_id": 2, "sub_type_id": 7},
            {
                "name": "init name",
                "type_id": 2,
                "sub_type_id": 7,
                "meta_data": {},
                "distance": 1.0,
                "duration": timedelta(minutes=32),
                "moving_duration": timedelta(minutes=30),
            },
        ),
        (
            {"meta_data": {"key": "value"}},
            {
                "name": "init name",
                "type_id": 1,
                "sub_type_id": 1,
                "meta_data": {"key": "value"},
                "distance": 1.0,
                "duration": timedelta(minutes=32),
                "moving_duration": timedelta(minutes=30),
            },
        ),
        (
            {"duration": "00:45:00"},
            {
                "name": "init name",
                "type_id": 1,
                "sub_type_id": 1,
                "meta_data": {},
                "distance": 1.0,
                "duration": timedelta(minutes=45),
                "moving_duration": timedelta(minutes=30),
            },
        ),
        (
            {"moving_duration": "00:25:00"},
            {
                "name": "init name",
                "type_id": 1,
                "sub_type_id": 1,
                "meta_data": {},
                "distance": 1.0,
                "duration": timedelta(minutes=32),
                "moving_duration": timedelta(minutes=25),
            },
        ),
        (
            {"moving_duration": None},
            {
                "name": "init name",
                "type_id": 1,
                "sub_type_id": 1,
                "meta_data": {},
                "distance": 1.0,
                "duration": timedelta(minutes=32),
                "moving_duration": None,
            },
        ),
        (
            {"distance": 2.0},
            {
                "name": "init name",
                "type_id": 1,
                "sub_type_id": 1,
                "meta_data": {},
                "distance": 2.0,
                "duration": timedelta(minutes=32),
                "moving_duration": timedelta(minutes=30),
            },
        ),
        (
            {"distance": None},
            {
                "name": "init name",
                "type_id": 1,
                "sub_type_id": 1,
                "meta_data": {},
                "distance": None,
                "duration": timedelta(minutes=32),
                "moving_duration": timedelta(minutes=30),
            },
        ),
    ],
)
def test_update_activity(
    client: TestClient,
    user1_token: str,
    update_data: dict,
    exp_values: dict,
) -> None:
    activity_create = ActivityCreate(
        start=datetime(2024, 1, 1, 11).astimezone(),
        duration=timedelta(minutes=32),
        moving_duration=timedelta(minutes=30),
        distance=1.0,
        type_id=1,
        sub_type_id=1,
        name="init name",
    )
    init_acticity = ActivityPublic.model_validate(
        client.post(
            "/activity",
            json=activity_create.model_dump(exclude_unset=True, mode="json"),
            headers={"Authorization": f"Bearer {user1_token}"},
        ).json()
    )

    response = client.patch(
        f"/activity/{init_acticity.id}",
        json=update_data,
        headers={"Authorization": f"Bearer {user1_token}"},
    )

    assert response.status_code == 200

    final_activity = ActivityPublic.model_validate(
        client.get(
            f"activity/{init_acticity.id}",
            headers={"Authorization": f"Bearer {user1_token}"},
        ).json()
    )

    for key, value in exp_values.items():
        assert value == getattr(final_activity, key)


@pytest.mark.parametrize(
    ("update_data", "exp_status"),
    [
        ({"type_id": None}, 400),
        ({"sub_type_id": 7}, 400),
        ({"sub_type_id": 99999}, 404),
        ({"type_id": 2, "sub_type_id": 1}, 400),
        ({"type_id": 2}, 400),
        ({"name": None}, 400),
        ({"meta_data": None}, 400),
        ({"duration": None}, 400),
    ],
)
def test_update_activity_errors(
    client: TestClient,
    user1_token: str,
    update_data: dict,
    exp_status: int,
) -> None:
    activity_create = ActivityCreate(
        start=datetime(2024, 1, 1, 12).astimezone(),
        duration=timedelta(minutes=30),
        distance=1.0,
        type_id=1,
        sub_type_id=1,
        name="init name",
    )
    init_acticity = ActivityPublic.model_validate(
        client.post(
            "/activity",
            json=activity_create.model_dump(exclude_unset=True, mode="json"),
            headers={"Authorization": f"Bearer {user1_token}"},
        ).json()
    )

    response = client.patch(
        f"/activity/{init_acticity.id}",
        json=update_data,
        headers={"Authorization": f"Bearer {user1_token}"},
    )

    assert response.status_code == exp_status


def test_update_swimming_metadata_resolves_times_and_preserves_other_fields(
    client: TestClient,
    db: Session,
    temp_user_id: UUID,
    temp_user_token: str,
) -> None:
    swimming = db.exec(
        select(ActivityType).where(ActivityType.name == "Swimming")
    ).one()
    assert swimming.id is not None
    activity = Activity(
        timezone="Europe/Berlin",
        start=datetime(2025, 1, 1, tzinfo=UTC),
        duration=timedelta(minutes=30),
        distance=1.0,
        type_id=swimming.id,
        sub_type_id=None,
        name="Swim",
        user_id=temp_user_id,
    )
    db.add(activity)
    db.commit()

    response = client.patch(
        f"/activity/{activity.id}",
        headers={"Authorization": f"Bearer {temp_user_token}"},
        params={"timezone_name": "Europe/Berlin"},
        json={
            "meta_data": {
                "target": "SwimmingMetaData",
                "lap_count": 1,
                "custom": "keep me",
                "laps": [
                    {
                        "index": 0,
                        "start_time": "2025-01-01T00:30:00",
                        "end_time": "2025-01-01T01:40:00+02:00",
                        "custom": "keep this too",
                    }
                ],
            }
        },
    )
    assert response.status_code == 200
    metadata = ActivityPublic.model_validate(response.json()).meta_data
    assert metadata["custom"] == "keep me"
    assert metadata["laps"][0]["custom"] == "keep this too"
    assert datetime.fromisoformat(metadata["laps"][0]["start_time"]) == datetime(
        2024, 12, 31, 23, 30, tzinfo=UTC
    )
    assert datetime.fromisoformat(metadata["laps"][0]["end_time"]) == datetime(
        2024, 12, 31, 23, 40, tzinfo=UTC
    )


@pytest.mark.parametrize(
    ("activity_type_name", "meta_data", "exp_status"),
    [
        (
            "Swimming",
            SwimmingMetaData(
                pool_length_meters=50,
                lap_count=2,
                set_count=1,
                sets=[
                    SetData(
                        index=0,
                        start_time=datetime(
                            year=2025, month=1, day=2, hour=13, minute=10
                        ).astimezone(),
                        end_time=datetime(
                            year=2025, month=1, day=2, hour=13, minute=12, second=30
                        ).astimezone(),
                        durations=timedelta(minutes=2),
                        distance_meters=100,
                        style=SwimStyle.FREESTYLE,
                        lap_start_index=0,
                        lap_end_index=1,
                        lap_count=2,
                        avg_swofl=30.0,
                    )
                ],
                laps=[
                    LapData(
                        index=0,
                        start_time=datetime(
                            year=2025, month=1, day=2, hour=13, minute=10
                        ),
                        end_time=datetime(
                            year=2025, month=1, day=2, hour=13, minute=11
                        ).astimezone(),
                        durations=timedelta(minutes=1),
                        distance_meters=50,
                        style=SwimStyle.FREESTYLE,
                        swolf=30.0,
                        rest_after=timedelta(seconds=30),
                    ),
                    LapData(
                        index=1,
                        start_time=datetime(
                            year=2025, month=1, day=2, hour=13, minute=11, second=30
                        ).astimezone(),
                        end_time=datetime(
                            year=2025, month=1, day=2, hour=13, minute=12, second=30
                        ).astimezone(),
                        durations=timedelta(minutes=1),
                        distance_meters=50,
                        style=SwimStyle.FREESTYLE,
                        swolf=30.0,
                    ),
                ],
            ),
            200,
        ),
        (
            "Swimming",
            {"some": "Data"},
            400,
        ),
    ],
)
def test_meta_data_validation(
    client: TestClient,
    db: Session,
    user1_token: str,
    activity_type_name: str,
    meta_data: BaseModel | dict,
    exp_status: int,
) -> None:
    activity_type = db.exec(
        select(ActivityType).where(ActivityType.name == activity_type_name)
    ).first()
    assert activity_type is not None
    assert activity_type.id is not None
    activity_create = ActivityCreate(
        start=datetime(2024, 1, 1, 10).astimezone(),
        duration=timedelta(minutes=30),
        distance=1.0,
        moving_duration=timedelta(minutes=25),
        type_id=activity_type.id,
        sub_type_id=None,
        name="Swiming activity",
        meta_data=meta_data.model_dump(mode="json")
        if isinstance(meta_data, BaseModel)
        else meta_data,
    )
    response = client.post(
        "/activity",
        json=activity_create.model_dump(exclude_unset=True, mode="json"),
        headers={"Authorization": f"Bearer {user1_token}"},
        params={"timezone_name": "Europe/Berlin"},
    )

    assert response.status_code == exp_status
    if exp_status == 200:
        _create_activity = ActivityPublic.model_validate(response.json())
        assert datetime.fromisoformat(
            _create_activity.meta_data["laps"][0]["start_time"].replace("Z", "+00:00")
        ) == datetime(2025, 1, 2, 12, 10, tzinfo=UTC)


def test_create_with_default_equipment_set(
    mocker: MockerFixture,
    db: Session,
    client: TestClient,
    user1_token: str,
    user1_id: UUID,
) -> None:
    set_id = crud.get_default_equipment_set(
        session=db,
        user_id=user1_id,
        # NOTE: Created in conftest
        activity_type_id=1,
        activity_sub_type_id=1,
    ).unwrap()
    assert set_id is not None
    e_set = db.get(EquipmentSet, set_id)
    assert e_set is not None
    assert len(e_set.items) > 0

    mocker.patch("verve_backend.api.routes.activity.process_activity_highlights.delay")
    with resources.files("tests.resources").joinpath("MyWhoosh_1.fit").open("rb") as f:
        fit_content = f.read()

    response = client.post(
        "/activity/auto/",
        headers={"Authorization": f"Bearer {user1_token}"},
        files={"file": ("MyWhoosh_1.fit", fit_content, "application/octet-stream")},
        params={"add_default_equipment": True, "type_id": 1, "sub_type_id": 1},
    )

    assert response.status_code == 200
    _activity = ActivityPublic.model_validate(response.json())
    activity = db.get(Activity, _activity.id)
    assert activity is not None
    assert all(e in activity.equipment for e in e_set.items)


def test_create_default_equipment_set_enabled_but_none_set(
    mocker: MockerFixture,
    db: Session,
    client: TestClient,
    user1_token: str,
    user1_id: UUID,
) -> None:
    set_id = crud.get_default_equipment_set(
        session=db,
        user_id=user1_id,
        activity_type_id=1,
        activity_sub_type_id=2,
    ).unwrap()
    assert set_id is None

    mocker.patch("verve_backend.api.routes.activity.process_activity_highlights.delay")
    with resources.files("tests.resources").joinpath("MyWhoosh_1.fit").open("rb") as f:
        fit_content = f.read()

    response = client.post(
        "/activity/auto/",
        headers={"Authorization": f"Bearer {user1_token}"},
        files={"file": ("MyWhoosh_1.fit", fit_content, "application/octet-stream")},
        params={"add_default_equipment": True, "type_id": 1, "sub_type_id": 2},
    )

    assert response.status_code == 200
    _activity = ActivityPublic.model_validate(response.json())
    activity = db.get(Activity, _activity.id)
    assert activity is not None
    assert len(activity.equipment) == 0


def test_create_activity_with_default_equipment_set(
    client: TestClient,
    db: Session,
    user1_token: str,
    user1_id: UUID,
) -> None:
    set_id = crud.get_default_equipment_set(
        session=db,
        user_id=user1_id,
        # NOTE: Created in conftest
        activity_type_id=1,
        activity_sub_type_id=1,
    ).unwrap()
    assert set_id is not None
    e_set = db.get(EquipmentSet, set_id)
    assert e_set is not None
    assert len(e_set.items) > 0

    activity_create = ActivityCreate(
        start=datetime(2024, 3, 1, 10).astimezone(),
        duration=timedelta(minutes=30),
        distance=1.0,
        moving_duration=timedelta(minutes=25),
        type_id=1,
        sub_type_id=1,
        name="Some Name",
    )
    response = client.post(
        "/activity",
        json=activity_create.model_dump(exclude_unset=True, mode="json"),
        headers={"Authorization": f"Bearer {user1_token}"},
        params={"add_default_equipment": True},
    )
    assert response.status_code == 200
    _activity = ActivityPublic.model_validate(response.json())
    activity = db.get(Activity, _activity.id)
    assert activity is not None
    assert all(e in activity.equipment for e in e_set.items)


def test_delete_activity_without_track_and_images(
    client: TestClient,
    db: Session,
    temp_user_token: str,
    temp_user_id: UUID,
) -> None:
    """Test deleting an activity without track or images."""
    # Create activity
    activity = Activity(
        timezone="Europe/Berlin",
        start=datetime(2024, 1, 1, 10).astimezone(),
        duration=timedelta(minutes=30),
        distance=1.0,
        type_id=1,
        sub_type_id=1,
        name="Test Activity",
        user_id=temp_user_id,
    )
    db.add(activity)
    db.commit()
    db.refresh(activity)

    activity_id = activity.id
    # Delete activity
    response = client.delete(
        f"/activity/{activity_id}",
        headers={"Authorization": f"Bearer {temp_user_token}"},
    )

    assert response.status_code == 204

    db.expire_all()
    # Verify activity is deleted
    deleted_activity = db.get(Activity, activity_id)
    assert deleted_activity is None


def test_delete_activity_with_track_no_images(
    mocker: MockerFixture,
    client: TestClient,
    db: Session,
    temp_user_token: str,
) -> None:
    """Test deleting an activity with track but no images."""
    mocker.patch("verve_backend.api.routes.activity.process_activity_highlights.delay")

    # Upload activity with track
    with resources.files("tests.resources").joinpath("MyWhoosh_1.fit").open("rb") as f:
        fit_content = f.read()

    response = client.post(
        "/activity/auto/",
        headers={"Authorization": f"Bearer {temp_user_token}"},
        files={"file": ("MyWhoosh_1.fit", fit_content, "application/octet-stream")},
    )
    assert response.status_code == 200
    activity_id = response.json()["id"]

    # Verify track data exists
    track_points = db.exec(
        select(TrackPoint).where(TrackPoint.activity_id == activity_id)
    ).all()
    assert len(track_points) > 0

    raw_track_data = db.exec(
        select(RawTrackData).where(RawTrackData.activity_id == activity_id)
    ).first()
    assert raw_track_data is not None

    # Delete activity
    response = client.delete(
        f"/activity/{activity_id}",
        headers={"Authorization": f"Bearer {temp_user_token}"},
    )

    assert response.status_code == 204

    db.expire_all()
    # Verify activity is deleted
    deleted_activity = db.get(Activity, activity_id)
    assert deleted_activity is None

    # Verify track points are deleted
    remaining_track_points = db.exec(
        select(TrackPoint).where(TrackPoint.activity_id == activity_id)
    ).all()
    assert len(remaining_track_points) == 0

    # Verify raw track data is deleted
    remaining_raw_track_data = db.exec(
        select(RawTrackData).where(RawTrackData.activity_id == activity_id)
    ).first()
    assert remaining_raw_track_data is None


def test_delete_activity_with_track_and_images(
    mocker: MockerFixture,
    client: TestClient,
    db: Session,
    temp_user_token: str,
) -> None:
    """Test deleting an activity with both track and images."""
    mocker.patch("verve_backend.api.routes.activity.process_activity_highlights.delay")

    # Upload activity with track
    with resources.files("tests.resources").joinpath("MyWhoosh_1.fit").open("rb") as f:
        fit_content = f.read()

    response = client.post(
        "/activity/auto/",
        headers={"Authorization": f"Bearer {temp_user_token}"},
        files={"file": ("MyWhoosh_1.fit", fit_content, "application/octet-stream")},
    )
    assert response.status_code == 200
    activity_id = response.json()["id"]

    # Add image to activity
    png_data = bytes.fromhex(
        "89504E470D0A1A0A0000000D494844520000000100000001080200000090"
        "77530E0000000C49444154089963000000020001E221BC330000000049454E44AE426082"
    )
    response = client.put(
        f"/media/image/activity/{activity_id}",
        headers={"Authorization": f"Bearer {temp_user_token}"},
        files={"file": ("test.png", io.BytesIO(png_data), "image/png")},
    )

    assert response.status_code == 200
    image_id = response.json()["id"]

    # Delete activity
    response = client.delete(
        f"/activity/{activity_id}",
        headers={"Authorization": f"Bearer {temp_user_token}"},
    )

    assert response.status_code == 204

    db.expire_all()
    # Verify activity is deleted
    deleted_activity = db.get(Activity, activity_id)
    assert deleted_activity is None

    # Verify image is deleted
    deleted_image = db.get(Image, image_id)
    assert deleted_image is None


def test_auto_activity_json_with_geo_e2e_with_eager_celery(
    client: TestClient,
    user2_token: str,
    db: Session,
    celery_eager,
) -> None:
    with (
        resources.files("tests.resources")
        .joinpath("processed_Walk.json")
        .open("rb") as f
    ):
        json_content = f.read()

    _data = json.loads(json_content)
    _data["properties"] = None
    json_content = json.dumps(_data).encode("utf-8")

    response = client.post(
        "/activity/auto/",
        headers={"Authorization": f"Bearer {user2_token}"},
        files={"file": ("Walk.json", json_content, "application/octet-stream")},
        params={"type_id": 2, "sub_type_id": 7},
    )
    assert response.status_code == 200
    activity_id = response.json()["id"]

    highlights = db.exec(
        select(ActivityHighlight).where(ActivityHighlight.activity_id == activity_id)
    ).all()

    assert len(highlights) > 0
    distance_highlight = next((h for h in highlights if h.metric == "distance"), None)
    assert distance_highlight is not None
    assert distance_highlight.value > 0


def test_auto_activity_json_without_geo_e2e_with_eager_celery(
    client: TestClient,
    user2_token: str,
    db: Session,
    celery_eager,
) -> None:
    with (
        resources.files("tests.resources")
        .joinpath("processed_Weight_Training.json")
        .open("rb") as f
    ):
        json_content = f.read()

    _data = json.loads(json_content)
    _data["properties"] = None
    json_content = json.dumps(_data).encode("utf-8")

    response = client.post(
        "/activity/auto/",
        headers={"Authorization": f"Bearer {user2_token}"},
        files={"file": ("Walk.json", json_content, "application/octet-stream")},
        params={"type_id": 5, "sub_type_id": 19},
    )
    assert response.status_code == 200
    activity_id = response.json()["id"]

    highlights = db.exec(
        select(ActivityHighlight).where(ActivityHighlight.activity_id == activity_id)
    ).all()

    assert len(highlights) > 0
    # Example of a more specific check
    distance_highlight = next((h for h in highlights if h.metric == "distance"), None)
    assert distance_highlight is None

    duration_highlight = next((h for h in highlights if h.metric == "duration"), None)
    assert duration_highlight is not None
    assert duration_highlight.value > 0


def test_auto_activity_verve_file_with_geo_e2e_with_eager_celery(
    mocker: MockerFixture,
    client: TestClient,
    user2_token: str,
    db: Session,
    celery_eager,
) -> None:
    from verve_backend.api.routes import activity

    spy = mocker.spy(activity, "_import_verve_file")
    with (
        resources.files("tests.resources")
        .joinpath("processed_Walk.json")
        .open("rb") as f
    ):
        json_content = f.read()

    response = client.post(
        "/activity/auto/",
        headers={"Authorization": f"Bearer {user2_token}"},
        files={"file": ("Walk.json", json_content, "application/octet-stream")},
        params={"type_id": 2, "sub_type_id": 7},
    )
    assert response.status_code == 200
    activity_id = response.json()["id"]

    assert spy.call_count == 1
    highlights = db.exec(
        select(ActivityHighlight).where(ActivityHighlight.activity_id == activity_id)
    ).all()

    assert len(highlights) > 0
    # Example of a more specific check
    distance_highlight = next((h for h in highlights if h.metric == "distance"), None)
    assert distance_highlight is not None
    assert distance_highlight.value > 0


def test_import_activity_verve_file_with_geo_e2e_with_eager_celery(
    mocker: MockerFixture,
    client: TestClient,
    user2_token: str,
    db: Session,
    celery_eager,
) -> None:
    from verve_backend.api.routes import activity

    spy = mocker.spy(activity, "_import_verve_file")
    with (
        resources.files("tests.resources")
        .joinpath("processed_Walk.json")
        .open("rb") as f
    ):
        json_content = f.read()

    response = client.post(
        "/activity/import/",
        headers={"Authorization": f"Bearer {user2_token}"},
        files={"file": ("Walk.json", json_content, "application/octet-stream")},
    )
    assert response.status_code == 200
    activity_id = response.json()["id"]

    assert spy.call_count == 1

    highlights = db.exec(
        select(ActivityHighlight).where(ActivityHighlight.activity_id == activity_id)
    ).all()

    assert len(highlights) > 0
    # Example of a more specific check
    distance_highlight = next((h for h in highlights if h.metric == "distance"), None)
    assert distance_highlight is not None
    assert distance_highlight.value > 0


def test_import_activity_verve_file_without_geo_e2e_with_eager_celery(
    mocker: MockerFixture,
    client: TestClient,
    user2_token: str,
    db: Session,
    celery_eager,
) -> None:
    from verve_backend.api.routes import activity

    spy = mocker.spy(activity, "_import_verve_file")
    with (
        resources.files("tests.resources")
        .joinpath("processed_Weight_Training.json")
        .open("rb") as f
    ):
        json_content = f.read()

    response = client.post(
        "/activity/import/",
        headers={"Authorization": f"Bearer {user2_token}"},
        files={
            "file": ("Weight_Training.json", json_content, "application/octet-stream")
        },
    )
    assert response.status_code == 200
    activity_id = response.json()["id"]

    assert spy.call_count == 1

    highlights = db.exec(
        select(ActivityHighlight).where(ActivityHighlight.activity_id == activity_id)
    ).all()

    assert len(highlights) > 0
    # Example of a more specific check
    distance_highlight = next((h for h in highlights if h.metric == "distance"), None)
    assert distance_highlight is None

    duration_highlight = next((h for h in highlights if h.metric == "duration"), None)
    assert duration_highlight is not None
    assert duration_highlight.value > 0


def test_import_activity_swimming_verve_file_stores_core_metadata(
    mocker: MockerFixture,
    client: TestClient,
    user2_token: str,
    db: Session,
    celery_eager,
) -> None:
    from verve_backend.api.routes import activity

    spy = mocker.spy(activity, "_import_verve_file")
    with (
        resources.files("tests.resources")
        .joinpath("swimming_verve_file.json")
        .open("rb") as f
    ):
        json_content = f.read()
    data = json.loads(json_content)
    swim_data = data["properties"]["metadata"]["data"]
    swim_data["laps"][0]["startTime"] = "2026-05-31T14:11:33Z"
    swim_data["sets"][0]["endTime"] = "2026-05-31T16:13:30+02:00"

    response = client.post(
        "/activity/import/",
        headers={"Authorization": f"Bearer {user2_token}"},
        params={"timezone_name": "America/Los_Angeles"},
        files={"file": ("Swim.json", json.dumps(data), "application/octet-stream")},
    )
    assert response.status_code == 200

    assert spy.call_count == 1

    activity_id = response.json()["id"]
    imported_activity = db.get(Activity, activity_id)
    assert imported_activity is not None
    assert imported_activity.meta_data["target"] == "SwimmingMetaData"
    assert "version" not in imported_activity.meta_data
    assert "data" not in imported_activity.meta_data
    assert imported_activity.meta_data["pool_length_meters"] == 50
    assert imported_activity.meta_data["lap_count"] == 16
    assert imported_activity.meta_data["set_count"] == 10
    assert imported_activity.meta_data["styles"] == [
        "backstroke",
        "breaststroke",
        "freestyle",
    ]
    assert len(imported_activity.meta_data["laps"]) == 16
    assert len(imported_activity.meta_data["sets"]) == 10
    assert imported_activity.meta_data["laps"][0]["style"] == "breaststroke"
    assert imported_activity.meta_data["sets"][0]["avg_swofl"] == 83.65062963962555
    assert datetime.fromisoformat(
        imported_activity.meta_data["laps"][0]["start_time"].replace("Z", "+00:00")
    ) == datetime(2026, 5, 31, 14, 11, 33, tzinfo=UTC)
    assert datetime.fromisoformat(
        imported_activity.meta_data["sets"][0]["end_time"].replace("Z", "+00:00")
    ) == datetime(2026, 5, 31, 14, 13, 30, tzinfo=UTC)


def test_import_invalid_json_file(
    mocker: MockerFixture,
    client: TestClient,
    user2_token: str,
) -> None:
    mocker.patch("verve_backend.api.routes.activity.process_activity_highlights.delay")
    with (
        resources.files("tests.resources")
        .joinpath("processed_Walk.json")
        .open("rb") as f
    ):
        json_content = f.read()
    _data = json.loads(json_content)
    _data["properties"] = None
    json_content = json.dumps(_data).encode("utf-8")
    response = client.post(
        "/activity/import/",
        headers={"Authorization": f"Bearer {user2_token}"},
        files={"file": ("Walk.json", json_content, "application/octet-stream")},
    )
    assert response.status_code == 422


def test_import_invalid_other_file(
    mocker: MockerFixture,
    client: TestClient,
    user2_token: str,
) -> None:
    mocker.patch("verve_backend.api.routes.activity.process_activity_highlights.delay")
    with resources.files("tests.resources").joinpath("MyWhoosh_1.fit").open("rb") as f:
        fit_content = f.read()
    response = client.post(
        "/activity/import/",
        headers={"Authorization": f"Bearer {user2_token}"},
        files={"file": ("MyWhoosh_1.fit", fit_content, "application/octet-stream")},
    )
    assert response.status_code == 422


def test_add_and_rm_location_to_activity(
    client: TestClient,
    db: Session,
    temp_user_token: str,
    temp_user_id: UUID,
) -> None:
    """Test deleting an activity without track or images."""
    # Create activity
    activity = Activity(
        timezone="Europe/Berlin",
        start=datetime(2024, 1, 1, 10).astimezone(),
        duration=timedelta(minutes=30),
        distance=1.0,
        type_id=1,
        sub_type_id=1,
        name="Test Activity",
        user_id=temp_user_id,
    )
    db.add(activity)
    db.commit()
    db.refresh(activity)
    location = crud.create_location(
        session=db,
        user_id=temp_user_id,
        data=LocationCreate(
            name="Test Location",
            description="A location for testing",
            latitude=1,
            longitude=1,
            type_id=1,
            sub_type_id=1,
        ),
    ).unwrap()

    assert len(activity.locations) == 0

    activity_id = activity.id
    # Delete activity
    response = client.patch(
        f"/activity/{activity_id}/add_location",
        headers={"Authorization": f"Bearer {temp_user_token}"},
        params={"location_id": str(location.id)},
    )

    assert response.status_code == 200

    db.expire_all()  # Clear all cached objects
    _activity = db.get(Activity, activity_id)
    assert _activity is not None
    assert len(_activity.locations) == 1
    assert _activity.locations[0].id == location.id

    response = client.delete(
        f"/activity/{activity_id}/locations/{location.id}",
        headers={"Authorization": f"Bearer {temp_user_token}"},
    )
    assert response.status_code == 204

    db.expire_all()  # Clear all cached objects
    _activity = db.get(Activity, activity_id)
    assert _activity is not None
    assert len(_activity.locations) == 0


def test_add_and_remove_tags(
    db: Session, client: TestClient, temp_user_token: str, temp_user_id: UUID
) -> None:
    tag_1 = ActivityTag(name="Tag 1", user_id=temp_user_id)
    db.add_all([tag_1])
    db.commit()
    db.refresh(tag_1)
    activity_1 = Activity(
        timezone="Europe/Berlin",
        start=datetime(2024, 1, 1, 10).astimezone(),
        duration=timedelta(minutes=30),
        distance=1.0,
        moving_duration=timedelta(minutes=25),
        type_id=1,
        sub_type_id=None,
        name="Some Name",
        user_id=temp_user_id,
    )
    db.add_all([activity_1])
    db.commit()
    db.refresh(activity_1)

    activity_id = activity_1.id
    tag_id = tag_1.id

    assert len(activity_1.tags) == 0
    response = client.patch(
        f"/activity/{activity_id}/add_tag",
        headers={"Authorization": f"Bearer {temp_user_token}"},
        params={"tag_id": str(tag_id)},
    )

    assert response.status_code == 204

    db.expire_all()  # Clear all cached objects
    _activity = db.get(Activity, activity_id)
    assert _activity is not None
    assert len(_activity.tags) == 1
    assert _activity.tags[0].id == tag_id

    response = client.delete(
        f"/activity/{activity_id}/tag/{tag_id}",
        headers={"Authorization": f"Bearer {temp_user_token}"},
    )
    assert response.status_code == 204

    db.expire_all()  # Clear all cached objects
    _activity = db.get(Activity, activity_id)
    assert _activity is not None
    assert len(_activity.tags) == 0


@pytest.mark.parametrize("timezone_name", ["Europe/Berlin", "America/Los_Angeles"])
def test_correct_activity_display_timezone_preserves_instants(
    client: TestClient,
    temp_user_token: str,
    timezone_name: str,
    celery_eager: None,
) -> None:
    headers = {"Authorization": f"Bearer {temp_user_token}"}
    gpx = (
        '<gpx version="1.1" creator="test"><trk><trkseg>'
        '<trkpt lat="52.52" lon="13.405"><time>2026-07-01T10:00:00Z</time></trkpt>'
        '<trkpt lat="52.521" lon="13.406"><time>2026-07-01T10:10:00Z</time></trkpt>'
        "</trkseg></trk></gpx>"
    )
    response = client.post(
        "/activity/auto/",
        headers=headers,
        params={"type_id": 1, "timezone_name": "Europe/Berlin"},
        files={"file": ("Berlin.gpx", gpx, "application/gpx+xml")},
    )
    assert response.status_code == 200
    activity = response.json()
    points_before = client.get(f"/track/{activity['id']}", headers=headers).json()
    response = client.patch(
        f"/activity/{activity['id']}",
        headers=headers,
        json={"timezone": timezone_name},
    )
    assert response.status_code == 200
    assert response.json()["timezone"] == timezone_name
    assert response.json()["start"] == activity["start"]
    points_after = client.get(f"/track/{activity['id']}", headers=headers).json()
    assert [point["time"] for point in points_after["data"]] == [
        point["time"] for point in points_before["data"]
    ]
    detail = client.get(f"/activity/{activity['id']}", headers=headers).json()
    assert detail["timezone"] == timezone_name
    activities = client.get("/activity/", headers=headers).json()["data"]
    listed = next(item for item in activities if item["id"] == activity["id"])
    assert listed["timezone"] == timezone_name


@pytest.mark.parametrize("timezone", [None, "Not/AZone"])
def test_activity_timezone_cannot_be_cleared_or_invalid(
    client: TestClient,
    user1_token: str,
    timezone: str | None,
) -> None:
    headers = {"Authorization": f"Bearer {user1_token}"}
    activities = client.get("/activity/", headers=headers).json()["data"]
    response = client.patch(
        f"/activity/{activities[0]['id']}",
        headers=headers,
        json={"timezone": timezone},
    )
    assert response.status_code in (400, 422)
