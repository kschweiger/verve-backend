import datetime
import json
import uuid
from io import BytesIO
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

import structlog
from fastapi import APIRouter, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from pydantic_extra_types.timezone_name import TimeZoneName
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, func, select
from starlette.status import (
    HTTP_204_NO_CONTENT,
    HTTP_400_BAD_REQUEST,
    HTTP_404_NOT_FOUND,
    HTTP_422_UNPROCESSABLE_CONTENT,
    HTTP_500_INTERNAL_SERVER_ERROR,
)

from verve_backend import crud
from verve_backend.api.common.locale import get_activity_name
from verve_backend.api.common.location import to_public_location
from verve_backend.api.common.store_utils import remove_object_from_store
from verve_backend.api.common.track import add_track, load_activity_track, parse_track
from verve_backend.api.common.utils import (
    check_and_raise_primary_key,
    check_distance_requirement,
    get_user_timezone,
    update_activity_with_track,
    validate_sub_type_id,
)
from verve_backend.api.definitions import Tag
from verve_backend.api.deps import (
    LocaleQuery,
    ObjectStoreClient,
    UserSession,
)
from verve_backend.api.routes.media import delete_image
from verve_backend.core.config import settings
from verve_backend.core.date_utils import get_local_period_utc_bounds
from verve_backend.core.meta_data import validate_swimming_meta_data
from verve_backend.models import (
    ActivitiesPublic,
    Activity,
    ActivityCreate,
    ActivityDetailPublic,
    ActivityPublic,
    ActivitySubType,
    ActivityTag,
    ActivityTagCategory,
    ActivityTagLink,
    ActivityType,
    EquipmentSet,
    Image,
    ListResponse,
    Location,
    LocationPublic,
    RawTrackData,
    TrackPoint,
    User,
    UserSettings,
)
from verve_backend.result import Err, Ok, is_ok
from verve_backend.schema.exporter import _cast
from verve_backend.schema.importer import (
    convert_verve_file_to_activity,
    sniff_verve_format,
)
from verve_backend.schema.verve_file import VerveFeature
from verve_backend.tasks import process_activity_highlights


class ActivityExportability(BaseModel):
    is_exportable: bool


class ActivityUpdate(BaseModel):
    timezone: TimeZoneName | None = None
    type_id: int | None = None
    sub_type_id: int | None = None
    meta_data: dict | None = None
    name: str | None = None
    description: str | None = None
    duration: datetime.timedelta | None = None
    moving_duration: datetime.timedelta | None = None
    distance: float | None = None


router = APIRouter(prefix="/activity", tags=[Tag.ACTIVITY])

logger = structlog.getLogger(__name__)


@router.get("/{id}", response_model=ActivityDetailPublic)
def read_activity(user_session: UserSession, id: uuid.UUID) -> Any:
    _, session = user_session
    activity = session.get(Activity, id)
    if not activity:
        raise HTTPException(status_code=404, detail="Activity not found")

    return activity


