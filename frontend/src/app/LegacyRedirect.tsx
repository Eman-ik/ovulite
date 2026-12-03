import { Navigate, useLocation } from "react-router-dom";

/**
 * Every URL the app used before the restructure, mapped to where that screen
 * lives now. Patterns are tried in order; `:id` carries across.
 */
const LEGACY: Array<[RegExp, (m: RegExpExecArray) => string]> = [
  [/^\/app\/?$/, () => "/dashboard"],
  [/^\/app\/cases\/([^/]+)$/, (m) => `/transfers/${m[1]}`],
  [/^\/app\/cases$/, () => "/transfers"],
  [/^\/app\/data-entry\/new$/, () => "/transfers/new"],
  [/^\/app\/data-entry\/([^/]+)$/, (m) => `/transfers/${m[1]}/edit`],
  [/^\/app\/data-entry$/, () => "/transfers/manage"],
  [/^\/app\/predictions\/[^/]+\/decision-support$/, () => "/ai/pregnancy-prediction"],  // the planned page was removed (DEC-161)
  [/^\/app\/predictions$/, () => "/ai/pregnancy-prediction"],
  [/^\/app\/embryo-grading$/, () => "/ai/embryo-grading"],
  [/^\/app\/model-performance$/, () => "/ai/model-performance"],
  [/^\/app\/lab-qc$/, () => "/quality"],
  [/^\/app\/opu-ivf$/, () => "/lab/manage"],
  [/^\/app\/laboratory$/, () => "/lab"],
  [/^\/app\/oocyte-processing$/, () => "/lab/oocytes"],
  [/^\/app\/synchronization$/, () => "/treatments"],
  [/^\/app\/protocol-schedules$/, () => "/treatments/protocols"],
  [/^\/app\/pregnancy-diagnosis$/, () => "/pregnancy/diagnosis"],
  [/^\/app\/analytics$/, () => "/analytics"],
  [/^\/app\/research$/, () => "/analytics/research"],
  [/^\/app\/literature$/, () => "/assistant"],
  [/^\/app\/intake$/, () => "/data/import"],
  [/^\/app\/reports$/, () => "/reports"],
  [/^\/app\/admin$/, () => "/settings/users"],
];

function resolveLegacyPath(pathname: string): string | null {
  const clean = pathname.replace(/\/+$/, "") || "/";
  for (const [pattern, to] of LEGACY) {
    const m = pattern.exec(clean);
    if (m) return to(m);
  }
  return null;
}

export function LegacyRedirect() {
  const { pathname, search, hash } = useLocation();
  const target = resolveLegacyPath(pathname) ?? "/dashboard";
  return <Navigate to={`${target}${search}${hash}`} replace />;
}
