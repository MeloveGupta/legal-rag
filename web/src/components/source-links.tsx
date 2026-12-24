import { pdfHref, type ProvisionPage } from "@/lib/law";

const DATE = new Intl.DateTimeFormat("en-IN", { dateStyle: "long", timeZone: "UTC" });

/** Where the text came from: the publisher, the exact PDF page and the day it was downloaded. */
export function SourceLinks({ page }: { page: ProvisionPage }) {
  const { source, provision } = page;
  return (
    <p className="text-[0.9375rem] text-muted">
      <a className="link" href={pdfHref(source.url, provision.pdf_page)}>
        PDF page {provision.pdf_page}
      </a>
      , {source.publisher}. Downloaded {DATE.format(new Date(source.retrieved_on))}.
    </p>
  );
}
