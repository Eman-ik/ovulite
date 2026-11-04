import { useState, useCallback, useRef } from "react";
import api from "@/lib/api";
import { apiErrorDetail, apiErrorStatus } from "@/lib/useApiQuery";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Upload, Microscope, Loader2, Sparkles, Flame } from "lucide-react";

/* ─── Types ─────────────────────────────────────────────── */

interface GradeProbability {
  grade: number;
  label: string;
  probability: number;
}

interface GradePredictionResult {
  predicted_grade: number;
  predicted_label: string;
  confidence: number;
  probabilities: GradeProbability[];
  model_type: string;
  model_version: string;
  heatmap_available: boolean;
  caveats: string[];
}

interface GradePredictionWithHeatmapResult extends GradePredictionResult {
  heatmap_image_base64: string;
}

/* ─── Page Component ────────────────────────────────────── */

interface AIAssessment {
  assessment_id: number;
  embryo_id: number | null;
  model_name: string;
  model_version: string;
  predicted_grade: number;
  confidence: number;
  image_sha256: string | null;
  assessed_at: string | null;
}

interface GradeComparison {
  embryo_id: number;
  /** embryos.grade — the embryologist's own assessment. Never written by AI. */
  manual_grade: number | null;
  ai_assessments: AIAssessment[];
  latest_ai_grade: number | null;
  /** null when either grade is missing. Surfaced, not resolved. */
  agrees: boolean | null;
}

