import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./components/auth/ProtectedRoute";
import { AppShell } from "./components/layout/AppShell";
import { AuthProvider } from "./contexts/AuthContext";
import { ThemeProvider } from "./contexts/ThemeContext";
import { AiAnalystPage } from "./pages/AiAnalystPage";
import { ExplorerPage } from "./pages/ExplorerPage";
import { HypothesisPage } from "./pages/HypothesisPage";
import { LoginPage } from "./pages/LoginPage";
import { OverviewPage } from "./pages/OverviewPage";
import { QualityPage } from "./pages/QualityPage";
import { SignupPage } from "./pages/SignupPage";
import { StatisticsPage } from "./pages/StatisticsPage";
import { UploadPage } from "./pages/UploadPage";
import { VisualizationsPage } from "./pages/VisualizationsPage";

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/signup" element={<SignupPage />} />

            <Route
              element={
                <ProtectedRoute>
                  <AppShell />
                </ProtectedRoute>
              }
            >
              <Route path="/" element={<Navigate to="/overview" replace />} />
              <Route path="/overview" element={<OverviewPage />} />
              <Route path="/visualizations" element={<VisualizationsPage />} />
              <Route path="/upload" element={<UploadPage />} />
              <Route path="/quality" element={<QualityPage />} />
              <Route path="/explorer" element={<ExplorerPage />} />
              <Route path="/statistics" element={<StatisticsPage />} />
              <Route path="/hypothesis-testing" element={<HypothesisPage />} />
              <Route path="/ai-analyst" element={<AiAnalystPage />} />
              <Route path="/ask-your-data" element={<AiAnalystPage />} />
              <Route path="*" element={<Navigate to="/overview" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
};

export default App;
