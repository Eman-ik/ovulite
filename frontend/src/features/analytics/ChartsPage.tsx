import { PageHeader } from "@/components/common/PageHeader";
import AnalysisView from "@/components/dashboard/AnalysisView";

/** The programme's charts (they were on every dashboard until the owner's feedback of 25 November, DEC-146). */
export default function ChartsPage() {
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Analytics" title="Programme charts" description="Trends, donors, sires and protocols side by side, and the programme's charts, under the filters below." />
      <AnalysisView />
    </div>
  );
}
