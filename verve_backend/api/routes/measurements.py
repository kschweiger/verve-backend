import importlib.resources
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, TypeAdapter
from sqlalchemy import text
from sqlmodel import Session, col, select
from starlette.status import (
    HTTP_201_CREATED,
    HTTP_204_NO_CONTENT,
    HTTP_404_NOT_FOUND,
)

from verve_backend.api.common.responses import HTTPErrorResponse
from verve_backend.api.definitions import Tag
from verve_backend.api.deps import UserSession
from verve_backend.core.date_utils import UtcTimestamp, get_local_period_utc_bounds
from verve_backend.models import (
    DictResponse,
    Exercise,
    ExerciseWeightMeasurement,
    ExerciseWeightMeasurementCreate,
    ExerciseWeightMeasurementPublic,
    ExerciseWeightMeasurementUpdate,
    HighlightTimeScope,
    ListResponse,
    PersonalMetricKind,
    PersonalMetricMeasurement,
    PersonalMetricMeasurementCreate,
    PersonalMetricMeasurementPublic,
    PersonalMetricMeasurementUpdate,
    UserSettings,
    ValueDirection,
)

router = APIRouter(prefix="/measurements", tags=[Tag.MEASUREMENTS])

_MEASUREMENT_NOT_FOUND = {
    "model": HTTPErrorResponse,
    "description": "Measurement not found",
}
_EXERCISE_NOT_FOUND = {
    "model": HTTPErrorResponse,
    "description": "Exercise not found or unavailable",
}


def _require_active_exercise(session: Session, exercise_id: UUID) -> None:
    exercise = session.get(Exercise, exercise_id)
    if exercise is None or not exercise.is_active:
        raise HTTPException(
            status_code=HTTP_404_NOT_FOUND, detail="Exercise not found or unavailable"
        )


MeasurementKind = PersonalMetricKind | Literal["exercise_weight"]


class MeasurementPointBase(BaseModel):
    measured_at: UtcTimestamp
    value: float


class ManualMeasurementPoint(MeasurementPointBase):
    source: Literal["manual"]
    measurement_id: UUID
    activity_id: None = None


class ActivityMeasurementPoint(MeasurementPointBase):
    source: Literal["activity"]
    measurement_id: None = None
    activity_id: UUID


MeasurementPoint = Annotated[
    ManualMeasurementPoint | ActivityMeasurementPoint, Field(discriminator="source")
]
_point_adapter = TypeAdapter(MeasurementPoint)


class MeasurementRecordBase(BaseModel):
    metric: MeasurementKind
    rank: int
    scope: HighlightTimeScope
    year: int | None = None
    exercise_id: UUID | None = None


class ManualMeasurementRecord(ManualMeasurementPoint, MeasurementRecordBase):
    pass


class ActivityMeasurementRecord(ActivityMeasurementPoint, MeasurementRecordBase):
    pass


MeasurementRecord = Annotated[
    ManualMeasurementRecord | ActivityMeasurementRecord, Field(discriminator="source")
]
_record_adapter = TypeAdapter(MeasurementRecord)


class MeasurementOverviewBase(BaseModel):
    direction: ValueDirection
    latest: MeasurementPoint


class PersonalMeasurementOverviewItem(MeasurementOverviewBase):
    kind: PersonalMetricKind
    exercise_id: None = None


class ExerciseMeasurementOverviewItem(MeasurementOverviewBase):
    kind: Literal["exercise_weight"]
    exercise_id: UUID


MeasurementOverviewItem = (
    PersonalMeasurementOverviewItem | ExerciseMeasurementOverviewItem
)


class MeasurementHistory(BaseModel):
    direction: ValueDirection
    data: list[MeasurementPoint]


def _exercise_points(
    session: Session, user_id: str, exercise_id: UUID | None, *, latest_only: bool
) -> list[tuple[UUID, MeasurementPoint]]:
    query = (
        importlib.resources.files("verve_backend.queries")
        .joinpath("exercise_weight_measurements.sql")
        .read_text(encoding="utf-8")
    )
    rows = (
        session.connection()
        .execute(
            text(query),
            {
                "user_id": UUID(user_id),
                "exercise_id": exercise_id,
                "latest_only": latest_only,
            },
        )
        .mappings()
    )
    return [(row["exercise_id"], _point_adapter.validate_python(row)) for row in rows]


def _personal_point(measurement: PersonalMetricMeasurement) -> ManualMeasurementPoint:
    return ManualMeasurementPoint(
        measured_at=measurement.measured_at,
        value=measurement.value,
        source="manual",
        measurement_id=measurement.id,
    )


