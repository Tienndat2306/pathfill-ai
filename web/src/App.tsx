import React, { useEffect, useState } from "react";
import {
  Bug,
  Calendar,
  Cpu,
  Gamepad2,
  HelpCircle,
  Moon,
  PenTool,
  Sun,
  Swords,
} from "lucide-react";
import { decodeBoardCode, fetchPresets } from "./api";
import { DailyView } from "./components/DailyView";
import { DebuggerView } from "./components/DebuggerView";
import { EditorView } from "./components/EditorView";
import { HowToPlayModal } from "./components/HowToPlayModal";
import { PlayView } from "./components/PlayView";
import { RaceView } from "./components/RaceView";
import { VsAiView } from "./components/VsAiView";
import type { BoardData, PresetInfo } from "./types";

type ActiveTab = "play" | "race" | "vs_ai" | "daily" | "editor" | "debugger";

const FALLBACK_PRESETS: PresetInfo[] = [
  { name: "easy", label: "Easy", h: 5, w: 5, min_blocked: 0, max_blocked: 0, wall_ratio: 0.12, min_checkpoints: 4, max_checkpoints: 5 },
  { name: "medium", label: "Medium", h: 7, w: 7, min_blocked: 2, max_blocked: 3, wall_ratio: 0.25, min_checkpoints: 6, max_checkpoints: 8 },
  { name: "hard", label: "Hard", h: 9, w: 9, min_blocked: 4, max_blocked: 6, wall_ratio: 0.36, min_checkpoints: 8, max_checkpoints: 10 },
  { name: "expert", label: "Expert", h: 11, w: 11, min_blocked: 6, max_blocked: 10, wall_ratio: 0.42, min_checkpoints: 10, max_checkpoints: 12 },
  { name: "insane", label: "Insane", h: 12, w: 12, min_blocked: 8, max_blocked: 14, wall_ratio: 0.46, min_checkpoints: 12, max_checkpoints: 15 },
];

export const App: React.FC = () => {
  const [tab, setTab] = useState<ActiveTab>("play");
  const [presets, setPresets] = useState<PresetInfo[]>(FALLBACK_PRESETS);
  const [helpOpen, setHelpOpen] = useState(false);
  const [customPlayBoard, setCustomPlayBoard] = useState<BoardData | null>(null);
  const [customRaceBoard, setCustomRaceBoard] = useState<BoardData | null>(null);
  const [dark, setDark] = useState(() => {
    if (typeof window === "undefined") return false;
    return window.localStorage.getItem("pathfill-theme") === "dark";
  });

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    window.localStorage.setItem("pathfill-theme", dark ? "dark" : "light");
  }, [dark]);

  useEffect(() => {
    fetchPresets()
      .then((list) => {
        if (list.length > 0) setPresets(list);
      })
      .catch(() => {
        // keep fallback presets
      });

    // Auto-load shared puzzle from URL query (?puzzle=...)
    const params = new URLSearchParams(window.location.search);
    const puzzleCode = params.get("puzzle");
    if (puzzleCode) {
      decodeBoardCode(puzzleCode)
        .then((res) => {
          if (res.valid_board && res.board) {
            setCustomPlayBoard(res.board);
            setTab("play");
          }
        })
        .catch(() => {
          // ignore invalid URL parameter
        });
    }
  }, []);

  const navItems: { id: ActiveTab; label: string; icon: React.ComponentType<{ className?: string }>; badge?: string }[] = [
    { id: "play", label: "Play", icon: Gamepad2 },
    { id: "race", label: "AI Race", icon: Cpu, badge: "10" },
    { id: "vs_ai", label: "Vs AI", icon: Swords },
    { id: "daily", label: "Daily", icon: Calendar },
    { id: "editor", label: "Editor", icon: PenTool },
    { id: "debugger", label: "Debugger", icon: Bug },
  ];

  return (
    <div className="min-h-screen flex flex-col bg-background text-foreground transition-colors duration-200">
      {/* Top Navbar */}
      <nav className="sticky top-0 z-40 h-16 border-b border-border/60 bg-background/85 backdrop-blur-md">
        <div className="mx-auto w-full max-w-7xl px-4 sm:px-6 lg:px-8 h-full flex items-center justify-between gap-2">
          {/* Brand */}
          <button
            type="button"
            onClick={() => {
              setCustomPlayBoard(null);
              setTab("play");
            }}
            className="group flex items-center gap-1.5 px-1 py-1 rounded-lg focus:outline-none shrink-0"
          >
            <span className="font-display text-xl font-semibold italic text-warm-800 dark:text-warm-50 transition-colors group-hover:text-primary">
              PathFill AI
            </span>
            <span className="w-2 h-2 rounded-full bg-primary group-hover:scale-125 transition-transform" />
          </button>

          {/* Navigation Links */}
          <div className="flex items-center gap-1 sm:gap-4 overflow-x-auto no-scrollbar">
            {navItems.map(({ id, label, icon: Icon, badge }) => (
              <button
                key={id}
                type="button"
                onClick={() => {
                  if (id === "race") setCustomRaceBoard(null);
                  setTab(id);
                }}
                className={`relative inline-flex items-center gap-1.5 text-xs sm:text-sm font-medium py-1 px-1.5 whitespace-nowrap transition-colors ${
                  tab === id
                    ? "text-warm-800 dark:text-warm-50 after:scale-x-100"
                    : "text-warm-500 hover:text-warm-800 dark:text-warm-300 dark:hover:text-warm-50 after:scale-x-0 hover:after:scale-x-100"
                } after:absolute after:bottom-0 after:left-0 after:right-0 after:h-0.5 after:bg-primary after:origin-left after:transition-transform after:duration-200`}
              >
                <Icon className="w-4 h-4" />
                <span>{label}</span>
                {badge && (
                  <span className="hidden md:inline-block rounded-full bg-primary/10 px-1.5 py-0.5 text-[10px] font-bold text-primary">
                    {badge}
                  </span>
                )}
              </button>
            ))}
          </div>

          {/* Utility Buttons */}
          <div className="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={() => setHelpOpen(true)}
              aria-label="How to play"
              title="How to play"
              className="p-2 rounded-lg text-muted-foreground hover:text-foreground hover:bg-secondary transition-colors"
            >
              <HelpCircle className="w-4 h-4" />
            </button>

            <button
              type="button"
              onClick={() => setDark((d) => !d)}
              aria-label="Toggle theme"
              title={dark ? "Switch to light mode" : "Switch to dark mode"}
              className="p-2 rounded-lg text-muted-foreground hover:text-foreground hover:bg-secondary transition-colors"
            >
              {dark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>
        </div>
      </nav>

      {/* Main Content */}
      <main className="flex-1 flex flex-col">
        {tab === "play" && <PlayView presets={presets} initialLevel="easy" customBoard={customPlayBoard} />}
        {tab === "race" && <RaceView presets={presets} initialLevel="medium" customBoard={customRaceBoard} />}
        {tab === "vs_ai" && <VsAiView presets={presets} />}
        {tab === "daily" && <DailyView />}
        {tab === "editor" && (
          <EditorView
            onPlayBoard={(b) => {
              setCustomPlayBoard(b);
              setTab("play");
            }}
            onRaceBoard={(b) => {
              setCustomRaceBoard(b);
              setTab("race");
            }}
          />
        )}
        {tab === "debugger" && <DebuggerView presets={presets} />}
      </main>

      <HowToPlayModal open={helpOpen} onClose={() => setHelpOpen(false)} />
    </div>
  );
};

export default App;
