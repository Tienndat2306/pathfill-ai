import React from "react";
import { X } from "lucide-react";

interface HowToPlayModalProps {
  open: boolean;
  onClose: () => void;
}

export const HowToPlayModal: React.FC<HowToPlayModalProps> = ({ open, onClose }) => {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 backdrop-blur-sm p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-md rounded-2xl bg-card border border-border p-6 shadow-xl animate-slide-up"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-display text-xl font-semibold italic">How to Play PathFill AI</h2>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-secondary text-muted-foreground hover:text-foreground transition-colors"
            aria-label="Close modal"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <ol className="space-y-2.5 text-sm text-warm-600 dark:text-warm-300 list-decimal list-inside">
          <li>
            Draw a single continuous path starting at <strong className="text-foreground">1</strong>{" "}
            and ending at the highest checkpoint number.
          </li>
          <li>
            Visit every open cell on the grid <strong className="text-foreground">exactly once</strong>{" "}
            (Hamiltonian path).
          </li>
          <li>
            Hit numbered checkpoints in strict ascending order (<strong className="text-foreground">1 → 2 → 3 → …</strong>).
          </li>
          <li>
            Respect thick walls between cells and dark blocked obstacles — you cannot cross them.
          </li>
        </ol>

        <div className="mt-5 pt-4 border-t border-border">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-2">
            Controls &amp; Shortcuts
          </h3>
          <div className="grid grid-cols-2 gap-2 text-xs text-warm-600 dark:text-warm-300">
            <div>
              <kbd className="px-1.5 py-0.5 rounded bg-secondary font-mono text-foreground">Drag</kbd>{" "}
              Draw or trim path
            </div>
            <div>
              <kbd className="px-1.5 py-0.5 rounded bg-secondary font-mono text-foreground">Arrows / WASD</kbd>{" "}
              Step
            </div>
            <div>
              <kbd className="px-1.5 py-0.5 rounded bg-secondary font-mono text-foreground">Z</kbd> Undo
            </div>
            <div>
              <kbd className="px-1.5 py-0.5 rounded bg-secondary font-mono text-foreground">H</kbd> Hint
            </div>
            <div>
              <kbd className="px-1.5 py-0.5 rounded bg-secondary font-mono text-foreground">C</kbd> Clear
            </div>
            <div>
              <kbd className="px-1.5 py-0.5 rounded bg-secondary font-mono text-foreground">N</kbd> New Board
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
