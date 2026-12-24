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

**Repealed Acts.** We compared the list with India Code's 4,634 repealed Acts, and with the repeal
sections of the Acts we hold. One Act listed as in force had been repealed, the State-Associated
Banks (Miscellaneous Provisions) Act, 1962, so we mark it as repealed. The Telegraph Act, the
Wireless Telegraphy Act and the Indian Nursing Council Act stay in force here: newer Acts provide
for their repeal, but we found no notice that the repeal has started.

**What is missing**

- 30 Acts on India Code's list. Most are from the 1800s and have no contents list to check
  against. For four, India Code has filed another Act's PDF.
- Both income tax laws. The 2025 Act was not on the list when we read it, and the list no longer
  has the 1961 Act, which the 2025 Act repealed.
- Amendments made by a State to a central Act. They are left out on purpose.
- Order VII, rules 3 to 10, of the Civil Procedure Code, and section 17 of the Environment
  (Protection) Act. The official PDFs leave them out.
- The layout of tables in schedules. Their words are there, read row by row, so columns can mix.

**Limit.** The Constitution is as printed on 10 September 2026. Other Acts are as current as India
Code's PDF was in December 2026.
