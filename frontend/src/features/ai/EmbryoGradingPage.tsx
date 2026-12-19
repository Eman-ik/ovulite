import { useCallback, useDeferredValue, useRef, useState } from "react";
import api from "@/lib/api";
import { apiErrorDetail, apiErrorStatus, useApiQuery } from "@/lib/useApiQuery";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Loader2, Microscope, Sparkles, Upload } from "lucide-react";
import Working from "@/components/common/Working";
import { InfoTip } from "@/components/common/InfoTip";
import { useControlledList } from "@/lib/resources";
import { GraderAgreement } from "./GraderAgreement";
import { useEmbryoNames } from "@/lib/embryoNames";

/**
 * Embryo grading, option A (DEC-107 step 14): a blastocyst image in, "poor" (grade 3) or "usable" (grade 1 or 2) out.
 * Every figure on this page is the installed model's own recorded test, read from the server (AIG-2); nothing here is
 * typed by hand. Before grading the page says what the model was trained and tested on (FR6.10); an answer the model
 * is unsure of says so, with how often such answers were right (FR6.4). The answer is kept beside the embryologist's
 * grade and never changes it (FR6.5, FR6.8).
 */

interface Evaluation {
  question: string;
  tested_correct: number;
  tested_n: number;
  tested_accuracy: number;
  tested_interval: [number, number];
  always_usable: number;
  beats_always_usable: boolean;
  poor_found: number;
  poor_n: number;
  usable_found: number;
  usable_n: number;
  /** SRS FR6.4: the line in use, and the one the test measured; the figure is null under another line. */
  low_confidence_below: number;
  low_confidence_measured_below?: number | null;
  low_confidence_correct: number | null;
  low_confidence_n: number | null;
  three_grade_correct: number;
  three_grade_n: number;
  three_grade_interval: [number, number];
  species: string;
  label_source: string;
  images: number;
  fitted_on: number;
  trained_at: string;
}

interface ModelInfo {
  model_type: string;
  trained: boolean;
  timestamp: string | null;
  question: string | null;
  evaluation: Evaluation | null;
}

interface AnswerProbability {
  answer: "usable" | "poor";
  label: string;
  probability: number;
}

interface GradeAnswer {
  answer: "usable" | "poor";
  answer_label: string;
  probability: number;
  probabilities: AnswerProbability[];
  low_confidence: boolean;
  model_version: string;
  evaluation: Evaluation;
  caveats: string[];
  /** SRS FR6.9 (Phase 2 step 28): the answer as it was kept, with its image, who asked and when. */
  assessment_id: number | null;
  embryo_id: number | null;
  image_id: number | null;
  image_sha256: string | null;
  assessed_by: string | null;
  assessed_at: string | null;
  /** SRS FR6.15, FR6.17, FR6.18 (Phase 7g). */
  low_confidence_reasons?: string[];
  warnings?: string[];
  review_flag_id?: number | null;
  image_metadata?: Record<string, string | number>;
  explanation?: AnswerPart[];
}

interface Heatmap { heatmap_image_base64: string; note: string; strongest: number }

/** Why this answer (owner, 9 December): one part of the embryo, and how far it moves the probability of poor. */
interface AnswerPart {
  key: string;
  label: string;
  points: number;
  toward: "poor" | "usable" | "neither";
  measurements: { name: string; value: number; average: number }[];
}

/** An embryo the page can name, with what its record says (owner, 9 December: chosen, never typed). */
interface EmbryoChoice {
  embryo_id: number;
  status: string | null;
  fresh_or_frozen: string | null;
  stage: number | null;
  grade: number | null;
  embryo_day: number | null;
  day_basis: string | null;
  donor_tag: string | null;
  donor_breed: string | null;
  opu_date: string | null;
}

interface AIAssessment {
  assessment_id: number;
  model_version: string;
  predicted_grade: number | null;
  answer: string | null;
  confidence: number;
  image_id: number | null;
  assessed_by_name: string | null;
  assessed_at: string | null;
}

