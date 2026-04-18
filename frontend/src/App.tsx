import { lazy, Suspense } from "react";
import { Navigate, Route, BrowserRouter as Router, Routes } from "react-router-dom";

import { ErrorBoundary } from "./components/system/ErrorBoundary";
import { LoadingState } from "./components/system/LoadingState";

const DashboardPage = lazy(() => import("./pages/Dashboard").then((module) => ({ default: module.DashboardPage })));
const TitleScreenPage = lazy(() => import("./pages/TitleScreen").then((module) => ({ default: module.TitleScreenPage })));
const MainMenuPage = lazy(() => import("./pages/MainMenu").then((module) => ({ default: module.MainMenuPage })));
const SeasonSetupPage = lazy(() => import("./pages/SeasonSetup").then((module) => ({ default: module.SeasonSetupPage })));
const SeasonStatsPage = lazy(() => import("./pages/SeasonStats").then((module) => ({ default: module.SeasonStatsPage })));
const LoadActiveSeasonPage = lazy(() =>
  import("./pages/LoadActiveSeason").then((module) => ({ default: module.LoadActiveSeasonPage })),
);
const UniverseArchivePage = lazy(() =>
  import("./pages/UniverseArchive").then((module) => ({ default: module.UniverseArchivePage })),
);
const LeaderboardsPage = lazy(() =>
  import("./pages/Leaderboards").then((module) => ({ default: module.LeaderboardsPage })),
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
              <ErrorBoundary fallbackTitle="Title Error">
                <TitleScreenPage />
              </ErrorBoundary>
            )}
          />
          <Route
            path="/menu"
            element={(
              <ErrorBoundary fallbackTitle="Menu Error">
                <MainMenuPage />
              </ErrorBoundary>
            )}
          />
          <Route
            path="/new-season"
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
            path="/history"
            element={(
              <ErrorBoundary fallbackTitle="Universe Error">
                <UniverseArchivePage />
              </ErrorBoundary>
            )}
          />
          <Route
            path="/leaderboards"
            element={(
              <ErrorBoundary fallbackTitle="Leaderboard Error">
                <LeaderboardsPage />
              </ErrorBoundary>
            )}
          />
          <Route
            path="/load-season"
            element={(
              <ErrorBoundary fallbackTitle="Load Error">
                <LoadActiveSeasonPage />
              </ErrorBoundary>
            )}
          />
          <Route path="/universe" element={<Navigate to="/history" replace />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </Router>
  );
}

export default App;
