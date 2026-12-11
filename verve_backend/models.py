import re
import uuid
from datetime import date, datetime, timedelta, timezone
from enum import StrEnum, auto
from typing import Annotated, Any, Generic, Optional, TypeVar

import sqlalchemy.types as types
from geoalchemy2 import Geography, Geometry
from pydantic import (
    MISSING,
    AfterValidator,
    BaseModel,
    EmailStr,
    StringConstraints,
)
from pydantic import (
    Field as PydanticField,
)
from pydantic_extra_types.timezone_name import TimeZoneName
from sqlalchemy import JSON, CheckConstraint, Column
from sqlmodel import (
    Field,
    ForeignKeyConstraint,
    Index,
    Relationship,
    SQLModel,
    UniqueConstraint,
    text,
)

from verve_backend.core.date_utils import UtcTimestamp
from verve_backend.enums import GoalAggregation, GoalType, TemporalType

T = TypeVar("T", bound=int | float)


def postitive(v: T) -> T:
    assert v > 0, "Value must be > 0"
    return v


PositiveNumber = Annotated[T, AfterValidator(postitive)]
UserPassword = Annotated[str, Field(min_length=8, max_length=40)]


U = TypeVar("U")
V = TypeVar("V")
W = TypeVar("W", bound=int | uuid.UUID)


class PydanticJSON(types.TypeDecorator):
    """Custom type for storing Pydantic models as JSON in the database."""

    impl = types.JSON

    def __init__(self, pydantic_model) -> None:
        super().__init__()
        self.pydantic_model = pydantic_model

    def process_bind_param(self, value, dialect):  # noqa: ANN201
        if value is None:
            return None
        if isinstance(value, self.pydantic_model):
            return value.model_dump(mode="json")
        return value

    def process_result_value(self, value, dialect):  # noqa: ANN201
        if value is None:
            return None
        return self.pydantic_model.model_validate(value)


CatalogString = Annotated[str, StringConstraints(min_length=1, pattern=r"[^ ]")]


class ValueDirection(StrEnum):
    LOWER = "lower"
    HIGHER = "higher"


class ExerciseMuscleRole(StrEnum):
    PRIMARY = "primary"
    SECONDARY = "secondary"


class ExerciseCatalogSyncState(SQLModel, table=True):
    __tablename__: str = "exercise_catalog_sync_state"

    catalog_code: CatalogString = Field(primary_key=True)
    content_hash: str = Field(nullable=False)
    sync_version: int = Field(nullable=False)

    __table_args__ = (
        CheckConstraint(
            "btrim(catalog_code) <> ''", name="ck_catalog_sync_code_not_empty"
        ),
        CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="ck_catalog_sync_hash"),
        CheckConstraint("sync_version > 0", name="ck_catalog_sync_version_positive"),
    )


class ExerciseBase(SQLModel):
    code: CatalogString = Field(
        nullable=False, description="Stable code identifying the exercise."
    )
    is_active: bool = Field(
        description="Whether the exercise is available for selection."
    )
    weight_direction: ValueDirection = Field(
        default=ValueDirection.HIGHER,
        nullable=False,
        description="Whether higher or lower recorded weight represents progress.",
    )


class ExercisePublic(ExerciseBase):
    id: uuid.UUID = Field(description="Unique identifier of the exercise.")
    name: str = Field(description="Translated exercise name.")
    muscles: list["ExerciseMusclePublic"] = Field(
        description="Muscles used by the exercise, sorted by code."
    )


class Exercise(ExerciseBase, table=True):
    __tablename__: str = "exercises"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    is_active: bool = Field(default=True, nullable=False)

    muscle_links: list["ExerciseMuscle"] = Relationship(
        back_populates="exercise", sa_relationship_kwargs={"passive_deletes": "all"}
    )

    __table_args__ = (
        UniqueConstraint("code", name="uix_exercises_code"),
        CheckConstraint("btrim(code) <> ''", name="ck_exercises_code_not_empty"),
    )


class MuscleBase(SQLModel):
    code: CatalogString = Field(
        nullable=False, description="Stable code identifying the muscle."
    )


class MusclePublic(MuscleBase):
    id: uuid.UUID = Field(description="Unique identifier of the muscle.")
    name: str = Field(description="Translated muscle name.")


class Muscle(MuscleBase, table=True):
    __tablename__: str = "muscles"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    exercise_links: list["ExerciseMuscle"] = Relationship(
        back_populates="muscle", sa_relationship_kwargs={"passive_deletes": "all"}
    )
    group_links: list["MuscleGroupMember"] = Relationship(
        back_populates="muscle", sa_relationship_kwargs={"passive_deletes": "all"}
    )

    __table_args__ = (
        UniqueConstraint("code", name="uix_muscles_code"),
        CheckConstraint("btrim(code) <> ''", name="ck_muscles_code_not_empty"),
    )


class MuscleGroupBase(SQLModel):
    code: CatalogString = Field(
        nullable=False, description="Stable code identifying the muscle display group."
    )


class MuscleGroupPublic(MuscleGroupBase):
    id: uuid.UUID = Field(description="Unique identifier of the display group.")
    name: str = Field(description="Translated display group name.")


