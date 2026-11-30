import { toDataURL } from "qrcode";
import { useEffect, useState } from "react";

/** Renders `value` as a QR code, generated locally in the browser. */
export function QrImage({ value, label, size = 192 }: { value: string; label: string; size?: number }) {
  const [src, setSrc] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    toDataURL(value, { width: size * 2, margin: 1, errorCorrectionLevel: "M" })
      .then((url) => {
        if (!cancelled) setSrc(url);
      })
      .catch(() => {
        if (!cancelled) setSrc(null);
      });
    return () => {
      cancelled = true;
    };
  }, [value, size]);

  if (!src) {
    return <div style={{ width: size, height: size }} className="rounded-lg bg-slate-100" aria-hidden />;
  }
  return (
    <img
      src={src}
      alt={label}
      width={size}
      height={size}
      className="rounded-lg border border-slate-200 bg-white"
    />
  );
}
