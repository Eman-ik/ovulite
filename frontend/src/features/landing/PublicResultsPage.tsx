import { useEffect, useState } from "react";
import { usePublicVisit } from "@/lib/publicVisit";
import { Link } from "react-router-dom";
import { SilkBackdrop } from "@/components/backdrop/SilkBackdrop";
import api from "@/lib/api";
import { apiErrorDetail } from "@/lib/useApiQuery";
import { useSignupOpen } from "@/lib/publicOptions";
import { AskForm } from "./AskForm";
import { ResultsPanel, type OutsiderResults } from "./ResultsPanel";

/**
 * The programme's results for anyone, without signing in (SRS FR7.30, FR7.33, USE-14; DEC-107 step 4). Totals only,
 * from /public/results; the landing page links here and itself shows no figure.
 */
export default function PublicResultsPage() {
  usePublicVisit("results");  // SRS FR7.34: counted by page only
  const [data, setData] = useState<OutsiderResults | null>(null);
  const [error, setError] = useState("");
  const signup = useSignupOpen();

  useEffect(() => {
    let stale = false;
    api.get<OutsiderResults>("/public/results", { params: { months: 12 } })
      .then(({ data: body }) => { if (!stale) setData(body); })
      .catch((err: unknown) => { if (!stale) setError(apiErrorDetail(err) ?? "The results could not be loaded."); });
    return () => { stale = true; };
  }, []);

  return (
    <div className="relative isolate min-h-screen w-full overflow-hidden px-4 py-8">
      <SilkBackdrop />
      <div className="relative z-10 mx-auto w-full max-w-[1100px] space-y-6">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <Link to="/" className="text-lg font-semibold tracking-tight text-[#000000]">Ovulite</Link>
          <nav className="flex items-center gap-2 text-sm">
            <Link to="/login" className="rounded-full px-4 py-2 font-medium text-[#000000] hover:bg-white/60">Sign in</Link>
            {signup.open && <Link to="/signup" className="rounded-full px-4 py-2 font-medium text-[#000000] hover:bg-white/60">Request access</Link>}
            <a href="#ask" className="rounded-full bg-white/80 px-4 py-2 font-semibold text-[#000000] shadow-sm hover:bg-white">Ask us</a>
          </nav>
        </header>
        <div>
          <h1 className="text-[32px] font-medium tracking-tight text-[#2E3645]">The programme's results</h1>
          {data && !data.first_check.hidden && data.first_check.rate_pct != null && data.first_check.pregnant != null && (
            <p data-success className="mt-2 max-w-[760px] text-[20px] text-[#2E3645]">
              <strong className="font-semibold">{data.first_check.rate_pct.toFixed(1)}%</strong> of the transfers we checked were pregnant at the first check:{" "}
              {data.first_check.pregnant.toLocaleString("en-US")} of {data.first_check.with_result.toLocaleString("en-US")}.
            </p>
          )}
          <p className="mt-2 max-w-[760px] text-[15px] text-[#3F4758]">
            We take oocytes from a donor cow, fertilize and grow the embryos in the laboratory, transfer each to a recipient cow on the right day of
            her cycle, and check her for pregnancy about a month later.
          </p>
          <p className="mt-1 max-w-[760px] text-[15px] text-[#3F4758]">
            Embryo transfers and their first pregnancy checks, as the programme recorded them. Every figure is counted
            from the records; a group too small to show safely is left out.
          </p>
        </div>
        {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
        {!data && !error && <p className="text-sm text-[#3F4758]">Loading the results…</p>}
        {data && <ResultsPanel data={data} />}
        <AskForm />
      </div>
    </div>
  );
}
