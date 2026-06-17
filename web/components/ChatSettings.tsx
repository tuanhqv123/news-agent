"use client";

import * as React from "react";
import { Settings2, Check } from "lucide-react";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { Button } from "@/components/ui/button";
import type { LlmConfig } from "@/lib/types";

interface ChatSettingsProps {
  config: LlmConfig;
  onChange: (c: LlmConfig) => void;
}

/** Small popover to set a custom OpenAI-compatible base_url / api_key / model. */
export function ChatSettings({ config, onChange }: ChatSettingsProps) {
  const [local, setLocal] = React.useState<LlmConfig>(config);
  const [open, setOpen] = React.useState(false);
  const [saved, setSaved] = React.useState(false);

  React.useEffect(() => setLocal(config), [config]);

  const configured =
    !!config.base_url || !!config.api_key || !!config.model;

  function save() {
    onChange(local);
    setSaved(true);
    setTimeout(() => {
      setSaved(false);
      setOpen(false);
    }, 700);
  }

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button
          aria-label="Chat model settings"
          className="relative rounded-full p-2 text-muted transition-colors hover:bg-hover hover:text-fg"
        >
          <Settings2 className="h-4 w-4" />
          {configured && (
            <span className="absolute right-1 top-1 h-1.5 w-1.5 rounded-full bg-accent" />
          )}
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80">
        <p className="font-serif text-base font-medium text-fg">
          Model settings
        </p>
        <p className="mb-3 mt-0.5 text-xs leading-relaxed text-muted">
          Optional. Use any OpenAI-compatible endpoint. Leave blank to use the
          server default.
        </p>

        <div className="space-y-3">
          <Field
            label="Base URL"
            placeholder="https://api.openai.com/v1"
            value={local.base_url ?? ""}
            onChange={(v) => setLocal((c) => ({ ...c, base_url: v }))}
          />
          <Field
            label="API key"
            placeholder="sk-…"
            type="password"
            value={local.api_key ?? ""}
            onChange={(v) => setLocal((c) => ({ ...c, api_key: v }))}
          />
          <Field
            label="Model"
            placeholder="gpt-4o-mini"
            value={local.model ?? ""}
            onChange={(v) => setLocal((c) => ({ ...c, model: v }))}
          />
        </div>

        <Button onClick={save} className="mt-4 w-full" size="sm">
          {saved ? (
            <>
              <Check className="h-4 w-4" /> Saved
            </>
          ) : (
            "Save"
          )}
        </Button>
      </PopoverContent>
    </Popover>
  );
}

function Field({
  label,
  value,
  onChange,
  placeholder,
  type = "text",
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  type?: string;
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-[0.7rem] font-medium uppercase tracking-wide text-muted">
        {label}
      </span>
      <input
        type={type}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-xl border border-border bg-bg px-3 py-2 font-mono text-xs text-fg outline-none transition-colors placeholder:text-muted/60 focus:border-accent/50"
      />
    </label>
  );
}
