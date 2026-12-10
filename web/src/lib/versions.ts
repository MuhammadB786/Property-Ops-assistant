// Groups the document list (with old versions included) so each document
// shows its current version and, underneath, the versions it replaced.
// The same title in two properties is two different documents.

export type DocLike = { id: string; title: string; version: number; is_current: boolean; property_id: string | null };

export function groupVersions<T extends DocLike>(docs: T[]): { current: T; older: T[] }[] {
  const groups = new Map<string, T[]>();
  for (const d of docs) {
    const key = `${d.title.trim().toLowerCase()}|${d.property_id ?? "company"}`;
    groups.set(key, [...(groups.get(key) ?? []), d]);
  }
  return [...groups.values()].map((list) => {
    const sorted = [...list].sort((a, b) => Number(b.is_current) - Number(a.is_current) || b.version - a.version);
    return { current: sorted[0], older: sorted.slice(1) };
  });
}
