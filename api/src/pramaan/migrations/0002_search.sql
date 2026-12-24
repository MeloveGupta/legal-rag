-- What search looks through: each section, cut into passages of similar length.
create table passages (
    unit_id text not null references provisions (id) on delete cascade,
    position integer not null,
    act_id text not null references acts (id) on delete cascade,
    label text not null,
    heading text,
    body text not null,
    words tsvector not null generated always as (
        setweight(to_tsvector('english', coalesce(heading, '')), 'A')
        || setweight(to_tsvector('english', body), 'B')
    ) stored,
    primary key (unit_id, position)
);

create index passages_words on passages using gin (words);
create index passages_act on passages (act_id);
create index provisions_number on provisions (act_id, lower(number));

-- How many passages each word appears in, so that rare words count for more.
create table words (
    word text primary key,
    passages integer not null
);
