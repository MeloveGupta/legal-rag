-- Counting sections took most of the time of listing the Acts, which every search does.
alter table acts add column units integer not null default 0;

update acts set units = (
    select count(*) from provisions
    where act_id = acts.id and kind in ('preamble', 'section', 'article', 'rule', 'entry')
);