@router.patch("/{id}", response_model=ActivityDetailPublic)
def update_activity(
    user_session: UserSession,
    id: uuid.UUID,
    data: ActivityUpdate,
    timezone_name: TimeZoneName | None = None,
) -> Any:
    user_id, session = user_session

    activity = session.get(Activity, id)
    if not activity:
        raise HTTPException(status_code=404, detail="Activity not found")

    update_data = data.model_dump(exclude_unset=True)
    if "timezone" in update_data and update_data["timezone"] is None:
        raise HTTPException(
            status_code=HTTP_400_BAD_REQUEST, detail="timezone cannot be set to null"
        )

    if "type_id" in update_data:
        if update_data["type_id"] is None:
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST, detail="type_id cannot be set to null"
            )
        # Check that both fit together
        if "sub_type_id" in update_data and update_data["sub_type_id"] is not None:
            validate_sub_type_id(
                session,
                ActivitySubType,
                update_data["type_id"],
                update_data["sub_type_id"],
            )
        if "sub_type_id" not in update_data and activity.sub_type_id is not None:
            # Check that the current sub_type fits to the new type
            validate_sub_type_id(
                session, ActivitySubType, update_data["type_id"], activity.sub_type_id
            )

        # Check that the new type_id works with the activity distance
        check_distance_requirement(
            session=session,
            type_id=update_data["type_id"],
            distance=activity.distance,
        )
    # Check that ne new sub_id matches the current type_id
    if (
        "type_id" not in update_data
        and "sub_type_id" in update_data
        and update_data["sub_type_id"] is not None
    ):
        validate_sub_type_id(
            session, ActivitySubType, activity.type_id, update_data["sub_type_id"]
        )
    if "meta_data" in update_data and update_data["meta_data"] is None:
        raise HTTPException(
            status_code=HTTP_400_BAD_REQUEST, detail="meta_data cannot be set to null"
        )
    metadata = update_data.get("meta_data")
    if metadata is not None and metadata.get("target") == "SwimmingMetaData":
        effective_timezone = timezone_name or data.timezone or activity.timezone
        timezone = (
            ZoneInfo(effective_timezone)
            if effective_timezone is not None
            else get_user_timezone(session, uuid.UUID(user_id))
        )
        try:
            update_data["meta_data"] = validate_swimming_meta_data(
                metadata, timezone
            ).model_dump(mode="json", exclude_unset=True)
        except ValueError as e:
            raise HTTPException(
                status_code=HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid swimming metadata",
            ) from e
    if "duration" in update_data and update_data["duration"] is None:
        raise HTTPException(
            status_code=HTTP_400_BAD_REQUEST, detail="duration cannot be set to null"
        )
    for field, value in update_data.items():
        setattr(activity, field, value)

    try:
        session.commit()
    except IntegrityError as e:
        raise HTTPException(status_code=HTTP_400_BAD_REQUEST, detail=str(e)) from e
    session.refresh(activity)
    return activity


@router.delete(
    "/{id}",
    status_code=HTTP_204_NO_CONTENT,
)
async def delete_activity(
    user_session: UserSession,
    obj_store_client: ObjectStoreClient,
    id: uuid.UUID,
) -> None:
    _, session = user_session

    activity = session.get(Activity, id)
    if not activity:
        raise HTTPException(status_code=404, detail="Activity not found")

    track_point_count_stmt = (
        select(func.count())
        .select_from(TrackPoint)
        .where(TrackPoint.activity_id == activity.id)
    )
    track_point_count = session.exec(track_point_count_stmt).one()
    if track_point_count > 0:
        track_point_del_stmt = delete(TrackPoint).where(
            col(TrackPoint.activity_id) == activity.id
        )

        try:
            session.exec(track_point_del_stmt)
        except Exception as e:
            raise HTTPException(
                status_code=HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Could not delete activity track points. Error: {e}",
            )

        raw_data = session.get(RawTrackData, activity.id)
        if raw_data:
            result = remove_object_from_store(obj_store_client, raw_data.store_path)
            if is_ok(result):
                session.delete(raw_data)
            else:
                session.rollback()
                raise HTTPException(
                    status_code=HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Could not delete activity raw data. "
                    f"Error code: {result.error}",
                )
    images = session.exec(select(Image).where(Image.activity_id == id)).all()
    for image in images:
        await delete_image(
            user_session=user_session,
            image_id=image.id,
            obj_store_client=obj_store_client,
        )
        try:
            session.delete(image)
        except Exception as e:
            session.rollback()
            raise HTTPException(
                status_code=HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Could not delete activity image {image.id}. Error: {e}",
            )

    try:
        session.delete(activity)
    except Exception as e:
        session.rollback()
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Could not delete activity. Error: {e}",
        )
    session.commit()


@router.get("/{id}/is_exportable", response_model=ActivityExportability)
def is_activity_exportable(
    user_session: UserSession, id: uuid.UUID
) -> ActivityExportability:
    """Check GeoJSON track prerequisites without loading or exporting the track."""
    _, session = user_session
    if session.get(Activity, id) is None:
        raise HTTPException(status_code=404, detail="Activity not found")

    segments = session.exec(
        select(
            func.count(),
            func.count(TrackPoint.geography),
            func.count(col(TrackPoint.elevation)),
            func.count(col(TrackPoint.time)),
        )
        .where(TrackPoint.activity_id == id)
        .group_by(col(TrackPoint.segment_id))
    ).all()
    return ActivityExportability(
        is_exportable=bool(segments)
        and all(
            total >= 2 and coordinates == elevations == timestamps == total
            for total, coordinates, elevations, timestamps in segments
        )
    )


