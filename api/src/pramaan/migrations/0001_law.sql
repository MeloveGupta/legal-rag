create table acts (
    id text primary key,
    title text not null,
    cite_as text not null,
    aliases text[] not null,
    act_number text,
    year integer not null,
    status text not null,
    in_force_from date,
    repealed_on date,
    source jsonb not null,
    is_sample boolean not null
);

create table provisions (
    id text primary key,
    act_id text not null references acts (id) on delete cascade,
    parent_id text references provisions (id) on delete cascade,
    position integer not null,
    kind text not null,
    number text,
    heading text,
    text text not null,
    pdf_page integer not null,
    status text not null,
    amendment_notes text[] not null,
    unique (act_id, position)
);

create index provisions_parent on provisions (parent_id);

-- No foreign keys: a mapping can be loaded before both of its Acts are.
create table mappings (
    id bigint generated always as identity primary key,
    old_id text,
    new_id text,
    relation text not null,
    note text not null,
    source_url text not null,
    check (old_id is not null or new_id is not null),
    unique nulls not distinct (old_id, new_id)
);

create index mappings_new on mappings (new_id);
