# 1. An Act is stored as a tree of provisions

**Decision.** Each chapter, section, sub-section, clause, proviso and explanation is its own
record with a stable id. A record holds only its own words. The section is the main citation, and
the page number is the one a PDF viewer shows.

**Why.** Lawyers cite sections, and a proviso can reverse the rule above it. Chunks of a fixed
size cut across both. A tree also lets a program compare the parsed sections with the Act's own
printed table of contents, so a lost section is caught before loading.

**Cost.** Parsing is harder than splitting text, and each unusual Act layout needs work.
