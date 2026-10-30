import { Navigate, useParams } from "react-router-dom";
import { EntityLink } from "@/components/common/EntityLink";
import { PageHeader } from "@/components/common/PageHeader";
import { Panel } from "@/components/common/Panel";
import { ErrorState, LoadingSkeleton } from "@/components/common/states";
import api from "@/lib/api";
import { paths } from "@/lib/entityPaths";
import { etLabel } from "@/lib/etNumber";
import { fmtDate } from "@/lib/format";
import type { ETTransferDetail, PaginatedResponse } from "@/lib/types";
import { useApiQuery } from "@/lib/useApiQuery";

/**
 * Opens a transfer by its register ET number, as typed in search. /transfers/:id takes the database key, which is a
 * different number for imported records, so a typed ET number must be looked up, never used as the id.
 */
export default function TransferByEtNumber() {
  const { etNumber } = useParams();
  const n = Number(etNumber);
  const valid = Number.isInteger(n) && n > 0;
  const q = useApiQuery<PaginatedResponse<ETTransferDetail>>(valid ? `transfer-by-et:${n}` : null, (signal) =>
    api.get("/transfers/", { params: { et_number: n, page_size: 10 }, signal }).then((r) => r.data)
  );

  if (!valid) return <ErrorState title="This is not an ET number" />;
  if (q.error) return <ErrorState message={q.error} onRetry={q.reload} />;
  if (!q.data) return <div className="dash-card"><LoadingSkeleton rows={3} label={`Finding ET ${n}`} /></div>;
  if (q.data.items.length === 1) return <Navigate to={paths.transfer(q.data.items[0].transfer_id)} replace />;
  if (q.data.items.length === 0) return <ErrorState title={`No transfer has ET number ${n}`} />;

  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Embryo transfers" title={`${q.data.total} records share ET number ${n}`}
        description="ET numbers should be unique. These records are listed rather than one picked for you." />
      <Panel>
        <ul className="space-y-1.5 text-sm">
          {q.data.items.map((t) => (
            <li key={t.transfer_id}>
              <EntityLink to={paths.transfer(t.transfer_id)}>{etLabel(t)}</EntityLink> · {fmtDate(t.et_date)} ·{" "}
              {t.recipient_tag ?? "recipient not recorded"}
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}
