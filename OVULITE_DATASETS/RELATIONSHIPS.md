# How the datasets connect

Every link below is either written in the workbook or follows from a value that is. Nothing is joined on a name that
merely looks the same, and nothing is guessed between candidates. Where a link could not be verified it is left blank and
the reason is stated in the row (`transfer_link_note`, `differences`) or in `DATA_VALIDATION_REPORT.md`.

## The main chain

```
farms ─┬─ recipients ─────────────┬── recipient_treatment_cycles ── recipient_treatments
       │                          │            │ (transfer_id)
       │                          └── embryo_transfers ── pregnancy_followups
       │                                 │  │  │
       └─ opu_sessions ── ivf_lab_batches │  │  └─ embryo_id ── embryos
             │  (opu_session_id) ─────────┘  │
             └─ opu_session_donors ── donors ┘   sires (sire_id)

clients ── client_orders ── client_order_lines ─(transfer_id, where known)─> embryo_transfers
clients ── client_pregnancy_reports ─(transfer_id)─> embryo_transfers
ai_records ── ai_treatments            (separate: artificial insemination, never joined to transfers)
reported_summaries                      (reported totals; never joined to individual records)
animals = recipients + donors + sires   (one list for counting and search)
```

**Farm → Animal → OPU session → IVF batch → Embryo → Embryo transfer → Pregnancy follow-up** works as follows:

| Step | Join | Notes |
|---|---|---|
| Farm → recipient | `recipients.farm_id` | A recipient is a **farm + tag**. Tag 13 at Model Cattle Farm and tag 13 at Zayyan Cattle Farm are two animals (both received embryos on 24 Mar 2026). |
| Recipient → transfer | `embryo_transfers.recipient_id` | Every attempt is its own row; a recipient can have several. |
| Recipient → treatment cycle | `recipient_treatment_cycles.recipient_id` | Cycles marked `transferred = No` are not transfers. |
| Treatment cycle → transfer | `recipient_treatment_cycles.transfer_id` | Same recipient and same ET date. 775 of the 807 cycles marked transferred are linked; 32 are not (27 have no transfer on that date, 5 match two transfers and are left unresolved). |
| Transfer → embryo | `embryo_transfers.embryo_id` = `embryos.embryo_id` | One embryo per transfer. The workbook has no laboratory embryo IDs, so the embryo is identified by its transfer (`EMB-ET-0001`). |
| Embryo / transfer → donor | `donor_id` | The transfer sheet names the donor. Pooled donors ('9047+9554') have no single `donor_id`; use `opu_session_donors`. |
| Embryo / transfer → sire | `sire_id` | Exact name as written. Spelling variants are separate records; `sires.possibly_same_as` lists likely matches to confirm. |
| Transfer → OPU session | `embryo_transfers.opu_session_id` | Sessions from the transfer register are a donor + OPU date written on the transfer. 419 of 931 transfers record an OPU date; 418 also name the donor and so link to a session. |
| OPU session → donors | `opu_session_donors` | One row per donor per session. |
| OPU session → IVF batch | `ivf_lab_batches.opu_session_id` | One batch per lab-report session. |
| Transfer → follow-ups | `pregnancy_followups.transfer_id` | PC1, PC2, losses and calvings, in order. |

## Links that are not made, and why

- **Lab-report OPU sessions → transfers.** The client farms' transfers (Eastern, Ghani, Nishat) name donors by codes such
  as `EHF1` or `GHF2`; their lab reports use ear tags. Only two codes pair one-to-one with a tag across the client
  reports (`GHF2` = 6525+6684, `GHF16` = 6113+6209), recorded in `donors.also_recorded_as`. No session-to-transfer link
  is drawn from that.
- **Register donors ↔ lab-report donors.** Lab-report donors are scoped to their farm (`DON-GHANI-600`). Tag 600 also
  exists in the transfer register (`DON-600`, Grey Brahman); they are different cows.
- **Sire spelling variants** ('Wiskey 60/1' and 'VL Rojo Whiskey 60/1') are not merged.
- **Order lines → transfers.** Linked only where the line gives an ET date and recipient that match one transfer (13
  lines). Order lines are plans and progress, not procedures.
- **Clients with shared or unclear names** ('Haroon+Ahmad', 'Ahmad', 'Braford', 'Dayzee Fahad', 'Faizan (Maidan)') are
  kept as recorded rather than assigned to a person.
- **`SFQ`** is read as Sardar Fahad (his report is titled "Sardar Fahad Q…" and sheet SFQ lists his pairings); stated in
  `clients.csv` notes. 'Eastren Farm' is read as Eastern; DZF DM is kept separate from DZF because 'DM' is not explained.

## Keys

| File | Key | Format |
|---|---|---|
| farms | `farm_id` | `DZF`, `DZF-DM`, `MODEL`, `EASTERN`, … |
| clients | `client_id` | `CL-AQ`, `CL-PALARI`, … |
| recipients | `recipient_id` | `REC-<farm>-<tag>` |
| donors | `donor_id` | `DON-<tag>` (register) or `DON-<farm>-<tag>` (lab report) |
| sires | `sire_id` | `SIR-<name>` |
| opu_sessions | `opu_session_id` | `OPU-<date>-<donor>` (register) or `OPU-<farm>-<date>-<n>` (lab report) |
| ivf_lab_batches | `ivf_batch_id` | `IVF-<same suffix>` |
| embryo_transfers | `transfer_id` | `ET-<# ET>` |
| embryos | `embryo_id` | `EMB-<transfer_id>` |
| recipient_treatment_cycles | `cycle_id` | `CYC-<log index>` |
| ai_records | `ai_record_id` | `AI-<n>` |
| client_orders / lines | `order_id` / `order_line_id` | `ORD-<client>` / `<order_id>-L<n>` |

Tags inside IDs have spaces and punctuation replaced by `-`; the `tag` column always holds the tag exactly as written.
