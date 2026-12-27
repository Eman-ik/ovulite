import { lazy, Suspense, type ReactNode } from "react";
import { createBrowserRouter, Navigate, Route, RouterProvider, Routes } from "react-router-dom";
import { AuthProvider } from "@/contexts/AuthContext";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { WorkspaceProvider } from "@/contexts/WorkspaceContext";
import ProtectedRoute from "@/components/ProtectedRoute";
import AppShell from "@/components/shell/AppShell";
import { RequirePermission } from "@/app/RequirePermission";
import { LegacyRedirect } from "@/app/LegacyRedirect";
import { ASK_PATH, useSignupOpen } from "@/lib/publicOptions";
import { RouteByPermission } from "@/app/RouteByPermission";
import type { Permission } from "@/lib/roleRoutes";
import { UnsavedWorkGuard } from "@/components/UnsavedWorkGuard";

// Every screen is its own chunk, so the first visit loads only the page it opens.
const OvuliteLandingPage = lazy(() => import("@/features/landing/OvuliteLandingPage"));
const PublicResultsPage = lazy(() => import("@/features/landing/PublicResultsPage"));
const TrackOrderPage = lazy(() => import("@/features/landing/TrackOrderPage"));
const ForgotPasswordPage = lazy(() => import("@/features/auth/EmailLinkPages").then((m) => ({ default: m.ForgotPasswordPage })));
const ResetPasswordPage = lazy(() => import("@/features/auth/EmailLinkPages").then((m) => ({ default: m.ResetPasswordPage })));
const ConfirmEmailPage = lazy(() => import("@/features/auth/EmailLinkPages").then((m) => ({ default: m.ConfirmEmailPage })));
const LoginPage = lazy(() => import("@/features/auth/LoginPage"));
const SignupPage = lazy(() => import("@/features/auth/SignupPage"));
const AcceptInvitationPage = lazy(() => import("@/features/auth/AcceptInvitationPage"));
const ViewerWelcomePage = lazy(() => import("@/features/auth/ViewerWelcomePage"));
const ChangePasswordPage = lazy(() => import("@/features/auth/ChangePasswordPage"));
const DashboardPage = lazy(() => import("@/features/dashboard/DashboardPage"));
const MatchingPage = lazy(() => import("@/features/matching/MatchingPage"));
const TransfersPage = lazy(() => import("@/features/transfers/TransfersPage"));
const TransferDetailPage = lazy(() => import("@/features/transfers/TransferDetailPage"));
const TransferByEtNumber = lazy(() => import("@/features/transfers/TransferByEtNumber"));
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
const ResearchPage = lazy(() => import("@/features/analytics/ResearchPage"));
// The analysis pages, drawn from the server's counts under the dashboard's filters (DEC-193).
const ExploreOverviewPage = lazy(() => import("@/features/analytics/explore/ExplorePages").then((m) => ({ default: m.ExploreOverviewPage })));
const ExploreChartsPage = lazy(() => import("@/features/analytics/explore/ExplorePages").then((m) => ({ default: m.ExploreChartsPage })));
const ExploreLabPage = lazy(() => import("@/features/analytics/explore/ExplorePages").then((m) => ({ default: m.ExploreLabPage })));
const ExploreTransfersPage = lazy(() => import("@/features/analytics/explore/ExplorePages").then((m) => ({ default: m.ExploreTransfersPage })));
const ExplorePregnancyPage = lazy(() => import("@/features/analytics/explore/ExplorePages").then((m) => ({ default: m.ExplorePregnancyPage })));
const ExploreFarmsPage = lazy(() => import("@/features/analytics/explore/ExplorePages").then((m) => ({ default: m.ExploreFarmsPage })));
const ExploreTechniciansPage = lazy(() => import("@/features/analytics/explore/ExplorePages").then((m) => ({ default: m.ExploreTechniciansPage })));
const ResearchAssistantPage = lazy(() => import("@/features/assistant/ResearchAssistantPage"));
const DataImportPage = lazy(() => import("@/features/data-import/DataImportPage"));
const ReviewFlagsPage = lazy(() => import("@/features/data-import/ReviewFlagsPage"));
const ReportsPage = lazy(() => import("@/features/reports/ReportsPage"));
const UsersSitesPage = lazy(() => import("@/features/settings/UsersSitesPage"));
const MessagesPage = lazy(() => import("@/features/settings/MessagesPage"));
const ActivityPage = lazy(() => import("@/features/activity/ActivityPage"));
const FarmsPage = lazy(() => import("@/features/farms/FarmsPage"));
const FarmDetailPage = lazy(() => import("@/features/farms/FarmDetailPage"));
const SitesPage = lazy(() => import("@/features/farms/SitesPage"));
const ClientsPage = lazy(() => import("@/features/farms/ClientsPages").then((m) => ({ default: m.ClientsPage })));
const ClientDetailPage = lazy(() => import("@/features/farms/ClientsPages").then((m) => ({ default: m.ClientDetailPage })));
const AnimalsPage = lazy(() => import("@/features/animals/AnimalsPage"));
const AnimalDetailPage = lazy(() => import("@/features/animals/AnimalDetailPage"));
const RegisterAnimalPage = lazy(() => import("@/features/animals/RegisterAnimalPage"));
const RecipientDetailPage = lazy(() => import("@/features/recipients/RecipientDetailPage"));
const RecipientsPage = lazy(() => import("@/features/recipients/RecipientsPage"));
const OpuListPage = lazy(() => import("@/features/opu/OpuPages").then((m) => ({ default: m.OpuListPage })));
const OpuDetailPage = lazy(() => import("@/features/opu/OpuPages").then((m) => ({ default: m.OpuDetailPage })));
const NewOpuPage = lazy(() => import("@/features/opu/NewOpuPage"));
const IvfBatchesPage = lazy(() => import("@/features/lab/IvfBatchPages").then((m) => ({ default: m.IvfBatchesPage })));
const IvfBatchDetailPage = lazy(() => import("@/features/lab/IvfBatchPages").then((m) => ({ default: m.IvfBatchDetailPage })));
const EmbryosPage = lazy(() => import("@/features/embryos/EmbryoPages").then((m) => ({ default: m.EmbryosPage })));
const EmbryoDetailPage = lazy(() => import("@/features/embryos/EmbryoPages").then((m) => ({ default: m.EmbryoDetailPage })));
const EmbryoBankPage = lazy(() => import("@/features/embryos/EmbryoBankPage").then((m) => ({ default: m.EmbryoBankPage })));
const PregnancyWorklistPage = lazy(() => import("@/features/pregnancy/PregnancyPages").then((m) => ({ default: m.PregnancyWorklistPage })));
const PregnancyCalendarPage = lazy(() => import("@/features/pregnancy/PregnancyPages").then((m) => ({ default: m.PregnancyCalendarPage })));
const ResultsEntryPage = lazy(() => import("@/features/pregnancy/ResultsEntryPage"));
const NotPregnantPage = lazy(() => import("@/features/pregnancy/NotPregnantPage"));
const PregnancyDetailPage = lazy(() => import("@/features/pregnancy/PregnancyPages").then((m) => ({ default: m.PregnancyDetailPage })));
const QualityIssuesPage = lazy(() => import("@/features/quality/QualityIssuesPage"));
const SettingsPage = lazy(() => import("@/features/settings/SettingsPage"));
const AuditLogPage = lazy(() => import("@/features/settings/AuditLogPage"));
const OrdersPage = lazy(() => import("@/features/orders/OrdersPages").then((m) => ({ default: m.OrdersPage })));
const OrderDetailPage = lazy(() => import("@/features/orders/OrdersPages").then((m) => ({ default: m.OrderDetailPage })));
const InseminationPage = lazy(() => import("@/features/insemination/InseminationPage"));

