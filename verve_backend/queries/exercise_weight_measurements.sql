WITH points AS (
    SELECT exercise_id, measured_at, weight AS value, 'manual' AS source,
           id AS measurement_id, NULL::uuid AS activity_id
    FROM exercise_weight_measurements
    WHERE user_id = :user_id
      AND (CAST(:exercise_id AS uuid) IS NULL OR exercise_id = CAST(:exercise_id AS uuid))
    UNION ALL
    SELECT entry.exercise_id, activity.start AS measured_at, MAX(entry.weight) AS value,
           'activity' AS source, NULL::uuid AS measurement_id, activity.id AS activity_id
    FROM activity_exercise_plan_entries AS entry
    JOIN activity_exercise_plans AS plan
      ON plan.id = entry.activity_plan_id AND plan.user_id = entry.user_id
    JOIN activities AS activity
      ON activity.id = plan.activity_id AND activity.user_id = plan.user_id
    WHERE entry.user_id = :user_id AND entry.weight IS NOT NULL
      AND (CAST(:exercise_id AS uuid) IS NULL OR entry.exercise_id = CAST(:exercise_id AS uuid))
    GROUP BY entry.exercise_id, activity.id, activity.start
), ranked AS (
    SELECT *, ROW_NUMBER() OVER (
        PARTITION BY exercise_id
        ORDER BY measured_at DESC, source DESC, COALESCE(measurement_id, activity_id) DESC
    ) AS position
    FROM points
)
SELECT exercise_id, measured_at, value, source, measurement_id, activity_id
FROM ranked
WHERE NOT :latest_only OR position = 1
ORDER BY exercise_id, measured_at, source, COALESCE(measurement_id, activity_id)
