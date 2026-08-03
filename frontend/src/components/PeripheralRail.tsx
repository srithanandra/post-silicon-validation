import { useNavigate } from "react-router-dom";
import type { PeripheralCategory } from "../types";

const COLOR_MAP: Record<string, string> = {
  blue: "#3b82f6",
  green: "#22c55e",
  purple: "#a855f7",
  amber: "#f59e0b",
  cyan: "#06b6d4",
};

const ICON_MAP: Record<string, string> = {
  flash: "💾",
  sram: "🧠",
  gpio: "📌",
  usart: "📡",
  spi: "🔗",
  i2c: "🔌",
  usb: "🔋",
  bxcan: "🚌",
  adc: "📊",
  timers: "⏱",
  rcc: "🕐",
  dma: "↔️",
  rtc: "📅",
  watchdog: "🐕",
  identification: "🆔",
};

interface PeripheralRailProps {
  categories: PeripheralCategory[];
  targetName: string;
  activeId?: string;
}

export default function PeripheralRail({ categories, targetName, activeId }: PeripheralRailProps) {
  const navigate = useNavigate();

  return (
    <div className="peripheral-rail">
      <div className="rail-header">
        <div className="rail-header-title">Peripherals</div>
        <div className="rail-header-sub">{targetName}</div>
        <div className="rail-tabs">
          <button className="rail-tab active">Documents</button>
          <button className="rail-tab">Catalogue</button>
        </div>
      </div>
      {categories.map((cat) => (
        <div key={cat.category} className="rail-category">
          <div className="rail-category-header">
            <span className="dot" style={{ background: COLOR_MAP[cat.color] ?? "#64748b" }} />
            {cat.category}
            <span style={{ marginLeft: "auto", color: "var(--text-muted)", fontWeight: 400 }}>
              {cat.items.length}
            </span>
          </div>
          {cat.items.map((item) => (
            <div
              key={item.id}
              className={`rail-item${activeId === item.id ? " active" : ""}`}
              onClick={() => navigate(`/peripheral/${item.id}`)}
            >
              <div
                className="rail-item-icon"
                style={{ background: `${COLOR_MAP[cat.color] ?? "#64748b"}22` }}
              >
                {ICON_MAP[item.id] ?? "⚙️"}
              </div>
              <div className="rail-item-info">
                <div className="rail-item-name">{item.name}</div>
                <div className="rail-item-bus">{item.bus}</div>
              </div>
              <div className="rail-item-count">{item.check_count}</div>
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}
