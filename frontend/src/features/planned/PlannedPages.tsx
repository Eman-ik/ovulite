import { ClipboardList, Lightbulb, Syringe } from "lucide-react";
import { PlannedFeature } from "@/components/common/PlannedFeature";

/**
 * Modules in the spec with no backend. Each says what exists and what is
 * missing; none shows sample records or a button that pretends to save.
 */

export function ClientOrdersPage() {
  return (
    <PlannedFeature
      title="Client Orders"
      icon={ClipboardList}
      purpose="Track what each client ordered (donor and sire pairings, requested embryos or pregnancies) against what has been delivered. An order is not a transfer, and a requested pregnancy is not a confirmed one."
      exists={[
        <>Transfers record a free-text client reference (<code>customer_id</code>); the Clients tab of Farms & Clients lists them.</>,
        "Sites can be registered with the type Customer under Users & Roles.",
        "Confirmed pregnancy results per transfer, which an order's progress would be counted from.",
      ]}
      missing={[
        "An order table and API: client, donor/sire pairing, requested quantity, status, notes.",
        "A verified link from each transfer to the order it fulfils. Matching on client name alone would guess.",
      ]}
      related={[
        { to: "/clients", label: "Clients" },
        { to: "/transfers", label: "Transfer records" },
      ]}
    />
  );
}

export function InseminationPage() {
  return (
    <PlannedFeature
      title="Artificial Insemination"
      icon={Syringe}
      purpose="Artificial insemination (not artificial intelligence): the animal, hormone treatments, follicle observations, insemination date, operator, sire and semen, and the pregnancy check that followed. Kept separate from embryo transfer, with its own success-rate denominator."
      exists={[
        "Synchronisation protocols, enrolments and step schedules (Recipients & Treatments), which an insemination programme would reuse.",
        "Donor, sire and recipient records in the Animal Registry.",
      ]}
      missing={[
        "An insemination record table and API. None exists, so no insemination can be recorded or shown.",
        "Semen or straw identity per insemination.",
        "Pregnancy checks linked to an insemination rather than to an embryo transfer.",
      ]}
      related={[
        { to: "/treatments", label: "Synchronisation" },
        { to: "/animals", label: "Animal Registry" },
      ]}
    />
  );
}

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
