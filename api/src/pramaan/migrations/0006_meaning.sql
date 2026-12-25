create extension if not exists vector;

-- Vectors are kept by the text they were made from, so that loading an Act again, or changing
-- one section of it, does not spend the free allowance on text that stayed the same.
create table vectors (
    text_id uuid primary key,
    numbers halfvec(768) not null
);

-- Null until the Act is loaded again.
alter table passages add column text_id uuid;
create index passages_text on passages (text_id);

-- One bit for each number: only its sign. All of them fit in a few megabytes, so Postgres can
-- compare a question with every passage, and needs no index that finds only most of the matches.
create table signs (
    unit_id text not null,
    position integer not null,
    act_id text not null references acts (id) on delete cascade,
    text_id uuid not null,
    signs bit(768) not null,
    primary key (unit_id, position)
);
create index signs_act on signs (act_id);

-- Searching by meaning starts once nearly every passage has a vector.
create table meaning (ready boolean not null);
insert into meaning values (false);

-- What an Act was loaded from, so that an unchanged one can be skipped.
alter table acts add column loaded_from text;
