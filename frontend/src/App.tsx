import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { ThemeProvider } from "./contexts/ThemeContext";
import { ExplorerPage } from "./pages/ExplorerPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PlaceholderPage } from "./pages/PlaceholderPage";
import { QualityPage } from "./pages/QualityPage";
import { UploadPage } from "./pages/UploadPage";

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route path="/" element={<Navigate to="/overview" replace />} />
            <Route path="/overview" element={<OverviewPage />} />
            <Route
              path="/visualizations"
              element={
                <PlaceholderPage
                  section="CORE ANALYTICS"
                  title="Visualizations"
                  description="Interactive category deep-dives, inventory health heatmaps, wastage diagnostics, and sales distributions will appear here."
                />
              }
            />
            <Route path="/upload" element={<UploadPage />} />
            <Route path="/quality" element={<QualityPage />} />
            <Route path="/explorer" element={<ExplorerPage />} />
            <Route
              path="/statistics"
              element={
                <PlaceholderPage
                  section="ADVANCED INTELLIGENCE"
                  title="Statistical analysis"
                  description="Explore descriptive distributions, IQR/Z-score anomalies, and cross-metric correlations powered by SciPy."
                />
              }
            />
            <Route
              path="/hypothesis-testing"
              element={
                <PlaceholderPage
                  section="ADVANCED INTELLIGENCE"
                  title="Hypothesis testing"
                  description="Run ANOVA, Kruskal-Wallis, and branch/city benchmark significance tests on live operational metrics."
                />
              }
            />
            <Route
              path="/ai-analyst"
              element={
                <PlaceholderPage
                  section="ADVANCED INTELLIGENCE"
                  title="AI data analyst"
                  description="Automated executive briefings, shrinkage root-cause synthesis, and Gemini-powered decision support."
                />
              }
            />
            <Route
              path="/ask-your-data"
              element={
                <PlaceholderPage
                  section="ADVANCED INTELLIGENCE"
                  title="Ask your data"
                  description="Ask natural-language business questions backed by verified MySQL metrics and visual explanations."
                />
              }
            />
            <Route path="*" element={<Navigate to="/overview" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ThemeProvider>
  );
};

export default App;