class MuscleGroup(MuscleGroupBase, table=True):
    __tablename__: str = "muscle_groups"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    members: list["MuscleGroupMember"] = Relationship(
        back_populates="group", sa_relationship_kwargs={"passive_deletes": "all"}
    )

    __table_args__ = (
        UniqueConstraint("code", name="uix_muscle_groups_code"),
        CheckConstraint("btrim(code) <> ''", name="ck_muscle_groups_code_not_empty"),
    )


class ExerciseMusclePublic(MusclePublic):
    role: ExerciseMuscleRole = Field(
        description="Whether the muscle is a primary target "
        "or provides secondary assistance."
    )
    muscle_groups: list[MuscleGroupPublic] = Field(
        description="Display groups containing this muscle, sorted by code."
    )


class ExerciseMuscle(SQLModel, table=True):
    __tablename__: str = "exercise_muscles"

    exercise_id: uuid.UUID = Field(
        foreign_key="exercises.id",
        primary_key=True,
        nullable=False,
        ondelete="RESTRICT",
    )
    muscle_id: uuid.UUID = Field(
        foreign_key="muscles.id", primary_key=True, nullable=False, ondelete="RESTRICT"
    )
    role: ExerciseMuscleRole
    exercise: Exercise = Relationship(back_populates="muscle_links")
    muscle: Muscle = Relationship(back_populates="exercise_links")


class MuscleGroupMember(SQLModel, table=True):
    __tablename__: str = "muscle_group_members"

    group_id: uuid.UUID = Field(
        foreign_key="muscle_groups.id",
        primary_key=True,
        nullable=False,
        ondelete="RESTRICT",
    )
    muscle_id: uuid.UUID = Field(
        foreign_key="muscles.id", primary_key=True, nullable=False, ondelete="RESTRICT"
    )
    group: MuscleGroup = Relationship(back_populates="members")
    muscle: Muscle = Relationship(back_populates="group_links")


class SupportedLocale(StrEnum):
    DE = "de"
    EN = "en"


class EquipmentType(StrEnum):
    BIKE = auto()
    SHOES = auto()
    SKIS = auto()
    SNOWBOARD = auto()
    HOMETRAINER = auto()


class DistanceRequirement(StrEnum):
    REQUIRED = "required"
    OPTIONAL = "optional"
    NOT_APPLICABLE = "not_applicable"


class HeatmapSettings(BaseModel):
    """Settings for the heatmap view."""

    excluded_activity_types: list[tuple[int, int | None]] = Field(
        default_factory=list,
        description="List of (type_id, sub_type_id) tuples to exclude from heatmap. "
        "sub_type_id can be None to exclude entire type.",
    )


class RecordsSettings(BaseModel):
    """Settings for the records view"""

    default_activity_type: int = Field(
        default=1, description="Default activity type to show records for"
    )


class ListResponse(BaseModel, Generic[U]):
    data: list[U]


class DictResponse(BaseModel, Generic[U, V]):
    data: dict[U, V]


class PhraseCandidate(BaseModel, Generic[W]):
    id: W
    phrase: str
    score: float


class ActivityEquipment(SQLModel, table=True):
    __tablename__: str = "activity_equipment"

    activity_id: uuid.UUID = Field(
        foreign_key="activities.id",
        nullable=False,
        ondelete="CASCADE",
        primary_key=True,
    )
    equipment_id: uuid.UUID = Field(
        foreign_key="equipment.id",
        nullable=False,
        ondelete="CASCADE",
        primary_key=True,
    )


class ActivityTagLink(SQLModel, table=True):
    __tablename__: str = "activity_tag_links"

    activity_id: uuid.UUID = Field(
        foreign_key="activities.id",
        nullable=False,
        ondelete="CASCADE",
        primary_key=True,
    )
    tag_id: int = Field(
        foreign_key="activity_tags.id",
        nullable=False,
        ondelete="CASCADE",
        primary_key=True,
    )


class LocationActivityLink(SQLModel, table=True):
    __tablename__: str = "location_activity_links"

    location_id: uuid.UUID = Field(
        foreign_key="locations.id", primary_key=True, ondelete="CASCADE"
    )
    activity_id: uuid.UUID = Field(
        foreign_key="activities.id", primary_key=True, ondelete="CASCADE"
    )


class ActivityCollectionLink(SQLModel, table=True):
    __tablename__: str = "activity_collection_links"
    activity_id: uuid.UUID = Field(
        foreign_key="activities.id",
        nullable=False,
        ondelete="CASCADE",
        primary_key=True,
    )
    collection_id: uuid.UUID = Field(
        foreign_key="activity_collections.id",
        nullable=False,
        ondelete="CASCADE",
        primary_key=True,
    )


# Shared properties
class UserBase(SQLModel):
    name: str = Field(unique=True, min_length=6)
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on creation
class UserCreate(UserBase):
    password: UserPassword


# Properties to return via API, id is always required
class UserPublic(UserBase):
    id: uuid.UUID


class UserMe(UserPublic):
    is_admin: bool


# Database model, database table inferred from class name
class User(UserBase, table=True):
    __tablename__: str = "users"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    is_active: bool = True
    is_admin: bool = False
    hashed_password: str


# JSON payload containing access token
class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


# Contents of JWT token
class TokenPayload(SQLModel):
    sub: str | None = None