@router.get(
    "/{id}/export",
    response_class=Response,
    responses={
        200: {
            "description": "Activity file download",
            "content": {
                "application/geo+json": {"schema": {"type": "string"}},
                "application/gpx+xml": {"schema": {"type": "string"}},
            },
        },
        422: {"description": "Invalid format or unsupported track data"},
    },
)
def export_activity(
    user_session: UserSession,
    id: uuid.UUID,
    output_format: Literal["geojson", "gpx"] = "geojson",
) -> Response:
    """Download the current spatial activity as Verve GeoJSON or GPX."""
    _, session = user_session

    activity = session.get(Activity, id)
    if not activity:
        raise HTTPException(status_code=404, detail="Activity not found")

    try:
        track = load_activity_track(session, id)
    except ValueError as exc:
        raise HTTPException(
            status_code=HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    if output_format == "geojson":
        if any(
            len(segment.points) < 2
            or any(p.elevation is None or p.time is None for p in segment.points)
            for segment in track.track.segments
        ):
            raise HTTPException(
                status_code=HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Verve GeoJSON requires at least two points per segment, "
                "each with an elevation and timestamp",
            )
        data = _cast(session, id).to_json()
        media_type = "application/geo+json"
        extension = "json"
    else:
        track.track.name = activity.name
        data = track.get_xml()
        media_type = "application/gpx+xml"
        extension = "gpx"

    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="activity-{id}.{extension}"'
        },
    )


@router.get(
    "/{id}/locations", response_model=ListResponse[LocationPublic], tags=[Tag.LOCATION]
)
async def get_locations_for_activity(
    user_session: UserSession,
    id: uuid.UUID,
) -> Any:
    _, session = user_session

    activity = session.get(Activity, id)
    if not activity:
        raise HTTPException(status_code=404, detail="Activity not found")

    response_data = []

    location_ids = crud.get_activity_locations(
        session, activity.id, settings.LOCATION_MATCH_RADIUS_METERS
    )
    for _id in location_ids:
        location = session.get(Location, _id)
        assert location is not None

        response_data.append(to_public_location(location))

    return ListResponse(data=response_data)


@router.patch("/{id}/add_location", tags=[Tag.LOCATION])
async def add_locations_to_activity(
    user_session: UserSession,
    id: uuid.UUID,
    location_id: uuid.UUID,
) -> Any:
    _, session = user_session

    activity = session.get(Activity, id)
    if not activity:
        raise HTTPException(status_code=HTTP_404_NOT_FOUND, detail="Activity not found")

    location = session.get(Location, location_id)
    if not location:
        raise HTTPException(status_code=HTTP_404_NOT_FOUND, detail="Location not found")

    activity.locations.append(location)
    session.commit()

    return {"detail": "Location added to activity"}


@router.patch("/{id}/add_tag", tags=[Tag.TAGGING], status_code=HTTP_204_NO_CONTENT)
async def add_tag_to_activity(
    user_session: UserSession,
    id: uuid.UUID,
    tag_id: int,
) -> None:
    _, session = user_session
    activity = session.get(Activity, id)
    if not activity:
        raise HTTPException(status_code=HTTP_404_NOT_FOUND, detail="Activity not found")

    tag = session.get(ActivityTag, tag_id)
    if not tag:
        raise HTTPException(status_code=HTTP_404_NOT_FOUND, detail="Tag not found")

    activity.tags.append(tag)
    session.add(activity)
    session.commit()


@router.delete(
    "/{id}/locations/{location_id}",
    tags=[Tag.LOCATION],
    status_code=HTTP_204_NO_CONTENT,
)
async def delete_location_from_activity(
    user_session: UserSession,
    id: uuid.UUID,
    location_id: uuid.UUID,
) -> None:
    _, session = user_session

    activity = session.get(Activity, id)
    if not activity:
        raise HTTPException(status_code=HTTP_404_NOT_FOUND, detail="Activity not found")

    location = session.get(Location, location_id)
    if not location:
        raise HTTPException(status_code=HTTP_404_NOT_FOUND, detail="Location not found")

    if location not in activity.locations:
        raise HTTPException(
            status_code=HTTP_400_BAD_REQUEST,
            detail="Location not associated with activity",
        )
    activity.locations.remove(location)
    session.commit()

    return


