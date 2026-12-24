import { Suspense } from "react";

import { serverApi } from "@/api/server";
import { Ask } from "@/components/ask";

const SAMPLE_QUESTIONS = [
  "What happens if I return a library book late?",
  "What is the penalty for stealing a library book?",
  "How long can I keep a library book?",
];

export default function Home() {
  return (
    <main className="mx-auto w-full max-w-2xl space-y-8 px-4 py-12">
      <header>
        <h1 className="text-2xl font-semibold">Pramaan</h1>
        <p>Answers about Indian law, with every quote checked against the statute.</p>
      </header>
      <Suspense fallback={<p>Loading…</p>}>
        <Contents />
      </Suspense>
    </main>
  );
}

async function Contents() {
  const api = await serverApi();
  const [{ data: stats }, { data: acts }] = await Promise.all([
    api.GET("/api/v1/stats"),
    api.GET("/api/v1/acts"),
  ]);
  if (!stats || !acts) throw new Error("The API did not return its list of Acts.");

  const isSample = stats.data === "sample";
  return (
    <>
      {isSample && (
        <p role="note" className="rounded border p-3 text-sm">
          Sample data. The Acts and answers below are invented, to show how the product will work.
        </p>
      )}
      <Ask examples={isSample ? SAMPLE_QUESTIONS : []} />
      <section>
        <h2 className="font-semibold">Acts ({stats.acts})</h2>
        <ul>
          {acts.map((act) => (
            <li key={act.id}>
              {act.title}, {act.units} provisions{act.status === "repealed" && " (repealed)"}
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