class ActivityTypeBase(SQLModel):
    name: str = Field(unique=True)
    distance_requirement: DistanceRequirement = Field(
        default=DistanceRequirement.REQUIRED,
        description="Defines if distance is required, optional, "
        "or irrelevant for this activity type.",
    )


class ActivityTypeCreate(ActivityTypeBase):
    pass


class ActivityTypePublic(ActivityTypeBase):
    id: int


class ActivityType(ActivityTypeBase, table=True):
    __tablename__: str = "activity_type"

    id: int | None = Field(default=None, primary_key=True)


class ActivitySubTypeBase(SQLModel):
    name: str
    type_id: int | None = Field(default=None, foreign_key="activity_type.id")


class ActivitySubTypeCreate(ActivitySubTypeBase):
    pass


class ActivitySubTypePublic(ActivitySubTypeBase):
    id: int


class ActivitySubType(ActivitySubTypeBase, table=True):
    __tablename__: str = "sub_activity_type"

    id: int | None = Field(default=None, primary_key=True)

    __table_args__ = (
        UniqueConstraint("name", "type_id", name="uix_subactivity_name_type_id"),
    )


class ActivityCore(SQLModel):
    start: datetime

    duration: timedelta = Field(
        description="Duration of the activity. If string, encoded as ISO8601"
    )
    distance: float | None = Field(description="Distance traveled in kilometers")
    moving_duration: timedelta | None = Field(
        default=None,
        description="Duration of the activity excluding all points w/o movement."
        " If string, encoded as ISO8601",
    )
    elevation_change_up: float | None = None
    elevation_change_down: float | None = None
    energy: float | None = Field(default=None, description="Total energy in kcal")

    avg_speed: float | None = Field(
        default=None,
        description="Average speed over the duration of the activity in km/h",
    )
    avg_heartrate: float | None = Field(
        default=None,
        description="Average heartrate over the duration of the activity in bpm",
    )
    avg_power: float | None = Field(
        default=None,
        description="Average power over the duration of the activity in watt",
    )
    max_speed: float | None = Field(
        default=None,
        description="Max speed over the duration of the activity in km/h",
    )
    max_heartrate: float | None = Field(
        default=None,
        description="Max heartrate over the duration of the activity in bpm",
    )
    max_power: float | None = Field(
        default=None,
        description="Max power over the duration of the activity in watt",
    )

    type_id: PositiveNumber[int] = Field(foreign_key="activity_type.id", nullable=False)
    sub_type_id: PositiveNumber[int] | None = Field(
        foreign_key="sub_activity_type.id", nullable=True
    )

    name: str = Field(...)


class ActivityBase(ActivityCore):
    meta_data: dict = Field(sa_column=Column(JSON), default_factory=dict)


class ActivityCreate(ActivityBase):
    name: str | None  # ty: ignore[invalid-attribute-override]
    description: str | None = None


class ActivityPublic(ActivityBase):
    timezone: TimeZoneName
    id: uuid.UUID
    created_at: datetime

    tags: list["ActivityTagPublic"]


class ActivityDetailPublic(ActivityPublic):
    description: str | None = None


class ActivityCorePublic(ActivityCore):
    timezone: TimeZoneName
    id: uuid.UUID
    created_at: datetime

    tags: list["ActivityTagPublic"]


class Activity(ActivityBase, table=True):
    __tablename__: str = "activities"

    description: str | None = Field(default=None, sa_type=types.Text, nullable=True)
    start: datetime = Field(sa_type=types.DateTime(timezone=True), nullable=False)

    timezone: TimeZoneName = Field(
        nullable=False, description="Activity display IANA timezone"
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE"
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    equipment: list["Equipment"] = Relationship(
        back_populates="activities",
        link_model=ActivityEquipment,
        sa_relationship_kwargs={
            "lazy": "select",
        },
    )

    locations: list["Location"] = Relationship(
        back_populates="activities",
        link_model=LocationActivityLink,
        sa_relationship_kwargs={
            "lazy": "select",
        },
    )

    tags: list["ActivityTag"] = Relationship(
        back_populates="activities",
        link_model=ActivityTagLink,
        sa_relationship_kwargs={
            "lazy": "select",
        },
    )
    exercise_plan: Optional["ActivityExercisePlan"] = Relationship(
        back_populates="activity",
        sa_relationship_kwargs={
            "passive_deletes": "all",
            "uselist": False,
            "primaryjoin": (
                "and_(Activity.id == foreign(ActivityExercisePlan.activity_id), "
                "Activity.user_id == ActivityExercisePlan.user_id)"
            ),
        },
    )
    collections: list["ActivityCollection"] = Relationship(
        back_populates="activities",
        link_model=ActivityCollectionLink,
        sa_relationship_kwargs={
            "lazy": "select",
        },
    )

    __table_args__ = (UniqueConstraint("id", "user_id", name="uix_activities_id_user"),)


PositiveMetricValue = Annotated[float, PydanticField(gt=0, allow_inf_nan=False)]
ExerciseWeight = Annotated[float, PydanticField(ge=0, allow_inf_nan=False)]


class PersonalMetricKind(StrEnum):
    BODY_WEIGHT = "body_weight"
    CYCLING_FTP = "cycling_ftp"


class PersonalMetricDirections(BaseModel):
    body_weight: ValueDirection = ValueDirection.LOWER
    cycling_ftp: ValueDirection = ValueDirection.HIGHER


class MeasurementBase(SQLModel):
    measured_at: UtcTimestamp = Field(
        sa_type=types.DateTime(timezone=True), nullable=False
    )


class PersonalMetricMeasurementBase(MeasurementBase):
    kind: PersonalMetricKind
    value: PositiveMetricValue


class PersonalMetricMeasurementCreate(PersonalMetricMeasurementBase):
    pass


class PersonalMetricMeasurementUpdate(BaseModel):
    measured_at: UtcTimestamp | MISSING = MISSING
    kind: PersonalMetricKind | MISSING = MISSING
    value: PositiveMetricValue | MISSING = MISSING


class PersonalMetricMeasurementPublic(PersonalMetricMeasurementBase):
    id: uuid.UUID


class PersonalMetricMeasurement(PersonalMetricMeasurementBase, table=True):
    __tablename__: str = "personal_metric_measurements"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE"
    )

    __table_args__ = (
        CheckConstraint(
            "value > 0 AND value < 'Infinity'::float8", name="ck_personal_metric_value"
        ),
        Index("ix_personal_metric_user_kind_time", "user_id", "kind", "measured_at"),
    )