@router.delete(
    "/{id}/tag/{tag_id}", tags=[Tag.TAGGING], status_code=HTTP_204_NO_CONTENT
)
async def delete_tag_from_activity(
    user_session: UserSession, id: uuid.UUID, tag_id: int
) -> None:
    _, session = user_session

    activity = session.get(Activity, id)
    if not activity:
        raise HTTPException(status_code=HTTP_404_NOT_FOUND, detail="Activity not found")

    tag = session.get(ActivityTag, tag_id)
    if not tag:
        raise HTTPException(status_code=HTTP_404_NOT_FOUND, detail="Tag not found")

    if tag not in activity.tags:
        raise HTTPException(
            status_code=HTTP_400_BAD_REQUEST, detail="Tag not associated with activity"
        )
    activity.tags.remove(tag)
    session.commit()

    return


@router.get("/", response_model=ActivitiesPublic)
def get_activities(
    user_session: UserSession,
    limit: int = 100,
    offset: int | None = None,
    year: Annotated[int | None, Query(ge=2000)] = None,
    month: Annotated[int | None, Query(ge=1, lt=13)] = None,
    type_id: int | None = None,
    sub_type_id: int | None = None,
    tag_id: int | None = None,
    category_id: int | None = None,
) -> Any:
    user_id, session = user_session

    if type_id is None and sub_type_id is not None:
        raise HTTPException(
            status_code=HTTP_400_BAD_REQUEST,
            detail="Sub Activity Type must be set together with Activity Type",
        )
    if tag_id is not None and category_id is not None:
        raise HTTPException(
            status_code=HTTP_400_BAD_REQUEST,
            detail="Tag and Tag Category cannot be set together",
        )
    if type_id is not None and sub_type_id is not None:
        validate_sub_type_id(session, ActivitySubType, type_id, sub_type_id)

    if year is None and month is not None:
        raise HTTPException(
            status_code=HTTP_400_BAD_REQUEST,
            detail="Year must be set when month is set",
        )

    stmt = select(Activity).limit(limit).order_by(Activity.start.desc())  # type: ignore
    if offset is not None:
        stmt = stmt.offset(offset)
    if year is not None:
        start_at, end_at = get_local_period_utc_bounds(
            year, month, get_user_timezone(session, uuid.UUID(user_id))
        )
        stmt = stmt.where(col(Activity.start) >= start_at, col(Activity.start) < end_at)

    if type_id is not None:
        stmt = stmt.where(Activity.type_id == type_id)
        if sub_type_id is not None:
            stmt = stmt.where(Activity.sub_type_id == sub_type_id)
    if tag_id is not None or category_id is not None:
        stmt = (
            stmt.join(
                ActivityTagLink,
                col(Activity.id) == col(ActivityTagLink.activity_id),
            )
            .join(ActivityTag, col(ActivityTagLink.tag_id) == col(ActivityTag.id))
            .join(
                ActivityTagCategory,
                col(ActivityTag.category_id) == col(ActivityTagCategory.id),
            )
        )
        if tag_id is not None:
            stmt = stmt.where(ActivityTag.id == tag_id)
        else:
            stmt = stmt.where(ActivityTagCategory.id == category_id)

    activities = session.exec(stmt).all()
    _data = [ActivityPublic.model_validate(a) for a in activities]

    return ActivitiesPublic(
        data=_data,
        count=len(_data),
    )


