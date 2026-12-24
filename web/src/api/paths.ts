/** Fills in a path without escaping slashes, because provision ids contain them. */
export function keepSlashes(template: string, params: Record<string, unknown>) {
  return template.replace(/\{(\w+)\}/g, (_, name: string) =>
    String(params[name]).split("/").map(encodeURIComponent).join("/"),
  );
}
