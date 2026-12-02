from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from psycopg.errors import InsufficientPrivilege
from pydantic import ValidationError
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlmodel import Session, col, select

from verve_backend.models import (
    Exercise,
    ExerciseWeightMeasurement,
    ExerciseWeightMeasurementCreate,
    ExerciseWeightMeasurementPublic,
    ExerciseWeightMeasurementUpdate,
    PersonalMetricKind,
    PersonalMetricMeasurement,
    PersonalMetricMeasurementCreate,
    PersonalMetricMeasurementPublic,
    PersonalMetricMeasurementUpdate,
    User,
)


def test_measurement_timestamp_is_normalized_to_utc() -> None:
    measurement = PersonalMetricMeasurementCreate.model_validate(
        {"measured_at": "2026-01-01T12:00:00+02:00", "kind": "body_weight", "value": 70}
    )
    assert measurement.measured_at == datetime(2026, 1, 1, 10, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "timestamp",
    ["2026-01-01T12:00:00", "2026-01-01", "123", "9999-12-31T23:59:59-01:00", 123],
)
def test_measurement_rejects_timestamp_without_explicit_offset(timestamp) -> None:
    with pytest.raises(ValidationError):
        PersonalMetricMeasurementCreate.model_validate(
            {"measured_at": timestamp, "kind": "body_weight", "value": 70}
        )


@pytest.mark.parametrize("value", [0, -1, float("inf"), float("nan")])
def test_personal_metric_rejects_invalid_values(value) -> None:
    with pytest.raises(ValidationError):
        PersonalMetricMeasurementCreate.model_validate(
            {
                "measured_at": "2026-01-01T12:00:00Z",
                "kind": "cycling_ftp",
                "value": value,
            }
        )


def test_weight_accepts_zero() -> None:
    measurement = ExerciseWeightMeasurementCreate.model_validate(
        {"measured_at": "2026-01-01T12:00:00Z", "exercise_id": uuid4(), "weight": 0}
    )
    assert measurement.weight == 0


@pytest.mark.parametrize(
    ("model", "field"),
    [
        (PersonalMetricMeasurementUpdate, "measured_at"),
        (PersonalMetricMeasurementUpdate, "kind"),
        (PersonalMetricMeasurementUpdate, "value"),
        (ExerciseWeightMeasurementUpdate, "measured_at"),
        (ExerciseWeightMeasurementUpdate, "exercise_id"),
        (ExerciseWeightMeasurementUpdate, "weight"),
    ],
)
def test_update_omits_missing_fields_and_rejects_null(model, field: str) -> None:
    assert model().model_dump(exclude_unset=True) == {}
    with pytest.raises(ValidationError):
        model.model_validate({field: None})


def test_database_constraints_and_exercise_reference(db: Session) -> None:
    user = db.exec(select(User)).first()
    assert user is not None
    exercise = Exercise(code=f"test-{uuid4()}")
    db.add(exercise)
    db.flush()
    measurement = ExerciseWeightMeasurement(
        user_id=user.id,
        exercise_id=exercise.id,
        measured_at=datetime.now(timezone.utc),
        weight=0,
    )
    db.add(measurement)
    db.flush()
    with pytest.raises(IntegrityError), db.begin_nested():  # noqa: PT012
        db.delete(exercise)
        db.flush()
    with pytest.raises(IntegrityError), db.begin_nested():  # noqa: PT012
        db.add(
            ExerciseWeightMeasurement(
                user_id=user.id,
                exercise_id=uuid4(),
                measured_at=datetime.now(timezone.utc),
                weight=1,
            )
        )
        db.flush()
    with pytest.raises(IntegrityError), db.begin_nested():  # noqa: PT012
        db.add(
            ExerciseWeightMeasurement(
                user_id=user.id,
                exercise_id=exercise.id,
                measured_at=datetime.now(timezone.utc),
                weight=float("nan"),
            )
        )
        db.flush()
    db.rollback()


