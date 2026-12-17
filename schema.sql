CREATE TABLE IF NOT EXISTS review_event (
    event_id text PRIMARY KEY CHECK (event_id ~ '^SIM-[0-9]{1,12}$'),
    reason text NOT NULL CHECK (reason IN
        ('human_validation_required', 'missing_fields', 'source_mismatch', 'extraction_failed')),
    loaded_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE OR REPLACE VIEW daily_review AS
SELECT (loaded_at AT TIME ZONE 'UTC')::date AS load_day, reason, count(*) AS events
FROM review_event
GROUP BY 1, 2;
