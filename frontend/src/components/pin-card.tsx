import { ImageOff } from "lucide-react";
import { useEffect, useRef } from "react";
import { Link } from "react-router";

import type { PinSummary } from "@/api/types";
import { Spinner } from "@/components/ui/misc";
import type { GalleryLayout } from "@/lib/preferences";
import { cn } from "@/lib/utils";

/** Square, uncropped thumbnail on a neutral background (requirements 7.2). */
export function PinThumb({ pin, className }: { pin: PinSummary; className?: string }) {
  return (
    <div className={cn("flex aspect-square items-center justify-center overflow-hidden rounded-md bg-muted", className)}>
      {pin.primary_photo ? (
        <img
          src={pin.primary_photo.thumb_url}
          alt={pin.name}
          loading="lazy"
          decoding="async"
          className="size-full object-contain p-1.5"
        />
      ) : (
        <ImageOff className="size-7 text-muted-foreground/60" aria-label="No photo yet" />
      )}
    </div>
  );
}

export function PinCard({ pin, layout }: { pin: PinSummary; layout: GalleryLayout }) {
  if (layout === "compact") {
    return (
      <Link to={`/pins/${pin.id}`} title={pin.name} className="block rounded-md focus-visible:ring-2 focus-visible:ring-ring">
        <PinThumb pin={pin} />
        <span className="sr-only">{pin.name}</span>
      </Link>
    );
  }
  return (
    <Link
      to={`/pins/${pin.id}`}
      className="flex flex-col gap-2 rounded-lg border bg-card p-2 pb-3 transition-shadow hover:shadow-md focus-visible:ring-2 focus-visible:ring-ring"
    >
      <PinThumb pin={pin} />
      <div className="min-w-0 px-1">
        <p className="truncate font-semibold">{pin.name}</p>
        <p className={cn("truncate text-xs", pin.artist ? "text-muted-foreground" : "italic text-muted-foreground/70")}>
          {pin.artist?.name ?? "Artist not assigned"}
        </p>
        <div className="mt-1.5 flex flex-wrap gap-1">
          {pin.category && (
            <span className="rounded-full bg-primary-soft px-2 py-0.5 text-[11px] font-medium text-primary">{pin.category.name}</span>
          )}
          {pin.themes.slice(0, 2).map((t) => (
            <span key={t.id} className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">
              {t.name}
            </span>
          ))}
        </div>
      </div>
    </Link>
  );
}

interface GridProps {
  pins: PinSummary[];
  layout: GalleryLayout;
  hasMore: boolean;
  loadingMore: boolean;
  onLoadMore: () => void;
}

/** Responsive grid that loads the next page as the sentinel scrolls into view. */
export function PinGrid({ pins, layout, hasMore, loadingMore, onLoadMore }: GridProps) {
  const sentinel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = sentinel.current;
    if (!el || !hasMore) return;
    const io = new IntersectionObserver((entries) => entries[0]?.isIntersecting && onLoadMore(), { rootMargin: "600px" });
    io.observe(el);
    return () => io.disconnect();
  }, [hasMore, onLoadMore]);

  return (
    <>
      <div
        className={cn(
          "grid",
          layout === "compact"
            ? "grid-cols-3 gap-1.5 sm:grid-cols-5 lg:grid-cols-7"
            : "grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5",
        )}
      >
        {pins.map((pin) => (
          <PinCard key={pin.id} pin={pin} layout={layout} />
        ))}
      </div>
      <div ref={sentinel} className="flex h-16 items-center justify-center">
        {loadingMore && <Spinner />}
      </div>
    </>
  );
}
