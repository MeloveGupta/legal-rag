import type { Metadata } from "next";
import Link from "next/link";

import { SplitPrint } from "@/components/print";

export const metadata: Metadata = { title: "Not found" };

export default function NotFound() {
  return (
    <div className="wrap flex flex-wrap items-center justify-between gap-12 py-16">
      <div>
        <h1 className="title">There is nothing at this address</h1>
        <p className="mt-5 max-w-xl text-xl">
          The section number may be wrong, or the Act may not be here yet.{" "}
          <Link className="link" href="/acts">
            See every Act on the site
          </Link>
          .
        </p>
      </div>
      <SplitPrint
        left={{ seed: 21, kind: "whorl" }}
        right={{ seed: 5, kind: "arch" }}
        className="w-72 text-ink"
      />
    </div>
  );
}
