import { lazy, Suspense } from "react";
import { Navigate, Route, BrowserRouter as Router, Routes } from "react-router-dom";

import { ErrorBoundary } from "./components/system/ErrorBoundary";
import { LoadingState } from "./components/system/LoadingState";

const DashboardPage = lazy(() => import("./pages/Dashboard").then((module) => ({ default: module.DashboardPage })));
const SeasonSetupPage = lazy(() => import("./pages/SeasonSetup").then((module) => ({ default: module.SeasonSetupPage })));
const SeasonStatsPage = lazy(() => import("./pages/SeasonStats").then((module) => ({ default: module.SeasonStatsPage })));
const UniverseArchivePage = lazy(() =>
  import("./pages/UniverseArchive").then((module) => ({ default: module.UniverseArchivePage })),
);

function PageFallback() {
  return (
    <div className="mx-auto w-full max-w-6xl p-4">
      <section className="card-shell p-3">
        <LoadingState label="Loading page..." />
      </section>
    </div>
  );
}

function App() {
  return (
    <Router>
      <Suspense fallback={<PageFallback />}>
        <Routes>
          <Route
            path="/"
            element={(
              <ErrorBoundary fallbackTitle="Setup Error">
                <SeasonSetupPage />
              </ErrorBoundary>
            )}
          />
          <Route
            path="/dashboard/:seasonId"
            element={(
              <ErrorBoundary fallbackTitle="Dashboard Error">
                <DashboardPage />
              </ErrorBoundary>
            )}
          />
          <Route
            path="/stats/:seasonId"
            element={(
              <ErrorBoundary fallbackTitle="Stats Error">
                <SeasonStatsPage />
              </ErrorBoundary>
            )}
          />
          <Route
            path="/universe"
            element={(
              <ErrorBoundary fallbackTitle="Universe Error">
                <UniverseArchivePage />
              </ErrorBoundary>
            )}
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </Router>
  );
}

export default App;
