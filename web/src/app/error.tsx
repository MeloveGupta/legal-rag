"use client";

export default function ErrorPage({ retry }: { error: unknown; retry: () => void }) {
  return (
    <div className="wrap py-12">
      <h1 className="title">This page did not load</h1>
      <p className="mt-4 mb-6">The law database may be waking up, which takes a few seconds.</p>
      <button type="button" className="button" onClick={() => retry()}>
        Try again
      </button>
    </div>
  );
}