class ExerciseWeightMeasurementBase(MeasurementBase):
    exercise_id: uuid.UUID = Field(
        foreign_key="exercises.id", nullable=False, ondelete="RESTRICT"
    )
    weight: ExerciseWeight


class ExerciseWeightMeasurementCreate(ExerciseWeightMeasurementBase):
    pass


class ExerciseWeightMeasurementUpdate(BaseModel):
    measured_at: UtcTimestamp | MISSING = MISSING
    exercise_id: uuid.UUID | MISSING = MISSING
    weight: ExerciseWeight | MISSING = MISSING


class ExerciseWeightMeasurementPublic(ExerciseWeightMeasurementBase):
    id: uuid.UUID


class ExerciseWeightMeasurement(ExerciseWeightMeasurementBase, table=True):
    __tablename__: str = "exercise_weight_measurements"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE"
    )

    __table_args__ = (
        CheckConstraint(
            "weight >= 0 AND weight < 'Infinity'::float8",
            name="ck_exercise_weight_value",
        ),
        Index(
            "ix_exercise_weight_user_exercise_time",
            "user_id",
            "exercise_id",
            "measured_at",
        ),
    )


ExercisePlanEntryWeight = Annotated[
    float | None, PydanticField(ge=0, allow_inf_nan=False)
]
ExercisePlanEntryCount = Annotated[int | None, PydanticField(gt=0, le=2_147_483_647)]


class ExercisePlanEntryBase(SQLModel):
    exercise_id: uuid.UUID
    weight: ExercisePlanEntryWeight = None
    sets: ExercisePlanEntryCount = None
    repetitions: ExercisePlanEntryCount = None


class ExercisePlanEntryCreate(ExercisePlanEntryBase):
    pass


class ExercisePlanEntryPublic(ExercisePlanEntryBase):
    id: int


ExercisePlanName = Annotated[
    str, StringConstraints(min_length=1, pattern=r"^[^\x00]*[^\s\x00][^\x00]*$")
]


class ExercisePlanBase(SQLModel):
    name: ExercisePlanName


class ExercisePlanCreate(ExercisePlanBase):
    entries: list[ExercisePlanEntryCreate] = Field(default_factory=list)


class ExercisePlanPublic(ExercisePlanBase):
    id: uuid.UUID
    entries: list[ExercisePlanEntryPublic]


class ActivityExercisePlanEntryBase(ExercisePlanEntryBase):
    pass


class ActivityExercisePlanEntryCreate(ActivityExercisePlanEntryBase):
    pass


class ActivityExercisePlanEntryPublic(ActivityExercisePlanEntryBase):
    id: int


class ActivityExercisePlanBase(SQLModel):
    activity_id: uuid.UUID
    source_plan_id: uuid.UUID | None = None


class ActivityExercisePlanCreate(ActivityExercisePlanBase):
    entries: list[ActivityExercisePlanEntryCreate] = Field(default_factory=list)


class ActivityExercisePlanPublic(ActivityExercisePlanBase):
    id: uuid.UUID
    entries: list[ActivityExercisePlanEntryPublic]


# Plan relationships join on ownership, but only write the referenced object ID.
# The foreign key constraint checks ownership without reassigning user_id.
class ExercisePlan(ExercisePlanBase, table=True):
    __tablename__: str = "exercise_plans"
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE", index=True
    )
    entries: list["ExercisePlanEntry"] = Relationship(
        back_populates="plan",
        sa_relationship_kwargs={
            "passive_deletes": "all",
            "primaryjoin": (
                "and_(ExercisePlan.id == foreign(ExercisePlanEntry.plan_id), "
                "ExercisePlan.user_id == ExercisePlanEntry.user_id)"
            ),
        },
    )
    activity_plans: list["ActivityExercisePlan"] = Relationship(
        back_populates="source_plan",
        sa_relationship_kwargs={
            "passive_deletes": "all",
            "primaryjoin": (
                "and_(ExercisePlan.id == foreign(ActivityExercisePlan.source_plan_id), "
                "ExercisePlan.user_id == ActivityExercisePlan.user_id)"
            ),
        },
    )
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uix_exercise_plans_id_user"),
        UniqueConstraint("user_id", "name", name="uix_exercise_plans_user_name"),
        CheckConstraint("name ~ '[^[:space:]]'", name="ck_exercise_plans_name"),
    )


