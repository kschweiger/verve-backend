import importlib.resources
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Generator, Type, TypeVar, cast
from zoneinfo import ZoneInfo

import structlog
from geo_track_analyzer import Track
from geo_track_analyzer.exceptions import GPXPointExtensionError
from geo_track_analyzer.processing import get_extension_value
from geoalchemy2.shape import from_shape, to_shape
from pyproj import Transformer
from shapely.geometry import Point
from sqlalchemy.exc import DatabaseError
from sqlmodel import Session, col, func, insert, select, text

from verve_backend.api.common.locale import get_activity_name, get_tag_name
from verve_backend.api.common.utils import get_user_timezone, update_activity_with_track
from verve_backend.api.deps import SupportedLocale
from verve_backend.core.config import settings
from verve_backend.core.date_utils import to_utc_with_default_timezone
from verve_backend.core.db import get_search_query
from verve_backend.core.meta_data import (
    ActivityMetaData,
    validate_meta_data,
)
from verve_backend.core.security import (
    generate_reset_token,
    get_password_hash,
    verify_password,
)
from verve_backend.core.timing import log_timing
from verve_backend.defaults import DEFAULT_TAG_CATEGORIES, DEFAULT_TAGS
from verve_backend.enums import GoalType
from verve_backend.exceptions import InvalidDataError
from verve_backend.goal import (
    GoalContraints,
    validate_constraints,
    validate_goal_creation,
)
from verve_backend.models import (
    Activity,
    ActivityCreate,
    ActivitySubType,
    ActivityTag,
    ActivityTagCategory,
    ActivityType,
    ActivityTypeCreate,
    DefaultEquipmentSet,
    Equipment,
    EquipmentCreate,
    EquipmentSet,
    Goal,
    GoalCreate,
    Location,
    LocationActivityLink,
    LocationCreate,
    LocationSubType,
    LocationType,
    PasswordResetToken,
    SegmentCut,
    SegmentSet,
    TrackPoint,
    User,
    UserCreate,
    UserPublic,
    UserSettings,
)
from verve_backend.result import Err, ErrorType, Ok, Result, TypedResult

T = TypeVar("T", ActivityType, ActivitySubType, LocationType, LocationSubType)

logger = structlog.getLogger(__name__)


def create_user(
    *,
    session: Session,
    user_create: UserCreate,
    is_admin: bool = False,
) -> Result[User, uuid.UUID]:
    db_obj = User.model_validate(
        user_create,
        update={
            "hashed_password": get_password_hash(user_create.password),
            "is_admin": is_admin,
        },
    )
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)

    defaults = settings.DEFAULTSETTINGS

    settings_obj = UserSettings(
        user_id=db_obj.id,
        default_type_id=defaults.activity_type,
        defautl_sub_type_id=defaults.activity_sub_type,
    )
    session.add(settings_obj)
    session.commit()
    session.refresh(settings_obj)
    create_default_tags(
        session=session,
        user_id=db_obj.id,
        categories=DEFAULT_TAG_CATEGORIES,
        tags=DEFAULT_TAGS,
        locale=settings_obj.locale,
    )

    return Ok(db_obj)


def get_user_by_email(*, session: Session, email: str) -> User | None:
    statement = select(User).where(User.email == email)
    session_user = session.exec(statement).first()
    return session_user


def authenticate(*, session: Session, email: str, password: str) -> User | None:
    db_user = get_user_by_email(session=session, email=email)
    if not db_user:
        return None
    if not verify_password(password, db_user.hashed_password):
        return None
    return db_user


def get_sub_type_map(*, session: Session, type_id: int) -> dict[int, ActivitySubType]:
    select_stmt = select(ActivitySubType).where(ActivitySubType.type_id == type_id)
    sub_types = session.exec(select_stmt).all()

    return {s.id: s for s in sub_types if s is not None and s.id is not None}


