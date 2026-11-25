import { PageHeader } from "@/components/common/PageHeader";
import { ConsultationsPanel } from "./ConsultationsPanel";

/** Viewers' messages (SRS FR1.25, CI-9): on the administrator's home, menu and bell since the owner's feedback of 25 November. */
export default function MessagesPage() {
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Administration" title="Messages"
        description="What prospective clients asked, the open ones first, with how to reach them. Marking one handled changes nothing else." />
      <ConsultationsPanel />
    </div>
  );
}
