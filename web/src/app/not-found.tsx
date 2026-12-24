import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Not found" };

export default function NotFound() {
  return (
    <div className="wrap py-12">
      <h1 className="title">There is nothing at this address</h1>
      <p className="mt-4 max-w-xl">
        The section number may be wrong, or the Act may not be here yet.{" "}
        <Link className="link" href="/acts">
          See every Act on the site
        </Link>
        .
      </p>
    </div>
  );
}
