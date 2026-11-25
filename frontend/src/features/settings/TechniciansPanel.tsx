import { useState } from "react";
import api from "@/lib/api";
import { CorrectRecord } from "@/components/common/CorrectRecord";
import { Panel } from "@/components/common/Panel";
import { useAllTechnicians } from "@/lib/resources";
import { apiErrorDetail, apiErrorMessage, invalidateQueries } from "@/lib/useApiQuery";

/**
 * SRS FR2.12, FR2.13: the people the forms choose from. One who has left is retired, never deleted: the records that name them still
 * read, and no new form offers them. A renamed person's records are joined under One history.
 */
export function TechniciansPanel() {
  const people = useAllTechnicians();
  const [name, setName] = useState("");
  const [role, setRole] = useState("ET Technician");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const refresh = () => {
    invalidateQueries("list:technicians");
    people.reload();
  };
  const add = async () => {
    setBusy(true);
    setError("");
    try {
      await api.post("/technicians/", { name: name.trim(), role: role.trim() || null });
      setName("");
      refresh();
    } catch (err) {
      setError(apiErrorDetail(err) ?? apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  const list = people.data ?? [];
  const box = "mt-1 h-9 w-full rounded-xl border border-[var(--border)] bg-white px-3 text-sm";
  return (
    <Panel title="Technicians" description="The people the forms choose from (SRS FR2.12). One who has left is retired; the records that name them stay.">
      <div data-technicians>
        <ul className="grid gap-1 text-sm sm:grid-cols-2">
          {list.map((t) => (
            <li key={t.technician_id} className={t.active ? "text-[#2E3645]" : "text-[#3F4758] line-through"}>
              {t.name}{t.role ? <span className="text-xs text-[#3F4758]"> · {t.role}</span> : null}
            </li>
          ))}
        </ul>
        {people.data && list.length === 0 && <p className="text-xs text-[#3F4758]">Nobody is on this list yet.</p>}
        <CorrectRecord name="technician" title="Correct a name or role, retire or bring back"
          items={list.map((t) => ({ id: t.technician_id, label: t.active ? t.name : `${t.name} (retired)`, version: t.version, values: t }))}
          fields={[{ key: "name", label: "Name", required: true }, { key: "role", label: "Role" }, { key: "active", label: "Offered on forms", kind: "yesno", required: true }]}
          url={(id) => `/technicians/${id}`} method="put" onDone={refresh} />
        <form className="mt-3 flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); if (name.trim()) void add(); }}>
          <label className="flex-1 text-[11px] text-[#3F4758]">Name *
            <input id="technician_name" className={box} value={name} maxLength={100} onChange={(e) => setName(e.target.value)} required />
          </label>
          <label className="flex-1 text-[11px] text-[#3F4758]">Role
            <input id="technician_role" className={box} value={role} maxLength={50} onChange={(e) => setRole(e.target.value)} />
          </label>
          <button type="submit" disabled={busy || !name.trim()} className="h-9 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium hover:bg-black/[0.03]">Add</button>
        </form>
        {error && <p role="alert" className="mt-1 text-xs text-[#9d3730]">{error}</p>}
      </div>
    </Panel>
  );
}
