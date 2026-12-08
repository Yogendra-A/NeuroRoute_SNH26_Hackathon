import { useEffect, useState } from "react";
import { fetchSettings } from "./api";
import { Layout, type NavTab } from "./components/Layout";
import { BenchmarkPage } from "./pages/BenchmarkPage";
import { InspectorPage } from "./pages/InspectorPage";
import { PlaygroundPage } from "./pages/PlaygroundPage";
import { SettingsPage } from "./pages/SettingsPage";
import type { RuntimeSettings } from "./types";

export function App() {
  const [activeTab, setActiveTab] = useState<NavTab>("playground");
  const [provider, setProvider] = useState<string>("mock");
  const [dataMode, setDataMode] = useState<"simulated" | "live">("simulated");

  useEffect(() => {
    fetchSettings()
      .then((s) => {
        setProvider(s.provider);
        setDataMode(s.data_mode);
      })
      .catch(() => {
        // Keep default mock indicator if backend is starting
      });
  }, []);

  function handleSettingsUpdated(s: RuntimeSettings) {
    setProvider(s.provider);
    setDataMode(s.data_mode);
  }

  return (
    <Layout
      activeTab={activeTab}
      onSelectTab={setActiveTab}
      provider={provider}
      dataMode={dataMode}
    >
      <div className={activeTab === "playground" ? "block" : "hidden"}>
        <PlaygroundPage />
      </div>
      <div className={activeTab === "inspector" ? "block" : "hidden"}>
        <InspectorPage />
      </div>
      <div className={activeTab === "benchmark" ? "block" : "hidden"}>
        <BenchmarkPage />
      </div>
      <div className={activeTab === "settings" ? "block" : "hidden"}>
        <SettingsPage onSettingsUpdated={handleSettingsUpdated} />
      </div>
    </Layout>
  );
}

export default App;