@router.post("/", response_model=ActivityDetailPublic)
def create_activity(
    *,
    user_session: UserSession,
    locale: LocaleQuery | None = None,
    data: ActivityCreate,
    add_default_equipment: bool = False,
    timezone_name: TimeZoneName | None = None,
) -> Any:
    user_id, session = user_session
    user = session.get(User, user_id)
    assert user is not None
    if locale is None:
        settings = session.get(UserSettings, user_id)
        assert settings is not None
        locale = settings.locale

    check_distance_requirement(
        session=session, type_id=data.type_id, distance=data.distance
    )
    timezone = (
        ZoneInfo(timezone_name)
        if timezone_name is not None
        else get_user_timezone(session, user.id)
    )

    result = crud.create_activity(
        session=session,
        create=data,
        user=user,  # type: ignore
        locale=locale,
        timezone=timezone,
    )
    match result:
        case Ok(_activity):
            activity = _activity
        case Err(error_id):
            raise HTTPException(
                status_code=HTTP_400_BAD_REQUEST,
                detail="Received invilaid meta_data for activity. "
                f"Error code: {error_id}",
            )

    if add_default_equipment:
        match crud.get_default_equipment_set(
            session=session,
            user_id=user.id,
            activity_type_id=data.type_id,
            activity_sub_type_id=data.sub_type_id,
        ):
            case Ok(set_id):
                if set_id:
                    logger.debug("Found default equipment set %s", set_id)
                    equipment_set = session.get(EquipmentSet, set_id)
                    assert equipment_set is not None
                    activity.equipment.extend(equipment_set.items)
                    session.commit()
                    session.refresh(activity)
            case Err(err):
                raise HTTPException(
                    status_code=HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Could not retrieve default equipment. Error code: {err}",
                )

    return activity


def _import_verve_file(
    session: Session,
    obj_store_client: ObjectStoreClient,
    user_id: uuid.UUID,
    file_name: str,
    file_content: bytes,
    file_content_type: str | None,
    overwrite_type_id: int | None,
    overwrite_sub_type_id: int | None,
    timezone: ZoneInfo,
    timezone_name: str | None = None,
    locale: str | None = None,
) -> Activity:
    if not file_name.endswith(".json"):
        raise HTTPException(
            status_code=HTTP_422_UNPROCESSABLE_CONTENT,
            detail="File type not supported. Only .json files are supported.",
        )

    try:
        data = VerveFeature.model_validate_json(file_content)
    except ValueError as e:
        err_uuid = uuid.uuid4()
        logger.error("[%s] verve json parsing failed", err_uuid)
        logger.error("[%s] %s", err_uuid, e)
        raise HTTPException(
            status_code=HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Could not parse Verve JSON file. Error code {err_uuid}",
        )

    activity = convert_verve_file_to_activity(
        session=session,
        user_id=user_id,
        data=data,
        timezone=timezone,
        overwrite_type_id=overwrite_type_id,
        overwrite_sub_type_id=overwrite_sub_type_id,
        timezone_name=timezone_name,
        locale=locale,
    )

    obj_path = f"tracks/{uuid.uuid4()}"

    obj_store_client.upload_fileobj(
        BytesIO(file_content),
        Bucket=settings.BOTO3_BUCKET,
        Key=obj_path,
        ExtraArgs={
            "ContentType": file_content_type,  # Preserve the MIME type
            "Metadata": {
                "original_filename": file_name,
                "uploaded_by": str(user_id),
                "activity_id": str(activity.id),
                "file_type": "json",
            },
        },
    )

    raw_data = RawTrackData(
        activity_id=activity.id,
        user_id=user_id,
        store_path=obj_path,
    )
    session.add(raw_data)
    session.commit()

    return activity


