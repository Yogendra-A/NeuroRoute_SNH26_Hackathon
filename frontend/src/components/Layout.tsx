import type { ReactNode } from "react";
import { Activity, Cpu, GitBranch, Settings as SettingsIcon, Sliders } from "lucide-react";

export type NavTab = "playground" | "inspector" | "benchmark" | "settings";

interface LayoutProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  provider: string;
  dataMode: "simulated" | "live";
  children: ReactNode;
}

const NAV_ITEMS: { id: NavTab; label: string; icon: typeof Cpu }[] = [
  { id: "playground", label: "Inference Playground", icon: GitBranch },
  { id: "inspector", label: "Execution Inspector", icon: Activity },
  { id: "benchmark", label: "Benchmark Lab", icon: Sliders },
  { id: "settings", label: "Settings", icon: SettingsIcon },
];

export function Layout({ activeTab, onSelectTab, provider, dataMode, children }: LayoutProps) {
  return (
    <div className="min-h-screen bg-[#0B0D10] text-[#E6EAF0] flex">
      {/* Left Navigation Rail */}
      <aside className="w-[220px] shrink-0 h-screen sticky top-0 border-r border-[#232830] bg-[#111418] flex flex-col justify-between">
        <div>
          <div className="h-12 px-4 border-b border-[#232830] flex items-center gap-2.5">
            {/* Original geometric DAG mark */}
            <svg width="18" height="18" viewBox="0 0 18 18" fill="none" aria-hidden="true">
              <rect x="1.5" y="7" width="4" height="4" rx="1" stroke="#14B8A6" strokeWidth="1.4" />
              <rect x="12.5" y="2.5" width="4" height="4" rx="1" stroke="#E6EAF0" strokeWidth="1.4" />
              <rect x="12.5" y="11.5" width="4" height="4" rx="1" stroke="#9AA4B2" strokeWidth="1.4" />
              <path d="M5.5 8.5L12.5 4.5M5.5 9.5L12.5 13.5" stroke="#14B8A6" strokeWidth="1.2" />
            </svg>
            <div className="flex items-baseline gap-1.5">
              <span className="text-[14px] font-semibold tracking-tight text-[#E6EAF0]">NeuroRoute</span>
              <span className="font-mono text-[10px] text-[#636D7B]">SNH-AI-02</span>
            </div>
          </div>

          <nav className="p-2 space-y-0.5" aria-label="Primary Navigation">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSelectTab(item.id)}
                  className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded text-[13px] font-medium transition-colors cursor-pointer ${
                    active
                      ? "bg-[#1C2129] text-[#E6EAF0] border border-[#303742]"
                      : "text-[#9AA4B2] hover:text-[#E6EAF0] hover:bg-[#161A20] border border-transparent"
                  }`}
                >
                  <Icon className={`h-4 w-4 shrink-0 ${active ? "text-[#14B8A6]" : "text-[#636D7B]"}`} />
                  <span className="truncate">{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        <div className="p-3 border-t border-[#232830] space-y-2">
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-[#636D7B] uppercase tracking-wider font-medium">Provider</span>
            <span className="font-mono text-[#E6EAF0] uppercase">{provider}</span>
          </div>
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-[#636D7B] uppercase tracking-wider font-medium">Telemetry Mode</span>
            <span
              className={`font-mono text-[10px] uppercase px-1.5 py-0.5 rounded border ${
                dataMode === "live"
                  ? "border-[#14B8A6]/40 bg-[#14B8A6]/10 text-[#14B8A6]"
                  : "border-[#303742] bg-[#161A20] text-[#9AA4B2]"
              }`}
            >
              {dataMode}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-12 px-5 border-b border-[#232830] bg-[#111418] flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2">
            <Cpu className="h-4 w-4 text-[#14B8A6]" />
            <h1 className="text-[14px] font-semibold tracking-tight text-[#E6EAF0]">
              {NAV_ITEMS.find((n) => n.id === activeTab)?.label}
            </h1>
          </div>
          <div className="font-mono text-[11px] text-[#636D7B]">
            Self-Optimizing AI Inference Control Plane
          </div>
        </header>

        <main className="flex-1 p-5 overflow-y-auto">{children}</main>
      </div>
    </div>
  );
}