@pytest.mark.parametrize(
    "model", [PersonalMetricMeasurement, ExerciseWeightMeasurement]
)
def test_measurements_are_isolated_by_owner(
    db: Session,
    model: type[PersonalMetricMeasurement] | type[ExerciseWeightMeasurement],
) -> None:
    from verve_backend.api.deps import _create_rls_session

    owner, other = db.exec(select(User.id).limit(2)).all()
    exercise_id = db.exec(select(Exercise.id).limit(1)).one()
    measured_at = datetime.now(timezone.utc)

    def measurement(
        user_id: UUID,
    ) -> PersonalMetricMeasurement | ExerciseWeightMeasurement:
        if model is PersonalMetricMeasurement:
            return PersonalMetricMeasurement(
                user_id=user_id,
                measured_at=measured_at,
                kind=PersonalMetricKind.BODY_WEIGHT,
                value=70,
            )
        return ExerciseWeightMeasurement(
            user_id=user_id, measured_at=measured_at, exercise_id=exercise_id, weight=50
        )

    duplicate = measurement(owner)
    owned = measurement(owner)
    entry_id, duplicate_id = owned.id, duplicate.id
    with _create_rls_session(owner) as restricted:
        restricted.add_all([owned, duplicate])
        restricted.commit()

    target = col(model.id) == entry_id
    try:
        with _create_rls_session(other) as restricted:
            assert restricted.get(model, entry_id) is None
            assert (
                restricted.connection()
                .execute(
                    update(model)
                    .where(target)
                    .values(measured_at=measured_at)
                    .returning(col(model.id))
                )
                .scalar_one_or_none()
                is None
            )
            assert (
                restricted.connection()
                .execute(delete(model).where(target).returning(col(model.id)))
                .scalar_one_or_none()
                is None
            )
            restricted.add(measurement(owner))
            with pytest.raises(ProgrammingError) as error:
                restricted.flush()
            assert isinstance(error.value.orig, InsufficientPrivilege)

        with _create_rls_session(owner) as restricted:
            entry = restricted.get(model, entry_id)
            assert entry is not None
            assert entry.measured_at == measured_at
            assert restricted.get(model, duplicate_id) is not None
            entry.user_id = other
            with pytest.raises(ProgrammingError) as error:
                restricted.flush()
            assert isinstance(error.value.orig, InsufficientPrivilege)
    finally:
        with _create_rls_session(owner) as restricted:
            restricted.connection().execute(
                delete(model).where(col(model.id).in_([entry_id, duplicate_id]))
            )
            restricted.commit()


def test_account_deletion_cascades_to_both_measurement_tables(db: Session) -> None:
    exercise_id = db.exec(select(Exercise.id).limit(1)).one()
    name = f"measurement-{uuid4()}"
    account = User(name=name, email=f"{name}@example.com", hashed_password="unused")
    db.add(account)
    db.flush()
    now = datetime.now(timezone.utc)
    personal = PersonalMetricMeasurement(
        user_id=account.id,
        measured_at=now,
        kind=PersonalMetricKind.CYCLING_FTP,
        value=240,
    )
    weight = ExerciseWeightMeasurement(
        user_id=account.id, measured_at=now, exercise_id=exercise_id, weight=50
    )
    db.add_all([personal, weight])
    db.flush()
    db.delete(account)
    db.flush()
    assert (
        db.exec(
            select(PersonalMetricMeasurement.id).where(
                col(PersonalMetricMeasurement.id) == personal.id
            )
        ).first()
        is None
    )
    assert (
        db.exec(
            select(ExerciseWeightMeasurement.id).where(
                col(ExerciseWeightMeasurement.id) == weight.id
            )
        ).first()
        is None
    )
    db.rollback()


@pytest.mark.parametrize(
    ("create", "public", "fields"),
    [
        (
            PersonalMetricMeasurementCreate,
            PersonalMetricMeasurementPublic,
            {"measured_at", "kind", "value"},
        ),
        (
            ExerciseWeightMeasurementCreate,
            ExerciseWeightMeasurementPublic,
            {"measured_at", "exercise_id", "weight"},
        ),
    ],
)
def test_create_and_public_schemas_have_flat_fields(
    create, public, fields: set[str]
) -> None:
    assert set(create.model_json_schema()["properties"]) == fields
    assert set(public.model_json_schema()["properties"]) == fields | {"id"}
