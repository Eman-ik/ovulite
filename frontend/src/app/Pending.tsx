import { Hammer } from "lucide-react";
import { EmptyState } from "@/components/common/states";
import { PageHeader } from "@/components/common/PageHeader";

/**
 * Stand-in for a route whose screen is built in a later phase of the
 * restructure. Removed once every route has its screen.
 */
export function Pending({ title, phase }: { title: string; phase: number }) {
  return (
    <div>
      <PageHeader title={title} />
      <div className="dash-card">
        <EmptyState icon={Hammer} title="This screen is being built" description={`It arrives in phase ${phase} of the frontend restructure.`} />
      </div>
    </div>
  );
}