function gate(node: ReactNode, permission: Permission, what: string) {
  return (
    <RequirePermission permission={permission} what={what}>
      {node}
    </RequirePermission>
  );
}


/** Outsiders make no account unless the deployment opens it (DEC-150): the page they ask on instead. */
function SignupIfOpen() {
  const { open, known } = useSignupOpen();
  if (!known) return <FullPageFallback />;
  return open ? <SignupPage /> : <Navigate to={ASK_PATH} replace />;
}

function FullPageFallback() {
  return (
    <div className="flex h-screen items-center justify-center" role="status">
      <span className="sr-only">Loading…</span>
      <div className="h-8 w-8 animate-spin rounded-full border-4 border-[#596070] border-t-transparent" />
    </div>
  );
}

function AppRoutes() {
  return (
      <ThemeProvider>
        <AuthProvider>
          <WorkspaceProvider>
            <UnsavedWorkGuard />
            <Suspense fallback={<FullPageFallback />}>
              <Routes>
                <Route path="/" element={<OvuliteLandingPage />} />
                <Route path="/landing" element={<OvuliteLandingPage />} />
                {/* The programme's results for anyone, without signing in (SRS FR7.30, DEC-107 step 4). */}
                <Route path="/results" element={<PublicResultsPage />} />
                {/* A client follows an order by its tracking ID, without signing in (DEC-191). */}
                <Route path="/track" element={<TrackOrderPage />} />
                <Route path="/login" element={<LoginPage />} />
                <Route path="/signup" element={<SignupIfOpen />} />
                {/* SRS FR1.10, FR1.24: emailed links. */}
                <Route path="/forgot-password" element={<ForgotPasswordPage />} />
                <Route path="/reset-password" element={<ResetPasswordPage />} />
                <Route path="/confirm-email" element={<ConfirmEmailPage />} />
                <Route path="/invite/:token" element={<AcceptInvitationPage />} />

                {/* Every pre-restructure URL lands on its new home. */}
                <Route path="/app/*" element={<LegacyRedirect />} />

                <Route element={<ProtectedRoute />}>
                  {/* A viewer is an outside prospect (DEC-21): signed in, shown no programme record. */}
                  <Route path="/welcome" element={<ViewerWelcomePage />} />
                  {/* Every signed-in role, viewers included: their own password (SRS FR1.10, FR1.21). */}
                  <Route path="/change-password" element={<ChangePasswordPage />} />

                  {/* The staff app. Viewers are sent to /welcome before the shell loads, so not even its topbar
                      asks the API for anything (PLAN step 2.1). */}
                  <Route element={<RouteByPermission permission="canViewStaffData" otherwise="/welcome" />}>
                  <Route element={<AppShell />}>
                    {/* Overview */}
                    <Route path="/dashboard" element={<DashboardPage />} />
                    <Route path="/activity" element={gate(<ActivityPage />, "canViewRecords", "the worklist")} />

                    {/* Farm operations */}
                    <Route path="/farms" element={gate(<FarmsPage />, "canViewFarmsAndClients", "farms")} />
                    <Route path="/farms/sites" element={gate(<SitesPage />, "canManageUsers", "site management")} />
                    <Route path="/farms/:farmId" element={gate(<FarmDetailPage />, "canViewFarmsAndClients", "farms")} />
                    <Route path="/clients" element={gate(<ClientsPage />, "canViewFarmsAndClients", "clients")} />
                    <Route path="/clients/:clientId" element={gate(<ClientDetailPage />, "canViewFarmsAndClients", "clients")} />
                    <Route path="/animals" element={gate(<AnimalsPage />, "canViewRecords", "animal records")} />
                    <Route
                      path="/animals/new"
                      element={
                        <RequirePermission any={["canEnterLabData", "canEnterETData"]} what="registering animals">
                          <RegisterAnimalPage />
                        </RequirePermission>
                      }
                    />
                    <Route path="/animals/:animalId" element={gate(<AnimalDetailPage />, "canViewRecords", "animal records")} />
                    <Route path="/orders" element={gate(<OrdersPage />, "canViewRecords", "client orders")} />
                    <Route path="/orders/:orderId" element={gate(<OrderDetailPage />, "canViewRecords", "client orders")} />
                    <Route path="/insemination" element={<RequirePermission permission="canEnterETData" what="insemination"><InseminationPage /></RequirePermission>} />
                    <Route path="/insemination/:inseminationId" element={<RequirePermission permission="canEnterETData" what="insemination"><InseminationPage /></RequirePermission>} />

                    {/* Clinical & laboratory. The laboratory is for admins, embryologists and researchers;
                        veterinarians do no lab work (DEC-82). */}
                    {/* The OPU (DEC-178): done at the farm and recorded by the veterinarian or the administrator; the
                        laboratory reads it to take its oocytes on. */}
                    <Route element={<RequirePermission permission="canViewOPU" what="OPU sessions" />}>
                      <Route path="/opu" element={<OpuListPage />} />
                      <Route path="/opu/new" element={gate(<NewOpuPage />, "canRecordOPU", "recording OPU sessions")} />
                      <Route path="/opu/:opuId" element={<OpuDetailPage />} />
                    </Route>
                    <Route element={<RequirePermission permission="canViewLab" what="the laboratory" />}>
                      <Route path="/lab" element={<RouteByPermission permission="canEnterLabData" otherwise="/lab/batches"><LaboratoryPage /></RouteByPermission>} />
                      <Route path="/lab/batches" element={<IvfBatchesPage />} />
                      <Route path="/lab/batches/:batchId" element={<IvfBatchDetailPage />} />
                      <Route path="/lab/oocytes" element={gate(<OocyteProcessingPage />, "canEnterLabData", "oocyte assessment")} />
                      <Route path="/lab/manage" element={gate(<OPUIVFPage />, "canEnterLabData", "editing OPU and IVF records")} />
                      <Route path="/embryos" element={<EmbryosPage />} />
                      <Route path="/embryos/bank" element={<EmbryoBankPage />} />
                      <Route path="/embryos/:embryoId" element={<EmbryoDetailPage />} />
                      <Route path="/quality" element={gate(<QualityControlPage />, "canEnterLabData", "lab quality control")} />
                      <Route path="/quality/issues" element={gate(<QualityIssuesPage />, "canEnterLabData", "the issue queue")} />
                    </Route>
                    <Route path="/recipients" element={gate(<RecipientsPage />, "canViewRecords", "recipient records")} />
                    <Route path="/recipients/:recipientId" element={gate(<RecipientDetailPage />, "canViewRecords", "recipient records")} />
                    <Route path="/treatments" element={gate(<SynchronizationPage />, "canEnterETData", "synchronisation")} />
                    <Route path="/treatments/protocols" element={gate(<ProtocolSchedulesPage />, "canEnterETData", "protocol schedules")} />
                    <Route path="/transfers" element={gate(<TransfersPage />, "canViewRecords", "transfer records")} />
                    <Route path="/transfers/manage" element={gate(<ManageTransfersPage />, "canEnterETData", "editing transfer records")} />
                    <Route path="/transfers/new" element={gate(<TransferFormPage />, "canEnterETData", "recording transfers")} />
                    <Route path="/transfers/by-et/:etNumber" element={gate(<TransferByEtNumber />, "canViewRecords", "transfer records")} />
                    <Route path="/transfers/:id" element={gate(<TransferDetailPage />, "canViewRecords", "transfer records")} />
                    <Route path="/transfers/:id/edit" element={gate(<TransferFormPage />, "canEnterETData", "editing transfers")} />
                    <Route path="/pregnancy" element={gate(<PregnancyWorklistPage />, "canViewRecords", "pregnancy records")} />
                    <Route path="/pregnancy/calendar" element={gate(<PregnancyCalendarPage />, "canViewRecords", "pregnancy records")} />
                    <Route path="/pregnancy/diagnosis" element={gate(<PregnancyDiagnosisPage />, "canEnterETData", "recording pregnancy checks")} />
                    {/* SRS Module 11 (DEC-152): the people who read records. */}
                    <Route path="/matching" element={gate(<MatchingPage />, "canViewRecords", "matching")} />
                    <Route path="/pregnancy/results" element={gate(<ResultsEntryPage />, "canEnterETData", "entering pregnancy results")} />
                    <Route path="/pregnancy/not-pregnant" element={gate(<NotPregnantPage />, "canViewPossibleReasons", "possible reasons")} />
                    <Route path="/pregnancy/:transferId" element={gate(<PregnancyDetailPage />, "canViewRecords", "pregnancy records")} />

                    {/* AI intelligence */}
                    <Route path="/ai/pregnancy-prediction" element={gate(<PregnancyPredictionPage />, "canViewPredictions", "pregnancy prediction")} />
                    <Route path="/ai/model-performance" element={gate(<ModelPerformancePage />, "canViewResearch", "model performance")} />
                    <Route path="/ai/embryo-grading" element={gate(<EmbryoGradingPage />, "canGradeEmbryos", "embryo grading")} />
                    <Route path="/assistant" element={gate(<ResearchAssistantPage />, "canViewAnalytics", "the literature")} />

                    {/* Insights */}
                    <Route path="/analytics" element={gate(<ExploreOverviewPage />, "canViewAnalytics", "analytics")} />
                    <Route path="/analytics/research" element={gate(<ResearchPage />, "canViewResearch", "research analyses")} />
                    <Route path="/analytics/charts" element={gate(<ExploreChartsPage />, "canViewAnalytics", "analytics")} />
                    <Route path="/analytics/lab" element={gate(<ExploreLabPage />, "canViewAnalytics", "analytics")} />
                    <Route path="/analytics/et" element={gate(<ExploreTransfersPage />, "canViewAnalytics", "analytics")} />
                    <Route path="/analytics/pregnancy" element={gate(<ExplorePregnancyPage />, "canViewAnalytics", "analytics")} />
                    <Route path="/analytics/farms" element={gate(<ExploreFarmsPage />, "canViewFarmsAndClients", "the farm comparison")} />
                    <Route path="/analytics/technicians" element={gate(<ExploreTechniciansPage />, "canViewAnalytics", "analytics")} />
                    <Route path="/reports" element={gate(<ReportsPage />, "canExportReports", "reports")} />
                    <Route
                      path="/data/import"
                      element={
                        <RequirePermission permission="canImportData" what="data import (administrators and data managers)">
                          <DataImportPage />
                        </RequirePermission>
                      }
                    />
                    <Route path="/data/review-flags" element={gate(<ReviewFlagsPage />, "canEnterETData", "the review queue")} />

                    {/* Administration */}
                    <Route path="/settings" element={<SettingsPage />} />
                    <Route path="/settings/users" element={gate(<UsersSitesPage />, "canManageUsers", "user management")} />
                    <Route path="/messages" element={gate(<MessagesPage />, "canManageUsers", "viewers' messages")} />
                    <Route path="/audit" element={gate(<AuditLogPage />, "canManageUsers", "the audit log")} />
                  </Route>
                  </Route>
                </Route>

                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </Suspense>
          </WorkspaceProvider>
        </AuthProvider>
      </ThemeProvider>
  );
}

// A data router, so a form can hold the page while it has unsaved changes (SRS USE-12, useBlocker). Every route is
// still declared in AppRoutes above, as descendant routes of this one.
const router = createBrowserRouter([{ path: "*", element: <AppRoutes /> }]);

function App() {
  return <RouterProvider router={router} />;
}

export default App;