def create_activity(
    *,
    session: Session,
    create: ActivityCreate,
    user: UserPublic,
    locale: SupportedLocale = SupportedLocale.DE,
    timezone: ZoneInfo | None = None,
) -> Result[Activity, uuid.UUID]:
    timezone = timezone or get_user_timezone(session, user.id)
    activity_type = session.get(ActivityType, create.type_id)
    assert activity_type is not None

    start = to_utc_with_default_timezone(create.start, timezone)
    name = create.name
    activity_sub_type = (
        session.get(ActivitySubType, create.sub_type_id)
        if create.sub_type_id is not None and (name is None or create.meta_data)
        else None
    )
    if name is None:
        name = get_activity_name(
            activity_type.name,
            start.astimezone(timezone),
            locale,
            activity_sub_type=(
                activity_sub_type.name
                if activity_sub_type is not None
                and activity_sub_type.type_id == activity_type.id
                else None
            ),
        )
    if create.meta_data:
        validation_result = validate_meta_data(
            activity_type=activity_type,
            sub_activity_type=activity_sub_type,
            data=create.meta_data,
            timezone=timezone,
        )
        if not isinstance(validation_result, ActivityMetaData):
            return Err(validation_result)
        create.meta_data = validation_result.model_dump(mode="json")

    db_obj = Activity.model_validate(
        create,
        update={
            "user_id": user.id,
            "name": name,
            "start": start,
            "timezone": timezone.key,
        },
    )
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)

    return Ok(db_obj)


def create_activity_type(
    *, session: Session, create: ActivityTypeCreate
) -> Result[ActivityType, uuid.UUID]:
    db_obj = ActivityType.model_validate(create)
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    return Ok(db_obj)


def get_points(
    track: Track,
    activity_id: uuid.UUID | str,
    user_id: uuid.UUID | str,
    batch_size: int = 100,
    utm_srid: int = 32632,  # Default to UTM Zone 32N (Germany), adjust as needed
    no_geometry: bool = False,
) -> Generator[list[TrackPoint], None, None]:
    """
    Generate track points with UTM geometry coordinates.

    Args:
        track: GPX track object
        activity_id: Activity UUID
        user_id: User UUID
        batch_size: Batch size for yielding points
        utm_srid: UTM SRID to transform coordinates to (e.g., 32632 for UTM Zone 32N)
    """
    extension_fields = [
        k
        for k, value in TrackPoint.model_fields.items()
        if "is_extension" in value.metadata
    ]

    avail_track_ext = track.extensions
    current_batch = []
    # Create transformer for WGS84 to UTM conversion
    # EPSG:4326 is WGS84 (lat/lon), utm_srid is your target UTM zone
    transformer = Transformer.from_crs("EPSG:4326", f"EPSG:{utm_srid}", always_xy=True)

    _global_id = 0
    for i, segment in enumerate(track.track.segments):
        for point in segment.points:
            if no_geometry:
                geography = None
                geometry = None
            else:
                utm_x, utm_y = transformer.transform(point.longitude, point.latitude)
                geography = f"POINT({point.longitude} {point.latitude})"
                geometry = f"SRID={utm_srid};POINT({utm_x} {utm_y})"
            point_model_data = {
                "id": _global_id,
                "activity_id": activity_id,
                "user_id": user_id,
                "segment_id": i,
                "geography": geography,
                # UTM coordinates with SRID
                "geometry": geometry,
                "elevation": point.elevation,
                "time": point.time,
                "extensions": {},
            }
            for extension in avail_track_ext:
                try:
                    raw_value = get_extension_value(point, extension)
                except GPXPointExtensionError:
                    value = None
                else:
                    try:
                        value = float(raw_value)
                    except ValueError:
                        if extension in extension_fields:
                            raise
                        # FIT developer fields can contain dictionary or text
                        # values. Keep their parser representation in JSON.
                        value = raw_value
                if extension in extension_fields:
                    point_model_data[extension] = value
                else:
                    point_model_data["extensions"][extension] = value

            _point = TrackPoint.model_validate(point_model_data)
            _global_id += 1
            current_batch.append(_point)
            if len(current_batch) >= batch_size:
                yield current_batch
                current_batch = []
    # Yield any remaining data points in the final batch
    if current_batch:
        yield current_batch


