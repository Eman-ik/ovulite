import { PageHeader } from "@/components/common/PageHeader";
import { ConsultationsPanel } from "./ConsultationsPanel";
import { InquiriesPanel } from "./InquiriesPanel";

/** Viewers' messages (SRS FR1.25, CI-9): on the administrator's home, menu and bell since the owner's feedback of 25 November. */
export default function MessagesPage() {
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Administration" title="Messages"
        description="What visitors asked on the public page, the new ones first. Answer by WhatsApp or email, then mark it handled; nothing else changes." />
      <InquiriesPanel />
      <ConsultationsPanel hideEmpty />
    </div>
  );
}
