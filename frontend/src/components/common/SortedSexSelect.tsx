/**
 * The sex semen was sorted to (SRS DR-7; FR2.54, FR3.3, FR4.31): Female or Male for sexed semen, Not sorted for
 * conventional semen. Only the choices that fit the semen type are offered; the server refuses the others.
 */
export function SortedSexSelect({ id, value, semenType, onChange, className }: {
  id?: string;
  value: string;
  semenType: string;
  onChange: (value: string) => void;
  className?: string;
}) {
  const choices = semenType === "Sexed" ? ["Female", "Male"] : semenType === "Conventional" ? ["Not sorted"] : [];
  return (
    <select id={id} className={className} value={choices.includes(value) ? value : ""} disabled={choices.length === 0}
      onChange={(e) => onChange(e.target.value)} data-sorted-sex>
      <option value="">{choices.length === 0 ? "Give the semen type first" : "Not recorded"}</option>
      {choices.map((c) => <option key={c} value={c}>{c}</option>)}
    </select>
  );
}
