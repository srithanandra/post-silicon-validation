interface PageHeaderProps {
  title: string;
  projectName: string;
  onRefresh?: () => void;
}

export default function PageHeader({ title, projectName, onRefresh }: PageHeaderProps) {
  return (
    <div className="page-header">
      <div className="page-header-left">
        <h1 className="page-title">{title}</h1>
        <span className="project-badge">{projectName}</span>
      </div>
      <div className="page-header-actions">
        {onRefresh && (
          <button className="icon-btn" onClick={onRefresh} title="Refresh">
            ↻
          </button>
        )}
        <div className="avatar">VS</div>
      </div>
    </div>
  );
}
