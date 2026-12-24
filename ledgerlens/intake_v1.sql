-- Additive migration. Existing documents and reviewer actions are never rewritten.
CREATE TABLE IF NOT EXISTS intake_runs (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    version INTEGER NOT NULL CHECK(version = 1),
    commit_id TEXT,
    config_sha TEXT NOT NULL,
    provenance TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS intake_files (
    sha TEXT PRIMARY KEY,
    format TEXT NOT NULL,
    original_path TEXT NOT NULL,
    doc INTEGER UNIQUE REFERENCES documents(id)
);
CREATE TABLE IF NOT EXISTS intake_members (
    run INTEGER NOT NULL REFERENCES intake_runs(id),
    sha TEXT NOT NULL REFERENCES intake_files(sha),
    PRIMARY KEY (run, sha)
);
CREATE TABLE IF NOT EXISTS intake_transactions (
    statement_sha TEXT NOT NULL REFERENCES intake_files(sha),
    reference TEXT NOT NULL,
    day TEXT NOT NULL,
    paise INTEGER NOT NULL CHECK(paise > 0),
    direction TEXT NOT NULL CHECK(direction IN ('debit','credit')),
    narration TEXT NOT NULL,
    PRIMARY KEY (statement_sha, reference)
);
CREATE TABLE IF NOT EXISTS intake_rejections (
    run INTEGER NOT NULL REFERENCES intake_runs(id),
    position INTEGER NOT NULL,
    code TEXT NOT NULL,
    PRIMARY KEY (run, position)
);
