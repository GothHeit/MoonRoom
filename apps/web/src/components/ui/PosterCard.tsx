import { Link } from "@/i18n/navigation";

const PLACEHOLDERS = ["bg-poster-1", "bg-poster-2", "bg-poster-3", "bg-poster-4"];

/** The same title always gets the same flat placeholder color. */
export function placeholderFor(seed: string | number) {
  const n = typeof seed === "number" ? seed : [...seed].reduce((sum, c) => sum + c.charCodeAt(0), 0);
  return PLACEHOLDERS[Math.abs(n) % PLACEHOLDERS.length];
}

/** Stands in for a missing poster: the title set on the placeholder's flat color. The parent sets
 * the size of the text; the name is read out from the card itself. */
export function BlankCover({ title, className = "items-start p-4 text-2xl" }: { title: string; className?: string }) {
  return (
    <span aria-hidden="true" className={`absolute inset-0 flex font-display leading-none ${className}`}>
      <span className="line-clamp-5 min-w-0 break-words">{title}</span>
    </span>
  );
}

type WideCoverProps = {
  title: string;
  /** Fills the card. */
  image?: string | null;
  /** Stands whole on the card when there is no picture that fills it. */
  poster?: string | null;
  /** The TV's text is set for ten feet away. */
  tv?: boolean;
};

/** The art of a 16:9 card, whatever the title has. The parent sets the shape and the flat color. */
export function WideCover({ title, image, poster, tv = false }: WideCoverProps) {
  const src = image ?? poster;
  if (!src) return <BlankCover title={title} className={tv ? "items-end p-6 text-[2.5rem]" : "items-end p-4 text-2xl"} />;
  return (
    // eslint-disable-next-line @next/next/no-img-element -- thumbnails come from remote catalogs
    <img
      src={src}
      alt=""
      width={tv ? 416 : 320}
      height={tv ? 234 : 180}
      loading="lazy"
      decoding="async"
      className={image ? "absolute inset-0 h-full w-full object-cover" : "absolute inset-y-3 left-1/2 h-[calc(100%-1.5rem)] w-auto -translate-x-1/2 rounded-ui"}
    />
  );
}

type Props = {
  href: string;
  title: string;
  image?: string | null;
  caption?: string;
  seed?: string | number;
};

/** Tall 2:3 poster for browsing rows and grids. */
export function PosterCard({ href, title, image, caption, seed = title }: Props) {
  return (
    <Link href={href} className="group block w-full">
      <div
        className={`relative aspect-[2/3] overflow-hidden rounded-ui transition-transform duration-200 ease-out group-hover:scale-[1.03] group-focus-visible:scale-[1.03] group-active:scale-[0.98] ${placeholderFor(seed)}`}
      >
        {image ? (
          // eslint-disable-next-line @next/next/no-img-element -- posters come from remote catalogs
          <img src={image} alt="" width={300} height={450} loading="lazy" decoding="async" className="absolute inset-0 h-full w-full object-cover" />
        ) : (
          <BlankCover title={title} />
        )}
      </div>
      <p className="mt-2.5 line-clamp-2 text-sm font-bold">{title}</p>
      {caption && <p className="text-xs text-muted">{caption}</p>}
    </Link>
  );
}
