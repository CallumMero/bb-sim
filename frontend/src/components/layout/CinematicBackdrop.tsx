const artworkImageMap = import.meta.glob("../../assets/artwork/*.{jpg,jpeg,png,webp,avif}", {
  eager: true,
  import: "default",
}) as Record<string, string>;

const orderedArtworkImages = Object.entries(artworkImageMap)
  .sort(([left], [right]) => left.localeCompare(right))
  .map(([, value]) => value)
  .slice(0, 8);

export function CinematicBackdrop() {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 -z-10 overflow-hidden">
      <div className="bb-bg-photo-stack">
        {orderedArtworkImages.map((src, index) => (
          <div
            key={`${src}-${index}`}
            className="bb-bg-photo-layer"
            style={{
              backgroundImage: `url("${src}")`,
              animationDelay: `${index * -7.5}s, ${index * -5.25}s`,
            }}
          />
        ))}
      </div>
      <div className="bb-bg-orb bb-bg-orb-a" />
      <div className="bb-bg-orb bb-bg-orb-b" />
      <div className="bb-bg-orb bb-bg-orb-c" />
      <div className="bb-bg-scan" />
      <div className="bb-bg-vignette" />
    </div>
  );
}
