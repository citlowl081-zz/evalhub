import { lazy, Suspense } from "react";
import { Navigate, Route, Routes, useParams } from "react-router-dom";
import { AppShell } from "./layout/AppShell";
import { AccessPage } from "./pages/AccessPage";
import { BenchmarksPage } from "./pages/BenchmarksPage";
import { DatasetsPage } from "./pages/DatasetsPage";
import { ElectricPage } from "./pages/ElectricPage";
import { EvaluatorsPage } from "./pages/EvaluatorsPage";
import { ExperimentsPage } from "./pages/ExperimentsPage";
import { ModelsPage } from "./pages/ModelsPage";
import { StandardsPage } from "./pages/StandardsPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ProjectCatalogPage } from "./pages/ProjectCatalogPage";
import { RagQuickRunPage } from "./pages/RagQuickRunPage";
import { ReportsPage } from "./pages/ReportsPage";
import { RunCreateRedirect } from "./pages/RunCreatePage";
import { RunsPage } from "./pages/RunsPage";
import { TargetsPage } from "./pages/TargetsPage";
import { projectPlatform } from "./projects/platform";
import { useSession } from "./session";

const RunDetailPage = lazy(() => import("./pages/RunDetailPage").then(m => ({default: m.RunDetailPage})));

const TraceRecordsPage = lazy(() => import("./pages/TraceRecordsPage").then(m => ({default: m.TraceRecordsPage})));

const TraceRecordPage = lazy(() => import("./pages/TraceRecordsPage").then(m => ({default: m.TraceRecordPage})));

const TraceAnalysisPage = lazy(() => import("./pages/TraceRecordsPage").then(m => ({default: m.TraceAnalysisPage})));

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

function ReportsGate() {
  const { session } = useSession();
  if (projectPlatform(session?.category) === "RAG") {
    return <Navigate to="/runs" replace />;
  }
  return <ReportsPage />;
}

function ReportRunGate() {
  const { session } = useSession();
  const { runId } = useParams();
  if (projectPlatform(session?.category) === "RAG") {
    return <Navigate to={runId ? `/runs/${runId}` : "/runs"} replace />;
  }
  return <RunDetailPage />;
}

function TraceAnalysisGate() {
  const { session } = useSession();
  if (projectPlatform(session?.category) === "RAG") {
    return <Navigate to="/trace-records" replace />;
  }
  return <TraceAnalysisPage />;
}

function TracesEntry() {
  const { session } = useSession();
  const to = projectPlatform(session?.category) === "RAG" ? "/trace-records" : "/trace-records/analysis";
  return <Navigate to={to} replace />;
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
        <Route index element={<OverviewPage />} />
        <Route path="overview" element={<Navigate to="/" replace />} />
        <Route path="datasets" element={<DatasetsPage />} />
        <Route path="trace-records" element={<TraceRecordsPage />} />
        <Route path="trace-records/analysis" element={<TraceAnalysisGate />} />
        <Route path="trace-records/:traceId" element={<TraceRecordPage />} />
        <Route path="targets" element={<TargetsPage />} />
        <Route path="benchmarks" element={<BenchmarksPage />} />
        <Route path="evaluators" element={<EvaluatorsPage />} />
        <Route path="models" element={<ModelsPage />} />
        <Route path="standards" element={<StandardsPage />} />
        <Route path="runs/new/rag" element={<RagQuickRunGate />} />
        <Route path="runs/new" element={<RunCreateRedirect />} />
        <Route path="runs" element={<RunsPage />} />
        <Route path="runs/:runId" element={<RunDetailPage />} />
        <Route path="reports" element={<ReportsGate />} />
        <Route path="reports/:runId" element={<ReportRunGate />} />
        <Route path="traces" element={<TracesEntry />} />
        <Route path="experiments" element={<ExperimentsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
    </Suspense>
  );
}
