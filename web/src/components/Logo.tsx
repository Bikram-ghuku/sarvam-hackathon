import Link from "next/link";

// The mark is a single bridge arc: setu means bridge.
export function BridgeMark({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className={className} fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round">
      <path d="M3 17c3-6.5 15-6.5 18 0" />
      <path d="M2 17h20M7.5 13.2V17M12 12v5M16.5 13.2V17" />
    </svg>
  );
}

export function Logo({ dark = false }: { dark?: boolean }) {
  return (
    <Link href="/" className={`inline-flex items-center gap-2 rounded-md ${dark ? "text-chalk" : "text-ink"} focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-postmark`}>
      <BridgeMark className="size-6" />
      <span className="text-[18px] font-medium leading-none">Setu</span>
    </Link>
  );
}
