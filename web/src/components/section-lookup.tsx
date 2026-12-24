import Form from "next/form";

export function SectionLookup({ query, placeholder }: { query?: string; placeholder?: string }) {
  return (
    <Form action="/old-to-new" className="flex max-w-xl">
      <input
        id="section"
        name="q"
        aria-label="Act and section number"
        className="field flex-1"
        placeholder={placeholder && `For example, ${placeholder}`}
        defaultValue={query}
        maxLength={200}
        required
      />
      <button className="button shrink-0">Look up</button>
    </Form>
  );
}