export default function GradingPage() {
  // Image state
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [imagePreview, setImagePreview] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Result state — AI grade prediction
  const [gradeResult, setGradeResult] = useState<GradePredictionResult | null>(null);
  const [gradeLoading, setGradeLoading] = useState(false);
  const [gradeError, setGradeError] = useState<string | null>(null);
  const [gradeUnavailable, setGradeUnavailable] = useState(false);
  const [heatmapBase64, setHeatmapBase64] = useState<string | null>(null);
  const [heatmapLoading, setHeatmapLoading] = useState(false);

  /* Recording against an embryo. Optional: grading a loose image stays
     possible, it just is not kept. */
  const [embryoId, setEmbryoId] = useState("");
  const [comparison, setComparison] = useState<GradeComparison | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  /* ─── File handling ───────────────────────────────── */

  const handleFile = useCallback((file: File) => {
    setImageFile(file);
    setGradeResult(null);
    setGradeError(null);
    setGradeUnavailable(false);
    setHeatmapBase64(null);
    setComparison(null);
    setSavedNotice(null);

    const reader = new FileReader();
    reader.onload = (e) => setImagePreview(e.target?.result as string);
    reader.readAsDataURL(file);
  }, []);

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setIsDragging(false);
      const file = e.dataTransfer.files[0];
      if (file) handleFile(file);
    },
    [handleFile]
  );

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  }, []);

  const handleDragLeave = useCallback(() => {
    setIsDragging(false);
  }, []);

  /* ─── Submit ──────────────────────────────────────── */

  const handlePredictGrade = async () => {
    if (!imageFile) {
      setGradeError("Please upload an image first");
      return;
    }

    setGradeLoading(true);
    setGradeError(null);
    setGradeUnavailable(false);
    setHeatmapBase64(null);

    const formData = new FormData();
    formData.append("image", imageFile);

    try {
      const { data } = await api.post<GradePredictionResult>(
        "/grade/embryo",
        formData,
        { headers: { "Content-Type": "multipart/form-data" } }
      );
      setGradeResult(data);

      // With an embryo named, record the assessment and show it beside the
      // embryologist's grade. The manual grade is never written.
      const id = embryoId.trim();
      if (id) {
        const record = new FormData();
        record.append("image", imageFile);
        const saved = await api.post<AIAssessment>(`/grade/embryo/${id}`, record, {
          headers: { "Content-Type": "multipart/form-data" },
        });
        const { data: cmp } = await api.get<GradeComparison>(`/grade/embryo/${id}/assessments`);
        setComparison(cmp);
        setSavedNotice(`Recorded as assessment #${saved.data.assessment_id} on embryo ${id}.`);
      }
    } catch (err: unknown) {
      if (apiErrorStatus(err) === 503) {
        setGradeUnavailable(true);
      } else {
        setGradeError(apiErrorDetail(err) || "Grade prediction failed. Please try again.");
      }
    } finally {
      setGradeLoading(false);
    }
  };

  const handleShowHeatmap = async () => {
    if (!imageFile) return;

    setHeatmapLoading(true);
    setGradeError(null);

    const formData = new FormData();
    formData.append("image", imageFile);

    try {
      const { data } = await api.post<GradePredictionWithHeatmapResult>(
        "/grade/embryo-with-heatmap",
        formData,
        { headers: { "Content-Type": "multipart/form-data" } }
      );
      setGradeResult(data);
      setHeatmapBase64(data.heatmap_image_base64);
    } catch (err: unknown) {
      setGradeError(apiErrorDetail(err) || "Heatmap generation failed. Please try again.");
    } finally {
      setHeatmapLoading(false);
    }
  };

  /* ─── Reset ───────────────────────────────────────── */

  const handleReset = () => {
    setImageFile(null);
    setImagePreview(null);
    setComparison(null);
    setSavedNotice(null);
    setGradeResult(null);
    setGradeError(null);
    setGradeUnavailable(false);
    setHeatmapBase64(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  /* ─── Render ──────────────────────────────────────── */

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-center gap-3">
        <div className="rounded-lg bg-primary/15 p-2">
          <Microscope className="h-6 w-6 text-primary" />
        </div>
        <div>
          <h1 className="text-2xl font-bold">Embryo Grading</h1>
          <p className="dash-muted-strong">
            Upload a blastocyst image for an AI grade prediction
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* ─── Left: Upload & Metadata ─── */}
        <div className="space-y-4">
          {/* Drop zone */}
          <Card>
            <CardHeader>
              <CardTitle className="text-lg">Upload Image</CardTitle>
              <CardDescription>
                Drag & drop or click to upload any image format
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div
                className={`
                  border-2 border-dashed rounded-lg p-8 text-center cursor-pointer
                  transition-colors duration-200
                  ${isDragging ? "border-primary bg-primary/10" : "border-black/15 hover:border-primary/60"}
                  ${imagePreview ? "border-primary bg-primary/10" : ""}
                `}
                onDrop={handleDrop}
                onDragOver={handleDragOver}
                onDragLeave={handleDragLeave}
                onClick={() => fileInputRef.current?.click()}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="*"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) handleFile(f);
                  }}
                />

                {imagePreview ? (
                  <div className="space-y-3">
                    <img
                      src={imagePreview}
                      alt="Embryo"
                      className="max-h-64 mx-auto rounded-lg shadow-md"
                    />
                    <p className="text-sm text-muted-foreground">
                      {imageFile?.name} ({((imageFile?.size ?? 0) / 1024).toFixed(1)} KB)
                    </p>
                  </div>
                ) : (
                  <div className="space-y-2">
                    <Upload className="mx-auto h-12 w-12 text-muted-foreground" />
                    <p className="font-medium">Drop image here or click to browse</p>
                    <p className="text-sm text-muted-foreground">
                      Any image format, max 10MB
                    </p>
                  </div>
                )}
              </div>
            </CardContent>
          </Card>

          {/* Only this field does anything: the embryologist's own grade lives on the embryo's record. */}
          <Card>
            <CardHeader>
              <CardTitle className="text-lg">Keep It on the Record</CardTitle>
              <CardDescription>
                The AI grade is decision support from a model trained on a published
                external dataset, not a replacement for your judgment. It never changes
                the embryologist's grade on the embryo's record.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              <Label htmlFor="embryo-id">Embryo ID</Label>
              <Input
                id="embryo-id"
                inputMode="numeric"
                placeholder="Optional"
                value={embryoId}
                onChange={(e) => setEmbryoId(e.target.value)}
              />
              <p className="text-xs text-muted-foreground">
                Give an ID to keep the AI assessment on the record, shown beside that
                embryo's manual grade. Without one the grade is shown but not saved.
              </p>
            </CardContent>
          </Card>

          {/* Actions */}
          <div className="flex flex-col gap-3 sm:flex-row">
            <Button
              className="flex-1"
              onClick={handlePredictGrade}
              disabled={!imageFile || gradeLoading}
            >
              {gradeLoading ? (
                <>
                  <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                  Predicting...
                </>
              ) : (
                <>
                  <Sparkles className="w-4 h-4 mr-2" />
                  Predict Grade
                </>
              )}
            </Button>
            <Button variant="outline" onClick={handleReset}>
              Reset
            </Button>
          </div>

          {gradeError && (
            <div role="alert" className="rounded-md border border-[#9d3730]/30 bg-[#9d3730]/10 p-3 text-sm text-[#9d3730]">
              {gradeError}
            </div>
          )}

        </div>

        {/* ─── Right: Results ─── */}
        <div className="space-y-4">
              {gradeResult ? (
                <Card>
                  <CardHeader>
                    <CardTitle className="text-lg">AI Grade Prediction</CardTitle>
                    <CardDescription>
                      Decision support only — trained on a published external dataset
                      (Rocha et al. 2017), not on this organization's own embryo images.
                      Review alongside your own assessment before drawing conclusions.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-5">
                    <div className="flex items-center justify-between rounded-lg border border-[var(--border)] p-4">
                      <div>
                        <p className="text-sm text-muted-foreground">Predicted Grade</p>
                        <p className="text-2xl font-bold">{gradeResult.predicted_label}</p>
                      </div>
                      <Badge className="bg-primary text-white text-base px-3 py-1">
                        {(gradeResult.confidence * 100).toFixed(1)}% confidence
                      </Badge>
                    </div>

                    <div className="space-y-2">
                      {gradeResult.probabilities
                        .slice()
                        .sort((a, b) => a.grade - b.grade)
                        .map((p) => (
                          <div key={p.grade} className="space-y-1">
                            <div className="flex justify-between text-sm">
                              <span className="text-muted-foreground">{p.label}</span>
                              <span className="font-mono font-semibold">
                                {(p.probability * 100).toFixed(1)}%
                              </span>
                            </div>
                            <div className="h-2 overflow-hidden rounded-full bg-black/[0.07]">
                              <div
                                className={`h-full rounded-full transition-all duration-700 ${
                                  p.grade === gradeResult.predicted_grade ? "bg-primary" : "bg-black/20"
                                }`}
                                style={{ width: `${Math.max(0, Math.min(1, p.probability)) * 100}%` }}
                              />
                            </div>
                          </div>
                        ))}
                    </div>

                    {gradeResult.heatmap_available && (
                      <div className="space-y-3">
                        {heatmapBase64 ? (
                          <div className="space-y-2">
                            <p className="text-sm font-medium flex items-center gap-1.5">
                              <Flame className="w-4 h-4 text-primary" />
                              Grad-CAM explanation
                            </p>
                            <img
                              src={`data:image/jpeg;base64,${heatmapBase64}`}
                              alt="Grad-CAM heatmap overlay"
                              className="max-h-64 mx-auto rounded-lg shadow-md"
                            />
                            <p className="text-xs text-muted-foreground text-center">
                              Warmer colors show the regions that most influenced the prediction.
                            </p>
                          </div>
                        ) : (
                          <Button
                            variant="outline"
                            className="w-full"
                            onClick={handleShowHeatmap}
                            disabled={heatmapLoading}
                          >
                            {heatmapLoading ? (
                              <>
                                <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                                Generating heatmap...
                              </>
                            ) : (
                              <>
                                <Flame className="w-4 h-4 mr-2" />
                                Show Grad-CAM Explanation
                              </>
                            )}
                          </Button>
                        )}
                      </div>
                    )}

                    {savedNotice && (
                      <p className="rounded-lg bg-[rgba(148, 169, 190,0.16)] px-3 py-2 text-xs text-[#3F4758]">
                        {savedNotice}
                      </p>
                    )}

                    {comparison && (
                      <div className="rounded-lg border border-[var(--border)] p-4 space-y-3">
                        <p className="text-sm font-semibold">
                          Embryo E-{comparison.embryo_id}
                        </p>
                        <div className="grid grid-cols-2 gap-4">
                          <div>
                            <p className="text-xs uppercase tracking-wide text-muted-foreground">
                              Manual Grade
                            </p>
                            <p className="text-xl font-bold">
                              {comparison.manual_grade ?? "Not graded"}
                            </p>
                            <p className="text-xs text-muted-foreground">Embryologist</p>
                          </div>
                          <div>
                            <p className="text-xs uppercase tracking-wide text-muted-foreground">
                              AI Assessment
                            </p>
                            <p className="text-xl font-bold">
                              {comparison.latest_ai_grade ?? "—"}
                            </p>
                            <p className="text-xs text-muted-foreground">
                              {comparison.ai_assessments[0]?.model_name ?? ""}
                            </p>
                          </div>
                        </div>

                        {comparison.agrees === false && (
                          <p className="text-xs text-[#7a5a12]">
                            The two assessments differ. Both are kept; neither replaces the
                            other.
                          </p>
                        )}

                        {comparison.ai_assessments.length > 1 && (
                          <details className="text-xs">
                            <summary className="cursor-pointer text-muted-foreground">
                              {comparison.ai_assessments.length} assessments on record
                            </summary>
                            <ul className="mt-2 space-y-1">
                              {comparison.ai_assessments.map((a) => (
                                <li key={a.assessment_id} className="text-muted-foreground">
                                  Grade {a.predicted_grade} · {(a.confidence * 100).toFixed(0)}% ·{" "}
                                  {a.model_version.slice(0, 19)}
                                </li>
                              ))}
                            </ul>
                          </details>
                        )}
                      </div>
                    )}

                    <div className="space-y-1 border-t border-[var(--border)] pt-3">
                      {gradeResult.caveats.map((c, i) => (
                        <p key={i} className="text-xs text-muted-foreground italic">
                          {c}
                        </p>
                      ))}
                    </div>
                  </CardContent>
                </Card>
              ) : (
                <Card className="h-full flex items-center justify-center min-h-[300px]">
                  <CardContent className="text-center text-muted-foreground py-16">
                    <Sparkles className="w-16 h-16 mx-auto mb-4 opacity-20" />
                    {gradeUnavailable ? (
                      <div role="status" className="text-[#7a5a12]">
                        <p className="text-lg font-medium">Grading is not available here yet</p>
                        <p className="text-sm mt-1">
                          The grade classifier isn't trained in this environment. An administrator
                          needs to run `python -m ml.grading.train_real_grading` before this tool can
                          return predictions.
                        </p>
                      </div>
                    ) : (
                      <>
                        <p className="text-lg font-medium">No prediction yet</p>
                        <p className="text-sm mt-1">
                          Upload an embryo image and click "Predict Grade" for an AI grade estimate
                        </p>
                      </>
                    )}
                  </CardContent>
                </Card>
              )}
        </div>
      </div>
    </div>
  );
}
