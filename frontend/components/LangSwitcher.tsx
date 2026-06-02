"use client";

import { useI18n, Lang } from "@/lib/i18n";

const LANGS: Lang[] = ["en", "uz", "ru"];

export default function LangSwitcher() {
  const { lang, setLang } = useI18n();
  return (
    <div className="flex items-center gap-1 rounded-full bg-white/5 p-1">
      {LANGS.map((l) => (
        <button
          key={l}
          onClick={() => setLang(l)}
          className={`px-2.5 py-1 text-xs rounded-full uppercase transition ${
            lang === l ? "bg-champagne text-onyx font-semibold" : "text-muted hover:text-ivory"
          }`}
        >
          {l}
        </button>
      ))}
    </div>
  );
}