class ExercisePlanEntry(ExercisePlanEntryBase, table=True):
    __tablename__: str = "exercise_plan_entries"
    id: int | None = Field(default=None, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE", index=True
    )
    plan_id: uuid.UUID = Field(index=True, nullable=False)
    exercise_id: uuid.UUID = Field(
        foreign_key="exercises.id", nullable=False, ondelete="RESTRICT"
    )
    plan: ExercisePlan = Relationship(
        back_populates="entries",
        sa_relationship_kwargs={
            "primaryjoin": (
                "and_(ExercisePlan.id == foreign(ExercisePlanEntry.plan_id), "
                "ExercisePlan.user_id == ExercisePlanEntry.user_id)"
            )
        },
    )
    exercise: Exercise = Relationship()
    __table_args__ = (
        ForeignKeyConstraint(
            ["plan_id", "user_id"],
            ["exercise_plans.id", "exercise_plans.user_id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "weight >= 0 AND weight < 'Infinity'::float8",
            name="ck_exercise_plan_entries_weight",
        ),
        CheckConstraint("sets > 0", name="ck_exercise_plan_entries_sets"),
        CheckConstraint("repetitions > 0", name="ck_exercise_plan_entries_repetitions"),
    )


class ActivityExercisePlan(ActivityExercisePlanBase, table=True):
    __tablename__: str = "activity_exercise_plans"
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE", index=True
    )
    activity_id: uuid.UUID = Field(nullable=False)
    source_plan_id: uuid.UUID | None = Field(default=None, index=True)
    activity: Activity = Relationship(
        back_populates="exercise_plan",
        sa_relationship_kwargs={
            "primaryjoin": (
                "and_(Activity.id == foreign(ActivityExercisePlan.activity_id), "
                "Activity.user_id == ActivityExercisePlan.user_id)"
            )
        },
    )
    source_plan: ExercisePlan | None = Relationship(
        back_populates="activity_plans",
        sa_relationship_kwargs={
            "primaryjoin": (
                "and_(ExercisePlan.id == foreign(ActivityExercisePlan.source_plan_id), "
                "ExercisePlan.user_id == ActivityExercisePlan.user_id)"
            )
        },
    )
    entries: list["ActivityExercisePlanEntry"] = Relationship(
        back_populates="activity_plan",
        sa_relationship_kwargs={
            "passive_deletes": "all",
            "primaryjoin": (
                "and_(ActivityExercisePlan.id == "
                "foreign(ActivityExercisePlanEntry.activity_plan_id), "
                "ActivityExercisePlan.user_id == ActivityExercisePlanEntry.user_id)"
            ),
        },
    )
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uix_activity_exercise_plans_id_user"),
        UniqueConstraint("activity_id", name="uix_activity_exercise_plans_activity"),
        ForeignKeyConstraint(
            ["activity_id", "user_id"],
            ["activities.id", "activities.user_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["source_plan_id", "user_id"],
            ["exercise_plans.id", "exercise_plans.user_id"],
            ondelete="SET NULL (source_plan_id)",
        ),
    )


class ActivityExercisePlanEntry(ActivityExercisePlanEntryBase, table=True):
    __tablename__: str = "activity_exercise_plan_entries"
    id: int | None = Field(default=None, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE", index=True
    )
    activity_plan_id: uuid.UUID = Field(index=True, nullable=False)
    exercise_id: uuid.UUID = Field(
        foreign_key="exercises.id", nullable=False, ondelete="RESTRICT"
    )
    activity_plan: ActivityExercisePlan = Relationship(
        back_populates="entries",
        sa_relationship_kwargs={
            "primaryjoin": (
                "and_(ActivityExercisePlan.id == "
                "foreign(ActivityExercisePlanEntry.activity_plan_id), "
                "ActivityExercisePlan.user_id == ActivityExercisePlanEntry.user_id)"
            )
        },
    )
    exercise: Exercise = Relationship()
    __table_args__ = (
        ForeignKeyConstraint(
            ["activity_plan_id", "user_id"],
            ["activity_exercise_plans.id", "activity_exercise_plans.user_id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "weight >= 0 AND weight < 'Infinity'::float8",
            name="ck_activity_exercise_plan_entries_weight",
        ),
        CheckConstraint("sets > 0", name="ck_activity_exercise_plan_entries_sets"),
        CheckConstraint(
            "repetitions > 0", name="ck_activity_exercise_plan_entries_repetitions"
        ),
    )


class EquipmentBase(SQLModel):
    name: str
    equipment_type: EquipmentType
    brand: str | None = None
    model: str | None = None
    description: str | None = None
    purchase_date: date | None = None


class EquipmentCreate(EquipmentBase):
    pass


class EquipmentUpdate(EquipmentBase):
    name: str | None = None  # ty: ignore[invalid-attribute-override]
    equipment_type: EquipmentType | None = None  # ty: ignore[invalid-attribute-override]


class EquipmentPublic(EquipmentBase):
    id: uuid.UUID


class DefaultEquipmentSet(SQLModel, table=True):
    __tablename__: str = "default_equipment_sets"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE"
    )
    set_id: uuid.UUID = Field(foreign_key="equipment_sets.id", ondelete="CASCADE")
    type_id: int = Field(foreign_key="activity_type.id", nullable=False)
    sub_type_id: int | None = Field(foreign_key="sub_activity_type.id")

    __table_args__ = (
        Index("idx_default_equipment_sets_type_sub_type", "type_id", "sub_type_id"),
    )


