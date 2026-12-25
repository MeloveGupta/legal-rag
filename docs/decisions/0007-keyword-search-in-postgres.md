# 7. Keyword search runs in Postgres

**Decision.** Sections are cut into passages of up to 1,200 characters. A passage scores the
rarity of each query word it contains, times how prominent the word is there. Sections that the
question names, such as "s. 302 IPC", are looked up directly and come first, followed by their
old or new counterparts. Repealed Acts are searched only when the question names one.

**Why.** Postgres ranks by how often a word appears but ignores how rare it is, so "section" would
count as much as "gratuity". Counting rarity ourselves needs one small table and no extra service.

**Measured.** On about 50,000 passages, roughly what 860 Acts should need, a search took 10 to 40
ms on a laptop-sized machine. The text was 15 real Acts repeated, so real Acts may differ.

**Limit.** Words must match. "Drunk" does not find "under the influence of alcohol". Search by
meaning covers that, and since decision 10 keywords are only the backup.
