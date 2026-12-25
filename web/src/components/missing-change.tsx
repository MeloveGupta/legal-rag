/** A short mark beside a citation. The section itself carries the whole warning. */
export function OutOfDate() {
  return (
    <>
      {" "}
      <span className="font-semibold whitespace-nowrap text-alert">Out-of-date text</span>
    </>
  );
}

/** Says that a later Act changed this law and that the words shown here are the old ones. */
export function MissingChange({ children }: { children?: string | null }) {
  if (!children) return null;
  return (
    <p
      role="note"
      className="field-yellow my-3 max-w-2xl rounded px-4 py-3 font-sans text-base leading-snug font-normal tracking-normal"
    >
      <strong>This text is out of date.</strong> {children}
    </p>
  );
}