class EquipmentSetLink(SQLModel, table=True):
    __tablename__: str = "equipment_set_links"

    set_id: uuid.UUID = Field(
        foreign_key="equipment_sets.id", primary_key=True, ondelete="CASCADE"
    )
    equipment_id: uuid.UUID = Field(
        foreign_key="equipment.id", primary_key=True, ondelete="CASCADE"
    )


class Equipment(EquipmentBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE"
    )
    activities: list[Activity] = Relationship(
        back_populates="equipment",
        link_model=ActivityEquipment,
        sa_relationship_kwargs={
            "lazy": "select",
        },
    )
    sets: list["EquipmentSet"] = Relationship(
        back_populates="items",
        link_model=EquipmentSetLink,
        sa_relationship_kwargs={
            "lazy": "select",
        },
    )


class EquipmentSetBase(SQLModel):
    name: str = Field(nullable=False)


class EquipmentSetPublic(EquipmentSetBase):
    id: uuid.UUID
    items: list[uuid.UUID]


class EquipmentSet(EquipmentSetBase, table=True):
    __tablename__: str = "equipment_sets"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE"
    )

    items: list[Equipment] = Relationship(
        back_populates="sets", link_model=EquipmentSetLink
    )


class ActivitiesPublic(SQLModel):
    data: list[ActivityCorePublic]
    count: int


class TrackPoint(SQLModel, table=True):
    __tablename__ = "track_points"

    id: int = Field(primary_key=True)
    activity_id: uuid.UUID = Field(
        foreign_key="activities.id", nullable=False, primary_key=True
    )
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE", primary_key=True
    )
    segment_id: int = Field(...)
    geography: Any | None = Field(
        default=None,
        sa_column=Column(Geography("POINT", 4326, spatial_index=False), nullable=True),
    )
    geometry: Any | None = Field(
        default=None,
        sa_column=Column(Geometry("POINT", spatial_index=False), nullable=True),
    )
    elevation: float | None = Field(default=None)
    time: datetime | None = Field(default=None)

    heartrate: Annotated[int | None, "is_extension"] = Field(default=None)
    cadence: Annotated[float | None, "is_extension"] = Field(
        default=None, description="Cadence in revolutions per minute (RPM)"
    )
    power: Annotated[int | None, "is_extension"] = Field(default=None)

    extensions: dict = Field(sa_column=Column(JSON), default_factory=dict)

    __table_args__ = (
        UniqueConstraint("id", "activity_id", name="uix_track_points_id_activity_id"),
        # Multi-column index for common query patterns
        Index("idx_track_points_user_activity", "user_id", "activity_id"),
        Index("idx_track_points_activity_segment", "activity_id", "segment_id"),
        Index(
            "idx_track_points_geography",
            "geography",
            postgresql_using="gist",
            postgresql_where=text("geography IS NOT NULL"),
        ),
        Index(
            "idx_track_points_geometry",
            "geometry",
            postgresql_using="gist",
            postgresql_where=text("geometry IS NOT NULL"),
        ),
    )


class TrackPointResponse(BaseModel):
    id: int
    segment_id: int
    latitude: float | None
    longitude: float | None
    time: datetime
    elevation: float | None

    diff_time: float | None
    diff_distance: float | None
    cum_distance: float | None

    speed: float | None = Field(description="Speed in m/s")
    heartrate: int | None = Field(description="Heartrate in bpm")
    cadence: float | None = Field(
        description="Cadence: running steps/min, cycling RPM, other counts/min"
    )
    power: int | None = Field(description="Power in W")

    add_extensions: dict[str, int | float] | None = None


class CollectionTrackPointResponse(TrackPointResponse):
    activity_id: uuid.UUID
    activity_index: int

    collection_cum_distance: float | None


class RawTrackData(SQLModel, table=True):
    __tablename__: str = "raw_track_data"

    activity_id: uuid.UUID = Field(foreign_key="activities.id", primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE", index=True
    )
    store_path: str = Field(...)


class Image(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE", index=True
    )

    activity_id: uuid.UUID | None = Field(foreign_key="activities.id", index=True)


class GoalBase(SQLModel):
    name: str
    description: str | None = None

    current: float = 0
    target: PositiveNumber[float] = Field()
    current_updated: datetime | None = Field(default=None)

    upper_bound: bool = Field(default=True)
    active: bool = Field(default=True)

    temporal_type: TemporalType = Field(default=TemporalType.YEARLY)
    year: int = Field(default=datetime.now(timezone.utc).year)
    month: int | None = Field(default=None)
    week: int | None = Field(default=None)

    type: GoalType = Field()
    aggregation: GoalAggregation = Field()

    constraints: dict = Field(sa_column=Column(JSON), default_factory=dict)


class GoalCreate(GoalBase):
    year: int | None = None  # ty: ignore[invalid-attribute-override]


