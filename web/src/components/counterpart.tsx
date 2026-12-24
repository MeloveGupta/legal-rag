import Link from "next/link";

import { lawHref, type MappingResult } from "@/lib/law";

const belongsTo = (id: string | null, unit: string) => id === unit || !!id?.startsWith(`${unit}/`);

/** What became of a section, told from the side of the one being read. */
export function Counterpart({ result, viewing }: { result: MappingResult; viewing: string }) {
  const { mapping, old, new: successor } = result;
  const fromOld = belongsTo(mapping.old_id, viewing);
  const other = fromOld ? successor : old;
  const mine = fromOld ? old : successor;
  return (
    <>
      <p>
        {mine && mine.id !== viewing && <strong>{mine.label}: </strong>}
        {mapping.relation === "dropped" && "Dropped from the new law."}
        {mapping.relation === "new" && "New. The old law had nothing like it."}
        {other && (
          <>
            {fromOld ? "Now " : "Was "}
            <Link className="link font-semibold" href={lawHref(other.id)}>
              {other.label}
            </Link>
            {mapping.relation === "same" ? ", in the same terms." : ", with changes."}
          </>
        )}
      </p>
      {mapping.note && <p className="mt-1">{mapping.note}</p>}
      <p className="mt-1">
        <a className="link text-[0.9375rem] text-muted" href={mapping.source_url}>
          Source of this match
        </a>
      </p>
    </>
  );
}