interface GradeComparison {
  embryo_id: number;
  /** embryos.grade, the embryologist's own assessment. Never written by AI. */
  manual_grade: number | null;
  ai_assessments: AIAssessment[];
  latest_ai_grade: number | null;
  latest_ai_answer: string | null;
  /** null when either is missing, or the grade is outside both answers. Surfaced, not resolved. */
  agrees: boolean | null;
}

const pct = (x: number) => `${Math.round(x * 100)}%`;
const ANSWER_WORD: Record<string, string> = { usable: "Usable (grade 1 or 2)", poor: "Poor (grade 3)" };
const ACCEPTED = "image/jpeg,image/png";
const STAGES = ["1", "2", "3", "4", "5", "6", "7", "8", "9"];
const choiceLabel = (c: EmbryoChoice) => [`Embryo ${c.embryo_id}`, c.donor_tag ? `donor ${c.donor_tag}` : null,
  c.stage != null ? `stage ${c.stage}` : null, c.grade != null ? `grade ${c.grade}` : null, c.status].filter(Boolean).join(" · ");
const shown = (v: number) => String(Number(v.toPrecision(4)));

function Recorded({ label, value }: { label: string; value: string | number | null }) {
  return (
    <div className="text-xs text-[#3F4758]">{label}
      <p aria-label={label} aria-readonly="true" className="mt-1 flex h-9 items-center rounded-lg border border-[var(--border)] bg-[rgba(148,169,190,0.16)] px-2 text-sm text-[var(--foreground)]">
        {value ?? "Not on the record"}
      </p>
    </div>
  );
}

function About({ info }: { info: ModelInfo | undefined }) {
  if (!info) return null;
  const e = info.evaluation;
  if (!info.trained || !e) {
    return (
      <p role="status" data-grader="unavailable" className="text-sm text-[#7a5a12]">
        No grading model can be used here: {info.model_type.replace(/^poor-or-usable grader \(unavailable: (.*)\)$/, "$1")}.
      </p>
    );
  }
  return (
    <div data-grader="about" className="space-y-2 text-sm text-[#3F4758]">
      <p>
        <span className="font-semibold text-[var(--foreground)]">It answers one question: {e.question.toLowerCase()}.</span>{" "}
        It does not give grades 1, 2 or 3, and whether grades 1 and 2 are both usable is still for the vet team to confirm.
      </p>
      <p>
        Trained on {e.fitted_on} of {e.images} published, expert-graded <em>{e.species}</em> blastocyst images (Rocha et
        al. 2017). The label is {e.label_source}. It has not been tested on this programme's embryos or microscope.
      </p>
      <p>
        Tested once on {e.tested_n} images it had not seen: <strong>{e.tested_correct} right ({pct(e.tested_accuracy)}, 95%
        range {pct(e.tested_interval[0])} to {pct(e.tested_interval[1])})</strong>; always answering usable would have been
        right {pct(e.always_usable)}. It found {e.poor_found} of {e.poor_n} poor embryos and {e.usable_found} of {e.usable_n}{" "}
        usable ones. On three grades the same measurements gave {e.three_grade_correct} of {e.three_grade_n} (
        {pct(e.three_grade_interval[0])} to {pct(e.three_grade_interval[1])}), which is why it answers the simpler question.
      </p>
      <p>Decision support: it supports the embryologist's judgement and never changes the embryo's grade.</p>
    </div>
  );
}

