import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./layout/AppShell";
import { AccessPage } from "./pages/AccessPage";
import { BenchmarksPage } from "./pages/BenchmarksPage";
import { DatasetsPage } from "./pages/DatasetsPage";
import { EvaluatorsPage } from "./pages/EvaluatorsPage";
import { ExperimentsPage } from "./pages/ExperimentsPage";
import { ModelsPage } from "./pages/ModelsPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ReportsPage } from "./pages/ReportsPage";
import { RunCreatePage } from "./pages/RunCreatePage";
import { RunDetailPage } from "./pages/RunDetailPage";
import { RunsPage } from "./pages/RunsPage";
import { TargetsPage } from "./pages/TargetsPage";
import { TracePage } from "./pages/TracePage";
import { useSession } from "./session";

function Protected() {
  const { session } = useSession();
  if (!session) {
    return <Navigate to="/access" replace />;
  }
  return <AppShell />;
}

export function App() {
  return (
    <Routes>
      <Route path="/access" element={<AccessPage />} />
      <Route element={<Protected />}>
        <Route index element={<OverviewPage />} />
        <Route path="datasets" element={<DatasetsPage />} />
        <Route path="targets" element={<TargetsPage />} />
        <Route path="benchmarks" element={<BenchmarksPage />} />
        <Route path="evaluators" element={<EvaluatorsPage />} />
        <Route path="models" element={<ModelsPage />} />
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
