# 11. Which model writes the answers

**Decision.** On Cloudflare, Gemma 4 26B writes the answers, with its thinking turned off.

**Why.** Each model answered the same 42 tuning questions from the live library, seven of each
kind. Answers and citations count only where search had found the sections needed.

| Model on Cloudflare | Refused rightly | Answered | Cited all needed | Unusable replies | Median time |
| --- | --- | --- | --- | --- | --- |
| **Gemma 4 26B, no thinking** | **14 of 14** | 18 of 21 | 18 of 21 | **0 of 42** | 3.4 s |
| Gemma 4 26B, thinking | not scored | not scored | not scored | 25 of 42 | |
| GLM 4.7 Flash, no thinking | 9 of 14 | 21 of 21 | 20 of 21 | 0 of 42 | 2.3 s |

GLM found slightly more, but answered 5 of the 14 questions that the library cannot answer. In
three it said, fairly, that the amount is not in the Act. In one it described a judgment that is
not in the library, and cited an unrelated section for it. A missing answer is better than that.
Gemma's three misses were all about which new section replaced an old one. The Acts do not say, so
the prompt now does, from the official tables. With thinking on, Gemma ran out of time or of words.
Qwen3 30B failed on every question, and Cloudflare lists it as deprecated.

**Open.** GPT-OSS 120B on Groq, which is asked first, has answered only 5 of the 42 questions so
far, because of its daily limit. The two swap places if it turns out to be the less careful one.

**Limit.** Forty-two questions are few. A gap of one or two between models means little.
