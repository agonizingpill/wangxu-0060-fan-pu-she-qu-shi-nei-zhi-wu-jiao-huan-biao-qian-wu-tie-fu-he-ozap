-- Reference-sheet withdrawal: samples may be recalled when their provenance is
-- no longer trustworthy (e.g. photographed after a 10:00 repotting). Each
-- sample keeps its collector and capture time so recalls can be reasoned about
-- per pot against the references that were in force at capture time.
ALTER TABLE reference_shapes
    ADD COLUMN collector text NOT NULL DEFAULT 'LEGACY',
    ADD COLUMN captured_at timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN status text NOT NULL DEFAULT 'active'
        CHECK (status IN ('active','recalled'));

-- A recall is a warehouse-level action against the morning reference sheet.
-- It does not delete readings; flagged rows keep collector, time and values.
CREATE TABLE reference_recalls (
    recall text PRIMARY KEY,
    reason text NOT NULL CHECK (length(reason) BETWEEN 3 AND 300),
    recalled_by text NOT NULL,
    recalled_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE reference_recall_rows (
    recall text NOT NULL REFERENCES reference_recalls(recall),
    ref text NOT NULL REFERENCES reference_shapes(ref),
    PRIMARY KEY (recall, ref)
);

-- Per-pot review driven from an existing label alert. A pot is either signable
-- again as a correction on clean references, or moved to retesting when its
-- growth-form class no longer holds eight clean samples (or the evidence no
-- longer supports the attested lineage). One processing record per pot+alert:
-- re-review updates the same row instead of stacking duplicates.
CREATE TABLE pot_reviews (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pot text NOT NULL REFERENCES pots(pot),
    alert text NOT NULL REFERENCES label_alerts(code),
    outcome text NOT NULL CHECK (outcome IN ('correction_signed','retest')),
    options jsonb,
    sample_hash char(64) NOT NULL,
    reference_count int NOT NULL,
    reviewed_by text NOT NULL,
    reviewed_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pot_review_one_per_alert UNIQUE (pot, alert)
);

-- Retry/backfill submissions for a pot already sent to retest never create a
-- second processing record: one row per pot, updated in place.
CREATE TABLE retest_requests (
    pot text PRIMARY KEY REFERENCES pots(pot),
    reason text NOT NULL CHECK (length(reason) BETWEEN 3 AND 300),
    requested_by text NOT NULL,
    requested_at timestamptz NOT NULL DEFAULT now()
);