export default function GradingPage() {
  const nameOf = useEmbryoNames();  // DEC-188: an embryo is named by its code
  const info = useApiQuery<ModelInfo>("grade/model-info", (signal) =>
    api.get<ModelInfo>("/grade/model-info", { signal }).then((r) => r.data));
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [imagePreview, setImagePreview] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [result, setResult] = useState<GradeAnswer | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [unavailable, setUnavailable] = useState<string | null>(null);
  // Owner, 9 December: the embryo is chosen from a list; its day, stage, grade and donor breed come from its record.
  const [chosen, setChosen] = useState<EmbryoChoice | null>(null);
  const [find, setFind] = useState("");
  const findNow = useDeferredValue(find.trim());
  const choices = useApiQuery<EmbryoChoice[]>(`grade/embryos?${findNow}`, (signal) =>
    api.get<EmbryoChoice[]>("/grade/embryos", { signal, params: findNow ? { search: findNow } : {} }).then((r) => r.data));
  const [comparison, setComparison] = useState<GradeComparison | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);
  // SRS FR6.16: an embryo recorded as discarded or not a blastocyst gets no answer, only the server's sentence.
  const [outside, setOutside] = useState<string | null>(null);
  // SRS FR6.15: an image too blurred, dark or wrongly magnified is refused with the reason, and nothing is kept.
  const [refusedImage, setRefusedImage] = useState<string | null>(null);
  // SRS FR6.6: optional details of the image. SRS FR6.11: how much of it is sent. SRS FR6.7: the heatmap, on or off.
  const [meta, setMeta] = useState<Record<string, string>>({});
  const [uploaded, setUploaded] = useState<number | null>(null);
  const [size, setSize] = useState<{ width: number; height: number } | null>(null);
  const [heatmap, setHeatmap] = useState<Heatmap | null>(null);
  const [showHeatmap, setShowHeatmap] = useState(false);
  const [heatmapBusy, setHeatmapBusy] = useState(false);
  const [graded, setGraded] = useState(0);
  const media = useControlledList("culture_medium");

  const handleFile = useCallback((file: File) => {
    setResult(null);
    setOutside(null);
    setRefusedImage(null);
    setHeatmap(null);
    setShowHeatmap(false);
    setUploaded(null);
    setError(null);
    setUnavailable(null);
    setComparison(null);
    setSavedNotice(null);
    // SRS FR6.1: JPEG or PNG, at most 10 MB, refused before anything is sent.
    if (!["image/jpeg", "image/png"].includes(file.type)) {
      setImageFile(null);
      setImagePreview(null);
      setError("Choose a JPEG or PNG image of one blastocyst.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setImageFile(null);
      setImagePreview(null);
      setError("The image is larger than 10 MB.");
      return;
    }
    setImageFile(file);
    const reader = new FileReader();
    reader.onload = (e) => setImagePreview(e.target?.result as string);
    reader.readAsDataURL(file);
  }, []);

  const grade = async () => {
    if (!imageFile) return;
    setLoading(true);
    setError(null);
    setUnavailable(null);
    setOutside(null);
    setRefusedImage(null);
    setHeatmap(null);
    setShowHeatmap(false);
    setUploaded(0);
    setResult(null);
    setComparison(null);
    setSavedNotice(null);
    const form = new FormData();
    form.append("image", imageFile);
    // Named first, so an embryo outside what the grader can assess is refused before the image is measured.
    // A chosen embryo's day, stage, grade and breed are not sent: the server takes them from its record.
    if (chosen) form.append("embryo_id", String(chosen.embryo_id));
    for (const [key, value] of Object.entries(meta)) {
      if (chosen && key !== "culture_medium") continue;
      if (value.trim()) form.append(key, value.trim());
    }
    try {
      // SRS FR6.9: the server keeps every answer, with the model's version, the image, who asked and when; with an
      // embryo named, beside the embryologist's grade, which is never written. One request: the image is graded once.
      const { data } = await api.post<GradeAnswer>("/grade/embryo", form, {
        headers: { "Content-Type": "multipart/form-data" },
        onUploadProgress: (e) => setUploaded(e.total ? Math.round((e.loaded / e.total) * 100) : 100),
      });
      setUploaded(100);
      setGraded((n) => n + 1);
      setResult(data);
      const when = data.assessed_at ? new Date(data.assessed_at).toLocaleString() : "an unrecorded time";
      setSavedNotice(`Kept as assessment #${data.assessment_id}${data.embryo_id ? ` on embryo ${nameOf(data.embryo_id)}` : " (no embryo named)"}: `
        + `model ${data.model_version}, image #${data.image_id} (SHA-256 ${data.image_sha256?.slice(0, 12)}…), by ${data.assessed_by}, ${when}.`);
      if (data.embryo_id) {
        const { data: cmp } = await api.get<GradeComparison>(`/grade/embryo/${data.embryo_id}/assessments`);
        setComparison(cmp);
      }
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: { code?: string; message?: string } } } })?.response?.data?.detail;
      if (detail && typeof detail === "object" && detail.code === "image_refused") setRefusedImage(detail.message ?? "This image cannot be graded.");
      else if (detail && typeof detail === "object" && detail.code === "outside_model") setOutside(detail.message ?? "Outside what the model can assess.");
      else if (apiErrorStatus(err) === 503) setUnavailable(apiErrorDetail(err) || "The grader is not available here.");
      else setError(apiErrorDetail(err) || "Grading failed. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  // SRS FR6.7: the regions behind the kept answer, from the model that gave it; asked for once, then switched on and off.
  const toggleHeatmap = async () => {
    if (heatmap) {
      setShowHeatmap((on) => !on);
      return;
    }
    if (!imageFile || !result?.assessment_id) return;
    setHeatmapBusy(true);
    setError(null);
    const form = new FormData();
    form.append("image", imageFile);
    form.append("assessment_id", String(result.assessment_id));
    try {
      const { data } = await api.post<Heatmap>("/grade/embryo/heatmap", form, { headers: { "Content-Type": "multipart/form-data" } });
      setHeatmap(data);
      setShowHeatmap(true);
    } catch (err: unknown) {
      setError(apiErrorDetail(err) || "The heatmap could not be made.");
    } finally {
      setHeatmapBusy(false);
    }
  };

  const reset = () => {
    setRefusedImage(null);
    setHeatmap(null);
    setShowHeatmap(false);
    setUploaded(null);
    setMeta({});
    setImageFile(null);
    setImagePreview(null);
    setResult(null);
    setError(null);
    setUnavailable(null);
    setComparison(null);
    setSavedNotice(null);
    setOutside(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex items-center gap-3">
        <div className="rounded-lg bg-primary/15 p-2">
          <Microscope className="h-6 w-6 text-primary" />
        </div>
        <div>
          <h1 className="text-2xl font-bold">Embryo Grading</h1>
          <p className="dash-muted-strong">Poor or usable, from a blastocyst image: decision support for the embryologist</p>
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">About this grader</CardTitle>
          <CardDescription>What it was trained and tested on, from its own recorded test.</CardDescription>
        </CardHeader>
        <CardContent>
          {info.loading ? <p className="text-sm text-muted-foreground">Loading…</p> : <About info={info.data} />}
          {info.error && <p role="alert" className="text-sm text-[#9d3730]">The grader's description could not be loaded: {info.error}</p>}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="text-lg">The image</CardTitle>
              <CardDescription>One blastocyst, roughly centred; JPEG or PNG, at most 10 MB</CardDescription>
            </CardHeader>
            <CardContent>
              <div
                className={`cursor-pointer rounded-lg border-2 border-dashed p-8 text-center transition-colors duration-200 ${
                  isDragging || imagePreview ? "border-primary bg-primary/10" : "border-black/15 hover:border-primary/60"}`}
                onDrop={(e) => { e.preventDefault(); setIsDragging(false); const f = e.dataTransfer.files[0]; if (f) handleFile(f); }}
                onDragOver={(e) => { e.preventDefault(); setIsDragging(true); }}
                onDragLeave={() => setIsDragging(false)}
                onClick={() => fileInputRef.current?.click()}
              >
                <input ref={fileInputRef} id="grade-image" type="file" accept={ACCEPTED} className="hidden"
                  onChange={(e) => { const f = e.target.files?.[0]; if (f) handleFile(f); }} />
                {imagePreview ? (
                  <div className="space-y-3">
                    <img src={showHeatmap && heatmap ? `data:image/jpeg;base64,${heatmap.heatmap_image_base64}` : imagePreview}
                      alt={showHeatmap && heatmap ? "Embryo with the regions behind the answer" : "Embryo"} className="mx-auto max-h-64 rounded-lg shadow-md"
                      onLoad={(e) => { if (!showHeatmap) setSize({ width: e.currentTarget.naturalWidth, height: e.currentTarget.naturalHeight }); }} />
                    {/* SRS FR6.11: the chosen image, then that it was received. */}
                    <p className="text-sm text-[#3F4758]" data-upload={result ? "received" : loading ? "sending" : "ready"}>
                      {imageFile?.name} ({((imageFile?.size ?? 0) / 1024).toFixed(1)} KB{size ? `, ${size.width} by ${size.height} pixels` : ""}).{" "}
                      {result ? "Uploaded and kept." : loading ? `Uploading: ${uploaded ?? 0}%` : "Ready to grade."}
                    </p>
                  </div>
                ) : (
                  <div className="space-y-2">
                    <Upload className="mx-auto h-12 w-12 text-muted-foreground" />
                    <p className="font-medium">Drop the image here or click to choose it</p>
                  </div>
                )}
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-lg">Keep it on the record</CardTitle>
              <CardDescription>
                Choose the embryo the image shows: its day, stage, grade and donor breed come from its record. Without an
                embryo the image gets a number of its own. It never changes the embryologist's grade.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              <Label htmlFor="embryo-find">Embryo</Label>
              <Input id="embryo-find" placeholder="Find by embryo code or donor tag" value={find} onChange={(e) => setFind(e.target.value)} />
              <select id="embryo-id" aria-label="Embryo" data-grader="embryo-choice" value={chosen ? String(chosen.embryo_id) : ""}
                onChange={(e) => { const c = (choices.data ?? []).find((x) => String(x.embryo_id) === e.target.value) ?? null; setChosen(c); setResult(null); setComparison(null); setSavedNotice(null); }}
                className="block h-9 w-full rounded-lg border border-[var(--border)] bg-white px-2 text-sm">
                <option value="">No embryo: give the image a number</option>
                {chosen && !(choices.data ?? []).some((c) => c.embryo_id === chosen.embryo_id) && <option value={String(chosen.embryo_id)}>{choiceLabel(chosen)}</option>}
                {(choices.data ?? []).map((c) => <option key={c.embryo_id} value={String(c.embryo_id)}>{choiceLabel(c)}</option>)}
              </select>
              {choices.error && <p role="alert" className="text-xs text-[#9d3730]">The embryos could not be loaded: {choices.error}</p>}
              {!choices.loading && !choices.error && (choices.data ?? []).length === 0 && (
                <p className="text-xs text-[#3F4758]">No embryo the grader can assess{findNow ? ` matches "${findNow}"` : " is recorded"}.</p>
              )}
              {chosen ? (
                <div className="grid grid-cols-2 gap-2 pt-2" data-grader="from-record">
                  <Recorded label="Embryo day" value={chosen.embryo_day} />
                  <Recorded label="Stage (IETS)" value={chosen.stage} />
                  <Recorded label="Embryologist's grade" value={chosen.grade} />
                  <Recorded label="Donor breed" value={chosen.donor_breed} />
                  <p className="col-span-2 text-xs text-[#3F4758]">
                    From embryo {chosen.embryo_id}'s record{chosen.embryo_day != null && chosen.day_basis ? ` (the day from ${chosen.day_basis})` : ""}; change them on the embryo's own page.
                  </p>
                </div>
              ) : (
                <p className="rounded-lg bg-[rgba(148,169,190,0.16)] px-3 py-2 text-sm text-[var(--foreground)]" data-grader="image-number">
                  Image number: {result?.image_id != null ? <strong>#{result.image_id}</strong> : "given automatically when the image is graded"}
                </p>
              )}
              {/* SRS FR6.6: optional details kept with the image. Nothing is chosen in advance. */}
              <div className="grid grid-cols-2 gap-2 pt-2" data-grader="metadata">
                {!chosen && ([["embryo_day", "Embryo day", ["6", "7", "8"]], ["stage", "Stage (IETS)", STAGES], ["manual_grade", "Your grade", ["1", "2", "3"]]] as [string, string, string[]][]).map(([key, label, options]) => (
                  <label key={key} className="text-xs text-[#3F4758]">{label}
                    <select aria-label={label} value={meta[key] ?? ""} onChange={(e) => setMeta({ ...meta, [key]: e.target.value })} className="mt-1 block h-9 w-full rounded-lg border border-[var(--border)] bg-white px-2 text-sm">
                      <option value="">Not given</option>{options.map((o) => <option key={o} value={o}>{o}</option>)}
                    </select></label>
                ))}
                <label className="text-xs text-[#3F4758]">Culture medium
                  <select aria-label="Culture medium" value={meta.culture_medium ?? ""} onChange={(e) => setMeta({ ...meta, culture_medium: e.target.value })} className="mt-1 block h-9 w-full rounded-lg border border-[var(--border)] bg-white px-2 text-sm">
                    <option value="">Not given</option>{(media.data ?? []).map((m) => <option key={m.item_id} value={m.name}>{m.name}</option>)}
                  </select></label>
                {!chosen && <label className="col-span-2 text-xs text-[#3F4758]">Donor breed
                  <Input aria-label="Donor breed" maxLength={80} placeholder="Optional" value={meta.donor_breed ?? ""} onChange={(e) => setMeta({ ...meta, donor_breed: e.target.value })} /></label>}
              </div>
            </CardContent>
          </Card>

          <div className="flex flex-col gap-3 sm:flex-row">
            <Button id="gradeBtn" className="flex-1" onClick={() => void grade()} disabled={!imageFile || loading || !info.data?.trained}>
              {loading ? <><Loader2 className="mr-2 h-4 w-4 animate-spin" />Grading…</> : <><Sparkles className="mr-2 h-4 w-4" />Grade the image</>}
            </Button>
            <Button variant="outline" onClick={reset}>Reset</Button>
          </div>
          {loading && <Working label={uploaded != null && uploaded < 100 ? `Uploading the image: ${uploaded}%` : "Measuring the image and grading it…"} />}
          {heatmapBusy && <Working label="Covering each part of the embryo and asking the grader again…" />}
          {error && <div role="alert" className="rounded-md border border-[#9d3730]/30 bg-[#9d3730]/10 p-3 text-sm text-[#9d3730]">{error}</div>}
        </div>

        <div className="space-y-4">
          {refusedImage && (
            <div role="status" data-grader="refused" className="rounded-lg border-2 border-[#7a5a12]/50 bg-[#f8f1e3] p-4 text-[#7a5a12]">
              <p className="text-lg font-semibold">This image cannot be graded</p>
              <p className="mt-1 text-sm">{refusedImage}</p>
            </div>
          )}
          {outside && (
            <div role="status" data-grader="outside" className="rounded-lg border-2 border-[#7a5a12]/50 bg-[#f8f1e3] p-4 text-[#7a5a12]">
              <p className="text-lg font-semibold">Outside what the model can assess</p>
              <p className="mt-1 text-sm">{outside}</p>
            </div>
          )}
          {result ? (
            <Card>
              <CardHeader>
                <CardTitle className="text-lg">The grader's answer</CardTitle>
                <CardDescription>Decision support, not a diagnosis. Review it with your own assessment.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-5" data-grader="answer" data-answer={result.answer}>
                <div className="rounded-lg border border-[var(--border)] p-4">
                  <p className="text-sm text-muted-foreground">Answer</p>
                  <p className="text-2xl font-bold">{result.answer_label}</p>
                  <p className="mt-1 text-xs text-muted-foreground">The model's own probability for it: {pct(result.probability)}</p>
                </div>
                {result.low_confidence && (
                  <p role="note" data-grader="low-confidence" className="rounded-lg border border-[#7a5a12]/40 bg-[#7a5a12]/5 p-3 text-sm font-medium text-[#7a5a12]">
                    Low confidence: below {pct(result.evaluation.low_confidence_below)}.{" "}
                    {result.evaluation.low_confidence_correct != null && result.evaluation.low_confidence_n != null
                      ? `In the test, answers this unsure were right ${result.evaluation.low_confidence_correct} of ${result.evaluation.low_confidence_n} times, close to a guess.`
                      : `How often answers below this line are right was not measured: the test measured it below ${result.evaluation.low_confidence_measured_below != null ? pct(result.evaluation.low_confidence_measured_below) : "the model's own line"} only.`}
                  </p>
                )}
                {(result.low_confidence_reasons ?? []).map((r) => <p key={r} role="note" data-grader="image-doubtful" className="rounded-lg border border-[#7a5a12]/40 bg-[#fbf3e0] p-3 text-sm text-[#5c440d]">Low confidence. {r}</p>)}
                {(result.warnings ?? []).map((w) => <p key={w} role="note" data-grader="warning" className="rounded-lg border border-[#7a5a12]/40 bg-[#fbf3e0] p-3 text-sm text-[#5c440d]">{w}</p>)}
                {result.review_flag_id != null && <p role="note" data-grader="flagged" className="rounded-lg border border-[#7a5a12]/40 bg-[#fbf3e0] p-3 text-sm text-[#5c440d]">The two grades differ, or may differ, by two: the embryo is flagged for review.</p>}
                <div className="space-y-1">
                  <Button variant="outline" size="sm" aria-pressed={showHeatmap} disabled={heatmapBusy || !imageFile} onClick={() => void toggleHeatmap()}>{showHeatmap ? "Hide the regions behind the answer" : "Show the regions behind the answer"}</Button>
                  {showHeatmap && heatmap && <p data-grader="heatmap" className="text-xs text-[#3F4758]">{heatmap.note}</p>}
                </div>
                <div className="space-y-2">
                  {result.probabilities.map((p) => (
                    <div key={p.answer} className="space-y-1">
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">{p.label}</span>
                        <span className="font-mono font-semibold">{pct(p.probability)}</span>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-black/[0.07]">
                        <div className={`h-full rounded-full ${p.answer === result.answer ? "bg-primary" : "bg-black/20"}`}
                          style={{ width: `${Math.max(0, Math.min(1, p.probability)) * 100}%` }} />
                      </div>
                    </div>
                  ))}
                </div>

                {(result.explanation ?? []).length > 0 && (
                  <div className="space-y-2 border-t border-[var(--border)] pt-3" data-grader="why">
                    <div className="flex items-center gap-1.5">
                      <p className="text-sm font-semibold text-[var(--foreground)]">Why this answer</p>
                      <InfoTip label="How this is worked out">
                        Each part's measurements were set to the average of the images the grader was trained on, and the grader
                        was asked again. The change in the probability of poor is how far that part pushes the answer, in points.
                        It shows what the answer rests on, not what is wrong with the embryo.
                      </InfoTip>
                    </div>
                    <ul className="space-y-1.5">
                      {(result.explanation ?? []).map((part) => (
                        <li key={part.key} data-part={part.key} data-toward={part.toward}>
                          <details className="rounded-lg border border-[var(--border)] px-3 py-2">
                            <summary className="flex cursor-pointer items-center justify-between gap-3 text-sm">
                              <span className="font-medium text-[var(--foreground)]">{part.label}</span>
                              <span className="text-[#3F4758]">
                                {part.toward === "neither" ? "No clear push" : `Toward ${part.toward}: ${Math.abs(part.points).toFixed(1)} points`}
                              </span>
                            </summary>
                            <table className="mt-2 w-full text-xs text-[#3F4758]">
                              <thead><tr><th className="text-left font-medium">Measurement</th><th className="text-right font-medium">This image</th><th className="text-right font-medium">Training average</th></tr></thead>
                              <tbody>
                                {part.measurements.map((m) => (
                                  <tr key={m.name}><td>{m.name}</td><td className="text-right font-mono">{shown(m.value)}</td><td className="text-right font-mono">{shown(m.average)}</td></tr>
                                ))}
                              </tbody>
                            </table>
                          </details>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {savedNotice && <p data-grader="kept" className="break-all rounded-lg bg-[rgba(148,169,190,0.16)] px-3 py-2 text-xs text-[#3F4758]">{savedNotice}</p>}

                {comparison && (
                  <div className="space-y-3 rounded-lg border border-[var(--border)] p-4" data-grader="comparison">
                    <p className="text-sm font-semibold">Embryo {comparison.embryo_id}</p>
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <p className="text-xs uppercase tracking-wide text-muted-foreground">Embryologist's grade</p>
                        <p className="text-xl font-bold">{comparison.manual_grade ?? "Not graded"}</p>
                      </div>
                      <div>
                        <p className="text-xs uppercase tracking-wide text-muted-foreground">Grader's answer</p>
                        <p className="text-xl font-bold">{comparison.latest_ai_answer ? ANSWER_WORD[comparison.latest_ai_answer] : comparison.latest_ai_grade ?? "—"}</p>
                      </div>
                    </div>
                    {comparison.agrees === false && <p className="text-xs text-[#7a5a12]">The two differ. Both are kept; neither replaces the other.</p>}
                    {comparison.ai_assessments.length > 1 && (
                      <details className="text-xs">
                        <summary className="cursor-pointer text-muted-foreground">{comparison.ai_assessments.length} assessments on record</summary>
                        <ul className="mt-2 space-y-1">
                          {comparison.ai_assessments.map((a) => (
                            <li key={a.assessment_id} className="text-muted-foreground">
                              {a.answer ? ANSWER_WORD[a.answer] : `Grade ${a.predicted_grade}`} · the model's own probability {pct(a.confidence)} · {a.model_version.slice(0, 40)}
                              {" · "}image #{a.image_id ?? "not kept"} · {a.assessed_by_name ?? "unrecorded user"} · {a.assessed_at ? new Date(a.assessed_at).toLocaleString() : "unrecorded time"}
                            </li>
                          ))}
                        </ul>
                      </details>
                    )}
                  </div>
                )}

                <ul className="space-y-1 border-t border-[var(--border)] pt-3">
                  {result.caveats.map((c, i) => <li key={i} className="text-xs text-muted-foreground">{c}</li>)}
                </ul>
                <p className="text-[11px] text-muted-foreground">Model {result.model_version}</p>
              </CardContent>
            </Card>
          ) : (
            <Card className="flex h-full min-h-[300px] items-center justify-center">
              <CardContent className="py-16 text-center text-muted-foreground">
                <Sparkles className="mx-auto mb-4 h-16 w-16 opacity-20" />
                {unavailable ? (
                  <div role="status" className="text-[#7a5a12]">
                    <p className="text-lg font-medium">Grading is not available here</p>
                    <p className="mt-1 text-sm">{unavailable}</p>
                  </div>
                ) : (
                  <>
                    <p className="text-lg font-medium">No result yet</p>
                    <p className="mt-1 text-sm">Choose an image and press "Grade the image".</p>
                  </>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
      <GraderAgreement reloadKey={graded} />
    </div>
  );
}
