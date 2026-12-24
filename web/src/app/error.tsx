"use client";

export default function ErrorPage({ retry }: { error: unknown; retry: () => void }) {
  return (
    <div className="wrap py-16">
      <h1 className="title">This page did not load</h1>
      <p className="mt-5 mb-7 text-xl">
        The law database may be waking up, which takes a few seconds.
      </p>
      <button type="button" className="button" onClick={() => retry()}>
        Try again
      </button>
    </div>
  );
}
