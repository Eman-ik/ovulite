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
  useEffect(() => {
    if (window.location.hash === "#ask") box.current?.scrollIntoView({ block: "start" });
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
            <select id="ask_animals" value={form.animals} onChange={set("animals")} className={field}>
              <option value="">Choose</option>
              <option value="Recipients">Recipient cows</option>
              <option value="Donors">Donor cows</option>
              <option value="Both">Both</option>
              <option value="None">None yet</option>
            </select>
          </label>
          <label className="text-sm text-[#2E3645]">About how many animals
            <input id="ask_animal_count" type="number" min={0} max={100000} step={1} inputMode="numeric" value={form.animal_count} onChange={set("animal_count")} className={field} />
          </label>
          <label className="text-sm text-[#2E3645]">Breed you want
            <input id="ask_breed" maxLength={80} placeholder="Sahiwal, Cholistani, Holstein…" value={form.breed} onChange={set("breed")} className={field} />
          </label>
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
