export type CatDef = { key: string; label: string; slug: string };

export const CATEGORIES: CatDef[] = [
  { key: "gpu",       label: "Graphics Cards",  slug: "gpu" },
  { key: "cpu",       label: "Processors",       slug: "cpu" },
  { key: "pc-desktop",label: "Gamer PCs",        slug: "desktops" },
  { key: "pc-laptop", label: "Gaming Laptops",   slug: "laptops" },
  { key: "custom_build",label: "Custom Builds",  slug: "builds" },
  { key: "monitor",   label: "Monitors",         slug: "monitors" },
  { key: "headset",   label: "Headsets",         slug: "headsets" },
  { key: "keyboard",  label: "Keyboards",        slug: "keyboards" },
  { key: "mouse",     label: "Mice",             slug: "mice" },
  { key: "mousepad",  label: "Mousepads",        slug: "mousepads" },
  { key: "motherboard",label: "Motherboards",    slug: "motherboards" },
  { key: "micro",     label: "Microphones",      slug: "microphones" },
  { key: "ssd",       label: "SSDs",             slug: "ssds" },
  { key: "ram",       label: "RAM",              slug: "ram" },
  { key: "case",      label: "Cases",            slug: "cases" },
  { key: "psu",       label: "Power Supplies",   slug: "psu" },
  { key: "cooler",    label: "Cooling",          slug: "cooling" },
  { key: "chair",     label: "Gaming Chairs",    slug: "chairs" },
  { key: "smartphone",label: "Smartphones",      slug: "smartphones" },
  { key: "tablet",    label: "Tablets",          slug: "tablets" },
  { key: "console",   label: "Consoles",         slug: "consoles" },
  { key: "network",   label: "Networking & Routers", slug: "networking" },
  { key: "storage",   label: "External Storage", slug: "storage" },
  { key: "audio",     label: "Speakers & Audio", slug: "audio" },
  { key: "webcam",    label: "Webcams",          slug: "webcams" },
  { key: "wearable",  label: "Smart Watches",    slug: "wearables" },
];

/** Subset shown as tiles on the homepage grid (gaming-first). */
export const CATEGORY_TILES: CatDef[] = CATEGORIES.filter((c) =>
  [
    "gpu", "cpu", "pc-desktop", "pc-laptop", "custom_build", "monitor", "headset",
    "keyboard", "mouse", "mousepad", "motherboard", "ssd", "ram", "chair",
  ].includes(c.key)
);

/** Build an SQL WHERE fragment for a category key. */
export function categoryWhere(
  catKey: string
): { sql: string; params: unknown[] } | null {
  const cat = CATEGORIES.find((c) => c.key === catKey);
  if (!cat) return null;
  return { sql: "c.category = $1", params: [cat.key] };
}

export function slugToKey(slug: string): string | undefined {
  return CATEGORIES.find((c) => c.slug === slug)?.key;
}
