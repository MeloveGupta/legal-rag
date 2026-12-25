# 9. The Acts come from India Code's PDFs

**Decision.** `acts/` holds 825 central Acts and the Constitution as JSON, built by
`pramaan.corpus` from the PDFs on [India Code](https://indiacode.gov.in), the government's own
collection. One Act, the Income-tax Act, 2025, is not there, so it comes from the Income Tax
Department's PDF. Each file records its PDF, the PDF's checksum and the date it was read.
`mappings/old-to-new.json` links the IPC, CrPC and Evidence Act to the laws that replaced them.

**Why PDFs.** India Code also has web text, but it is often behind the PDF by an amendment or
more. The PDF also gives the page to show a reader.

**How it is checked.** An Act is left out unless every section in its own printed contents list is
found, in order, and no others. Beyond that:

- Of 33,794 sections compared with India Code's web text, 98% were at least 90% alike. Most of the
  rest that we looked at were out of date on the web, or had State amendments mixed in. This was
  measured before the last round of fixes.
- Nearly all the words we leave out are State amendments, or rules and statements of objects
  printed after an Act.

**Repairs.** Two files hold what the code cannot work out, and both were reviewed:
`corrections.json` has slips in printed contents lists, each with its reason, and
`joined_words.json` has words that a PDF prints without a space, such as "thecheque".

**Old to new.** Section pairs come from comparison tables published by the Central Academy for
Police Training, Bhopal. We take only the numbers. Whether a pair is "same" or "changed" is decided
by comparing the two texts, because the tables were sometimes wrong about that.

**The Income-tax Act, 2025.** The Department's PDF is as amended by the Finance Act, 2026. Its site
refuses downloads by programs, so it was saved from a browser in December 2026. It has no list
of sections, so the check above is weaker here: the list is made from the bold headings in the text.
The numbers run from 1 to 536 without a gap, plus 354A. Outside tables, 99.4% of the text matches a
second program's reading of the PDF, in stretches of 60 characters, and the mismatches we looked
at were footnote marks or page breaks.

**Tables.** Much of that Act is in tables. Each is read cell by cell, and a row is written as
"2. | Any sum received | Nil.", with "||" between rows. A table inside a section is a provision of
its own, such as `s393/1/table-1`. Where a whole schedule is a table, each row is an entry, such as
`sch2/2`. Other Acts are not read this way yet.

**Repealed Acts.** We compared the list with India Code's 4,634 repealed Acts, and with the repeal
sections of the Acts we hold. One Act listed as in force had been repealed, the State-Associated
Banks (Miscellaneous Provisions) Act, 1962, so we mark it as repealed. The Telegraph Act, the
Wireless Telegraphy Act and the Indian Nursing Council Act stay in force here: newer Acts provide
for their repeal, but we found no notice that the repeal has started.

**What is missing**

- 30 Acts on India Code's list. Most are from the 1800s and have no contents list to check
  against. For four, India Code has filed another Act's PDF.
- The Income-tax Act, 1961, which India Code no longer lists because the 2025 Act repealed it.
- Changes to the Income-tax Act, 2025 after 31 March 2026. The Taxation and Other Laws
  (Amendment) Act, 2026 changed Schedules I, IV and V, and the Tribunals Reforms Act, 2026 provides
  for a new section 361(2).
- The wording of article 370 that has applied since August 2019. The Constitution's PDF still prints
  the old article, and gives the new wording in Appendix III.
- Amendments made by a State to a central Act. They are left out on purpose.
- Order VII, rules 3 to 10, of the Civil Procedure Code, and section 17 of the Environment
  (Protection) Act. The official PDFs leave them out.
- The layout of tables, except in the Income-tax Act, 2025. Their words are there, read row by row,
  so columns can mix.

Where the official text is behind the law, `missing_changes.json` says so for each provision, so that
an answer that cites it can warn the reader.

**Limit.** The Constitution is as printed on 10 September 2026. Other Acts are as current as India
Code's PDF was in December 2026.
