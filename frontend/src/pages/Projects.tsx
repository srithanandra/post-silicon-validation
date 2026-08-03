import { useEffect, useState } from "react";
import { getProject } from "../api";
import type { Project } from "../types";
import PageHeader from "../components/PageHeader";

export default function Projects() {
  const [project, setProject] = useState<Project | null>(null);

  useEffect(() => {
    getProject().then(setProject);
  }, []);

  return (
    <>
      <PageHeader title="Projects" projectName={project?.name ?? "postsiliconf1"} />
      <div className="card">
        <div className="card-title">Active Projects</div>
        <div className="peripheral-row">
          <div>
            <div className="peripheral-name">{project?.name ?? "postsiliconf1"}</div>
            <div className="peripheral-desc">{project?.target.name ?? "STM32F103C8T6"} — {project?.target.family ?? ""}</div>
          </div>
          <span className="status-badge status-pass">Active</span>
        </div>
      </div>
    </>
  );
}