@router.post("/auto/", response_model=ActivityDetailPublic)
def create_auto_activity(
    *,
    user_session: UserSession,
    obj_store_client: ObjectStoreClient,
    file: UploadFile,
    type_id: int | None = None,
    sub_type_id: int | None = None,
    locale: LocaleQuery | None = None,
    add_default_equipment: bool = False,
    timezone_name: TimeZoneName | None = None,
) -> Any:
    _user_id, session = user_session
    user_id = uuid.UUID(_user_id)

    settings = session.get(UserSettings, user_id)
    assert settings
    timezone = ZoneInfo(timezone_name or settings.timezone)

    file_name = file.filename
    assert file_name is not None
    file_content = file.file.read()
    file_content_type = file.content_type

    check_and_raise_primary_key(session, ActivityType, type_id)
    check_and_raise_primary_key(session, ActivitySubType, sub_type_id)
    if type_id is None and sub_type_id is not None:
        raise HTTPException(
            status_code=HTTP_400_BAD_REQUEST,
            detail="Sub Activity must be set together with Activity",
        )
    if type_id is not None and sub_type_id is not None:
        validate_sub_type_id(session, ActivitySubType, type_id, sub_type_id)

    if file_name.endswith(".json") and sniff_verve_format(
        json.loads(file_content.decode("utf-8"))
    ):
        logger.info("Identified verve file")
        activity = _import_verve_file(
            session=session,
            obj_store_client=obj_store_client,
            user_id=user_id,
            file_name=file_name,
            file_content=file_content,
            file_content_type=file_content_type,
            overwrite_type_id=type_id,
            overwrite_sub_type_id=sub_type_id,
            timezone=timezone,
            timezone_name=timezone_name,
            locale=locale or settings.locale,
        )
    else:
        logger.info("Identified standalone track data")
        parsed = parse_track(
            file_name=file_name,
            file_content=file_content,
            fallback_timezone=ZoneInfo(settings.timezone),
            timezone_name=timezone_name,
        )
        timezone = parsed.timezone

        _type_id = settings.default_type_id if type_id is None else type_id
        # Use the default sub_type if the type is not passed. otherwise the sub_type is
        # passed as well or None
        _sub_type_id = settings.defautl_sub_type_id if type_id is None else sub_type_id
        activity = Activity(
            user_id=user_id,
            timezone=timezone.key,
            start=datetime.datetime.now(datetime.UTC),
            created_at=datetime.datetime.now(datetime.UTC),
            duration=datetime.timedelta(seconds=1),
            distance=1,
            type_id=_type_id,
            sub_type_id=_sub_type_id,
            name="placeholder",
        )

        session.add(activity)
        session.commit()
        session.refresh(activity)

        if add_default_equipment:
            match crud.get_default_equipment_set(
                session=session,
                user_id=user_id,
                activity_type_id=_type_id,
                activity_sub_type_id=_sub_type_id,
            ):
                case Ok(set_id):
                    if set_id:
                        logger.debug("Found default equipment set %s", set_id)
                        equipment_set = session.get(EquipmentSet, set_id)
                        assert equipment_set is not None
                        activity.equipment.extend(equipment_set.items)
                        session.commit()
                        session.refresh(activity)
                case Err(err):
                    raise HTTPException(
                        status_code=HTTP_500_INTERNAL_SERVER_ERROR,
                        detail="Could not retrieve default equipment. "
                        f"Error code: {err}",
                    )

        activity_type = session.get(ActivityType, activity.type_id)
        assert activity_type is not None
        track, _ = add_track(
            activity_id=activity.id,
            user_id=user_id,
            session=session,
            obj_store_client=obj_store_client,
            file_name=file_name,
            file_content=file_content,
            file_content_type=file_content_type,
            parsed=parsed,
        )

        update_activity_with_track(activity=activity, track=track)

        first_point_time = track.track.segments[0].points[0].time
        assert first_point_time is not None
        activity_sub_type = (
            session.get(ActivitySubType, activity.sub_type_id)
            if activity.sub_type_id is not None
            else None
        )
        activity.name = get_activity_name(
            activity_type.name,
            first_point_time.astimezone(timezone),
            locale or settings.locale,
            activity_sub_type=(
                activity_sub_type.name
                if activity_sub_type is not None
                and activity_sub_type.type_id == activity_type.id
                else None
            ),
        )
        session.add(activity)
        session.commit()
        session.refresh(activity)

        session.commit()

    process_activity_highlights.delay(activity_id=activity.id, user_id=user_id)

    return activity


@router.post("/import/", response_model=ActivityDetailPublic)
def import_verve_file(
    *,
    user_session: UserSession,
    obj_store_client: ObjectStoreClient,
    file: UploadFile,
    timezone_name: TimeZoneName | None = None,
) -> Any:
    _user_id, session = user_session
    user_id = uuid.UUID(_user_id)
    timezone = (
        ZoneInfo(timezone_name)
        if timezone_name is not None
        else get_user_timezone(session, user_id)
    )

    file_name = file.filename
    assert file_name is not None
    file_content = file.file.read()
    file_content_type = file.content_type

    activity = _import_verve_file(
        session=session,
        obj_store_client=obj_store_client,
        user_id=user_id,
        file_name=file_name,
        file_content=file_content,
        file_content_type=file_content_type,
        overwrite_type_id=None,
        overwrite_sub_type_id=None,
        timezone=timezone,
        timezone_name=timezone_name,
    )

    process_activity_highlights.delay(activity_id=activity.id, user_id=user_id)

    return activity
