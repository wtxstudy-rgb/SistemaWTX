type Props = { size?: number; withWordmark?: boolean };

export default function Logo({ size = 36, withWordmark = true }: Props) {
  return (
    <div className="flex items-center gap-3">
      <img src="/logo.webp" alt={withWordmark ? "" : "WTX"} width={size} height={size} className="select-none" draggable={false} />
      {withWordmark && (
        <div className="leading-tight">
          <div className="text-[15px] font-semibold tracking-tight">WTX Intelligence</div>
          <div className="text-xs text-wtx-muted">Beyond Technology</div>
        </div>
      )}
    </div>
  );
}
