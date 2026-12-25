# 10. Search by meaning, with keywords as the backup

**Decision.** A question is compared with every passage by meaning, using Qwen3 Embedding 0.6B on
Cloudflare. Keyword search is used only while vectors are missing or when Cloudflare fails.
Sections that the question names are still looked up directly and come first. There is no reranker.

**Why.** Three embedding models were tested on 150 tuning questions over 97 Acts. The share of
questions for which everything needed was among the first six sections:

| Search | All | Everyday words | Several sections |
| --- | --- | --- | --- |
| Keywords | 60% | 38% | 33% |
| EmbeddingGemma 2 | 77% | 64% | 67% |
| BGE-M3 | 79% | 76% | 53% |
| **Qwen3 Embedding 0.6B** | **83%** | **76%** | **73%** |
| Qwen3, mixed equally with keywords | 75% | 69% | 43% |
| Qwen3, mixed equally with keywords, reranked | 77% | 75% | 47% |

Giving keywords a smaller say, down to a tenth, still found less than meaning alone.

**Shorter vectors.** Vectors keep 768 of their 1,024 numbers, which found everything for 82% of the
questions instead of 83%. The whole library then takes about half of the 1 GB that Neon gives for
free, which leaves room to grow.

**No approximate index.** The signs of the numbers take one bit each. Postgres compares the
question's signs with those of all 69,000 passages, and scores the best 200 in full. This changed
no result in the test, and took about 30 ms on a laptop-sized machine.

**Loading.** Vectors are kept by the text they were made from, so loading an Act again costs
nothing for text that stayed the same. Making them all takes a little over one day's free
allowance, so the job stops partway and carries on when it is run again.

**Limit.** The lead of Qwen3 over BGE-M3 is about six questions, which could be chance. The test
searched a quarter of the library, so scores on all of it will be somewhat lower.
