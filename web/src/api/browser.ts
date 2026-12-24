import createClient from "openapi-fetch";

import type { paths } from "./schema";

/** The API client for the browser, where the API shares the site's address. */
export const browserApi = createClient<paths>();
