import { NavLink, Outlet, Route, Routes } from "react-router-dom";
import { AthletePage } from "./pages/AthletePage";
import { ComparePage } from "./pages/ComparePage";
import { HomePage } from "./pages/HomePage";
import { SessionOverviewPage } from "./pages/SessionOverviewPage";
import { ReviewPage } from "./pages/ReviewPage";
import { SessionPage } from "./pages/SessionPage";
import { SettingsPage } from "./pages/SettingsPage";
import { WithdrawPage } from "./pages/WithdrawPage";

function CoachLayout() {
  return (
    <div className="shell">
      <header>
        <span className="brand">Posture Lab</span>
        <nav>
          <NavLink to="/" end>
            Home
          </NavLink>
          <NavLink to="/settings">Settings</NavLink>
        </nav>
        <p className="scope-line">Prototype 1 · Basic descriptive review of visible posture</p>
      </header>
      <main>
        <Outlet />
      </main>
    </div>
  );
}

export function App() {
  return (
    <Routes>
      {/* The withdrawal page sits outside the coach layout: no navigation into coach screens. */}
      <Route path="/withdraw" element={<WithdrawPage />} />
      <Route element={<CoachLayout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/athletes/:participantId" element={<AthletePage />} />
        <Route path="/sessions/:sessionId" element={<SessionPage />} />
        <Route path="/recordings/:recordingId/review" element={<ReviewPage />} />
        <Route path="/sessions/:sessionId/overview" element={<SessionOverviewPage />} />
        <Route path="/compare" element={<ComparePage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
    </Routes>
  );
}