def measurement_records(
    user_session: UserSession,
    year: Annotated[int | None, Query(ge=2000, le=9998)] = None,
) -> DictResponse[MeasurementKind, list[MeasurementRecord]]:
    user_id, session = user_session
    settings = session.get(UserSettings, UUID(user_id))
    assert settings is not None
    start_at = end_at = None
    scope = HighlightTimeScope.LIFETIME
    if year is not None:
        start_at, end_at = get_local_period_utc_bounds(
            year, None, ZoneInfo(settings.timezone)
        )
        scope = HighlightTimeScope.YEARLY

    results: dict[MeasurementKind, list[MeasurementRecord]] = {}
    for kind in PersonalMetricKind:
        stmt = select(PersonalMetricMeasurement).where(
            PersonalMetricMeasurement.kind == kind
        )
        if start_at is not None and end_at is not None:
            stmt = stmt.where(
                col(PersonalMetricMeasurement.measured_at) >= start_at,
                col(PersonalMetricMeasurement.measured_at) < end_at,
            )
        value = col(PersonalMetricMeasurement.value)
        direction = getattr(settings.personal_metric_directions, kind.value)
        stmt = stmt.order_by(
            value.asc() if direction == ValueDirection.LOWER else value.desc(),
            col(PersonalMetricMeasurement.measured_at).desc(),
            col(PersonalMetricMeasurement.id).desc(),
        ).limit(3)
        measurements = session.exec(stmt).all()
        if measurements:
            results[kind] = [
                ManualMeasurementRecord(
                    **_personal_point(measurement).model_dump(),
                    metric=kind,
                    rank=rank,
                    scope=scope,
                    year=year,
                )
                for rank, measurement in enumerate(measurements, 1)
            ]

    query = (
        importlib.resources.files("verve_backend.queries")
        .joinpath("exercise_weight_records.sql")
        .read_text(encoding="utf-8")
    )
    rows = (
        session.connection()
        .execute(
            text(query),
            {"user_id": UUID(user_id), "start_at": start_at, "end_at": end_at},
        )
        .mappings()
    )
    exercise_records = [
        _record_adapter.validate_python(
            {**row, "metric": "exercise_weight", "scope": scope, "year": year}
        )
        for row in rows
    ]
    if exercise_records:
        results["exercise_weight"] = exercise_records
    return DictResponse(data=results)


@router.get("/overview")
def measurement_overview(
    user_session: UserSession,
) -> ListResponse[MeasurementOverviewItem]:
    user_id, session = user_session
    settings = session.get(UserSettings, UUID(user_id))
    assert settings is not None
    items: list[MeasurementOverviewItem] = []
    for kind in PersonalMetricKind:
        measurement = session.exec(
            select(PersonalMetricMeasurement)
            .where(PersonalMetricMeasurement.kind == kind)
            .order_by(
                col(PersonalMetricMeasurement.measured_at).desc(),
                col(PersonalMetricMeasurement.id).desc(),
            )
            .limit(1)
        ).first()
        if measurement is not None:
            items.append(
                PersonalMeasurementOverviewItem(
                    kind=kind,
                    direction=getattr(settings.personal_metric_directions, kind.value),
                    latest=_personal_point(measurement),
                )
            )
    exercise_points = _exercise_points(session, user_id, None, latest_only=True)
    exercise_ids = [exercise_id for exercise_id, _ in exercise_points]
    exercises = session.exec(
        select(Exercise).where(col(Exercise.id).in_(exercise_ids))
    ).all()
    directions = {exercise.id: exercise.weight_direction for exercise in exercises}
    items.extend(
        ExerciseMeasurementOverviewItem(
            kind="exercise_weight",
            exercise_id=exercise_id,
            direction=directions[exercise_id],
            latest=point,
        )
        for exercise_id, point in exercise_points
    )
    return ListResponse(data=items)


@router.get(
    "/exercise_weights/{exercise_id}/history", responses={404: _EXERCISE_NOT_FOUND}
)
def exercise_weight_history(
    user_session: UserSession, exercise_id: UUID
) -> MeasurementHistory:
    user_id, session = user_session
    exercise = session.get(Exercise, exercise_id)
    if exercise is None:
        raise HTTPException(status_code=HTTP_404_NOT_FOUND, detail="Exercise not found")
    return MeasurementHistory(
        direction=exercise.weight_direction,
        data=[
            point
            for _, point in _exercise_points(
                session, user_id, exercise_id, latest_only=False
            )
        ],
    )


@router.get("/personal_metrics/{kind}/history")
def personal_metric_history(
    user_session: UserSession, kind: PersonalMetricKind
) -> MeasurementHistory:
    user_id, session = user_session
    settings = session.get(UserSettings, UUID(user_id))
    assert settings is not None
    measurements = session.exec(
        select(PersonalMetricMeasurement)
        .where(PersonalMetricMeasurement.kind == kind)
        .order_by(
            col(PersonalMetricMeasurement.measured_at),
            col(PersonalMetricMeasurement.id),
        )
    ).all()
    return MeasurementHistory(
        direction=getattr(settings.personal_metric_directions, kind.value),
        data=[_personal_point(measurement) for measurement in measurements],
    )


