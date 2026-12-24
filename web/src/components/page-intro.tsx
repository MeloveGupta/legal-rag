import type { ReactNode } from "react";

export function PageIntro({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="wrap flex flex-col gap-6 pt-10 pb-12 sm:pt-16">
      <h1 className="title max-w-5xl">{title}</h1>
      {children && <div className="max-w-2xl text-xl">{children}</div>}
    </header>
  );
}

export function Loading({ children = "Loading…" }: { children?: ReactNode }) {
  return (
    <p role="status" className="wrap py-10 text-xl text-muted">
      {children}
    </p>
  );
}
