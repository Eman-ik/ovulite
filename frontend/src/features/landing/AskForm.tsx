import { useEffect, useRef, useState, type FormEvent } from "react";
import api from "@/lib/api";
import { apiErrorMessage } from "@/lib/useApiQuery";

const field = "mt-1 block h-11 w-full rounded-2xl border border-white/80 bg-white/80 px-4 text-[15px] text-[#0F1B24] placeholder:text-[#596070]";

/**
 * A visitor's question to the programme, with no account (SRS FR1.25; DEC-150). It reaches the administrators' Messages;
 * they answer by WhatsApp or email. The hidden field is for automatic senders, which fill every field.
 */
export function AskForm() {
  const [form, setForm] = useState({ name: "", email: "", phone: "", message: "", website: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);
  const box = useRef<HTMLElement>(null);
  const sending = useRef(false);  // a second press in the same moment sends nothing (REL-9)
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [key]: e.target.value }));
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
      await api.post("/public/inquiries", form);
      setSent(true);
      setForm({ name: "", email: "", phone: "", message: "", website: "" });
    } catch (err) {
      setError(apiErrorMessage(err).replace(/^Value error, /, ""));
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
            <p className="text-xs text-[#3F4758]">We keep your name, email, number and question to answer you, and show them to nobody else.</p>
          </div>
          {error && <p role="alert" className="text-sm text-[#9d3730] sm:col-span-2">{error}</p>}
        </form>
      )}
    </section>
  );
}
