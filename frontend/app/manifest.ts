import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: "PrepCompass — Civil Services Preparation",
    short_name: "PrepCompass",
    description: "Your connected study planner, syllabus library and exam preparation workspace.",
    start_url: "/",
    scope: "/",
    display: "standalone",
    orientation: "any",
    background_color: "#f7f9f7",
    theme_color: "#102b32",
    categories: ["education", "productivity"],
    icons: [
      { src: "/icons/prepcompass.svg", sizes: "any", type: "image/svg+xml", purpose: "any" }
    ]
  };
}
