/**
 * The words on an order step's button (owner, 10 December 2026, DEC-178): what the person will do on the screen it
 * opens, which comes filled with the order's details. Shared by the order's Next step panel and the bell.
 */
export function stepAction(step: string, link: string, kind?: string): string {
  if (step === "start") return kind === "Insemination" ? "Record the insemination" : "Start OPU session";
  if (step === "ivf") return link.includes("ivf_opu=") ? "Record the IVF batch" : "Record the IVM";
  if (step === "planned") return link.includes("/bank") ? "Thaw and transfer" : "Record the transfer";
  return ({ inseminate: "Record the insemination", culture: "Open the embryo", freeze: "Open the embryo", recipients: "Find recipients",
    not_started: "Open the order", embryos: "Record the embryos", transfer: "Record the transfer", frozen: "Thaw and transfer",
    opu: "Open the order", storage: "Open the embryo bank", shortfall: "Open the order", discard: "Open the order",
    tell: "Open the order", handover: "Record the handover",
    remaining: "Open the embryo", complete: "Open the order", unconfirmed: "Open the order",
    ended: link.startsWith("/opu/") ? "Open the OPU session" : "Open the IVF batch" } as Record<string, string>)[step] ?? "Open the record";
}
