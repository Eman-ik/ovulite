import { PageHeader } from "@/components/common/PageHeader";
import { InquiriesPanel } from "./InquiriesPanel";

/** Leads from the public page (SRS FR1.25, CI-9; DEC-171): on the administrator's home, menu and bell since the owner's feedback of
 *  25 November. Only leads are taken since 10 December: consultation requests have no screen. */
export default function MessagesPage() {
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Administration" title="Messages"
        description="Visitors who wrote on the public page, the new ones first. Call them by WhatsApp or email and mark them contacted, then make them a client (CL-n) or decline them with the reason." />
      <InquiriesPanel />
    </div>
  );
}
