type Props = { size?: number; withWordmark?: boolean };

export default function Logo({ size = 36, withWordmark = true }: Props) {
  return (
    <div className="flex items-center gap-3">
      <img src="/logo.png" alt="WTX" width={size} height={size} className="select-none" draggable={false} />
      {withWordmark && (
        <div className="leading-tight">
          <div className="text-sm font-semibold tracking-wide">WTX Intelligence</div>
          <div className="text-[11px] text-wtx-muted">Beyond Technology</div>
        </div>
      )}
    </div>
  );
}