class GoalPublic(GoalBase):
    id: uuid.UUID
    reached: bool
    progress: float


class Goal(GoalBase, table=True):
    __tablename__: str = "goals"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE"
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class GoalsPublic(SQLModel):
    data: list[GoalPublic]
    count: int


class LocationType(SQLModel, table=True):
    __tablename__: str = "location_type"

    name: str = Field(unique=True)
    id: int = Field(primary_key=True)


class LocationSubType(SQLModel, table=True):
    __tablename__: str = "location_sub_type"

    id: int = Field(primary_key=True)
    name: str
    type_id: int = Field(foreign_key="location_type.id")

    __table_args__ = (
        UniqueConstraint("name", "type_id", name="uix_sublocation_name_type_id"),
    )


class LocationBase(SQLModel):
    name: str
    description: str | None = None


class LocationCreate(LocationBase):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

    type_id: PositiveNumber[int] | None = None
    sub_type_id: PositiveNumber[int] | None = None


class LocationPublic(LocationBase):
    id: uuid.UUID
    created_at: datetime

    latitude: float
    longitude: float

    type_id: PositiveNumber[int]
    sub_type_id: PositiveNumber[int]


class Location(LocationBase, table=True):
    __tablename__: str = "locations"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    loc: Any = Field(
        sa_column=Column(Geography("POINT", 4326, spatial_index=False), nullable=False)
    )

    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE"
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    type_id: PositiveNumber[int] = Field(foreign_key="location_type.id", nullable=False)
    sub_type_id: PositiveNumber[int] = Field(
        foreign_key="location_sub_type.id", nullable=False
    )

    activities: list[Activity] = Relationship(
        back_populates="locations",
        link_model=LocationActivityLink,
        sa_relationship_kwargs={
            "lazy": "select",
        },
    )

    __table_args__ = (
        Index(
            "idx_locations_loc",  # Index Name
            "loc",  # Column Name (Make sure this matches the field name!)
            postgresql_using="gist",  # Algorithm
        ),
        Index(
            "idx_locations_name_gin_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
        Index(
            "idx_locations_name_dm",
            text("daitch_mokotoff(name)"),
            postgresql_using="gin",
            postgresql_with={"fastupdate": "off"},
        ),
    )


def is_hex_color_code(value: str) -> str:
    if not re.match(r"^#([A-Fa-f0-9]{6}|[A-Fa-f0-9]{3})$", value):
        raise ValueError("Invalid hex color format. Must be #RRGGBB or #RGB")
    return value


class ZoneIntervalBase(SQLModel):
    metric: str
    name: str
    start: float | None
    end: float | None
    color: Annotated[str, AfterValidator(is_hex_color_code)]


class ZoneIntervalCreate(ZoneIntervalBase):
    pass


class ZoneIntervalPublic(ZoneIntervalBase):
    id: uuid.UUID


class ZoneInterval(ZoneIntervalBase, table=True):
    __tablename__: str = "zone_intervals"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, ondelete="CASCADE"
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class UserSettingsBase(SQLModel):
    default_type_id: int = Field(foreign_key="activity_type.id", nullable=False)
    defautl_sub_type_id: int | None = Field(
        foreign_key="sub_activity_type.id", nullable=True
    )
    locale: SupportedLocale = Field(default=SupportedLocale.EN)
    heatmap_settings: HeatmapSettings = Field(
        sa_column=Column(PydanticJSON(HeatmapSettings)),
        default_factory=lambda: HeatmapSettings().model_dump(mode="json"),
    )
    records_settings: RecordsSettings = Field(
        sa_column=Column(PydanticJSON(RecordsSettings)),
        default_factory=lambda: RecordsSettings().model_dump(mode="json"),
    )
    personal_metric_directions: PersonalMetricDirections = Field(
        default_factory=PersonalMetricDirections,
        sa_column=Column(PydanticJSON(PersonalMetricDirections), nullable=False),
    )
    timezone: TimeZoneName = Field(
        default="Europe/Berlin", description="IANA timezone name"
    )


class UserSettingsPublic(UserSettingsBase):
    pass


class UserSettings(UserSettingsBase, table=True):
    __tablename__: str = "user_settings"

    user_id: uuid.UUID = Field(
        foreign_key="users.id", primary_key=True, ondelete="CASCADE"
    )


class HighlightMetric(StrEnum):
    DURATION = auto()
    DISTANCE = auto()
    ELEVATION_CHANGE_UP = auto()
    AVG_SPEED = auto()
    AVG_POWER = auto()
    MAX_SPEED = auto()
    MAX_POWER = auto()
    AVG_POWER1MIN = auto()
    AVG_POWER2MIN = auto()
    AVG_POWER5MIN = auto()
    AVG_POWER10MIN = auto()
    AVG_POWER20MIN = auto()
    AVG_POWER30MIN = auto()
    AVG_POWER60MIN = auto()


class HighlightTimeScope(StrEnum):
    YEARLY = auto()
    LIFETIME = auto()


class ActivityHighlightBase(SQLModel):
    activity_id: uuid.UUID = Field(foreign_key="activities.id", nullable=False)
    type_id: PositiveNumber[int] = Field(foreign_key="activity_type.id", nullable=False)

    metric: HighlightMetric
    scope: HighlightTimeScope
    year: int | None = Field(default=None)
    value: float
    track_id: int | None = Field(default=None)
    rank: int


class ActivityHighlightPublic(ActivityHighlightBase):
    value: float | int | timedelta  # ty: ignore[invalid-attribute-override]


class ActivityHighlight(ActivityHighlightBase, table=True):
    __tablename__: str = "activity_highlights"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, index=True, ondelete="CASCADE"
    )
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "metric",
            "scope",
            "year",
            "rank",
            "type_id",
            name="uix_highlight_rank",
        ),
    )