@router.patch("/personal_metrics/{kind}/direction", status_code=HTTP_204_NO_CONTENT)
def update_personal_metric_direction(
    user_session: UserSession, kind: PersonalMetricKind, direction: ValueDirection
) -> None:
    user_id, session = user_session
    settings = session.get(UserSettings, UUID(user_id), with_for_update=True)
    assert settings is not None
    settings.personal_metric_directions = (
        settings.personal_metric_directions.model_copy(update={kind.value: direction})
    )
    session.add(settings)
    session.commit()


@router.post("/personal_metrics", status_code=HTTP_201_CREATED)
def create_personal_metric_measurement(
    user_session: UserSession, data: PersonalMetricMeasurementCreate
) -> PersonalMetricMeasurementPublic:
    user_id, session = user_session
    measurement = PersonalMetricMeasurement.model_validate(
        data, update={"user_id": UUID(user_id)}
    )
    session.add(measurement)
    result = PersonalMetricMeasurementPublic.model_validate(measurement)
    session.commit()
    return result


@router.patch(
    "/personal_metrics/{measurement_id}",
    responses={404: _MEASUREMENT_NOT_FOUND},
)
def update_personal_metric_measurement(
    user_session: UserSession,
    measurement_id: UUID,
    data: PersonalMetricMeasurementUpdate,
) -> PersonalMetricMeasurementPublic:
    _, session = user_session
    measurement = session.get(
        PersonalMetricMeasurement, measurement_id, with_for_update=True
    )
    if measurement is None:
        raise HTTPException(
            status_code=HTTP_404_NOT_FOUND, detail="Measurement not found"
        )

    measurement.sqlmodel_update(data.model_dump(exclude_unset=True))
    result = PersonalMetricMeasurementPublic.model_validate(measurement)
    session.commit()
    return result


@router.delete(
    "/personal_metrics/{measurement_id}",
    status_code=HTTP_204_NO_CONTENT,
    responses={404: _MEASUREMENT_NOT_FOUND},
)
def delete_personal_metric_measurement(
    user_session: UserSession, measurement_id: UUID
) -> None:
    _, session = user_session
    measurement = session.get(
        PersonalMetricMeasurement, measurement_id, with_for_update=True
    )
    if measurement is None:
        raise HTTPException(
            status_code=HTTP_404_NOT_FOUND, detail="Measurement not found"
        )
    session.delete(measurement)
    session.commit()


@router.post(
    "/exercise_weights",
    status_code=HTTP_201_CREATED,
    responses={404: _EXERCISE_NOT_FOUND},
)
def create_exercise_weight_measurement(
    user_session: UserSession, data: ExerciseWeightMeasurementCreate
) -> ExerciseWeightMeasurementPublic:
    user_id, session = user_session
    _require_active_exercise(session, data.exercise_id)
    measurement = ExerciseWeightMeasurement.model_validate(
        data, update={"user_id": UUID(user_id)}
    )
    session.add(measurement)
    result = ExerciseWeightMeasurementPublic.model_validate(measurement)
    session.commit()
    return result


@router.patch(
    "/exercise_weights/{measurement_id}",
    responses={
        404: {
            "model": HTTPErrorResponse,
            "description": "Measurement or exercise not found",
        },
    },
)
def update_exercise_weight_measurement(
    user_session: UserSession,
    measurement_id: UUID,
    data: ExerciseWeightMeasurementUpdate,
) -> ExerciseWeightMeasurementPublic:
    _, session = user_session
    measurement = session.get(
        ExerciseWeightMeasurement, measurement_id, with_for_update=True
    )
    if measurement is None:
        raise HTTPException(
            status_code=HTTP_404_NOT_FOUND, detail="Measurement not found"
        )

    fields = data.model_dump(exclude_unset=True)
    if "exercise_id" in fields and fields["exercise_id"] != measurement.exercise_id:
        _require_active_exercise(session, fields["exercise_id"])
    measurement.sqlmodel_update(fields)
    result = ExerciseWeightMeasurementPublic.model_validate(measurement)
    session.commit()
    return result


@router.delete(
    "/exercise_weights/{measurement_id}",
    status_code=HTTP_204_NO_CONTENT,
    responses={404: _MEASUREMENT_NOT_FOUND},
)
def delete_exercise_weight_measurement(
    user_session: UserSession, measurement_id: UUID
) -> None:
    _, session = user_session
    measurement = session.get(
        ExerciseWeightMeasurement, measurement_id, with_for_update=True
    )
    if measurement is None:
        raise HTTPException(
            status_code=HTTP_404_NOT_FOUND, detail="Measurement not found"
        )
    session.delete(measurement)
    session.commit()
