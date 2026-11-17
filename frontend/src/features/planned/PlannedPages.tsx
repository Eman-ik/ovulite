import { Lightbulb } from "lucide-react";
import { PlannedFeature } from "@/components/common/PlannedFeature";

/**
 * Modules in the spec with no backend. Each says what exists and what is
 * missing; none shows sample records or a button that pretends to save.
 * Client orders (DEC-107 step 7) and insemination (item 2) are built and left this file.
 */

export function DecisionSupportPage() {
  return (
    <PlannedFeature
      title="Decision Support"
      icon={Lightbulb}
      purpose="Suggested follow-ups, missing records, unusual trends and next steps, each with the evidence behind it and its limits. Anything consequential needs a person to approve it."
      exists={[
        "Pregnancy predictions with SHAP factors (Pregnancy Prediction).",
        "Live dashboard alerts and quality-control anomalies.",
        "Due and overdue treatment steps and pregnancy checks (Activity & Tasks).",
      ]}
      missing={[
        "A decision-support API. The previous Decision Support screen called /predictions/{id}/decision-support and /predictions/{id}/decision, which do not exist, so it was removed rather than kept showing an error.",
        "An approval step and audit record for each suggestion a person accepts.",
      ]}
      related={[
        { to: "/activity", label: "Activity & Tasks" },
        { to: "/ai/pregnancy-prediction", label: "Pregnancy Prediction" },
        { to: "/quality", label: "Quality Control" },
      ]}
    />
  );
}
