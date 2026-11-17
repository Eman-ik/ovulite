/**
 * URLs for each kind of record, so every link to a record goes to the same
 * place. Donors, sires and recipients share the animal registry, but a
 * recipient's canonical page is /recipients/:id, which adds treatments and
 * evaluations to the shared profile.
 */

export type AnimalKind = "donor" | "sire" | "recipient";

export function animalPath(kind: AnimalKind, id: number | string): string {
  return kind === "recipient" ? `/recipients/${id}` : `/animals/${kind}-${id}`;
}

/** Parses "donor-12" from /animals/:id. */
export function parseAnimalId(param: string | undefined): { kind: AnimalKind; id: number } | null {
  const m = /^(donor|sire|recipient)-(\d+)$/.exec(param ?? "");
  return m ? { kind: m[1] as AnimalKind, id: Number(m[2]) } : null;
}

export const paths = {
  transfer: (id: number | string) => `/transfers/${id}`,
  transferEdit: (id: number | string) => `/transfers/${id}/edit`,
  pregnancy: (transferId: number | string) => `/pregnancy/${transferId}`,
  embryo: (id: number | string) => `/embryos/${id}`,
  opu: (id: number | string) => `/opu/${id}`,
  ivfBatch: (id: number | string) => `/lab/batches/${id}`,
  donor: (id: number | string) => animalPath("donor", id),
  sire: (id: number | string) => animalPath("sire", id),
  recipient: (id: number | string) => animalPath("recipient", id),
  /** A registered site. */
  site: (laboratoryId: number | string) => `/farms/site-${laboratoryId}`,
  /** A farm known only from the free-text farm_location on records. */
  farmLocation: (name: string) => `/farms/loc-${encodeURIComponent(name)}`,
  client: (clientId: string | number) => `/clients/${encodeURIComponent(String(clientId))}`,
  /** A client order (FR2.53, DEC-107 step 7). */
  order: (orderId: number | string) => `/orders/${orderId}`,
};

export function parseFarmId(param: string | undefined): { kind: "site"; id: number } | { kind: "location"; name: string } | null {
  if (!param) return null;
  const site = /^site-(\d+)$/.exec(param);
  if (site) return { kind: "site", id: Number(site[1]) };
  if (param.startsWith("loc-")) return { kind: "location", name: decodeURIComponent(param.slice(4)) };
  return null;
}