class ActivityTagCategoryBase(SQLModel):
    name: str


class ActivityTagCategoryCreate(ActivityTagCategoryBase):
    pass


class ActivityTagCategoryPublic(ActivityTagCategoryBase):
    id: int


class ActivityTagCategory(ActivityTagCategoryBase, table=True):
    __tablename__: str = "activity_tag_categories"

    id: int | None = Field(default=None, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, index=True, ondelete="CASCADE"
    )

    __table_args__ = (
        UniqueConstraint("name", "user_id", name="uix_tag_cat_name_user_id"),
        # Trigram index: powers the `%` operator and similarity() scoring.
        # postgresql_ops maps the column to the gin_trgm_ops operator class,
        # which pg_trgm requires — a plain GIN index on a text column won't
        # support the % operator without it.
        Index(
            "idx_activity_tag_cats_name_gin_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
        # Functional GIN index over the daitch_mokotoff(name) expression.
        # text() is required here because SQLAlchemy's Index() does not
        # accept func.daitch_mokotoff() as a functional expression directly
        # in __table_args__ for non-mapped-column expressions — text() is
        # the documented escape hatch for this case.
        # fastupdate=off prevents deferred index updates from causing stale
        # reads under concurrent write load.
        Index(
            "idx_activity_tag_cats_name_dm",
            text("daitch_mokotoff(name)"),
            postgresql_using="gin",
            postgresql_with={"fastupdate": "off"},
        ),
    )


class ActivityTagBase(SQLModel):
    name: str

    category_id: int | None = Field(
        default=None, foreign_key="activity_tag_categories.id"
    )


class ActivityTagCreate(ActivityTagBase):
    pass


class ActivityTagPublic(ActivityTagBase):
    id: int


class ActivityTag(ActivityTagBase, table=True):
    __tablename__: str = "activity_tags"

    id: int | None = Field(default=None, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, index=True, ondelete="CASCADE"
    )

    activities: list[Activity] = Relationship(
        back_populates="tags",
        link_model=ActivityTagLink,
        sa_relationship_kwargs={
            "lazy": "select",
        },
    )
    __table_args__ = (
        UniqueConstraint(
            "name", "user_id", "category_id", name="uix_tag_name_user_id_cat"
        ),
        Index(
            "idx_activity_tags_name_gin_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
        Index(
            "idx_activity_tags_name_dm",
            text("daitch_mokotoff(name)"),
            postgresql_using="gin",
            postgresql_with={"fastupdate": "off"},
        ),
    )


class SegmentSet(SQLModel, table=True):
    __tablename__: str = "segment_sets"

    id: uuid.UUID = Field(default_factory=uuid.uuid7, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, index=True, ondelete="CASCADE"
    )
    activity_id: uuid.UUID = Field(
        foreign_key="activities.id", index=True, ondelete="CASCADE"
    )
    name: str

    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uix_segment_sets_id_user_id"),
    )


class SegmentCut(SQLModel, table=True):
    __tablename__: str = "segment_cuts"

    id: int | None = Field(default=None, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, index=True, ondelete="CASCADE"
    )
    set_id: uuid.UUID = Field(nullable=False, index=True)

    point_id: int
    __table_args__ = (
        UniqueConstraint("set_id", "point_id", name="uix_segment_cuts_set_point"),
        ForeignKeyConstraint(
            ["set_id", "user_id"],
            ["segment_sets.id", "segment_sets.user_id"],
            name="fk_segment_cuts_set_id_user_id",
            ondelete="CASCADE",
        ),
    )


class PasswordResetToken(SQLModel, table=True):
    __tablename__: str = "password_reset_tokens"

    id: int | None = Field(default=None, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, index=True, ondelete="CASCADE"
    )
    token_hash: str = Field(index=True)
    expires_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc) + timedelta(hours=1)
    )
    used_at: datetime | None = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ActivityCollectionBase(SQLModel):
    name: str
    description: str | None = Field(default=None)


class ActivityCollectionCreate(ActivityCollectionBase):
    activity_ids: list[uuid.UUID] = Field(min_length=1)


class ActivityCollectionPublic(ActivityCollectionBase):
    id: uuid.UUID
    created_at: datetime
    activity_ids: list[uuid.UUID]


class ActivityCollection(ActivityCollectionBase, table=True):
    __tablename__: str = "activity_collections"

    id: uuid.UUID = Field(default_factory=uuid.uuid7, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    user_id: uuid.UUID = Field(
        foreign_key="users.id", nullable=False, index=True, ondelete="CASCADE"
    )

    activities: list[Activity] = Relationship(
        back_populates="collections",
        link_model=ActivityCollectionLink,
        sa_relationship_kwargs={
            "lazy": "select",
        },
    )
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
