import { Navigate, Route, BrowserRouter as Router, Routes } from "react-router-dom";

import { DashboardPage } from "./pages/Dashboard";
import { SeasonSetupPage } from "./pages/SeasonSetup";
import { SeasonStatsPage } from "./pages/SeasonStats";

function App() {
  return (
    <Router>
      <Routes>
        <Route path="/" element={<SeasonSetupPage />} />
        <Route path="/dashboard/:seasonId" element={<DashboardPage />} />
        <Route path="/stats/:seasonId" element={<SeasonStatsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Router>
  );
}

export default App;
