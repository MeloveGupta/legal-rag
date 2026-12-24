# 3. The site and the API are one Vercel project

**Decision.** `vercel.json` defines two services, `web` and `api`, behind one address.

**Why.** It fits the free plan, keeps both parts on one deployment, and needs no
cross-origin setup.

**Cost.** Vercel Services is in beta. If it changes, the API is an ordinary FastAPI app and can
run elsewhere, with `API_URL` pointing the site at it.
