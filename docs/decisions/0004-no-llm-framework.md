# 4. No LLM framework

**Decision.** The pipeline is plain typed Python. Model providers sit behind a small interface.

**Why.** The steps are few and each one is measured. A framework would hide them and add
dependencies that change often. The interface lets a backup provider take over when a free limit
is reached.
