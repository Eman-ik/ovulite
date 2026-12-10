import { useEffect, useRef, useState, type FormEvent } from "react";
import api from "@/lib/api";
import { apiErrorMessage } from "@/lib/useApiQuery";

const field = "mt-1 block h-11 w-full rounded-2xl border border-white/80 bg-white/80 px-4 text-[15px] text-[#0F1B24] placeholder:text-[#596070]";

const EMPTY = { name: "", email: "", phone: "", farm: "", city: "", animals: "", animal_count: "", breed: "", service: "",
  pregnancies_wanted: "", message: "", website: "" };

/**
 * A visitor's question to the programme, with no account (SRS FR1.25; DEC-150). It reaches the administrators' Messages
 * as a lead (owner, 10 December; DEC-171): name, email, phone and farm are required; where the farm is, the animals kept,
 * the breed and the service wanted and how many pregnancies help before the call. An administrator makes a client from it
 * or deletes it. The hidden field is for automatic senders, which fill every field.
 */
export function AskForm() {
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);
  const box = useRef<HTMLElement>(null);
  const sending = useRef(false);  // a second press in the same moment sends nothing (REL-9)
  const set = (key: keyof typeof EMPTY) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [key]: e.target.value }));
  // No animals yet means none: the count is 0 and closed (DEC-178).
  const setAnimals = (e: { target: { value: string } }) => setForm((f) => ({ ...f, animals: e.target.value,
    animal_count: e.target.value === "None" ? "0" : f.animals === "None" ? "" : f.animal_count }));
  const [breeds, setBreeds] = useState<string[]>([]);
  // More than one breed may be wanted (owner, 10 December 2026, DEC-178): up to three, kept as one line.
  const MAX_BREEDS = 3;
  const chosen = form.breed ? form.breed.split(", ").filter(Boolean) : [];
  const toggleBreed = (b: string) => setForm((f) => {
    const now = f.breed ? f.breed.split(", ").filter(Boolean) : [];
    const next = b === "Not sure" ? (now.includes(b) ? [] : [b])
      : now.includes(b) ? now.filter((x) => x !== b) : [...now.filter((x) => x !== "Not sure"), b].slice(0, MAX_BREEDS);
    return { ...f, breed: next.join(", ") };
  });
  useEffect(() => {
    if (window.location.hash === "#ask") box.current?.scrollIntoView({ block: "start" });
    // The breed list's names (DEC-178); with none, the choice still offers "Not sure".
    api.get<string[]>("/public/breeds").then((r) => setBreeds(Array.isArray(r.data) ? r.data : [])).catch(() => setBreeds([]));
  }, []);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (sending.current) return;
    sending.current = true;
    setBusy(true);
    setError("");
    try {
      const count = (v: string) => (v.trim() ? Number(v) : null);
      await api.post("/public/inquiries", {
        ...form, animals: form.animals || null, service: form.service || null,
        animal_count: count(form.animal_count), pregnancies_wanted: count(form.pregnancies_wanted),
      });
      setSent(true);
      setForm(EMPTY);
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      sending.current = false;
      setBusy(false);
    }
  };

  return (
    <section id="ask" ref={box} aria-label="Ask us" className="rounded-3xl border border-white/70 bg-white/70 p-6 shadow-[0_18px_40px_-24px_rgba(46,54,69,0.45)]">
      <h2 className="text-[24px] font-medium tracking-tight text-[#2E3645]">Ask us</h2>
      <p className="mt-1 max-w-[680px] text-[15px] text-[#3F4758]">
        Write your question. You need no account: we answer by WhatsApp or email.
      </p>
      {sent ? (
        <p role="status" data-ask-sent className="mt-5 rounded-2xl bg-white/80 p-4 text-[15px] text-[#2E3645]">
          Thank you. Your message reached us, and we will contact you by WhatsApp or email.{" "}
          <button type="button" className="font-semibold underline underline-offset-4" onClick={() => setSent(false)}>Write another</button>
        </p>
      ) : (
        <form onSubmit={submit} className="mt-5 grid gap-4 sm:grid-cols-2" data-ask-form>
          <label className="text-sm text-[#2E3645]">Your name <span aria-hidden className="text-[#9d3730]">*</span>
            <input id="ask_name" required minLength={2} maxLength={120} autoComplete="name" value={form.name} onChange={set("name")} className={field} />
          </label>
          <label className="text-sm text-[#2E3645]">Email <span aria-hidden className="text-[#9d3730]">*</span>
            <input id="ask_email" type="email" required maxLength={200} autoComplete="email" value={form.email} onChange={set("email")} className={field} />
          </label>
          <label className="text-sm text-[#2E3645]">Phone or WhatsApp number <span aria-hidden className="text-[#9d3730]">*</span>
            <input id="ask_phone" type="tel" required maxLength={25} autoComplete="tel" placeholder="0300-1234567 or +92 300 1234567" value={form.phone} onChange={set("phone")} className={field} />
          </label>
          <label className="text-sm text-[#2E3645]">Farm name <span aria-hidden className="text-[#9d3730]">*</span>
            <input id="ask_farm" required minLength={2} maxLength={120} autoComplete="organization" value={form.farm} onChange={set("farm")} className={field} />
          </label>
          <label className="text-sm text-[#2E3645]">City or area
            <input id="ask_city" maxLength={80} autoComplete="address-level2" value={form.city} onChange={set("city")} className={field} />
          </label>
          <label className="text-sm text-[#2E3645]">Animals you have
            <select id="ask_animals" value={form.animals} onChange={setAnimals} className={field}>
              <option value="">Choose</option>
              <option value="Recipients">Recipient cows</option>
              <option value="Donors">Donor cows</option>
              <option value="Both">Both</option>
              <option value="None">None yet</option>
            </select>
          </label>
          <label className="text-sm text-[#2E3645]">About how many animals
            <input id="ask_animal_count" type="number" min={0} max={100000} step={1} inputMode="numeric" value={form.animal_count} onChange={set("animal_count")} className={field}
              disabled={form.animals === "None"} aria-describedby={form.animals === "None" ? "ask_none_yet" : undefined} />
            {form.animals === "None" && <span id="ask_none_yet" className="mt-1 block text-xs text-[#3F4758]">None yet: 0 animals</span>}
          </label>
          <fieldset className="text-sm text-[#2E3645] sm:col-span-2" id="ask_breed">
            <legend>Breeds you want <span className="text-[#3F4758]">(up to {MAX_BREEDS})</span></legend>
            <div className="mt-1 flex flex-wrap gap-2">
              {[...breeds, "Not sure"].map((b) => {
                const on = chosen.includes(b);
                return (
                  <label key={b} className={`cursor-pointer rounded-full border px-3 py-1.5 text-[13px] ${on ? "border-[#2E3645] bg-[#2E3645] text-white" : "border-white/80 bg-white/80 text-[#0F1B24]"}`}>
                    <input type="checkbox" className="sr-only" checked={on} onChange={() => toggleBreed(b)}
                      disabled={!on && b !== "Not sure" && chosen.filter((x) => x !== "Not sure").length >= MAX_BREEDS} data-breed={b} />
                    {b === "Not sure" ? "Not sure yet" : b}
                  </label>
                );
              })}
            </div>
          </fieldset>
          <label className="text-sm text-[#2E3645]">Service
            <select id="ask_service" value={form.service} onChange={set("service")} className={field}>
              <option value="">Choose</option>
              <option value="Embryo transfer">Embryo transfer</option>
              <option value="IVF">IVF (embryos from your donors)</option>
              <option value="Insemination">Artificial insemination</option>
              <option value="Not sure">Not sure yet</option>
            </select>
          </label>
          <label className="text-sm text-[#2E3645]">Pregnancies you want
            <input id="ask_pregnancies" type="number" min={1} max={10000} step={1} inputMode="numeric" value={form.pregnancies_wanted} onChange={set("pregnancies_wanted")} className={field} />
          </label>
          <div className="hidden" aria-hidden>
            <label>Website<input tabIndex={-1} autoComplete="off" value={form.website} onChange={set("website")} /></label>
          </div>
          <label className="text-sm text-[#2E3645] sm:col-span-2">Your question or note <span aria-hidden className="text-[#9d3730]">*</span>
            <textarea id="ask_message" required minLength={5} maxLength={2000} rows={4} value={form.message} onChange={set("message")}
              className="mt-1 block w-full rounded-2xl border border-white/80 bg-white/80 px-4 py-3 text-[15px] text-[#0F1B24]" />
          </label>
          <div className="flex flex-wrap items-center gap-4 sm:col-span-2">
            <button type="submit" disabled={busy} className="rounded-full bg-[#2E3645] px-7 py-3 text-sm font-semibold text-[#EAF1F1] disabled:opacity-60">
              {busy ? "Sending…" : "Send"}
            </button>
            <p className="text-xs text-[#3F4758]">We keep what you write here to answer you, and show it to nobody else.</p>
          </div>
          {error && <p role="alert" className="text-sm text-[#9d3730] sm:col-span-2">{error}</p>}
        </form>
      )}
    </section>
  );
}
