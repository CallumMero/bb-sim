import { Navigate, Route, BrowserRouter as Router, Routes } from "react-router-dom";

import { DashboardPage } from "./pages/Dashboard";
import { SeasonSetupPage } from "./pages/SeasonSetup";
import { SeasonStatsPage } from "./pages/SeasonStats";
import { UniverseArchivePage } from "./pages/UniverseArchive";
import { ErrorBoundary } from "./components/system/ErrorBoundary";

function App() {
  return (
    <Router>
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
    </Router>
  );
}

export default App;
