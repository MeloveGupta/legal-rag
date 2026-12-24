# 5. Development data is invented and labelled

**Decision.** Without a database, the API serves a made-up library Act marked `is_sample`, and the
site says so. With a database, it never returns a prepared answer.

**Why.** The site can be built and tested before the real Acts are loaded, and nobody can mistake
the sample for law.
