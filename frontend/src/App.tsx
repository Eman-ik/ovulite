import { lazy, Suspense, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "@/contexts/AuthContext";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { WorkspaceProvider } from "@/contexts/WorkspaceContext";
import ProtectedRoute from "@/components/ProtectedRoute";
import AppShell from "@/components/shell/AppShell";
import { RequirePermission } from "@/app/RequirePermission";
import { LegacyRedirect } from "@/app/LegacyRedirect";
import { Pending } from "@/app/Pending";
import type { Permission } from "@/lib/roleRoutes";

// Every screen is its own chunk, so the first visit loads only the page it opens.
const OvuliteLandingPage = lazy(() => import("@/features/landing/OvuliteLandingPage"));
const LoginPage = lazy(() => import("@/features/auth/LoginPage"));
const SignupPage = lazy(() => import("@/features/auth/SignupPage"));
const DashboardPage = lazy(() => import("@/features/dashboard/DashboardPage"));
const TransferRecordsPage = lazy(() => import("@/features/transfers/TransferRecordsPage"));
const TransferDetailPage = lazy(() => import("@/features/transfers/TransferDetailPage"));
const ManageTransfersPage = lazy(() => import("@/features/transfers/ManageTransfersPage"));
const TransferFormPage = lazy(() => import("@/features/transfers/TransferFormPage"));
const PregnancyDiagnosisPage = lazy(() => import("@/features/pregnancy/PregnancyDiagnosisPage"));
const SynchronizationPage = lazy(() => import("@/features/treatments/SynchronizationPage"));
const ProtocolSchedulesPage = lazy(() => import("@/features/treatments/ProtocolSchedulesPage"));
const LaboratoryPage = lazy(() => import("@/features/lab/LaboratoryPage"));
const OPUIVFPage = lazy(() => import("@/features/lab/OPUIVFPage"));
const OocyteProcessingPage = lazy(() => import("@/features/lab/OocyteProcessingPage"));
const QualityControlPage = lazy(() => import("@/features/quality/QualityControlPage"));
const PregnancyPredictionPage = lazy(() => import("@/features/ai/PregnancyPredictionPage"));
const EmbryoGradingPage = lazy(() => import("@/features/ai/EmbryoGradingPage"));
const ModelPerformancePage = lazy(() => import("@/features/ai/ModelPerformancePage"));
const AnalyticsPage = lazy(() => import("@/features/analytics/AnalyticsPage"));
const ResearchPage = lazy(() => import("@/features/analytics/ResearchPage"));
const ResearchAssistantPage = lazy(() => import("@/features/assistant/ResearchAssistantPage"));
const DataImportPage = lazy(() => import("@/features/data-import/DataImportPage"));
const ReportsPage = lazy(() => import("@/features/reports/ReportsPage"));
const UsersSitesPage = lazy(() => import("@/features/settings/UsersSitesPage"));
const ClientOrdersPage = lazy(() => import("@/features/planned/PlannedPages").then((m) => ({ default: m.ClientOrdersPage })));
const InseminationPage = lazy(() => import("@/features/planned/PlannedPages").then((m) => ({ default: m.InseminationPage })));
const DecisionSupportPage = lazy(() => import("@/features/planned/PlannedPages").then((m) => ({ default: m.DecisionSupportPage })));

function gate(node: ReactNode, permission: Permission, what: string) {
  return (
    <RequirePermission permission={permission} what={what}>
      {node}
    </RequirePermission>
  );
}

const pending = (title: string, phase: number) => <Pending title={title} phase={phase} />;

function FullPageFallback() {
  return (
    <div className="flex h-screen items-center justify-center" role="status">
      <span className="sr-only">Loading…</span>
      <div className="h-8 w-8 animate-spin rounded-full border-4 border-[#596070] border-t-transparent" />
    </div>
  );
}

function App() {
  return (
    <BrowserRouter>
      <ThemeProvider>
        <AuthProvider>
          <WorkspaceProvider>
            <Suspense fallback={<FullPageFallback />}>
              <Routes>
                <Route path="/" element={<OvuliteLandingPage />} />
                <Route path="/landing" element={<OvuliteLandingPage />} />
                <Route path="/login" element={<LoginPage />} />
                <Route path="/signup" element={<SignupPage />} />

                {/* Every pre-restructure URL lands on its new home. */}
                <Route path="/app/*" element={<LegacyRedirect />} />

                <Route element={<ProtectedRoute />}>
                  <Route element={<AppShell />}>
                    {/* Overview */}
                    <Route path="/dashboard" element={<DashboardPage />} />
                    <Route path="/activity" element={pending("Activity & Tasks", 3)} />

                    {/* Farm operations */}
                    <Route path="/farms" element={pending("Farms & Clients", 3)} />
                    <Route path="/farms/:farmId" element={pending("Farm", 3)} />
                    <Route path="/clients" element={pending("Clients", 3)} />
                    <Route path="/clients/:clientId" element={pending("Client", 3)} />
                    <Route path="/animals" element={pending("Animal Registry", 3)} />
                    <Route path="/animals/new" element={pending("Register animal", 3)} />
                    <Route path="/animals/:animalId" element={pending("Animal", 3)} />
                    <Route path="/orders" element={<ClientOrdersPage />} />
                    <Route path="/orders/:orderId" element={<ClientOrdersPage />} />
                    <Route path="/insemination" element={<InseminationPage />} />
                    <Route path="/insemination/:inseminationId" element={<InseminationPage />} />

                    {/* Clinical & laboratory */}
                    <Route path="/opu" element={gate(<OPUIVFPage />, "canEnterLabData", "OPU sessions")} />
                    <Route path="/opu/new" element={pending("New OPU session", 4)} />
                    <Route path="/opu/:opuId" element={pending("OPU session", 4)} />
                    <Route path="/lab" element={gate(<LaboratoryPage />, "canEnterLabData", "the laboratory board")} />
                    <Route path="/lab/batches" element={pending("IVF batches", 4)} />
                    <Route path="/lab/batches/:batchId" element={pending("IVF batch", 4)} />
                    <Route path="/lab/oocytes" element={gate(<OocyteProcessingPage />, "canEnterLabData", "oocyte assessment")} />
                    <Route path="/embryos" element={pending("Embryos", 4)} />
                    <Route path="/embryos/:embryoId" element={pending("Embryo", 4)} />
                    <Route path="/recipients" element={pending("Recipients", 4)} />
                    <Route path="/recipients/:recipientId" element={pending("Recipient", 4)} />
                    <Route path="/treatments" element={gate(<SynchronizationPage />, "canEnterETData", "synchronisation")} />
                    <Route path="/treatments/protocols" element={gate(<ProtocolSchedulesPage />, "canEnterETData", "protocol schedules")} />
                    <Route path="/transfers" element={<TransferRecordsPage />} />
                    <Route path="/transfers/manage" element={gate(<ManageTransfersPage />, "canEnterETData", "editing transfer records")} />
                    <Route path="/transfers/new" element={gate(<TransferFormPage />, "canEnterETData", "recording transfers")} />
                    <Route path="/transfers/:id" element={<TransferDetailPage />} />
                    <Route path="/transfers/:id/edit" element={gate(<TransferFormPage />, "canEnterETData", "editing transfers")} />
                    <Route path="/pregnancy" element={pending("Pregnancy Monitoring", 4)} />
                    <Route path="/pregnancy/calendar" element={pending("Pregnancy check calendar", 4)} />
                    <Route path="/pregnancy/diagnosis" element={gate(<PregnancyDiagnosisPage />, "canEnterETData", "recording pregnancy checks")} />
                    <Route path="/pregnancy/:transferId" element={pending("Pregnancy follow-up", 4)} />

                    {/* AI intelligence */}
                    <Route path="/ai/pregnancy-prediction" element={gate(<PregnancyPredictionPage />, "canViewPredictions", "pregnancy prediction")} />
                    <Route path="/ai/model-performance" element={gate(<ModelPerformancePage />, "canViewResearch", "model performance")} />
                    <Route path="/ai/embryo-grading" element={gate(<EmbryoGradingPage />, "canGradeEmbryos", "embryo grading")} />
                    <Route path="/quality" element={gate(<QualityControlPage />, "canEnterLabData", "quality control")} />
                    <Route path="/quality/issues" element={pending("Quality issue queue", 5)} />
                    <Route path="/assistant" element={<ResearchAssistantPage />} />
                    <Route path="/intelligence" element={<DecisionSupportPage />} />

                    {/* Insights */}
                    <Route path="/analytics" element={gate(<AnalyticsPage />, "canViewAnalytics", "analytics")} />
                    <Route path="/analytics/research" element={gate(<ResearchPage />, "canViewResearch", "research analyses")} />
                    <Route path="/analytics/:section" element={gate(pending("Analytics", 5), "canViewAnalytics", "analytics")} />
                    <Route path="/reports" element={gate(<ReportsPage />, "canExportReports", "reports")} />
                    <Route
                      path="/data/import"
                      element={
                        <RequirePermission any={["canEnterLabData", "canEnterETData"]} what="data import">
                          <DataImportPage />
                        </RequirePermission>
                      }
                    />

                    {/* Administration */}
                    <Route path="/settings" element={pending("Settings", 6)} />
                    <Route path="/settings/users" element={gate(<UsersSitesPage />, "canManageUsers", "user management")} />
                    <Route path="/audit" element={gate(pending("Audit Logs", 6), "canManageUsers", "the audit log")} />
                  </Route>
                </Route>

                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </Suspense>
          </WorkspaceProvider>
        </AuthProvider>
      </ThemeProvider>
    </BrowserRouter>
  );
}

export default App;
