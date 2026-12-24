import type { MetadataRoute } from "next";

/** Crawlers stay off the pages that take a question. Each new answer uses a daily allowance. */
export default function robots(): MetadataRoute.Robots {
  return { rules: { userAgent: "*", disallow: ["/ask", "/search", "/api/"] } };
}
