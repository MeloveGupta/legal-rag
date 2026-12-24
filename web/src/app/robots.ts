import type { MetadataRoute } from "next";

/** Crawlers stay off the pages that answer questions, because each answer uses a daily allowance. */
export default function robots(): MetadataRoute.Robots {
  return { rules: { userAgent: "*", disallow: ["/ask", "/api/"] } };
}
