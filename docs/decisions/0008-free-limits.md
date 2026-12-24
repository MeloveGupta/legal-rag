# 8. Living within the free limits

**Decision.** Cloudflare Workers AI writes the answers, and Groq takes over when Cloudflare fails
or runs out. An answer is saved, so asking the same question again costs nothing, and saved
answers are cleared when the law is reloaded. One visitor gets 20 new answers a day. When every
provider is out of quota, the page lists the closest sections and says when answers return.

**Why.** Free AI answers are the tightest limit, well before storage. Without an allowance per
visitor, one person could use up the day for everyone.

**Privacy.** Visitors are counted by a keyed hash of their address that changes every day. The
address itself is never stored. Questions are saved with their answers, without the visitor.

**Open.** The first model is a starting point. The test questions will decide which one stays.
