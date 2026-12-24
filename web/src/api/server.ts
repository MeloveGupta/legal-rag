import "server-only";

import { connection } from "next/server";
import createClient from "openapi-fetch";

import type { paths } from "./schema";

/** The API client for server components. Vercel sets API_URL through the binding in vercel.json. */
export async function serverApi() {
  // API_URL does not exist during the build, so wait for a request before reading it.
  await connection();
  return createClient<paths>({ baseUrl: process.env.API_URL ?? "http://127.0.0.1:8000" });
}
