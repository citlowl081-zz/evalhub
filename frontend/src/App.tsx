import { ElectricPage } from "./pages/ElectricPage";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./layout/AppShell";
import { AccessPage } from "./pages/AccessPage";
import { BenchmarksPage } from "./pages/BenchmarksPage";
import { DatasetsPage } from "./pages/DatasetsPage";
import { EvaluatorsPage } from "./pages/EvaluatorsPage";
import { ExperimentsPage } from "./pages/ExperimentsPage";
import { ModelsPage } from "./pages/ModelsPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ProjectCatalogPage } from "./pages/ProjectCatalogPage";
import { ReportsPage } from "./pages/ReportsPage";
import { RagQuickRunPage } from "./pages/RagQuickRunPage";
import { RunCreatePage } from "./pages/RunCreatePage";
import { RunDetailPage } from "./pages/RunDetailPage";
import { RunsPage } from "./pages/RunsPage";
import { TargetsPage } from "./pages/TargetsPage";
import { TracePage } from "./pages/TracePage";
import { TraceRecordPage, TraceRecordsPage } from "./pages/TraceRecordsPage";
import { useSession } from "./session";

function ProjectCatalogRoute() {
  const { session } = useSession();
  if (!session) {
    return <Navigate to="/login" replace />;
  }
  return <ProjectCatalogPage />;
}

function LoginGate() {
  const { session } = useSession();
  if (session?.projectId) {
    return <Navigate to="/" replace />;
  }
  if (session) {
    return <Navigate to="/projects" replace />;
  }
  return <AccessPage />;
}

function ProjectGate() {
  const { session } = useSession();
  if (!session) {
    return <Navigate to="/login" replace />;
  }
  if (!session.projectId) {
    return <Navigate to="/projects" replace />;
  }
  return <AppShell />;
}

export function App() {
  return (
    <Routes>
      <Route path="/electric-review" element={<ElectricPage />} />
      <Route path="/login" element={<LoginGate />} />
      <Route path="/access" element={<Navigate to="/login" replace />} />
      <Route path="/projects" element={<ProjectCatalogRoute />} />
      <Route element={<ProjectGate />}>
        <Route index element={<OverviewPage />} />
        <Route path="overview" element={<Navigate to="/" replace />} />
        <Route path="datasets" element={<DatasetsPage />} />
        <Route path="trace-records" element={<TraceRecordsPage />} />
        <Route path="trace-records/:traceId" element={<TraceRecordPage />} />
        <Route path="targets" element={<TargetsPage />} />
        <Route path="benchmarks" element={<BenchmarksPage />} />
        <Route path="evaluators" element={<EvaluatorsPage />} />
        <Route path="models" element={<ModelsPage />} />
        <Route path="runs/new/rag" element={<RagQuickRunPage />} />
        <Route path="runs/new" element={<RunCreatePage />} />
        <Route path="runs" element={<RunsPage />} />
        <Route path="runs/:runId" element={<RunDetailPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="traces" element={<TracePage />} />
        <Route path="experiments" element={<ExperimentsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
