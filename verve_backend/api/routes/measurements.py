from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlmodel import Session
from starlette.status import (
    HTTP_201_CREATED,
    HTTP_204_NO_CONTENT,
    HTTP_400_BAD_REQUEST,
    HTTP_404_NOT_FOUND,
)

from verve_backend.api.common.responses import HTTPErrorResponse
from verve_backend.api.definitions import Tag
from verve_backend.api.deps import UserSession
from verve_backend.models import (
    Exercise,
    ExerciseWeightMeasurement,
    ExerciseWeightMeasurementCreate,
    ExerciseWeightMeasurementPublic,
    ExerciseWeightMeasurementUpdate,
    PersonalMetricMeasurement,
    PersonalMetricMeasurementCreate,
    PersonalMetricMeasurementPublic,
    PersonalMetricMeasurementUpdate,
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
_NULL_REQUIRED_FIELD = {
    "model": HTTPErrorResponse,
    "description": "Required measurement field cannot be set to null",
}


def _update_fields(
    data: PersonalMetricMeasurementUpdate | ExerciseWeightMeasurementUpdate,
) -> dict[str, Any]:
    fields = data.model_dump(exclude_unset=True)
    for field, value in fields.items():
        if value is None and field != "repetitions":
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail=f"{field} cannot be set to null",
            )
    return fields


def _require_active_exercise(session: Session, exercise_id: UUID) -> None:
    exercise = session.get(Exercise, exercise_id)
    if exercise is None or not exercise.is_active:
        raise HTTPException(
            status_code=HTTP_404_NOT_FOUND, detail="Exercise not found or unavailable"
        )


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
    responses={400: _NULL_REQUIRED_FIELD, 404: _MEASUREMENT_NOT_FOUND},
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

    measurement.sqlmodel_update(_update_fields(data))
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
        400: _NULL_REQUIRED_FIELD,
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

    fields = _update_fields(data)
    if data.exercise_id is not None and data.exercise_id != measurement.exercise_id:
        _require_active_exercise(session, data.exercise_id)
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
