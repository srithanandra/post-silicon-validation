import { useEffect, useState } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import Sidebar from "./components/Sidebar";
import PeripheralRail from "./components/PeripheralRail";
import ChatDock from "./components/ChatDock";
import ProjectOverview from "./pages/ProjectOverview";
import PeripheralDashboard from "./pages/PeripheralDashboard";
import History from "./pages/History";
import Projects from "./pages/Projects";
import Agents from "./pages/Agents";
import Knowledge from "./pages/Knowledge";
import { getPeripherals, getProject } from "./api";
import type { PeripheralCategory } from "./types";

function PeripheralLayout({ categories, targetName }: { categories: PeripheralCategory[]; targetName: string }) {
  const location = useLocation();
  const activeId = location.pathname.split("/").pop() || "i2c";
  return (
    <>
      <PeripheralRail categories={categories} targetName={targetName} activeId={activeId} />
      <div className="content"><PeripheralDashboard /></div>
    </>
  );
}

export default function App() {
  const [projectName, setProjectName] = useState("postsiliconf1");
  const [targetName, setTargetName] = useState("STM32F103C8T6");
  const [categories, setCategories] = useState<PeripheralCategory[]>([]);

  useEffect(() => {
    getProject().then((p) => {
      setProjectName(p.name);
      setTargetName(p.target.name);
    });
    getPeripherals().then((r) => setCategories(r.categories));
  }, []);

  return (
    <div className="app-shell">
      <Sidebar projectName={projectName} />
      <div className="main-area">
        <Routes>
          <Route
            path="/peripheral/:id"
            element={<PeripheralLayout categories={categories} targetName={targetName} />}
          />
          <Route
            path="/peripheral"
            element={<PeripheralLayout categories={categories} targetName={targetName} />}
          />
          <Route path="/history" element={<div className="content"><History /></div>} />
          <Route path="/projects" element={<div className="content"><Projects /></div>} />
          <Route path="/agents" element={<div className="content"><Agents /></div>} />
          <Route path="/knowledge" element={<div className="content"><Knowledge /></div>} />
          <Route path="/" element={<div className="content"><ProjectOverview /></div>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </div>
      <ChatDock />
    </div>
  );
}
