import type { ReactNode } from "react";

export function PageIntro({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="wrap pt-8 pb-8 sm:pt-12">
      <h1 className="title max-w-4xl">{title}</h1>
      {children && <div className="mt-4 max-w-2xl text-lg">{children}</div>}
    </header>
  );
}

export function Loading({ children = "Loading…" }: { children?: ReactNode }) {
  return (
    <p role="status" className="wrap py-8 text-lg text-muted">
      {children}
    </p>
  );
}
