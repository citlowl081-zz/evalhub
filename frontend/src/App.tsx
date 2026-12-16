import { lazy, Suspense } from "react";
import { ElectricPage } from "./pages/ElectricPage";
import { RagQuickRunPage } from "./pages/RagQuickRunPage";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./layout/AppShell";
import { AccessPage } from "./pages/AccessPage";
import { BenchmarksPage } from "./pages/BenchmarksPage";
import { DatasetsPage } from "./pages/DatasetsPage";
import { EvaluatorsPage } from "./pages/EvaluatorsPage";
import { ExperimentsPage } from "./pages/ExperimentsPage";
import { ModelsPage } from "./pages/ModelsPage";
import { StandardsPage } from "./pages/StandardsPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ProjectCatalogPage } from "./pages/ProjectCatalogPage";
import { RunCreateRedirect } from "./pages/RunCreatePage";
import { RunsPage } from "./pages/RunsPage";
import { TargetsPage } from "./pages/TargetsPage";
import { TracePage } from "./pages/TracePage";
import { projectPlatform } from "./projects/platform";
import { useSession } from "./session";

const RunDetailPage = lazy(() => import("./pages/RunDetailPage").then(m => ({default: m.RunDetailPage})));

const TraceRecordsPage = lazy(() => import("./pages/TraceRecordsPage").then(m => ({default: m.TraceRecordsPage})));

const TraceRecordPage = lazy(() => import("./pages/TraceRecordsPage").then(m => ({default: m.TraceRecordPage})));

function LoginGate() {
  const { session } = useSession();
  if (session) {
    return <Navigate to="/" replace />;
  }
  return <AccessPage />;
}

function RagQuickRunGate() {
  const { session } = useSession();
  const platform = projectPlatform(session?.category);
  if (platform && platform !== "RAG") {
    return <Navigate to="/runs" replace />;
  }
  return <RagQuickRunPage />;
}

function ProjectGate() {
  const { session } = useSession();
  if (!session) {
    return <Navigate to="/login" replace />;
  }
  if (!session.projectId) {
    return <ProjectCatalogPage />;
  }
  return <AppShell />;
}

export function App() {
  return (
    <Suspense fallback={<p role="status">页面加载中…</p>}>
    <Routes>
      <Route path="/electric-review" element={<ElectricPage />} />
      <Route path="/login" element={<LoginGate />} />
      <Route path="/access" element={<Navigate to="/login" replace />} />
      <Route path="/projects" element={<Navigate to="/" replace />} />
      <Route element={<ProjectGate />}>
        <Route path="runs/new/rag" element={<RagQuickRunGate />} />
        <Route index element={<OverviewPage />} />
        <Route path="overview" element={<Navigate to="/" replace />} />
        <Route path="datasets" element={<DatasetsPage />} />
        <Route path="trace-records" element={<TraceRecordsPage />} />
        <Route path="trace-records/analysis" element={<TracePage />} />
        <Route path="trace-records/:traceId" element={<TraceRecordPage />} />
        <Route path="targets" element={<TargetsPage />} />
        <Route path="benchmarks" element={<BenchmarksPage />} />
        <Route path="evaluators" element={<EvaluatorsPage />} />
        <Route path="models" element={<ModelsPage />} />
        <Route path="standards" element={<StandardsPage />} />
        <Route path="runs/new" element={<RunCreateRedirect />} />
        <Route path="runs" element={<RunsPage />} />
        <Route path="runs/:runId" element={<RunDetailPage />} />
        <Route path="reports" element={<Navigate to="/runs" replace />} />
        <Route path="reports/:runId" element={<RunDetailPage />} />
        <Route path="traces" element={<Navigate to="/trace-records" replace />} />
        <Route path="experiments" element={<ExperimentsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
    </Suspense>
  );
}