def get_utm_srid_for_track(track: Track) -> int:
    """
    Automatically determine the best UTM SRID for a track based on its center point.
    """
    # Collect all lat/lon points to find the center
    lats, lons = [], []
    for segment in track.track.segments:
        for point in segment.points:
            lats.append(point.latitude)
            lons.append(point.longitude)

    if not lats:
        return 32632  # Default fallback

    center_lat = sum(lats) / len(lats)
    center_lon = sum(lons) / len(lons)

    # Calculate UTM zone
    utm_zone = int((center_lon + 180) // 6) + 1

    # Return appropriate SRID
    if center_lat >= 0:
        return 32600 + utm_zone  # Northern Hemisphere
    else:
        return 32700 + utm_zone  # Southern Hemisphere


def get_points_auto_utm(
    track: Track,
    activity_id: uuid.UUID | str,
    user_id: uuid.UUID | str,
    batch_size: int = 100,
    no_geometry: bool = False,
) -> Generator[list[TrackPoint], None, None]:
    """
    Generate track points with automatically determined UTM coordinates.
    """
    # Auto-detect the best UTM SRID for this track
    utm_srid = get_utm_srid_for_track(track)

    # Use the main function with the detected SRID
    yield from get_points(
        track, activity_id, user_id, batch_size, utm_srid, no_geometry
    )


def insert_track(
    *,
    session: Session,
    track: Track,
    activity_id: uuid.UUID | str,
    user_id: uuid.UUID | str,
    batch_size: int = 100,
    utm_srid: int | None = None,
    no_geometry: bool = False,
) -> int:
    n_points = 0
    if utm_srid is None:
        batches = get_points_auto_utm(
            track,
            activity_id,
            user_id,
            batch_size=batch_size,
            no_geometry=no_geometry,
        )
    else:
        batches = get_points(
            track,
            activity_id,
            user_id,
            batch_size=batch_size,
            utm_srid=utm_srid,
            no_geometry=no_geometry,
        )
    for batch in batches:
        session.exec(insert(TrackPoint), params=batch)  # type: ignore
        session.commit()
        n_points += len(batch)

    if track.n_segments > 1:
        logger.debug("Found track with segments. Adding segment cuts")
        segment_end_stmt = (
            select(
                TrackPoint.segment_id,
                func.max(TrackPoint.id).label("point_id"),
            )
            .where(TrackPoint.activity_id == activity_id)
            .where(TrackPoint.user_id == user_id)
            .group_by(col(TrackPoint.segment_id))
            .order_by(col(TrackPoint.segment_id))
        )

        segment_ends = session.exec(segment_end_stmt).all()
        cut_point_ids = [point_id for _, point_id in segment_ends[:-1]]
        if cut_point_ids:
            add_segment_set(
                session=session,
                user_id=uuid.UUID(str(user_id)),
                activity_id=uuid.UUID(str(activity_id)),
                name="Raw track segments",
                point_ids=cut_point_ids,
            )
        else:
            raise RuntimeError("Expected to find segment cuts but found none")

    return n_points


def update_activity_with_track_data(
    *,
    session: Session,
    track: Track,
    activity_id: uuid.UUID | str,
) -> None:
    activity = session.get(Activity, activity_id)
    assert activity is not None, (
        "Function expects that activity is valid (exists and belongs to user)"
    )

    update_activity_with_track(activity, track)
    session.add(activity)
    session.commit()
    session.refresh(activity)


def create_goal(
    *, session: Session, goal: GoalCreate, user_id: uuid.UUID | str
) -> TypedResult[Goal, str]:
    if goal.year is None:
        goal.year = datetime.now(UTC).year

    # Basic validation for base attributes
    validation_result = validate_goal_creation(goal)
    if validation_result is not None:
        return Err(validation_result)

    # Validate constraints if provided
    if goal.constraints:
        validation_result = validate_constraints(
            session=session,
            goal_type=goal.type,
            constraints=goal.constraints,
        )
        if isinstance(validation_result, GoalContraints):
            goal.constraints = validation_result.model_dump(
                mode="json", exclude_unset=True
            )
        else:
            return Err(validation_result)

    if goal.type == GoalType.LOCATION and not goal.constraints:
        return Err(
            ("Location goals must have a location_id specified", ErrorType.VALIDATION)
        )

    db_obj = Goal.model_validate(goal, update={"user_id": user_id})
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    return Ok(db_obj)


def create_equipment(
    *,
    session: Session,
    data: EquipmentCreate,
    user_id: uuid.UUID | str,
    activity_ids: list[uuid.UUID | str] | None = None,
) -> Result[Equipment, uuid.UUID]:
    if activity_ids is None:
        activity_ids = []
    if not all(session.get(Activity, aid) for aid in activity_ids):
        raise InvalidDataError("One or more activity IDs are invalid")

    equipment = Equipment.model_validate(data, update={"user_id": user_id})
    session.add(equipment)
    session.commit()
    session.refresh(equipment)

    for aid in activity_ids:
        activity = session.get(Activity, aid)
        assert activity is not None
        activity.equipment.append(equipment)
    session.commit()

    return Ok(equipment)


def create_equipment_set(
    *,
    session: Session,
    name: str,
    data: list[Equipment],
    user_id: uuid.UUID,
) -> Result[EquipmentSet, uuid.UUID]:
    e_set = EquipmentSet(user_id=user_id, name=name, items=data)

    session.add(e_set)
    session.commit()
    session.refresh(e_set)

    return Ok(e_set)


def put_default_equipment_set(
    *,
    session: Session,
    user_id: uuid.UUID,
    set_id: uuid.UUID,
    activity_type_id: int,
    activity_sub_type_id: int | None = None,
) -> Result[None, uuid.UUID]:
    stmt = (
        select(DefaultEquipmentSet)
        .where(DefaultEquipmentSet.type_id == activity_type_id)
        .where(DefaultEquipmentSet.user_id == user_id)
    )
    if activity_sub_type_id:
        stmt = stmt.where(DefaultEquipmentSet.sub_type_id == activity_sub_type_id)
    existing_default = session.exec(stmt).first()
    if existing_default:
        try:
            session.delete(existing_default)
        except DatabaseError as e:
            err_uuid = uuid.uuid4()
            logger.error(f"[{err_uuid}] Got DB Error")
            logger.exception(e)
            return Err(err_uuid)

    new_default = DefaultEquipmentSet(
        user_id=user_id,
        set_id=set_id,
        type_id=activity_type_id,
        sub_type_id=activity_sub_type_id,
    )
    session.add(new_default)
    session.commit()

    return Ok(None)


def get_default_equipment_set(
    *,
    session: Session,
    user_id: uuid.UUID,
    activity_type_id: int,
    activity_sub_type_id: int | None,
) -> Result[uuid.UUID | None, uuid.UUID]:
    stmt = (
        select(DefaultEquipmentSet)
        .where(DefaultEquipmentSet.type_id == activity_type_id)
        .where(DefaultEquipmentSet.user_id == user_id)
    )
    if activity_sub_type_id is not None:
        stmt = stmt.where(DefaultEquipmentSet.sub_type_id == activity_sub_type_id)
    e_set = session.exec(stmt).first()

    return Ok(e_set.set_id if e_set else None)


def create_location(
    *, session: Session, user_id: uuid.UUID, data: LocationCreate
) -> Result[Location, uuid.UUID]:
    if data.type_id is None or data.sub_type_id is None:
        err_id = uuid.uuid4()
        logger.error("[%s] Location type and sub_type must be provided", err_id)
        return Err(err_id)

    point = Point(data.longitude, data.latitude)
    wkb_element = from_shape(point, srid=4326)
    db_obj = Location.model_validate(
        data,
        update={
            "user_id": user_id,
            "loc": wkb_element,
        },
    )

    try:
        session.add(db_obj)
        session.commit()
        session.refresh(db_obj)
        return Ok(db_obj)
    except DatabaseError as e:
        err_id = uuid.uuid4()
        logger.error("[%s] Database error while creating location", err_id)
        logger.error("[%s] %s", err_id, e)
        return Err(err_id)


@log_timing
def get_activities_for_location(
    session: Session,
    location: Location,
    match_distance: int,
) -> list[uuid.UUID]:
    point = to_shape(location.loc)
    latitude = point.y
    longitude = point.x

    stmt = (
        importlib.resources.files("verve_backend.queries")
        .joinpath("match_location_to_tracks.sql")
        .read_text()
    )

    data = session.exec(  # type: ignore
        text(stmt),
        params={
            "longitude": longitude,
            "latitude": latitude,
            "match_distance_meters": match_distance,
        },
    ).all()

    final_ids = [_id for _id, _ in data]

    manual_location_ids = session.exec(
        select(LocationActivityLink.activity_id).where(
            LocationActivityLink.location_id == location.id
        )
    ).all()

    final_ids = final_ids + [lid for lid in manual_location_ids]
    return final_ids


@log_timing
def get_location_activity_map(
    session: Session,
    match_distance: int,
    location_type_id: int | None = None,
    location_sub_type_id: int | None = None,
    activity_type_id: int | None = None,
    activity_sub_type_id: int | None = None,
) -> dict[uuid.UUID, set[uuid.UUID]]:
    if location_sub_type_id is not None and location_type_id is None:
        raise RuntimeError(
            "Disallowed combinetion of type_id and sub_type_id for location"
        )
    if activity_sub_type_id is not None and activity_type_id is None:
        raise RuntimeError(
            "Disallowed combinetion of type_id and sub_type_id for activity"
        )
    stmt = (
        importlib.resources.files("verve_backend.queries")
        .joinpath("join_locations_to_tracks.sql")
        .read_text()
    )
    data_match = session.exec(  # type: ignore
        text(stmt),
        params={
            "match_distance_meters": match_distance,
            "location_type_id": location_type_id,
            "location_sub_type_id": location_sub_type_id,
            "activity_type_id": activity_type_id,
            "activity_sub_type_id": activity_sub_type_id,
        },
    ).all()

    stmt = (
        importlib.resources.files("verve_backend.queries")
        .joinpath("get_manual_activity_location_map.sql")
        .read_text()
    )
    data_manual = session.exec(  # type: ignore
        text(stmt),
        params={
            "location_type_id": location_type_id,
            "location_sub_type_id": location_sub_type_id,
            "activity_type_id": activity_type_id,
            "activity_sub_type_id": activity_sub_type_id,
        },
    ).all()

    _map = defaultdict(set)
    for location_id, activity_id, _, _ in data_match:
        _map[location_id].add(activity_id)
    for activity_id, location_id in data_manual:
        _map[location_id].add(activity_id)

    return _map


@log_timing
def get_activity_locations(
    session: Session,
    activity_id: uuid.UUID,
    match_distance: int,
) -> set[uuid.UUID]:
    logger.debug("Automated location-activity-matching")
    stmt = (
        importlib.resources.files("verve_backend.queries")
        .joinpath("locations_by_activity_id.sql")
        .read_text()
    )
    data = session.exec(  # type: ignore
        text(stmt),
        params={"match_distance_meters": match_distance, "activity_id": activity_id},
    ).all()

    location_ids = {_id for _id, _, _ in data}

    logger.debug("Database location-activity-association")

    activity = session.get(Activity, activity_id)
    assert activity is not None
    if activity.locations:
        location_ids.update({loc.id for loc in activity.locations})

    return location_ids


def get_by_name(session: Session, model: Type[T], name: str) -> Result[T, None]:
    """
    Generic lookup for any SQLModel class that has a 'name' column.
    """
    statement = select(model).where(col(model.name) == name)
    result = session.exec(statement).first()

    if result is None:
        return Err(None)

    return Ok(result)


def create_default_tags(
    session: Session,
    user_id: uuid.UUID | str,
    categories: list[str],
    tags: list[tuple[str, str | None]],
    locale: SupportedLocale = SupportedLocale.DE,
) -> None:
    passed_tag_categories = set([cat for _, cat in tags if cat is not None])
    assert passed_tag_categories.issubset(set(categories))
    name_db_map = {}
    for category_name in categories:
        _name = get_tag_name(category_name, locale, "tag_category")
        _cat = ActivityTagCategory(name=_name, user_id=user_id)
        session.add(_cat)
        session.commit()
        session.refresh(_cat)
        name_db_map[_name] = _cat.id

    for tag_name, category_name in tags:
        _name = get_tag_name(tag_name, locale, "tag")
        _tag = ActivityTag(
            name=_name,
            user_id=user_id,
            category_id=name_db_map[cast(str, category_name)],
        )
        session.add(_tag)
        session.commit()


def search_by_name(
    *,
    session: Session,
    table_name: str,
    query: str,
    limit: int,
    similarity_threshold: float,
) -> list[tuple[int | uuid.UUID, str, float]]:
    query = query.strip()
    if len(query) == 0:
        return []

    stmt = get_search_query(table_name=table_name)
    result = session.exec(  # type: ignore
        text(stmt),
        params={
            "query": query,
            "limit": limit,
            "threshold": similarity_threshold,
        },
    )

    return [
        (
            row.id,
            row.name,
            row.score,
        )
        for row in result.mappings().all()
    ]


def validate_point_ids(
    *,
    session: Session,
    activity_id: uuid.UUID,
    point_ids: list[int],
) -> tuple[uuid.UUID, str] | None:
    max_id = session.exec(
        select(func.max(TrackPoint.id)).where(TrackPoint.activity_id == activity_id)
    ).first()
    if max_id is None:
        err_id = uuid.uuid4()
        logger.error("[%s] No track found for activity %s", err_id, activity_id)
        return err_id, "No track found for activity"

    if max(point_ids) > max_id:
        err_id = uuid.uuid4()
        logger.error(
            "[%s] Got max point id %s but max is %s", err_id, max(point_ids), max_id
        )
        return err_id, "Point id larger than number of points in track"

    points = session.exec(
        select(TrackPoint.id)
        .where(TrackPoint.activity_id == activity_id)
        .where(col(TrackPoint.id).in_(point_ids))
    ).all()

    if len(points) != len(point_ids):
        err_id = uuid.uuid4()
        logger.error(
            "[%s] Not all passed track ids are part of the track. Difference: %s",
            err_id,
            set(points).difference(point_ids),
        )
        return err_id, "Not all track ids are in the track"


def insert_cuts(
    session: Session,
    user_id: uuid.UUID,
    set_id: uuid.UUID,
    point_ids: list[int],
) -> tuple[uuid.UUID, str] | None:
    for point_id in point_ids:
        cut = SegmentCut(
            user_id=user_id,
            set_id=set_id,
            point_id=point_id,
        )
        session.add(cut)
        try:
            session.commit()
        except DatabaseError as e:
            err_id = uuid.uuid4()
            logger.error(
                "[%s] Database error while segment cut %s; set %s",
                err_id,
                point_id,
                set_id,
            )
            logger.error("[%s] %s", err_id, e)
            return err_id, "Encountered database error"


def add_segment_set(
    *,
    session: Session,
    user_id: uuid.UUID,
    activity_id: uuid.UUID,
    name: str,
    point_ids: list[int],
) -> Result[uuid.UUID, tuple[uuid.UUID, str]]:
    if err := validate_point_ids(
        session=session,
        activity_id=activity_id,
        point_ids=point_ids,
    ):
        return Err(err)

    # Now to the insert
    _set = SegmentSet(user_id=user_id, activity_id=activity_id, name=name)

    try:
        session.add(_set)
        session.commit()
    except DatabaseError as e:
        err_id = uuid.uuid4()
        logger.error("[%s] Database error while creating segment set", err_id)
        logger.error("[%s] %s", err_id, e)
        return Err((err_id, "Encountered database error"))

    session.refresh(_set)
    if err := insert_cuts(
        session=session,
        user_id=user_id,
        set_id=_set.id,
        point_ids=point_ids,
    ):
        logger.info("Deleting base set because cut generation failed")
        session.delete(_set)
        session.commit()
        return Err(err)

    return Ok(_set.id)


def add_reset_token(*, session: Session, user_id: uuid.UUID) -> tuple[str, str]:
    token, token_hash = generate_reset_token()
    pw_reset_token = PasswordResetToken(
        user_id=user_id,
        token_hash=token_hash,
    )

    session.add(pw_reset_token)
    session.commit()

    return token, token_hash


def clear_track_extension_data(
    *, session: Session, activity_id: uuid.UUID, user_id: uuid.UUID, extension_name: str
) -> Result[None, tuple[uuid.UUID, str]]:
    template = (
        importlib.resources.files("verve_backend.queries")
        .joinpath("track_clear_extension_data.sql")
        .read_text()
    )
    stmt = template.replace("{__extension_name__}", extension_name)
    try:
        session.exec(  # type: ignore
            text(stmt),
            params={
                "user_id": user_id,
                "activity_id": activity_id,
            },
        )
    except DatabaseError as e:
        err_id = uuid.uuid4()
        logger.error(
            "[%s] Database error while removing tracK extension %s for activity %s",
            err_id,
            extension_name,
            activity_id,
        )
        logger.error("[%s] %s", err_id, e)
        session.rollback()
        return Err((err_id, "Encountered database error"))

    session.commit()
    return Ok(None)
