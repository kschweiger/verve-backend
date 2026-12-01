WITH points AS (
    SELECT measurement.exercise_id, measurement.measured_at,
           measurement.weight AS value, 'manual' AS source,
           measurement.id AS measurement_id, NULL::uuid AS activity_id,
           exercise.weight_direction
    FROM exercise_weight_measurements AS measurement
    JOIN exercises AS exercise ON exercise.id = measurement.exercise_id
    WHERE measurement.user_id = :user_id
      AND (CAST(:start_at AS timestamptz) IS NULL OR measurement.measured_at >= CAST(:start_at AS timestamptz))
      AND (CAST(:end_at AS timestamptz) IS NULL OR measurement.measured_at < CAST(:end_at AS timestamptz))
    UNION ALL
    SELECT entry.exercise_id, activity.start AS measured_at,
           CASE WHEN exercise.weight_direction = 'LOWER'
                THEN MIN(entry.weight) ELSE MAX(entry.weight) END AS value,
           'activity' AS source, NULL::uuid AS measurement_id,
           activity.id AS activity_id, exercise.weight_direction
    FROM activity_exercise_plan_entries AS entry
    JOIN activity_exercise_plans AS plan
      ON plan.id = entry.activity_plan_id AND plan.user_id = entry.user_id
    JOIN activities AS activity
      ON activity.id = plan.activity_id AND activity.user_id = plan.user_id
    JOIN exercises AS exercise ON exercise.id = entry.exercise_id
    WHERE entry.user_id = :user_id AND entry.weight IS NOT NULL
      AND (CAST(:start_at AS timestamptz) IS NULL OR activity.start >= CAST(:start_at AS timestamptz))
      AND (CAST(:end_at AS timestamptz) IS NULL OR activity.start < CAST(:end_at AS timestamptz))
    GROUP BY entry.exercise_id, activity.id, activity.start, exercise.weight_direction
), ranked AS (
    SELECT *, ROW_NUMBER() OVER (
        PARTITION BY exercise_id
        ORDER BY CASE WHEN weight_direction = 'LOWER' THEN value END ASC,
                 CASE WHEN weight_direction = 'HIGHER' THEN value END DESC,
                 measured_at DESC, source DESC,
                 COALESCE(measurement_id, activity_id) DESC
    ) AS rank
    FROM points
)
SELECT exercise_id, measured_at, value, source, measurement_id, activity_id, rank
FROM ranked
WHERE rank <= 3
ORDER BY exercise_id, rank
