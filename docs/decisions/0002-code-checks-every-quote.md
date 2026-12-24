# 2. Code checks every quote

**Decision.** An answer is a list of claims. Each claim names a provision and quotes it. The API
records where the quote starts and ends in the provision's text, and a claim whose quote is not
found there is dropped.

**Why.** A model can invent a convincing citation. A string comparison cannot be talked into one.

**Limit.** This proves that the quote is real, not that it supports the claim. The test questions
measure that separately.
