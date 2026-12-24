import type { Metadata } from "next";
import { Suspense } from "react";

import { getActs } from "@/api/law";
import { ActList } from "@/components/act-list";
import { Loading, PageIntro } from "@/components/page-intro";

export const metadata: Metadata = {
  title: "Acts",
  description: "Read central Acts of India by chapter and section, with links to the official PDFs.",
};

export default function ActsPage() {
  return (
    <>
      <PageIntro title="Read the Acts" />
      <Suspense fallback={<Loading />}>
        <Acts />
      </Suspense>
    </>
  );
}

async function Acts() {
  const acts = await getActs();
  return (
    <div className="wrap">
      <ActList acts={acts.toSorted((a, b) => a.title.localeCompare(b.title, "en"))} />
    </div>
  );
}
