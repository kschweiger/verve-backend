from verve_backend.main import app


def test_history_paths_require_their_identifiers() -> None:
    paths = app.openapi()["paths"]
    assert "/api/v1/measurements/history" not in paths
    for path, name in (
        ("/api/v1/measurements/personal_metrics/{kind}/history", "kind"),
        ("/api/v1/measurements/exercise_weights/{exercise_id}/history", "exercise_id"),
    ):
        parameters = paths[path]["get"]["parameters"]
        assert any(
            p["name"] == name and p["in"] == "path" and p["required"]
            for p in parameters
        )


def test_measurement_openapi_requires_source_ids() -> None:
    schemas = app.openapi()["components"]["schemas"]
    for suffix in ("Point", "Record"):
        for source, required, unused in (
            ("Manual", "measurement_id", "activity_id"),
            ("Activity", "activity_id", "measurement_id"),
        ):
            schema = schemas[f"{source}Measurement{suffix}"]
            assert required in schema["required"]
            assert schema["properties"][required]["format"] == "uuid"
            assert schema["properties"][unused]["type"] == "null"
    overview = schemas["ExerciseMeasurementOverviewItem"]
    assert "exercise_id" in overview["required"]
    assert overview["properties"]["exercise_id"]["format"] == "uuid"
    assert (
        schemas["PersonalMeasurementOverviewItem"]["properties"]["exercise_id"]["type"]
        == "null"
    )
    assert (
        schemas["MeasurementHistory"]["properties"]["data"]["items"]["discriminator"][
            "propertyName"
        ]
        == "source"
    )


def test_measurement_patch_fields_are_optional_and_nonnullable() -> None:
    schemas = app.openapi()["components"]["schemas"]
    for name in ("PersonalMetricMeasurementUpdate", "ExerciseWeightMeasurementUpdate"):
        schema = schemas[name]
        assert not schema.get("required")
        for field in schema["properties"].values():
            assert field.get("type") != "null"
            assert all(
                option.get("type") != "null" for option in field.get("anyOf", [])
            )
    paths = app.openapi()["paths"]
    for resource in ("personal_metrics", "exercise_weights"):
        responses = paths[f"/api/v1/measurements/{resource}/{{measurement_id}}"][
            "patch"
        ]["responses"]
        assert "400" not in responses
        assert "422" in responses
