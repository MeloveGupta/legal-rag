# 9. The Acts come from India Code's PDFs

**Decision.** `acts/` holds 824 central Acts and the Constitution as JSON, built by
`pramaan.corpus` from the PDFs on [India Code](https://indiacode.gov.in), the government's own
collection. Each file records its PDF, the PDF's checksum and the date it was read.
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

**What is missing**

- 30 Acts on India Code's list. Most are from the 1800s and have no contents list to check
  against. For four, India Code has filed another Act's PDF.
- The Income-tax Act, 2025, which was not on the list when we read it.
- Amendments made by a State to a central Act. They are left out on purpose.
- Order VII, rules 3 to 10, of the Civil Procedure Code, and section 17 of the Environment
  (Protection) Act. The official PDFs leave them out.
- The layout of tables in schedules. Their words are there, read row by row, so columns can mix.

**Limit.** The Constitution is as printed on 10 September 2026. Other Acts are as current as India
Code's PDF was in December 2026.
