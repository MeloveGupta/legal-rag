-- Answers given before, so that a repeated question costs nothing. Emptied when Acts are loaded.
create table answers (
    question text not null,
    version text not null,
    answer jsonb not null,
    created_at timestamptz not null default now(),
    primary key (question, version)
);

-- New answers per visitor and day. The visitor is a keyed hash that changes daily, never an
-- address, and rows from earlier days are deleted.
create table visits (
    day date not null,
    visitor text not null,
    questions integer not null,
    primary key (day, visitor)
);
