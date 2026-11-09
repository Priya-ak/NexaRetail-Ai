export function Logo({ light = false, size = 28 }: { light?: boolean; size?: number }) {
  return (
    <span className="inline-flex items-center gap-2">
      <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden>
        <rect width="32" height="32" rx="8" fill="#2b59c3" />
        <path d="M9 23V9h3l8 10V9h3v14h-3L12 13v10H9z" fill="#fff" />
      </svg>
      <span className={`text-lg font-bold tracking-tight ${light ? "text-white" : "text-brand-900 dark:text-white"}`}>
        Nexa<span className="text-brand-500">Retail</span>
      </span>
    </span>
  );
}
